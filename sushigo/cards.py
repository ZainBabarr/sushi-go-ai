from enum import IntEnum
import random

class Card(IntEnum):
    TEMPURA = 0
    SASHIMI = 1
    DUMPLING = 2
    MAKI_1 = 3
    MAKI_2 = 4
    MAKI_3 = 5
    EGG = 6
    SALMON = 7
    SQUID = 8
    PUDDING = 9
    WASABI = 10
    CHOPSTICKS = 11   # later, take 2 cards in one turn (chopsticks go back into the hand)

NUM_CARD_TYPES = 12
DECK_COUNTS = {
    Card.TEMPURA: 14, Card.SASHIMI: 14, Card.DUMPLING: 14,
    Card.MAKI_1: 6, Card.MAKI_2: 12, Card.MAKI_3: 8,
    Card.EGG: 5, Card.SALMON: 10, Card.SQUID: 5, Card.PUDDING: 10, Card.WASABI: 6,
    Card.CHOPSTICKS: 4,
}
HAND_SIZE = {2: 10, 3: 9, 4: 8, 5: 7}
# played cards also count nigiri sitting on wasabi (one slot = wasabi + nigiri together)
WASABI_EGG = 12
WASABI_SALMON = 13
WASABI_SQUID = 14
PLAYED_SIZE = 15

def build_deck(rng):
    d = []
    for card, count in DECK_COUNTS.items():
        d += [card] * count
    rng.shuffle(d)
    return d

def deal(deck, n_players):
    hand_size = HAND_SIZE[n_players]
    hands = []
    for p in range(n_players):
        hand = [0] * NUM_CARD_TYPES
        for _ in range(hand_size):
            hand[deck.pop()] += 1
        hands.append(hand)
    return hands
