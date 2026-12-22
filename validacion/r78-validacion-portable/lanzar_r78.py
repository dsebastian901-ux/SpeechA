#!/usr/bin/env python3
"""Lanzador r78: captura, normalización y validación de rutas en Python.

Sustituye la captura con ``set /p`` y la concatenación de variables CMD de
``INICIAR_VALIDACION_R78.cmd`` (hallazgos Windows 7661dba: con comillas
``No se esperaba Noviembre.xlsx""==""`` y sin comillas
``validar_r78.py: error: unrecognized arguments: Noviembre.xlsx`` porque una
ruta con espacios se partía en varios argumentos).

El CMD queda como bootstrap mínimo del entorno validado y delega aquí.
Todo subproceso se lanza con lista estructurada de argumentos, sin
``shell=True`` ni concatenación de comandos. Selector gráfico Tkinter
(biblioteca estándar, sin dependencias nuevas) con alternativa de consola
si la interfaz gráfica no está disponible.

No modifica entorno virtual, dependencias, modelos, hashes, motores,
reglas, calificaciones, dictaminación, reportes ni checkpoints: solo
selecciona, valida y lanza ``validar_r78.py`` en el mismo entorno validado.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

AQUI = Path(__file__).resolve().parent
import uuid
if __name__=='__main__':
    sys.dont_write_bytecode=True
    sys.pycache_prefix=str(Path(__file__).resolve().parent/('.no-cache-'+uuid.uuid4().hex))
sys.path.insert(0, str(AQUI))
from entorno_r78 import asegurar_entorno  # noqa: E402

AUDIO_EXT = {".wav", ".mp3", ".m4a", ".ogg", ".flac", ".opus", ".wma"}
EXCEL_EXT = {".xlsx", ".xlsm"}
MODALIDADES = ("A", "B", "C", "ABC")
# Caracteres que Windows no admite en rutas (la unidad "C:" sí lleva ":").
INVALIDOS_WINDOWS = set('<>|?*"')


@dataclass
class Seleccion:
    fuente: str = ""          # audio, carpeta de audios o ZIP
    excel: str = ""           # opcional; vacío = sin Excel
    modalidad: str = "ABC"
    resultados: str = "evidencia_r78"
    # Normalizados por validar_seleccion():
    fuente_path: Path | None = field(default=None, repr=False)
    excel_path: Path | None = field(default=None, repr=False)
    resultados_path: Path | None = field(default=None, repr=False)


def limpiar_ruta(texto: str | None) -> str:
    """Normaliza una ruta capturada: espacios y comillas envolventes fuera.

    Acepta lo que la usuaria pega en consola o selector: con o sin comillas
    dobles/simples envolventes (incluso duplicadas), espacios extremos y
    variables de entorno. Los espacios, acentos, paréntesis y demás
    caracteres válidos internos se conservan intactos.
    """
    ruta = (texto or "").strip()
    cambiado = True
    while cambiado and len(ruta) >= 2:
        cambiado = False
        if ruta[0] == ruta[-1] and ruta[0] in "\"'":
            ruta = ruta[1:-1].strip()
            cambiado = True
    return os.path.expandvars(os.path.expanduser(ruta)).strip()


def _revisar_caracteres(ruta: str, etiqueta: str) -> None:
    resto = ruta[2:] if len(ruta) > 2 and ruta[1] == ":" else ruta
    malos = sorted(INVALIDOS_WINDOWS.intersection(resto))
    if malos:
        raise ValueError(
            f"{etiqueta}: la ruta contiene caracteres no válidos en "
            f"Windows ({' '.join(malos)}): {ruta}")


def validar_seleccion(sel: Seleccion) -> Seleccion:
    """Valida existencia y formato; devuelve la selección normalizada.

    Lanza ValueError con el motivo exacto. No crea ni modifica nada salvo
    comprobar que la carpeta de resultados puede crearse.
    """
    modalidad = (sel.modalidad or "ABC").strip().upper()
    if modalidad not in MODALIDADES:
        raise ValueError(
            f"Modalidad no válida: {sel.modalidad!r}. Elige A, B, C o ABC.")
    sel.modalidad = modalidad

    fuente = limpiar_ruta(sel.fuente)
    if not fuente:
        raise ValueError("Falta la fuente: elige un audio, una carpeta de "
                         "audios o un archivo ZIP.")
    _revisar_caracteres(fuente, "Fuente de audios")
    fuente_path = Path(fuente)
    if not fuente_path.exists():
        raise ValueError(f"La fuente de audios no existe: {fuente}")
    if fuente_path.is_file():
        ext = fuente_path.suffix.lower()
        if ext != ".zip" and ext not in AUDIO_EXT:
            raise ValueError(
                f"Formato de fuente no admitido ({ext or 'sin extensión'}): "
                f"{fuente}. Debe ser audio "
                f"({', '.join(sorted(AUDIO_EXT))}), carpeta o ZIP.")
    elif not fuente_path.is_dir():
        raise ValueError(f"La fuente no es archivo ni carpeta: {fuente}")
    sel.fuente, sel.fuente_path = fuente, fuente_path

    excel = limpiar_ruta(sel.excel)
    if excel:
        _revisar_caracteres(excel, "Excel")
        excel_path = Path(excel)
        if not excel_path.is_file():
            raise ValueError(f"El Excel opcional no existe: {excel}")
        if excel_path.suffix.lower() not in EXCEL_EXT:
            raise ValueError(
                f"Formato de Excel no admitido "
                f"({excel_path.suffix.lower() or 'sin extensión'}): {excel}. "
                f"Debe ser .xlsx o .xlsm, o déjalo vacío.")
        sel.excel, sel.excel_path = excel, excel_path
    else:
        sel.excel, sel.excel_path = "", None
    if modalidad == "A" and sel.excel_path is None:
        raise ValueError("La modalidad A es auditoría con Excel: elige el "
                         "Excel o cambia a B, C o ABC.")

    resultados = limpiar_ruta(sel.resultados) or "evidencia_r78"
    _revisar_caracteres(resultados, "Carpeta de resultados")
    resultados_path = Path(resultados)
    if resultados_path.exists() and not resultados_path.is_dir():
        raise ValueError(
            f"La carpeta de resultados existe y no es carpeta: {resultados}")
    sel.resultados, sel.resultados_path = resultados, resultados_path
    return sel


def construir_argumentos(sel: Seleccion, python: str | None = None,
                         extra: list[str] | None = None) -> list[str]:
    """Argumentos estructurados para validar_r78.py (lista, sin shell).

    Cada ruta viaja como UN solo elemento aunque lleve espacios, acentos o
    paréntesis: así desaparecen ambos errores reportados.
    """
    args = [python or sys.executable, str(AQUI / "validar_r78.py"),
            "--audios", str(sel.fuente_path),
            "--modalidad", sel.modalidad,
            "--salida", str(sel.resultados_path)]
    if sel.excel_path is not None and sel.modalidad in ("A", "ABC"):
        args += ["--excel", str(sel.excel_path)]
    return args + list(extra or [])


def _diagnostico(sel: Seleccion | None, fases: dict, error: str | None) -> Path:
    destino = (sel.resultados_path if sel and sel.resultados_path
               else AQUI / "evidencia_r78")
    try:
        destino.mkdir(parents=True, exist_ok=True)
        ruta = destino / "DIAGNOSTICO_LANZADOR_R78.json"
        ruta.write_text(json.dumps({
            "schema": "mrs-r78-diagnostico-lanzador-1",
            "seleccion": None if sel is None else {
                "fuente": sel.fuente, "excel": sel.excel or None,
                "modalidad": sel.modalidad, "resultados": sel.resultados},
            "fases": fases, "error": error,
            "nota": "Registro local de diagnóstico; no compartir rutas ni "
                    "datos de clientes.",
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        return ruta
    except OSError:
        return destino / "DIAGNOSTICO_LANZADOR_R78.json"


def _correr(args: list[str], runner=None) -> int:
    """Ejecuta con lista estructurada y salida visible en vivo."""
    if runner is not None:
        return runner(args)
    proceso = subprocess.Popen(args, shell=False, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True,
                               encoding="utf-8", errors="replace")
    assert proceso.stdout is not None
    for linea in proceso.stdout:
        print(linea, end="", flush=True)
    return proceso.wait()


def ejecutar(sel: Seleccion, runner=None, extra: list[str] | None = None,
             preflight: bool = True) -> int:
    """Preflight y procesamiento como fases diferenciadas.

    Solo anuncia la evidencia si el procesamiento termina con código 0 y
    el archivo existe con estado no detenido. Devuelve el código real.
    """
    fases: dict = {}
    if preflight:
        print("Fase 1/2: preflight (entorno validado, modelos e inferencia)…",
              flush=True)
        codigo = _correr([sys.executable, str(AQUI / "validar_r78.py"),
                          "--preflight"], runner)
        fases["preflight"] = {"codigo_salida": codigo,
                              "exitoso": codigo == 0}
        if codigo != 0:
            error = (f"Preflight no exitoso (código {codigo}): estado "
                     "DEGRADADO, no COMPLETO; no se procesó ningún audio. Ejecuta "
                     "REPARAR_PREFLIGHT_R78.cmd.")
            print(f"\nERROR: {error}", flush=True)
            print(f"Diagnóstico: {_diagnostico(sel, fases, error)}",
                  flush=True)
            return codigo
        print("Preflight exitoso: estado COMPLETO.", flush=True)

    print("Fase 2/2: procesamiento del piloto…", flush=True)
    inicio = time.time()
    codigo = _correr(construir_argumentos(sel, extra=extra), runner)
    fases["procesamiento"] = {"codigo_salida": codigo,
                              "exitoso": codigo == 0,
                              "segundos": round(time.time() - inicio, 1)}
    evidencia = sel.resultados_path / "EVIDENCIA_VALIDACION_R78.json"
    if codigo != 0:
        error = (f"El procesamiento terminó con error (código {codigo}); "
                 "revisa el motivo exacto arriba. No se generó evidencia "
                 "válida de esta corrida.")
        print(f"\nERROR: {error}", flush=True)
        print(f"Diagnóstico: {_diagnostico(sel, fases, error)}", flush=True)
        return codigo
    estado = None
    if evidencia.is_file():
        try:
            estado = json.loads(evidencia.read_text(
                encoding="utf-8")).get("estado")
        except (OSError, ValueError):
            estado = None
    if not evidencia.is_file() or estado != "PROCESAMIENTO_REAL_VERIFICADO":
        error = ("El procesamiento salió con código 0 pero no hay evidencia "
                 f"válida en {evidencia} (estado={estado!r}); no se "
                 "declara éxito.")
        print(f"\nERROR: {error}", flush=True)
        print(f"Diagnóstico: {_diagnostico(sel, fases, error)}", flush=True)
        return 4
    _diagnostico(sel, fases, None)
    print(f"\nProcesamiento exitoso. Evidencia: {evidencia}", flush=True)
    print("Si se interrumpe otra corrida, vuelve a ejecutar: reanuda "
          "desde checkpoint.", flush=True)
    return 0


# ---------------------------------------------------------------- consola

def seleccionar_consola(entrada=input, salida=print) -> Seleccion | None:
    salida("Selector de consola (interfaz gráfica no disponible).")
    salida("Puedes pegar rutas con o sin comillas; los espacios y acentos "
           "se conservan.")
    while True:
        fuente = entrada("Audio, carpeta de audios o ZIP: ")
        excel = entrada("Excel opcional (Enter = sin Excel): ")
        modalidad = entrada("Modalidad A, B, C o ABC [ABC]: ") or "ABC"
        resultados = entrada(
            "Carpeta de resultados [evidencia_r78]: ") or "evidencia_r78"
        sel = Seleccion(fuente=fuente, excel=excel, modalidad=modalidad,
                        resultados=resultados)
        try:
            return validar_seleccion(sel)
        except ValueError as exc:
            salida(f"ERROR: {exc}")
            if (entrada("¿Corregir la selección? [S/n]: ").strip().lower()
                    in ("n", "no")):
                return None


# ------------------------------------------------------------------ gráfico

def seleccionar_grafico() -> Seleccion | None:
    """Selector Tkinter estándar; None si la usuaria cancela.

    Lanza RuntimeError si Tk no está disponible para caer a consola.
    """
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, ttk
    except Exception as exc:  # sin Tk en este Python
        raise RuntimeError(f"Tkinter no disponible: {exc}") from exc

    resultado: dict = {}
    try:
        raiz = tk.Tk()
    except Exception as exc:  # sin pantalla / sesión gráfica
        raise RuntimeError(f"Sin interfaz gráfica: {exc}") from exc
    raiz.title("MRS Speech Analytics — Validación r78")
    raiz.minsize(640, 340)

    fuente = tk.StringVar()
    excel = tk.StringVar()
    modalidad = tk.StringVar(value="ABC")
    resultados = tk.StringVar(value="evidencia_r78")
    marco = ttk.Frame(raiz, padding=12)
    marco.pack(fill="both", expand=True)
    marco.columnconfigure(1, weight=1)

    def fila(f, etiqueta, var, botones):
        ttk.Label(marco, text=etiqueta).grid(row=f, column=0, sticky="w",
                                             pady=4)
        ttk.Entry(marco, textvariable=var).grid(row=f, column=1,
                                                sticky="ew", padx=6)
        caja = ttk.Frame(marco)
        caja.grid(row=f, column=2, sticky="e")
        for texto, accion in botones:
            ttk.Button(caja, text=texto, command=accion).pack(side="left")

    fila(0, "Audio / carpeta / ZIP:", fuente, [
        ("Audio…", lambda: fuente.set(filedialog.askopenfilename(
            title="Archivo de audio",
            filetypes=[("Audio", "*.wav *.mp3 *.m4a *.ogg *.flac *.opus "
                                 "*.wma"), ("Todos", "*.*")]) or fuente.get())),
        ("Carpeta…", lambda: fuente.set(filedialog.askdirectory(
            title="Carpeta de audios") or fuente.get())),
        ("ZIP…", lambda: fuente.set(filedialog.askopenfilename(
            title="Archivo ZIP de audios",
            filetypes=[("ZIP", "*.zip")]) or fuente.get())),
    ])
    fila(1, "Excel opcional:", excel, [
        ("Excel…", lambda: excel.set(filedialog.askopenfilename(
            title="Excel opcional",
            filetypes=[("Excel", "*.xlsx *.xlsm")]) or excel.get())),
        ("Sin Excel", lambda: excel.set("")),
    ])
    ttk.Label(marco, text="Modalidad:").grid(row=2, column=0, sticky="w",
                                             pady=4)
    caja_mod = ttk.Frame(marco)
    caja_mod.grid(row=2, column=1, sticky="w")
    for mod, texto in (("A", "A con Excel"), ("B", "B sin Excel"),
                       ("C", "C manual"), ("ABC", "ABC las tres")):
        ttk.Radiobutton(caja_mod, text=texto, variable=modalidad,
                        value=mod).pack(side="left", padx=4)
    fila(3, "Carpeta de resultados:", resultados, [
        ("Carpeta…", lambda: resultados.set(filedialog.askdirectory(
            title="Carpeta de resultados") or resultados.get())),
    ])
    ttk.Label(marco, text="Piloto único de 23 audios. Sin estado COMPLETO "
                          "no se procesa ningún audio.",
              wraplength=600).grid(row=4, column=0, columnspan=3,
                                   sticky="w", pady=8)

    def iniciar():
        sel = Seleccion(fuente=fuente.get(), excel=excel.get(),
                        modalidad=modalidad.get(),
                        resultados=resultados.get())
        try:
            resultado["sel"] = validar_seleccion(sel)
        except ValueError as exc:
            messagebox.showerror("Selección no válida", str(exc))
            return
        raiz.destroy()

    botones = ttk.Frame(marco)
    botones.grid(row=5, column=0, columnspan=3, sticky="e", pady=8)
    ttk.Button(botones, text="Cancelar",
               command=raiz.destroy).pack(side="left", padx=4)
    ttk.Button(botones, text="Iniciar piloto",
               command=iniciar).pack(side="left")
    raiz.mainloop()
    return resultado.get("sel")


def main(argv: list[str] | None = None, selector=None, runner=None) -> int:
    from identificacion_paquete import anunciar
    anunciar()
    argv = list(sys.argv[1:] if argv is None else argv)
    # Mismo entorno validado que REPARAR, revalidado en cada arranque; si
    # el bootstrap no es ese entorno, se reejecuta ahí una sola vez con
    # argumentos estructurados (os.execv, sin shell).
    asegurar_entorno(Path(__file__), argv)
    print("MRS Speech Analytics — Validación portable r78 (sin instalador)")
    print("No modifica la instalación actual. Piloto único: 23 audios.")
    if selector is not None:
        sel = selector()
    else:
        try:
            sel = seleccionar_grafico()
        except RuntimeError as exc:
            print(f"{exc}. Se usa el selector de consola.")
            sel = seleccionar_consola()
    if sel is None:
        print("Cancelado por la usuaria; no se procesó ningún audio.")
        return 130
    try:
        sel = validar_seleccion(sel)
    except ValueError as exc:
        print(f"ERROR: {exc}")
        print(f"Diagnóstico: {_diagnostico(sel, {}, str(exc))}")
        return 2
    return ejecutar(sel, runner=runner)


if __name__ == "__main__":
    sys.exit(main())
