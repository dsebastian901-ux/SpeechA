"""Resolver contract over existing real architecture, using fictional events."""
import pytest
from integral import resolve

@pytest.mark.parametrize('closing',['INCOMPLETO','CONDICIONADO','PROPUESTO','REVOCADO','RECHAZADO'])
def test_accepted_legacy_frame_cannot_hide_unresolved_financial_schedule(closing):
    events=[{'index':0,'fields':{'actor':'GESTOR','accion':'OFERTA'},'coherent':True,
             'contact':[],'question':False,'margin':{},'evidence':{'quote':'Paga $300 mañana y el resto después.'}},
            {'index':1,'fields':{'actor':'TITULAR','accion':'COMPROMISO'},'coherent':True,
             'contact':[],'question':False,'margin':{},'evidence':{'quote':'Sí, acepto.'},
             'payment_response':'ACCEPTANCE','response_to':0}]
    plan={'actor':'TITULAR','conditions':[],'amounts':[{'quote':'$300'}],
          'dates':[{'quote':'mañana'}],'state':'ACEPTADO','history':[0,1]}
    trace={'events':events,'memory':{'plans':[plan],'active':0,'closing':'ACEPTADO',
           'contradictions':[],'financial':{'plans':[{}],'closing':closing}}}
    result=resolve(trace,{}, {'role':'TITULAR','past':False,'firm':False,'intent':'TENTATIVO'})
    assert result['intent']=='TENTATIVO'
    assert result['reason']=='MEMORIA_FINANCIERA_PENDIENTE'
    assert 'CALENDARIO_FINANCIERO_NO_CONFIRMADO' in result['firm_blockers']
