"""Local administrative review. Never load executable HTML from a private queue."""
import argparse
import json
from pathlib import Path
import sys
import webbrowser


def resources():
    if getattr(sys,'frozen',False):
        return Path(sys._MEIPASS)/'app/resources/review'
    return Path(__file__).resolve().parents[3]/'validacion/r75-inteligencia-conversacional-20261213/especializado/incremental'


def render(queue,output):
    root=resources()
    fields=json.loads((root/'campos.json').read_text(encoding='utf8'))
    guides=json.loads((root/'guias.json').read_text(encoding='utf8'))
    catalog=json.loads((root/'criterios.json').read_text(encoding='utf8'))
    for guide in guides.values():
        guide['notes']=[dict(id=r['id'],original=r['original'],latest=r['latest'],
                             changes=[x['interpretation'] for x in r['changes']])
                        for r in catalog if r['id'] in guide['criterios']]
    records=[json.loads(line) for line in queue.read_text(encoding='utf-8-sig').splitlines()]
    if not records or len({r['key'] for r in records})!=len(records):
        raise ValueError('Cola vacía o duplicada')
    for row in records:
        if row['theme'] not in guides or not row['proposals']:
            raise ValueError('Sin guía o propuestas')
        for p in row['proposals']:
            if (set(p)-{'index','fields','coherent'} or not 0<=p['index']<len(row['spans'])
                    or any(p['fields'][k] not in values for k,values in fields.items())):
                raise ValueError('Solo se permiten propuestas sin dictamen')
    data=json.dumps(dict(rows=records,fields=fields,guides=guides),allow_nan=False).replace('<',r'\u003c')
    template=(root/'revision.html').read_text(encoding='utf8')
    with output.open('x',encoding='utf8') as f:
        output.chmod(0o600)
        f.write(template.replace('/*DATA*/null',data))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--queue',type=Path)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if not args.queue:
        from tkinter import Tk,filedialog
        root=Tk()
        root.withdraw()
        try:
            name=filedialog.askopenfilename(title='Cola privada de hechos experimentales',filetypes=[('Cola','*.jsonl')])
        finally:
            root.destroy()
        if not name:
            return 0
        args.queue=Path(name)
    import uuid
    output=args.output or args.queue.with_name('revision-'+uuid.uuid4().hex[:10]+'.html')
    if output.suffix.lower()!='.html':
        raise ValueError('Se requiere salida HTML')
    render(args.queue,output)
    print('Revisión privada local',output)
    if not args.output:
        webbrowser.open(output.resolve().as_uri())
    return 0


if __name__=='__main__':
    from app.services.access_service import require_admin_tool
    require_admin_tool()
    raise SystemExit(main())
