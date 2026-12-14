"""Ablation of contextual roles with the exact same shadow input."""
from cohort import cohort
from app.services.analytics_service import AnalyticsService
from dataclasses import replace
import sys
import json

for alias,(t,context) in cohort(sys.argv[1:]):
    result=AnalyticsService.analyze_transcription(replace(t,segments=[],metadata={}),
                {k:v for k,v in context.items() if k!='estatus_grabacion'})
    print(json.dumps(dict(case=alias,quality=result.metadata['shared_classification']['clasificacion'],
              status=(result.metadata.get('status_validation') or {}).get('detected_status') or '')))
