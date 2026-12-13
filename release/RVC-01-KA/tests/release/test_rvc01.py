"""Host tests. Historical archive inputs are optional and never count as fresh runs."""
import contextlib
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts/release"))

from audit_rvc01 import audit, compatible, integer, keyed
from custody_rvc01 import AttemptRemote, disk_check, ensure_idle, pin_remote, remote_identity
from evidence_rvc01 import make_zip, seal, verify_manifest
from export_studio_rvc01 import dto
from run_rvc01 import cli, execute_job, plan_commands, run_campaign
from rvc01 import BY_ID, FILES, JOBS, ROOT, identity, load_v6, local_lock, save
from verify_rvc01 import verify


class MemorySFTP:
    def __init__(self, path, files):
        self.path=path
        self.files=files
        self.modes={}
        self.reads=[]
        self.changing=None
    def lstat(self,path):
        if path==self.path:
            return SimpleNamespace(st_mode=stat.S_IFDIR,st_size=0)
        if path not in self.files:
            raise FileNotFoundError(path)
        return SimpleNamespace(st_mode=self.modes.get(path,stat.S_IFREG),st_size=len(self.files[path]))
    def open(self,path,mode):
        self.reads.append(path)
        data=self.files[path]
        if self.changing==path:
            self.files[path]=bytes(x^1 for x in data)
        return io.BytesIO(data)
    def listdir_attr(self,path):
        return [SimpleNamespace(filename=k.rsplit("/",1)[1]) for k in self.files if k.startswith(path+"/")]


class BaselineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v6,cls.co=load_v6(ROOT)

    def test_real_local_lock(self):
        actual=local_lock(ROOT,True)
        self.assertEqual(actual["source_files"],311)
        self.assertEqual(len(actual["local_binaries"]),7)

    def test_list_does_not_import_connect_or_write(self):
        with patch("run_rvc01.load_v6",side_effect=AssertionError), patch("run_rvc01.local_lock",side_effect=AssertionError):
            out=io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(cli(["--list","--root","X:/absent"]),0)
        self.assertEqual(len(out.getvalue().splitlines()),22)

    def test_all_target_templates_and_order(self):
        self.assertEqual(len(JOBS),21)
        self.assertEqual(sum(j.seconds for j in JOBS),641)
        self.assertEqual(len({j.id for j in JOBS}),21)
        self.assertEqual([j.variant for j in JOBS if j.case=="T04"],list(self.v6.FAULTS))
        for job in JOBS:
            with self.subTest(job=job.id):
                command=plan_commands(self.v6,job)["target"]
                self.assertIn(f"-p 22f ./{job.binary}",command)
                self.assertIn("--scheduler fifo --priority 22 --timer qnx-hrt --timer-tolerance-ns 10000 --mode strict",command)
                self.assertIn(f"--duration-sec {job.seconds} ",command)
                self.assertIn(f"--drive {job.drive} --uncertainty 3 ",command)
                self.assertEqual("--jev-session 123456789" in command,job.peer!="none")

    def test_real_v6_run_one_all_argv_without_ssh_or_subprocess(self):
        with tempfile.TemporaryDirectory() as temp:
            for index,job in enumerate(JOBS):
                with self.subTest(job=job.id):
                    base=Path(temp)/str(index)
                    base.mkdir()
                    call=[]
                    def spawn(command,cwd,stdout,stderr):
                        call.append(command)
                        stdout.write("LISTEN\n")
                        stdout.flush()
                        return Mock(pid=999,poll=Mock(return_value=0))
                    remote=Mock()
                    remote.launch.return_value="test_only"
                    remote.poll.return_value=("test only",1)
                    remote.collect.return_value=["test only: deliberately no raw traces"]
                    with patch.object(self.v6,"subprocess",SimpleNamespace(Popen=spawn,STDOUT=-2)), contextlib.redirect_stdout(io.StringIO()):
                        directory,result,fatal=self.v6.run_one(self.co,ROOT,base,remote,job.case,job.variant,opt="fast",priority=22)
                    self.assertTrue(fatal)
                    remote.launch.assert_called_once()
                    meta=json.loads((directory/"meta.json").read_bytes())
                    command=remote.launch.call_args.args[0]
                    self.assertIn(f"22f ./{job.binary}",command)
                    self.assertIn("--priority 22",command)
                    self.assertEqual(meta["session"]==0,job.peer=="none")
                    if job.peer=="none":
                        self.assertEqual(call,[])
                        continue
                    self.assertEqual(len(call),1)
                    args=call[0]
                    self.assertEqual(args[args.index("--session")+1],str(meta["session"]))
                    if job.peer=="jev":
                        self.assertIn("--v2",args)
                        self.assertEqual(args[args.index("--estimator")+1],"v095-adaptive")
                        self.assertEqual(args[args.index("--optimizer")+1],"fast")
                        self.assertEqual(args[args.index("--mode")+1],"adaptive")
                    else:
                        self.assertEqual(args[args.index("--case")+1],job.variant or job.peer)
                    if job.id=="R09":
                        self.assertEqual(args[-4:],["--fault","M2","--seed","731"])
                    if job.id=="R10":
                        self.assertEqual(args[-4:],["--drop-after","180","--recover-after","240"])


class CustodyTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder=Path(self.temp.name)
        self.v6,_=load_v6(ROOT)
        self.name="S24_0_test"
        self.path=self.v6.REMOTE+"/"+self.name
        self.contents={self.path+"/"+f:b"sample test bytes" for f in FILES}
        self.sftp=MemorySFTP(self.path,self.contents)
        self.remote=Mock(sftp=self.sftp)
        self.remote.launch.return_value="RC1R_DONE_"+"a"*24
        self.remote.poll.return_value=("completion",0)
        self.bridge=AttemptRemote(self.remote,self.v6,BY_ID["R01"],self.folder,set())
        self.d=self.folder/self.name
        self.d.mkdir()
        self.command=self.v6.make_command("S24",24,1,3,0,self.name,priority=22)[1]

    def complete(self):
        tag=self.bridge.launch(self.command)
        self.bridge.poll(tag)

    def test_marker_required_and_single_launch(self):
        with self.assertRaises(ValueError):
            self.bridge.collect(self.path,self.d)
        self.complete()
        with self.assertRaises(RuntimeError):
            self.bridge.launch(self.command)
        self.assertEqual(self.bridge.collect(self.path,self.d),[])
        self.remote.command.assert_not_called()
        self.assertEqual(len(self.sftp.reads),8)

    def test_bad_command_rejected_before_launch(self):
        with self.assertRaises(ValueError):
            self.bridge.launch(self.command.replace("--priority 22","--priority 20"))
        self.remote.launch.assert_not_called()

    def test_duplicate_session_rejected(self):
        job=BY_ID["R02"]
        bridge=AttemptRemote(self.remote,self.v6,job,self.folder,{123})
        command=self.v6.make_command(job.case,24,1,3,123,"N24_123_test",priority=22)[1]
        with self.assertRaises(ValueError):
            bridge.launch(command)
        self.remote.launch.assert_not_called()

    def test_missing_empty_symlink_and_changed_traces_retained(self):
        self.complete()
        del self.contents[self.path+"/timing.csv"]
        self.contents[self.path+"/runtime.txt"]=b""
        self.sftp.modes[self.path+"/exit.txt"]=stat.S_IFLNK
        self.sftp.changing=self.path+"/batches.csv"
        self.assertEqual(len(self.bridge.collect(self.path,self.d)),4)
        self.assertEqual((self.d/"runtime.txt").stat().st_size,0)
        self.assertTrue((self.d/"batches.csv").is_file())
        self.remote.command.return_value=(" 100 procnto\n",0)
        with self.assertRaises(ValueError):
            self.bridge.reclaim(self.d)
        self.assertFalse(any(c.args[0].startswith("rm ") for c in self.remote.command.mock_calls))

    def test_archive_write_error_blocks_reclaim(self):
        self.complete()
        with patch("custody_rvc01.publish",side_effect=PermissionError("test disk write denied")):
            self.assertEqual(len(self.bridge.collect(self.path,self.d)),4)
        self.assertEqual(json.loads((self.d/"trace_manifest.json").read_bytes())["status"],"INCOMPLETE")

    def test_explicit_reclaim_exact_paths(self):
        self.complete()
        self.assertEqual(self.bridge.collect(self.path,self.d),[])
        def command(cmd,timeout):
            if cmd=="pidin ar":
                return " 1 procnto\n",0
            self.assertEqual(cmd,"rm "+" ".join(self.path+"/"+name for name in FILES))
            self.contents.clear()
            return "removed",0
        self.remote.command.side_effect=command
        self.bridge.reclaim(self.d)
        self.assertTrue((self.folder/"reclaim_result.json").is_file())

    def test_low_disk_and_existing_target(self):
        self.remote.free_bytes.return_value=100,"df output"
        self.assertFalse(disk_check(self.remote,self.v6,self.folder,180)["pass"])
        self.remote.command.return_value=(" 88 evg_qnx_rt_app_wake_test\n",0)
        with self.assertRaises(RuntimeError):
            ensure_idle(self.remote)

    def test_remote_binary_and_permission_fail_closed(self):
        name=FILES[0]
        with self.assertRaisesRegex(OSError,"differs"):
            pin_remote(self.remote,self.path,{name:{"sha256":"wrong","bytes":42}})
        with patch.object(self.sftp,"open",side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                remote_identity(self.sftp,self.path+"/"+name)

    def test_ssh_disconnect_before_completion(self):
        self.remote.launch.side_effect=ConnectionError("test disconnected")
        with self.assertRaises(ConnectionError):
            self.bridge.launch(self.command)
        self.assertTrue((self.folder/"launch_intent.json").exists())
        with self.assertRaises(ValueError):
            self.bridge.collect(self.path,self.d)


class CampaignTests(unittest.TestCase):
    def test_release_captures_real_v6_m2_peer_launch_before_native_attempt(self):
        with tempfile.TemporaryDirectory() as temp:
            campaign=Path(temp)
            v6,co=load_v6(ROOT)
            order=[]
            job=BY_ID["R09"]
            def spawn(argv,cwd,stdout,stderr):
                order.append("peer")
                stdout.write("LISTEN\n")
                stdout.flush()
                return Mock(pid=999,poll=Mock(return_value=0))
            def launch(command):
                order.append("native")
                return "RC1R_DONE_"+"c"*24
            def lstat(path):
                if path.endswith(FILES):
                    raise FileNotFoundError(path)
                return SimpleNamespace(st_mode=stat.S_IFDIR,st_size=0)
            remote=Mock()
            remote.sftp.lstat.side_effect=lstat
            remote.command.return_value=(" 1 procnto\n",0)
            remote.free_bytes.return_value=(50*1024**2,"mock disk")
            remote.launch.side_effect=launch
            remote.poll.return_value=("RC1R_DONE_"+"c"*24+":0\n",0)
            fake=SimpleNamespace(Popen=spawn,STDOUT=-2,TimeoutExpired=TimeoutError)
            with patch.object(v6,"subprocess",fake),patch("run_rvc01.udp_check"),contextlib.redirect_stdout(io.StringIO()):
                self.assertFalse(execute_job(ROOT,campaign,job,v6,co,remote,set(),False,1))
            self.assertEqual(order,["peer","native"])
            peer=next(campaign.rglob("peer_launch_01.json"))
            self.assertEqual(json.loads(peer.read_bytes())["argv"][-4:],["--fault","M2","--seed","731"])
            self.assertTrue(any(campaign.rglob("attempt_seal.json")))
    def test_empty_campaign_seal_zip_and_hash_mutation(self):
        with tempfile.TemporaryDirectory() as temp:
            campaign=Path(temp)/"campaign"
            save(campaign/"campaign_plan.json",{"jobs":[j.record() for j in JOBS]})
            result=seal(campaign,"test",False)
            self.assertEqual(result["not_run"],21)
            self.assertEqual(verify(campaign)["campaign_status"],"NOT_RUN")
            make_zip(campaign,Path(temp)/"test.zip")
            (campaign/"campaign_summary.csv").write_text("tampered")
            with self.assertRaises(ValueError):
                verify_manifest(campaign)

    def test_stop_after_first_failure_and_resume_profile_gate(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            v6,co=load_v6(ROOT)
            remote=Mock()
            profile={"load":"fixed"}
            lock={"local_binaries":{}}
            a=SimpleNamespace(resume=None,retry=False,reclaim_verified=False)
            with patch.object(v6,"Remote",return_value=remote),patch("run_rvc01.udp_check"),patch(
                    "run_rvc01.preflight",return_value=({**lock,"remote_binaries":{}},{})),patch(
                    "run_rvc01.local_lock",return_value=lock),patch("run_rvc01.pin_remote",return_value={}),patch(
                    "run_rvc01.execute_job",return_value=False) as launch:
                (root/"build/qnx").mkdir(parents=True)
                (root/"build/qnx/BUILD_SHA256.json").write_text("{}")
                with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(run_campaign(a,root,root,None,JOBS[:3],profile,lock,v6,co),1)
                launch.assert_called_once()
            directory=next(x for x in root.glob("RVC-01_*") if x.is_dir())
            a.resume=directory.name
            with self.assertRaisesRegex(ValueError,"profile differs"):
                run_campaign(a,root,root,directory,JOBS[:1],{"load":"changed"},lock,v6,co)

    def test_csv_duplicates_and_large_ints(self):
        self.assertEqual(integer("9007199254740993"),9007199254740993)
        self.assertFalse(compatible(700,-700))
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"trace.csv"
            path.write_text("slot,steps\n1,10\n1,10\n")
            with self.assertRaises(ValueError):
                keyed(path)


HISTORY=os.environ.get("RVC01_HISTORICAL_NATIVE")


@unittest.skipUnless(HISTORY,"set RVC01_HISTORICAL_NATIVE to private handoff's evidence/native directory")
class HistoricalTests(unittest.TestCase):
    def archived(self,archive,marker):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base=Path(temp.name)
        with ZipFile(next(x for x in Path(HISTORY).glob("*.zip") if archive in x.name)) as source:
            names=[n for n in source.namelist() if marker in n and not n.endswith("/")]
            for name in names:
                (base/Path(name).name).write_bytes(source.read(name))
        self.assertTrue((base/"meta.json").exists())
        return base

    def test_pass_and_stopped_l180(self):
        base=self.archived("223409","402403374")
        pass_run=audit(base,BY_ID["R08"],custody=False)
        self.assertEqual(pass_run["result"],"PASS",pass_run)
        self.assertAlmostEqual(pass_run["metrics"]["chemical_wh"],960.6357228459765)
        self.assertEqual(pass_run["metrics"]["minimum_margin_ms"],3.469314)
        failed=audit(self.archived("222834","647483069"),BY_ID["R08"],custody=False)
        self.assertEqual(failed["metrics"]["completed_batches"],5840)
        self.assertEqual(failed["metrics"]["endpoint_s"],58.4)
        self.assertEqual(failed["metrics"]["failed_slots"],["5841"])
        self.assertAlmostEqual(failed["metrics"]["chemical_wh"],354.86088350067854)

    def test_historical_restart_and_expected_stop_prefix(self):
        restart=audit(self.archived("205554","428556305"),BY_ID["R03"],custody=False)
        self.assertEqual(restart["result"],"FAIL")  # FIFO20 history cannot pass final campaign.
        self.assertGreaterEqual(restart["metrics"]["restart_gap_ms"],1500)
        self.assertNotIn("Restart/fallback/recovery",restart["issues"])
        wake=audit(self.archived("205554","T05_0_"),BY_ID["R07"],custody=False)
        self.assertEqual(wake["metrics"]["executed_steps"],1000)
        self.assertEqual(wake["metrics"]["failed_slots"],["101"])
        self.assertNotIn("Expected wake-test stop predicates failed",wake["issues"])
        self.assertEqual(wake["result"],"FAIL")

    def test_actual_evidence_mutations(self):
        base=self.archived("223409","402403374")
        batch=base/"batches.csv"
        timing=base/"timing.csv"
        advisor=base/"advisor1.jsonl"
        exit_file=base/"exit.txt"
        def changed_row(path,index,field,transform):
            rows=list(csv.DictReader(io.StringIO(path.read_text())))
            rows[index][field]=str(transform(int(float(rows[index][field]))))
            stream=io.StringIO()
            writer=csv.DictWriter(stream,fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
            return stream.getvalue().encode()
        mutations=[
            (timing,changed_row(timing,1,"finish_ns",lambda x:x+10_000_000),"deadline"),
            (timing,changed_row(timing,1,"session",lambda x:x+1),"session"),
            (timing,changed_row(timing,1,"slot",lambda _:1),"Duplicate"),
            (batch,changed_row(batch,-1,"chemical_j",lambda x:x+1000),"Energy endpoint"),
            (batch,changed_row(batch,1,"acquired_ns",lambda x:x-100_000_000),"batch/timing"),
            (advisor,advisor.read_bytes().replace(b'"optimizer": "fast"',b'"optimizer": "reference"',1),"Fast optimizer"),
            (advisor,advisor.read_bytes()[:-20],"Expecting"),
            (exit_file,b"invalid","Invalid unsigned field"),
        ]
        for path,modified,message in mutations:
            with self.subTest(path=path.name,mutation=message):
                original=path.read_bytes()
                path.write_bytes(modified)
                try:
                    result=audit(base,BY_ID["R08"],custody=False)
                    self.assertNotEqual(result["result"],"PASS")
                    self.assertIn(message," ".join(result["issues"]))
                finally:
                    path.write_bytes(original)

    def test_native_archival_integration_with_fixed_historical_bytes(self):
        historical=self.archived("223409","402403374")
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            v6,co=load_v6(ROOT)
            job=BY_ID["R08"]
            name="L180_402403374_mock"
            folder=v6.REMOTE+"/"+name
            contents={folder+"/"+f:(historical/f).read_bytes() for f in FILES}
            sftp=MemorySFTP(folder,contents)
            tag="RC1R_DONE_"+"b"*24
            remote=Mock(sftp=sftp)
            remote.command.return_value=(" 1 procnto\n",0)
            remote.free_bytes.return_value=(50*1024**2,"mock disk")
            remote.launch.return_value=tag
            remote.poll.return_value=(tag+":0\n",0)
            def run_one(co,root,out,bridge,case,variant,opt,priority):
                d=out/name
                d.mkdir()
                command=v6.make_command(case,180,12,3,402403374,name,priority=priority)[1]
                started=bridge.launch(command)
                console,rc=bridge.poll(started)
                for f in ("meta.json","audit.json","advisor1.jsonl"):
                    (d/f).write_bytes((historical/f).read_bytes())
                (d/"ssh_console.txt").write_text(console)
                errors=bridge.collect(folder,d)
                return d,{"result":"PASS"},bool(errors)
            with patch.object(v6,"run_one",side_effect=run_one),patch("run_rvc01.udp_check"):
                self.assertTrue(execute_job(root,root,job,v6,co,remote,set(),False,1))
            save(root/"campaign_plan.json",{"jobs":[x.record() for x in JOBS]})
            result=seal(root,"integration",True)
            self.assertEqual(result["status"],"PARTIAL")
            self.assertEqual(verify(root)["integrity"],"PASS")
            index=json.loads((root/"demo_index.json").read_bytes())
            self.assertEqual([(x["release_id"],x["attempt_id"]) for x in index["runs"]],[("R08","attempt_001")])
            fixture=dto(root,index["runs"][0])
            self.assertEqual(fixture["summary"]["mode"],"replay")
            self.assertEqual(fixture["summary"]["counts"]["executed_steps"],180000)
            self.assertEqual(fixture["samples"][-1]["t_model_s"],180)
            self.assertEqual(len(contents),4)


if __name__=="__main__":
    unittest.main()
