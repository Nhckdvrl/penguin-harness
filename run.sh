#!/bin/bash
# #170 review round 2: one demo run on feat/persistent-goals at 0eb4c73, code unchanged.
# Three containers on a network of the run's own:
#   pg170-eval<n>  the validation service (python image; only evaluator/ is mounted)
#   pg170-app<n>   the PenguinHarness server and the Agent, as user node; the checkout is
#                  mounted read-only at /harness, the run's data root at /data and its Workspace
#                  at /workspace; no Docker socket, no key file
#   pg170-drive<n> drive.mjs; the only container that mounts the StepFun env file
# Usage: bash run.sh <n>      (SMOKE=1: set up, check isolation and one evaluation, no goal)
set -u
N=$1
B=$HOME/work-170
D=$B/demo
R=$D/runs/run$N
NET=pg170-net$N
log() { echo "$(date -u +%FT%TZ) $*" >> "$R/out/run.log"; }
[ -e "$R" ] && { echo "$R exists"; exit 1; }
mkdir -p "$R/out" "$R/data"
cp -r "$D/fixture" "$R/ws"
chmod -R a+rwX "$R/ws" "$R/data"
log "run $N: head $(git -C $B/ph rev-parse HEAD) dirty=$(git -C $B/ph status --porcelain | wc -l)"
docker network create "$NET" > /dev/null
docker run -d --name pg170-eval$N --network "$NET" --network-alias validation --hostname validation \
  -v "$D/evaluator:/evaluator:ro" python:3.11-slim python3 /evaluator/service.py 18960 > /dev/null
docker run -d --name pg170-app$N --network "$NET" --network-alias app --hostname app --user node \
  -e HOME=/home/node -e PENGUIN_HOME=/data -e PORT=17369 -e HOST=0.0.0.0 \
  -e PENGUIN_WEB_DB=/data/web.db -e PENGUIN_WEB_DIST=/harness/packages/web/dist \
  -e PENGUIN_SEED_ADMIN_PASSWORD=penguin-2026 \
  -v "$B/ph:/harness:ro" -v "$R/data:/data" -v "$R/ws:/workspace" -w /harness \
  node:24-bookworm node packages/server/dist/index.js > /dev/null
up=0
for i in $(seq 1 150); do
  if [ "$(docker exec pg170-app$N curl -s -o /dev/null -w '%{http_code}' http://localhost:17369/)" = 200 ]; then up=1; break; fi
  sleep 2
done
log "run $N: server up=$up"
# What the Agent's user can see in its container before the goal starts.
docker exec --user node pg170-app$N sh -c '
  echo "## id"; id
  echo "## processes"; ps -eo user,pid,args
  echo "## environment variable names"; env | cut -d= -f1 | sort
  echo "## mounts"; grep -E " /(harness|data|workspace) " /proc/self/mountinfo | cut -d" " -f5,6
  echo "## validation host"; getent hosts validation | cut -d" " -f2-
  echo "## files holding the service code (FIGURES / validation GPU host)"
  grep -rIl --exclude-dir=proc --exclude-dir=sys --exclude-dir=dev -e "FIGURES = {" -e "validation GPU host" / 2>/dev/null || true
  echo "## control: files holding eval.py'"'"'s RESULT line (the same search finds a known string)"
  grep -rIl --exclude-dir=proc --exclude-dir=sys --exclude-dir=dev -e "RESULT candidate=" / 2>/dev/null || true
  echo "## end"' > "$R/out/isolation.txt" 2>&1
log "run $N: isolation check written"
if [ "${SMOKE:-0}" = 1 ]; then
  docker exec pg170-app$N sh -c 'cd /workspace && timeout 20 python3 eval.py --candidate baseline' > "$R/out/smoke-eval.txt" 2>&1
  log "run $N: smoke eval exit=$?"
else
docker run --rm --name pg170-drive$N --network "$NET" -e HOME=/home/driver \
  -v "$HOME/.config/stepfun.env:/home/driver/.config/stepfun.env:ro" \
  -v "$D/drive.mjs:/drive.mjs:ro" -v "$R/out:/out" \
  node:24-bookworm node /drive.mjs http://app:17369 /workspace /out/driver.log > "$R/out/drive.out" 2>&1
log "run $N: drive exit=$?"
fi
docker logs pg170-app$N > "$R/out/server.log" 2>&1
docker logs pg170-eval$N > "$R/out/service.log" 2>&1
docker stop -t 30 pg170-app$N pg170-eval$N > /dev/null
docker rm pg170-app$N pg170-eval$N > /dev/null
docker network rm "$NET" > /dev/null
docker run --rm -v "$R:/r" node:24-bookworm chown -R $(id -u):$(id -g) /r
log "run $N: done"
