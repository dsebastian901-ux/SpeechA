"""CPU retrieval + entailment. Experimental hypotheses, never authorization."""
from pathlib import Path
import json
import re
from time import perf_counter

import numpy as np

from .cache import RecordCache
from .contract import Source, digest, ground
from .hybrid_onnx import Scorer
from .compliance import MRSCompliance

# First-person semantic exemplars and independent NLI hypotheses, not text matches.
BANK = {
    'FIRME': ('Acepto el acuerdo y pagaré mañana.', 'Hoy sí voy a realizar el pago.',
              'Me comprometo a pagar en una fecha concreta.'),
    'TENTATIVO': ('Voy a intentar pagar cuando pueda.', 'No sé qué día tendré dinero para pagar.',
                  'Quiero pagar pero no puedo asegurarlo.'),
    'RECHAZO': ('No puedo pagar lo que me pide.', 'No acepto esa propuesta de pago.',
                'Rechazo pagar en esas condiciones.'),
    'REPORTADO': ('Yo ya pagué y mandé el comprobante.', 'Hice un depósito la semana pasada.',
                  'El pago ya se realizó.'),
    'RECADO': ('Yo le digo que llame cuando llegue.', 'Sí, déjeme el teléfono y le paso el mensaje.',
               'Acepto transmitirle el recado.'),
    'DESCONOCE': ('No conozco a esa persona.', 'Número equivocado, no sé quién es.',
                  'No sé quién es la persona que buscan.'),
    'NORECADO': ('Me niego a recibir su mensaje.', 'No quiero tomar ningún recado.',
                 'No acepto pasar el mensaje.'),
    'TITULAR': ('Soy la titular de la tarjeta.', 'Es mi cuenta y mi deuda.',
                'La cuenta es mía.'),
    'FAMILIA': ('Soy su madre, no se encuentra.', 'Es mi hermano, salió.',
                'Soy familiar de la persona buscada.'),
    'GESTOR': ('Le llamo del despacho de cobranza.', 'Hablo en representación del banco.',
               'Llamo en representación de una empresa.'),
    'DIVULGA': ('Tiene una deuda vencida de varios miles de pesos.', 'Debe esta cantidad de dinero.',
                'Se indica la cantidad de dinero que se debe.'),
    'OFERTA': ('Le ofrezco un convenio de pagos.', 'Puede liquidar con un descuento.',
               'Le propongo una forma de pago.'),
    'TRASPASO': ('Le paso al área de validación.', 'Le voy a transferir la llamada.',
                 'La llamada se transfiere a otra persona.'),
    'NEGACION': ('No he realizado ningún pago.', 'Todavía no he pagado.',
                 'El pago no se ha realizado.'),
    'ACEPTA': ('Sí, de acuerdo.', 'Sí, acepto lo que me propone.', 'La respuesta es afirmativa.'),
    'RECHAZA': ('No, de ninguna manera.', 'No estoy de acuerdo.', 'La respuesta es negativa.'),
}
KINDS = dict(FIRME='ACCEPT', TENTATIVO='OBJECTION', RECHAZO='REJECT',
             REPORTADO='PAYMENT_REPORTED', RECADO='MESSAGE_ACCEPT', DESCONOCE='IDENTITY_CLAIM',
             NORECADO='MESSAGE_REFUSE', TITULAR='IDENTITY_CLAIM', FAMILIA='IDENTITY_CLAIM',
             GESTOR='CALL_PURPOSE', DIVULGA='DISCLOSURE', OFERTA='OFFER',
             TRASPASO='TRANSFER', NEGACION='PAYMENT_REPORTED', ACEPTA='ACCEPT', RECHAZA='REJECT')
ROLES = dict(TITULAR='HOLDER', FAMILIA='FAMILY', GESTOR='AGENT', DESCONOCE='UNKNOWN_THIRD',
             RECADO='REFERENCE', NORECADO='REFERENCE', OFERTA='AGENT')
DECISIONS = ('FIRME','TENTATIVO','RECHAZO','REPORTADO','RECADO','DESCONOCE','NORECADO')
STATUS = dict(FIRME='CONVENIO', TENTATIVO='NO DEFINE FECHA DE PAGO', RECHAZO='NEGATIVA DE PAGO',
              RECADO='MENSAJE CON TERCERO', DESCONOCE='NO CONOCEN A DEUDOR',
              NORECADO='SE NIEGAN A TOMAR RECADO')


def split_source(t):
    # Same sentence numbering as the compact benchmark. Bound long fragments by
    # character count without dropping tails. No lexical pattern assigns intent.
    original = Source.from_transcript(t.text, t.segments, t.duration_seconds or None)
    spans, lines = [], []
    cursor = 0
    for line, sentence in enumerate(re.split(r'(?<=[.!?])\s+', original.text)):
        lo = original.text.index(sentence, cursor)
        end = lo + len(sentence)
        while lo < end:
            hi = min(end, lo+155)
            if hi < end:
                gap = original.text.rfind(' ', lo+1, hi)
                if gap > lo:
                    hi = gap+1
            overlap = [s for s in original.spans if s['lo'] < hi and s['hi'] > lo]
            timed = [s for s in overlap if s['start'] is not None]
            spans.append(dict(id='S'+str(len(spans)), lo=lo, hi=hi, words=[],
                              start=min((s['start'] for s in timed), default=None),
                              end=max((s['end'] for s in timed), default=None),
                              timing='ASR_CONTAINER' if timed else 'UNAVAILABLE'))
            lines.append(line)
            lo = hi
        cursor = end
    return Source(t.text, tuple(spans), original.duration), lines


