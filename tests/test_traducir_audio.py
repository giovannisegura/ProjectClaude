import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import traducir_audio
from traducir_audio import Segmento, a_srt, a_txt, agrupar, marca_srt, traducir_textos


class TraductorFalso:
    """Imita al traductor: pone el texto en mayúsculas."""

    def __init__(self, une_lineas=False):
        self.une_lineas = une_lineas
        self.llamadas = []

    def translate(self, texto):
        self.llamadas.append(texto)
        if self.une_lineas and "\n" in texto:
            return texto.replace("\n", " ").upper()
        return texto.upper()


def test_marca_srt():
    assert marca_srt(0) == "00:00:00,000"
    assert marca_srt(62.345) == "00:01:02,345"
    assert marca_srt(3661.9996) == "01:01:02,000"


def test_a_srt_y_a_txt():
    segmentos = [Segmento(0, 1.5, "Hola"), Segmento(1.5, 3, "Adiós")]
    assert a_srt(segmentos) == (
        "1\n00:00:00,000 --> 00:00:01,500\nHola\n\n"
        "2\n00:00:01,500 --> 00:00:03,000\nAdiós\n"
    )
    assert a_txt(segmentos) == "Hola\nAdiós\n"


def test_agrupar_respeta_el_limite():
    lotes = agrupar(["aaaa", "bbbb", "cccc"], limite=10)
    assert lotes == [["aaaa", "bbbb"], ["cccc"]]
    assert agrupar([]) == []


def test_traducir_en_un_solo_lote():
    traductor = TraductorFalso()
    assert traducir_textos(["hola", "mundo"], "es", "en", traductor) == ["HOLA", "MUNDO"]
    assert traductor.llamadas == ["hola\nmundo"]


def test_traducir_uno_por_uno_si_se_pierden_lineas():
    traductor = TraductorFalso(une_lineas=True)
    assert traducir_textos(["hola", "mundo"], "es", "en", traductor) == ["HOLA", "MUNDO"]
    assert traductor.llamadas == ["hola\nmundo", "hola", "mundo"]


class ModeloFalso:
    def transcribe(self, archivo, **opciones):
        partes = [SimpleNamespace(start=0.0, end=1.0, text=" hello ")]
        return partes, SimpleNamespace(language="en", language_probability=0.99)


def argumentos(carpeta):
    return SimpleNamespace(de=None, a="es", salida=carpeta, formato="txt")


def test_procesar_guarda_la_traduccion(tmp_path, monkeypatch):
    monkeypatch.setattr(traducir_audio, "traducir_textos", lambda textos, o, d: ["hola"])
    traducir_audio.procesar(ModeloFalso(), Path("audio.mp3"), argumentos(tmp_path))
    assert (tmp_path / "audio.es.txt").read_text(encoding="utf-8") == "hola\n"


def test_procesar_guarda_el_original_si_falla_la_traduccion(tmp_path, monkeypatch):
    def falla(textos, origen, destino):
        raise ConnectionError("sin internet")

    monkeypatch.setattr(traducir_audio, "traducir_textos", falla)
    traducir_audio.procesar(ModeloFalso(), Path("audio.mp3"), argumentos(tmp_path))
    assert (tmp_path / "audio.en.txt").read_text(encoding="utf-8") == "hello\n"
    assert not (tmp_path / "audio.es.txt").exists()


def test_falta_gpu_reconoce_el_error_de_librerias():
    assert traducir_audio.falta_gpu(RuntimeError("Library cublas64_12.dll is not found or cannot be loaded"))
    assert not traducir_audio.falta_gpu(RuntimeError("otro problema"))
