"""A help exit code is not evidence of a complete model preflight."""
from pathlib import Path
import os,subprocess
import pytest
ROOT=Path(__file__).resolve().parents[2]

@pytest.mark.skipif(os.name!='nt',reason='Requires actual Windows CMD; Linux cannot certify this entry')
def test_help_exit_zero_never_announces_complete_model_preflight():
    cmd=ROOT/'validacion/r78-validacion-portable/REPARAR_PREFLIGHT_R78.cmd'
    result=subprocess.run(['cmd','/d','/c',str(cmd),'--help'],input='\n',capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=90)
    assert result.returncode==0
    assert 'ESTADO COMPLETO verificado' not in result.stdout
    assert 'PREFLIGHT TECNICO COMPLETO.' not in result.stdout
    assert 'ESTADO FINAL SEGUNDO MOTOR: COMPLETO' not in result.stdout
