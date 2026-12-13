import sys,pathlib,math,unittest,random
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'integration'))
from adaptive_jev.estimator_v095 import RetainedLossEstimator,SETTINGS
from adaptive_jev.supervisor import Supervisor
from adaptive_jev.measurement_faults import SensorBoundary
from test_v094 import sample

class A2Tests(unittest.TestCase):
 def trained(self):
  e=RetainedLossEstimator(.065,(.045,.18),0,.006,600)
  for i in range(120):e.update(i*50_000_000,100,400,40000+.18*10000+960+600)
  self.assertGreater(e.q,.8);self.assertLess(abs(e.a-.18),.01);return e
 def test_retention_and_decay(self):
  e=self.trained();a,q=e.a,e.q;t=e.last
  e.update(t+10_000_000_000,0,400,1560)
  self.assertEqual(e.a,a);self.assertAlmostEqual(e.q,q*2**(-10/SETTINGS['retention_half_life_s']))
  e.update(t+100_000_000_000,0,400,1560);self.assertLess(e.q,.02)
 def test_invalid_and_duplicate(self):
  e=self.trained();a,n,t=e.a,e.accepted,e.last
  e.update(t+50_000_000,100,400,float('nan'));self.assertEqual((e.a,e.accepted,e.q),(a,n,0))
  e.update(t+50_000_000,100,400,0);self.assertEqual((e.a,e.accepted,e.q),(a,n,0))
  e.update(t+100_000_000,0,400,1560);self.assertEqual(e.q,0)
 def test_invalid_then_low_excitation(self):
  e=self.trained();t=e.last
  e.update(t+50_000_000,100,400,float("nan"));self.assertEqual(e.q,0)
  e.update(t+100_000_000,0,400,1560);self.assertEqual(e.q,0)
 def test_change_confirmation(self):
  e=self.trained();t=e.last;a=e.a
  e.update(t+50_000_000,100,400,40000+.065*10000+960+600)
  self.assertEqual(e.a,a);self.assertEqual(e.q,0)
  e.update(t+100_000_000,0,400,1560);self.assertEqual(e.q,0)
 def test_noise_and_bounds(self):
  rng=random.Random(995);e=RetainedLossEstimator(.065,(.045,.18),0,.006,600)
  for i in range(400):
   t=90+10*math.sin(i);e.update(i*50_000_000,t,400,t*400+.18*t*t+1560+rng.gauss(0,100))
   self.assertTrue(.045<=e.a<=.18 and 0<=e.q<=1)
  self.assertLess(abs(e.a-.18),.01)
 def test_per_axle_policy(self):
  a=Supervisor(200,'v095-adaptive')
  for i in range(120):
   o=sample(i,t=100,b=.18);status,beta,d=a.decide(o)
  o=sample(120,t=100,b=.18);o['tf']=0.;o['df']=640+350;o['terminal']=o['df']+o['dr']+1500;o['current']=o['terminal']/750
  # Front trust explicitly absent; rear still has informative observations.
  a.est[0].retained_q=0.
  status,beta,d=a.decide(o)
  self.assertEqual(status,1);self.assertEqual(d['axle_weights'][0],0);self.assertGreater(d['axle_weights'][1],.8)
  expected=d['effective_coefficients'][1]/sum(d['effective_coefficients']);self.assertLessEqual(abs(beta-expected),.00251)
 def test_fault_abstention(self):
  for mode in ('M4','M8'):
   for candidate in ('v095-retain','v095-adaptive'):
    a=Supervisor(20,candidate);s=SensorBoundary(mode,9)
    for i in range(160):status,beta,d=a.decide(s.apply(sample(i)))
    self.assertEqual(d['q'],0);self.assertEqual(d['state'],'nominal')
 def test_causal_prefix(self):
  for mode in ('v094','v095-retain','v095-adaptive'):
   a,b=Supervisor(20,mode),Supervisor(20,mode)
   history=[sample(i,b=.18 if i>30 else .065) for i in range(60)]
   left=[a.decide(o) for o in history]
   right=[b.decide(o) for o in history+[sample(60,b=.045)]]
   self.assertEqual(left,right[:60])
 def test_config_selection(self):
  with self.assertRaises(ValueError):Supervisor(20,'bogus')
if __name__=='__main__':unittest.main(verbosity=2)
