import sys,pathlib,unittest,math,random,struct,ctypes
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'integration'))
from adaptive_jev.estimator import LossEstimator,CFG
from adaptive_jev.measurement_faults import SensorBoundary,CONFIG
from adaptive_jev.predictor import Predictor
from adaptive_jev.supervisor import Supervisor
from adaptive_jev.observation import FIELDS
from protocol import *
from shared_model import optimize

def sample(i,t=100,a=.12,b=.065):
    o=dict(zip(FIELDS,(873,15,400,400,.8,25,.95,0,50,50,t,t,400,400,t*400+a*t*t+640+350,t*400+b*t*t+960+600,0,0,750,250000,140000)))
    o['terminal']=o['df']+o['dr']+1500;o['current']=o['terminal']/750
    return dict(o,source=i+1,session=7,stamp=1000000000+i*50000000,model_ns=i*50000000,measurement_ns=max(0,i*50000000-1000000),quality=int(i==0))
class Tests(unittest.TestCase):
    def test_exact_step_ramp_and_low_excitation(self):
        for nominal,bounds,c,d,end in [(.12,(.09,.18),.004,350,.09),(.065,(.045,.18),.006,600,.18)]:
            e=LossEstimator(nominal,bounds,0,c,d)
            for i in range(500):
                a=nominal if i<80 else nominal+(end-nominal)*min(1,(i-80)/100)
                t=80+20*math.sin(i/9);w=300
                e.update(i*50000000,t,w,t*w+a*t*t+c*w*w+d)
            self.assertLess(abs(e.a-end),.01);self.assertGreater(e.q,.8)
            e.update(500*50000000,1,300,0);self.assertEqual(e.q,0)
    def test_both_motor_steps(self):
        for nominal,bounds,c,d,end in [(.12,(.09,.18),.004,350,.15),(.065,(.045,.18),.006,600,.18)]:
            e=LossEstimator(nominal,bounds,0,c,d)
            for i in range(400):
                a=nominal if i<100 else end;t=90+15*math.sin(i/7);w=350
                e.update(i*50000000,t,w,t*w+a*t*t+c*w*w+d)
            self.assertLess(abs(e.a-end),.01);self.assertGreater(e.q,.8)
            prev=e.a;e.update(800*50000000);self.assertEqual(e.a,prev);self.assertEqual(e.q,0)
    def test_noise_and_gaps(self):
        rng=random.Random(9203);e=LossEstimator(.065,(.045,.18),0,.006,600)
        for i in range(500):
            if i%11==0:e.update(i*50000000);continue
            t=80;w=500;e.update(i*50000000,t,w,t*w+.18*t*t+.006*w*w+600+rng.gauss(0,100))
            self.assertTrue(.045<=e.a<=.18)
        self.assertLess(abs(e.a-.18),.01)
        old=e.a;e.update(499*50000000,100,500,0);self.assertEqual(e.a,old);self.assertEqual(e.q,0)
    def test_optimizer_independent_optimum(self):
        for af,ar in [(.12,.065),(.12,.18),(.09,.15)]:
            status,beta,_=optimize(sample(1),200,[af,ar]);self.assertEqual(status,1);self.assertLessEqual(abs(beta-ar/(af+ar)),.00251)
    def test_forecast(self):
        p=Predictor(3000);p.update(0,1000);r=p.update(50000000,1030);self.assertEqual(r['1000']['trend'],1630);self.assertEqual(r['1000']['persistence'],1030)
        with self.assertRaises(ValueError):p.update(0,0)
    def test_sensor_faults(self):
        for mode in CONFIG:
            a=SensorBoundary(mode,3);b=SensorBoundary(mode,3)
            for i in range(1,145):
                o=sample(i);x=a.apply(o);y=b.apply(o)
                self.assertEqual(repr(x),repr(y));self.assertEqual(o,sample(i))
    def test_supervisor_bias_and_delay(self):
        for mode in ['M4','M8']:
            a=Supervisor(20);s=SensorBoundary(mode,9)
            for i in range(160):status,beta,diag=a.decide(s.apply(sample(i)))
            self.assertEqual(diag['q'],0);self.assertEqual(diag['state'],'nominal')
        # duplicate observation cannot alter estimates
        self.assertEqual(a.decide(sample(159))[0],3)
    def test_protocol_v2(self):
        o=sample(1);buf=OBS_V2.pack(b'EVG2',2,1,7,2,o['stamp'],MODEL_HASH,*(o[k] for k in FIELDS[:10]),0,o['model_ns'],o['measurement_ns'],*(o[k] for k in FIELDS[10:]));self.assertEqual(len(buf),252);self.assertEqual(decode_observation_v2(buf)['df'],o['df'])
        for idx in (0,5,7,32,147):
            b=bytearray(buf);b[idx]^=8
            with self.assertRaises(ValueError):decode_observation_v2(b)
        with self.assertRaises(ValueError):decode_observation_v2(buf[:-1])
        with self.assertRaises(ValueError):decode_observation(buf)
        self.assertEqual(encode_advisory_v2(7,1,2,.6,1)[5],2)
if __name__=='__main__':unittest.main(verbosity=2)
