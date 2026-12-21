"""Verify unchanged product rules, runtime, models and training code against base."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from actualizar import REPORT_FILES
ROOT=Path(__file__).resolve().parents[2]
PREFIX='proyecto/MRS_Speech_Analytics_v3.6.19_Revision/'

def verify(base='0c03f6a'):
    git=lambda *args:subprocess.check_output(['git',*args],cwd=ROOT)
    names=git('ls-tree','-r','--name-only',base).decode().splitlines();checked=[];changed=[]
    for name in names:
        if name.startswith(PREFIX+'app/') and name[len(PREFIX):] in REPORT_FILES:continue
        protected=(name.startswith(PREFIX+'app/') or name in {PREFIX+'main.py',PREFIX+'mrs_runtime.py'} or '/especializado/' in name or name.startswith('validacion/r76-continuidad-speech/'))
        if not protected:continue
        original=git('show',base+':'+name);p=ROOT/name
        matches=p.is_file() and p.read_bytes()==original
        checked.append({'file':name,'sha256':hashlib.sha256(original).hexdigest(),'unchanged':matches})
        if not matches:changed.append(name)
    return {'base':git('rev-parse',base).decode().strip(),'all_protected_unchanged':not changed,'protected_files':len(checked),'changed_protected':changed,'checks':checked,'scope':'Tracked product/training files only; no claim that unavailable private weights were inspected'}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args();result=verify();a.output.write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps({k:v for k,v in result.items() if k!='checks'},indent=2));raise SystemExit(0 if result['all_protected_unchanged'] else 1)
