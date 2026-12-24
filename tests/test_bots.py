from sushigo.cards import Card, NUM_CARD_TYPES
from sushigo.game import SushiGoGame
from sushigo.bots import RandomBot, GreedyBot
from sushigo.match import play_game


def set_hand(game, player, cards):
    game.hands[player] = [0] * NUM_CARD_TYPES
    for c in cards:
        game.hands[player][c] += 1


def test_bots_finish_games():
    for bots in ([RandomBot(0), RandomBot(1)], [GreedyBot(0), RandomBot(1)]):
        winner, scores = play_game(bots, seed=0)
        assert len(scores) == 2


def test_greedy_completes_tempura_pair():
    game = SushiGoGame(2, seed=0)
    game.played[0][Card.TEMPURA] = 1
    set_hand(game, 0, [Card.TEMPURA, Card.EGG, Card.PUDDING])
    assert GreedyBot(0).act(game, 0) == Card.TEMPURA      # +5 beats egg's +1


def test_greedy_uses_wasabi():
    game = SushiGoGame(2, seed=0)
    game.played[0][Card.WASABI] = 1
    set_hand(game, 0, [Card.SQUID, Card.SALMON, Card.DUMPLING])
    assert GreedyBot(0).act(game, 0) == Card.SQUID        # 9 on wasabi