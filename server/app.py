"""Web API for playing Sushi Go! against trained agents (2-4 players).

Run locally:  uvicorn server.app:app --reload
Then open:    http://localhost:8000        (API docs: /docs)

Models, one per player count (a 2-player agent can't play 4-player games):
  models/best.zip      2 players
  models/best_3p.zip   3 players
  models/best_4p.zip   4 players
Only player counts with a model file are offered on the page.

Seats: you are seat 1. Hands pass left (seat i -> seat i+1), so you pass to
seat 2 and receive from seat 0. Every AI decides BEFORE any card is applied,
so no AI ever sees your pick (or each other's) for the current turn.
"""
import os
import time
import uuid

import numpy as np
import torch
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sb3_contrib import MaskablePPO

from sushigo.cards import Card, NUM_CARD_TYPES, WASABI_EGG, WASABI_SALMON, WASABI_SQUID
from sushigo.env import SushiGoEnv
from sushigo.game import add_to_played
from sushigo.scoring import maki_icons, score_maki, score_own

MODEL_FILES = {2: "models/best.zip", 3: "models/best_3p.zip", 4: "models/best_4p.zip"}
MAX_GAMES = 500                 # games kept in memory at once
GAME_TTL = 2 * 60 * 60          # forget games idle for 2 hours
YOU = 1

models = {n: MaskablePPO.load(path, device="cpu")
          for n, path in MODEL_FILES.items() if os.path.exists(path)}
app = FastAPI(title="Sushi Go! AI")

# Card names come from the enum, so the page always matches cards.py's numbering.
CARD_NAMES = {int(c): c.name for c in Card}
CARD_NAMES.update({WASABI_EGG: "WASABI_EGG", WASABI_SALMON: "WASABI_SALMON", WASABI_SQUID: "WASABI_SQUID"})


class FixedBot:
    """Plays whatever card it's told to. Used for every seat except seat 0:
    the server picks all cards first (yours from the browser, the AIs' from
    the model), then the env applies them together."""

    def __init__(self):
        self.next_card = None

    def act(self, game, player):
        return self.next_card


class Session:
    def __init__(self, n_players):
        self.n = n_players
        self.model = models[n_players]
        self.bots = [FixedBot() for _ in range(n_players - 1)]       # seats 1..n-1
        self.env = SushiGoEnv(self.bots)
        self.env.reset(seed=int(np.random.randint(2**31)))
        self.round_results = []
        self.last_used = time.time()


games: dict[str, Session] = {}


# ----------------------------------------------------------------- helpers

def ai_move(s: Session, seat: int):
    """An AI's pick plus its probability for every card (illegal cards = 0)."""
    obs_t, _ = s.model.policy.obs_to_tensor(s.env.obs_for(seat))
    with torch.no_grad():
        dist = s.model.policy.get_distribution(obs_t, action_masks=s.env.action_masks(seat))
        probs = dist.distribution.probs[0].cpu().numpy()
    return int(np.argmax(probs)), probs      # argmax = what deterministic=True picks


def seat_name(n, seat):
    """AIs are numbered in passing order from you: AI 1 gets your hand."""
    if seat == YOU:
        return "You"
    if n == 2:
        return "AI"
    return f"AI {(seat - YOU) % n}"


def state(s: Session):
    g, n = s.env.game, s.n
    players = []
    for seat in range(n):
        players.append({
            "seat": seat,
            "name": seat_name(n, seat),
            "is_you": seat == YOU,
            "played": g.played[seat],
            "score": g.scores[seat],
            "puddings": g.puddings[seat],
            "round_points": score_own(g.played[seat]),
            "maki": maki_icons(g.played[seat]),
            "hand_size": sum(g.hands[seat]),
            "hand": g.hands[seat],                     # the page hides AI hands unless you reveal them
            "known": s.env.known[YOU][seat],           # what YOU can know from passing
        })
    winner = g.winner() if g.is_over() else None
    return {
        "n_players": n,
        "you": YOU,
        "round": g.round,
        "hand": g.hands[YOU],
        "players": players,
        "round_results": s.round_results,
        "over": g.is_over(),
        "winner": None if not g.is_over() else ("draw" if winner is None else seat_name(n, winner)),
    }


