#!/bin/sh
# Reproduces, without a model: what a running Task is told when it reaches its token budget, or after a
# compaction, states the usage as of the end of the PREVIOUS Task. Run from a checkout of 142fa17ce.
#   sh repro_usage.sh <checkout>
H=$1/plugins/goal/hooks; D=$(mktemp -d); S=session-x; mkdir -p "$D/scratchpad/$S" "$D/traces"
T=$D/traces/${S}_001.jsonl; P=$D/scratchpad/$S
ask() { printf "%s" "$1" | node "$H/start.mjs"; }
ask "{\"hook\":\"user_prompt\",\"session_id\":\"$S\",\"scratchpad_dir\":\"$P\",\"prompt\":\"Do it.\",\"budget\":16000,\"persistent\":true}" > /dev/null
# the running Task: one request that has used 16,500 uncached tokens so far
cat > "$T" <<J
{"timestamp":"2026-12-22T12:00:00.000Z","type":"session_meta","payload":{"session_id":"$S"}}
{"timestamp":"2026-12-22T12:00:00.100Z","type":"event_msg","payload":{"type":"task_begin"}}
{"timestamp":"2026-12-22T12:00:05.000Z","type":"event_msg","payload":{"type":"token_usage","session":{"cache_read":0,"cache_write":16000,"output":500,"total":16500},"request":{"cache_read":0,"cache_write":16000,"output":500,"total":16500}}}
J
for a in restate limit; do
  echo "== $a"
  ask "{\"hook\":\"user_prompt\",\"session_id\":\"$S\",\"trace_path\":\"$T\",\"scratchpad_dir\":\"$P\",\"action\":\"$a\",\"limit\":\"budget\"}" |
    node -e "const c=JSON.parse(require(\"fs\").readFileSync(0)).context||\"\";console.log(c.split(\"\n\").filter(l=>/reached its|just compacted|Tokens used|tokens_used/.test(l)).join(\"\n\"))"
done
rm -rf "$D"
