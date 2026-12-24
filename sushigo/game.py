import random
from sushigo.cards import (
    Card, NUM_CARD_TYPES, PLAYED_SIZE,
    WASABI_EGG, WASABI_SALMON, WASABI_SQUID,
    build_deck, deal,
)
from sushigo.scoring import score_round, score_pudding

NUM_ROUNDS = 3

# which wasabi slot each nigiri goes into when played on wasabi
ON_WASABI = {Card.EGG: WASABI_EGG, Card.SALMON: WASABI_SALMON, Card.SQUID: WASABI_SQUID}

def add_to_played(played, card):
    
    if card in ON_WASABI and played[Card.WASABI] > 0:
        played[Card.WASABI] -= 1
        played[ON_WASABI[card]] += 1
    else:
        played[card] += 1


class SushiGoGame:
    def __init__(self, n_players=2, seed=None):
        self.n_players = n_players
        self.rng = random.Random(seed)
        self.reset()

    def reset(self):
        self.deck = build_deck(self.rng)
        self.round = 1
        self.scores = [0] * self.n_players
        self.puddings = [0] * self.n_players
        self.done = False
        self._start_round()

    def _start_round(self):
        self.hands = deal(self.deck, self.n_players)
        self.played = [[0] * PLAYED_SIZE for _ in range(self.n_players)]

    def legal_actions(self, player):
        return [c for c in range(NUM_CARD_TYPES) if self.hands[player][c] > 0]

    def _play_card(self, player, card):
        self.hands[player][card] -= 1
        add_to_played(self.played[player], card)
        if card == Card.PUDDING:
            self.puddings[player] += 1

    def step(self, actions):
        if self.done:
            raise RuntimeError("game is over")
        if len(actions) != self.n_players:
            raise ValueError("need one action per player")
        # check ALL actions before playing ANY, so a bad action can't half-apply
        for p, card in enumerate(actions):
            if self.hands[p][card] == 0:
                raise ValueError(f"player {p} doesn't have card {card}")
        for p, card in enumerate(actions):
            self._play_card(p, card)
        self._pass_hands()
        if sum(self.hands[0]) == 0:
            self._end_round()

    def _pass_hands(self):
        # last player's hand moves to the front, everyone else shifts right
        self.hands = self.hands[-1:] + self.hands[:-1]

    def _end_round(self):
        for p, s in enumerate(score_round(self.played)):
            self.scores[p] += s
        if self.round == NUM_ROUNDS:
            for p, s in enumerate(score_pudding(self.puddings)):
                self.scores[p] += s
            self.done = True
        else:
            self.round += 1
            self._start_round()

    def is_over(self):
        return self.done

    def winner(self):
        """Highest score wins; tie -> most pudding; still tied -> None (draw)."""
        best = max(zip(self.scores, self.puddings))
        tied = [p for p in range(self.n_players)
                if (self.scores[p], self.puddings[p]) == best]
        return tied[0] if len(tied) == 1 else None
