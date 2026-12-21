"""Resolve operational records by explicit names/IDs, never historical key guesses."""
from pathlib import PureWindowsPath


def name_key(value):
    return PureWindowsPath(str(value or '').replace('/','\\')).name.casefold().strip()


def resolve_record(identifier, records):
    names={name_key(identifier[k]) for k in ('archivo_original','nombre_final','audio','file_name','nombre')
           if identifier.get(k)}
    call_id=str(identifier.get('id_llamada') or '').strip().casefold()
    by_name=[i for i,r in enumerate(records) if names.intersection(
        name_key(r.get(k)) for k in ('archivo_original','nombre_final') if r.get(k))]
    by_id=[i for i,r in enumerate(records) if call_id and
           str(r.get('id_llamada') or '').strip().casefold()==call_id]
    # A present but unrecognized ID is inconsistent with a name match.
    # Ambiguous identifiers are never resolved by record order.
    if call_id and (len(by_id)!=1 or (by_name and by_id[0] not in by_name)):
        return None,{'state':'CONFLICT_OR_DUPLICATE_ID','verified':False}
    candidates=by_id if call_id else by_name
    if len(candidates)!=1:
        return None,{'state':'AMBIGUOUS' if candidates else 'UNLINKED','verified':False}
    return records[candidates[0]],{'state':'LINKED','verified':True,
                                  'via':'explicit_call_id' if call_id else 'exact_filename'}
