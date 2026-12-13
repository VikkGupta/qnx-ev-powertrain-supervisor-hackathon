"""Exact replay of original nominal journeys against supplied v0.9.3.1 evidence ZIP."""
import argparse,hashlib,pathlib,tempfile,zipfile,subprocess,json,os
ROOT=pathlib.Path(__file__).resolve().parents[1];p=argparse.ArgumentParser();p.add_argument('original_evidence_zip',type=pathlib.Path);p.add_argument('--report',type=pathlib.Path,required=True);a=p.parse_args();res=[]
with zipfile.ZipFile(a.original_evidence_zip) as z,tempfile.TemporaryDirectory() as tmp:
    for s in range(7,14):
        n=f'S{s:02}_U0_nominal';paths=[pathlib.Path(tmp)/(n+'_'+k+'.csv') for k in ('obs','out')];exe=ROOT/'build/host/evg_journey_compare';exe=exe.with_suffix('.exe') if os.name=='nt' else exe
        subprocess.run([str(exe),str(s),'0','nominal',*map(str,paths)],check=True,capture_output=True)
        for f in paths:
            h=hashlib.sha256(f.read_bytes()).hexdigest();ref=hashlib.sha256(z.read('journey_runs/'+f.name)).hexdigest();res.append(dict(file=f.name,match=h==ref,actual=h,reference=ref));f.unlink()
a.report.write_text(json.dumps(res,indent=2));print(sum(x['match'] for x in res),'/',len(res),'exact byte matches');raise SystemExit(not all(x['match'] for x in res))
