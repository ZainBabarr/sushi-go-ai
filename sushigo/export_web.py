"""Export the trained models so the game can run in a web browser.

  python -m sushigo.export_web

Writes docs/data.js: the card setup from cards.py plus each model's two networks:
  policy  picks cards (what the AI plays, and how the move review rates your picks)
  value   predicts how far ahead you'll finish (the review's evaluation graph)
docs/engine.js runs the same game and networks in JavaScript, so no Python
server is needed (free hosting on GitHub Pages).
"""
import json
import os

import torch
from sb3_contrib import MaskablePPO

from sushigo.cards import Card, NUM_CARD_TYPES, PLAYED_SIZE, HAND_SIZE, DECK_COUNTS
from sushigo.cards import WASABI_EGG, WASABI_SALMON, WASABI_SQUID
from sushigo.game import NUM_ROUNDS
from sushigo.env import KEEP

MODELS = {2: "models/best.zip", 3: "models/best_3p.zip", 4: "models/best_4p.zip", 5: "models/best_5p.zip"}
OUT = "docs/data.js"


def network_layers(modules):
    # Linear -> Tanh -> Linear -> Tanh -> Linear, as plain lists of numbers
    layers = []
    for m in modules:
        if isinstance(m, torch.nn.Linear):
            # 6 decimals keeps the AI's choices identical and halves the file size
            layers.append({"w": m.weight.detach().cpu().double().numpy().round(6).tolist(),
                           "b": m.bias.detach().cpu().double().numpy().round(6).tolist()})
        elif not isinstance(m, torch.nn.Tanh):
            raise ValueError(f"engine.js only knows Linear and Tanh layers, found {m}")
    return layers


def main(models=MODELS, out=OUT):
    data = {
        # card names in cards.py's order, so the browser uses the same numbers
        "names": [Card(i).name for i in range(NUM_CARD_TYPES)],
        "deck_counts": [DECK_COUNTS[Card(i)] for i in range(NUM_CARD_TYPES)],
        "hand_size": {str(n): s for n, s in HAND_SIZE.items()},
        "played_size": PLAYED_SIZE,
        "wasabi_slots": {"EGG": WASABI_EGG, "SALMON": WASABI_SALMON, "SQUID": WASABI_SQUID},
        "rounds": NUM_ROUNDS,
        "keep": KEEP,          # the "keep my chopsticks" action
        "models": {},
    }
    for n, path in models.items():
        if os.path.exists(path):
            p = MaskablePPO.load(path, device="cpu").policy
            data["models"][str(n)] = {
                "policy": network_layers(list(p.mlp_extractor.policy_net) + [p.action_net]),
                "value": network_layers(list(p.mlp_extractor.value_net) + [p.value_net]),
            }
            print(f"exported {path} ({n} players)")
    data["players"] = sorted(int(n) for n in data["models"])

    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w") as f:
        f.write("// Written by sushigo/export_web.py. Don't edit by hand.\n")
        f.write("window.SUSHI_DATA = " + json.dumps(data) + ";\n")
    print(f"wrote {out} ({os.path.getsize(out) // 1024} KB)")


if __name__ == "__main__":
    main()
