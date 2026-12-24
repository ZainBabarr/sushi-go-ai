import numpy as np
import gymnasium as gym
from gymnasium import spaces

from sushigo.cards import NUM_CARD_TYPES, PLAYED_SIZE, HAND_SIZE
from sushigo.game import SushiGoGame, NUM_ROUNDS

# rewards are score differences divided by this, so PPO sees small numbers
REWARD_SCALE = 10.0


class SushiGoEnv(gym.Env):
    # The agent is always seat 0. The opponents are bots that pick their cards
    # inside step(), so to the agent it feels like a one-player game.

    def __init__(self, opponents, track_hands=True, reward="game"):
        super().__init__()
        self.opponents = opponents
        self.n_players = len(opponents) + 1
        self.track_hands = track_hands     # False = experiment without hand memory
        self.reward_mode = reward          # "game" = reward at the end, "round" = after every round
        self.game = SushiGoGame(self.n_players)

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
                    + 1)                        # how much of this round is left
        self.observation_space = spaces.Box(-10.0, 10.0, (obs_size,), np.float32)
        self.action_space = spaces.Discrete(NUM_CARD_TYPES)   # pick a card type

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
        self._reset_known()
        return self.obs_for(0), {}

    def step(self, action):
        game = self.game
        action = int(action)

        # MaskablePPO never picks a card we don't have, but plain PPO might
        illegal = game.hands[0][action] == 0
        if illegal:
            action = int(self.np_random.choice(np.flatnonzero(self.action_masks())))

        # everyone picks at the same time
        actions = [action] + [bot.act(game, p + 1) for p, bot in enumerate(self.opponents)]
        round_before = game.round
        scores_before = list(game.scores)

        # each player knows exactly what they're passing on: their hand minus their pick
        passed = [h.copy() for h in game.hands]
        for p, card in enumerate(actions):
            passed[p][card] -= 1

        game.step(actions)

        round_ended = game.is_over() or game.round != round_before
        if round_ended:
            self._reset_known()                 # new hands, nobody has seen them yet
        else:
            self._update_known(passed, actions)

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

    def action_masks(self, seat=0):
        # which cards this seat is allowed to pick
        return np.array([c > 0 for c in self.game.hands[seat]], dtype=bool)

    # ---------------- hand tracking ----------------

    def _reset_known(self):
        # known[s][p] = cards that player s knows are in player p's hand
        n = self.n_players
        self.known = [[[0] * NUM_CARD_TYPES for _ in range(n)] for _ in range(n)]

    def _update_known(self, passed, actions):
        n = self.n_players
        for s in range(n):
            k = self.known[s]
            # everyone else just showed which card they took from their hand
            for p in range(n):
                if p != s and k[p][actions[p]] > 0:
                    k[p][actions[p]] -= 1
            # hands moved one seat left, so what s knows moves with them
            k = k[-1:] + k[:-1]
            # and s knows every card in the hand it just passed
            k[(s + 1) % n] = passed[s]
            self.known[s] = k

    # ---------------- observation ----------------

    def obs_for(self, seat):
        # what `seat` can see, with opponents listed starting from its left
        g = self.game
        n = self.n_players
        order = [seat] + [(seat + i) % n for i in range(1, n)]
        others = order[1:]

        counts = [g.hands[seat], g.played[seat]]
        counts += [g.played[p] for p in others]
        counts += [self.known[seat][p] if self.track_hands else [0] * NUM_CARD_TYPES for p in others]
        counts = np.concatenate([np.array(x, dtype=np.float32) for x in counts]) / 5   # scale to about 0-2

        round_onehot = [1.0 if g.round == r + 1 else 0.0 for r in range(NUM_ROUNDS)]
        extra = np.array(round_onehot
                         + [g.puddings[p] / 10 for p in order]
                         + [g.scores[p] / 50 for p in order]
                         + [sum(g.hands[seat]) / HAND_SIZE[n]], dtype=np.float32)
        return np.concatenate([counts, extra])
