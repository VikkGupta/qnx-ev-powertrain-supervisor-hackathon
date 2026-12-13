"""Reproduce the delivered offline matrix in one fresh output directory."""
import argparse,pathlib
from run_v094 import run
p=argparse.ArgumentParser();p.add_argument('output',type=pathlib.Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
for s,u,modes in [(1,3,('fixed','nominal','jev','adaptive','oracle','oracle20')),(1,0,('nominal','adaptive')),(12,3,('nominal','oracle20','adaptive')),(13,5,('nominal','oracle20','adaptive'))]:
    for m in modes:run(s,u,m,a.output/f'S{s:02}_U{u}_{m}')
for i in range(1,12):run(1,3,'adaptive',a.output/f'S01_U3_M{i}',f'M{i}',731,200)
