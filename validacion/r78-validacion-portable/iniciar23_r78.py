"""Entrada real de 23 audios: reutiliza el controlador BatchService existente."""
import sys,subprocess
from pathlib import Path
import uuid
if __name__=='__main__':
    sys.dont_write_bytecode=True
    sys.pycache_prefix=str(Path(__file__).resolve().parent/('.no-cache-'+uuid.uuid4().hex))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from identificacion_paquete import anunciar
from entorno_r78 import asegurar_entorno

def main():
    anunciar()
    asegurar_entorno(Path(__file__),sys.argv[1:])
    runner=Path(__file__).resolve().parent/'validar.py'
    if not runner.is_file():
        print('BLOQUEADO: requiere el paquete consolidado completo; no se usa el registrador portable.')
        return 3
    return subprocess.run([sys.executable,'-I','-X','utf8','-B',str(runner),'--cantidad','23',*sys.argv[1:]],shell=False).returncode

if __name__=='__main__':raise SystemExit(main())
