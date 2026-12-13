"""Optional matplotlib plots from audit JSON and raw advisor logs."""
import argparse,pathlib,json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
p=argparse.ArgumentParser();p.add_argument('audit',type=pathlib.Path);p.add_argument('output',type=pathlib.Path);p.add_argument('--raw',type=pathlib.Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True);data=json.loads(a.audit.read_text())
labels=['S01-U3\nM0','S01-U3\n100 W noise','S12-U3\nM0','S13-U5\nM0'];keys=['S01_U3_adaptive','S01_U3_M2','S12_U3_adaptive','S13_U5_adaptive'];y=[100*data['comparisons'][k]['recovery'] for k in keys]
fig,ax=plt.subplots(figsize=(8,4.2));bars=ax.bar(labels,y);ax.axhline(80,ls='--',label='Noise-free target (80%)');ax.axhline(50,ls=':',label='100 W noise target (50%)');ax.bar_label(bars,fmt='%.1f%%',padding=3);ax.set_ylim(0,110);ax.set_ylabel('Recovered reference opportunity (%)');ax.set_title('Adaptive JEV: matched mechanical performance');ax.legend(loc='lower right');fig.tight_layout();fig.savefig(a.output/'recovery.png',dpi=180);plt.close(fig)
if a.raw:
    rows=[json.loads(x) for x in (a.raw/'advisor.jsonl').open()];t=[r['model_ns']/1e9 for r in rows];front=[r['front']['a'] for r in rows];rear=[r['rear']['a'] for r in rows];truth=[.065 if z<=8 else .18 for z in t]
    fig,ax=plt.subplots(figsize=(9,4.3));ax.plot(t,front,label='Front estimate');ax.plot(t,rear,label='Rear estimate');ax.plot(t,truth,'--',label='Rear truth (evaluator only)');ax.set_ylabel('Loss coefficient (W/Nm²)');ax.set_xlabel('Model time (s)');ax.set_title('S01-U3: online parameter identification');ax.legend();fig.tight_layout();fig.savefig(a.output/'s01_identification.png',dpi=180);plt.close(fig)
    fig,ax=plt.subplots(figsize=(9,4.3));ax.plot(t,[r['beta'] for r in rows],label='Advised front share');ax.plot(t,[r['q'] for r in rows],label='Confidence score');ax.axvline(8,ls='--',label='Rear-loss step');ax.set_ylim(-.03,1.03);ax.set_xlabel('Model time (s)');ax.set_ylabel('Fraction');ax.set_title('S01-U3: adaptive preference and confidence');ax.legend();fig.tight_layout();fig.savefig(a.output/'s01_advisory.png',dpi=180);plt.close(fig)
