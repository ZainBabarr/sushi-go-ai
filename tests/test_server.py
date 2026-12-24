"""Plays full games through the web API. Needs trained models in models/."""
import os

import pytest

pytest.importorskip("fastapi")
if not os.path.exists("models/best.zip"):
    pytest.skip("no models/best.zip", allow_module_level=True)

from fastapi.testclient import TestClient
from server.app import app

client = TestClient(app)
PLAYER_COUNTS = client.get("/api/info").json()["players"]
HAND = {2: 10, 3: 9, 4: 8}


def first_card(hand):
    return next(c for c, n in enumerate(hand) if n > 0)


@pytest.mark.parametrize("n", PLAYER_COUNTS)
def test_full_game_through_api(n):
    r = client.post("/api/new_game", json={"players": n}).json()
    gid, st = r["game_id"], r["state"]
    assert st["n_players"] == n and len(st["players"]) == n
    assert sum(st["hand"]) == HAND[n]
    turns = 0
    while not st["over"]:
        body = client.post("/api/play", json={"game_id": gid, "card": first_card(st["hand"])}).json()
        st = body["state"]
        turns += 1
        picks, thinking = body["turn"]["picks"], body["turn"]["thinking"]
        assert len(picks) == n and len(thinking) == n - 1
        for seat, opts in thinking.items():                      # each AI plays its top choice
            assert max(opts, key=lambda o: o["p"])["card"] == picks[seat]
        if body["round_end"]:
            for p in body["round_end"]["players"]:
                assert sum(p["played"]) + sum(p["played"][11:14]) == HAND[n]
    assert turns == 3 * HAND[n]
    assert len(st["round_results"]) == 3
    for p in st["players"]:                                       # scoreboard adds up
        total = sum(r["players"][p["seat"]]["total"] for r in st["round_results"])
        assert total == p["score"]


def test_rejects_card_not_in_hand():
    r = client.post("/api/new_game", json={"players": 2}).json()
    missing = next(c for c, n in enumerate(r["state"]["hand"]) if n == 0)
    assert client.post("/api/play", json={"game_id": r["game_id"], "card": missing}).status_code == 400


def test_unknown_game():
    assert client.post("/api/play", json={"game_id": "nope", "card": 0}).status_code == 404


def test_card_names_cover_played_slots():
    names = client.get("/api/info").json()["cards"]
    assert len(names) == 14 and "WASABI" in names.values() and "PUDDING" in names.values()
