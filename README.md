# Sushi Go! AI

Play the card game **Sushi Go!** in your browser against AI opponents trained with reinforcement learning, or online with friends.

**▶ Play it here: https://zainbabarr.github.io/sushi-go-ai/**

![A few turns of a 3-player game against the AI](demo.gif)

## Features

- **2 to 5 players.** Each table size has its own trained AI: 2, 3, 4 or 5 players.
- **Full rules, including chopsticks.** Swap chopsticks back into your hand to take two cards in one turn.
- **Move review.** At the end of a game, every pick you made is rated against the AI (Best, Good, Inaccuracy, Mistake or Blunder), with an accuracy score and an evaluation graph of who was ahead. The AI's own picks show how confident it was and what else it considered.
- **Online play.** Create a room, share the 4-letter code or link, and play with friends in real time. Empty seats are filled by AIs.
  - Each turn has a 25-second timer. If it runs out, a random card is played for you, so stalling never helps.
  - If someone leaves, an AI can take over their seat, and they can reclaim it when they come back.
  - The host can kick players from the waiting room and start rematches.
  - Late joiners can take a seat that started as an AI mid-game.
- **Runs entirely in the browser.** The neural networks run in plain JavaScript, so the site is static and free to host on GitHub Pages. Firebase is only used to pass picks between players.

## How the AI was trained

The AI is a [MaskablePPO](https://sb3-contrib.readthedocs.io/en/master/modules/ppo_mask.html) agent (PPO with invalid moves masked out) from Stable-Baselines3, trained in a custom Gymnasium environment built on the Python game engine in [`sushigo/`](sushigo).

**What the AI sees:**
- its hand and every player's played cards
- the cards it knows are in each opponent's hand, remembered as hands get passed around the table
- the round, everyone's puddings and scores, and how much of the round is left

**Chopsticks** make a turn up to two decisions: pick a card, then pick a second card or keep the chopsticks. The second decision is its own step, with the first card included in what the AI sees, so the network stays a simple "pick one action" policy.

**Training is a three-stage curriculum** (`train_all.sh`), run separately for each table size:

| Stage | Opponents | Steps |
|---|---|---|
| 1 | Random bots | 300k |
| 2 | Greedy bots (always take the card worth the most points right now) | 700k |
| 3 | Self-play against snapshots of itself, mixed with greedy and random bots 30% of the time | 600k |

**Results** after training, over 200 games at each table size (win = finishing 1st):

| Players | Win rate vs greedy bots | Points ahead of the best greedy bot | Win rate vs random bots |
|---|---|---|---|
| 2 | 100% | +21.3 | 100% |
| 3 | 99% | +18.1 | 99% |
| 4 | 96% | +15.8 | 97% |
| 5 | 96.5% | +12.9 | 88.5% |

On average, the AI beats the greedy bots in **98% of games**. Picking at random would win 1 in *n* games.

![Win rate against greedy bots during training, for 2 to 5 players](charts/training.png)

## Tech stack

| Part | Tools |
|---|---|
| Training | Python, PyTorch, Stable-Baselines3 (sb3-contrib MaskablePPO), Gymnasium, NumPy |
| Game in the browser | JavaScript (game engine and neural-network forward pass ported from Python), HTML, CSS, Web Audio for the sound |
| Online play | Firebase Realtime Database with anonymous sign-in |
| Hosting | GitHub Pages |

The JavaScript port is checked against the Python version: on 1,244 recorded decisions, both pick the same move every time.

## Project layout

```
sushigo/          the game in Python, plus training
  cards.py, game.py, scoring.py   rules and scoring
  bots.py         random and greedy baseline bots
  env.py          Gymnasium environment the AI trains in
  train.py        training and evaluation (MaskablePPO)
  selfplay.py     pool of past snapshots for self-play
  export_web.py   exports the trained networks to docs/data.js
docs/             the website (served by GitHub Pages)
  index.html      the whole interface
  engine.js       game engine and neural network in JavaScript
  online.js       online rooms (Firebase, or local tabs for testing)
  sound.js        synthesized sound effects and music
  data.js         the trained networks
tests/            pytest tests for the rules, scoring, bots and environment
logs/             win rates logged during training
train_all.sh      trains the AI for chosen table sizes
```

## Running it yourself

**Play locally:** serve the `docs` folder with any static server:

```bash
cd docs
python -m http.server 8000
```

Then open http://localhost:8000. To test online play without Firebase, add `?local=1` to the address and open it in several tabs; the tabs then talk to each other through browser storage.

**Train your own AI:**

```bash
pip install -r requirements.txt
./train_all.sh 2 3 4 5          # about 30 minutes per table size
python -m sushigo.export_web    # writes docs/data.js
pytest                          # run the tests
```

**Use your own Firebase project for online play:** create a Realtime Database, turn on anonymous sign-in, and put your web config in `docs/firebase-config.js`.

---

Sushi Go! is a game by Phil Walker-Harding, published by Gamewright. This is a fan project and is not affiliated with them.
