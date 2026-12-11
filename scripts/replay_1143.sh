#!/usr/bin/env bash
# Reproduce the 1143 acceptance: short-time triplet calibration, the chosen
# duty span, same-flash pairing hold/reissue, and the gap field change.
# Python 3.11 standard library only.
set -euo pipefail
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"
export PYTHONPATH="$ROOT/src"
RUN="$ROOT/run"

echo "== 1/3 unit, archive, optical, dispatch, release and new boundary tests =="
python3 -B -m unittest discover -s tests -p 'test_*.py'

echo "== 2/3 self-checking acceptance gate (isolated fresh room) =="
GATE_ROOM=$(mktemp -d /tmp/scribe-1143-gate-XXXXXX)
"$RUN" --room "$GATE_ROOM/acceptance" acceptance | python3 -c '
import json,sys
d=json.load(sys.stdin)
assert d["ok"] is True, d
assert d["duty"]["chosen_span"] == 1
assert d["duty"]["calibration"]["reel-rush"]["1"]["jitter"] == "1/3"
assert d["duty"]["calibration"]["reel-refurb"]["1"]["jitter"] == "4"
assert d["duty"]["chosen_delivery"]["offset"] == "7"
assert d["flash"]["hold"] == "flash-mismatch"
assert d["flash"]["replay_identical"] is True
assert d["flash"]["offset"] == "7"
assert d["gap"]["pending_state"] == "missing-capture"
assert d["gap"]["continued_offset"] == "15"
assert d["gap"]["ticks_by_job"] == {"rush":[1,2],"refurb":[2,3]}
print("acceptance gate exact-value assertions passed")
'

echo "== 3/3 manual dual-ledger duty CLI chain (archive room -> station room) =="
CLI_ROOM=$(mktemp -d /tmp/scribe-1143-cli-XXXXXX)
"$RUN" --room "$CLI_ROOM/proof" register examples/acceptance/duty-layout.json >/dev/null
"$RUN" --room "$CLI_ROOM/proof" take duty1143 examples/acceptance/duty-rush-cal.json >/dev/null
"$RUN" --room "$CLI_ROOM/proof" take duty1143 examples/acceptance/duty-refurb-cal.json >/dev/null
"$RUN" --room "$CLI_ROOM/proof" duty-plan duty1143 | python3 -c '
import json,sys
d=json.load(sys.stdin)
assert d["chosen_span"] == 1, d
assert [c["span"] for c in d["comparison"]] == [1,2]
print("duty-plan: urgent-first chooses span 1")
'
"$RUN" --room "$CLI_ROOM/proof" duty-issue duty1143 >/dev/null
"$RUN" --room "$CLI_ROOM/proof" export duty1143 "$CLI_ROOM/pass.json" >/dev/null
"$RUN" --room "$CLI_ROOM/station" install "$CLI_ROOM/pass.json" >/dev/null
"$RUN" --room "$CLI_ROOM/station" capture duty1143 edge-1 examples/acceptance/duty-rush-edge-1.json >/dev/null
"$RUN" --room "$CLI_ROOM/station" capture duty1143 datum-1 examples/acceptance/duty-rush-datum-1.json >/dev/null
"$RUN" --room "$CLI_ROOM/station" seal examples/acceptance/duty-rush-seal.json | python3 -c '
import json,sys
d=json.load(sys.stdin)
o=d["outcome"]
assert o["state"] == "sealed" and o["offset"] == "7", o
assert o["window"] == {"first":1,"last":1,"due":1,"fits":True}, o["window"]
assert all(p["same_flash"] for p in o["pairs"])
print("CLI duty seal: rush cell 1 edge 10 - datum 3 = offset 7")
'
"$RUN" --room "$CLI_ROOM/station" verify-slip duty1143 duty-rush-seal | python3 -c '
import json,sys
d=json.load(sys.stdin)
assert d["sealed"] and d["agrees"] and d["continuous"] is True, d
print("verify-slip agrees and ticks are continuous")
'

echo
echo "ALL 1143 REPLAYS PASSED"
echo "gate room: $GATE_ROOM"
echo "cli room:  $CLI_ROOM"
