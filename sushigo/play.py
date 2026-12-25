"""Play Sushi Go! against a trained agent in the terminal.

Run:  python -m sushigo.play                     (uses models/best.zip)
      python -m sushigo.play --model models/track
"""
import argparse

from sb3_contrib import MaskablePPO

from sushigo.cards import Card, WASABI_EGG, WASABI_SALMON, WASABI_SQUID
from sushigo.env import SushiGoEnv, KEEP
from sushigo.scoring import score_own, maki_icons

NAMES = {c: c.name.replace("_", " ").title() for c in Card}
NAMES.update({WASABI_EGG: "Egg on Wasabi", WASABI_SALMON: "Salmon on Wasabi",
              WASABI_SQUID: "Squid on Wasabi"})


def show_cards(counts):
    items = [f"{NAMES[i]} x{n}" for i, n in enumerate(counts) if n > 0]
    return ", ".join(items) if items else "(nothing)"


class HumanBot:
    """You! Same .act() interface as the other bots, but asks the keyboard."""

    def act(self, game, player):
        print("\n" + "-" * 60)
        print(f"Round {game.round} | Score: You {game.scores[player]}  AI {game.scores[0]}")
        print(f"AI has played:  {show_cards(game.played[0])}")
        print(f"  (round so far: {score_own(game.played[0])} pts, maki {maki_icons(game.played[0])})")
        print(f"You've played:  {show_cards(game.played[player])}")
        print(f"  (round so far: {score_own(game.played[player])} pts, maki {maki_icons(game.played[player])})")
        print(f"Puddings: You {game.puddings[player]}  AI {game.puddings[0]}")
        options = game.legal_actions(player)
        print("\nYour hand:")
        for i, c in enumerate(options, 1):
            print(f"  {i}. {NAMES[c]} x{game.hands[player][c]}")
        first = self.ask(options, "Pick a number: ")
        if not game.can_use_chopsticks(player):
            return first
        hand = game.hands[player].copy()
        hand[first] -= 1
        rest = [c for c in range(len(hand)) if hand[c] > 0]
        print("\nUse chopsticks for a second card? (0 = no)")
        for i, c in enumerate(rest, 1):
            print(f"  {i}. {NAMES[c]}")
        second = self.ask(rest, "Pick a number: ", allow_zero=True)
        return first if second is None else (first, second)

    def ask(self, options, prompt, allow_zero=False):
        while True:
            choice = input(prompt).strip()
            if allow_zero and choice == "0":
                return None
            if choice.isdigit() and 1 <= int(choice) <= len(options):
                return options[int(choice) - 1]
            print("Not an option, try again.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="models/best")
    args = ap.parse_args()

    model = MaskablePPO.load(args.model)
    env = SushiGoEnv([HumanBot()])            # AI is seat 0, you are seat 1
    obs, _ = env.reset()
    done = False
    while not done:
        round_before = env.game.round
        action, _ = model.predict(obs, action_masks=env.action_masks(), deterministic=True)
        action = int(action)
        asking = env.pending is not None          # this was the chopsticks question
        if not asking:
            first = action
        obs, _, done, _, info = env.step(action)
        if env.pending is not None:
            continue                              # AI still has to decide on chopsticks
        msg = f"\n>>> AI picked: {NAMES[first]}"
        if asking and action != KEEP:
            msg += f" + {NAMES[action]} (chopsticks)"
        print(msg)
        if done or env.game.round != round_before:
            print(f"\n=== End of round {round_before} | You {env.game.scores[1]}  AI {env.game.scores[0]} ===")

    you, ai = info["scores"][1], info["scores"][0]
    print("\n" + "=" * 60)
    print(f"FINAL (pudding included): You {you}  AI {ai}")
    print({None: "It's a draw!", 1: "You win!", 0: "The AI wins."}[info["winner"]])


if __name__ == "__main__":
    main()
