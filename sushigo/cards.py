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
    WASABI = 9
    PUDDING = 10

NUM_CARD_TYPES = 11

# number of each card in the deck = 104 (not including chopstick)
DECK_COUNTS = {
    Card.TEMPURA: 14, Card.SASHIMI: 14, Card.DUMPLING: 14,
    Card.MAKI_1: 6, Card.MAKI_2: 12, Card.MAKI_3: 8,
    Card.EGG: 5, Card.SALMON: 10, Card.SQUID: 5, Card.WASABI: 6,
    Card.PUDDING: 10
}

# number of players (2=10, 3=9, 4=8, 5=7)
HAND_SIZE = {2: 10, 3: 9, 4: 8, 5: 7}

WASABI_EGG = 11
WASABI_SALMON = 12
WASABI_SQUID = 13
PLAYED_SIZE = 14

def build_deck(rng: random.Random) -> list[int]:

    d = []
    for card, count in DECK_COUNTS.items():
        d += [card] * count
    rng.shuffle(d)

    return d

def deal(deck: list[int], n_players: int) -> list[list[int]]:

    hand_size = HAND_SIZE[n_players]
    hands = []

    for p in range(n_players):

        hand = [0] * NUM_CARD_TYPES
        
        for i in range(hand_size):

            hand[deck.pop()] += 1
        
        hands.append(hand)
    
    return hands
    
        