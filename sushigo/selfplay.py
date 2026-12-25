"""Trained models as opponents, for self-play and for testing agents against each other.

ModelBot      one fixed trained model
SelfPlayPool  a growing pool of frozen past versions of the agent; each game it
              picks one at random to play against

Both use the same .act(game, player) interface as RandomBot and GreedyBot.
They need the env to build their observation, and the env sets .env for them.
"""
import random

from sushigo.env import KEEP


class ModelBot:
    def __init__(self, model, deterministic=True):
        self.model = model
        self.deterministic = deterministic
        self.env = None                          # filled in by SushiGoEnv

    def choose(self, player, pending=None):
        obs = self.env.obs_for(player, pending)
        mask = self.env.mask_for(player, pending)
        action, _ = self.model.predict(obs, action_masks=mask, deterministic=self.deterministic)
        return int(action)

    def act(self, game, player):
        first = self.choose(player)
        if not game.can_use_chopsticks(player):
            return first
        second = self.choose(player, pending=first)      # the chopsticks question
        return first if second == KEEP else (first, second)


class SelfPlayPool:
    """Opponent = a random past version of the agent, re-picked every game.

    Past versions play with some randomness (deterministic=False) so the agent
    sees varied games instead of the exact same opponent moves every time.

    fixed: other opponents to mix in (e.g. GreedyBot, or ModelBot of an older agent).
    p_fixed: chance that a game uses one of those instead of a past version.
    Mixing stops the agent drifting into only beating its own style.
    """

    def __init__(self, seed=None, fixed=None, p_fixed=0.0, models=None):
        # pass the same `models` list to several pools so every opponent seat
        # draws from one shared set of past versions (3+ player self-play)
        self.models = models if models is not None else []
        self.fixed = fixed or []
        self.p_fixed = p_fixed
        self.rng = random.Random(seed)
        self.env = None
        self.current = None

    def add(self, model):
        self.models.append(model)

    def new_game(self):
        if self.fixed and self.rng.random() < self.p_fixed:
            self.current = self.rng.choice(self.fixed)
        else:
            self.current = ModelBot(self.rng.choice(self.models), deterministic=False)
        if hasattr(self.current, "env"):
            self.current.env = self.env

    def act(self, game, player):
        return self.current.act(game, player)
