"""One canonical metadata object, ordinary backwards-readable checkpoint JSON.

Only equal redundant dictionaries are coalesced. Conflicting legacy evidence
is preserved, not silently replaced. Source results and acoustic records are
never compacted or rewritten here.
"""


def coalesce_metadata(payload):
    for item in payload.get('items') or []:
        canonical = item.get('analytics_metadata')
        analysis = item.get('analytics')
        if (isinstance(canonical, dict) and isinstance(analysis, dict)
                and ('metadata' not in analysis or analysis.get('metadata') == canonical)):
            analysis['metadata'] = canonical
    return payload


def storage_items(items):
    """Copy only containers that change; leave in-memory consumers untouched."""
    rows = []
    for item in items:
        canonical = item.get('analytics_metadata')
        analysis = item.get('analytics')
        if (isinstance(canonical, dict) and isinstance(analysis, dict)
                and analysis.get('metadata') == canonical):
            item = dict(item)
            item['analytics'] = {k: v for k, v in analysis.items() if k != 'metadata'}
        rows.append(item)
    return rows
