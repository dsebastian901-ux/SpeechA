"""Complete product regression, immutable start/end identity, optional time balancing."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import argparse,hashlib,json,subprocess,sys,time,xml.etree.ElementTree as E


def snapshot(root):
    names=subprocess.check_output(['git','ls-files','--',
        'proyecto/MRS_Speech_Analytics_v3.6.19_Revision/app','proyecto/MRS_Speech_Analytics_v3.6.19_Revision/tests',
        'validacion/r78-validacion-portable','validacion/r78-windows11','validacion/r78-auditoria-real01','validacion/r79-integracion-normativa-rendimiento',
        'validacion/r75-inteligencia-conversacional-20261213/especializado/incremental','validacion/r76-continuidad-speech'],cwd=root,text=True).splitlines()
    return {n:hashlib.sha256((root/n).read_bytes()).hexdigest() for n in names if (root/n).is_file() and Path(n).suffix in ('.py','.json','.cmd','.yaml','.yml')}


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--timings',type=Path);a=p.parse_args();a.root=a.root.resolve();a.output=a.output.resolve()
    if a.output.is_relative_to(a.root):p.error('Use una carpeta privada fuera del checkout')
    a.output.mkdir(parents=True,exist_ok=False)
    product=a.root/'proyecto/MRS_Speech_Analytics_v3.6.19_Revision';files=sorted((product/'tests').rglob('test_*.py'));groups=[[] for _ in range(4)];costs={}
    if a.timings:
        for xml in a.timings.glob('shard-*.xml'):
            for case in E.parse(xml).getroot().iter('testcase'):
                module=(case.get('classname') or '').split('.')
                if len(module)>1:costs[module[1]+'.py']=costs.get(module[1]+'.py',0)+float(case.get('time') or 0)
        loads=[0.0]*4
        for f in sorted(files,key=lambda f:(-costs.get(f.name,1),str(f))):
            index=loads.index(min(loads));groups[index].append(f);loads[index]+=costs.get(f.name,1)
    else:groups=[files[i::4] for i in range(4)]
    git=lambda:subprocess.check_output(['git','rev-parse','HEAD'],cwd=a.root,text=True).strip()
    commit=git();before=snapshot(a.root);started=time.perf_counter()
    def work(pair):
        index,items=pair;xml=a.output/f'shard-{index}.xml'
        with (a.output/f'shard-{index}.log').open('x') as log:
            result=subprocess.run([sys.executable,'-m','pytest','-q','--tb=short',f'--junitxml={xml}',*[str(f) for f in items]],cwd=product,stdout=log,stderr=subprocess.STDOUT)
        counts={k:sum(int(s.get(k,0)) for s in E.parse(xml).getroot().iter('testsuite')) for k in ('tests','failures','errors','skipped')}
        return {'shard':index,'exit_code':result.returncode,'files':[str(f.relative_to(product)) for f in items],**counts}
    with ThreadPoolExecutor(max_workers=4) as pool:results=list(pool.map(work,enumerate(groups)))
    report={'source_commit_start':commit,'source_commit_end':git(),'source_unchanged_during_run':before==snapshot(a.root),'source_sha256':before,'shards':results,'test_files':len(files),'ordering':'previous_junit_balanced' if a.timings else 'round_robin','wall_seconds':time.perf_counter()-started}
    for k in ('tests','failures','errors','skipped'):report[k]=sum(r[k] for r in results)
    report['passed']=report['tests']-report['failures']-report['errors']-report['skipped']
    report['all_passed']=all(r['exit_code']==0 for r in results) and report['source_unchanged_during_run'] and report['source_commit_start']==report['source_commit_end']
    (a.output/'summary.json').write_text(json.dumps(report,indent=2));print(json.dumps({k:v for k,v in report.items() if k not in ('source_sha256','shards')},indent=2));return 0 if report['all_passed'] else 1
if __name__=='__main__':raise SystemExit(main())
