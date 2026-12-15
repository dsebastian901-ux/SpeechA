"""Importación local; no descarga ni modifica corpus o modelos especializados."""
import argparse, hashlib, json, os, shutil, tempfile
from pathlib import Path

def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def main():
    p=argparse.ArgumentParser()
    p.add_argument('entrada',type=Path)
    p.add_argument('destino',type=Path,help='Directorio de modelos; se instalará su subcarpeta mini')
    p.add_argument('--compatibilidad',action='store_true')
    a=p.parse_args()
    spec=json.loads(Path(__file__).with_name('archivos.json').read_text())
    a.destino.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=a.destino) as temp:
        stage=Path(temp)
        for item in spec['files']:
            source=a.entrada/item['local']; target=stage/item['local']
            if source.is_symlink(): raise ValueError('No se admiten enlaces simbólicos')
            if source.is_file(): shutil.copyfile(source,target)
            elif item['local'].endswith('.onnx'):
                parts=sorted(a.entrada.glob(item['local']+'.part*'))
                if len(parts)!=5: raise ValueError('Se requieren cinco partes ONNX')
                with target.open('wb') as stream:
                    for i,part in enumerate(parts):
                        if part.name!=item['local']+f'.part{i:03d}' or part.is_symlink():
                            raise ValueError('Secuencia de partes inválida')
                        with part.open('rb') as src: shutil.copyfileobj(src,stream)
            else: raise FileNotFoundError(source)
            if target.stat().st_size!=item['bytes'] or sha(target)!=item['sha256']:
                raise ValueError('Integridad inválida: '+item['local'])
        if a.compatibilidad:
            import numpy as np
            import onnxruntime as ort
            from tokenizers import Tokenizer
            tok=Tokenizer.from_file(str(stage/'tokenizer.json'))
            encoded=tok.encode('Verificación local del codificador multilingüe.')
            ids=np.array([encoded.ids],dtype=np.int64)
            data={'input_ids':ids,'attention_mask':np.ones_like(ids),
                  'token_type_ids':np.array([encoded.type_ids],dtype=np.int64)}
            opts=ort.SessionOptions();opts.intra_op_num_threads=2;opts.inter_op_num_threads=1
            session=ort.InferenceSession(str(stage/'model_quint8_avx2.onnx'),opts,
                                         providers=['CPUExecutionProvider'])
            raw=session.run(None,{x.name:data[x.name] for x in session.get_inputs()})[0]
            if raw.shape!=(1,ids.shape[1],384) or not np.isfinite(raw).all():
                raise ValueError('Salida incompatible con MiniLM384')
            if np.linalg.norm(raw.sum(axis=1))<=1e-8: raise ValueError('Vector nulo')
            print('Compatibilidad ONNX CPU verificada:',raw.shape,ort.__version__)
        dest=a.destino/'mini'
        if dest.is_symlink(): raise ValueError('Destino simbólico no admitido')
        if dest.exists():
            for item in spec['files']:
                existing=dest/item['local']
                if existing.exists() and (existing.is_symlink() or sha(existing)!=item['sha256']):
                    raise ValueError('Archivo local distinto; no sobrescribir: '+str(existing))
        dest.mkdir(exist_ok=True)
        for item in spec['files']: os.replace(stage/item['local'],dest/item['local'])
    print('Identidad e integridad verificadas:',spec['repository'],spec['revision'])
if __name__=='__main__': main()
