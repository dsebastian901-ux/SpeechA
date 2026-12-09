"""Probe Tcl standard channels vs Windows fd redirection in isolated processes.

Upstream mechanism: https://github.com/python/cpython/issues/161620
No project, customer data, or interpretation of calls is involved.
"""
import argparse
import gc
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def child(redirect):
    import tkinter
    failures=[];completed=0;saved={fd:os.dup(fd)for fd in (1,2)}
    with tempfile.TemporaryFile()as out,tempfile.TemporaryFile()as err:
        try:
            for index in range(60):
                if redirect:
                    os.dup2(out.fileno(),1);os.dup2(err.fileno(),2)
                try:
                    interp=tkinter.Tcl()
                    interp.eval('fconfigure stdout; fconfigure stderr')
                    del interp;gc.collect();completed+=1
                except Exception as error:
                    failures.append({'iteration':index,'error_type':type(error).__name__,'error':str(error)[:900]})
                    break
                finally:
                    if redirect:
                        for fd in (1,2):os.dup2(saved[fd],fd)
        finally:
            for fd in (1,2):
                if redirect:os.dup2(saved[fd],fd)
                os.close(saved[fd])
    print(json.dumps({'fd_redirection':redirect,'completed':completed,'failures':failures}))


def main():
    p=argparse.ArgumentParser();p.add_argument('--child',choices=['fd','stable']);p.add_argument('--output',type=Path)
    a=p.parse_args()
    if a.child:return child(a.child=='fd')
    if os.name!='nt':raise SystemExit('Windows-only diagnostic.')
    rows=[]
    for mode in ('fd','stable'):
        result=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--child',mode],capture_output=True,text=True,timeout=90)
        if result.returncode==0:
            row=json.loads(result.stdout.strip().splitlines()[-1]);row['child_exit_code']=0
        else:
            row={'fd_redirection':mode=='fd','child_exit_code':result.returncode,'error':result.stderr[-900:]}
        rows.append(row)
    data={'upstream_reference':'https://github.com/python/cpython/issues/161620','python':sys.version.split()[0],
          'scope':'Isolated native Tcl startup diagnostic, not an acoustic or product acceptance test','probes':rows}
    with a.output.open('x',encoding='utf-8')as f:json.dump(data,f,indent=2)
    print('::notice title=Tcl capture diagnostic::'+str([(r['fd_redirection'],r.get('completed'),len(r.get('failures',[])),r['child_exit_code'])for r in rows]))
    stable=rows[1]
    if stable.get('child_exit_code')!=0 or stable.get('failures')or stable.get('completed')!=60:
        raise SystemExit('Stable-handle Tcl startup failed; candidate remains blocked.')

if __name__=='__main__':main()
