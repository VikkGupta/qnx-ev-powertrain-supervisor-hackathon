import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts/release'))
from keepalive_rvc01 import declared_pid, valid_sample, sample, samples_pass

PROFILE={'keepalive':'enabled-external-cpu0-priority1r-pid-897050','vcpu_ram':'1 vCPU / 1024 MiB'}
ROW='     pid tid name                         prio STATE          Blocked\n  897050   1 proc/boot/sh                   1r READY\n'

class KeepaliveTests(unittest.TestCase):
    def test_exact_profile_and_bad_declarations(self):
        self.assertEqual(declared_pid(PROFILE),897050)
        self.assertIsNone(declared_pid({'keepalive':'disabled'}))
        for bad in ['enabled','enabled-external-cpu0-priority1r-pid-0','enabled-external-cpu0-priority1r-pid-1;rm']:
            with self.assertRaises(ValueError):
                declared_pid({**PROFILE,'keepalive':bad})
        with self.assertRaises(ValueError):
            declared_pid({**PROFILE,'vcpu_ram':'2 vCPU / 1024 MiB'})
    def test_pidin_transcript_mutations(self):
        self.assertTrue(valid_sample({'pid':897050,'exit':0,'console':ROW},897050))
        for bad in [ROW.replace('1r','22f'),ROW.replace('READY','NANOSLEEP'),ROW.replace('897050','897051'),ROW.replace('proc/boot/sh','evg_qnx_rt_app'),ROW+ROW,'']:
            self.assertFalse(valid_sample({'pid':897050,'exit':0,'console':bad},897050))
        self.assertFalse(valid_sample({'pid':897050,'exit':1,'console':ROW},897050))
    def test_missing_and_failed_samples(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); r=Mock();r.command.return_value=(ROW,0)
            self.assertFalse(samples_pass(p,PROFILE))
            self.assertTrue(sample(r,p,'before',897050))
            self.assertFalse(samples_pass(p,PROFILE))
            self.assertTrue(sample(r,p,'after',897050))
            self.assertTrue(samples_pass(p,PROFILE))
            r.command.side_effect=RuntimeError('connection lost')
            self.assertFalse(sample(r,p,'after',897050))
            self.assertFalse(samples_pass(p,PROFILE))
    def test_boolean_only_forgery_not_enough(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            for stage in ['before','after']:
                (p/f'keepalive_{stage}.json').write_text(json.dumps({'pid':897050,'exit':0,'pass':True,'command':'pidin -p 897050','console':'no rows'}))
            self.assertFalse(samples_pass(p,PROFILE))

    def test_prelaunch_gate_blocks_native_launch(self):
        from unittest.mock import patch
        from run_rvc01 import execute_job
        from rvc01 import BY_ID
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); r=Mock(); r.command.return_value=('',0); v6=Mock()
            with patch('run_rvc01.ensure_idle'),patch('run_rvc01.udp_check'),patch('run_rvc01.disk_check',return_value={'pass':True}):
                with self.assertRaisesRegex(RuntimeError,'keepalive prelaunch gate failed'):
                    execute_job(root,root,BY_ID['R01'],v6,Mock(),r,set(),True,1,PROFILE)
            v6.run_one.assert_not_called()
            self.assertTrue(list(root.rglob('prelaunch_error.json')))

    def test_postlaunch_gate_blocks_reclaim_and_campaign_pass(self):
        from unittest.mock import patch
        from run_rvc01 import execute_job
        from evidence_rvc01 import seal
        from rvc01 import BY_ID, JOBS, save
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); r=Mock(); r.command.side_effect=[(ROW,0),('',0)]; v6=Mock()
            job=BY_ID['R01']; attempt=root/'attempts'/job.folder/'attempt_001'
            run=attempt/'S24_0_fixture'
            def run_one(*args,**kw):
                run.mkdir(); return run,{'result':'PASS'},False
            v6.run_one.side_effect=run_one
            report={'result':'PASS','runtime':'COMPLETE'}
            with patch('run_rvc01.ensure_idle'),patch('run_rvc01.udp_check'),patch('run_rvc01.disk_check',return_value={'pass':True}),patch('run_rvc01.plan_commands',return_value={'peer_argv_template':None}),patch('run_rvc01.AttemptRemote') as bridge,patch('run_rvc01.audit',return_value=report):
                self.assertFalse(execute_job(root,root,job,v6,Mock(),r,set(),True,1,PROFILE))
                bridge.return_value.reclaim.assert_not_called()
            save(root/'campaign_plan.json',{'jobs':[j.record() for j in JOBS],'deployment_profile':PROFILE})
            summary=seal(root,'test',True)
            self.assertEqual(summary['latest_attempt_outcomes']['R01'],'FAIL')
            self.assertEqual(summary['status'],'PARTIAL')
