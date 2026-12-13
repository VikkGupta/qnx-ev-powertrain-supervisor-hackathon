"""Independent arithmetic corner check against the compiled controller view.
Linux host ctypes; uses raw model parameter ordering, not C loss/battery helper.
"""
import ctypes as C, pathlib, json, math
r=pathlib.Path(__file__).resolve().parents[1];lib=C.CDLL(str(r/'build/host/libevg.so'))
class Plant(C.Structure):_fields_=[('parameter',C.c_double*56),('state',C.c_double*8),('tick_index',C.c_uint64),('initialized',C.c_uint32)]
lib.evg_plant_init_default.argtypes=[C.POINTER(Plant)];lib.evg93_controller_view.argtypes=[C.POINTER(Plant),C.c_int,C.POINTER(Plant)]
lib.evg93_robust_point.argtypes=[C.POINTER(Plant),C.c_double,C.c_double]
def limits(p):
 z,t=p.state[6],p.state[7];v=p.parameter;ocv=620+186*z;rr=.035*(1-.006*(t-25));thermal=max(0,min(1,(60-t)/10));ds=max(0,min(1,(z-.05)/.1))*thermal;cs=max(0,min(1,(.95-z)/.05))*thermal;ii=min(360,ocv/(2*rr));return min(v[35],ii*(ocv-ii*rr))*ds,min(v[36],200*(ocv+200*rr))*cs
def power(f,g,w,af,ar):return (f+g)*w+af*f*f+ar*g*g+.01*w*w+2450
n=points=accepted=rejected=views=0;worst=0;corner_discrepancies=0
for soc in [.08,.12,.5,.8,.93,.949]:
 for temp in [0,25,52,58,60]:
  for speed in [5,15,40,55]:
   p=Plant();q=Plant();assert lib.evg_plant_init_default(C.byref(p))==0;p.state[6]=soc;p.state[7]=temp;p.state[0]=speed;D,G=limits(p);w=speed*9/.338
   result=lib.evg93_controller_view(C.byref(p),1,C.byref(q));n+=1
   if result:
    views+=1;d,g=limits(q);assert D-d>=.06*150**2+.115*180**2-1e-8 and G-g>=.03*150**2+.02*180**2-1e-8
   else:assert D<=5076.000001 or G<=1323.000001,(D,G)
   for f in [-150,-75,0,75,150]:
    for t in [-180,-90,0,90,180]:
     if f*t<0:continue
     points+=1;lo=power(f,t,w,.09,.045);hi=power(f,t,w,.18,.18);expected=lo>=-G and hi<=D;got=bool(lib.evg93_robust_point(C.byref(p),f,t));assert got==expected,(soc,temp,speed,f,t,lo,hi,D,G,got)
     if got:accepted+=1
     else:rejected+=1
     if result:
      nom=power(f,t,w,.12,.065)
      if -g<=nom<=d:assert expected
print(json.dumps({'scope':'Independent arithmetic corner audit of compiled controller power margins and extreme-model gate; not physical validation','state_cases':n,'conservative_views_available':views,'candidate_points':points,'accepted':accepted,'rejected':rejected,'failures':0},indent=2))
