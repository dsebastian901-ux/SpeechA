"""Localización de evidencia. No infiere hechos ni modifica decisiones."""
from collections import defaultdict
import re
from unicodedata import normalize
from .contract import units


def key(value):
    return normalize('NFC',value).casefold()


def index_text(text):
    words = list(re.finditer(r'\S+',text))
    positions = defaultdict(list)
    tokens = []
    for i, word in enumerate(words):
        token = key(word.group())
        positions[token].append(i)
        tokens.append(token)
    return words, positions, tokens


def locate(index, quote):
    words, positions, tokens = index
    query = key(quote).split()
    if not query:
        return []
    return [(words[i].start(), words[i+len(query)-1].end())
            for i in positions.get(query[0], ())
            if tokens[i:i+len(query)] == query]


def claims(note, text, events):
    index = index_text(text)
    # A long sentence is one assertion, even if the encoder splits it.
    lines = {}
    for span in units(note):
        line = lines.setdefault(span['line'], [span['lo'],span['hi']])
        line[1] = span['hi']
    for lo, hi in lines.values():
        quote = note[lo:hi].strip()
        hits = locate(index, quote)
        links = []
        for a,b in hits:
            ids = [e['index'] for e in events
                   if e['evidence']['start'] < b and a < e['evidence']['end']]
            links.append(dict(start=a,end=b,source=text[a:b],events=ids))
        yield quote,links
