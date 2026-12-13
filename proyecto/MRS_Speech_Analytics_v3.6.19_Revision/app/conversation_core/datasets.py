"""Group duplicate conversations BEFORE deterministic development/test split."""
import hashlib
import re
import unicodedata


def normalized(text):
    return ' '.join(re.findall(r'\w+',unicodedata.normalize('NFKC',text).casefold()))


def split_groups(records,seed='r75-independent-v1'):
    """Metadata IDs group variants; close text variants join across IDs too.

    Audio hashes/call IDs are used for leakage control only, never decisions.
    Without a stable source ID, radically different ASR variants cannot be
    proven independent. Such groups carry an explicit unresolved limitation.
    """
    records=list(records);parents=list(range(len(records)));seen={};sets=[]
    def root(n):
        while parents[n]!=n:parents[n]=parents[parents[n]];n=parents[n]
        return n
    def union(a,b):parents[root(a)]=root(b)
    postings={}
    for n,r in enumerate(records):
        text=normalized(r['text']);words=text.split()
        shingles={tuple(words[i:i+5])for i in range(max(1,len(words)-4))}
        sets.append(shingles)
        keys=[('text',hashlib.sha256(text.encode()).hexdigest())]
        for k in ['audio_sha256','call_id']:
            if r.get(k):keys.append((k,r[k]))
        for key in keys:
            if key in seen:union(n,seen[key])
            seen[key]=n
        candidates=set()
        for shingle in shingles:candidates.update(postings.get(shingle,()))
        for j in candidates:
            other=sets[j]
            if min(len(other),len(shingles))>=.85*max(len(other),len(shingles)):
                if len(shingles&other)/max(1,len(shingles|other))>=.85:union(n,j)
        for shingle in shingles:postings.setdefault(shingle,set()).add(n)
    groups={}
    for n in range(len(records)):groups.setdefault(root(n),[]).append(n)
    result=[]
    for members in groups.values():
        identity=min(hashlib.sha256(normalized(records[n]['text']).encode()).hexdigest()for n in members)
        bucket=int(hashlib.sha256((seed+identity).encode()).hexdigest()[:8],16)%100
        partition='DEVELOPMENT'if bucket<60 else'VALIDATION'if bucket<80 else'RESERVED_TEST'
        for n in members:result.append({'record':n,'group_sha256':identity,'partition':partition,
            'stable_audio_or_call_identity':bool(records[n].get('audio_sha256')or records[n].get('call_id')),
            'independence_limit':'Extreme ASR variants without stable call/audio identity may evade text similarity'})
    return sorted(result,key=lambda r:r['record'])
