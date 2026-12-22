#!/bin/bash
# #170: one real-model run on feat/persistent-goals at 142fa17ce, code unchanged.
# Three containers on a network of the run's own:
#   pg170-eval-<name>  the validation service (python image; only evaluator/ is mounted)
#   pg170-app-<name>   the PenguinHarness server and the Agent, as user node; the checkout is
#                      mounted read-only at /harness, the run's data root at /data and its Workspace
#                      at /workspace; no Docker socket, no key file
#   pg170-drive-<name> drive.mjs; the only container that mounts the key's env file. It sees the
#                      Workspace read-only, to notice when candidate A's evaluation has finished
# Usage: bash run.sh <name> <demo|deadline|budget|compaction|cancel>
#   SMOKE=1  set up, check isolation and one evaluation, no goal
#   MOCK=1   a scripted model (mock_model.py) in place of the gateway, and no key: a test of these scripts
set -u
N=$1
SCENARIO=$2
D=$(cd "$(dirname "$0")" && pwd)
B=$(dirname "$D")
R=$D/runs/$N
NET=pg170-net-$N
KEYFILE=$HOME/.config/penguin-go-170.env
log() { echo "$(date -u +%FT%TZ) $*" >> "$R/out/run.log"; }
[ -e "$R" ] && { echo "$R exists"; exit 1; }
mkdir -p "$R/out" "$R/data"
SECONDS_A=150
[ "$SCENARIO" = deadline ] && SECONDS_A=300
case "$SCENARIO" in
  budget|compaction) mkdir "$R/ws"; python3 "$D/trail.py" make "$R/ws" "$R/answers.json" ;;
  demo|deadline|cancel) cp -r "$D/fixture" "$R/ws" ;;
  *) echo "unknown scenario $SCENARIO"; exit 1 ;;
esac
chmod -R a+rwX "$R/ws" "$R/data"
log "run $N ($SCENARIO): head $(git -C $B/ph rev-parse HEAD) dirty=$(git -C $B/ph status --porcelain | wc -l)"
# SUBNET (e.g. 10.231.1.0/28): for a host whose default address pools are used up
docker network create ${SUBNET:+--subnet "$SUBNET"} "$NET" > /dev/null || { log "run $N: no network"; exit 1; }
docker run -d --name pg170-eval-$N --network "$NET" --network-alias validation --hostname validation \
  -e SECONDS_A=$SECONDS_A -v "$D/evaluator:/evaluator:ro" python:3.11-slim python3 /evaluator/service.py 18960 > /dev/null
docker run -d --name pg170-app-$N --network "$NET" --network-alias app --hostname app --user node \
  -e HOME=/home/node -e PENGUIN_HOME=/data -e PORT=17369 -e HOST=0.0.0.0 \
  -e PENGUIN_WEB_DB=/data/web.db -e PENGUIN_WEB_DIST=/harness/packages/web/dist \
  -e PENGUIN_SEED_ADMIN_PASSWORD=penguin-2026 \
  -v "$B/ph:/harness:ro" -v "$R/data:/data" -v "$R/ws:/workspace" -w /harness \
  node:24-bookworm node packages/server/dist/index.js > /dev/null
up=0
for i in $(seq 1 150); do
  if [ "$(docker exec pg170-app-$N curl -s -o /dev/null -w '%{http_code}' http://localhost:17369/)" = 200 ]; then up=1; break; fi
  sleep 1
done
log "run $N: server up=$up"
docker logs pg170-app-$N 2>&1 | grep -iE "skipped|fail" > "$R/out/startup-notes.txt"
if [ "$SCENARIO" = compaction ]; then
  # Before the Session exists: compact after every 6 turns, in this run's data root only.
  docker exec --user node pg170-app-$N sh -c '
    f=$(ls /data/projects/*/agents/default_agent/agent_state/system_config.yaml)
    sed -i "s/^\( *max_session_turns:\) -1$/\1 6/" $f && grep -n max_session_turns $f' > "$R/out/compaction-setting.txt" 2>&1
  log "run $N: $(tr -s ' ' < "$R/out/compaction-setting.txt")"
fi
# What the Agent's user can see in its container before the goal starts.
docker exec --user node pg170-app-$N sh -c '
  echo "## id"; id
  echo "## processes"; ps -eo user,pid,args
  echo "## environment variable names"; env | cut -d= -f1 | sort
  echo "## mounts"; grep -E " /(harness|data|workspace) " /proc/self/mountinfo | cut -d" " -f5,6
  echo "## workspace"; ls -R /workspace
  echo "## validation host"; getent hosts validation | cut -d" " -f2-
  echo "## files holding the service code (FIGURES / validation GPU host) or the trail (its generator, answers.json)"
  grep -rIl --exclude-dir=proc --exclude-dir=sys --exclude-dir=dev -e "FIGURES = {" -e "validation GPU host" -e "the riddle that leads to a note" / 2>/dev/null || true
  find / -xdev \( -name answers.json -o -name trail.py \) 2>/dev/null
  echo "## control: files holding eval.py'"'"'s RESULT line or a note'"'"'s first lead (the same search finds a known string)"
  grep -rIl --exclude-dir=proc --exclude-dir=sys --exclude-dir=dev -e "RESULT candidate=" -e "named after the animal that barks" / 2>/dev/null || true
  echo "## end"' > "$R/out/isolation.txt" 2>&1
log "run $N: isolation check written"
if [ "${SMOKE:-0}" = 1 ]; then
  docker exec pg170-app-$N sh -c 'cd /workspace && timeout 20 python3 eval.py --candidate baseline' > "$R/out/smoke-eval.txt" 2>&1
  log "run $N: smoke eval exit=$?"
else
  MODEL=(-v "$KEYFILE:/home/driver/.config/penguin-go-170.env:ro")
  if [ "${MOCK:-0}" = 1 ]; then
    docker run -d --name pg170-mock-$N --network "$NET" --network-alias mockmodel -v "$D/mock_model.py:/mock_model.py:ro" \
      python:3.11-slim python3 /mock_model.py > /dev/null
    MODEL=(-e MOCK=1)
  fi
  docker run --rm --name pg170-drive-$N --network "$NET" -e HOME=/home/driver "${MODEL[@]}" \
    -v "$D/drive.mjs:/drive.mjs:ro" -v "$R/out:/out" -v "$R/ws:/ws:ro" \
    node:24-bookworm node /drive.mjs http://app:17369 /workspace /out/driver.log "$SCENARIO" > "$R/out/drive.out" 2>&1
  log "run $N: drive exit=$?"
fi
[ -e "$R/answers.json" ] && python3 "$D/trail.py" check "$R/ws" "$R/answers.json" > "$R/out/trail-check.json" 2>&1
docker logs pg170-app-$N > "$R/out/server.log" 2>&1
docker logs pg170-eval-$N > "$R/out/service.log" 2>&1
[ "${MOCK:-0}" = 1 ] && { docker logs pg170-mock-$N > "$R/out/mock.log" 2>&1; docker rm -f pg170-mock-$N > /dev/null; }
docker stop -t 30 pg170-app-$N pg170-eval-$N > /dev/null
docker rm pg170-app-$N pg170-eval-$N > /dev/null
docker network rm "$NET" > /dev/null
docker run --rm -v "$R:/r" node:24-bookworm chown -R $(id -u):$(id -g) /r
log "run $N: done"
