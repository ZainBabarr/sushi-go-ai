import random
from sushigo.cards import *

def test_deck_size():
    assert len(build_deck(random.Random(0))) == 104

def test_deal_two_players():
    deck = build_deck(random.Random(0))
    hands = deal(deck, 2)
    assert [sum(h) for h in hands] == [10, 10]
    assert len(deck) == 84