"""Export frozen CCC evidence, never re-interpret audio or alter classifications."""
from collections import Counter
import json
from pathlib import Path
from app.services.excel_rows import append_literal_row


def add_sheets(book,items):
    selected=[i for i in items if (i.get('analytics_metadata',{}).get('bradescard_policy_validation') or {}).get('state') in {'ACTIVE','CONFIGURATION_ERROR','CALL_DATE_UNKNOWN'}]
    if not selected:return []
    detail=book.create_sheet('CCC_DETALLE')
    append_literal_row(detail,['Archivo','Gestor','Supervisor','Política aplicada','Estatus detectado','Estatus registrado',
        'Motivos expresados (catálogo oficial)','Motivo registrado','Registro original','Pregunta realizada',
        'Origen espontáneo/pregunta','Coincide dictaminación','Coincide motivo','Incumplimiento normativo',
        'Requiere revisión','Captura CCC obligatoria','Oportunidad de preguntar','Puntos omisión',
        'Estado sanción','Evidencia con timestamps','Motivo de revisión'])
    advisors=Counter();supervisors=Counter()
    for item in selected:
        row=item['analytics_metadata']['bradescard_policy_validation'];relation=item.get('relation') or {}
        file=Path(item.get('path') or item.get('file_name') or '').name
        append_literal_row(detail,[file,relation.get('gestor'),relation.get('supervisor'),row['policy_version'],
            row['status_detected'],row['status_registered'],json.dumps(row['client_reasons'],ensure_ascii=False),
            row['reason_registered'],row['reason_registered_raw'],row['question_asked'],row['reason_origin'],
            row['dictamination_matches'],row['reason_matches'],row['normative_noncompliance'],row['review_required'],
            row['capture_required'],row['opportunity'],None,row['scoring_state'],
            json.dumps(row['evidence'],ensure_ascii=False),'; '.join(row['review_reasons'])])
        for motive in row['client_reasons'] or [None]:
            tail=(row['policy_version'],row['status_detected'],motive,row['question_asked'],row['review_required'],row['normative_noncompliance'])
            advisors[(relation.get('gestor'),relation.get('supervisor'),*tail)]+=1
            supervisors[(relation.get('supervisor'),*tail)]+=1
    advisor=book.create_sheet('CCC_POR_GESTOR');supervisor=book.create_sheet('CCC_POR_SUPERVISOR')
    common=['Política','Estatus','Motivo oficial (vacío=no acreditado)','Pregunta','Revisión','Incumplimiento','Llamadas por motivo']
    append_literal_row(advisor,['Gestor','Supervisor',*common]);append_literal_row(supervisor,['Supervisor',*common])
    for key,n in advisors.items():append_literal_row(advisor,[*key,n])
    for key,n in supervisors.items():append_literal_row(supervisor,[*key,n])
    for sheet in (detail,advisor,supervisor):sheet.freeze_panes='A2';sheet.auto_filter.ref=sheet.dimensions
    return [detail,advisor,supervisor]
