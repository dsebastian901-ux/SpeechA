"""The workbook exports the same facts and recovery routing as the checkpoint."""
import json
from app.services.excel_rows import append_literal_row


def add_fact_sheet(workbook, items):
    sheet = workbook.create_sheet('HECHOS_CONVERSACION')
    sheet.append(['Archivo', 'Hecho', 'Tipo', 'Intención', 'Objeto', 'Rol',
        'Fuente atribución', 'Certeza atribución', 'Voz acústica confirmada',
        'Inicio texto normalizado', 'Fin texto normalizado', 'Área diálogo',
        'Inicio segmento ASR', 'Fin segmento ASR', 'Vigencia', 'Negación',
        'Condición', 'Evidencia', 'Relaciones', 'Contradicciones', 'Correcciones'])
    for item in items:
        store = (item.get('analytics_metadata') or {}).get('conversation_facts') or {}
        for fact in store.get('facts') or []:
            append_literal_row(sheet, [item.get('file_name', ''), fact.get('id'), fact.get('kind'),
                fact.get('intention'), fact.get('object'), fact.get('speaker_role'),
                fact.get('attribution_source'), fact.get('attribution_certainty'),
                fact.get('acoustic_voice_confirmed', False), fact.get('position'), fact.get('end'),
                fact.get('dialogue_area'), fact.get('segment_start'), fact.get('segment_end'),
                fact.get('validity'), fact.get('negated'), fact.get('conditional'),
                fact.get('text_evidence'), json.dumps(fact.get('relations') or [], ensure_ascii=False),
                ', '.join(fact.get('contradictions') or []), ', '.join(fact.get('corrections') or [])])
    return sheet


def add_recovery_route_sheet(workbook, items):
    sheet = workbook.create_sheet('RUTA_RECUPERACION')
    sheet.append(['Archivo', 'Regla pendiente', 'Acción requerida', 'Justificación',
                  'Clasificación conservada'])
    for item in items:
        for request in (item.get('analytics_metadata') or {}).get('evidence_recovery_requests') or []:
            append_literal_row(sheet, [item.get('file_name', ''), request.get('finding_code'),
                request.get('action'), request.get('reason'), request.get('classification_preserved')])
    return sheet
