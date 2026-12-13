"""Independent raw trace checks. Original V6 verdict is stored separately."""
import csv
import json
import math
import re
import statistics

from rvc01 import BINARIES, BY_ID, FILES, SOURCE, TOLERANCES, identity, read

PERIOD = 10_000_000
LEASE = 100_000_000
PARAMETERS = "df0c748355970f6d7e641e910b36e78e1ba2f126a9860e6e779020f216e74449"


def integer(value):
    if not re.fullmatch(r"[0-9]{1,20}", str(value), re.ASCII) or int(value) >= 2**64:
        raise ValueError(f"Invalid unsigned field: {value!r}")
    return int(value)


def real(value):
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("Non-finite measurement")
    return result


def keyed(path):
    with path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream, strict=True)
        if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError(f"Invalid header: {path.name}")
        result = {}
        for row in reader:
            slot = integer(row["slot"])
            if None in row or None in row.values() or slot <= (next(reversed(result)) if result else 0):
                raise ValueError(f"Duplicate/out-of-order/malformed slot: {path.name}:{slot}")
            result[slot] = row
        return result


def summary(runtime, prefix):
    matches = [line[len(prefix):] for line in runtime.splitlines() if line.startswith(prefix)]
    if len(matches) != 1:
        raise ValueError(f"Missing/ambiguous runtime summary: {prefix}")
    return {key: real(value) for key, value in re.findall(r"([a-zA-Z_]+)=([^\s]+)", matches[0])}


def rank(values, fraction):
    return sorted(values)[max(0,math.ceil(len(values)*fraction)-1)] if values else None


def compatible(demand, source):
    if min(abs(demand), abs(source)) <= 5:
        return max(abs(demand), abs(source)) <= 5 and demand * source >= 0
    return demand * source > 0 and abs(demand-source) <= 50 + .05*abs(source) + 1e-10


def audit(directory, job, *, custody=True):
    try:
        if custody:
            trace = read(directory/"trace_manifest.json")
            if trace["status"] != "VERIFIED" or set(trace["files"]) != set(FILES):
                raise ValueError("Trace custody not verified")
            for name in FILES:
                record = trace["files"][name]
                if identity(directory/name) != record["local"] or record["local"] != record["remote"]:
                    raise ValueError(f"Trace custody digest mismatch: {name}")
            if job.case=="T06":
                peer = read(directory.parent/"peer_launch_01.json")
                if peer["argv"][-4:]!=["--fault","M2","--seed","731"]:
                    raise ValueError("Recorded M2 peer launch/seed mismatch")
            tag = trace["completion_marker"]
            exit_code = integer(trace["exit"])
            console = (directory/"ssh_console.txt").read_text(encoding="utf-8")
            if (not re.fullmatch(r"RC1R_DONE_[0-9a-f]{24}",tag)
                    or not re.search(r"(?m)^"+re.escape(tag)+rf":{exit_code}\s*$",console)
                    or exit_code != integer((directory/"exit.txt").read_text().strip())):
                raise ValueError("Completion marker and exit evidence disagree")
        return recompute(directory, job)
    except (OSError, KeyError, TypeError, ValueError, ArithmeticError, csv.Error) as exc:
        return {"result": "INCOMPLETE", "runtime": "UNKNOWN", "issues": [str(exc)], "metrics": {}}


