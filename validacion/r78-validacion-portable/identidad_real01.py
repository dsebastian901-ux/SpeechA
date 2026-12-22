"""Identidad autorizada por la usuaria; no modifica ni entrena modelos."""
from pathlib import Path
import hashlib
import uuid
import os,sys
sys.dont_write_bytecode=True
os.environ.update(PYTHONDONTWRITEBYTECODE="1",HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1")

REAL01_SHA256 = 'a479b4dbc3bc011742f01c224f9e7b322f83f091eb8d91beae3abf88d0b5bf49'
MINILM_SHA256='98a01d88b7de996cdea58c32ca71208c09968d143798814b2ea09d3439dc334f'
SEMILLAS_SHA256 = '1bc193a5bc7ee2a4206dc934a9d960162db526b4ba7cc076e6ee9b16cc766420'


def archivo_real01(path):
    path=Path(path)
    if path.is_symlink() or not path.is_file():raise ValueError('real01 ausente o enlace no permitido')
    raw=path.read_bytes();digest=hashlib.sha256(raw).hexdigest()
    if digest!=REAL01_SHA256:raise ValueError('IDENTIDAD_REAL01_NO_ACREDITADA: '+digest)
    return raw


def instalar_guardia_onnx(context=None):
    """Carga los bytes comprobados, no vuelve a abrir la ruta tras el hash.

    El recibo nace solo después de run() satisfactorio en una sesión ORT real.
    La cabeza privacy sigue permitida como auxiliar, nunca como cabeza real01.
    """
    import onnxruntime as ort
    base=ort.InferenceSession;recibos=[]
    class Sesion(base):
        def __init__(self,path_or_bytes,*args,**kwargs):
            self._real01=None
            if isinstance(path_or_bytes,(str,Path)):
                p=Path(path_or_bytes)
                if p.name=='model_quint8_avx2.onnx':
                    raw=p.read_bytes()
                    if hashlib.sha256(raw).hexdigest()!=MINILM_SHA256:raise ValueError('MiniLM efectivo distinto del autorizado')
                    path_or_bytes=raw
                if p.name=='hechos.int8.onnx' and p.parent.name.lower()!='privacy':
                    raw=archivo_real01(p);self._real01={'session_id':uuid.uuid4().hex,'ruta':str(p.resolve()),'sha256_cargado':hashlib.sha256(raw).hexdigest(),'bytes_cargados':len(raw)}
                    path_or_bytes=raw
            elif isinstance(path_or_bytes,bytes):
                digest=hashlib.sha256(path_or_bytes).hexdigest()
                if digest==SEMILLAS_SHA256:raise ValueError('Semillas no es una cabeza real01')
                if digest==REAL01_SHA256:self._real01={'session_id':uuid.uuid4().hex,'ruta':None,'sha256_cargado':digest,'bytes_cargados':len(path_or_bytes)}
            super().__init__(path_or_bytes,*args,**kwargs)
        def run(self,*args,**kwargs):
            value=super().run(*args,**kwargs)
            if self._real01:recibos.append(dict(self._real01,ejecutada=True,audio=context() if context else None))
            return value
    ort.InferenceSession=Sesion
    return recibos


def inferencia_acreditada(result):
    return bool(result.get('ok') is True and result.get('ejecutada') is True
        and any(r.get('ejecutada') is True and r.get('sha256_cargado')==REAL01_SHA256
                for r in result.get('sesiones_real01',[])))
