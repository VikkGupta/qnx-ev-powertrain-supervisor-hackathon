"""Export explicitly indexed RVC-01 attempts as Studio v1 replay DTOs."""
import argparse
from pathlib import Path
import sys

from audit_rvc01 import integer, keyed, real
from rvc01 import BY_ID, identity, read, save
from verify_rvc01 import verify


def display_metric(value,unit,file,fields,method):
    return {"value":value,"unit":unit,"availability":"available" if value is not None else "unavailable",
            "reason":None if value is not None else "No supported sample",
            "source":{"file":file,"fields":fields.split()},"method":method}


def dto(campaign,item):
    run=campaign/item["run_path"]
    if not run.resolve().is_relative_to(campaign.resolve()):
        raise ValueError("Replay path leaves sealed campaign")
    job=BY_ID[item["release_id"]]
    report=read(run/"independent_audit.json")
    trace=read(run/"trace_manifest.json")
    meta=read(run/"meta.json")
    m=report["metrics"]
    run_id=job.id.replace(".","")+"-"+str(int(item["attempt_id"].split("_")[1]))
    samples,releases,events=[],[],[]
    total=0
    batch=keyed(run/"batches.csv")
    for slot,t in keyed(run/"timing.csv").items():
        release,wake,decision,gate,finish=(integer(t[k]) for k in
            ("deadline_ns","wake_ns","decision_ns","last_gate_ns","finish_ns"))
        concluded=bool(integer(t["completed"]))
        response=finish-release if concluded and integer(t["timing_valid"]) and finish else None
        releases.append({"slot":str(slot),"release_ns":str(release),"wake_ns":str(wake) if wake else None,
                         "decision_ns":str(decision) if decision else None,"last_gate_ns":str(gate) if gate else None,
                         "finish_ns":str(finish) if finish else None,"completed":concluded,
                         "gate_flags":integer(t["gate_flags"]),
                         "release_late_ns":wake-release if wake and integer(t["wait_ok"]) else None,
                         "response_ns":response,"margin_ns":10_000_000-response if response is not None else None})
        if not concluded:
            events.append({"kind":"failed_slot","slot":str(slot),"release_ns":str(release),"clock":"qnx_monotonic",
                           "t_model_s":None,"reason":"Release-clock event","source":"timing.csv"})
        b=batch.get(slot)
        if not b or not integer(b["steps"]):
            continue
        total+=integer(b["steps"])
        physical={k:real(b[k]) for k in ("front_nm","rear_nm","chemical_j","wheel_j","vx_mps","pos_m",
                                         "demand_nm","beta","max_error_nm")}
        front,rear=physical["front_nm"],physical["rear_nm"]
        samples.append({"slot":str(slot),"t_model_s":total/1000,"steps":integer(b["steps"]),
                        "advised_steps":integer(b["advised_steps"]),"expired_steps":integer(b["expired_steps"]),
                        "front_share":front/(front+rear) if front*rear>0 else None,**physical})
    expected_stop=report["runtime"]=="EXPECTED_STOP"
    metrics={
        "chemical_energy":display_metric(m["chemical_wh"],"Wh","batches.csv","steps chemical_j","last_committed"),
        "wheel_energy":display_metric(m["wheel_wh"],"Wh","batches.csv","steps wheel_j","last_committed"),
        "coverage":display_metric(m["coverage"],"fraction","batches.csv","advised_steps steps","advised_over_executed"),
        "maximum_release_lateness":display_metric(m["maximum_release_lateness_ms"],"ms","timing.csv","wake_ns deadline_ns wait_ok","max_wake_minus_release"),
        "maximum_response":display_metric(m["maximum_response_ms"],"ms","timing.csv","finish_ns deadline_ns timing_valid completed","max_completed_response"),
        "minimum_margin":display_metric(m["minimum_margin_ms"],"ms","timing.csv","finish_ns deadline_ns timing_valid completed","min_completed_margin"),
        "p01_margin":display_metric(m["p01_margin_ms"],"ms","timing.csv","finish_ns deadline_ns timing_valid completed","nearest_rank_p01_margin"),
    }
    summary={"schema_version":1,"run_id":run_id,"mode":"replay",
             "release_id":job.id,"attempt_id":item["attempt_id"],
             "identity":{"session":m["session"],"scenario":f"S{job.drive:02}","uncertainty":3,
                         "runtime_version":meta["runtime_version"],"parameter_sha256":m["parameter_sha256"],
                         "binary_sha256":meta["expected_binary"]["sha256"]},
             "source":{"archive":campaign.name,"archive_sha256":None,
                       "campaign_manifest_sha256":identity(campaign/"manifest.sha256.json")["sha256"],"manifest_status":"verified",
                       "files":{k:x["local"] for k,x in trace["files"].items()}},
             "outcome":{"runtime":"stopped" if expected_stop else "complete" if report["runtime"]=="COMPLETE" else "stopped",
                        "expected_stop":expected_stop,"exit_code":m["exit_code"],"original_test":report["original_v6_result"],
                        "independent_requirements":[{"audit":"RVC-01","result":report["result"]}],"differences":[]},
             "settings":{"scheduler":"SCHED_FIFO","priority":22,"source":"runtime.txt"},
             "counts":{k:m[k] for k in ("planned_batches","completed_batches","executed_steps","advised_steps")},
             "metrics":metrics,"events":events,"model_endpoint_s":m["endpoint_s"]}
    summary["counts"]["planned_steps"]=m["planned_batches"]*10
    return {"schema_version":1,"summary":summary,"samples":samples,"releases":releases}


def export(campaign,destination):
    verify(campaign)
    index=read(campaign/"demo_index.json")
    if not index["runs"]:
        raise ValueError("No explicitly indexed passing replay attempts")
    fixtures=[dto(campaign,item) for item in index["runs"]]
    destination.mkdir(parents=True,exist_ok=False)
    for fixture in fixtures:
        save(destination/(fixture["summary"]["run_id"]+".json"),fixture)
    return len(fixtures)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    a=parser.parse_args()
    try:
        print(f"Exported {export(a.campaign.resolve(),a.output.resolve())} Studio replay fixtures")
    except (OSError,ValueError,TypeError,KeyError) as exc:
        print(f"Studio export stopped: {exc}",file=sys.stderr)
        raise SystemExit(1)
