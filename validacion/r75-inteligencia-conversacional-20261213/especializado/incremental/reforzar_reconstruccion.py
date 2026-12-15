"""Additional weak, cited supervision for scarce privacy/contact distinctions.

These local text cues are provisional training observations, not PEN003 findings
or evaluation references. First-person/quoted information is never relabeled as
an agent disclosure. Historical management labels are not read.
"""
from collections import Counter,defaultdict
import argparse,re
from hechos import Path,json,rows,save,sha,units,evidence,checked
from anotar_reconstruccion import field
from app.services.conversation_evidence import normalize,sensitive_financial_matches
from app.services.payment_lifecycle import QUOTE

AGENT=re.compile(r'\b(?:su saldo|saldo vencido|saldo total|su cuenta|su tarjeta|el banco le|usted (?:tiene|presenta)|presenta (?:un|una|dos|tres|cuatro|cinco)|tiene (?:un saldo|una deuda|un adeudo|dos meses|tres meses))\b')
OWN=re.compile(r'\b(?:yo|mi|mis|me dijo|me dijeron|el dice|ella dice|el me|ella me)\b')
MORA=re.compile(r'\b(?:\d+|un|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez) (?:meses?|mensualidades?|cuotas?) (?:de atraso|vencid[ao]s?|sin pagar)\b')
REFUSE=re.compile(r'\b(?:no (?:voy a |quiero |puedo )?(?:tomar|recibir) (?:el |ningun |un )?(?:recado|mensaje)|no (?:le |lo )?(?:voy a )?(?:avisar|darle el recado)|no recibo recados)\b')
DENIAL=re.compile(r'\b(?:no (?:lo |la |le )?conozco|no conozco (?:a |esa |ese )|no se quien (?:es|sea)|no lo conocemos)\b')


def merge(corpus,previous,out):
    old=list(rows(previous));by_key=defaultdict(dict)
    for r in old:by_key[r['key']][r['evidence']['index']]=r
    additions=Counter()
    for row in rows(corpus/'DEVELOPMENT.jsonl'):
        text=row['text'];per_call=Counter()
        family=any(r['fields']['actor']=='FAMILIAR' and r['fields']['accion']=='IDENTIDAD' for r in by_key[row['key']].values())
        for i,s in enumerate(units(text)):
            if i in by_key[row['key']]:continue
            quote=text[s['lo']:s['hi']];fold=normalize(quote)
            if QUOTE.search(fold):continue
            fields=None;method=None
            if '?' not in quote and AGENT.search(fold) and not OWN.search(fold) and sensitive_financial_matches(quote):
                action='MORA_DETALLADA' if MORA.search(fold) else 'IMPORTE'
                fields=field('GESTOR','INFORMAR',action);method='DATO_PROTEGIDO_CON_DEIXIS_DEL_GESTOR'
            elif '?' not in quote and REFUSE.search(fold):
                fields=field('FAMILIAR' if family else 'TERCERO','CONTACTAR','RECADO_RECHAZADO',acceptance='NO',negation='SI')
                method='RECHAZO_LITERAL_DE_RECADO'
            elif '?' not in quote and DENIAL.search(fold):
                fields=field('TERCERO','IDENTIFICAR','DESCONOCIMIENTO',negation='SI');method='DESCONOCIMIENTO_LITERAL'
            if fields is None or per_call[fields['accion']]>=2:continue
            item=dict(key=row['key'],part='DEVELOPMENT',text_sha256=sha(text),evidence=evidence(text,i),
                      fields=fields,origin='RULE_ASSISTED_TEXT',human_verified=False,method=method)
            checked(item,text)
            by_key[row['key']][i]=item;per_call[fields['accion']]+=1;additions[fields['accion']]+=1
    records=[r for k in sorted(by_key) for _,r in sorted(by_key[k].items())]
    out.mkdir(mode=0o700)
    save(out/'training.jsonl',records)
    report=dict(conversations=sum(bool(v) for v in by_key.values()),fragments=len(records),
        added=additions,actions=Counter(r['fields']['accion'] for r in records),
        origin='RULE_ASSISTED_TEXT',human_verified=False,historical_labels_used=False,independent_ground_truth=False)
    (out/'summary.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('corpus','previous','out'):p.add_argument(name,type=Path)
    print(json.dumps(merge(**vars(p.parse_args())),indent=2))
