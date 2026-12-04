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
    assert a_txt(segmentos) == "Hola Adiós\n"


def test_a_txt_separa_parrafos_en_las_pausas():
    segmentos = [Segmento(0, 1, "Uno."), Segmento(1, 2, "Dos."), Segmento(5, 6, "Tres.")]
    assert a_txt(segmentos) == "Uno. Dos.\n\nTres.\n"


def test_a_txt_corta_parrafos_muy_largos_al_terminar_la_frase():
    frase = "x" * 400 + "."
    segmentos = [Segmento(n, n + 1, frase) for n in range(3)]
    assert a_txt(segmentos) == f"{frase} {frase}\n\n{frase}\n"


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
        self.opciones = opciones
        partes = [SimpleNamespace(start=0.0, end=1.0, text=" hello ")]
        return partes, SimpleNamespace(language="en", language_probability=0.99, duration=2.0)


def argumentos(carpeta, a="es", modelo="small"):
    return SimpleNamespace(de=None, a=a, salida=carpeta, formato="txt", modelo=modelo)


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


def no_debe_traducir(textos, origen, destino):
    raise AssertionError("no debía llamar al traductor")


def test_procesar_sin_traducir_deja_el_idioma_original(tmp_path, monkeypatch):
    monkeypatch.setattr(traducir_audio, "traducir_textos", no_debe_traducir)
    traducir_audio.procesar(ModeloFalso(), Path("audio.mp3"), argumentos(tmp_path, a="original"))
    assert (tmp_path / "audio.en.txt").read_text(encoding="utf-8") == "hello\n"


def test_al_ingles_traduce_el_propio_modelo(tmp_path, monkeypatch):
    monkeypatch.setattr(traducir_audio, "traducir_textos", no_debe_traducir)
    modelo = ModeloFalso()
    traducir_audio.procesar(modelo, Path("audio.mp3"), argumentos(tmp_path, a="en"))
    assert modelo.opciones["task"] == "translate"


def test_el_modelo_turbo_no_traduce_solo_transcribe(tmp_path, monkeypatch):
    monkeypatch.setattr(traducir_audio, "traducir_textos", lambda textos, o, d: ["hola"])
    modelo = ModeloFalso()
    traducir_audio.procesar(modelo, Path("audio.mp3"), argumentos(tmp_path, modelo="large-v3-turbo"))
    assert modelo.opciones["task"] == "transcribe"


def test_procesar_informa_el_progreso(tmp_path, monkeypatch):
    monkeypatch.setattr(traducir_audio, "traducir_textos", lambda textos, o, d: ["hola"])
    avances = []
    traducir_audio.procesar(ModeloFalso(), Path("audio.mp3"), argumentos(tmp_path), avances.append)
    assert avances == [0.5]