def get_session(game_id):
    s = games.get(game_id)
    if s is None:
        raise HTTPException(404, "Game not found (it may have expired). Start a new game.")
    s.last_used = time.time()
    return s


def cleanup():
    now = time.time()
    for gid in [g for g, s in games.items() if now - s.last_used > GAME_TTL]:
        del games[gid]
    while len(games) >= MAX_GAMES:
        del games[min(games, key=lambda g: games[g].last_used)]


# --------------------------------------------------------------------- API

class NewGameRequest(BaseModel):
    players: int = 2


class PlayRequest(BaseModel):
    game_id: str
    card: int


@app.get("/api/info")
def info():
    return {"cards": CARD_NAMES, "players": sorted(models), "num_card_types": NUM_CARD_TYPES}


@app.post("/api/new_game")
def new_game(req: NewGameRequest):
    if req.players not in models:
        raise HTTPException(400, f"No trained model for {req.players} players.")
    cleanup()
    gid = uuid.uuid4().hex
    games[gid] = Session(req.players)
    return {"game_id": gid, "state": state(games[gid])}


@app.get("/api/state/{game_id}")
def get_state(game_id: str):
    return state(get_session(game_id))


@app.post("/api/play")
def play(req: PlayRequest):
    s = get_session(req.game_id)
    env, g, n = s.env, s.env.game, s.n
    if g.is_over():
        raise HTTPException(400, "Game is over.")
    if not 0 <= req.card < NUM_CARD_TYPES or g.hands[YOU][req.card] == 0:
        raise HTTPException(400, "You don't have that card.")

    # 1. every AI decides from the current position (simultaneous picks)
    picks, thinking = {YOU: req.card}, {}
    for seat in range(n):
        if seat == YOU:
            continue
        hand_before = g.hands[seat].copy()
        card, probs = ai_move(s, seat)
        picks[seat] = card
        thinking[seat] = [{"card": c, "count": hand_before[c], "p": float(probs[c])}
                          for c in range(NUM_CARD_TYPES) if hand_before[c] > 0]

    # 2. remember this round's final tables for the summary (the game clears them)
    round_before = g.round
    scores_before = list(g.scores)
    final_played = []
    for seat in range(n):
        p = g.played[seat].copy()
        add_to_played(p, picks[seat])
        final_played.append(p)

    # 3. apply all picks at once
    for seat in range(1, n):
        s.bots[seat - 1].next_card = picks[seat]
    env.step(picks[0])

    round_end = None
    if g.is_over() or g.round != round_before:
        maki = score_maki([maki_icons(p) for p in final_played])
        round_end = {"round": round_before, "players": []}
        for seat in range(n):
            own = score_own(final_played[seat])
            gained = g.scores[seat] - scores_before[seat]
            round_end["players"].append({
                "seat": seat, "played": final_played[seat], "own": own, "maki": maki[seat],
                "pudding": gained - own - maki[seat],          # only non-zero after round 3
                "total": gained,
            })
        s.round_results.append(round_end)

    return {
        "state": state(s),
        "turn": {
            "picks": {str(seat): card for seat, card in picks.items()},
            "thinking": {str(seat): t for seat, t in thinking.items()},
        },
        "round_end": round_end,
    }


# ------------------------------------------------------- serve the web page

STATIC = os.path.join(os.path.dirname(__file__), "static")
app.mount("/static", StaticFiles(directory=STATIC), name="static")      # icons


@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC, "index.html"))


@app.get("/favicon.ico")
def favicon():
    return FileResponse(os.path.join(STATIC, "icon-32.png"))
