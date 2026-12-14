import csv
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from audit import audit,FIELDS

# Hand-calculated fixtures, not outputs from controller code.
# 80 Nm demand, 60 Nm limit, 75% share -> 45 / 15 Nm.
def fixture():
    rows=[]
    for i in range(1,13):
        release=1_000_000_000+(i-1)*10_000_000
        valid=int(i==1 or i==12)
        receipt=release+100 if valid else 1_000_000_100
        advice=25 if i==12 else 75
        share=50 if i==11 else advice
        front=30 if i==11 else (15 if i==12 else 45)
        rows.append(dict(zip(FIELDS,[i,release,release+50,release+200,release+300,receipt,valid,int(i==11),advice,share,80,60,front,60-front,1,'FALLBACK' if i==11 else 'ADVISED',100])))
    return rows

class AuditTests(unittest.TestCase):
    def run_rows(self,rows,**kw):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'data.csv'
            with path.open('w',newline='') as f:
                w=csv.DictWriter(f,fieldnames=FIELDS); w.writeheader(); w.writerows(rows)
            return audit(path,12,limit=60,**kw)
    def test_valid(self):
        x=self.run_rows(fixture()); self.assertEqual((x['advised'],x['fallback'],x['invalid_packets']),(11,1,1))
    def test_missing(self):
        with self.assertRaises(ValueError): self.run_rows(fixture()[:-1])
    def test_duplicate(self):
        r=fixture(); r[2]=r[1].copy()
        with self.assertRaises(ValueError): self.run_rows(r)
    def test_mutations(self):
        for index,key,value in [(0,'gate_ns',1_010_000_000),(1,'decision_ns',0),(2,'receipt_ns',1_020_000_100),(10,'state','ADVISED'),(10,'front',31),(0,'limit',61),(0,'valid',9),(0,'rear',16),(0,'committed',0),(11,'advice',150),(0,'release_ns',0)]:
            with self.subTest(key=key,index=index):
                r=fixture(); r[index][key]=value
                with self.assertRaises(ValueError): self.run_rows(r)
    def test_exact_lease_boundary(self):
        r=fixture(); r[10]['decision_ns']=r[10]['receipt_ns']+100_000_000
        self.run_rows(r)
    def test_early_fallback_rejected(self):
        r=fixture(); r[9].update(state='FALLBACK',share=50,front=30,rear=30)
        with self.assertRaises(ValueError): self.run_rows(r)
    def test_late_stop(self):
        r=fixture()[:3]; s=r[-1]; wake=s['release_ns']+20_000_000
        s.update(wake_ns=wake,gate_ns=wake,decision_ns=0,receipt_ns=0,valid=0,invalid=0,advice=-1,share=-1,front=-1,rear=-1,committed=0,state='STOP_WAKE',counter_ticks=0)
        self.assertEqual(self.run_rows(r,late_slot=3)['committed'],2)
        s['front']=0
        with self.assertRaises(ValueError): self.run_rows(r,late_slot=3)
    def test_missing_recovery_phase(self):
        r=fixture(); r[10]['invalid']=0
        with self.assertRaises(ValueError): self.run_rows(r,recovery=True)
        self.assertTrue(self.run_rows(fixture(),recovery=True)['recovery_sequence_observed'])

if __name__=='__main__': unittest.main()
