"""Controles sintéticos nuevos con pesos reales. Ejecutar en Linux con la ruta del directorio del modelo."""
import json
from pathlib import Path
import resource
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'proyecto/MRS_Speech_Analytics_v3.6.19_Revision'))
from app.conversation_core.contract import Source, ground
from app.conversation_core.local_language import LocalLanguageModel, LocalSpec
from app.conversation_core.notes import NoteVerifier
from app.conversation_core.resolution import resolve

CASES = [
    ('Soy Miriam, gestora. ¿Hablo con la titular? Sí, soy la titular. Le propongo pagar 650 pesos el martes. Acepto pagar 650 pesos el martes.',
     'CONVENIO', 'Acepta pagar 650 pesos el martes.', 'SUPPORTED'),
    ('Le llama Carlos de cobranza. ¿Es usted el titular? Sí, soy el titular. ¿Puede pagar 920 pesos el lunes? Rechazo la propuesta. No voy a pagar.',
     'NEGATIVA DE PAGO', 'Aceptó pagar 920 pesos el lunes.', 'CONTRADICTED'),
    ('Buenas tardes, soy Laura de atención. ¿Conoce al señor Robles? No conozco al señor Robles. Esta línea es nueva.',
     'NO CONOCEN A DEUDOR', 'La línea fue activada en marzo.', 'UNVERIFIABLE'),
]


def main(folder):
    spec = LocalSpec(folder/'q.gguf', '74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db',
                     folder/'LICENSE', '832dd9e00a68dd83b3c3fb9f5588dad7dcf337a0db50f7d9483f310cd292e92e',
                     'Apache-2.0', 'Qwen2.5-0.5B-Instruct-Q4_K_M', threads=2)
    spec.verify()
    model = LocalLanguageModel(spec)
    verifier = NoteVerifier(model)
    try:
        for i, (text, status, note, verdict) in enumerate(CASES, 1):
            source = Source.from_transcript(text)
            for task, expected in [('conversation', status), ('note', verdict)]:
                row = dict(synthetic_case=i, task=task, expected=expected)
                start = perf_counter()
                try:
                    if task == 'conversation':
                        raw, row['runtime'] = model.interpret(source)
                        row['actual'] = resolve(ground(raw, source))['status']
                    else:
                        result = verifier.verify(note, source)
                        row.update(actual=result['state'], runtime=result['runtime'])
                except Exception as exc:
                    row.update(error=type(exc).__name__, detail=str(exc)[:140])
                row.update(seconds=round(perf_counter()-start, 3), loads=model.loads,
                           peak_process_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
                print(json.dumps(row, ensure_ascii=False), flush=True)
    finally:
        model.close()


if __name__ == '__main__':
    main(Path(sys.argv[1]))
