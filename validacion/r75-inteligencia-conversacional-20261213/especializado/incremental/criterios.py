"""Versioned reading guide. No dependency from the semantic estimator or MRS engine."""
from pathlib import Path
import json
from collections import Counter

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
# Explicit relations, including contrasts and scope limitations.
GROUPS={
'identidad':[1,2,5,51,54,81,82,84,94,155,160],
'facultades':[3,4,52,53,85,86,87,88,95],
'canal':[6,19,57,89,90,91,92,93,96,102,159],
'recepción':[7,8,9,10,11,12,13,14,55,56,97,98,99,100,101,103,129,131],
'retorno':[58,59,60,104,135,146],
'interrupción':[15,16,17,18,20,147],
'aceptación':[21,22,23,24,25,26,28,29,32,62,64,66,67,112,118,119],
'plazo':[27,65,105,106,107,108,117],
'plan':[30,31,63,68,109,110,111,113,114,115,116,120],
'abono':[33,34,35,36,38,72,73,124,125,127,128],
'canales de pago':[37,69,70,71,121,122,123,126],
'privacidad':[39,40,61,74,132,133,136,151],
'derechos':[41,42,75,134],
'desconocimiento de tarjeta':[83,130],
'trato':[43,44,76,77,137,138,139,140,141,142,143,144,148],
'evidencia acústica':[47,78,149,158],
'calidad':[45,46,50,79,80,145,150,152],
'trazabilidad':[48,49,153,154,156,157]}
# Each later record only supersedes its stated scope. Ordered oldest to newest.
CHANGES=[
('21/11 · 81','alcance',[1,51,81,82],'Responder a disponibilidad no identifica. Diferenciar pregunta nominal, homónimo y corroboración.'),
('21/11 · 146','ratificación',[58,146],'Omisión confirmada de teléfono resta 15, sin rechazo automático.'),
('21/11 · 119','especialización',[66,119],'Con monto y fecha exactos rige 119. Conservar condición salarial sin afirmar certeza semántica.'),
('21/11 · 130','requisito adicional',[83,130],'Separar orientación bancaria de confirmación del trámite por el titular.'),
('21/11 · 142','alcance',[43,142],'Separar hostilidad que impide terminar de gestión completada.'),
('21/11 · privacidad','pendiente de cumplimiento',[74,133,151],'Conservar controles de privacidad. La respuesta operativa no libera la alerta por sí sola.'),
('23/11','aclaración',[14,56,97,98],'Si queda rechazo, conservar SE NIEGAN A TOMAR RECADO y evaluar por separado lo ejecutable.'),
('23/11','aclaración',[33,36,72,127],'Confirmar importe, solicitud de comprobante y gestión de diferencia. No inferir pago bancario ni compromiso.'),
('23/11','sustitución parcial',[27,65,117],'Fecha fuera de plazo no acredita negativa. FALLA_MINIMA histórica revisada después.'),
('25/11 · r65','sustitución',[76,148],'Queja previa de atención sola exige REVISAR. Separar atribución y faltas independientes.'),
('26/11 · r65','aclaración',[21,24,112],'Aceptación ambigua requiere escucha focalizada. Monto y fecha solos no acreditan aceptación.'),
('26/11 · r65','sustitución parcial',[27,65,117],'Conservar convenio y error operativo, gravedad pendiente hasta r66.'),
('26/11 · r66','sustitución',[27,65,105,117],'Acuerdo firme fuera de plazo conserva CONVENIO con FALLA_GRAVE y NEGOCIACION_INVALIDA. No computar negativa por fecha.'),
('27/11 · r67','alcance',[47,78,149,158],'Discrepancia material exige tercera escucha válida. Contradicción persistente impide consumo favorable.'),
('27/11 · r67','alcance',[25,26,28,62,63,67,113,118,120],'Cierre firme posterior sustituye el anterior. Corrección parcial cambia solo su componente.'),
('09/12 · r72','sustitución parcial',[41,42,75,131,134],'Guion de desconocimiento para tercero que no conoce al titular. Identificación oficial, comprobante de propiedad y privacidad1@bradesco.com.mx. Separar solicitud propia de derechos.')]
SOURCES={'23/11':'auditoria/CRITERIOS_OPERATIVOS_20261123.md',
         '25/11':'auditoria/r65-consolidacion-20261125/CRITERIOS_Y_ALCANCE.md',
         '26/11 · r65':'auditoria/r65-consolidacion-20261125/CRITERIOS_CONFIRMADOS_20261126.md'}
EXTERNAL={19,20,45,46,47,48,49,50,78,79,80,89,92,96,115,116,117,139,140,145,147,149,150,151,152,153,154,155,156,157,158,159,160}


def build():
    sources=json.loads((HERE/'fuentes.json').read_text())['criteria']
    groups={n:(name,ids) for name,ids in GROUPS.items() for n in ids}
    assert sorted(n for ids in GROUPS.values() for n in ids)==list(range(1,161))
    counts=[Counter(json.loads(line)['criterion'] for line in (HERE/file).read_text().splitlines())
            for file in ['semillas.jsonl','dialogos.jsonl']]
    for i in range(1,161):
        meta=sources[str(i)]
        line=(ROOT/meta['source']).read_text().splitlines()[meta['line']-1]
        assert int(line.split('|')[1])==i
        group,ids=groups[i]
        links=set(ids)
        history=[]
        for version,kind,refs,detail in CHANGES:
            if i in refs:
                links.update(refs)
                source=SOURCES.get(version,'AGENTS.md' if not version.startswith('21') else sources[str(refs[-1])]['source'])
                history.append(dict(version=version,type=kind,interpretation=detail,source=source))
        a,b=[c[i] for c in counts]
        yield dict(id=i,group=group,source=meta['source'],line=meta['line'],original=line.split('|',2)[2].strip(' |'),
                   related=sorted(links-{i}),changes=history,
                   latest=history[-1]['version'] if history else '21/11 · sin sustitución identificada',
                   seeds=a,dialogs=b,human=0,
                   coverage='parcial' if a+b else ('control externo' if i in EXTERNAL else 'sin ejemplo directo'))


if __name__=='__main__':
    records=list(build())
    (HERE/'criterios.json').write_text(json.dumps(records,ensure_ascii=False,indent=2)+'\n')
    print(Counter(r['coverage'] for r in records),sum(bool(r['changes']) for r in records))
    import csv
    with (HERE/'cobertura.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f,lineterminator='\n')
        writer.writerow(['ID','Grupo','Texto de origen','Última referencia identificada','Alcance y cambios en orden',
                         'Relacionados','Semillas v2','Diálogos añadidos','Humanos','Cobertura','Fuente'])
        for r in records:
            writer.writerow([r['id'],r['group'],r['original'],r['latest'],
                ' / '.join(x['version']+' · '+x['interpretation'] for x in r['changes']),
                ', '.join(map(str,r['related'])),r['seeds'],r['dialogs'],r['human'],r['coverage'],
                r['source']+'#L'+str(r['line'])])
