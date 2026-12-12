"""A conversational relationship object feeds identity and privacy together."""
import pytest
from app.services.contact_dialogue_resolution import short_connection_answers
from app.services.conversation_evidence import holder_confirmation
from app.services.analytics_service import AnalyticsService
from app.models.transcriptions import TranscriptionModel


@pytest.mark.parametrize('connection',['Conocido','Amiga','Vecino','Es usted conocido'])
def test_short_yes_requires_the_immediately_preceding_relationship_object(connection):
    text=f'¿Parentesco con el titular? Ninguno. ¿{connection}? Sí.'
    facts=short_connection_answers(text)
    assert len(facts)==1 and not facts[0]['acoustic_voice_identified']
    assert not holder_confirmation('¿Tengo el gusto con Laura Pérez? '+text)['confirmed']


@pytest.mark.parametrize('text',[
    '¿Conocido? Sí.', '¿El pago es conocido? Sí.',
    '¿Parentesco con el titular? Ninguno. ¿Conocido? No.',
    '¿Parentesco con el titular? Ninguno. ¿Conocido? Sí, pero no lo conozco.',
    '¿Parentesco con el titular? Ninguno. ¿Conocido? ¿Sí?',
    'Soy yo. ¿Parentesco con el titular? Ninguno. ¿Conocido? Sí.',
    '¿Parentesco con el titular? Ninguno. ¿Conocido? Sí. Se lo comunico.',
    '¿Parentesco con el titular? Ninguno. ¿Conocido? Gestor: Sí.',
])
def test_unbound_or_conflicting_yes_is_not_an_intermediary(text):
    assert not short_connection_answers(text)


@pytest.mark.parametrize('combined_segment',[False,True])
def test_production_privacy_uses_the_same_known_intermediary_fact(combined_segment):
    text=('¿Me comunica con Laura Pérez? No se encuentra. '
          '¿Parentesco con el titular? Ninguno. ¿Conocido? Sí. '
          'Mi nombre es Elena, hablamos de MRS y mi llamada es para informar '
          'que su tarjeta presenta cuatro mensualidades en atraso.')
    segments=[{'inicio':0,'fin':100,'texto':text}] if combined_segment else []
    t=TranscriptionModel(file_name='synthetic.wav',audio_path='synthetic.wav',text=text,
        duration_seconds=100,segments=segments,metadata={})
    a=AnalyticsService.analyze_transcription(t,{})
    assert a.metadata['quality_contact_type']=='TERCERO'
    assert a.metadata['privacy_validation']['confirmed_disclosure']
    assert a.metadata['shared_classification']['clasificacion']=='FALLA_GRAVE'


def test_bounded_actor_cannot_cover_an_amount_in_the_next_unknown_utterance():
    from app.services.conversation_evidence import assess_privacy
    text='Mi nombre es Elena, hablamos de MRS y su saldo pendiente. Son 800 pesos.'
    segments=[{'inicio':0,'fin':20,'texto':text}]
    result=assess_privacy(text,segments,third_party_confirmed=True)
    assert not result['confirmed_disclosure']
    assert result['review_required']
