"""Auditoría de segundo motor + ablación + recuperación de REVISAR (r78).

Qué se reutiliza de verdad y qué es adaptador (sin maquillarlo):

* Configuración A (normativo solo): motor real
  ``AnalyticsService.analyze_transcription`` (sin aprendizaje local ni
  política de estatus), el mismo punto de entrada que usa
  ``conversation_core.sequential.interpreter.norm``.
* Configuración B (conversacional solo): memoria real del segundo motor,
  ``conversation_core.sequential.memory.reconstruct`` (que a su vez ejecuta
  ``financial_memory``), sobre eventos semánticos sintéticos etiquetados con
  el contrato público ``sequential.contract.FIELDS``. El detector ONNX
  (MiniLM + cabeza ``hechos.int8.onnx``) NO se ejecuta: sus pesos no están en
  este checkout y son el componente pesado; las etiquetas de evento hacen de
  sustituto declarado del detector, no del razonamiento conversacional.
* Configuración C (integración): reglas de contraste de este módulo que
  espejan los principios de ``sequential.interpreter.resolve`` (contradicción
  => no se fabrica firmeza; compromiso exige aceptación vinculada a términos;
  contrapropuesta no es negativa) sin autoridad normativa nueva.
* Configuración D: C + evidencia de fragmento SIMULADA (etiquetada como tal;
  no es audio real ni una segunda escucha ejecutada).

Ninguna función de aquí cambia reglas Bradescard, ponderaciones ni umbrales:
la fecha fuera de plazo se evalúa con ``grave_date_policy`` existente y la
aprobación de calidad solo puede venir de la clasificación normativa real.
"""
from __future__ import annotations

import re
import time
import unicodedata
from copy import deepcopy
from typing import Any, Dict, List, Optional

CONFIGS = ("A_NORMATIVO", "B_CONVERSACIONAL", "C_INTEGRACION",
           "D_INTEGRACION_FRAGMENTO_SIMULADO")

# ---------------------------------------------------------------------------
# Casos sintéticos etiquetados (sin datos sensibles; importes/fechas ficticios)
# ---------------------------------------------------------------------------

def _ev(index, actor, accion, quote, *, question=False, conditional=False,
        payment_response=None, response_to=None, disputed=False):
    """Evento con el contrato público de sequential.contract.FIELDS."""
    fields = {
        "actor": actor, "intencion": "NEGOCIAR", "accion": accion,
        "tiempo": "FUTURO" if accion in ("COMPROMISO", "OFERTA", "TENTATIVA")
                  else "PRESENTE",
        "condicion": "PREGUNTA" if question else
                     "CONDICIONAL" if conditional else "NINGUNA",
        "aceptacion": "SI" if accion in ("COMPROMISO", "RECADO_ACEPTADO") else
                      "NO" if accion in ("RECHAZO", "RECADO_RECHAZADO") else
                      "NO_APLICA",
        "negacion": "SI" if accion == "RECHAZO" else "NO",
    }
    if accion == "IDENTIDAD":
        fields["intencion"] = "IDENTIFICAR"
    if accion.startswith("RECADO"):
        fields["intencion"] = "CONTACTAR"
    ev = {"index": index, "fields": fields,
          "evidence": {"start": 0, "end": len(quote), "quote": quote},
          "coherent": True, "question": question, "channel": False,
          "conditional": conditional, "disputed": disputed,
          "margin": {"actor": 0.5, "accion": 0.5}}
    if payment_response:
        ev["payment_response"] = payment_response
    if response_to is not None:
        ev["response_to"] = response_to
    return ev


_ID = lambda i=0: _ev(i, "TITULAR", "IDENTIDAD", "Sí, soy el titular.")
_OFERTA = lambda i, q: _ev(i, "GESTOR", "OFERTA", q, question=True)

