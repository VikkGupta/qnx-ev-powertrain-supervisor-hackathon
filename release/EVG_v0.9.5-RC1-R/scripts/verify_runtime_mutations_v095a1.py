"""Compile deliberately broken timer helper copies; test rejection. Linux GCC only."""
import os,pathlib,subprocess,tempfile
R=pathlib.Path(__file__).resolve().parents[1];original=(R/'app/evg_runtime_timer.c').read_text();cc=os.environ.get('CC','gcc')
mutations={
 'ignore_init_permission':('return ops->tolerance(timer->tolerance_ns,&timer->previous_tolerance_ns);','(void)ops->tolerance(timer->tolerance_ns,&timer->previous_tolerance_ns); return 0;'),
 'ignore_wait_permission':('if (rc) return obs->error=rc;\n        }','(void)rc;\n        }'),
 'accept_early':('if (obs->wake_ns>=deadline) return 0;','if (obs->wake_ns<deadline || obs->wake_ns>=deadline) return 0;'),
 'change_retry_deadline':('if (rc==EINTR) { ++obs->interrupts; continue; }','if (rc==EINTR) { ++obs->interrupts; ++deadline; continue; }'),
 'ignore_stop':('if (*stop) return obs->error=ECANCELED;','if (*stop) return obs->error=EIO;'),
 'skip_tolerance_on_wait':('rc=ops->tolerance(timer->tolerance_ns,NULL);','rc=0;'),
 'swallow_sleep_error':('if (rc) return obs->error=rc;\n        if (*stop)','(void)rc;\n        if (*stop)'),
}
with tempfile.TemporaryDirectory() as d:
    d=pathlib.Path(d)
    for label,(a,b) in mutations.items():
        assert original.count(a)>=1,label
        f=d/'mutant.c';f.write_text(original.replace(a,b,1));exe=d/'test'
        subprocess.run([cc,'-std=c99','-Wall','-Wextra','-Werror','-pedantic','-I'+str(R/'app'),str(f),str(R/'tests/test_runtime_timer.c'),'-o',str(exe)],check=True)
        result=subprocess.run([str(exe)],cwd=d,capture_output=True,text=True,timeout=5)
        assert result.returncode!=0,('survived',label)
        print('PASS killed',label,'exit',result.returncode)
print(f'{len(mutations)}/{len(mutations)} timer logic mutations detected')
