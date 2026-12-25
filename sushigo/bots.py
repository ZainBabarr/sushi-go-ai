"""Baseline bots. Every bot has the same interface:

    bot.act(game, player) -> card type to pick, or (card, card) to use chopsticks

The RL agent will use this same interface later, so any bot can play any other.
"""
import random
from sushigo.game import add_to_played
from sushigo.scoring import score_own, score_maki, maki_icons


class RandomBot:
    """Picks any legal card."""

    def __init__(self, seed=None):
        self.rng = random.Random(seed)

    def act(self, game, player):
        first = self.rng.choice(game.legal_actions(player))
        if game.can_use_chopsticks(player) and self.rng.random() < 0.5:
            hand = game.hands[player].copy()
            hand[first] -= 1
            second = self.rng.choice([c for c in range(len(hand)) if hand[c] > 0])
            return (first, second)
        return first


class GreedyBot:
    """Picks the card that raises its score the most RIGHT NOW.

    "Right now" means the round score if the round ended this turn:
      - own-card points (tempura, sashimi, dumplings, nigiri)
      - maki points vs the opponents' current maki
    Cards that only pay off later (a 1st tempura, pudding, wasabi, chopsticks) count as 0.
    With chopsticks on the table it also tries every pair of cards, and uses
    them only if the pair beats the best single card.
    Ties are broken randomly so the bot isn't predictable.
    """

    def __init__(self, seed=None):
        self.rng = random.Random(seed)

    def round_score(self, game, player, played):
        icons = [maki_icons(p) for p in game.played]
        icons[player] = maki_icons(played)
        return score_own(played) + score_maki(icons)[player]

    def options(self, game, player):
        # every action this turn: single cards, plus pairs when chopsticks can be used
        hand = game.hands[player]
        singles = game.legal_actions(player)
        pairs = []
        if game.can_use_chopsticks(player):
            pairs = [(a, b) for a in singles for b in singles if a != b or hand[a] >= 2]
        return singles, pairs

    def gain(self, game, player, cards):
        after = game.played[player].copy()
        for c in cards:
            add_to_played(after, c)
        return self.round_score(game, player, after)

    def act(self, game, player):
        singles, pairs = self.options(game, player)
        best = max(self.gain(game, player, [c]) for c in singles)
        choices = [c for c in singles if self.gain(game, player, [c]) == best]
        if pairs:
            best_pair = max(self.gain(game, player, p) for p in pairs)
            if best_pair > best:
                choices = [p for p in pairs if self.gain(game, player, p) == best_pair]
        return self.rng.choice(choices)
