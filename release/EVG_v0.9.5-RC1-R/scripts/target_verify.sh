#!/bin/sh
# Run from /data/home/qnxuser/EVG_v0.9.3. No overwriting prior evidence.
set -u
out=${1:-target_v093_components_$(date +%Y%m%d_%H%M%S)}
if [ -e "$out" ]; then echo "Evidence directory already exists: $out"; exit 4; fi
mkdir "$out" || exit 4
failed=0
printf 'case,exit\n' > "$out/status.csv"
cksum bin/* > "$out/executable_cksum.txt" || exit 4
uname -a > "$out/target.txt"
run_case() {
    name=$1; shift
    "$@" > "$out/$name.txt" 2>&1
    rc=$?
    cat "$out/$name.txt"
    printf '%s,%s\n' "$name" "$rc" >> "$out/status.csv"
    echo "$name EXIT=$rc"
    if [ "$rc" -ne 0 ]; then failed=1; fi
}
for t in test_energy_v090 test_reference_vectors test_guardian test_guardian_time test_dispatch test_schedule_math test_allocation test_link test_v093; do
    run_case "$t" "./bin/$t"
done
if [ "$failed" -ne 0 ]; then echo "Component gate failed; runtime not started."; exit 1; fi
run_case allocation_compare ./bin/evg_allocation_compare "$out/paired_v091.csv" "$out/transition_v091.csv"
if [ "$failed" -ne 0 ]; then echo "Offline integration gate failed; runtime not started."; exit 1; fi
for mode in fixed optimized transition; do
    run_case "strict_$mode" ./bin/evg_qnx_rt_app --duration-sec 4 --scheduler rr --mode strict --allocation "$mode"
done
run_case diagnostic_transition ./bin/evg_qnx_rt_app --duration-sec 8 --scheduler rr --mode diagnostic --allocation transition
cat "$out/status.csv"
echo "Evidence directory: $out"
exit "$failed"
