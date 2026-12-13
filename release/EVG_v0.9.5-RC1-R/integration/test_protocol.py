import sys,unittest,struct,ctypes,math,pathlib
from protocol import *
class Observation(ctypes.Structure):
 _fields_=[('session',ctypes.c_uint64),('id',ctypes.c_uint64),('acquired',ctypes.c_uint64),('value',ctypes.c_double*10),('quality',ctypes.c_uint32)]
class Advisory(ctypes.Structure):
 _fields_=[('session',ctypes.c_uint64),('seq',ctypes.c_uint64),('source',ctypes.c_uint64),('beta',ctypes.c_double),('status',ctypes.c_uint)]
class Tests(unittest.TestCase):
 def setUp(self):self.o=OBS.pack(b'EVG2',1,1,7,11,1_000_000_000,MODEL_HASH,1200,15,399,399,.8,25,.95,0,50,75,0)
 def test_valid(self):self.assertEqual(decode_observation(self.o)['source'],11)
 def test_lengths(self):
  for v in [b'',self.o[:-1],self.o+b'0']:
   with self.assertRaises(ValueError):decode_observation(v)
 def test_bad_header(self):
  for idx in [0,5,7,32,147]:
   x=bytearray(self.o);x[idx]^=1
   with self.assertRaises(ValueError):decode_observation(x)
 def test_nonfinite(self):
  x=bytearray(self.o);x[64:72]=struct.pack('!d',float('nan'))
  with self.assertRaises(ValueError):decode_observation(x)
 def test_invalid_advisory(self):
  for beta in [math.nan,math.inf,-1,1.001]:
   with self.assertRaises(ValueError):encode_advisory(7,5,11,beta,1)
 def test_c_interoperability(self):
  lib=ctypes.CDLL(str(ROOT/'build/host/libevg.so'));lib.evg_encode_observation.argtypes=[ctypes.POINTER(Observation),ctypes.c_void_p];lib.evg_decode_advisory.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.POINTER(Advisory)]
  ob=Observation(7,11,1_000_000_000,(ctypes.c_double*10)(1200,15,399,399,.8,25,.95,0,50,75),0);buf=ctypes.create_string_buffer(148);self.assertEqual(lib.evg_encode_observation(ctypes.byref(ob),buf),1);self.assertEqual(buf.raw,self.o)
  for beta in [0,.35,1]:
   for status in [1,2,3]:
    p=encode_advisory(7,5,11,beta,status);a=Advisory();self.assertEqual(lib.evg_decode_advisory(p,len(p),ctypes.byref(a)),1);self.assertEqual((a.session,a.seq,a.source,a.beta,a.status),(7,5,11,beta,status))
if __name__=='__main__':unittest.main(verbosity=2)
