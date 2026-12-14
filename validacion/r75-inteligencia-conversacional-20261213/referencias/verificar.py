"""Integrity checks for the historical recovery only. No model imports."""
import csv
import hashlib
import io
import json
import sys
from pathlib import Path
from inventario import BASE, HERE, ROOT, git, write


def digest(data):
    return hashlib.sha256(data).hexdigest()


def catalog():
    records = []
    def add(kind, path, field=None):
        path = str(path.relative_to(ROOT))
        data = git('show', BASE + ':' + path)
        if path.endswith('.csv'):
            size = len(list(csv.DictReader(io.StringIO(data.decode('utf-8-sig')))))
        elif path.endswith('.jsonl'):
            size = len(data.splitlines())
        elif path.endswith('.json'):
            doc = json.loads(data)
            size = len(doc[field] if field else doc)
        else:
            size = ''
        records.append(dict(clase=kind, ruta=path, campo=field or '', registros=size,
                            sha256=digest(data), objetivo='NO'))
    inc = HERE.parent/'especializado/incremental'
    for path in ['AGENTS.md','DECISIONES_OPERATIVAS_20261115.md',
                 'auditoria/r65-consolidacion-20261125/CRITERIOS_CONFIRMADOS_20261126.md']:
        add('NORMATIVA',ROOT/path)
    add('CRITERIOS',inc/'criterios.json')
    for path in sorted(HERE.parents[1].glob('r7[34]*/COMPARATIVO_*.csv')):
        add('COMPARACION_AUTOMATICA',path)
    for pattern,key in [('r73-*/ACEPTACION_RESERVADA.json','rows'),
                        ('r74-*/ACEPTACION_INDEPENDIENTE.json','independent_final')]:
        path, = HERE.parents[1].glob(pattern)
        add('LECTURA_TEXTUAL',path,key)
    add('LECTURA_TEXTUAL',HERE.parent/'EXPECTATIVAS_FIJADAS.json','expected')
    add('LECTURA_TEXTUAL',inc.parent/'hipotesis.json')
    add('LECTURA_TEXTUAL',inc/'lectura.json')
    for name in ['semillas','dialogos','ampliacion','refuerzo']:
        add('SINTETICO',inc/(name+'.jsonl'))
    write('clases.csv', records)


def verify(folder):
    def rows(name):
        return [json.loads(line) for line in (folder/(name+'.jsonl')).read_text().splitlines()]
    facts = json.loads((HERE/'confirmaciones.json').read_bytes())
    assert len({x['id'] for x in facts}) == 19
    for fact in facts:
        assert fact['training_allowed'] is False and fact['join_key'] is None
        for ref in fact['sources']:
            data = git('show',ref['commit']+':'+ref['path'])
            start,end = ref['lines']
            assert digest(data) == ref['sha256']
            assert ' '.join(data.decode().splitlines()[start-1:end]) == ref['excerpt']
    registry = rows('procedencia')
    assert len(registry) == len({r['group'] for r in registry}) == 496
    for name in ['gestores','automaticos']:
        records = rows(name)
        assert [r['group'] for r in records] == [r['group'] for r in registry]
        assert all(r['trainable'] is False for r in records)
    assert sum(r['final_used'] for r in registry) == 14
    allowed = {r['group']:r['source_sha256'] for r in registry
               if r['partition']=='train' and not r['final_used']}
    queue = rows('cola')
    embedded = (folder/'Validacion.html').read_text().split('const D=',1)[1]
    assert json.JSONDecoder().raw_decode(embedded)[0]['rows'] == queue
    assert len(allowed)==311 and len({q['key'] for q in queue})==len(queue)==20
    assert all(allowed[q['key']]==q['text_sha256'] for q in queue)
    tasks = rows('hechos_pendientes')
    assert len(tasks)==37 and sum(len(q['proposals']) for q in queue[:8])==14
    assert [(t['key'],t['slot'],t['fields']) for t in tasks] == [
        (q['key'],i,p['fields']) for q in queue for i,p in enumerate(q['proposals'])]
    assert all(t['training_allowed'] is False for t in tasks)
    assert not rows('objetivos_verificados') and not rows('pendientes_origen')
    print('Citas, procedencia, exclusiones y cola verificadas')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Ejecutar sin -O')
    verify(Path(sys.argv[1]))
    catalog()
