#!/usr/bin/env python3
"""Run named Phase 0 task prompts through the isolated lab profile and summarize captures."""
import json, os, subprocess, sys, time
from pathlib import Path
LAB=Path('<AOA_LAB_ROOT>')
tasks=json.loads((LAB/'tasks/tasks.json').read_text())

def main():
    names=sys.argv[1:] or list(tasks)
    for name in names:
        prompt=tasks[name]
        run_id='phase0-'+name+'-'+time.strftime('%Y%m%d-%H%M%S')
        env={**os.environ,'LAB_RUN_ID':run_id}
        t0=time.time()
        r=subprocess.run([str(LAB/'scripts/hermes-lab'),'-z',prompt],capture_output=True,text=True,timeout=900,env=env)
        out=LAB/'results/phase0'/run_id
        out.mkdir(parents=True,exist_ok=True)
        (out/'prompt.txt').write_text(prompt)
        (out/'stdout.txt').write_text(r.stdout or '')
        (out/'stderr.txt').write_text(r.stderr or '')
        (out/'summary.json').write_text(json.dumps({'task':name,'run_id':run_id,'rc':r.returncode,'wall_s':round(time.time()-t0,1),'prompt':prompt},indent=2))
        print(name, run_id, 'rc', r.returncode, 'wall', round(time.time()-t0,1))
if __name__=='__main__': main()
