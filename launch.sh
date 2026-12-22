#!/bin/bash
# Runs the given "<name>:<scenario>" pairs one after another, reading the gateway balance (free) before
# the first and after each. Stops when CNY 3 has been spent since balance.log began, when a run's driver
# fails, or when a goal ends as aborted.
# Usage: bash launch.sh demo1:demo deadline:deadline ...
cd "$(dirname "$0")"
spent() { awk 'NF >= 4 && $NF == "CNY" { if (!n++) first = $(NF-1); last = $(NF-1) } END { printf "%.6f", first - last }' balance.log; }
python3 balance.py "before $1" >> balance.log || exit 1
for x in "$@"; do
  n=${x%%:*}
  bash run.sh "$n" "${x##*:}"
  sleep 10
  python3 balance.py "after $n" >> balance.log || exit 1
  echo "$(date -u +%FT%TZ) $n done, spent so far CNY $(spent)" >> launch.log
  if awk -v s="$(spent)" 'BEGIN { exit !(s >= 3) }'; then echo "STOP: CNY 3 reached" >> launch.log; exit 1; fi
  grep -q "drive exit=0" "runs/$n/out/run.log" || { echo "STOP: the driver of $n failed" >> launch.log; exit 1; }
  if grep -q "goal: aborted" "runs/$n/out/driver.log"; then echo "STOP: $n was aborted" >> launch.log; exit 1; fi
done
echo "ALL DONE $*" >> launch.log
