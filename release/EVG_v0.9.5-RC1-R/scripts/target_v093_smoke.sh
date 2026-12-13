#!/bin/sh
# Run from /data/home/qnxuser/EVG_v0.9.3. Never overwrite evidence.
set -u
out=${1:-target_v093_smoke1}
[ ! -e "$out" ] || exit 4
mkdir "$out" || exit 4
uname -a > "$out/target.txt"
cksum bin/* > "$out/executable_cksum.txt" || exit 4
printf 'case,exit\n' > "$out/status.csv"
run_case(){ name=$1; shift; "$@" > "$out/$name.txt" 2>&1; rc=$?; cat "$out/$name.txt"; printf '%s,%s\n' "$name" "$rc" >> "$out/status.csv"; echo "$name EXIT=$rc"; [ "$rc" -eq 0 ]; }
run_case components ./bin/test_v093 || exit 1
run_case nominal ./bin/evg_qnx_rt_app --duration-sec 4 --scheduler rr --mode strict --allocation optimized --batch-log "$out/nominal.csv" || exit 1
run_case dynamic ./bin/evg_qnx_rt_app --duration-sec 12 --scheduler rr --mode strict --allocation optimized --drive 1 --uncertainty 3 --batch-log "$out/dynamic.csv" || exit 1
cat "$out/status.csv"
