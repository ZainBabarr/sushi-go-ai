import random
import pytest
from sushigo.cards import Card, NUM_CARD_TYPES, WASABI_SALMON, WASABI_SQUID
from sushigo.game import SushiGoGame


def play_random_game(n_players, seed):
    game = SushiGoGame(n_players, seed=seed)
    rng = random.Random(seed)
    turns = 0
    while not game.is_over():
        actions = [rng.choice(game.legal_actions(p)) for p in range(n_players)]
        game.step(actions)
        turns += 1
    return game, turns


@pytest.mark.parametrize("n_players", [2, 3, 4, 5])
def test_full_random_game(n_players):
    game, turns = play_random_game(n_players, seed=1)
    hand_size = {2: 10, 3: 9, 4: 8, 5: 7}[n_players]
    assert turns == 3 * hand_size
    assert game.round == 3
    assert sum(game.puddings) <= 10


def test_pass_hands_goes_left():
    game = SushiGoGame(3, seed=0)
    game.hands = [["A"], ["B"], ["C"]]
    game._pass_hands()
    assert game.hands == [["C"], ["A"], ["B"]]   # player 0's hand went to player 1


def test_wasabi_then_salmon():
    game = SushiGoGame(2, seed=0)
    game._play_card(0, Card.WASABI)
    game.hands[0][Card.SALMON] += 1
    game._play_card(0, Card.SALMON)
    assert game.played[0][Card.WASABI] == 0
    assert game.played[0][WASABI_SALMON] == 1


def test_salmon_then_wasabi_not_tripled():
    game = SushiGoGame(2, seed=0)
    game.hands[0][Card.SALMON] += 1
    game.hands[0][Card.WASABI] += 1
    game._play_card(0, Card.SALMON)
    game._play_card(0, Card.WASABI)
    assert game.played[0][Card.SALMON] == 1
    assert game.played[0][Card.WASABI] == 1     # unused
    assert game.played[0][WASABI_SALMON] == 0


def test_illegal_action_raises():
    game = SushiGoGame(2, seed=0)
    missing = next(c for c in range(NUM_CARD_TYPES) if game.hands[0][c] == 0)
    with pytest.raises(ValueError):
        game.step([missing, game.legal_actions(1)[0]])


def give(game, player, cards):
    game.hands[player] = [0] * NUM_CARD_TYPES
    for c in cards:
        game.hands[player][c] += 1


def test_chopsticks_take_two_cards_and_go_back_in_the_hand():
    game = SushiGoGame(2, seed=0)
    game.played[0][Card.CHOPSTICKS] = 1
    give(game, 0, [Card.WASABI, Card.SQUID, Card.EGG])
    give(game, 1, [Card.EGG, Card.EGG, Card.EGG])
    game.step([(Card.WASABI, Card.SQUID), Card.EGG])
    assert game.played[0][WASABI_SQUID] == 1          # wasabi first, then squid on it
    assert game.played[0][Card.CHOPSTICKS] == 0
    assert game.hands[1] == [0] * 6 + [1] + [0] * 4 + [1]   # player 1 got egg + chopsticks
    assert sum(game.hands[0]) == sum(game.hands[1]) == 2    # hands stay the same size


def test_chopsticks_need_chopsticks_on_the_table():
    game = SushiGoGame(2, seed=0)
    give(game, 0, [Card.EGG, Card.SQUID])
    with pytest.raises(ValueError):
        game.step([(Card.EGG, Card.SQUID), game.legal_actions(1)[0]])


def test_chopsticks_pair_must_be_in_hand():
    game = SushiGoGame(2, seed=0)
    game.played[0][Card.CHOPSTICKS] = 1
    give(game, 0, [Card.EGG, Card.SQUID])
    with pytest.raises(ValueError):
        game.step([(Card.EGG, Card.EGG), game.legal_actions(1)[0]])   # only one egg


def test_random_games_with_chopsticks_finish():
    from sushigo.bots import RandomBot
    for n in (2, 5):
        game = SushiGoGame(n, seed=3)
        bots = [RandomBot(i) for i in range(n)]
        used = 0
        while not game.is_over():
            acts = [b.act(game, p) for p, b in enumerate(bots)]
            used += sum(isinstance(a, tuple) for a in acts)
            game.step(acts)
        assert used > 0
