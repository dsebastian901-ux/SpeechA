# Native Windows x64 one-directory distribution. No user data or source tools.
import os
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_submodules
ROOT=Path(SPECPATH).resolve().parents[1]
APP=ROOT/'proyecto/MRS_Speech_Analytics_v3.6.19_Revision'
sys.path.insert(0,str(ROOT/'packaging/windows'))
sys.path.insert(0,str(APP))
from build_support import model_payload
from app.admin_entry import ADMIN_TOOLS
MODELS=Path(os.environ['MRS_BUILD_MODELS']).resolve()
MANIFEST=Path(os.environ['MRS_ENGINE_MANIFEST']).resolve()
if not MANIFEST.is_file():raise ValueError('Falta huella de código validada.')
# Explicit data allow-list, not a recursive copy of the project/data/profile.
datas=[(str(APP/'app/resources/logos'), 'app/resources/logos'),
       (str(APP/'app/config/bradescard_20261219_catalog.json'),'app/config'),
       (str(MANIFEST),'app/resources')]
REVIEW=ROOT/'validacion/r75-inteligencia-conversacional-20261213/especializado/incremental'
datas.extend((str(REVIEW/name),'app/resources/review') for name in ('revision.html','guias.json','campos.json','criterios.json'))
datas.extend((str(APP/'app/conversation_core/sequential'/name), 'app/conversation_core/sequential')
             for name in ('manifest.json','privacy_identity.json'))
binaries=[];hiddenimports=[]
for package in ('customtkinter','faster_whisper','ctranslate2','av','tokenizers','onnxruntime','imageio_ffmpeg','docx','cryptography','pptx'):
    package_data,package_binaries,package_imports=collect_all(package)
    datas+=package_data;binaries+=package_binaries;hiddenimports+=package_imports
for name in ('small','medium'):
    folder=MODELS/name
    if not folder.is_dir():raise ValueError('Falta modelo local '+name)
    datas.extend((str(file),'app/resources/models/'+name)for file in model_payload(folder))
hiddenimports+=collect_submodules('PIL')
hiddenimports += ['tools.'+name for name in ADMIN_TOOLS]
hiddenimports += ['tools.check_startup_environment']
a=Analysis([str(APP/'main.py')],pathex=[str(APP)],binaries=binaries,datas=datas,
           hiddenimports=hiddenimports,hookspath=[],runtime_hooks=[],excludes=['pytest','tests'],noarchive=False)
pyz=PYZ(a.pure)
exe=EXE(pyz,a.scripts,[],exclude_binaries=True,name='MRS-Speech-Analytics',
        debug=False,bootloader_ignore_signals=False,strip=False,upx=False,console=False,
        icon=str(ROOT/'packaging/windows/assets/MRS.ico'),uac_admin=False,
        manifest=str(ROOT/'packaging/windows/app.manifest'))
coll=COLLECT(exe,a.binaries,a.datas,strip=False,upx=False,name='MRS-Speech-Analytics')
