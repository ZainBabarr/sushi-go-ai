import random
import pytest
from sushigo.cards import Card, WASABI_SALMON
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


@pytest.mark.parametrize("n_players", [2, 3, 4])   # 5 players needs chopsticks (see note)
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
    missing = next(c for c in range(11) if game.hands[0][c] == 0)
    with pytest.raises(ValueError):
        game.step([missing, game.legal_actions(1)[0]])