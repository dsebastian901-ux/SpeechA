import unittest
from integral import *
from ampliar import label
from types import SimpleNamespace
from unittest.mock import patch


class Integrated(unittest.TestCase):
    def test_isolation(self):
        self.assertEqual(operational(dict(estatus_grabacion='CONVENIO',fecha='a',nota='x',
            datos_excel_original={'mora':'b','gestor':'c'})),{'fecha':'a','mora':'b'})

    def test_updates(self):
        from test_memoria import OFFER,YES,GAP
        seq=[OFFER]+GAP[:10]+[YES,('Tv','No mantengo el convenio.')]
        text=' '.join(x[1] for x in seq)
        import numpy as np
        model=SimpleNamespace(model_id='fixture',features=lambda t:(np.zeros((len(seq),384)),units(t)),
                              runtime=SimpleNamespace(run=lambda *args:[None]))
        fact=dict(position=text.index(YES[1]),kind='PAYMENT_DECISION',object='PAYMENT',
                  intention='ACCEPTANCE',conditional=False,negated=False,contradictions=[],speaker_role='TITULAR')
        raw=[(label(code),{},True) for code,_ in seq]
        raw[-2]=(label('To'),{},True)
        with patch('integral.decode',return_value=raw) as dec:
            dec.side_effect=[raw]+[[(label('To'),{},True),(label('Tp'),{},True)]]*len(seq)
            out=interpret(model,text,[fact])
        self.assertEqual(out['memory']['closing'],'REVOCADO')
        self.assertEqual(out['events'][-2]['initial']['accion'],'OTRO')
        self.assertEqual(out['events'][-2]['fields']['accion'],'COMPROMISO')
        self.assertEqual(out['events'][-2]['antecedent'],0)
        self.assertEqual(out['memory']['events'][-2]['state'],'ACEPTADO')
        note=notes('CONVENIO',text,{'intent':'RECHAZO'},out)
        self.assertEqual(note['claims'][0]['result'],'CONFLICTO_PROPUESTO')
        self.assertEqual(notes(None,text,{},out)['state'],'SIN_NOTA')
