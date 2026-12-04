#!/usr/bin/env python3
"""Traduce archivos de audio o video a texto en el idioma que elijas.

Ejemplo:
    python traducir_audio.py entrevista.mp3 --a es
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

# Límite por petición del traductor (Google admite 5000 caracteres).
MAX_CARACTERES = 4500

# Códigos que Whisper y el traductor escriben distinto.
CODIGOS_TRADUCTOR = {"zh": "zh-CN", "he": "iw", "jw": "jv"}

# Valor de --a para dejar el texto en el idioma del audio.
SIN_TRADUCIR = "original"

# Una pausa así de larga (en segundos) empieza un párrafo nuevo en el .txt.
PAUSA_PARRAFO = 2.0
# Un párrafo que ya pasó de este tamaño se corta al terminar la frase.
LARGO_PARRAFO = 700

Progreso = Callable[[float], None]


@dataclass
class Segmento:
    inicio: float
    fin: float
    texto: str


def marca_srt(segundos: float) -> str:
    """Convierte segundos al formato de tiempo de los subtítulos: 00:01:02,345."""
    milisegundos = max(0, round(segundos * 1000))
    horas, resto = divmod(milisegundos, 3_600_000)
    minutos, resto = divmod(resto, 60_000)
    segs, milis = divmod(resto, 1000)
    return f"{horas:02d}:{minutos:02d}:{segs:02d},{milis:03d}"


def a_srt(segmentos: list[Segmento]) -> str:
    bloques = [
        f"{n}\n{marca_srt(s.inicio)} --> {marca_srt(s.fin)}\n{s.texto}\n"
        for n, s in enumerate(segmentos, start=1)
    ]
    return "\n".join(bloques)


def a_txt(segmentos: list[Segmento]) -> str:
    """Une los segmentos en párrafos fáciles de leer."""
    parrafos: list[str] = []
    actual: list[str] = []
    largo = 0
    anterior: Segmento | None = None
    for segmento in segmentos:
        if anterior is not None and actual:
            hubo_pausa = segmento.inicio - anterior.fin >= PAUSA_PARRAFO
            frase_cerrada = anterior.texto.endswith((".", "?", "!", "…"))
            if hubo_pausa or (largo >= LARGO_PARRAFO and frase_cerrada):
                parrafos.append(" ".join(actual))
                actual, largo = [], 0
        actual.append(segmento.texto)
        largo += len(segmento.texto) + 1
        anterior = segmento
    if actual:
        parrafos.append(" ".join(actual))
    return "\n\n".join(parrafos) + "\n"


def agrupar(textos: list[str], limite: int = MAX_CARACTERES) -> list[list[str]]:
    """Agrupa los textos en lotes que caben en una sola petición al traductor."""
    lotes: list[list[str]] = []
    actual: list[str] = []
    tamano = 0
    for texto in textos:
        extra = len(texto) + 1  # +1 por el salto de línea que los separa
        if actual and tamano + extra > limite:
            lotes.append(actual)
            actual, tamano = [], 0
        actual.append(texto)
        tamano += extra
    if actual:
        lotes.append(actual)
    return lotes


def traducir_textos(textos: list[str], origen: str, destino: str, traductor=None) -> list[str]:
    """Traduce una lista de textos conservando el orden y la cantidad."""
    if traductor is None:
        from deep_translator import GoogleTranslator

        traductor = GoogleTranslator(
            source=CODIGOS_TRADUCTOR.get(origen, origen),
            target=CODIGOS_TRADUCTOR.get(destino, destino),
        )

    resultado: list[str] = []
    for lote in agrupar(textos):
        # Se envía el lote junto: menos peticiones y mejor contexto.
        lineas = (traductor.translate("\n".join(lote)) or "").split("\n")
        if len(lineas) != len(lote):
            # El traductor unió o partió líneas: se repite una por una.
            lineas = [traductor.translate(texto) or texto for texto in lote]
        resultado.extend(linea.strip() for linea in lineas)
    return resultado


def whisper_traduce(nombre_modelo: str) -> bool:
    """Los modelos 'turbo' solo transcriben: no saben traducir al inglés."""
    return "turbo" not in nombre_modelo.lower()


def transcribir(
    modelo,
    archivo: Path,
    origen: str | None,
    destino: str,
    con_whisper: bool = True,
    progreso: Progreso | None = None,
) -> tuple[list[Segmento], str]:
    """Devuelve los segmentos y el idioma en el que quedaron escritos."""
    # Whisper sabe traducir directamente al inglés, sin internet.
    tarea = "translate" if destino == "en" and con_whisper else "transcribe"
    partes, info = modelo.transcribe(
        str(archivo),
        language=origen,
        task=tarea,
        vad_filter=True,  # salta los silencios, donde el modelo suele inventar texto
        condition_on_previous_text=False,  # evita que se quede repitiendo una frase
    )
    print(f"  Idioma detectado: {info.language} ({info.language_probability:.0%})")

    segmentos = []
    for parte in partes:
        texto = parte.text.strip()
        if texto:
            segmentos.append(Segmento(parte.start, parte.end, texto))
            print(f"  [{marca_srt(parte.start)}] {texto}")
        if progreso and info.duration:
            progreso(min(1.0, parte.end / info.duration))

    idioma = "en" if tarea == "translate" else info.language
    return segmentos, idioma


def procesar(modelo, archivo: Path, args, progreso: Progreso | None = None) -> list[Path]:
    """Transcribe y traduce un archivo; devuelve los archivos guardados."""
    print(f"\n{archivo.name}")
    segmentos, idioma = transcribir(
        modelo, archivo, args.de, args.a, whisper_traduce(args.modelo), progreso
    )
    if not segmentos:
        print("  No se detectó voz en el archivo.")
        return []

    if args.a not in (SIN_TRADUCIR, idioma):
        print(f"  Traduciendo {idioma} -> {args.a}...")
        try:
            traducidos = traducir_textos([s.texto for s in segmentos], idioma, args.a)
        except Exception as error:  # sin internet, traductor caído o idioma no admitido
            print(f"  No se pudo traducir ({type(error).__name__}). Se guarda el texto original en '{idioma}'.", file=sys.stderr)
        else:
            segmentos = [Segmento(s.inicio, s.fin, t) for s, t in zip(segmentos, traducidos)]
            idioma = args.a

    carpeta = args.salida or archivo.parent
    carpeta.mkdir(parents=True, exist_ok=True)
    base = carpeta / f"{archivo.stem}.{idioma}"
    formatos = ["txt", "srt"] if args.formato == "ambos" else [args.formato]
    guardados = []
    for formato in formatos:
        destino = base.with_name(f"{base.name}.{formato}")
        contenido = a_srt(segmentos) if formato == "srt" else a_txt(segmentos)
        destino.write_text(contenido, encoding="utf-8")
        print(f"  Guardado: {destino}")
        guardados.append(destino)
    return guardados


def falta_gpu(error: Exception) -> bool:
    """Indica si el error se debe a que faltan las librerías de la GPU."""
    mensaje = str(error).lower()
    return any(pista in mensaje for pista in ("cublas", "cudnn", "cuda"))


def preparar_gpu_windows() -> None:
    """En Windows, deja a la vista las librerías de NVIDIA instaladas con pip."""
    if sys.platform != "win32":
        return
    import os
    import site

    carpetas = site.getsitepackages() + [site.getusersitepackages()]
    for carpeta in carpetas:
        for bin_nvidia in Path(carpeta).glob("nvidia/*/bin"):
            os.add_dll_directory(str(bin_nvidia))
            os.environ["PATH"] = f"{bin_nvidia}{os.pathsep}{os.environ.get('PATH', '')}"


def hay_gpu() -> bool:
    """Indica si hay una tarjeta NVIDIA que el programa pueda intentar usar."""
    try:
        import ctranslate2

        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def leer_argumentos(argv: list[str] | None = None):
    parser = argparse.ArgumentParser(
        description="Traduce archivos de audio o video a texto en el idioma que elijas."
    )
    parser.add_argument("archivos", nargs="+", type=Path, help="audios o videos (mp3, wav, m4a, mp4...)")
    parser.add_argument("--a", default="es", metavar="IDIOMA", help=f"idioma de salida, p. ej. es, en, fr; '{SIN_TRADUCIR}' para no traducir (por defecto: es)")
    parser.add_argument("--de", default=None, metavar="IDIOMA", help="idioma del audio; indicarlo mejora el resultado (por defecto: se detecta solo)")
    parser.add_argument("--modelo", default="small", help="tiny, base, small, medium, large-v3 o large-v3-turbo; más grande = mejor y más lento (por defecto: small)")
    parser.add_argument("--formato", choices=["txt", "srt", "ambos"], default="ambos", help="texto plano, subtítulos o ambos (por defecto: ambos)")
    parser.add_argument("--salida", type=Path, default=None, metavar="CARPETA", help="carpeta donde guardar (por defecto: junto al audio)")
    parser.add_argument("--dispositivo", default="auto", choices=["auto", "cpu", "cuda"], help="cpu o cuda (GPU NVIDIA); por defecto se elige solo")
    return parser.parse_args(argv)


def ejecutar(args, progreso: Progreso | None = None) -> list[Path]:
    """Carga el modelo y procesa todos los archivos; devuelve los archivos guardados."""
    args.a = args.a.lower()
    preparar_gpu_windows()
    from faster_whisper import WhisperModel

    print(f"Cargando el modelo '{args.modelo}' (la primera vez se descarga)...")
    modelo = WhisperModel(args.modelo, device=args.dispositivo, compute_type="auto")

    guardados: list[Path] = []
    for archivo in args.archivos:
        try:
            guardados += procesar(modelo, archivo, args, progreso)
        except RuntimeError as error:
            if args.dispositivo != "auto" or not falta_gpu(error):
                raise
            # Hay tarjeta NVIDIA pero faltan sus librerías (cuBLAS/cuDNN): se usa el procesador.
            print("  La GPU no está lista (faltan librerías de NVIDIA). Se usa el procesador (CPU).", file=sys.stderr)
            args.dispositivo = "cpu"
            modelo = WhisperModel(args.modelo, device="cpu", compute_type="auto")
            guardados += procesar(modelo, archivo, args, progreso)
    return guardados


def main(argv: list[str] | None = None) -> int:
    args = leer_argumentos(argv)

    faltantes = [a for a in args.archivos if not a.is_file()]
    if faltantes:
        for archivo in faltantes:
            print(f"No existe el archivo: {archivo}", file=sys.stderr)
        return 1

    ejecutar(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