CASES: List[Dict[str, Any]] = [
    {
        "id": "convenio_aceptado", "expected": "CONVENIO",
        "transcript": ("GESTOR: ¿Hablo con el titular? TITULAR: Sí, soy el titular. "
                       "GESTOR: ¿Acepta pagar 1500 pesos el día 15 de enero? "
                       "TITULAR: Sí, acepto, me comprometo a pagar 1500 pesos el día 15 de enero. "
                       "GESTOR: Puede pagar en banco o tienda. Gracias, hasta luego."),
        "events": [_ID(), _OFERTA(1, "¿Acepta pagar 1500 pesos el día 15 de enero?"),
                   _ev(2, "TITULAR", "COMPROMISO",
                       "Sí, acepto, me comprometo a pagar 1500 pesos el día 15 de enero.",
                       payment_response="ACCEPTANCE", response_to=1)],
    },
    {
        "id": "contrapropuesta_cantidad", "expected": "CONTRAPROPUESTA",
        "transcript": ("GESTOR: ¿Hablo con el titular? TITULAR: Sí, soy el titular. "
                       "GESTOR: ¿Acepta pagar 1500 pesos el día 15 de enero? "
                       "TITULAR: Esa cantidad no puedo, mejor pago 800 pesos el día 15 de enero. "
                       "GESTOR: Lo reviso y le confirmo."),
        "events": [_ID(), _OFERTA(1, "¿Acepta pagar 1500 pesos el día 15 de enero?"),
                   _ev(2, "TITULAR", "TENTATIVA",
                       "Esa cantidad no puedo, mejor pago 800 pesos el día 15 de enero.",
                       payment_response="CONDITIONAL", response_to=1)],
    },
    {
        "id": "contrapropuesta_fecha", "expected": "CONTRAPROPUESTA",
        "transcript": ("GESTOR: ¿Hablo con el titular? TITULAR: Sí, soy el titular. "
                       "GESTOR: ¿Acepta pagar 1500 pesos el día 15 de enero? "
                       "TITULAR: El importe sí, pero mejor el día 20 de enero pago los 1500 pesos. "
                       "GESTOR: Lo reviso y le confirmo."),
        "events": [_ID(), _OFERTA(1, "¿Acepta pagar 1500 pesos el día 15 de enero?"),
                   _ev(2, "TITULAR", "TENTATIVA",
                       "El importe sí, pero mejor el día 20 de enero pago los 1500 pesos.",
                       payment_response="CONDITIONAL", response_to=1)],
    },
    {
        "id": "negativa", "expected": "NEGATIVA",
        "transcript": ("GESTOR: ¿Hablo con el titular? TITULAR: Sí, soy el titular. "
                       "GESTOR: ¿Acepta pagar 1500 pesos el día 15 de enero? "
                       "TITULAR: No voy a pagar nada, no acepto ningún convenio. "
                       "GESTOR: Entendido, gracias."),
        "events": [_ID(), _OFERTA(1, "¿Acepta pagar 1500 pesos el día 15 de enero?"),
                   _ev(2, "TITULAR", "RECHAZO", "No voy a pagar nada, no acepto.",
                       payment_response="REJECTION", response_to=1)],
    },
    {
        "id": "recado_aceptado", "expected": "RECADO",
        "transcript": ("GESTOR: Buenos días, ¿se encuentra el titular? "
                       "TERCERO: No está, soy su familiar. "
                       "GESTOR: ¿Le puede dar el recado de que nos llame? "
                       "TERCERO: Sí, yo le aviso, tomo el recado. GESTOR: Gracias."),
        "events": [_ev(0, "FAMILIAR", "IDENTIDAD", "No está, soy su familiar."),
                   _ev(1, "GESTOR", "RECADO_PROPUESTO", "¿Le puede dar el recado?",
                       question=True),
                   _ev(2, "FAMILIAR", "RECADO_ACEPTADO", "Sí, yo le aviso, tomo el recado.")],
    },
    {
        "id": "titular_cuelga", "expected": "TITULAR_CUELGA",
        "transcript": ("GESTOR: ¿Hablo con el titular? TITULAR: Sí, soy el titular. "
                       "GESTOR: Le propongo un convenio de pago. "
                       "TITULAR: No me interesa, voy a colgar. [el titular cuelga]"),
        "events": [_ID(), _OFERTA(1, "¿Acepta pagar 1500 pesos el día 15 de enero?"),
                   _ev(2, "TITULAR", "RECHAZO", "No me interesa, voy a colgar.",
                       payment_response="REJECTION", response_to=1)],
        "hangup_metadata": {"explicit_holder_hangup": True},
    },
    {
        "id": "gestor_cuelga", "expected": "GESTOR_CUELGA",
        "transcript": ("GESTOR: ¿Hablo con el titular? TITULAR: Sí, soy el titular. "
                       "GESTOR: Le propongo pagar 1500 pesos el día 15 de enero. "
                       "[el gestor cuelga sin cerrar]"),
        "events": [_ID(), _OFERTA(1, "¿Acepta pagar 1500 pesos el día 15 de enero?")],
        "hangup_metadata": {"explicit_agent_hangup": True},
    },
    {
        "id": "cuelga_indeterminado", "expected": "INDETERMINADO",
        "transcript": ("GESTOR: ¿Hablo con el titular? TITULAR: Sí, soy el titular. "
                       "GESTOR: Le propongo pagar 1500 pesos el día 15 de enero. "
                       "TITULAR: Ajá. [fin abrupto sin evidencia de quién cortó]"),
        "events": [_ID(), _OFERTA(1, "¿Acepta pagar 1500 pesos el día 15 de enero?"),
                   _ev(2, "TITULAR", "OTRO", "Ajá.")],
        "hangup_metadata": {},
        # Sin evidencia de corte, lo correcto es no atribuirlo: queda REVISAR.
        "expected_revisar": True,
    },
    {
        "id": "importe_eliptico_contexto", "expected": "CONVENIO",
        "transcript": ("GESTOR: ¿Hablo con el titular? TITULAR: Sí, soy el titular. "
                       "GESTOR: ¿Acepta pagar 1500 pesos el día 15 de enero? "
                       "TITULAR: Sí, ese importe y esa fecha, acepto. GESTOR: Gracias."),
        "events": [_ID(), _OFERTA(1, "¿Acepta pagar 1500 pesos el día 15 de enero?"),
                   _ev(2, "TITULAR", "COMPROMISO", "Sí, ese importe y esa fecha, acepto.",
                       payment_response="ACCEPTANCE", response_to=1)],
    },
    {
        "id": "fecha_complementaria_contexto", "expected": "CONVENIO",
        "transcript": ("GESTOR: ¿Hablo con el titular? TITULAR: Sí, soy el titular. "
                       "GESTOR: ¿Acepta pagar 1500 pesos? "
                       "TITULAR: Sí, acepto los 1500 pesos el día 15 de enero. GESTOR: Gracias."),
        "events": [_ID(), _OFERTA(1, "¿Acepta pagar 1500 pesos?"),
                   _ev(2, "TITULAR", "COMPROMISO",
                       "Sí, acepto los 1500 pesos el día 15 de enero.",
                       payment_response="ACCEPTANCE", response_to=1)],
    },
    {
        "id": "importe_ambiguo_sin_contexto", "expected": "CONVENIO",
        "transcript": ("GESTOR: ¿Hablo con el titular? TITULAR: Sí, soy el titular. "
                       "GESTOR: Puede pagar 800 pesos o 1500 pesos el día 15 de enero, ¿cuál acepta? "
                       "TITULAR: Sí, acepto. GESTOR: Gracias."),
        "events": [_ID(),
                   _OFERTA(1, "Puede pagar 800 pesos o 1500 pesos el día 15 de enero, ¿cuál acepta?"),
                   _ev(2, "TITULAR", "COMPROMISO", "Sí, acepto.",
                       payment_response="ACCEPTANCE", response_to=1)],
        "fragment_evidence": {"simulated": True, "outcome": "CONVENIO",
                              "quote": "[fragmento simulado] los 800 pesos, acepto",
                              "resolves": "importe"},
    },
    {
        "id": "contradiccion_motores", "expected": "NEGATIVA",
        "transcript": ("GESTOR: ¿Hablo con el titular? TITULAR: Sí, soy el titular. "
                       "GESTOR: ¿Acepta pagar 1500 pesos el día 15 de enero? "
                       "TITULAR: No voy a pagar nada, no acepto ningún convenio. "
                       "GESTOR: Entendido, gracias."),
        # Etiquetas conversacionales deliberadamente contrarias al texto:
        # simulan un detector que leyó aceptación donde el normativo lee negativa.
        "events": [_ID(), _OFERTA(1, "¿Acepta pagar 1500 pesos el día 15 de enero?"),
                   _ev(2, "TITULAR", "COMPROMISO",
                       "Acepto pagar 1500 pesos el día 15 de enero.",
                       payment_response="ACCEPTANCE", response_to=1)],
        "fragment_evidence": {"simulated": True, "outcome": "NEGATIVA",
                              "quote": "[fragmento simulado] no voy a pagar nada",
                              "resolves": "contradiccion"},
    },
    {
        "id": "convenio_fuera_de_plazo", "expected": "CONVENIO",
        "expected_quality": "FALLA_GRAVE",
        "transcript": ("GESTOR: ¿Hablo con el titular? TITULAR: Sí, soy el titular. "
                       "GESTOR: ¿Acepta pagar 1500 pesos el día 28 de enero? "
                       "TITULAR: Sí, acepto, me comprometo a pagar 1500 pesos el día 28 de enero. "
                       "GESTOR: Gracias, hasta luego."),
        "events": [_ID(), _OFERTA(1, "¿Acepta pagar 1500 pesos el día 28 de enero?"),
                   _ev(2, "TITULAR", "COMPROMISO",
                       "Sí, acepto, me comprometo a pagar 1500 pesos el día 28 de enero.",
                       payment_response="ACCEPTANCE", response_to=1)],
        # Ventana/vencimiento ficticios para ejercer grave_date_policy real.
        "negotiation_window": {"promise_date": "2027-01-28",
                               "due_date": "2027-01-20",
                               "window_end": "2027-01-20"},
    },
    {
        "id": "motivo_no_pago_sondeado", "expected": "NEGATIVA",
        "transcript": ("GESTOR: ¿Hablo con el titular? TITULAR: Sí, soy el titular. "
                       "GESTOR: ¿Acepta pagar 1500 pesos el día 15 de enero? "
                       "TITULAR: No puedo, perdí mi empleo y no tengo ingresos. "
                       "GESTOR: ¿Cuál es el motivo de no pago? "
                       "TITULAR: El desempleo, no voy a pagar este mes."),
        "events": [_ID(), _OFERTA(1, "¿Acepta pagar 1500 pesos el día 15 de enero?"),
                   _ev(2, "TITULAR", "RECHAZO",
                       "No puedo, perdí mi empleo, no voy a pagar este mes.",
                       payment_response="REJECTION", response_to=1)],
    },
]

