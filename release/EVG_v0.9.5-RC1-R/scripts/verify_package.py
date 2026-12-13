"""Check release manifest. Build/evidence output regeneration may change original evidence."""
import hashlib,pathlib,json
r=pathlib.Path(__file__).resolve().parents[1];m=json.loads((r/'PACKAGE_SHA256.json').read_text());bad=[]
for name,digest in m.items():
 p=r/name
 if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=digest:bad.append(name)
print(f'{len(m)-len(bad)}/{len(m)} original package files match')
if bad:print('Mismatched or missing:',*bad,sep='\n');raise SystemExit(1)
