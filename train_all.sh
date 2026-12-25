#!/bin/bash
# Train the chopsticks agents from scratch: random -> greedy -> self-play (mixed with greedy).
#   ./train_all.sh 2 3        (player counts to train, one after another)
# Bigger STEPS = stronger agents. These defaults take about 30 min per player count.
set -e
STEPS_RANDOM=${STEPS_RANDOM:-300000}
STEPS_GREEDY=${STEPS_GREEDY:-700000}
STEPS_SELF=${STEPS_SELF:-600000}
for n in "$@"; do
  suffix=$([ "$n" = 2 ] && echo "" || echo "_${n}p")
  python -m sushigo.train --players $n --opponent random --steps $STEPS_RANDOM --eval-every 100000 --name cs${n}_random
  python -m sushigo.train --players $n --opponent greedy --load models/cs${n}_random --steps $STEPS_GREEDY --eval-every 100000 --name cs${n}_greedy
  python -m sushigo.train --players $n --opponent self --load models/cs${n}_greedy --reward round --mix greedy random --mix-prob 0.3 \
      --steps $STEPS_SELF --eval-every 100000 --snapshot-every 100000 --name cs${n}_self
  cp models/cs${n}_self.zip models/best${suffix}.zip
  echo "== $n players done -> models/best${suffix}.zip"
done
