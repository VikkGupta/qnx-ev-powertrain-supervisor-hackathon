"""Selector routing and actual wire-path regressions (host loopback, not QNX)."""
import json,pathlib,subprocess,sys,socket,time
from unittest.mock import patch
import pytest
from test_v094 import sample
from shared_model import optimize,OPTIMIZERS
from adaptive_jev.supervisor import Supervisor
from adaptive_jev.observation import CURRENT,MEASURED,ENVELOPE
from protocol import OBS,OBS_V2,ADV,MODEL_HASH,encode_advisory,encode_advisory_v2
ROOT=pathlib.Path(__file__).resolve().parents[1]

def test_invalid_selector():
 with pytest.raises(ValueError):Supervisor(20,'v094','bogus')
 with pytest.raises(ValueError):optimize(sample(1),optimizer='bogus')

@pytest.mark.parametrize('estimator',['v094','v095-retain','v095-adaptive'])
@pytest.mark.parametrize('optimizer',['reference','fast'])
def test_both_solve_paths(estimator,optimizer):
 s=Supervisor(20,estimator,optimizer);cls=OPTIMIZERS[optimizer];orig=cls.optimize;calls=[]
 def spy(self,*args,**kwargs):
  calls.append(self);return orig(self,*args,**kwargs)
 with patch.object(cls,'optimize',spy):
  for i in range(120):s.decide(sample(i,b=.18))
  calls.clear();status,beta,diag=s.decide(sample(120,b=.18))
  assert status==1 and diag['q']>0 and len(calls)==2

@pytest.mark.parametrize('mode,v2',[('adaptive',True),('jev',True),('jev',False),('reference',True)])
@pytest.mark.parametrize('optimizer',['reference','fast'])
def test_udp_path(tmp_path,mode,v2,optimizer):
 log=tmp_path/'wire.jsonl';peer=tmp_path/'peer.txt';o=sample(1);o['source']=1
 # choose an available port and run actual adapter as a separate process.
 with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as probe:probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
 cmd=[sys.executable,str(ROOT/'integration/jev_udp_adapter.py'),'--session',str(o['session']),'--mode',mode,'--optimizer',optimizer,'--estimator','v095-adaptive','--port',str(port),'--log',str(log),'--duration-sec','3']+(['--v2'] if v2 else [])
 with peer.open('w') as f,subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT) as proc:
  try:
   for _ in range(100):
    if 'LISTEN' in peer.read_text():break
    if proc.poll() is not None:raise AssertionError(peer.read_text())
    time.sleep(.025)
   else:raise AssertionError('adapter readiness timeout')
   header=(b'EVG2',2 if v2 else 1,1,o['session'],o['source'],o['stamp'],MODEL_HASH)
   vals=[o[k] for k in CURRENT]
   msg=OBS_V2.pack(*header,*vals,o['quality'],o['model_ns'],o['measurement_ns'],*[o[k] for k in MEASURED+ENVELOPE]) if v2 else OBS.pack(*header,*vals,0)
   with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
    sock.settimeout(2);sock.sendto(msg,('127.0.0.1',port));actual,_=sock.recvfrom(1024)
   status,beta=(Supervisor(200,'v095-adaptive').decide(o)[:2] if mode=='adaptive' else (optimize(o)[:2] if mode=='jev' else (1,.35)))
   enc=encode_advisory_v2 if v2 else encode_advisory
   assert actual==enc(o['session'],1,1,beta,status)
   for _ in range(100):
    if log.stat().st_size:break
    time.sleep(.01)
   row=json.loads(log.read_text());assert row['error'] is None and row['optimizer']==('not_used' if mode=='reference' else optimizer)
  finally:proc.terminate();proc.wait(timeout=5)
