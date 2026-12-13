"""Fixed calibration fault campaign. Holdout seeds distinct from smoke seed 94."""
import argparse,pathlib
from run_v094 import run
from adaptive_jev.measurement_faults import CONFIG
p=argparse.ArgumentParser();p.add_argument('output',type=pathlib.Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
for i in range(1,12):run(1,3,'adaptive',a.output/f'S01_U3_M{i}',f'M{i}',731,200)
