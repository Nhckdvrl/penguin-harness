#!/bin/sh
# Shows, without a model, the usage a running Task is told when it reaches its token budget and after a
# compaction. At 142fa17ce it is the usage as of the end of the PREVIOUS Task (0 here). From 6a2a797d8 on
# it is what the server counts, which the server sends as `tokens_used`; 142fa17ce ignores that field.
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
  ask "{\"hook\":\"user_prompt\",\"session_id\":\"$S\",\"trace_path\":\"$T\",\"scratchpad_dir\":\"$P\",\"action\":\"$a\",\"limit\":\"budget\",\"tokens_used\":16500}" |
    node -e "const c=JSON.parse(require(\"fs\").readFileSync(0)).context||\"\";console.log(c.split(\"\n\").filter(l=>/reached its|just compacted|Tokens used|tokens_used/.test(l)).join(\"\n\"))"
done
rm -rf "$D"
