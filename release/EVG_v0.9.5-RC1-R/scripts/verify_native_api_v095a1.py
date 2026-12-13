"""Compile QNX timer adapter against a minimal fake API; verify flags/error mapping.
This tests our calls, NOT real QNX headers, ABI, permissions, or timing."""
import os,pathlib,subprocess,tempfile
R=pathlib.Path(__file__).resolve().parents[1];cc=os.environ.get('CC','gcc')
src=(R/'app/evg_runtime_timer.c').read_text()
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);(d/'sys').mkdir()
 (d/'sys/neutrino.h').write_text('''#include <stdint.h>\n#define TIMER_TOLERANCE 0x1000\n#define _NTO_TIMEOUT_NANOSLEEP 0x2000\nint TimerTimeout(int,unsigned,const void *,const uint64_t *,uint64_t *);\n''')
 (d/'test.c').write_text(r'''#define _POSIX_C_SOURCE 200809L
#include "evg_runtime_timer.h"
#include <sys/neutrino.h>
#include <time.h>
#include <assert.h>
#include <errno.h>
#include <stdio.h>
static unsigned count;static int fail;
int TimerTimeout(int clock,unsigned flags,const void *notify,const uint64_t *value,uint64_t *old){
 assert(clock==CLOCK_MONOTONIC && notify==NULL && value!=NULL);++count;
 if(count==1){assert(flags==TIMER_TOLERANCE && *value==10000 && old);*old=123;}
 else if(count==2){assert(flags==TIMER_TOLERANCE && *value==10000 && !old);}
 else {assert(flags==(_NTO_TIMEOUT_NANOSLEEP|TIMER_ABSTIME) && *value==987654321 && !old);}
 if(fail){errno=EPERM;return -1;}return 0;
}
int main(void){evg_timer_t t={EVG_TIMER_HRT,10000,0};const evg_timer_ops_t *o=&evg_system_timer_ops;
 assert(o->native_supported);assert(evg_timer_init(&t,o)==0&&t.previous_tolerance_ns==123);
 assert(o->tolerance(10000,NULL)==0);assert(o->sleep_abs(EVG_TIMER_HRT,987654321)==0);
 fail=1;assert(o->sleep_abs(EVG_TIMER_NATIVE,987654321)==EPERM);assert(count==4);puts("PASS fake native API flags, absolute deadline, tolerance and errno");return 0;}
''')
 for name,code,expected in [('original',src,True),('missing_absolute',src.replace('_NTO_TIMEOUT_NANOSLEEP|TIMER_ABSTIME','_NTO_TIMEOUT_NANOSLEEP'),False)]:
  (d/'timer.c').write_text(code);exe=d/'test'
  subprocess.run([cc,'-std=c99','-Wall','-Wextra','-Werror','-pedantic','-D__QNXNTO__','-I'+str(d),'-I'+str(R/'app'),str(d/'timer.c'),str(d/'test.c'),'-o',str(exe)],check=True)
  p=subprocess.run([str(exe)],cwd=d,capture_output=True,text=True);assert (p.returncode==0)==expected
  print(name,p.returncode,p.stdout.strip())
print('PASS absolute-flag mutation detected (fake API only)')
