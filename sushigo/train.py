"""Train an agent and log its win rates.

  python -m sushigo.train --opponent random --steps 300000
  python -m sushigo.train --opponent greedy --load models/vs_random --name curriculum
  python -m sushigo.train --opponent self --load models/best --reward round --mix greedy --name overnight
  python -m sushigo.train --players 3 --opponent random --name p3_random
"""
import argparse
import csv
import os
import time

import numpy as np
import torch
from sb3_contrib import MaskablePPO
from sb3_contrib.common.wrappers import ActionMasker
from stable_baselines3.common.callbacks import BaseCallback

from sushigo.bots import RandomBot, GreedyBot
from sushigo.env import SushiGoEnv
from sushigo.selfplay import ModelBot, SelfPlayPool

BOTS = {"random": RandomBot, "greedy": GreedyBot}


def make_opponents(opponent, n_players, seed=10_000):
    # "random"/"greedy" -> one bot per seat, a trained model -> one copy per seat,
    # a single bot object (like ModelBot) -> used as is (2 players)
    if hasattr(opponent, "act"):
        return [opponent]
    if isinstance(opponent, str):
        return [BOTS[opponent](seed + i) for i in range(n_players - 1)]
    return [ModelBot(opponent) for _ in range(n_players - 1)]


def evaluate(model, opponent, n_games=500, track_hands=True, seed=10_000, n_players=2):
    # play n_games with the agent always picking its best card
    # returns (win rate, average points ahead of the best opponent)
    env = SushiGoEnv(make_opponents(opponent, n_players, seed), track_hands=track_hands)
    wins, diffs = 0, []
    for g in range(n_games):
        obs, _ = env.reset(seed=seed + g)
        done = False
        while not done:
            action, _ = model.predict(obs, action_masks=env.action_masks(), deterministic=True)
            obs, _, done, _, info = env.step(action)
        wins += info["winner"] == 0
        diffs.append(info["scores"][0] - max(info["scores"][1:]))
    return wins / n_games, float(np.mean(diffs))


