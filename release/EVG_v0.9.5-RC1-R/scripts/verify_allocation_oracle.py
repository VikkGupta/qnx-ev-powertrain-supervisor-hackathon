"""Independent 50-digit Decimal reference. No production solver in oracle.
For each total q, the split power range follows from the minimum (clamped
vertex) and maximum (endpoints). Partition q by affine bound/vertex crossings,
then by analytic power roots. This differs from C's box-edge/tangent search.
"""
import ctypes as C, decimal as D, pathlib, json, random, math
D.getcontext().prec=50
N=D.Decimal; Z=N(0); O=N(1); E=N('1e-36')
r=pathlib.Path(__file__).resolve().parents[1]
lib=C.CDLL(str(r/'build/host/libevg.so'))
class Plant(C.Structure):
    _fields_=[('parameter',C.c_double*56),('state',C.c_double*8),('tick',C.c_uint64),('initialized',C.c_uint32)]
class Preference(C.Structure):
    _fields_=[('status',C.c_int),('beta',C.c_double)]
class Result(C.Structure):
    _fields_=[(k,C.c_double) for k in ('demand','front','rear','delivered','shortfall','preferred','actual','terminal')]+[('flags',C.c_uint32)]
lib.evg_plant_init_default.argtypes=[C.POINTER(Plant)];lib.evg_plant_init_default.restype=C.c_int
lib.evg_allocate.argtypes=[C.POINTER(Plant)]+[C.c_double]*5+[C.POINTER(Preference),C.POINTER(Result)];lib.evg_allocate.restype=C.c_int
lib.evg_allocation_finalize.argtypes=[C.POINTER(Plant)]+[C.c_double]*5+[C.POINTER(C.c_double)]*3;lib.evg_allocation_finalize.restype=C.c_int
config=json.loads((r/'config/model.json').read_text()); index={k:v['index_1_based']-1 for k,v in config['plant_parameters'].items()}
def n(x):return N(str(x))
def clip(v):return max(Z,min(O,v))
def roots(a,b,c):
    if a==0:return [-c/b] if b else []
    dis=b*b-4*a*c
    return [] if dis<0 else [(-b-dis.sqrt())/(2*a),(-b+dis.sqrt())/(2*a)]
def physical(p,d,mu,pf,pr):
    v={k:n(p.parameter[i]) for k,i in index.items()};vx,z,t=map(n,(p.state[0],p.state[6],p.state[7]));d,mu,pf,pr=map(n,(d,mu,pf,pr));sgn=-O if d<0 else O
    r0=v['wheel_radius_m'];eta=v['gear_efficiency'];C0=v['auxiliary_power_w'];quad=[];caps=[];linear=[];gear=[]
    for ax,prior,gcap,other in [('front',pf,N(150),'b_cg_to_rear_m'),('rear',pr,N(180),'a_cg_to_front_m')]:
        g=v[ax+'_gear_ratio'];w=vx/r0*g;k=g*(eta if d>=0 else O/eta);gear.append(k)
        peak=v[ax+'_motor_regen_torque_nm'] if d<0 else min(v[ax+'_motor_peak_torque_nm'],v[ax+'_motor_peak_power_w']/max(w,O))
        slew=Z if prior*sgn<0 else abs(prior)+20
        cap=min(peak,gcap,slew)*k
        tire=mu*v['mass_kg']*v['gravity_mps2']*v[other]/v['wheelbase_m']*r0
        caps.append(Z if z<=N('.10') or z>=N('.95') or t>=60 else min(cap,tire))
        loss=config[ax+'_motor'];quad.append(n(loss['a_w_per_nm2'])/k**2);linear.append(sgn*w/k)
        C0+=n(loss['b_w_per_rad_s'])*w+n(loss['c_w_per_rad_s2'])*w*w+n(loss['d_w'])
    # Independently derive envelope from I limits and SOC/thermal scales.
    ocv=v['ocv_at_soc_0_v']+2*z*(v['ocv_at_soc_50_v']-v['ocv_at_soc_0_v']) if z<=N('.5') else v['ocv_at_soc_50_v']+(2*z-1)*(v['ocv_at_soc_100_v']-v['ocv_at_soc_50_v'])
    R=v['pack_resistance_at_25c_ohm']*(1+v['resistance_temp_coefficient_per_k']*(t-25));Id=min(v['max_discharge_current_a'],ocv/(2*R));Ic=v['max_charge_current_a']
    th=clip((v['thermal_safe_c']-t)/(v['thermal_safe_c']-v['thermal_derate_start_c']))
    ds=clip((z-v['minimum_soc_fraction'])/(n(config['policy']['discharge_full_soc'])-v['minimum_soc_fraction']))*th
    cs=clip((v['maximum_soc_fraction']-z)/(v['maximum_soc_fraction']-n(config['policy']['charge_full_soc'])))*th
    upper=min(v['max_discharge_power_w'],Id*(ocv-Id*R))*ds
    lower=-min(v['max_charge_power_w'],Ic*(ocv+Ic*R))*cs
    return *quad,*linear,C0,*caps,lower,upper,abs(d),*gear

