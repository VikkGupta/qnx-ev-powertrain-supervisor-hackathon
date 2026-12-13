"""Bounded private-VM test peer. Send only to the configured observed endpoint."""
import argparse,sys,socket,json,struct,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--bind',required=True);p.add_argument('--peer',required=True);p.add_argument('--port',type=int,required=True);p.add_argument('--session',type=int,required=True);p.add_argument('--log',required=True);p.add_argument('--case',choices=['wrong-session','bad-beta','replay','stale','unknown-source','wrong-version','bad-hash','oversize','nan-beta','inf-beta','bad-status','truncated','constraint','demand','lease-probe'],required=True);a=p.parse_args()
sys.path.insert(0,str(Path(a.root)/'integration'))
from protocol import decode_observation_v2,encode_advisory_v2
enc=encode_advisory_v2
last=0;endpoint=None;first=None;held=None
with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock,open(a.log,'x') as f:
 sock.bind((a.bind,a.port));sock.settimeout(.2);print('LISTEN',flush=True)
 while True:
  try:b,addr=sock.recvfrom(1024)
  except socket.timeout:continue
  if addr[0]!=a.peer or (endpoint is not None and addr!=endpoint):continue
  try:o=decode_observation_v2(b)
  except ValueError:continue
  if o['session']!=a.session or o['source']<=last:continue
  endpoint=addr;last=o['source'];t=o['model_ns']/1e9;beta=.35;seq=last;src=last;kind='valid';packet=None
  if a.case=='constraint':beta=1. if t<12 else 0.
  elif a.case=='lease-probe':
   # Sparse valid advice, with no synthetic timestamps and no delayed clock.
   # One reply per 250 ms inside the test window; normal before/after.
   if 3<=t<20 and ((last-1)//5)%5:kind='withheld';packet=b''
  elif a.case=='demand':
   # Withhold the final observation before the S12 30s demand sign transition;
   # submit it exactly once at the next observation. No future data in controller.
   if 29.90<=t<30:
    held=o;kind='withheld';packet=b''
   elif 30<=t<30.05 and held:
    src=held['source'];seq=src;beta=.99;kind='demand-probe';packet=enc(a.session,seq,src,beta,1)
   elif 30.05<=t<30.20:kind='withheld';packet=b''
  elif 4<=t<8:
   kind=a.case;beta=.99
   if a.case=='stale':
    if held is None:held=o
    if t<4.2:kind='withheld';packet=b''
    else:src=held['source'];packet=enc(a.session,seq,src,beta,1)
   elif a.case=='replay':packet=first
   elif a.case=='wrong-session':packet=enc(a.session^1,seq,src,beta,1)
   elif a.case=='unknown-source':packet=enc(a.session,seq,src+100000,beta,1)
   else:
    q=bytearray(enc(a.session,seq,src,beta,1))
    if a.case=='bad-beta':q[64:72]=struct.pack('!d',1.25)
    if a.case=='nan-beta':q[64:72]=struct.pack('!d',float('nan'))
    if a.case=='inf-beta':q[64:72]=struct.pack('!d',float('inf'))
    if a.case=='bad-status':q[72]=255
    if a.case=='truncated':q=q[:-1]
    if a.case=='wrong-version':q[5]=1
    if a.case=='bad-hash':q[32]^=1
    if a.case=='oversize':q+=b'X'
    packet=bytes(q)
  if packet is None:packet=enc(a.session,seq,src,beta,1)
  if first is None and kind=='valid':first=packet
  if packet:sock.sendto(packet,addr)
  f.write(json.dumps(dict(**o,seq=seq,beta=beta,status=1,dropped=not bool(packet),kind=kind,packet_source=src,packet_hex=packet.hex()))+'\n');f.flush()
