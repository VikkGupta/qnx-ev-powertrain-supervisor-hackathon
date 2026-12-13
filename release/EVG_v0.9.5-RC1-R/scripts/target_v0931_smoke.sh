#!/bin/sh
# Run from release directory. Never overwrite evidence.
set -u
out=${1:-target_v0931_smoke1}
[ ! -e "$out" ] || exit 4
mkdir "$out" || exit 4
uname -a > "$out/target.txt"
cksum bin/* > "$out/executable_cksum.txt" || exit 4
printf 'case,exit\n' > "$out/status.csv"
run_case(){ name=$1; shift; "$@" > "$out/$name.txt" 2>&1; rc=$?; cat "$out/$name.txt"; printf '%s,%s\n' "$name" "$rc" >> "$out/status.csv"; echo "$name EXIT=$rc"; [ "$rc" -eq 0 ]; }
run_case components ./bin/test_v0931 || exit 1
run_case legacy ./bin/evg_qnx_rt_app --duration-sec 4 --scheduler rr --mode strict --allocation optimized --batch-log "$out/legacy.csv" || exit 1
# S12 U3 changes the rear coefficient at t=36 s; 45s includes 9s after event.
run_case extended ./bin/evg_qnx_rt_app --duration-sec 45 --scheduler rr --mode strict --allocation optimized --drive 12 --uncertainty 3 --batch-log "$out/extended.csv" || exit 1
cat "$out/status.csv"
