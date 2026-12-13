"""Independent high-precision interval oracle for the C quadratic limiter.
Host POSIX only; no production implementation imported for expected values.
"""
import ctypes as C, decimal as D, pathlib,random,json,math
r=pathlib.Path(__file__).resolve().parents[1];lib=C.CDLL(str(r/'build/host/libevg.so'));d=C.c_double;lib.evg_power_scale.argtypes=[d]*5+[C.POINTER(d)];lib.evg_power_scale.restype=C.c_int
D.getcontext().prec=60;dec=D.Decimal

def oracle(a,b,c,lo,hi):
 a,b,c,lo,hi=map(dec,(a,b,c,lo,hi));p=lambda x:a*x*x+b*x+c;roots=[dec(0),dec(1)]
 for t in (lo,hi):
  if a:
   disc=b*b-4*a*(c-t)
   if disc>=0:roots.extend([(-b-disc.sqrt())/(2*a),(-b+disc.sqrt())/(2*a)])
  elif b:roots.append((t-c)/b)
 roots=sorted(set(x for x in roots if 0<=x<=1)); eps=dec('1e-48')
 candidates=[x for x in roots if lo-eps<=p(x)<=hi+eps]
 for l,h in zip(roots,roots[1:]):
  if lo<=p((l+h)/2)<=hi:candidates.append(h)
 return max(candidates) if candidates else None
rng=random.Random(900);cases=[(4,-4,1,0,0),(100,-100,20,-1,5),(0,0,3,3,3),(0,1,0,0,.5),(1,0,0,1,1)]
for j in range(5000):
 a=rng.randrange(0,200000);b=rng.randrange(-300000,300001);c=rng.randrange(-5000,20001);lo=rng.randrange(-160000,20000);hi=rng.randrange(lo,260001);cases.append((a,b,c,lo,hi))
maxerr=0;bad=[];yes=0
for case in cases:
 expect=oracle(*case);x=d();rc=lib.evg_power_scale(*case,C.byref(x));ok=(rc==0) if expect is None else rc==1 and abs(x.value-float(expect))<=1e-8
 if expect is not None and rc==1:
  yes+=1;maxerr=max(maxerr,abs(x.value-float(expect)));a,b,c,lo,hi=case;actual=(a*x.value+b)*x.value+c;ok=ok and lo-1e-7<=actual<=hi+1e-7 and 0<=x.value<=1
 if not ok:bad.append({'case':case,'expected':str(expect),'status':rc,'actual':x.value})
result={'cases':len(cases),'feasible_returned':yes,'failures':len(bad),'max_abs_lambda_error':maxerr,'first_failures':bad[:10],'seed':900,'scope':'Decimal roots+interval oracle, randomized integer coefficients; not exhaustive floating point verification'};print(json.dumps(result,indent=2));raise SystemExit(bool(bad))
