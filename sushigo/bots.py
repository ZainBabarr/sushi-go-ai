import random
from sushigo.game import add_to_played
from sushigo.scoring import score_own, score_maki, maki_icons


class RandomBot:

    def __init__(self, seed=None):
        self.rng = random.Random(seed)

    def act(self, game, player):
        return self.rng.choice(game.legal_actions(player))


class GreedyBot:

    def __init__(self, seed=None):
        self.rng = random.Random(seed)

    def round_score(self, game, player, played):

        icons = [maki_icons(p) for p in game.played]
        icons[player] = maki_icons(played)

        return score_own(played) + score_maki(icons)[player]

    def act(self, game, player):

        best_gain, best_cards = None, []

        for card in game.legal_actions(player):

            after = game.played[player].copy()
            add_to_played(after, card)
            gain = self.round_score(game, player, after)

            if best_gain is None or gain > best_gain:
                best_gain, best_cards = gain, [card]
                
            elif gain == best_gain:
                best_cards.append(card)

        return self.rng.choice(best_cards)