def recompute(directory, job):
    issues, metrics = [], {}
    def check(predicate, message):
        if not predicate:
            issues.append(message)
    m = read(directory/"meta.json")
    original_path = directory/"audit.json"
    original = read(original_path)["result"] if original_path.is_file() else None
    s = integer(m["session"])
    expected = BINARIES[job.binary]
    check((m["case"], m.get("variant"), m["seconds"], m["drive"], m["uncertainty"]) ==
          (job.case, job.variant, job.seconds, job.drive, 3), "Scenario metadata differs")
    check(m.get("requested_priority") == 22 and (not s) == (job.peer == "none"), "Priority/session differs")
    check((m["expected_binary"]["sha256"], m["expected_binary"]["bytes"]) == expected, "Unexpected candidate identity")
    check(m.get("source_manifest_sha256") == SOURCE, "Source manifest identity differs")
    check(not m.get("coordinator_error") and not m.get("collection_errors"), "Coordinator/collection error")
    rc = integer((directory/"exit.txt").read_text().strip())
    if "remote_shell_exit" in m:
        check(rc == m["remote_shell_exit"], "Shell marker/exit.txt disagree")
    runtime = (directory/"runtime.txt").read_text(encoding="utf-8")
    wake_test = job.case == "T05"
    variant = "wake-test; capacity=60" if wake_test else "endurance; capacity=600" if job.case == "L180" else "release; capacity=60"
    required = [
        f"Drive scenario {job.drive}; uncertainty 3 ",
        "Scheduler: SCHED_FIFO, priority: 22", "Timer backend: qnx-hrt",
        "HRT tolerance request accepted: 10000 ns ",
        "Runtime identity: uid=1000 euid=1000 gid=1000 egid=1000",
        "Run mode: STRICT (stop on first full-period late release or batch overrun).",
        f"RC1 runtime variant: {variant} s", f"Parameter artifact SHA-256: {PARAMETERS}",
        f"Starting {job.seconds*100} OS cycles; each cycle performs 10 x 1 ms plant steps.",
        "Allocation scenario: optimized; in-process baseline; NO live JEV" if not s else
        "Allocation scenario: live; UDP advisory, independent of control authority",
    ]
    for line in required:
        check(any(x == line or line.endswith(" ") and x.startswith(line) for x in runtime.splitlines()),
              f"Runtime setting missing: {line}")
    if s:
        check(any(x.startswith("JEV peer ") and x.endswith(f" session={s}") for x in runtime.splitlines()),
              "Runtime peer session differs")
    model = next((x for x in runtime.splitlines() if x.startswith("Plant API model: ")), None)
    check(model == "Plant API model: 0.9.0-energy-synthetic | API v2", "Plant identity differs")
    batch, timing = (keyed(directory/name) for name in ("batches.csv", "timing.csv"))
    if not timing or not batch:
        raise ValueError("Empty trace")
    check(set(batch) <= set(timing), "Batch with no timing slot")
    check(list(timing) == list(range(1, len(timing)+1)), "Release grid has missing slots")
    origin = integer(next(iter(timing.values()))["deadline_ns"])
    responses, wakes, failed, used, fallback = [], [], [], set(), set()
    executed = advised = horizons = binding = 0
    last = None
    rows = []
    observed_files = m.get("logs", [])
    expected_files = [] if not s else ["advisor1.jsonl", "advisor2.jsonl"] if job.case == "T02" else ["advisor1.jsonl"]
    check(observed_files == expected_files, "Peer segment inventory differs")
    segments = {}
    for name in expected_files:
        with (directory/name).open(encoding="utf-8") as file:
            segments[name] = [json.loads(line) for line in file]
        check(bool(segments[name]), f"Empty peer segment: {name}")
        rows.extend(segments[name])
    by_source = {}
    for row in rows:
        source = integer(row["source"])
        check(source > 0 and integer(row["session"]) == s and source not in by_source and not row.get("error"),
              f"Bad peer identity or duplicate source {source}")
        by_source[source] = row
    if job.optimizer:
        check(m["optimizer"] == "fast" and all(x.get("optimizer") == "fast" for x in rows), "Fast optimizer not confirmed")
    valid = {src: x for src, x in by_source.items()
             if x.get("kind", "valid") == "valid" and not x["dropped"] and x["status"] == 1}
    def join(src, seq, acquired, demand, beta=None):
        row = valid.get(src)
        return bool(row and integer(row["seq"]) == seq and integer(row["stamp"]) == acquired
                    and compatible(demand, real(row["demand"]))
                    and (beta is None or abs(real(row["beta"])-beta) <= 1e-12))
    for slot, t in timing.items():
        release, wake, decision, committed_gate, gate, finish, steps, complete, okay, valid_time = (
            integer(t[k]) for k in ("deadline_ns","wake_ns","decision_ns","last_committed_gate_ns",
                                    "last_gate_ns","finish_ns","steps","completed","wait_ok","timing_valid"))
        prefix = f"Slot {slot}: "
        check(integer(t["schema"]) == 1 and integer(t["session"]) == s and
              origin > 0 and release == origin+(slot-1)*PERIOD and not integer(t["skipped_after"]),
              prefix+"session, release grid or skipped slots")
        check(complete in (0,1) and okay in (0,1) and valid_time in (0,1) and steps <= 10,
              prefix+"invalid timing flags or steps")
        if okay and wake > 0:
            wakes.append(wake-release)
            check(wake >= release, prefix+"early wake")
        if complete:
            check(not failed and okay == valid_time == 1 and steps == 10 and
                  release <= wake <= decision <= committed_gate <= gate <= finish < release+PERIOD
                  and not integer(t["gate_flags"]) and not integer(t["wait_error"])
                  and integer(t["jitter_valid"]) == int(slot>1) and integer(t["elapsed_ns"])>0,
                  prefix+"completed chronology/deadline or invalid timing sample")
            if valid_time and finish > 0:
                responses.append(finish-release)
        else:
            failed.append(slot)
            check(not finish and (steps > 0 or not committed_gate), prefix+"inconsistent failed slot")
        r = batch.get(slot)
        if r is None:
            check(not steps and not complete and not decision and not gate, prefix+"missing dispatched batch")
            continue
        a, expired, ac, rec, dispatch, seq, src, horizon = (integer(r[k]) for k in
            ("advised_steps","expired_steps","acquired_ns","receipt_ns","last_dispatch_ns","seq","source","horizon_reject"))
        demand, beta, f, rear = (real(r[k]) for k in ("demand_nm","beta","front_nm","rear_nm"))
        check(integer(r["steps"]) == steps and integer(r["decision_ns"]) == decision and
              ac == integer(t["acquired_ns"]) and rec == integer(t["receipt_ns"]) and
              a <= steps and expired == 0 and horizon in (0,1), prefix+"batch/timing join or inhibition")
        end = release+PERIOD
        if steps:
            check(release <= wake <= decision <= dispatch == committed_gate <= gate and dispatch < end,
                  prefix+"committed gate chronology")
            for key in ("chemical_j","wheel_j","vx_mps","pos_m","max_error_nm"):
                real(r[key])
            wheel = (f+rear)*9*(.97 if demand >= 0 else 1/.97)
            check(abs(f) <= 150+1e-8 and abs(rear) <= 180+1e-8 and abs(wheel) <= abs(demand)+1e-8
                  and wheel*demand >= -1e-8 and 0 <= beta <= 1, prefix+"sampled authority")
            executed += steps
            advised += a
            last = r
            if (job.case == "T07" and a == 10 and beta in (0,1) and abs(demand)>1400 and
                    abs(f+rear)>1e-9 and abs(f/(f+rear)-beta)>.05 and abs(wheel-demand)<=1e-7):
                binding += 1
        if src or seq or ac or rec or a:
            check(bool(s and src and seq and not horizon and 0 < ac <= rec <= decision < end and
                       end-ac <= LEASE and end-rec <= LEASE and join(src,seq,ac,demand,beta)),
                  prefix+"selected lease/source fails full-slot acceptance")
            if a:
                used.add(src)
                check(decision <= dispatch < end and dispatch-ac <= LEASE and dispatch-rec <= LEASE,
                      prefix+"dispatch lease expired")
        elif steps:
            fallback.add(slot)
        rs, ro, ra, rr = (integer(r[k]) for k in ("rejected_seq","rejected_source","rejected_acquired_ns","rejected_receipt_ns"))
        if horizon:
            horizons += 1
            check(not src and not seq and beta == .5 and 0 < ra <= rr <= decision < end and
                  decision-ra <= LEASE and decision-rr <= LEASE and (end-ra > LEASE or end-rr > LEASE)
                  and join(ro,rs,ra,demand), prefix+"horizon reject cannot be reconstructed")
            if job.case == "T09":
                check(real(r["max_error_nm"]) <= 1e-8, prefix+"rejected slot tracking error")
        else:
            check(not (rs or ro or ra or rr), prefix+"unflagged reject fields")
    completed = sum(integer(x["completed"]) == 1 for x in timing.values())
    planned = job.seconds*100
    expected_stop = bool(wake_test and rc and completed == 100 and executed == 1000 and failed == [101]
                         and len(timing) == 101 and len(batch) == 100 and wakes and wakes[-1] >= PERIOD
                         and integer(timing[101]["wait_ok"]) == 1 and integer(timing[101]["decision_ns"]) == 0
                         and "RC1_TEST_WAKE_INJECTION slot=101" in runtime and "stopping without catch-up" in runtime)
    if wake_test:
        check(expected_stop, "Expected wake-test stop predicates failed")
    else:
        check(rc == 0 and completed == planned and executed == planned*10 and not failed and
              "RUNTIME BENCHMARK COMPLETED" in runtime, "Strict completion failed")
    lease = summary(runtime, "RC1 lease summary:")
    check(lease.get("horizon_rejects") == horizons and lease.get("lease_gate_inhibits") == 0 and
          lease.get("lease_nonzero_attempts") == 0, "Runtime lease counter mismatch")
    alloc = summary(runtime, "Allocation summary:")
    check(alloc["max_authority_excess_nm"] <= 1e-8 and alloc["mode"] == (3 if s else 1),
          "Runtime authority/mode mismatch")
    energy = summary(runtime, "Energy ")
    chemical = real(last["chemical_j"])/3600 if last else None
    wheel_wh = real(last["wheel_j"])/3600 if last else None
    balance = abs(energy["net_Wh"] - sum(energy[k] for k in
                 ("wheel_Wh","motor_loss_Wh","gear_loss_Wh","battery_loss_Wh","aux_Wh")))
    check(chemical is not None and abs(chemical-energy["net_Wh"]) <= 1e-7 and
          abs(wheel_wh-energy["wheel_Wh"]) <= 1e-7 and energy["steps"] == executed and balance < 1e-5,
          "Energy endpoint/count/balance mismatch")
    link = summary(runtime, "JEV summary:") if s else {}
    if s:
        check(bool(used) and link["sent"] == planned//5 and link["send_failed"] == 0 and
              link["expired_steps"] == 0 and link["received"] == link["accepted"]+link["rejected"],
              "JEV cadence, usage or accounting")
    else:
        check(not (used or advised or rows) and "JEV summary:" not in runtime, "Standalone used network advice")
    if job.case in {"T01","T02","T09"}:
        check(alloc["shortfall_steps"] == 0, "S01 fault-run torque shortfall")
    if job.case in {"N24","L180"}:
        times = [integer(x["optimizer_ns"])/1e6 for x in rows]
        metrics.update(mean_advisor_ms=statistics.mean(times) if times else None, p99_advisor_ms=rank(times,.99))
        check(bool(times and metrics["mean_advisor_ms"] <= 10 and metrics["p99_advisor_ms"] < 50)
              and advised >= .9*planned*10, "Coverage/optimizer performance target")
    if job.case == "N24":
        points = [(integer(x["model_ns"]), real(x["adaptive"]["rear"]["a"]),
                   bool(x["adaptive"]["rear"]["measurement_trusted"]), real(x["adaptive"]["rear"]["excitation"]))
                  for x in rows]
        settled = next((t for t,a,trust,_ in points if t >= 8_000_000_000 and trust and abs(a-.18)<=.01), None)
        before = [a for t,a,_,_ in points if t < 8_000_000_000]
        if points and before:
            t, estimate, trust, excitation = points[-1]
            metrics.update(rear_initial=before[0], rear_final=estimate, rear_final_error=abs(estimate-.18),
                           rear_final_trusted=trust, rear_final_excitation=excitation,
                           rear_first_within_target_s=(settled-8_000_000_000)/1e9 if settled is not None else None,
                           rear_truth_step_s=8, rear_truth_before=.065, rear_truth_after=.18,
                           rear_response_observed=estimate > before[-1] and any(t>=8_000_000_000 and trust for t,_,trust,_ in points),
                           rear_final_target_met=trust and abs(estimate-.18)<=.01)
            check(metrics["rear_response_observed"], "Rear coefficient response not demonstrated")
        else:
            check(False, "Missing adaptation samples around U3 step")
    if job.case == "T02":
        events = m.get("restart_events", [])
        check(len(events) == 2, "Two actual restart events required")
        if len(events) == 2 and all(segments.values()):
            kill, restart = events
            prior, after = segments.values()
            low, high = integer(kill["last_source"]), integer(restart["first_source"])
            delta = integer(restart["host_monotonic_ns"])-integer(kill["host_monotonic_ns"])
            check(kill["event"] == "kill" and restart["event"] == "restart" and kill["pid"] != restart["pid"]
                  and kill["exit"] != 0 and delta >= 1_500_000_000 and low == prior[-1]["source"]
                  and high == after[0]["source"] and prior[-1]["model_ns"] >= 10_000_000_000
                  and high > low+11 and set(range(low+11,high)) <= fallback
                  and any(x<=low for x in used) and any(x>=high for x in used), "Restart/fallback/recovery")
            metrics.update(restart_gap_ms=delta/1e6, restart_events=events)
    if job.case == "T04":
        injections = [x for x in rows if x.get("kind") == job.variant and not x["dropped"] and x.get("packet_hex")]
        check(bool(injections) and not any(x.get("kind") not in {"valid","withheld",job.variant} for x in rows)
              and link["rejected"] >= len(injections) and link["accepted"] == len(valid)
              and any(420<=x<800 for x in fallback) and any(x>=801 for x in used), "Malformed variant/rejection/recovery")
        metrics["injected_packets"] = len(injections)
    if job.case == "T09":
        check(horizons > 0 and sum(x.get("kind")=="withheld" for x in rows)>200,
              "NOT_DEMONSTRATED: real lease-horizon stimulus/rejection absent")
    if job.case == "T07":
        check(binding > 0 and {real(x["beta"]) for x in rows} >= {0,1}, "Binding extreme split not demonstrated")
        metrics["binding_samples"] = binding
    if job.case == "T06":
        diagnostics = [x["adaptive"] for x in rows]
        invalid = [d for d in diagnostics if d["measurement_valid"] is False or d["bus_bad"] >= 20]
        check(bool(diagnostics) and all(len(d["axle_weights"]) == 2 and all(real(w)==0 for w in d["axle_weights"])
              for d in invalid), "Missing diagnostics or untrusted measurement affected weights")
        metrics.update(invalid_or_untrusted_samples=len(invalid), fault_profile="M2", fault_seed=731,
                       fault_profile_basis="Pinned V6 T06 invocation; raw JSONL does not encode seed")
    if job.case == "T01":
        dropped = [integer(x["source"]) for x in rows if x["dropped"]]
        check(len(dropped)==60 and set(range(min(dropped)+10,max(dropped)+1)) <= fallback and
              any(x<min(dropped) for x in used) and any(x>max(dropped) for x in used), "60-drop fallback/recovery")
    for record in metrics.get("restart_events", []):
        # Keep raw V6 metadata intact, stringify absolute clocks in derived export.
        record["host_monotonic_ns"] = str(record["host_monotonic_ns"])
        record["pid"] = str(record["pid"])
    metrics.update(completed_batches=completed, executed_steps=executed, advised_steps=advised,
                   planned_batches=planned, coverage=advised/executed if executed else None,
                   planned_coverage=advised/(planned*10), endpoint_s=executed/1000,
                   chemical_wh=chemical, wheel_wh=wheel_wh, energy_balance_error_wh=balance,
                   distance_m=real(last["pos_m"]) if last else None,
                   maximum_release_lateness_ms=max(wakes)/1e6 if wakes else None,
                   maximum_response_ms=max(responses)/1e6 if responses else None,
                   minimum_margin_ms=(PERIOD-max(responses))/1e6 if responses else None,
                   p01_margin_ms=rank([PERIOD-x for x in responses],.01)/1e6 if responses else None,
                   failed_slots=[str(x) for x in failed], horizon_rejects=horizons,
                   shortfall_steps=int(alloc["shortfall_steps"]), session=str(s), exit_code=rc,
                   model=model, parameter_sha256=PARAMETERS)
    return {"result": "FAIL" if issues else "PASS",
            "runtime": "EXPECTED_STOP" if expected_stop and not issues else "COMPLETE" if rc==0 and completed==planned else "STOPPED",
            "issues": issues[:50], "issue_count": len(issues), "metrics": metrics,
            "original_v6_result": original, "expected_stop_predicates_met": expected_stop if wake_test else None, "scope": "sampled trace and independent raw-record recomputation"}


