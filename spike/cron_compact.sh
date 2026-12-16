#!/usr/bin/env bash
# Spike for #337: does a fired CronCreate whose prompt is `/compact Keep: ...`
# run Claude Code's built-in compaction, keeping the items in its summary?
# Runs on the host where `claude` is installed; prints one Result line.
set -u
dir=$(mktemp -d)
cd "$dir" || exit 2
keep='/compact Keep: the word PELICAN and the task id T-42'
fire=$(( ($(date +%s) / 60 + 3) * 60 ))  # a whole minute, 2-3 min ahead
[ $(( fire / 60 % 30 )) -eq 0 ] && fire=$(( fire + 60 ))  # :00/:30 may fire 90 s early
cron="$(date -d @$fire '+%-M %-H %-d %-m') *"
send() { jq -cn --arg m "$1" '{type:"user",message:{role:"user",content:$m}}' >&3; }
count() { grep -c "$1" out.jsonl; }
mkfifo in
claude -p --verbose --input-format stream-json --output-format stream-json \
  --allowedTools CronCreate < in > out.jsonl 2> err.txt &
pid=$!
exec 3> in  # held open so the session idles instead of exiting
send "Call CronCreate with cron \"$cron\", recurring false, durable false, prompt \"$keep\". Then reply only: scheduled."
# Stop once the fired turn completes, or 5 minutes past the fire time.
until [ "$(date +%s)" -ge $(( fire + 300 )) ] || ! kill -0 $pid 2>/dev/null ||
  jq -e 'select(.type=="command_lifecycle" and .state=="completed")' out.jsonl >/dev/null; do sleep 5; done
sid=$(jq -r 'select(.subtype=="init") | .session_id' out.jsonl | head -1)
tx=$(ls ~/.claude/projects/*/"$sid".jsonl)
fired=$(jq -c 'select(.type=="command_lifecycle" and .state=="started") | .wakeup_source' out.jsonl)
boundary=$(count '"compact_boundary"')
summary=$(jq -r 'select(.isCompactSummary==true) | .message.content | tostring' "$tx")
raw=$(jq -r 'select(.type=="user") | .message.content | strings' "$tx" | grep -c '^/compact')
# Control: the same session, sent `/compact` directly rather than by cron.
send "$keep"
for _ in $(seq 60); do [ "$(count '"compact_boundary"')" -gt "$boundary" ] && break; sleep 2; done
control=$(( $(count '"compact_boundary"') - boundary ))
exec 3>&-
sleep 5; kill $pid 2>/dev/null; wait $pid 2>/dev/null
echo "claude $(claude --version | cut -d' ' -f1); cron \"$cron\"; dir $dir; session $sid"
echo "CronCreate result: $(jq -r 'select(.type=="user") | .message.content[]? | .content? | strings' out.jsonl | head -1)"
echo "fired (wakeup_source): ${fired:-none}"
echo "after the fire: compact_boundary $boundary; summary has PELICAN $(grep -c PELICAN <<<"$summary"), T-42 $(grep -c T-42 <<<"$summary"); user text turns starting /compact: $raw"
echo "model reply to the fire: $(jq -r 'select(.type=="result") | .result' out.jsonl | sed -n 2p | head -c 300)"
echo "control, /compact sent directly: compact_boundary $control"
if [ -z "$fired" ]; then echo "Result: inconclusive (no cron fire seen)"
elif [ "$boundary" -gt 0 ] && grep -q PELICAN <<<"$summary" && grep -q T-42 <<<"$summary" && [ "$raw" -eq 0 ]
then echo "Result: yes"
else echo "Result: no"
fi
