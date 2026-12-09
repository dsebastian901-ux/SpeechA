"""Reglas configurables de aprobación operativa."""

# Un audio debe durar al menos este número de segundos para poder aprobarse.
MIN_APPROVAL_DURATION_SECONDS = 60.0

# None = sin límite máximo. Puede cambiarse posteriormente, por ejemplo 1200.0.
MAX_APPROVAL_DURATION_SECONDS = None

# Comportamiento si en el futuro se configura un máximo.
# "REVISAR" conserva el audio fuera de APROBADOS sin tratarlo como falla grave.
MAX_DURATION_ACTION = "REVISAR"

# Installed updates preserve the literal duration preferences of previous
# source installations. Financial rules and penalty weights are not editable here.
import json
from app.config.settings import DATA_DIR
_stored_file = DATA_DIR / 'approval_rules.json'
if _stored_file.is_file():
    _stored = json.loads(_stored_file.read_text(encoding='utf-8-sig'))
    if not isinstance(_stored, dict):
        raise ValueError('Configuración de duración inválida; no se alteran reglas ni preferencias.')
    for _key in ('MIN_APPROVAL_DURATION_SECONDS', 'MAX_APPROVAL_DURATION_SECONDS'):
        if _key in _stored:
            _value = _stored[_key]
            if _value is None and _key == 'MAX_APPROVAL_DURATION_SECONDS':
                globals()[_key] = None
            elif isinstance(_value, (int, float)) and not isinstance(_value, bool) and 0 <= _value < float('inf'):
                globals()[_key] = float(_value)
            else:
                raise ValueError('Límite de duración inválido; se conserva la configuración para corregirla.')
    if 'MAX_DURATION_ACTION' in _stored:
        if _stored['MAX_DURATION_ACTION'] not in {'REVISAR', 'NO_APROBADO'}:
            raise ValueError('Acción de duración inválida.')
        MAX_DURATION_ACTION = _stored['MAX_DURATION_ACTION']