class TrainingCallback(BaseCallback):
    # runs during training: saves self-play snapshots and logs win rates to a CSV

    def __init__(self, path, eval_every, track_hands, n_players, ref=None, pool_models=None,
                 snapshot_every=None, snapshot_dir=None):
        super().__init__()
        self.path, self.eval_every, self.track_hands = path, eval_every, track_hands
        self.n_players, self.ref = n_players, ref
        self.pool_models = pool_models
        self.snapshot_every, self.snapshot_dir = snapshot_every, snapshot_dir
        self.start = time.time()

        cols = ["steps", "win_vs_random", "diff_vs_random", "win_vs_greedy", "diff_vs_greedy"]
        if ref:
            cols += ["win_vs_ref", "diff_vs_ref"]
        with open(path, "w", newline="") as f:
            csv.writer(f).writerow(cols)

    def _on_step(self):
        t = self.num_timesteps

        # self-play: freeze a copy of the agent and add it to the opponent pool
        if self.pool_models is not None and t % self.snapshot_every == 0:
            snap = os.path.join(self.snapshot_dir, f"step_{t}")
            self.model.save(snap)
            self.pool_models.append(MaskablePPO.load(snap))

        # test the agent and log the results
        if t % self.eval_every == 0:
            n = self.n_players
            wr, dr = evaluate(self.model, "random", 200, self.track_hands, n_players=n)
            wg, dg = evaluate(self.model, "greedy", 200, self.track_hands, n_players=n)
            row = [t, wr, dr, wg, dg]
            msg = f"vs random {wr:.0%} ({dr:+.1f})  vs greedy {wg:.0%} ({dg:+.1f})"
            if self.ref:
                wf, df = evaluate(self.model, self.ref, 200, self.track_hands, n_players=n)
                row += [wf, df]
                msg += f"  vs ref {wf:.0%} ({df:+.1f})"
            print(f"[{t:>8} steps | {(time.time() - self.start) / 60:5.1f} min] {msg}")
            with open(self.path, "a", newline="") as f:
                csv.writer(f).writerow(row)
        return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--players", type=int, choices=[2, 3, 4, 5], default=2)
    ap.add_argument("--opponent", choices=["random", "greedy", "self"], default="random")
    ap.add_argument("--steps", type=int, default=300_000)          # 1 step = 1 card picked
    ap.add_argument("--eval-every", type=int, default=20_000)
    ap.add_argument("--snapshot-every", type=int, default=50_000)  # self-play only
    ap.add_argument("--no-track", action="store_true")             # turn off hand memory
    ap.add_argument("--load")                                      # keep training an existing model
    ap.add_argument("--ref")                                       # model to compare against (default: --load)
    ap.add_argument("--name")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--reward", choices=["game", "round"], default="game")
    ap.add_argument("--mix", nargs="*", default=[])                # self-play: extra opponents to mix in
    ap.add_argument("--mix-prob", type=float, default=0.3)         # chance a seat uses a --mix opponent
    ap.add_argument("--threads", type=int, default=1)               # tiny network: 1 CPU thread is fastest
    args = ap.parse_args()
    torch.set_num_threads(args.threads)

    n = args.players
    track = not args.no_track
    name = args.name or f"vs_{args.opponent}" + ("" if track else "_notrack")
    os.makedirs("models", exist_ok=True)
    os.makedirs("logs", exist_ok=True)

    # opponents: plain bots, or self-play pools that all share one list of past versions
    pool_models = None
    if args.opponent == "self":
        pool_models = []
        fixed = [BOTS[m](args.seed) if m in BOTS else ModelBot(MaskablePPO.load(m), deterministic=False)
                 for m in args.mix]
        opponents = [SelfPlayPool(args.seed + i, fixed, args.mix_prob, models=pool_models)
                     for i in range(n - 1)]
    else:
        opponents = [BOTS[args.opponent](args.seed + i) for i in range(n - 1)]

    env = ActionMasker(SushiGoEnv(opponents, track_hands=track, reward=args.reward),
                       lambda e: e.action_masks())

    if args.load:
        model = MaskablePPO.load(args.load, env=env)   # fails if --players doesn't match the model
    else:
        model = MaskablePPO("MlpPolicy", env, seed=args.seed, verbose=0)

    # self-play starts with one frozen copy of the starting agent in the pool
    snapshot_dir = None
    if pool_models is not None:
        snapshot_dir = f"models/{name}_snapshots"
        os.makedirs(snapshot_dir, exist_ok=True)
        model.save(os.path.join(snapshot_dir, "start"))
        pool_models.append(MaskablePPO.load(os.path.join(snapshot_dir, "start")))

    ref_path = args.ref or args.load
    ref = MaskablePPO.load(ref_path) if ref_path else None

    callback = TrainingCallback(f"logs/{name}.csv", args.eval_every, track, n, ref,
                                pool_models, args.snapshot_every, snapshot_dir)
    model.learn(total_timesteps=args.steps, callback=callback, reset_num_timesteps=not args.load)
    model.save(f"models/{name}")

    # final check with more games
    wr, dr = evaluate(model, "random", 1000, track, n_players=n)
    wg, dg = evaluate(model, "greedy", 1000, track, n_players=n)
    msg = f"vs random {wr:.1%} ({dr:+.1f} pts) | vs greedy {wg:.1%} ({dg:+.1f} pts)"
    if ref:
        wf, df = evaluate(model, ref, 1000, track, n_players=n)
        msg += f" | vs ref {wf:.1%} ({df:+.1f} pts)"
    print(f"\nFinal ({n} players, 1000 games each): {msg}")
    print(f"Saved models/{name}.zip and logs/{name}.csv")


if __name__ == "__main__":
    main()
