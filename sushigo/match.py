from sushigo.game import SushiGoGame
from sushigo.bots import RandomBot, GreedyBot

def play_game(bots, seed=None):
    
    game = SushiGoGame(len(bots), seed=seed)
    
    while not game.is_over():
        game.step([bot.act(game, p) for p, bot in enumerate(bots)])
    
    return game.winner(), game.scores


def play_match(bots, n_games=1000, seed=0):

    wins = [0] * len(bots)
    draws = 0
    totals = [0] * len(bots)

    for g in range(n_games):
        shift = g % len(bots)                    
        seated = bots[shift:] + bots[:shift]
        winner, scores = play_game(seated, seed=seed + g)

        for seat, score in enumerate(scores):
            totals[(seat + shift) % len(bots)] += score

        if winner is None:
            draws += 1

        else:
            wins[(winner + shift) % len(bots)] += 1

    return wins, draws, [t / n_games for t in totals]


if __name__ == "__main__":

    matchups = [
        ("Random vs Random", [RandomBot(1), RandomBot(2)]),
        ("Greedy vs Random", [GreedyBot(1), RandomBot(2)]),
        ("Greedy vs Greedy", [GreedyBot(1), GreedyBot(2)]),
    ]

    n = 1000
    for name, bots in matchups:
        wins, draws, avg = play_match(bots, n)
        print(f"{name}: wins {wins[0]}-{wins[1]} (draws {draws}) | "
              f"win rate {wins[0] / n:.1%} | avg score {avg[0]:.1f} vs {avg[1]:.1f}")