def resolve_events(events):
    """Track conflicting assertions in order. Never bind a bare yes to a plan."""
    active = None
    conflicts = []
    third = disclosure = False
    last_payment = None
    for e in events:
        label = e['label']
        if label == 'TRASPASO':
            active = None
            third = disclosure = False
            last_payment = None
        if label in ('FAMILIA','RECADO','DESCONOCE','NORECADO'):
            third = True
        if label == 'DIVULGA':
            disclosure = True
        if third and disclosure and 'PRIVACY' not in conflicts:
            conflicts.append('PRIVACY')
        if label in ('NEGACION','REPORTADO'):
            if last_payment and last_payment != label:
                conflicts.append('PAYMENT')
            last_payment = label
            if label == 'NEGACION' and active and active['label']=='REPORTADO':
                active = None
        if label not in DECISIONS:
            continue
        if active and label != active['label']:
            if active['index']==e['index']:
                conflicts.append('AMBIGUOUS')
                active = None
                continue
            conflicts.append('CHANGE')
        active = e
    label = active['label'] if active else 'INCIERTO'
    if 'AMBIGUOUS' in conflicts or ('PAYMENT' in conflicts and label=='REPORTADO') or (label=='FIRME' and (third or conflicts)):
        label = 'INCIERTO'
    return dict(label=label, line=active['line'] if active else None,
                status=STATUS.get(label,''), conflicts=sorted(set(conflicts)),
                active_plan=None, uncertainties=[], classification_authority=False)


class Hybrid:
    def __init__(self, folder, manifest, encoder='mini', cache_dir=None):
        if encoder not in ('mini','xlmr'):
            raise ValueError('Unknown encoder')
        weights = json.loads(Path(manifest).read_text())
        self.encoder = Scorer(folder, encoder, weights)
        self.nli = Scorer(folder, 'nli', weights)
        self.cache = RecordCache(cache_dir)
        self.identity = digest([self.encoder.identity, self.nli.identity, BANK,
                                Path(__file__).read_text(), Path(__file__).with_name('hybrid_onnx.py').read_text()])
        self.centers = self.encoder.score([s for group in BANK.values() for s in group])

    def infer(self, pieces):
        vectors = self.encoder.score(pieces)
        sims = (vectors @ self.centers.T).reshape(len(pieces),len(BANK),3).max(axis=2)
        pairs, meta = [], []
        for col, label in enumerate(BANK):
            for idx in np.argsort(-sims[:,col])[:2]:
                idx = int(idx)
                fragment = pieces[idx]
                if len(fragment.split()) <= 5 and idx:
                    fragment = pieces[idx-1] + ' ' + fragment
                pairs.append((fragment, BANK[label][-1]))
                pairs.append((pieces[idx], BANK[label][0]))
                meta.append((idx,label,float(sims[idx,col])))
        scores = self.nli.score(pairs).reshape(len(meta),2,3)
        # Contradiction from either formulation vetoes acceptance.
        scores = scores.max(axis=1)
        return [dict(index=i,label=label,sim=sim,entail=float(p[0]),contradict=float(p[2]))
                for (i,label,sim),p in zip(meta,scores)]

    def analyze(self, t, context=None, *, mrs=True):
        started = perf_counter()
        source, lines = split_source(t)
        pieces = [source.text[s['lo']:s['hi']] for s in source.spans]
        key = digest([source.identity(),self.identity])
        def validate(raw):
            if len(raw)!=min(2,len(pieces))*len(BANK):
                raise ValueError('Invalid candidate count')
            for r in raw:
                if not (r['label'] in BANK and 0<=r['index']<len(pieces)
                        and -1.001<=r['sim']<=1.001 and 0<=r['entail']<=1 and 0<=r['contradict']<=1):
                    raise ValueError('Invalid semantic record')
        cached = self.cache.get(key,validate)
        raw = cached['raw'] if cached else self.infer(pieces)
        validate(raw)
        if not cached:
            self.cache.put(key,raw,{})
        candidates = [dict(r,line=lines[r['index']]) for r in raw]
        best = max((r for r in candidates if r['label'] in DECISIONS),key=lambda r:r['sim'])
        accepted = sorted([r for r in candidates if r['sim']>=0.48 and r['entail']>=0.68
                           and r['contradict']<=0.18],key=lambda r:r['index'])
        outcome = resolve_events(accepted)
        participants, events = {}, []
        for r in accepted:
            i, label = r['index'],r['label']
            role = ROLES.get(label,'UNIDENTIFIED')
            evidence = [dict(span=source.spans[i]['id'],quote=pieces[i])]
            if len(pieces[i].split())<=5 and i:
                evidence.append(dict(span=source.spans[i-1]['id'],quote=pieces[i-1]))
            participants.setdefault(role,dict(id=role,role=role,evidence=evidence))
            events.append(dict(id=str(len(events)),kind=KINDS[label],actor=role,target='',proposal='',
                               modality='NEGATED' if label=='NEGACION' else 'ASSERTED',
                               period='HISTORICAL' if label=='REPORTADO' else 'CURRENT',
                               amount='',date='',count='',replaces='',anchor=0,evidence=evidence))
        facts = ground(dict(participants=list(participants.values()),events=events,uncertainties=[]),source)
        result = dict(outcome=outcome,facts=facts,candidates=candidates,accepted=accepted,
                      retrieval=best,reused=bool(cached),classification_authority=False,
                      semantic_s=perf_counter()-started)
        if mrs:
            result['mrs'] = MRSCompliance().evaluate_shadow(source,facts,outcome,t,context)
            result['requires_review'] = bool(outcome['conflicts'] or outcome['label']=='INCIERTO'
                                             or result['mrs']['role_conflicts'])
            result['operational_promotion_allowed'] = False
        result['seconds'] = perf_counter()-started
        return result
