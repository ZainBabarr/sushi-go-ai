from sushigo.cards import Card, WASABI_EGG, WASABI_SALMON, WASABI_SQUID

# individual scoring

def score_tempura(n: int) -> int:

    return (n // 2) * 5

def score_sashimi(n: int) -> int:

    return (n // 3) * 10

def score_dumplings(n: int) -> int:

    score = {0: 0, 1: 1, 2: 3, 3: 6, 4: 10, 5: 15}

    if n > 5:
        return 15
    else:
        return score[n]


NIGIRI_POINTS = {Card.EGG: 1, Card.SALMON: 2, Card.SQUID: 3,
                 WASABI_EGG: 3, WASABI_SALMON: 6, WASABI_SQUID: 9}

def score_nigiri(played):
    return sum(played[i] * pts for i, pts in NIGIRI_POINTS.items())

def score_own(played: list[int]) -> int:
   
    return (score_tempura(played[Card.TEMPURA])
            + score_sashimi(played[Card.SASHIMI])
            + score_dumplings(played[Card.DUMPLING])
            + score_nigiri(played))

# comparitive scoring

def maki_icons(played):
    return played[Card.MAKI_1] + 2 * played[Card.MAKI_2] + 3 * played[Card.MAKI_3]

def score_maki(icons):

    points = [0] * len(icons)

    top = max(icons)

    # no maki
    if top == 0:
        return points

    # first place
    winners = [p for p, x in enumerate(icons) if x == top]
    for p in winners:
        points[p] = 6 // len(winners)

    # second place
    rest = [x for x in icons if 0 < x < top]

    if len(winners) == 1 and rest:
        second = max(rest)
        seconds = [p for p, x in enumerate(icons) if x == second]
        for p in seconds:
            points[p] = 3 // len(seconds)

    return points

def score_pudding(puddings):

    points = [0] * len(puddings)
    hi, lo = max(puddings), min(puddings)

    # same number of puddings for everyone
    if hi == lo:
        return points

    # first place
    most = [p for p, x in enumerate(puddings) if x == hi]
    for p in most:
        points[p] = 6 // len(most)

    # last place
    if len(puddings) > 2:
        fewest = [p for p, x in enumerate(puddings) if x == lo]
        for p in fewest:
            points[p] = -(6 // len(fewest))
    return points


def score_round(all_played):

    maki = score_maki([maki_icons(p) for p in all_played])
    
    return [score_own(p) + m for p, m in zip(all_played, maki)]