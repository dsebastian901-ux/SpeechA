"""Index the pinned MRS sources. Topic tags only route documentation for reviewers."""
import re, subprocess, json, hashlib
from pathlib import Path

BASE='dc66e63e0d05ae6d05490cb99efda8583f6bf785'
ROOT=Path(__file__).resolve().parents[4]
TOPICS={
    'identidad':'identifica titular homónim familiar autoriza tercero parentesco referencia',
    'recado':'recado mensaje buzón localiza comunicación',
    'privacidad':'privaci arco dato divulga revela saldo mora atras tarjeta deuda',
    'negociacion':'negocia convenio oferta propone propuesta parcialidad acept acuerdo plazo fecha',
    'pago':'pago pagó pagad comprobante depósito abono liquid',
    'trato':'queja insult maltrato amenaza hostilidad groser presión',
    'evidencia':'escucha evidencia contradic confirm audio',
    'normativa':'penaliza calidad falla aprob puntaje revisión descuento'
}

def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT)

def build():
    files=[]
    criteria={}
    for path in git('ls-tree','-r','--name-only',BASE).decode().splitlines():
        if not (path.lower().endswith(('.md','.txt','.csv','.json','.py'))):
            continue
        data=git('show',BASE+':'+path)
        text=data.decode('utf-8',errors='replace')
        kind=('criterio' if path=='AGENTS.md' or path.startswith('DECISIONES_') or 'CRITERIOS_' in path
              else 'ejemplo' if '/tests/' in path else 'codigo' if path.endswith('.py')
              else 'historico')
        files.append(dict(path=path,kind=kind,sha256=hashlib.sha256(data).hexdigest()))
        if path.startswith('auditoria/CRITERIOS_OPERATIVOS_') and '20261121' in path:
            for i,line in enumerate(text.splitlines(),1):
                match=re.match(r'\|\s*(\d+)\s*\|',line)
                if match:
                    num=int(match[1])
                    tags=[k for k,v in TOPICS.items() if any(t in line.lower() for t in v.split())]
                    criteria[num]=dict(source=path,line=i,topics=tags or ['otros'])
    assert set(criteria)==set(range(1,161)),sorted(set(range(1,161))-criteria.keys())
    return dict(base=BASE,criteria=criteria,files=files)

if __name__=='__main__':
    print(json.dumps(build(),ensure_ascii=False,indent=1))
