"""Export actual C operating points under the shared model; NOT independent expected values."""
import ctypes as C,csv,json,pathlib,math
r=pathlib.Path(__file__).resolve().parents[1];lib=C.CDLL(str(r/'build/host/libevg.so'));d=C.c_double
class Motor(C.Structure):_fields_=[(k,d) for k in ('a','b','c','d')]
class MotorPoint(C.Structure):_fields_=[(k,d) for k in ('mechanical','loss','dc')]
class Battery(C.Structure):_fields_=[(k,d) for k in ('ocv0','ocv50','ocv100','r25','alpha','id','ic','pd','pc')]
class Envelope(C.Structure):_fields_=[(k,d) for k in ('ocv','r','discharge','charge')]
class Point(C.Structure):_fields_=[(k,d) for k in ('current','voltage','terminal','chemical','loss','discriminant')]
lib.evg_motor_loss.argtypes=[C.POINTER(Motor),d,d,C.POINTER(MotorPoint)];lib.evg_battery_policy.argtypes=[d]*6+[C.POINTER(d)]*2;lib.evg_battery_envelope.argtypes=[C.POINTER(Battery),d,d,d,d,C.POINTER(Envelope)];lib.evg_battery_point.argtypes=[C.POINTER(Envelope),d,C.POINTER(Point)];lib.evg_plant_default_parameters.argtypes=[C.POINTER(d)];lib.evg_plant_default_parameters.restype=None
model=json.loads((r/'config/model.json').read_text());v=[x['value'] for x in sorted(model['plant_parameters'].values(),key=lambda x:x['index_1_based'])];arr=(d*56)();lib.evg_plant_default_parameters(arr);assert list(arr)==v
motor=lambda name:Motor(*(model[name+'_motor'][k] for k in ('a_w_per_nm2','b_w_per_rad_s','c_w_per_rad_s2','d_w')))
bp=Battery(*v[27:30],*v[31:37]);f= motor('front');rr=motor('rear');rows=[]
for name,tf,tr,w,z,t in [('propulsion',100,100,300,.8,25),('regen',-100,-100,300,.8,25),('zero_rotating',0,0,300,.8,25),('weak_regen',-1,-1,100,.8,25),('cold',50,75,300,.25,5),('discharge_derate',150,180,750,.12,25),('charge_derate',-150,-180,750,.94,25),('thermal_derate',100,100,500,.8,55),('hot_fixed_load',0,0,300,.8,60),('zero_discharge_soc',0,0,300,.05,25)]:
 mf,mr=MotorPoint(),MotorPoint();ds,cs=d(),d();en=Envelope();pt=Point();assert lib.evg_motor_loss(C.byref(f),tf,w,C.byref(mf))==1 and lib.evg_motor_loss(C.byref(rr),tr,w,C.byref(mr))==1;assert lib.evg_battery_policy(z,t,v[41],v[42],v[43],v[44],C.byref(ds),C.byref(cs))==0;assert lib.evg_battery_envelope(C.byref(bp),z,t,ds,cs,C.byref(en))==0;power=mf.dc+mr.dc+v[40];status=lib.evg_battery_point(C.byref(en),power,C.byref(pt));rows.append(dict(case=name,front_shaft_nm=tf,rear_shaft_nm=tr,omega_radps=w,soc=z,temp_c=t,front_mechanical_w=mf.mechanical,front_loss_w=mf.loss,front_dc_w=mf.dc,rear_mechanical_w=mr.mechanical,rear_loss_w=mr.loss,rear_dc_w=mr.dc,aux_w=v[40],demand_w=power,ocv_v=en.ocv,resistance_ohm=en.r,discharge_limit_w=en.discharge,charge_limit_w=en.charge,status=status,current_a=pt.current if status==0 else '',terminal_voltage_v=pt.voltage if status==0 else '',chemical_w=pt.chemical if status==0 else '',battery_loss_w=pt.loss if status==0 else ''))
with (r/'evidence/c_shared_model_points.csv').open('w',newline='') as fp:
 writer=csv.DictWriter(fp,fieldnames=rows[0]);writer.writeheader();writer.writerows(rows)
print('Exported',len(rows),'C model points; compiled plant defaults equal shared JSON exactly.')
