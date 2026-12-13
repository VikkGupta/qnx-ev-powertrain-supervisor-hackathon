"""Build native model tests and target application without modifying baseline."""
import argparse,hashlib,json,os,pathlib,subprocess,sys
r=pathlib.Path(__file__).resolve().parents[1];ap=argparse.ArgumentParser();ap.add_argument('--qnx',action='store_true');ap.add_argument('--runtime-variants',action='store_true',help='also build isolated endurance and late-wake binaries');ap.add_argument('--offline',action='store_true',help='portable C only; no POSIX socket/runtime');a=ap.parse_args();b=r/'build'/('qnx' if a.qnx else 'host');b.mkdir(parents=True,exist_ok=True)
(b/'BUILD_SHA256.json').unlink(missing_ok=True)
for name in ['generate_config','generate_vectors','generate_scenarios','generate_journeys']:subprocess.run([sys.executable,str(r/'scripts'/f'{name}.py'),'--check'],check=True,cwd=r)
cc=['qcc','-Vgcc_ntox86_64'] if a.qnx else [os.environ.get('CC','gcc')]
flags=cc+['-std=c99','-O2','-Wall','-Wextra','-Werror','-pedantic','-Icommon'];core=sorted(str(p.relative_to(r)) for p in (r/'src').glob('*.c'))
names=['test_energy_v090','test_reference_vectors','test_guardian','test_guardian_time','test_dispatch','test_schedule_math','test_allocation','test_link','test_v093','test_v0931','test_link_v2','test_measurement','test_runtime_timer']
apps=['evg_qnx_rt_app','evg_energy_compare','evg_allocation_compare','evg_dynamic_compare','evg_journey_compare']
if a.offline and a.runtime_variants:ap.error('runtime variants require native runtime build')
if a.runtime_variants:apps+=['evg_qnx_rt_app_endurance','evg_qnx_rt_app_wake_test']
if a.offline:
 names.remove('test_runtime_timer');names.remove('test_link');names.remove('test_link_v2');apps.remove('evg_qnx_rt_app');core.remove('src/evg_link.c')
for n in names+apps:
 source='app/evg_qnx_rt_main.c' if n.startswith('evg_qnx_rt_app') else 'app/'+n+'.c' if n.startswith('evg_') else 'tests/'+n+'.c'
 opts=['-pthread'] if not a.qnx and n.startswith('evg_qnx_rt_app') else []
 extra=['app/evg_runtime_timer.c'] if n.startswith('evg_qnx_rt_app') or n=='test_runtime_timer' else []
 suffix='.exe' if os.name=='nt' and not a.qnx else ''
 defines=['-DEVG_RT_MAX_SECONDS=600u'] if n.endswith('_endurance') else ['-DEVG_RC1_WAKE_TEST=1'] if n.endswith('_wake_test') else []
 subprocess.run(flags+defines+core+extra+[source,'-lm']+(['-lsocket'] if a.qnx else [])+opts+['-o',str(b/(n+suffix))],cwd=r,check=True);print('BUILT',n,flush=True)
if not a.qnx and os.name=='posix':subprocess.run(flags+['-shared','-fPIC']+core+['-lm','-o',str(b/'libevg.so')],cwd=r,check=True)

# Manifest of successful build only; no stale success record after failed build.
manifest={'scope':'QNX native cross-build' if a.qnx else 'host build','source_manifest_sha256':hashlib.sha256((r/'PACKAGE_SHA256.json').read_bytes()).hexdigest(),'runtime_variants':a.runtime_variants,'binaries':{}}
for n in names+apps:
 p=b/(n+('.exe' if os.name=='nt' and not a.qnx else ''));manifest['binaries'][p.name]={'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'bytes':p.stat().st_size}
(b/'BUILD_SHA256.json').write_text(json.dumps(manifest,indent=2)+'\n')
