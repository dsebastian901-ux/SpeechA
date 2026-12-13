"""The language model supplies attributed observations, never grades or rules."""
import hashlib
import json
import math
import re
from dataclasses import dataclass

VERSION = 'r75-contract-1'
ROLES = ['AGENT', 'HOLDER', 'FAMILY', 'REFERENCE', 'UNKNOWN_THIRD', 'UNIDENTIFIED']
KINDS = ['CALL_PURPOSE', 'IDENTITY_CHECK', 'IDENTITY_CLAIM', 'NONPAYMENT_REASON',
    'OBJECTION', 'OFFER', 'COUNTEROFFER', 'ACCEPT', 'REJECT', 'PAYMENT_REPORTED',
    'PAYMENT_METHOD', 'DOCUMENT_REQUEST', 'MESSAGE_OFFER', 'MESSAGE_ACCEPT',
    'MESSAGE_REFUSE', 'DISCLOSURE', 'PRIOR_SERVICE_COMPLAINT', 'INSULT', 'THREAT',
    'ARCO', 'TRANSFER', 'CLOSE', 'CANCELLATION_EXPLANATION']


def obj(properties, required=None):
    return {'type': 'object', 'properties': properties, 'required': list(properties) if required is None else required,
            'additionalProperties': False}


def enum(values):
    return {'type': 'string', 'enum': values}


STRING = {'type': 'string'}
EVIDENCE = obj({'span': STRING, 'quote': {'type': 'string', 'minLength': 1}})
EVS = {'type': 'array', 'items': EVIDENCE, 'minItems': 1, 'maxItems': 8}
SCHEMA = obj({
    'participants': {'type': 'array', 'maxItems': 16, 'items': obj({
        'id': STRING, 'role': enum(ROLES), 'evidence': EVS})},
    'events': {'type': 'array', 'maxItems': 160, 'items': obj({
        'id': STRING, 'kind': enum(KINDS), 'actor': STRING,
        'target': STRING, 'proposal': STRING,
        'modality': enum(['ASSERTED', 'CONDITIONAL', 'QUESTION', 'REPORTED', 'NEGATED']),
        'period': enum(['CURRENT', 'HISTORICAL', 'UNKNOWN']),
        'amount': STRING, 'date': STRING, 'count': STRING,
        'replaces': STRING, 'anchor': {'type':'integer','minimum':0,'maximum':7}, 'evidence': EVS})},
    'uncertainties': {'type': 'array', 'maxItems': 32, 'items': obj({
        'topic': enum(['ACTOR', 'IDENTITY', 'PAYMENT', 'METHOD', 'CARD', 'PRIVACY',
            'TREATMENT', 'MESSAGE', 'ARCO', 'TRANSCRIPT', 'OTHER']), 'reason': STRING})}})


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
        separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def parse_response(raw):
    def pairs(values):
        result = {}
        for key, value in values:
            if key in result:
                raise ValueError('Duplicate JSON key')
            result[key] = value
        return result
    value = json.loads(raw, object_pairs_hook=pairs,
        parse_constant=lambda v: (_ for _ in ()).throw(ValueError('Nonfinite JSON')))
    import jsonschema
    jsonschema.Draft202012Validator(SCHEMA).validate(value)
    return value


@dataclass(frozen=True)
class Source:
    text: str
    spans: tuple
    duration: float | None = None

    @classmethod
    def from_transcript(cls, text, segments=(), duration=None):
        """Exact character alignment; ASR containers are NOT speaker turns.

        Unaligned segment text never creates invented word timing. Every
        character remains in the input, including gaps and call endings.
        """
        if not isinstance(text, str) or not text.strip():
            raise ValueError('Nonempty complete transcript required')
        if duration is not None and (not isinstance(duration,(int,float)) or isinstance(duration,bool) or not math.isfinite(duration) or duration<0):
            raise ValueError('Invalid duration')
        spans = []; cursor = 0
        def add(lo,hi,start=None,end=None,words=()):
            if hi <= lo:return
            spans.append({'id': 'S'+str(len(spans)), 'lo': lo, 'hi': hi,
                'start': start, 'end': end, 'words':list(words),
                'timing': 'ASR_CONTAINER' if start is not None else 'UNAVAILABLE'})
        for seg in segments:
            value = seg.get('text',seg.get('texto',''))
            if not isinstance(value,str) or not value:continue
            at=text.find(value,cursor)
            if at<0:continue
            add(cursor,at)
            a,b=seg.get('start',seg.get('inicio')),seg.get('end',seg.get('fin'))
            valid=all(isinstance(v,(int,float))and not isinstance(v,bool)and math.isfinite(v)for v in (a,b))
            valid=valid and 0<=a<=b and (duration is None or b<=duration+.1)
            aligned=[];word_cursor=at
            for w in seg.get('words')or[]:
                word=str(w.get('word','')).strip();wa,wb=w.get('start'),w.get('end')
                pos=text.find(word,word_cursor,at+len(value))if word else -1
                time_valid=valid and all(isinstance(t,(int,float))and not isinstance(t,bool)and math.isfinite(t)for t in (wa,wb))
                if pos<0 or not time_valid or not a<=wa<=wb<=b+.1:continue
                aligned.append({'lo':pos,'hi':pos+len(word),'start':wa,'end':wb});word_cursor=pos+len(word)
            add(at,at+len(value),a if valid else None,b if valid else None,aligned);cursor=at+len(value)
        add(cursor,len(text))
        return cls(text,tuple(spans),duration)

    def payload(self):
        return [{'id':s['id'], 'text':self.text[s['lo']:s['hi']],
            'start':s['start'],'end':s['end']}for s in self.spans]

    def identity(self):
        return digest({'text':self.text,'spans':self.spans,'duration':self.duration})


