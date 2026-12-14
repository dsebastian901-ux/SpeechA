"""Content census at the frozen branch tips. Never execute files in historical archives."""
from pathlib import Path
from collections import Counter
import subprocess as sp
import csv,io,json,zipfile,hashlib,re,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
BASE='3ac797cc904340ae1955ad40b26b5765df1fbffc'
def git(*args,stdin=None):
    return sp.check_output(['git','-C',str(ROOT),*args],input=stdin)

def write(name,entries):
    with (HERE/name).open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(entries[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(entries)

def scan():
    tips=(HERE/'ramas.tsv').read_text().splitlines()
    roots=sorted({r.split()[0] for r in tips}|{BASE})
    objects=git('rev-list','--objects',*roots).decode().splitlines()
    paths={r.split(' ',1)[0]:r.partition(' ')[2] for r in objects}
    proc=sp.Popen(['git','-C',str(ROOT),'cat-file','--batch'],stdin=sp.PIPE,stdout=sp.PIPE)
    counts=Counter(branches=len(tips))
    index=[]
    seen=set()
    pattern=re.compile(r'usuari[ao].{0,60}(confir|aclar|indic|escuch)|confirm.{0,35}(usuari[ao]|administra)|escucha humana|corrección manual|auditoría individual',re.I)
    def inspect(data,name,oid,archive=False):
        h=hashlib.sha256(data).hexdigest()
        if h in seen:return
        seen.add(h)
        ext=Path(name).suffix.lower()
        if data.startswith(b"version https://git-lfs.github.com/"):
            counts["lfs_pointer"]+=1
            return
        if ext=='.zip':
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                for file in z.infolist():
                    if file.is_dir():continue
                    counts['archive_members']+=1
                    inspect(z.read(file),file.filename,oid,True)
            return
        if ext not in {'.csv','.json','.jsonl','.md','.txt','.xlsx','.py','.xml','.gz','.db','.sqlite','.pdf','.docx'}:return
        category='documento'
        if ext=='.py':category='codigo_o_fixture'
        elif ext in ('.json','.csv','.xml','.jsonl','.xlsx'):category='datos_o_reporte'
        elif ext not in ('.md','.txt'):category='binario'
        lines=[]
        if category=='documento':
            lines=[str(i) for i,line in enumerate(data.decode('utf8','replace').splitlines(),1) if pattern.search(line)]
        if ext in ('.json','.jsonl'):
            if b'mrs-facts-1' in data:counts['possible_exports']+=1
            if b'"items"' in data and b'"file_name"' in data and b'"result"' in data:counts['possible_checkpoints']+=1
        if ext=='.xlsx':
            from openpyxl import load_workbook
            book=load_workbook(io.BytesIO(data),read_only=True)
            for sheet in book:
                counts['excel_sheets']+=1
                counts['excel_data_rows']+=sum(1 for _ in sheet.values)-1
            book.close()
        if archive:counts['additional_archived_sources']+=1
        index.append(dict(blob=oid,sha256=h,inside_zip=int(archive),path=name,kind=category,lines=' '.join(lines)))
    files=[]
    for oid,path in paths.items():
        proc.stdin.write((oid+'\n').encode())
        proc.stdin.flush()
        _,kind,n=proc.stdout.readline().split()
        data=proc.stdout.read(int(n))
        assert proc.stdout.read(1)==b'\n'
        counts[kind.decode()]+=1
        if kind==b'blob':files.append((path,oid,data))
    proc.stdin.close()
    assert proc.wait()==0
    for path,oid,data in sorted(files,key=lambda x:x[0].endswith('.zip')):
        if path.endswith('.zip'):counts['zip']+=1
        inspect(data,path,oid)
    write('fuentes_git.csv',index)
    counts.update(dict(indexed=len(index),mention_docs=sum(bool(r['lines']) for r in index)))
    return counts

if __name__=='__main__':
    print(json.dumps(scan(),indent=2))
