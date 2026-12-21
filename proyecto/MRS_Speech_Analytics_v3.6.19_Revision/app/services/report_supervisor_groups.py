"""Local report grouping preferences, isolated from operational settings."""
from copy import deepcopy
import json
from pathlib import Path
from app.services.historical_report_service import DEFAULT_GROUPS,HistoricalReportService as H,normalized


def path():
    from app.config.settings import DATA_DIR
    return Path(DATA_DIR)/'historical_report_groups.json'


def load():
    target=path()
    if not target.is_file():return deepcopy(DEFAULT_GROUPS)
    value=json.loads(target.read_text(encoding='utf-8'));validate(value)
    return value


def validate(groups):
    H.groups([],groups)
    if any(not isinstance(k,str) or not k.strip() or any(not n.strip() for n in ns) for k,ns in groups.items()):raise ValueError('Nombres de grupo/supervisor no válidos')
    names=[normalized(name) for values in groups.values() for name in values]
    if len(names)!=len(set(names)):raise ValueError('Un supervisor no puede pertenecer a dos grupos')


def save(groups):
    validate(groups)
    names=[normalized(name) for values in groups.values() for name in values]
    if len(names)!=len(set(names)):raise ValueError('Un supervisor no puede pertenecer a dos grupos')
    from app.services.local_io import atomic_write_text
    target=path();target.parent.mkdir(parents=True,exist_ok=True)
    atomic_write_text(target,json.dumps(groups,ensure_ascii=False,indent=2))
    return target
