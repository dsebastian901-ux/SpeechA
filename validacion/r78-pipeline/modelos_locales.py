"""Verify and reuse an existing local model directory. No download or training.

The NPZ is an incremental learning state, not an ONNX inference dependency.
No source model is copied, rewritten, re-exported or silently replaced.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
MANIFEST=ROOT/'validacion/r75-inteligencia-conversacional-20261213/hibrido/manifest.json'
RUNTIME=('mini/config.json','mini/tokenizer.json','mini/model_quint8_avx2.onnx',
         'incremental/real01/version.json','incremental/real01/hechos.int8.onnx')
STATE='incremental/real01/estado.npz'


def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def model_root(path):
    path=Path(path).expanduser().resolve()
    return path/'models' if (path/'models').is_dir() else path


def inspect(path, *, probe=False):
    root=model_root(path)
    spec=json.loads(MANIFEST.read_text())['mini']
    rows=[];blocked=[];warnings=[]
    for relative in RUNTIME+(STATE,):
        p=root/relative
        entry={'file':relative,'required_for_inference':relative in RUNTIME,
               'present':p.is_file() and not p.is_symlink()}
        if entry['present']:
            entry.update(bytes=p.stat().st_size,sha256=sha(p),status='PRESENT_UNVERIFIED')
        else:
            entry['status']='MISSING_OR_SYMLINK'
            (blocked if entry['required_for_inference'] else warnings).append(relative)
        rows.append(entry)
    by_name={r['file']:r for r in rows}
    for remote,expected in spec['files'].items():
        row=by_name['mini/'+Path(remote).name]
        row['expected_sha256']=expected
        if row['present']:
            row['status']='VERIFIED' if row['sha256']==expected else 'IDENTITY_MISMATCH'
            if row['status']!='VERIFIED':blocked.append(row['file'])
    version=by_name['incremental/real01/version.json']
    if version['present']:
        try:
            metadata=json.loads((root/version['file']).read_text(encoding='utf-8-sig'))
            if not isinstance(metadata,dict):raise ValueError('Version must be an object')
            expected=metadata.get('hechos.int8.onnx')
            if not isinstance(expected,str) or len(expected)!=64:
                raise ValueError('Missing expected ONNX digest')
            head=by_name['incremental/real01/hechos.int8.onnx']
            head['expected_sha256']=expected
            if head['present']:
                head['status']='VERIFIED' if head['sha256']==expected else 'IDENTITY_MISMATCH'
                if head['status']!='VERIFIED':blocked.append(head['file'])
            version['status']='PARSED_RUNTIME_COMPATIBILITY_PENDING'
            if 'reconstruction_sha256' in metadata:
                p=root/'incremental/real01/reconstruction.json'
                if not p.is_file() or p.is_symlink() or sha(p)!=metadata['reconstruction_sha256']:
                    blocked.append('incremental/real01/reconstruction.json')
        except (ValueError,OSError) as error:
            version.update(status='INVALID_VERSION_METADATA',error_type=type(error).__name__)
            blocked.append(version['file'])
    report={'schema':'mrs-r78-local-model-check-1','model_root':str(root),
            'encoder_repository':spec['repo'] if 'repo' in spec else spec.get('repository'),
            'encoder_revision':spec.get('revision'),'files':rows,
            'blocked_files':sorted(set(blocked)),'optional_state_warnings':warnings,
            'probe_executed':False,'runtime_compatible':None,
            'downloads_performed':False,'training_performed':False,'model_files_modified':False,
            'incremental_state_required_for_inference':False,
            'note':'Digest consistency is not independent provenance; preserve the original training manifest.'}
    if probe and not blocked:
        before={p.relative_to(root).as_posix():sha(p) for p in root.rglob('*') if p.is_file()}
        try:
            inc=ROOT/'validacion/r75-inteligencia-conversacional-20261213/especializado/incremental'
            sys.path.insert(0,str(inc))
            from priorizar import Detector,decode
            detector=Detector(root,root/'incremental/real01',None)
            x,spans=detector.features('Comprobación técnica local del codificador.')
            decoded=decode(detector.runtime.run(None,{'x':x})[0])
            if x.shape!=(len(spans),384) or len(decoded)!=len(spans):
                raise ValueError('Unexpected feature or readout shape')
            report.update(probe_executed=True,runtime_compatible=True,
                          encoder_shape=list(x.shape),model_id=detector.model_id,
                          probe_scope='TECHNICAL_COMPATIBILITY_NOT_SEMANTIC_ACCURACY')
        except Exception as error:
            report.update(probe_executed=True,runtime_compatible=False,
                          runtime_error_type=type(error).__name__,runtime_error=str(error))
        after={p.relative_to(root).as_posix():sha(p) for p in root.rglob('*') if p.is_file()}
        report['model_files_modified']=before!=after
        if before!=after:raise ValueError('Model directory changed during read-only probe')
    report['status']=('BLOCKED_MISSING_OR_INCOMPATIBLE_FILES' if blocked else
                      'RUNTIME_COMPATIBLE' if report['runtime_compatible'] else
                      'RUNTIME_INCOMPATIBLE' if report['runtime_compatible'] is False else
                      'FILES_PRESENT_PROBE_PENDING')
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--models',type=Path,required=True,help='Existing models directory or private root')
    p.add_argument('--probe',action='store_true');p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();result=inspect(a.models,probe=a.probe)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps({'status':result['status'],'blocked_files':result['blocked_files'],
                      'optional_state_warnings':result['optional_state_warnings'],
                      'probe_executed':result['probe_executed']}))
    return 0 if result['status']=='RUNTIME_COMPATIBLE' else 2
if __name__=='__main__':sys.exit(main())