def compare(nominal, adaptive):
    a, b = audit(nominal, BY_ID["R01"]), audit(adaptive, BY_ID["R02"])
    if any(x["result"] != "PASS" for x in (a,b)):
        return {"status": "UNAVAILABLE", "reason": "Both complete audited R01 and R02 attempts required"}
    x,y = a["metrics"], b["metrics"]
    trace_a, trace_b = (keyed(path/"batches.csv") for path in (nominal, adaptive))
    demand = max(abs(real(r["demand_nm"])-real(trace_b[k]["demand_nm"])) for k,r in trace_a.items())
    speed = max(abs(real(r["vx_mps"])-real(trace_b[k]["vx_mps"])) for k,r in trace_a.items())
    observed = {"distance_m": abs(x["distance_m"]-y["distance_m"]), "wheel_wh": abs(x["wheel_wh"]-y["wheel_wh"]),
                "demand_nm": demand, "speed_mps": speed}
    matched = (all(x[k]==y[k] for k in ("endpoint_s","model","parameter_sha256")) and
               all(observed[k]<=v for k,v in TOLERANCES.items()) and x["chemical_wh"]>0)
    savings = x["chemical_wh"]-y["chemical_wh"] if matched else None
    return {"status": "MATCHED" if matched else "UNAVAILABLE", "observed_differences": observed,
            "tolerances": TOLERANCES, "nominal_wh": x["chemical_wh"], "adaptive_wh": y["chemical_wh"],
            "savings_wh": savings, "savings_pct": 100*savings/x["chemical_wh"] if matched else None,
            "opportunity_recovery": None, "opportunity_reason": "No matched perfect-parameter native reference",
            "initial_condition_basis": "Same frozen binary, S01/U3 setup; first committed speed included in trace comparison",
            "sources": [identity(p/"batches.csv") for p in (nominal,adaptive)]}
