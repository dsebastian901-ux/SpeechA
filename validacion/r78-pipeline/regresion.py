"""Run every product test on a frozen source tree, in isolated pytest processes."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import xml.etree.ElementTree as ET


def snapshot(root):
    return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest()
            for base in ('proyecto/MRS_Speech_Analytics_v3.6.19_Revision/app',
                         'proyecto/MRS_Speech_Analytics_v3.6.19_Revision/tests',
                         'validacion/r75-inteligencia-conversacional-20261213/especializado/incremental',
                         'validacion/r76-continuidad-speech')
            for p in sorted((root/base).rglob('*.py'))}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--workers',type=int,default=4);a=p.parse_args()
    if not 1<=a.workers<=4:p.error('workers must be 1..4')
    a.root=a.root.resolve();a.output=a.output.resolve()
    if a.output.is_relative_to(a.root):p.error('Logs must remain outside the checkout')
    a.output.mkdir(parents=True,exist_ok=False)
    product=a.root/'proyecto/MRS_Speech_Analytics_v3.6.19_Revision'
    files=sorted((product/'tests').rglob('test_*.py'))
    groups=[files[i::a.workers] for i in range(a.workers)]
    before=snapshot(a.root)
    started=time.perf_counter()
    def work(item):
        i,group=item;xml=a.output/f'shard-{i}.xml';log=a.output/f'shard-{i}.log'
        cmd=[sys.executable,'-m','pytest','-q','--tb=short',f'--junitxml={xml}',
             f'--basetemp={a.output / ("tmp-"+str(i))}']+[str(f) for f in group]
        with log.open('x') as stream:
            done=subprocess.run(cmd,cwd=product,stdout=stream,stderr=subprocess.STDOUT)
        suites=ET.parse(xml).getroot().iter('testsuite')
        totals={k:0 for k in ('tests','failures','errors','skipped')}
        for suite in suites:
            for k in totals:totals[k]+=int(suite.get(k,0))
        return {'shard':i,'exit_code':done.returncode,'files':len(group),**totals}
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        results=list(pool.map(work,enumerate(groups)))
    report={'source_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=a.root,text=True).strip(),
            'source_unchanged_during_run':before==snapshot(a.root),'source_sha256':before,
            'test_files':len(files),'workers':a.workers,'shards':results,
            'wall_seconds':time.perf_counter()-started,
            'all_passed':all(r['exit_code']==0 for r in results)}
    for k in ('tests','failures','errors','skipped'):report[k]=sum(r[k] for r in results)
    report['passed']=report['tests']-report['failures']-report['errors']-report['skipped']
    with (a.output/'summary.json').open('x') as f:json.dump(report,f,indent=2)
    print(json.dumps({k:v for k,v in report.items() if k!='source_sha256'},indent=2))
    return 0 if report['all_passed'] and report['source_unchanged_during_run'] else 1
if __name__=='__main__':sys.exit(main())
