"""Compatibility entry; implementation lives in the product package."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[4]/'proyecto/MRS_Speech_Analytics_v3.6.19_Revision'))
from app.conversation_core.sequential import interpreter as _implementation
if __name__=='__main__':
    _implementation.main()
else:
    sys.modules[__name__]=_implementation
