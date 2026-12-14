"""Informe privado de auditoría r75. Conserva la decisión MRS original."""
from html import escape
from hechos import rows,Path,sys,json,require
from lote_integral import batch
from app.services.conversation_evidence import sensitive_financial_matches
from time import perf_counter


def inspect(out):
    primary=out['r74']['result']
    semantic=out['result']
    require(semantic['promotion'] is False and out['index']['authority'] is False,'Resultado no auxiliar')
    events=out['trace'].get('privacy_events',out['trace']['events'])
    third=primary['role'] in ('TERCERO','FAMILIAR')
    anchor=None
    flags=[]
    for e in events:
        f=e['fields']
        if e.get('disputed') or not e['coherent']:
            continue
        if f['accion']=='TRANSFERENCIA' or (f['accion']=='IDENTIDAD' and f['actor']=='TITULAR'):
            third=False
            anchor=None
        if (f['accion'] in ('IDENTIDAD','AUSENCIA','RECADO_ACEPTADO','DESCONOCIMIENTO')
                and f['actor'] in ('TERCERO','FAMILIAR')) or f['accion']=='RECADO_PROPUESTO':
            anchor=e['index']
        if (f['accion']=='MORA_DETALLADA' and f['actor']=='GESTOR'
                and (third or anchor is not None) and primary['role']!='TITULAR'
                and list(sensitive_financial_matches(e['evidence']['quote']))):
            flags.append(dict(event=e['index'],contact=anchor,role_from_mrs=third))
    return dict(result=primary,possible_disclosures=flags,authority=False)


def report(out):
    records=[]
    for r in rows(out/'trazas.jsonl'):
        data=r['output']
        review=inspect(data)
        records.append((r['row'],review,data))
    with (out/'Auditoria.html').open('x',encoding='utf8') as f:
        f.write("""<!doctype html><html lang="es"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>MRS · Auditoría local</title><style>body{font:17px system-ui;max-width:900px;margin:auto;background:#f5f7fa;color:#162945}
article{background:white;padding:1em;margin:1em 0;border-left:4px solid #19857e}
summary{padding:.5em;cursor:pointer}mark,:target{background:#ffeaac}li{margin:.6em}a{color:#00527a}
</style><h1>MRS · Auditoría local</h1><p>El dictamen y la calidad proceden de r74.
Los enlaces de r75 muestran hipótesis para comprobar en contexto. Confirme la voz y la secuencia antes de atribuir una divulgación.</p>""")
        for n,review,data in sorted(records,key=lambda r:not r[1]['possible_disclosures']):
            base=review['result']
            f.write(f"<article><h2>Llamada {n+1} · {escape(base['status'] or 'Sin dictamen')}</h2>")
            f.write(f"<p>{escape(base['quality'])} · {escape(base['role'])}</p>")
            def link(i,title):
                return f'<a href="#r{n}-{i}">{escape(title)} {i+1}</a> '
            resolution=data['trace'].get('resolution')
            if resolution:
                f.write('<p>Lectura experimental · '+escape(resolution['principal'])+' · '+
                        escape(resolution['intent'])+' · '+escape(resolution['role'])+'</p>')
                f.write('<p>'+escape(resolution['reason'])+' · '+
                        ' '.join(link(i,'Evidencia') for i in resolution['evidence'])+'</p>')
            for flag in review['possible_disclosures']:
                f.write('<p><mark>Comprobar posible divulgación</mark> ')
                if flag['contact'] is not None:
                    f.write(link(flag['contact'],'Interlocutor'))
                f.write(link(flag['event'],'Mora')+'</p>')
            for action,entries in sorted(data['index']['by_action'].items()):
                f.write('<p>'+escape(action.replace('_',' '))+' · ')
                for entry in entries:
                    f.write(link(entry['index'],entry['actor']))
                f.write('</p>')
            f.write('<p>Nota · '+escape(data['notes']['state'])+'</p>')
            for claim in data['notes']['claims']:
                f.write('<p>'+escape(claim['quote'])+' · '+escape(claim['result']))
                for match in claim['matches']:
                    for i in match['events']:
                        f.write(link(i,'Fragmento'))
                f.write('</p>')
            f.write('<details open><summary>Conversación y evidencia</summary><ol>')
            for e in data['trace']['events']:
                f.write(f"""<li id="r{n}-{e['index']}">{escape(e['evidence']['quote'])}</li>""")
            f.write('</ol></details></article>')
        f.write('</html>')
    return len(records)


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    for name in ('models','version','source','out'):
        parser.add_argument(name,type=Path)
    parser.add_argument('--whisper',type=Path)
    args=parser.parse_args()
    start=perf_counter()
    summary=batch(**vars(args))
    summary['rendered']=report(args.out)
    summary['including_report_s']=round(perf_counter()-start,4)
    print(json.dumps(summary))
