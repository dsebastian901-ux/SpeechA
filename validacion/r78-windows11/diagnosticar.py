"""Offline diagnosis of an existing pilot result; no ASR or model execution."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent


def diagnose(payload,model_id):
    from validar import specialist_proof
    from app.services.transcription_services import TranscriptionService as T
    rows=[]
    for row in payload.get('rows',[]):
        name=row.get('audio','');item=row.get('item') or {}
        events=[e for e in payload.get('events',[]) if e.get('audio')==name]
        proof=specialist_proof(item,events,model_id)
        meta=item.get('analytics_metadata') or {};trace=(meta.get('learned_conversation') or {}).get('trace') or {}
        raw=str((item.get('result') or {}).get('texto') or '')
        normalized=T._normalize_asr_money_display(raw)
        mismatch=(raw!=normalized and trace.get('source')==hashlib.sha256(normalized.encode()).hexdigest())
        rows.append({'audio':name,'checks':proof,'legacy_money_representation_mismatch':mismatch,
            'conclusion':'LEGACY_SOURCE_REPRESENTATION_MISMATCH_IDENTIFIED' if mismatch and not proof['executed_and_source_bound'] else proof['state'],
            're_inference_performed':False,'new_execution_accredited':False})
    return {'schema':'mrs-r78-existing-pilot-diagnosis-1','rows':rows,
        'scope':'Existing saved evidence only; no new model execution or automatic reclassification',
        'not_proven':sum(not r['checks']['executed_and_source_bound'] for r in rows)}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('resultado',type=Path)
    p.add_argument('--engine-root',type=Path,default=HERE/'engines/r78');p.add_argument('--model-id',required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.exists():p.error('El archivo de salida ya existe; no se sobrescribe')
    sys.path.insert(0,str(a.engine_root.resolve()));sys.path.insert(0,str(HERE))
    payload=json.loads(a.resultado.read_text(encoding='utf-8-sig'))
    result=diagnose(payload,a.model_id)
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(f"Diagnóstico guardado. {result['not_proven']} ejecuciones no acreditadas. No se ejecutaron modelos.")


if __name__=='__main__':main()
