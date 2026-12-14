"""Package verified runtime files only, without checkpoints or training features."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile

here=Path(__file__).resolve().parent
models,heads,license_path,output=map(Path,sys.argv[1:])
manifest=here.parent/'hibrido/manifest.json'
meta=json.loads(manifest.read_text())['mini']
with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as z:
    def add(path,key,sha):
        if hashlib.sha256(path.read_bytes()).hexdigest()!=sha:
            raise ValueError('Unknown artifact')
        z.write(path,key)
    for k,v in meta['files'].items():
        key='mini/'+Path(k).name
        add(models/key,key,v)
    z.writestr('manifest.json',json.dumps({'mini':meta},indent=2))
    z.write(license_path,'mini/LICENSE')
    z.writestr('mini/ORIGEN.txt','https://huggingface.co/'+meta['repo']+'/tree/'+meta['revision']+
               '\nArchivos originales sin cambios. Apache License 2.0.')
    z.write(heads/'heads.json','heads/heads.json')
    for m in json.loads((heads/'heads.json').read_text())['models']:
        file=m['name']+'.int8.onnx'
        add(heads/file,'heads/'+file,m['sha256'])
    z.writestr('LEEME.txt','MRS r75. Solo evaluación privada. Requiere el repositorio y requirements-hybrid.txt.\n'
               'Ejecutar desde el proyecto Python con el paquete descomprimido.\n'
               'python tools/run_specialist.py DIRECTORIO_DEL_PAQUETE CHECKPOINT_JSON SALIDA_PRIVADA_NUEVA\n'
               'El modelo no autoriza decisiones ni sustituye r74. Conservar en privado.')
