"""Export the trained models so the game can run in a web browser.

  python -m sushigo.export_web

Writes docs/data.js: the card setup from cards.py plus each model's network
weights. docs/engine.js reads it and runs the same game and the same networks
in JavaScript, so no Python server is needed (free hosting on GitHub Pages).
"""
import json
import os

import torch
from sb3_contrib import MaskablePPO

from sushigo.cards import Card, NUM_CARD_TYPES, PLAYED_SIZE, HAND_SIZE, DECK_COUNTS
from sushigo.cards import WASABI_EGG, WASABI_SALMON, WASABI_SQUID
from sushigo.game import NUM_ROUNDS

MODELS = {2: "models/best.zip", 3: "models/best_3p.zip", 4: "models/best_4p.zip"}
OUT = "docs/data.js"


def network_layers(model):
    # the part of the network that picks cards: Linear -> Tanh -> Linear -> Tanh -> Linear
    policy = model.policy
    modules = list(policy.mlp_extractor.policy_net) + [policy.action_net]
    layers = []
    for m in modules:
        if isinstance(m, torch.nn.Linear):
            # 6 decimals keeps the AI's choices identical and halves the file size
            layers.append({"w": m.weight.detach().cpu().double().numpy().round(6).tolist(),
                           "b": m.bias.detach().cpu().double().numpy().round(6).tolist()})
        elif not isinstance(m, torch.nn.Tanh):
            raise ValueError(f"engine.js only knows Linear and Tanh layers, found {m}")
    return layers


def main():
    data = {
        # card names in cards.py's order, so the browser uses the same numbers
        "names": [Card(i).name for i in range(NUM_CARD_TYPES)],
        "deck_counts": [DECK_COUNTS[Card(i)] for i in range(NUM_CARD_TYPES)],
        "hand_size": {str(n): s for n, s in HAND_SIZE.items()},
        "played_size": PLAYED_SIZE,
        "wasabi_slots": {"EGG": WASABI_EGG, "SALMON": WASABI_SALMON, "SQUID": WASABI_SQUID},
        "rounds": NUM_ROUNDS,
        "models": {},
    }
    for n, path in MODELS.items():
        if os.path.exists(path):
            data["models"][str(n)] = network_layers(MaskablePPO.load(path, device="cpu"))
            print(f"exported {path} ({n} players)")
    data["players"] = sorted(int(n) for n in data["models"])

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        f.write("// Written by sushigo/export_web.py. Don't edit by hand.\n")
        f.write("window.SUSHI_DATA = " + json.dumps(data) + ";\n")
    print(f"wrote {OUT} ({os.path.getsize(OUT) // 1024} KB)")


if __name__ == "__main__":
    main()