# ---------------------------------------------------------------------------
# Negociación: propuesta / contrapropuesta / aceptación / rechazo / compromiso
# ---------------------------------------------------------------------------

def classify_negotiation(events: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Secuencia negociadora desde eventos etiquetados (contrato FIELDS).

    Una contrapropuesta (términos distintos propuestos por el titular) es un
    estado propio: nunca se degrada a negativa ni se promueve a compromiso
    sin aceptación expresa posterior del gestor/titular sobre esos términos.
    """
    sequence, state = [], "SIN_PROPUESTA"
    offer_terms = None
    for e in events or []:
        actor, accion = e["fields"]["actor"], e["fields"]["accion"]
        quote = e["evidence"]["quote"]
        amounts = re.findall(r"\d[\d,]*\s*pesos", quote)
        dates = re.findall(r"día \d{1,2} de \w+", quote)
        if accion == "OFERTA" and actor == "GESTOR":
            offer_terms = (amounts, dates)
            state = "PROPUESTA"
            sequence.append({"step": "PROPUESTA", "event": e["index"]})
        elif accion == "TENTATIVA" and actor == "TITULAR" and (amounts or dates):
            differs = offer_terms is not None and (
                (amounts and amounts != offer_terms[0]) or
                (dates and dates != offer_terms[1]))
            state = "CONTRAPROPUESTA" if differs else "TENTATIVA"
            sequence.append({"step": state, "event": e["index"],
                             "amounts": amounts, "dates": dates})
        elif accion == "COMPROMISO" and actor == "TITULAR":
            state = "COMPROMISO"
            sequence.append({"step": "ACEPTACION_Y_COMPROMISO",
                             "event": e["index"]})
        elif accion == "RECHAZO" and actor == "TITULAR":
            state = "RECHAZO"
            sequence.append({"step": "RECHAZO", "event": e["index"]})
    return {"state": state, "sequence": sequence,
            "counterproposal_is_rejection": False}


# ---------------------------------------------------------------------------
# Quién cuelga (reutiliza audit_context.hangup_origin; nunca último hablante)
# ---------------------------------------------------------------------------

def hangup(case_or_metadata: Dict[str, Any]) -> Dict[str, Any]:
    from app.services.audit_context import hangup_origin
    meta = case_or_metadata.get("hangup_metadata", case_or_metadata) or {}
    result = hangup_origin(meta)
    mapping = {"TITULAR": "TITULAR_CUELGA", "GESTOR": "GESTOR_CUELGA",
               "CORTE_TECNICO": "CORTE_TECNICO",
               "FINALIZACION_NORMAL": "FINALIZACION_NORMAL",
               "INDETERMINADO": "INDETERMINADO"}
    return {**result, "outcome": mapping[result["origin"]]}


# ---------------------------------------------------------------------------
# Notas: sin nota no penaliza; discrepancia audio/nota/estatus con evidencia
# ---------------------------------------------------------------------------

def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text or "").lower())
    return "".join(c for c in text if not unicodedata.combining(c))


_NOTE_CLAIMS = (
    ("CONVENIO", ("convenio", "compromiso de pago", "promesa de pago", "acepto pagar")),
    ("NEGATIVA", ("negativa", "se nego", "no acepto", "no va a pagar")),
    ("RECADO", ("recado", "mensaje con", "se le dejo mensaje")),
    ("TITULAR_CUELGA", ("titular colgo", "colgo la llamada", "cuelgan", "titular cuelga")),
)


def compare_note(note: Optional[str], audio_outcome: Optional[str],
                 status: Optional[str] = None) -> Dict[str, Any]:
    """Contraste nota vs resultado de audio vs estatus registrado.

    Sin nota: ``SIN NOTA DISPONIBLE`` y ``penalized=False`` (coherente con
    ``audit_context.coverage_evaluation``: nota ausente = NO_APLICA y con
    ``conversation_core.notes``: NO_NOTE sin inferencia). Con nota, solo se
    marca discrepancia si la nota afirma un resultado distinto del audio;
    la evidencia es la afirmación localizada en la nota, no una inferencia.
    """
    if not note or not str(note).strip():
        return {"state": "SIN NOTA DISPONIBLE", "penalized": False,
                "discrepancy": False, "evidence": []}
    folded = _fold(note)
    claims = [name for name, needles in _NOTE_CLAIMS
              if any(n in folded for n in needles)]
    evidence = [{"claim": c, "note_quote": str(note).strip()[:200]}
                for c in claims]
    audio = (audio_outcome or "").upper()
    discrepancy = bool(claims and audio and audio not in claims
                       and audio != "INDETERMINADO")
    status_folded = _fold(status)
    status_claims = [name for name, needles in _NOTE_CLAIMS
                     if any(n in status_folded for n in needles)]
    return {
        "state": "DISCREPANCIA_NOTA_AUDIO" if discrepancy else
                 "SIN_DISCREPANCIA_DETECTADA",
        "penalized": False,  # la discrepancia se documenta; no inventa sanción
        "discrepancy": discrepancy,
        "note_claims": claims, "audio_outcome": audio or None,
        "status": status, "status_claims": status_claims,
        "status_matches_audio": (audio in status_claims) if status_claims else None,
        "evidence": evidence,
        "classification_authority": False,
    }


# ---------------------------------------------------------------------------
# Configuraciones A / B / C / D
# ---------------------------------------------------------------------------

def _result(outcome, *, revisar, approved=False, quality=None, detail=None):
    return {"outcome": outcome, "determined": outcome not in
            ("INCIERTO", "INDETERMINADO"), "revisar": bool(revisar),
            "approved": bool(approved), "quality": quality,
            "detail": detail or {}}


def run_normative(case: Dict[str, Any]) -> Dict[str, Any]:
    """A: motor normativo real sobre la transcripción sintética."""
    from app.models.transcriptions import TranscriptionModel
    from app.services.analytics_service import AnalyticsService
    from app.services.classification_policy import APPROVED_RESULTS
    t = TranscriptionModel("audio.wav", "", case["transcript"],
                           duration_seconds=120, segments=[])
    r = AnalyticsService.analyze_transcription(
        t, {}, _apply_local_learning=False, _apply_status_policy=False)
    m = r.metadata
    classification = m["shared_classification"]["clasificacion"]
    detected = (m.get("status_validation") or {}).get("detected_status") or ""
    neg = m.get("negotiation_validation") or {}
    if (neg.get("commitment_confirmed") and neg.get("agreement_amount_confirmed")
            and neg.get("payment_date_confirmed")):
        outcome = "CONVENIO"
    elif "NEGATIVA" in detected:
        outcome = "NEGATIVA"
    elif "MENSAJE" in detected or "RECADO" in detected:
        outcome = "RECADO"
    elif "NO CONOCEN" in detected:
        outcome = "NO_CONOCEN"
    else:
        outcome = "INCIERTO"
    return _result(outcome, revisar=classification == "REVISAR"
                   or outcome == "INCIERTO",
                   approved=classification in APPROVED_RESULTS,
                   quality=classification,
                   detail={"detected_status": detected,
                           "score": r.compliance_score,
                           "contact_type": m.get("quality_contact_type"),
                           "negotiation_kind": (neg.get("active_negotiation")
                                                or {}).get("kind")})


def run_conversational(case: Dict[str, Any]) -> Dict[str, Any]:
    """B: memoria conversacional real sobre eventos etiquetados.

    ``reconstruct`` + ``financial_memory`` deciden planes/estados; el
    adaptador solo traduce su cierre al vocabulario de resultados y lee los
    eventos de recado que la memoria financiera no modela.
    """
    from app.conversation_core.sequential.memory import reconstruct
    from app.conversation_core.sequential.contract import validate
    events = deepcopy(case["events"])
    for e in events:
        validate(e["fields"])
    mem = reconstruct(events)
    negotiation = classify_negotiation(events)
    actions = [(e["fields"]["actor"], e["fields"]["accion"]) for e in events]
    plan = mem["plans"][mem["active"]] if mem["active"] is not None else None
    financial = mem.get("financial") or {}
    if any(a == "RECADO_ACEPTADO" for _, a in actions):
        outcome = "RECADO"
    elif negotiation["state"] == "CONTRAPROPUESTA":
        outcome = "CONTRAPROPUESTA"
    elif mem["closing"] == "ACEPTADO" and plan and plan["amounts"] \
            and plan["dates"] and not plan["conditions"] \
            and not mem["contradictions"]:
        # Importe ambiguo: dos importes en la oferta sin desambiguación no
        # acreditan qué se aceptó, aunque la memoria cierre el plan.
        offer_amounts = {s["quote"] for s in plan["amounts"]}
        outcome = "CONVENIO" if len(offer_amounts) == 1 else "INCIERTO"
    elif mem["closing"] in ("RECHAZADO", "REVOCADO"):
        outcome = "NEGATIVA"
    else:
        outcome = "INCIERTO"
    return _result(outcome, revisar=outcome == "INCIERTO",
                   detail={"closing": mem["closing"],
                           "financial_closing": financial.get("closing"),
                           "negotiation": negotiation["state"],
                           "contradictions": mem["contradictions"],
                           "detector": "ETIQUETAS_SINTETICAS_SIN_ONNX"})


_CONFLICTS = {frozenset(("CONVENIO", "NEGATIVA")),
              frozenset(("CONVENIO", "RECADO")),
              frozenset(("NEGATIVA", "RECADO")),
              frozenset(("CONTRAPROPUESTA", "NEGATIVA"))}


def _grave(case, outcome):
    """Falla grave por plazo con la política existente; conserva CONVENIO."""
    window = case.get("negotiation_window")
    if outcome != "CONVENIO" or not window:
        return None
    from app.services.grave_date_policy import confirmed_grave_payment_date
    negotiation = {
        "financial_validation_applicable": True,
        "commitment_confirmed": True, "amount_confirmed": True,
        "agreement_amount_confirmed": True, "payment_date_confirmed": True,
        "commitment_evidence": {"accepted": True},
        "promise_date": window["promise_date"],
        "due_date": window.get("due_date"),
        "mora_payment_policy": {"window_end": window.get("window_end")},
    }
    return confirmed_grave_payment_date(negotiation)


def integrate(case, a, b, fragment=None):
    """C (y D si hay fragmento): contraste sin flexibilizar reglas."""
    hang = hangup(case)
    detail = {"hangup": hang, "fragment_simulated": bool(fragment)}
    if fragment and fragment.get("simulated"):
        detail["fragment_quote"] = fragment.get("quote")
        return _result(fragment["outcome"], revisar=False, approved=False,
                       quality=a["quality"], detail=detail)
    # Finalización con evidencia explícita manda sobre la inferencia de
    # resultado cuando el caso es de corte; sin evidencia no se atribuye.
    if "hangup_metadata" in case:
        if hang["outcome"] == "INDETERMINADO":
            return _result("INDETERMINADO", revisar=True,
                           quality=a["quality"], detail=detail)
        return _result(hang["outcome"], revisar=False,
                       quality=a["quality"], detail=detail)
    if a["determined"] and b["determined"] and a["outcome"] != b["outcome"]:
        if frozenset((a["outcome"], b["outcome"])) in _CONFLICTS:
            return _result("INCIERTO", revisar=True, quality=a["quality"],
                           detail={**detail, "cause": "contradiccion_motores",
                                   "a": a["outcome"], "b": b["outcome"]})
        # B más específico (contrapropuesta) que un A genérico: se conserva
        # la lectura conversacional sin aprobar calidad por ello.
        outcome = b["outcome"]
    elif b["determined"]:
        outcome = b["outcome"]
    elif a["determined"]:
        outcome = a["outcome"]
    else:
        return _result("INCIERTO", revisar=True, quality=a["quality"],
                       detail={**detail, "cause": "falta_evidencia"})
    grave = _grave(case, outcome)
    if grave:
        return _result(outcome, revisar=False, approved=False,
                       quality="FALLA_GRAVE",
                       detail={**detail, "grave": grave,
                               "dictamination_preserved": outcome})
    # Aprobar calidad sigue siendo potestad exclusiva del normativo real y
    # solo si su resultado coincide con el integrado.
    approved = bool(a["approved"] and a["outcome"] == outcome)
    return _result(outcome, revisar=False, approved=approved,
                   quality=a["quality"], detail=detail)


def run_case(case: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Las 4 configuraciones sobre el mismo caso, con tiempo por configuración."""
    out = {}
    t0 = time.perf_counter(); a = run_normative(case)
    out["A_NORMATIVO"] = {**a, "ms": (time.perf_counter() - t0) * 1000}
    t0 = time.perf_counter(); b = run_conversational(case)
    out["B_CONVERSACIONAL"] = {**b, "ms": (time.perf_counter() - t0) * 1000}
    t0 = time.perf_counter(); c = integrate(case, a, b)
    out["C_INTEGRACION"] = {**c, "ms": out["A_NORMATIVO"]["ms"]
                            + out["B_CONVERSACIONAL"]["ms"]
                            + (time.perf_counter() - t0) * 1000}
    fragment = case.get("fragment_evidence")
    t0 = time.perf_counter()
    d = integrate(case, a, b, fragment=fragment) if fragment else dict(c)
    out["D_INTEGRACION_FRAGMENTO_SIMULADO"] = {
        **d, "ms": out["C_INTEGRACION"]["ms"] + (time.perf_counter() - t0) * 1000,
        "fragment_simulated": bool(fragment)}
    return out


def run_ablation(cases: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Tabla de ablación: resueltos, REVISAR, falsas aprobaciones, ms/caso."""
    cases = CASES if cases is None else cases
    # Calentamiento de imports: el costo de importar motores no es costo
    # por caso y sesgaría la primera medición de cada configuración.
    from app.conversation_core.sequential.memory import reconstruct  # noqa
    from app.services.analytics_service import AnalyticsService  # noqa
    per_case, metrics = {}, {}
    for config in CONFIGS:
        metrics[config] = {"cases": len(cases), "resolved": 0, "revisar": 0,
                           "false_approvals": 0, "outcome_matches": 0,
                           "total_ms": 0.0}
    for case in cases:
        results = run_case(case)
        per_case[case["id"]] = {"expected": case["expected"], "results": results}
        for config, r in results.items():
            m = metrics[config]
            m["total_ms"] += r["ms"]
            m["revisar"] += int(r["revisar"])
            m["resolved"] += int(not r["revisar"] and r["determined"])
            m["outcome_matches"] += int(r["outcome"] == case["expected"])
            # Falsa aprobación: aprobar calidad cuando el resultado no es el
            # esperado o cuando lo esperado es FALLA_GRAVE/REVISAR.
            if r["approved"] and (r["outcome"] != case["expected"]
                                  or case.get("expected_quality") == "FALLA_GRAVE"
                                  or case.get("expected_revisar")):
                m["false_approvals"] += 1
    for m in metrics.values():
        m["ms_per_case"] = round(m.pop("total_ms") / max(m["cases"], 1), 3)
    return {"metrics": metrics, "per_case": per_case,
            "fragment_evidence_simulated": True,
            "detector_onnx_executed": False}


# ---------------------------------------------------------------------------
# Recuperación de REVISAR por causa
# ---------------------------------------------------------------------------

# causa -> (mecanismo, automática, costo relativo)
RECOVERY_MECHANISMS = {
    "titular": ("Identidad expresa + aceptación vinculada a oferta en memoria "
                "conversacional; sin identidad no se atribuye.", True, "bajo"),
    "confusion_roles": ("Relectura de roles por área de diálogo y transferencia "
                        "de interlocutor (memory.reconstruct); roles mezclados "
                        "no se fuerzan a una voz.", True, "bajo"),
    "convenio": ("Plan financiero completo (importe+fecha únicos, aceptación "
                 "vinculada, sin condiciones ni contradicciones).", True, "bajo"),
    "importe": ("Desambiguación por contexto: importe único en oferta aceptada "
                "o complemento del titular; dos importes sin elegir = fragmento "
                "focalizado.", True, "bajo/medio"),
    "fecha": ("Fecha complementaria vinculada al plan aceptado; fecha suelta "
              "sin aceptación no crea compromiso.", True, "bajo/medio"),
    "motivo": ("Motivo solo si el gestor sondeó y el titular respondió; nunca "
               "supuesto. Sin sondeo queda incumplimiento, no REVISAR resuelto.",
               True, "bajo"),
    "negativa": ("Rechazo expreso del titular vinculado a la propuesta; "
                 "contrapropuesta no cuenta como negativa.", True, "bajo"),
    "recado": ("Propuesta de recado + aceptación expresa del tercero/familiar "
               "posterior a la propuesta.", True, "bajo"),
    "finalizacion": ("Solo evidencia explícita de quién cortó / señal técnica / "
                     "cierre normal; último hablante nunca atribuye.", False,
                     "medio (fragmento final)"),
    "contradiccion": ("Contradicción entre motores no se resuelve por mayoría: "
                      "reevaluación focalizada del fragmento en disputa.", False,
                      "medio (fragmento focalizado)"),
}


def recover_review(cause: str, evidence: Optional[Dict[str, Any]] = None
                   ) -> Dict[str, Any]:
    """Intenta resolver un REVISAR por causa, solo con evidencia suficiente.

    ``evidence`` trae hechos ya acreditados (booleanos con nombre explícito).
    Si falta cualquiera de los requeridos, el resultado permanece REVISAR:
    recuperar no es flexibilizar la regla que originó la revisión.
    """
    ev = evidence or {}
    if cause not in RECOVERY_MECHANISMS:
        return {"cause": cause, "state": "REVISAR", "automatic": False,
                "mechanism": "Causa no catalogada; revisión humana.",
                "cost": "humano", "missing": ["causa_catalogada"]}
    mechanism, automatic, cost = RECOVERY_MECHANISMS[cause]
    required = {
        "titular": ("identity_explicit", "acceptance_bound_to_offer"),
        "confusion_roles": ("single_role_per_area", "handover_accounted"),
        "convenio": ("amount_unique", "date_unique", "acceptance_bound",
                     "no_conditions", "no_contradictions"),
        "importe": ("amount_disambiguated",),
        "fecha": ("date_bound_to_accepted_plan",),
        "motivo": ("motive_asked", "motive_answered_by_holder"),
        "negativa": ("explicit_rejection_by_holder", "bound_to_proposal"),
        "recado": ("message_proposed", "receipt_accepted_after_proposal"),
        "finalizacion": ("explicit_hangup_evidence",),
        "contradiccion": ("focal_fragment_reevaluated",
                          "fragment_supports_single_outcome"),
    }[cause]
    # Importe/fecha también se recuperan con fragmento focalizado acreditado.
    if cause in ("importe", "fecha") and ev.get("focal_fragment_reevaluated") \
            and ev.get("fragment_supports_single_outcome"):
        required = ()
    missing = [k for k in required if not ev.get(k)]
    resolved = not missing
    return {"cause": cause, "state": "RESUELTO" if resolved else "REVISAR",
            "automatic": automatic and resolved, "mechanism": mechanism,
            "cost": cost, "missing": missing,
            "rules_relaxed": False}
