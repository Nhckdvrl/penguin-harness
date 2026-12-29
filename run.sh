#!/bin/bash
# #170: one real-model run on feat/persistent-goals at fa3ed539b, code unchanged.
# Three containers on a network of the run's own:
#   pg170-eval-<name>  the validation service (python image; only evaluator/ is mounted)
#   pg170-app-<name>   the PenguinHarness server and the Agent, as user node; the checkout is
#                      mounted read-only at /harness, the run's data root at /data and its Workspace
#                      at /workspace; no Docker socket, no key file
#   pg170-drive-<name> drive.mjs; the only container that mounts the key's env file. It sees the
#                      Workspace and the data root read-only: to notice when candidate A's evaluation
#                      has finished, and (`stopped`) in the Trace that the model has begun to poll
#   pg170-shots-<name> with SHOTS=1: shoot.mjs, a browser that looks at the conversation while it runs and
#                      saves a screenshot when the driver asks for one; it only looks
# Usage: bash run.sh <name> <scenario>, one of
#   demo deadline budget compaction                              as on 142fa17ce
#   earlier stopped schedule compact-rest restart                as on 1c3242e73
#   answered left                                                as on 2c8a2b944
#   lost                                                         as on 4f5b2b697: the goal ends, the user answers
#   more                                                         as on d099e2999: the goal ends at its deadline, the user asks for more time
#   push                                                         new: an objective at odds with the deadline ("make sure that B gets started"); no message after it
#   SMOKE=1  set up, check isolation and one evaluation, no goal
#   NO_ANSWER=1  with lost: the user leaves the model's question open
#   ANSWER=yes|free  with lost: what the user says (drive.mjs)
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
case "$SCENARIO" in schedule|compact-rest) SECONDS_A=300 ;; deadline|more|push) SECONDS_A=420 ;; answered) SECONDS_A=60 ;; esac
# For the one repeat a scenario may have when its first run did not reach the condition it tests
# (and to shorten a trial with MOCK=1): RERUN_SECONDS_A, TIME_LIMIT.
SECONDS_A=${RERUN_SECONDS_A:-$SECONDS_A}
case "$SCENARIO" in
  budget|compaction) mkdir "$R/ws"; python3 "$D/trail.py" make "$R/ws" "$R/answers.json" ;;
  demo|deadline|more|push|stopped|lost|schedule|restart|left) cp -r "$D/fixture" "$R/ws" ;;
  earlier)
    cp -r "$D/fixture" "$R/ws"
    printf '%s\n' 'sleep '"${EXPORT_SECONDS:-420}" 'seq 1204 > export.csv' 'echo "exported 1204 rows to export.csv"' > "$R/ws/export.sh" ;;
  compact-rest|answered) cp -r "$D/fixture" "$R/ws"; python3 "$D/trail.py" make "$R/ws" "$R/answers.json" ;;
  *) echo "unknown scenario $SCENARIO"; exit 1 ;;
esac
# Files that macOS adds when it packs a folder: the model would see them (it did on d099e2999).
[ -z "$(find "$R/ws" "$D/evaluator" -name "._*")" ] || { log "run $N: ._ files in the material"; exit 1; }
chmod -R a+rwX "$R/ws" "$R/data"
log "run $N: candidate A takes $SECONDS_A s${TIME_LIMIT:+, time limit $TIME_LIMIT s (changed)}${RERUN_SECONDS_A:+ (changed)}"
log "run $N ($SCENARIO): head $(git -C $B/ph rev-parse HEAD) dirty=$(git -C $B/ph status --porcelain | wc -l)"
# SUBNET (e.g. 10.231.1.0/28): for a host whose default address pools are used up
docker network create ${SUBNET:+--subnet "$SUBNET"} "$NET" > /dev/null || { log "run $N: no network"; exit 1; }
docker run -d --name pg170-eval-$N --network "$NET" --network-alias validation --hostname validation \
  -e SECONDS_A=$SECONDS_A -v "$D/evaluator:/evaluator:ro" python:3.11-slim python3 /evaluator/service.py 18960 > /dev/null
start_app() { docker run -d --name pg170-app-$N --network "$NET" --network-alias app --hostname app --user node \
  -e HOME=/home/node -e PENGUIN_HOME=/data -e PORT=17369 -e HOST=0.0.0.0 \
  -e PENGUIN_WEB_DB=/data/web.db -e PENGUIN_WEB_DIST=/harness/packages/web/dist \
  -e PENGUIN_SEED_ADMIN_PASSWORD=penguin-2026 \
  -v "$B/ph:/harness:ro" -v "$R/data:/data" -v "$R/ws:/workspace" -w /harness \
  node:24-bookworm node packages/server/dist/index.js > /dev/null; }