def expected(model,beta):
    af,ar,bf,br,c,F,R,lo,hi,d,_,_=model;Q=min(d,F+R);beta=n(beta)
    star=(ar/(af+ar),(br-bf)/(2*(af+ar)))
    def poly(line):
        m,k=line;return (af*m*m+ar*(1-m)**2,2*af*m*k-2*ar*(1-m)*k+bf*m+br*(1-m),(af+ar)*k*k+(bf-br)*k+c)
    def val(q,x):return af*x*x+ar*(q-x)**2+bf*x+br*(q-x)+c
    def bounds(q):return max(Z,q-R),min(q,F)
    def feasible(q):
        l,h=bounds(q);v=max(l,min(h,star[0]*q+star[1]));a,b=val(q,l),val(q,h)
        return l<=h+E and val(q,v)<=hi+E and max(a,b)>=lo-E
    if feasible(Q):q=Q
    else:
        cuts=[Z,Q]+[x for x in (F,R) if 0<x<Q]
        for m,k in [(Z,Z),(O,-R),(Z,F),(O,Z)]:
            if star[0]!=m:
                x=(k-star[1])/(star[0]-m)
                if 0<x<Q:cuts.append(x)
        cuts=sorted(set(cuts));pts=list(cuts)
        for a,b in zip(cuts,cuts[1:]):
            mid=(a+b)/2;L=(Z,Z) if mid<=R else (O,-R);H=(O,Z) if mid<=F else (Z,F)
            line=star;v=star[0]*mid+star[1]
            if v<L[0]*mid+L[1]:line=L
            elif v>H[0]*mid+H[1]:line=H
            for u,level in [(line,hi),(L,lo),(H,lo)]:
                k,j,t=poly(u)
                pts.extend(x for x in roots(k,j,t-level) if a<x<b)
        pts=sorted(set(pts));valid=[x for x in pts if feasible(x)]
        for a,b in zip(pts,pts[1:]):
            if feasible((a+b)/2):valid.append(b)
        if not valid:return None
        q=max(valid)
    l,h=bounds(q);want=max(l,min(h,beta*q));A=af+ar;B=bf-br-2*ar*q;C0=ar*q*q+br*q+c
    xs=[l,h,want,max(l,min(h,star[0]*q+star[1]))]+[x for level in (lo,hi) for x in roots(A,B,C0-level) if l<=x<=h]
    valid=[x for x in xs if lo-E<=val(q,x)<=hi+E]
    if not valid:
        # q may be a root rounded by Decimal; independently allow only a tiny oracle arithmetic epsilon.
        valid=[x for x in xs if lo-N('1e-30')<=val(q,x)<=hi+N('1e-30')]
    if not valid:raise AssertionError(('oracle no split',model,q,xs))
    x=min(valid,key=lambda x:abs(x-want));return q,abs(x/q-beta) if q else Z

