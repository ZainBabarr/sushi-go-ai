import numpy as np
import gymnasium as gym
from gymnasium import spaces

from sushigo.cards import Card, NUM_CARD_TYPES, PLAYED_SIZE, HAND_SIZE
from sushigo.game import SushiGoGame, NUM_ROUNDS

# rewards are score differences divided by this, so PPO sees small numbers
REWARD_SCALE = 10.0

# the extra action for the chopsticks question: "no second card, keep my chopsticks"
KEEP = NUM_CARD_TYPES


class SushiGoEnv(gym.Env):
    # The agent is always seat 0. The opponents are bots that pick their cards
    # inside step(), so to the agent it feels like a one-player game.
    #
    # Chopsticks make a turn up to two decisions:
    #   1. pick a card (as always)
    #   2. only if chopsticks are on the table: pick a second card, or KEEP
    # Step 2 is its own env step, with the first card shown in the observation.
    # The network stays a plain "pick one of these actions" policy.

    def __init__(self, opponents, track_hands=True, reward="game"):
        super().__init__()
        self.opponents = opponents
        self.n_players = len(opponents) + 1
        self.track_hands = track_hands     # False = experiment without hand memory
        self.reward_mode = reward          # "game" = reward at the end, "round" = after every round
        self.game = SushiGoGame(self.n_players)
        self.pending = None                # agent's first card while it decides on chopsticks

        # trained-model opponents need the env to build their own observation
        for bot in opponents:
            if hasattr(bot, "env"):
                bot.env = self

        n_opp = self.n_players - 1
        obs_size = (NUM_CARD_TYPES              # my hand
                    + PLAYED_SIZE               # my played cards
                    + PLAYED_SIZE * n_opp       # each opponent's played cards
                    + NUM_CARD_TYPES * n_opp    # cards I know are in each opponent's hand
                    + NUM_ROUNDS                # which round it is
                    + self.n_players            # everyone's puddings
                    + self.n_players            # everyone's score
                    + 1                         # how much of this round is left
                    + 1                         # 1 = this is the chopsticks question
                    + NUM_CARD_TYPES)           # the card I already picked this turn
        self.observation_space = spaces.Box(-10.0, 10.0, (obs_size,), np.float32)
        self.action_space = spaces.Discrete(NUM_CARD_TYPES + 1)   # a card type, or KEEP

    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        # seed the game and the bots from gym's seed so a game can be replayed exactly
        self.game.rng.seed(int(self.np_random.integers(2**31)))
        for bot in self.opponents:
            if hasattr(bot, "rng"):
                bot.rng.seed(int(self.np_random.integers(2**31)))
            if hasattr(bot, "new_game"):        # self-play pool picks this game's opponent
                bot.new_game()
        self.game.reset()
        self.pending = None
        self._reset_known()
        return self.obs_for(0), {}

    def step(self, action):
        game = self.game
        action = int(action)

        # MaskablePPO never picks an illegal action, but plain PPO might
        illegal = not self.action_masks()[action]
        if illegal:
            action = int(self.np_random.choice(np.flatnonzero(self.action_masks())))

        if self.pending is None:
            if game.can_use_chopsticks(0):
                self.pending = action           # ask the chopsticks question next step
                return self.obs_for(0), 0.0, False, False, {"illegal_action": illegal}
            mine = action
        else:
            mine = self.pending if action == KEEP else (self.pending, action)
            self.pending = None

        return self._play_turn(mine, illegal)

    def _play_turn(self, mine, illegal):
        game = self.game
        # everyone picks at the same time
        actions = [mine] + [bot.act(game, p + 1) for p, bot in enumerate(self.opponents)]
        picks = [list(a) if isinstance(a, tuple) else [a] for a in actions]
        round_before = game.round
        scores_before = list(game.scores)

        # each player knows exactly what they're passing on:
        # their hand minus their picks (plus chopsticks if they used them)
        passed = [h.copy() for h in game.hands]
        for p, cards in enumerate(picks):
            for c in cards:
                passed[p][c] -= 1
            if len(cards) == 2:
                passed[p][Card.CHOPSTICKS] += 1

        game.step(actions)

        round_ended = game.is_over() or game.round != round_before
        if round_ended:
            self._reset_known()                 # new hands, nobody has seen them yet
        else:
            self._update_known(passed, picks)

        reward = 0.0
        info = {"illegal_action": illegal}
        if self.reward_mode == "round" and round_ended:
            gained = [a - b for a, b in zip(game.scores, scores_before)]
            reward = (gained[0] - max(gained[1:])) / REWARD_SCALE
        if game.is_over():
            if self.reward_mode == "game":
                reward = (game.scores[0] - max(game.scores[1:])) / REWARD_SCALE
            info.update(scores=list(game.scores), winner=game.winner())
        return self.obs_for(0), reward, game.is_over(), False, info

    def action_masks(self):
        return self.mask_for(0, self.pending)

    def mask_for(self, seat, pending=None):
        # which actions this seat may take: cards in hand, and KEEP only for the chopsticks question
        hand = self.game.hands[seat].copy()
        if pending is not None:
            hand[pending] -= 1
        return np.array([c > 0 for c in hand] + [pending is not None], dtype=bool)

    # ---------------- hand tracking ----------------

    def _reset_known(self):
        # known[s][p] = cards that player s knows are in player p's hand
        n = self.n_players
        self.known = [[[0] * NUM_CARD_TYPES for _ in range(n)] for _ in range(n)]

    def _update_known(self, passed, picks):
        n = self.n_players
        for s in range(n):
            k = self.known[s]
            # everyone else just showed which cards they took from their hand
            for p in range(n):
                if p == s:
                    continue
                for c in picks[p]:
                    if k[p][c] > 0:
                        k[p][c] -= 1
                if len(picks[p]) == 2:          # their chopsticks went back into that hand
                    k[p][Card.CHOPSTICKS] += 1
            # hands moved one seat left, so what s knows moves with them
            k = k[-1:] + k[:-1]
            # and s knows every card in the hand it just passed
            k[(s + 1) % n] = passed[s]
            self.known[s] = k

    # ---------------- observation ----------------

    def obs_for(self, seat, pending=None):
        # what `seat` can see, with opponents listed starting from its left.
        # pending = the card it already picked this turn (chopsticks question)
        if seat == 0 and pending is None:
            pending = self.pending
        g = self.game
        n = self.n_players
        order = [seat] + [(seat + i) % n for i in range(1, n)]
        others = order[1:]

        hand = list(g.hands[seat])
        if pending is not None:
            hand[pending] -= 1

        counts = [hand, g.played[seat]]
        counts += [g.played[p] for p in others]
        counts += [self.known[seat][p] if self.track_hands else [0] * NUM_CARD_TYPES for p in others]
        counts = np.concatenate([np.array(x, dtype=np.float32) for x in counts]) / 5   # scale to about 0-2

        round_onehot = [1.0 if g.round == r + 1 else 0.0 for r in range(NUM_ROUNDS)]
        picked = [1.0 if pending == c else 0.0 for c in range(NUM_CARD_TYPES)]
        extra = np.array(round_onehot
                         + [g.puddings[p] / 10 for p in order]
                         + [g.scores[p] / 50 for p in order]
                         + [sum(g.hands[seat]) / HAND_SIZE[n]]
                         + [1.0 if pending is not None else 0.0]
                         + picked, dtype=np.float32)
        return np.concatenate([counts, extra])