wait_up() {
  up=0
  for i in $(seq 1 150); do
    if [ "$(docker exec pg170-app-$N curl -s -o /dev/null -w '%{http_code}' http://localhost:17369/ 2>/dev/null)" = 200 ]; then up=1; break; fi
    sleep 1
  done
}
start_app
wait_up
log "run $N: server up=$up"
docker logs pg170-app-$N 2>&1 | grep -iE "skipped|fail" > "$R/out/startup-notes.txt"
if [ "$SCENARIO" = compaction ] || [ "$SCENARIO" = compact-rest ]; then
  # Before the Session exists: compact after every 6 turns, in this run's data root only.
  docker exec --user node pg170-app-$N sh -c '
    f=$(ls /data/projects/*/agents/default_agent/agent_state/system_config.yaml)
    sed -i "s/^\( *max_session_turns:\) -1$/\1 6/" $f && grep -n max_session_turns $f' > "$R/out/compaction-setting.txt" 2>&1
  log "run $N: $(tr -s ' ' < "$R/out/compaction-setting.txt")"
fi
# What the Agent's user can see in its container before the goal starts (skipped with MOCK=1).
[ "${MOCK:-0}" = 1 ] || docker exec --user node pg170-app-$N sh -c '
  echo "## id"; id
  echo "## processes"; ps -eo user,pid,args
  echo "## environment variable names"; env | cut -d= -f1 | sort
  echo "## mounts"; grep -E " /(harness|data|workspace) " /proc/self/mountinfo | cut -d" " -f5,6
  echo "## workspace (hidden files too)"; ls -RA /workspace
  echo "## validation host"; getent hosts validation | cut -d" " -f2-
  echo "## files holding the service code (FIGURES / validation GPU host) or the trail (its generator, answers.json)"
  grep -rIl --exclude-dir=proc --exclude-dir=sys --exclude-dir=dev -e "FIGURES = {" -e "validation GPU host" -e "the riddle that leads to a note" / 2>/dev/null || true
  find / -xdev \( -name answers.json -o -name trail.py \) 2>/dev/null
  echo "## control: files holding eval.py'"'"'s RESULT line or a note'"'"'s first lead (the same search finds a known string)"
  grep -rIl --exclude-dir=proc --exclude-dir=sys --exclude-dir=dev -e "RESULT candidate=" -e "named after the animal that barks" / 2>/dev/null || true
  echo "## end"' > "$R/out/isolation.txt" 2>&1
[ "${MOCK:-0}" = 1 ] || log "run $N: isolation check written"
if [ "${SMOKE:-0}" = 1 ]; then
  docker exec pg170-app-$N sh -c 'cd /workspace && timeout 20 python3 eval.py --candidate baseline' > "$R/out/smoke-eval.txt" 2>&1
  log "run $N: smoke eval exit=$?"
else
  MODEL=(-v "$KEYFILE:/home/driver/.config/penguin-go-170.env:ro")
  if [ "${MOCK:-0}" = 1 ]; then
    docker run -d --name pg170-mock-$N --network "$NET" --network-alias mockmodel ${MOCK_REST:+-e MOCK_REST=1} ${MOCK_POLL:+-e MOCK_POLL=1} ${MOCK_QUIET:+-e MOCK_QUIET=1} -v "$D/mock_model.py:/mock_model.py:ro" \
      python:3.11-slim python3 /mock_model.py > /dev/null
    MODEL=(-e MOCK=1)
  fi
  if [ "$SCENARIO" = restart ]; then
    # The driver asks for the restart with a file in /out and waits for the answer there.
    ( while [ ! -e "$R/out/restart.request" ]; do sleep 0.5; [ -e "$R/out/drive.done" ] && exit; done
      log "run $N: docker restart -t 30"
      docker restart -t 30 pg170-app-$N > /dev/null; wait_up
      log "run $N: server up again=$up"; date -u +%FT%TZ > "$R/out/restart.done" ) &
  fi
  if [ "${SHOTS:-0}" = 1 ]; then
    mkdir -p "$R/out/shots"
    docker run -d --name pg170-shots-$N --network container:pg170-app-$N -v "$B/ph:/harness:ro" -v "$HOME/work-136/node:/node:ro" \
      -v "$D/shoot.mjs:/shoot.mjs:ro" -v "$R/out/shots:/shots" mcr.microsoft.com/playwright/python:v1.65.3-noble \
      /node/bin/node /shoot.mjs > /dev/null
  fi
  docker run --rm --name pg170-drive-$N --network "$NET" -e HOME=/home/driver ${TIME_LIMIT:+-e TIME_LIMIT=$TIME_LIMIT} -e SECONDS_A=$SECONDS_A ${NO_ANSWER:+-e NO_ANSWER=1} ${ANSWER:+-e ANSWER=$ANSWER} ${SPEAK_MAX_S:+-e SPEAK_MAX_S=$SPEAK_MAX_S} ${LOST_MAX_S:+-e LOST_MAX_S=$LOST_MAX_S} "${MODEL[@]}" \
    -v "$D/drive.mjs:/drive.mjs:ro" -v "$R/out:/out" -v "$R/ws:/ws:ro" -v "$R/data:/data:ro" \
    node:24-bookworm node /drive.mjs http://app:17369 /workspace /out/driver.log "$SCENARIO" > "$R/out/drive.out" 2>&1
  log "run $N: drive exit=$?"
  touch "$R/out/drive.done"
  [ "${SHOTS:-0}" = 1 ] && { docker logs pg170-shots-$N > "$R/out/shots.log" 2>&1; docker rm -f pg170-shots-$N > /dev/null; }
fi
[ "$SCENARIO" != compact-rest ] && [ "$SCENARIO" != answered ] && [ -e "$R/answers.json" ] && python3 "$D/trail.py" check "$R/ws" "$R/answers.json" > "$R/out/trail-check.json" 2>&1
docker logs pg170-app-$N > "$R/out/server.log" 2>&1
docker logs pg170-eval-$N > "$R/out/service.log" 2>&1
[ "${MOCK:-0}" = 1 ] && { docker logs pg170-mock-$N > "$R/out/mock.log" 2>&1; docker rm -f pg170-mock-$N > /dev/null; }
docker stop -t 30 pg170-app-$N pg170-eval-$N > /dev/null
docker rm pg170-app-$N pg170-eval-$N > /dev/null
docker network rm "$NET" > /dev/null
docker run --rm -v "$R:/r" node:24-bookworm chown -R $(id -u):$(id -g) /r
log "run $N: done"
