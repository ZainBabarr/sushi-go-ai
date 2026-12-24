from sushigo.cards import Card, PLAYED_SIZE, WASABI_SALMON, WASABI_SQUID
from sushigo.scoring import *


def make_played(**counts):
    """Helper: make_played(TEMPURA=2, MAKI_3=1) -> a played list with those counts."""
    played = [0] * PLAYED_SIZE
    for name, n in counts.items():
        played[Card[name]] = n
    return played


def test_tempura():
    assert score_tempura(0) == 0
    assert score_tempura(1) == 0
    assert score_tempura(2) == 5
    assert score_tempura(3) == 5
    assert score_tempura(4) == 10


def test_sashimi():
    assert score_sashimi(2) == 0
    assert score_sashimi(3) == 10
    assert score_sashimi(5) == 10
    assert score_sashimi(6) == 20


def test_dumplings():
    assert score_dumplings(0) == 0
    assert score_dumplings(1) == 1
    assert score_dumplings(2) == 3
    assert score_dumplings(3) == 6
    assert score_dumplings(4) == 10
    assert score_dumplings(5) == 15
    assert score_dumplings(7) == 15


def test_nigiri():
    played = make_played(EGG=1, SALMON=1, WASABI=1)   # 1 + 2 + unused wasabi 0
    played[WASABI_SALMON] = 1                         # 6
    played[WASABI_SQUID] = 1                          # 9
    assert score_nigiri(played) == 18


def test_score_own():
    played = make_played(TEMPURA=2, SASHIMI=3, DUMPLING=1, SQUID=1)
    assert score_own(played) == 5 + 10 + 1 + 3


def test_maki_icons():
    assert maki_icons(make_played(MAKI_1=1, MAKI_2=1, MAKI_3=2)) == 1 + 2 + 6


def test_maki():
    assert score_maki([5, 3, 3, 2]) == [6, 1, 1, 0]   # rulebook example
    assert score_maki([4, 2]) == [6, 3]               # 2-player, both score
    assert score_maki([4, 4, 2]) == [3, 3, 0]         # tie for first, no second
    assert score_maki([3, 0]) == [6, 0]               # 0 icons can't place
    assert score_maki([0, 0]) == [0, 0]               # nobody has maki


def test_pudding():
    assert score_pudding([3, 1]) == [6, 0]                        # 2-player: no penalty
    assert score_pudding([2, 2]) == [0, 0]                        # all tied
    assert score_pudding([3, 1, 0]) == [6, 0, -6]
    assert score_pudding([3, 3, 1]) == [3, 3, -6]                 # tie for most
    assert score_pudding([5, 0, 0, 0, 0]) == [6, -1, -1, -1, -1]  # floor trap


def test_score_round():
    p0 = make_played(TEMPURA=2, MAKI_3=1)    # 5 own, 3 icons -> +6 maki
    p1 = make_played(DUMPLING=1, MAKI_1=1)   # 1 own, 1 icon  -> +3 maki
    assert score_round([p0, p1]) == [11, 4]