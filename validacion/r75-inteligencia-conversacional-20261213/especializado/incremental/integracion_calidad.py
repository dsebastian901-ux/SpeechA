"""Compatibility import; production owns the single learned quality adapter."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / 'proyecto' / 'MRS_Speech_Analytics_v3.6.19_Revision'))
from app.services.learned_quality import gate_duration, learned_metadata
