"""Bounded lab-only replay/format fault peer. Never use on a vehicle network."""
import argparse,socket,time,struct,json
from protocol import decode_observation,encode_advisory
p=argparse.ArgumentParser();p.add_argument('--bind',default='127.0.0.1');p.add_argument('--peer',default='127.0.0.1');p.add_argument('--port',type=int,default=49092);p.add_argument('--session',type=int,required=True);p.add_argument('--duration-sec',type=float,default=6);p.add_argument('--log',required=True);a=p.parse_args()
first=None;endpoint=None;count=0;last=0;start=time.monotonic()
with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s,open(a.log,'x') as log:
 s.bind((a.bind,a.port));s.settimeout(.1);print('LISTEN fault peer',flush=True)
 while time.monotonic()-start<a.duration_sec:
  try:b,addr=s.recvfrom(1024)
  except socket.timeout:continue
  if addr[0]!=a.peer or (endpoint is not None and addr!=endpoint):continue
  try:o=decode_observation(b)
  except ValueError:continue
  if o['session']!=a.session or o['source']<=last:continue
  last=o['source'];endpoint=addr;count+=1
  if first is None:
   first=encode_advisory(a.session,1,last,.35,1);s.sendto(first,addr);log.write(json.dumps(dict(**o,seq=1,status=1,beta=.35,dropped=False))+'\n');log.flush();continue
  # Replays and well-formed but unknown source, bad hash, invalid version, oversized,
  # NaN payload, foreign session. Bound to 20 packets per observation.
  valid=encode_advisory(a.session,2+count,last,.35,1)
  unknown=encode_advisory(a.session,2+count,last+10000,.35,1)
  foreign=encode_advisory((a.session^1) or 2,2+count,last,.35,1)
  h=bytearray(valid);h[32]^=1
  v=bytearray(valid);v[5]=2
  nan=bytearray(valid);nan[64:72]=struct.pack('!d',float('nan'))
  for packet in [first]*14+[unknown,foreign,h,v,nan,valid+b'X']:s.sendto(packet,addr)
  log.write(json.dumps(dict(source=last,fault_packets=20))+'\n');log.flush()