def ground(value, source):
    """Validate all evidence and graph edges before any consumer sees facts.

    Grounding proves provenance, NOT semantic correctness or acoustic identity.
    Incorrect, ambiguous or fabricated values fail closed, never get repaired
    with an Excel label or a guessed digit/date.
    """
    import jsonschema
    jsonschema.Draft202012Validator(SCHEMA).validate(value)
    spans={s['id']:s for s in source.spans}
    def bind(evidence):
        bound=[]
        for e in evidence:
            s=spans.get(e['span'])
            if s is None:raise ValueError('Unknown source span')
            text=source.text[s['lo']:s['hi']];at=text.find(e['quote'])
            if at<0 or text.find(e['quote'],at+1)>=0:raise ValueError('Unbound or ambiguous evidence')
            if (at and text[at-1].isalnum()and e['quote'][0].isalnum()
                    or at+len(e['quote'])<len(text)and text[at+len(e['quote'])].isalnum()and e['quote'][-1].isalnum()):
                raise ValueError('Evidence starts or ends within a word/number')
            lo,hi=s['lo']+at,s['lo']+at+len(e['quote'])
            words=[w for w in s['words']if w['lo']<hi and lo<w['hi']]
            complete=bool(words)and all(not source.text[i].isalnum()or any(w['lo']<=i<w['hi']for w in words)for i in range(lo,hi))
            bound.append({'lo':lo,'hi':hi,'start':min(w['start']for w in words)if complete else s['start'],
                'end':max(w['end']for w in words)if complete else s['end'],
                'timing':'ASR_WORDS_NOT_HUMAN_ALIGNMENT'if complete else s['timing']})
        return bound
    people={}
    for p in value['participants']:
        if not p['id'] or p['id'] in people:raise ValueError('Duplicate participant')
        people[p['id']]={'id':p['id'],'role':p['role'],'evidence':bind(p['evidence']),
            'attribution':'SEMANTIC_CONTEXT','acoustic_identity_confirmed':False}
    events=[];ids=set()
    for e in value['events']:
        if not e['id'] or e['id'] in ids:raise ValueError('Duplicate event')
        if e['actor'] not in people or(e['target']and e['target']not in people):raise ValueError('Unknown actor/target')
        bound=bind(e['evidence']);quotes=[source.text[x['lo']:x['hi']]for x in bound]
        for key in ['amount','date','count']:
            if not e[key]:continue
            valid=any(re.search(r'(?<!\w)'+re.escape(e[key])+r'(?!\w)',q)for q in quotes)
            if e[key].isdigit():valid=valid and any(e[key]in re.findall(r'\d+(?:[.,]\d+)*',q)for q in quotes)
            if not valid:raise ValueError('Financial value not in cited evidence')
        if e['anchor']>=len(bound):raise ValueError('Missing actor utterance anchor')
        ids.add(e['id']);events.append({**{k:v for k,v in e.items()if k!='evidence'},'evidence':bound,
            'position':bound[e['anchor']]['lo'],'speaker_role':people[e['actor']]['role'],
            'semantic_claim_not_human_confirmation':True})
    events.sort(key=lambda e:e['position']);by_id={e['id']:e for e in events}
    for e in events:
        if e['replaces']:
            previous=by_id.get(e['replaces'])
            if (previous is None or previous['position']>=e['position']or previous['proposal']!=e['proposal']
                    or previous['actor']!=e['actor']
                    or any(t['kind']=='TRANSFER'and previous['position']<t['position']<e['position']for t in events)):
                raise ValueError('Invalid chronological replacement')
    return {'schema':VERSION,'source_sha256':source.identity(),'participants':list(people.values()),
        'events':events,'uncertainties':value['uncertainties'],'classification_authority':False}
