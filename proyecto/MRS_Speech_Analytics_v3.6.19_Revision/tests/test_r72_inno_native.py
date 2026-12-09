"""Actual Inno grammar regression using non-product fixture files, never delivered."""
from pathlib import Path
import subprocess
import sys
import pytest

ISCC=Path('C:/Program Files (x86)/Inno Setup 6/ISCC.exe')
pytestmark=pytest.mark.skipif(sys.platform!='win32' or not ISCC.is_file(),reason='Native Inno Setup compiler required.')


@pytest.mark.parametrize('candidate',[True,False])
def test_actual_inno_compiler_accepts_both_recipe_branches(tmp_path,candidate):
    root=Path(__file__).resolve().parents[3]
    fixture=tmp_path/'bundle fixture';fixture.mkdir()
    (fixture/'MRS-Speech-Analytics.exe').write_bytes(b'Non-executable installer grammar fixture, not a candidate.')
    for name in ['small','medium']:
        folder=fixture/'_internal/app/resources/models'/name;folder.mkdir(parents=True)
        (folder/'model.bin').write_bytes(b'Fixture only; no acoustic or model claims.')
    output=tmp_path/'compiler output'
    command=[str(ISCC),'/DReleaseVersion=0.0.0',f'/DDistributionDir={fixture}',f'/O{output}']
    if candidate:command.append('/DCandidateBuild=1')
    command.append(str(root/'packaging/windows/MRS.iss'))
    result=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=90)
    assert result.returncode==0,result.stdout[-2500:]+result.stderr[-1000:]
    assert list(output.glob('*.exe'))
