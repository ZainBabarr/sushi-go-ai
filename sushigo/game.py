"""The game loop: rounds, simultaneous picks, passing hands.

One turn:
  1. every player picks one card type from their hand (at the same time)
     - a player with chopsticks on the table may pick TWO cards instead;
       the chopsticks then go back into the hand they pass on
  2. picked cards go into each player's played cards
  3. hands pass LEFT (player i's hand goes to player i+1)
When hands are empty the round is scored. After 3 rounds, pudding is scored.

An action is a card number, or a pair (first, second) to use chopsticks.
"""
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
    """Add one card to a played-cards list, handling wasabi. Modifies played.

    Lives outside the class so bots can use it to try out a card
    on a copy of their played cards without touching the real game.
    """
    if card in ON_WASABI and played[Card.WASABI] > 0:
        played[Card.WASABI] -= 1
        played[ON_WASABI[card]] += 1
    else:
        played[card] += 1


def cards_of(action):
    """An action as a list of cards: 5 -> [5], (5, 7) -> [5, 7]."""
    if isinstance(action, (list, tuple)):
        return [int(c) for c in action]
    return [int(action)]


class SushiGoGame:
    def __init__(self, n_players=2, seed=None):
        self.n_players = n_players
        self.rng = random.Random(seed)
        self.reset()

    def reset(self):
        self.deck = build_deck(self.rng)
        self.round = 1
        self.scores = [0] * self.n_players
        self.puddings = [0] * self.n_players   # survives between rounds
        self.done = False
        self._start_round()

    def _start_round(self):
        self.hands = deal(self.deck, self.n_players)
        self.played = [[0] * PLAYED_SIZE for _ in range(self.n_players)]

    def legal_actions(self, player):
        return [c for c in range(NUM_CARD_TYPES) if self.hands[player][c] > 0]

    def can_use_chopsticks(self, player):
        # chopsticks already on the table, and at least 2 cards to take
        return self.played[player][Card.CHOPSTICKS] > 0 and sum(self.hands[player]) >= 2

    def _play_card(self, player, card):
        self.hands[player][card] -= 1
        add_to_played(self.played[player], card)
        if card == Card.PUDDING:
            self.puddings[player] += 1

    def _check(self, player, cards):
        if len(cards) == 2 and not self.can_use_chopsticks(player):
            raise ValueError(f"player {player} can't use chopsticks")
        if len(cards) not in (1, 2):
            raise ValueError("an action is one card, or two with chopsticks")
        hand = self.hands[player].copy()
        for c in cards:
            if hand[c] == 0:
                raise ValueError(f"player {player} doesn't have card {c}")
            hand[c] -= 1

    def step(self, actions):
        if self.done:
            raise RuntimeError("game is over")
        if len(actions) != self.n_players:
            raise ValueError("need one action per player")
        picks = [cards_of(a) for a in actions]
        # check ALL actions before playing ANY, so a bad action can't half-apply
        for p, cards in enumerate(picks):
            self._check(p, cards)
        for p, cards in enumerate(picks):
            for c in cards:                    # in order, so wasabi then nigiri works
                self._play_card(p, c)
            if len(cards) == 2:                # chopsticks go back into the hand
                self.played[p][Card.CHOPSTICKS] -= 1
                self.hands[p][Card.CHOPSTICKS] += 1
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