rng=random.Random(9101);fail=[];maxq=0.;maxbeta=0.;valid=0;invalid=0;full=0;partial=0;final_bad=0
for i in range(1600):
    p=Plant();assert lib.evg_plant_init_default(C.byref(p))==0
    p.state[0]=rng.uniform(.5,54);p.state[6]=rng.choice([.05,.10,.95,rng.uniform(.051,.949)]);p.state[7]=rng.choice([25,50,55,60,rng.uniform(-30,59.9)])
    if i%4==0:p.parameter[12]=rng.uniform(7,10);p.parameter[13]=rng.uniform(7,10)
    if i%3==0:p.parameter[35]=rng.uniform(0,100000);p.parameter[36]=rng.uniform(0,100000)
    d=rng.uniform(-3800,3800);mu=rng.uniform(.05,1.3);sgn=rng.choice([-1,1]);pf=sgn*rng.uniform(0,150);pr=sgn*rng.uniform(0,180)
    if i%7==0:pf=pr=0
    if i%19==0:d=0
    beta=rng.choice([0,1,.5,rng.random()]);ref=physical(p,d,mu,pf,pr);ex=expected(ref,beta)
    pref=Preference(1,beta);out=Result();rc=lib.evg_allocate(C.byref(p),d,mu,0,pf,pr,C.byref(pref),C.byref(out))
    reason=None
    if ex is None:
        invalid+=1
        if rc!=2:reason='expected infeasible'
    elif rc!=0:reason='unexpected rejection'
    else:
        valid+=1;q,bdev=map(float,ex);delivered=abs(out.delivered);dq=abs(delivered-q);maxq=max(maxq,dq)
        if q>=abs(d)-1e-6:full+=1
        else:partial+=1
        af,ar,bf,br,c,F,R,lo,hi,_,kf,kr=map(float,ref);x=abs(out.front)*kf;y=abs(out.rear)*kr;power=af*x*x+ar*y*y+bf*x+br*y+c
        if dq>1e-5:reason='total objective mismatch'
        elif x>F+1e-7 or y>R+1e-7 or x+y>abs(d)+1e-7 or power<lo-1e-7 or power>hi+1e-7 or out.front*d<0 or out.rear*d<0:reason='feasibility/authority'
        elif q>1e-5:
            db=abs(abs(x/(x+y)-beta)-bdev);maxbeta=max(maxbeta,db)
            if db>1e-5:reason='preference objective mismatch'
        f=C.c_double(out.front);rr=C.c_double(out.rear);w=C.c_double()
        status=lib.evg_allocation_finalize(C.byref(p),d,mu,0,pf,pr,C.byref(f),C.byref(rr),C.byref(w))
        if status!=0 or abs(w.value-out.delivered)>1e-5:
            final_bad+=1;reason=reason or 'final physical check mismatch'
    if reason:fail.append(dict(i=i,reason=reason,status=rc,expected=None if ex is None else list(map(float,ex)),actual=[out.front,out.rear,out.delivered,out.actual,out.terminal],d=d,mu=mu,beta=beta,prior=[pf,pr],state=list(p.state),pd=p.parameter[35],pc=p.parameter[36],gear=[p.parameter[12],p.parameter[13]]))
result=dict(cases=1600,seed=9101,feasible=valid,oracle_infeasible=invalid,full=full,partial=partial,max_abs_total_error_nm=maxq,max_abs_preference_deviation_error=maxbeta,final_check_failures=final_bad,failures=len(fail),first_failures=fail[:12],scope='Independent Decimal q interval oracle; randomized nominal/custom motor ratios and pack power limits, not exhaustive')
print(json.dumps(result,indent=2));raise SystemExit(bool(fail))
