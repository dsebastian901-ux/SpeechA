"""Private experimental r75 evaluation; never routes/copies operational audios."""
import argparse
import csv
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from app.conversation_core.local_language import LocalSpec,LocalLanguageModel
from app.conversation_core.service import ConversationCore
from app.conversation_core.compliance import MRSCompliance
from app.services.checkpoint_reanalysis import transcription_with_saved_reviews
from app.conversation_core.acoustics import WhisperRecognizer,Diarizer


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    input_group=parser.add_mutually_exclusive_group(required=True)
    input_group.add_argument('--checkpoint',type=Path)
    input_group.add_argument('--audio',type=Path,nargs='+')
    parser.add_argument('--whisper-model',type=Path)
    parser.add_argument('--diarization-manifest',type=Path)
    parser.add_argument('--local-model-manifest',required=True,type=Path)
    parser.add_argument('--private-output',required=True,type=Path)
    parser.add_argument('--threads',type=int,default=4)
    parser.add_argument('--context',type=int,default=8192)
    parser.add_argument('--output-tokens',type=int,default=2048)
    parser.add_argument('--compare-mrs',action='store_true')
    parser.add_argument('--note-field',default='nota_gestion',help='Explicit management-note field; never used to interpret the call.')
    args=parser.parse_args()
    if args.audio and not args.whisper_model:parser.error('--audio requires an explicit complete local --whisper-model')
    spec=json.loads(args.local_model_manifest.read_text(encoding='utf-8'))
    root=args.local_model_manifest.parent
    for key in ['model_file','license_file']:
        if Path(spec[key]).name!=spec[key]:parser.error('Manifest files must be local basenames')
    model=LocalLanguageModel(LocalSpec(root/spec['model_file'],spec['sha256'],root/spec['license_file'],
        spec['license_sha256'],spec['license_id'],spec['model_id'],args.context,args.threads,args.output_tokens))
    # Verify artifacts before creating any output or declaring a model usable.
    model.spec.verify()
    raw=args.checkpoint.read_bytes()if args.checkpoint else None
    payload=json.loads(raw)if raw else[]
    items=payload.get('items')if isinstance(payload,dict)else payload
    if args.audio:items=[{'audio':p}for p in args.audio]
    if not isinstance(items,list):parser.error('Checkpoint items required')
    args.private_output.mkdir(parents=True,exist_ok=False,mode=0o700)
    diarizer=None
    if args.diarization_manifest:
        d=json.loads(args.diarization_manifest.read_text(encoding='utf-8'));base=args.diarization_manifest.parent
        for k in ['segmentation_file','embedding_file']:
            if Path(d[k]).name!=d[k]:parser.error('Diarization manifest requires local basenames')
        diarizer=Diarizer(base/d['segmentation_file'],base/d['embedding_file'],d['sha256'],threads=args.threads)
    recognizer=WhisperRecognizer(args.whisper_model,threads=args.threads)if args.audio else None
    core=ConversationCore(model,diarizer=diarizer,cache_dir=args.private_output/'inference-cache')
    rows=[]
    for n,item in enumerate(items,1):
        alias='C%04d'%n
        try:
            recognition=None
            if recognizer:t,recognition=recognizer.transcribe(item['audio'])
            else:t=transcription_with_saved_reviews(item)
            context=item.get('relation')or{}
            output=core.analyze(t,context=context,compliance=MRSCompliance(compare_baseline=True)if args.compare_mrs else None,
                management_note=context.get(args.note_field))
            if recognition:output['recognition']=recognition
            row={'case':alias,'state':output['state'],'outcome':output['conversation_outcome']['status'],
                'seconds':output['stage_seconds']['total'],'error_type':''}
            result=json.dumps(output,ensure_ascii=False,allow_nan=False)
            path=args.private_output/(alias+'.json')
            with path.open('x',encoding='utf-8')as f:f.write(result)
            path.chmod(0o600)
        except Exception as error:
            # Never echo customer text, model output, paths or credentials.
            row={'case':alias,'state':'SEMANTIC_EVALUATION_FAILED','outcome':'',
                'seconds':None,'error_type':type(error).__name__}
        rows.append(row)
    if args.checkpoint:assert raw==args.checkpoint.read_bytes(),'Original checkpoint changed'
    with(args.private_output/'summary.csv').open('x',encoding='utf-8',newline='')as f:
        writer=csv.DictWriter(f,fieldnames=['case','state','outcome','seconds','error_type'],lineterminator='\n');writer.writeheader();writer.writerows(rows)
    print(json.dumps({'processed':len(rows),'interpreted':sum(r['state']=='INTERPRETED_NOT_PRODUCTION_VALIDATED'for r in rows),
        'promoted_to_production':0,'original_unchanged':True}))


if __name__=='__main__':main()
