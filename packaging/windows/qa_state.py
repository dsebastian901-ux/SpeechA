"""Synthetic profile preservation on the native installer; no customer state."""
import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'proyecto/MRS_Speech_Analytics_v3.6.19_Revision'))


def snapshot(root):
    return {str(p.relative_to(root)): {'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'file_id':p.stat().st_ino}
            for p in root.rglob('*')if p.is_file()and 'logs'not in p.parts}


def main():
    a=argparse.ArgumentParser();a.add_argument('action',choices=['prepare','verify']);a.add_argument('--profile',type=Path,required=True)
    a.add_argument('--models',type=Path);a.add_argument('--snapshot',type=Path,required=True);a.add_argument('--output',type=Path)
    args=a.parse_args();os.environ['LOCALAPPDATA']=str(args.profile)
    root=args.profile/'MRS_Speech_Analytics'
    from app.services.access_service import AccessStore
    store=AccessStore()
    if args.action=='prepare':
        if root.exists():
            raise FileExistsError('Synthetic preservation test requires a fresh runner profile.')
        store.initialize('Synthetic-candidate-admin-72!')
        store.create_operator('VALIDATION OPERATOR','Synthetic-candidate-operator-72!',permissions=['reports'])
        data=root/'data';data.mkdir(parents=True,exist_ok=True)
        (data/'app_settings.json').write_text(json.dumps({'whisper_model':'small','whisper_beam_size':7,'preserve_custom_key':{'keep':True}}))
        (data/'approval_rules.json').write_text(json.dumps({'MIN_APPROVAL_DURATION_SECONDS':45,'MAX_APPROVAL_DURATION_SECONDS':None,'MAX_DURATION_ACTION':'REVISAR'}))
        (data/'projects/legacy').mkdir(parents=True)
        (data/'projects/legacy/batch_checkpoint.json').write_text(json.dumps({'items':[{'path':'synthetic.wav','status':'pendiente'}],'completed':False}))
        for name in ['small','medium']:
            dest=data/'models'/name;dest.mkdir(parents=True)
            for file in (args.models/name).iterdir():
                if file.is_file():
                    try:os.link(file,dest/file.name)
                    except OSError:shutil.copy2(file,dest/file.name)
            (dest/'existing-model-owner.marker').write_text('Existing model directory must not be mixed or overwritten.')
        args.snapshot.write_text(json.dumps(snapshot(root),indent=2))
    else:
        previous=json.loads(args.snapshot.read_text());now=snapshot(root)
        assert all(now.get(k)==v for k,v in previous.items()),'Existing state or model file IDs/bytes changed'
        store.login('VALIDATION OPERATOR','Synthetic-candidate-operator-72!')
        assert store.allowed('reports')and not store.allowed('users')and not store.allowed('batch')
        result={'synthetic_profile_only':True,'existing_files_preserved':len(previous),'password_login_valid':True,
                'individual_permissions_valid':True,'existing_model_file_ids_and_hashes_unchanged':True,'customer_data_used':False}
        if args.output:
            with args.output.open('x')as f:json.dump(result,f,indent=2)

if __name__=='__main__':main()
