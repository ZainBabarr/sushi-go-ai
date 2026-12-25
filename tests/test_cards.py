import random

from sushigo.cards import Card, NUM_CARD_TYPES, DECK_COUNTS, HAND_SIZE, PLAYED_SIZE, build_deck, deal


def test_deck_has_108_cards():
    assert len(build_deck(random.Random(0))) == 108
    assert sum(DECK_COUNTS.values()) == 108
    assert len(DECK_COUNTS) == NUM_CARD_TYPES


def test_enough_cards_for_every_player_count():
    for n, size in HAND_SIZE.items():
        assert 3 * n * size <= 108                    # 3 rounds, 5 players = 105


def test_deal_gives_full_hands():
    deck = build_deck(random.Random(0))
    hands = deal(deck, 5)
    assert [sum(h) for h in hands] == [7] * 5
    assert len(deck) == 108 - 35


def test_played_slots_after_card_types():
    assert Card.CHOPSTICKS == NUM_CARD_TYPES - 1
    assert PLAYED_SIZE == NUM_CARD_TYPES + 3          # + 3 wasabi combo slots
