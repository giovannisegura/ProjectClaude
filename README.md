# Traductor de audio a texto

Convierte archivos de audio o video en texto traducido al idioma que elijas.
Detecta solo el idioma del audio y guarda el resultado como texto plano (`.txt`)
y como subtítulos (`.srt`).

## Instalación

Necesitas Python 3.9 o más reciente.

```bash
pip install -r requirements.txt
```

## Uso con ventana (lo más fácil)

En Windows, haz doble clic en **`Abrir traductor.bat`** (la primera vez instala solo
lo que falte). En la ventana:

1. Pulsa **Elegir audio o video…** y selecciona tu archivo.
2. Elige en qué idioma está el audio y en qué idioma quieres el texto. Puedes dejar
   que detecte el idioma solo, o pedir el mismo idioma para no traducir.
3. Elige la calidad: de **Rápida** a **Máxima**.
4. Pulsa **Transcribir**. Verás el avance y, al terminar, el texto en la ventana;
   el `.txt` y el `.srt` se guardan junto al audio.

Tiene modo claro y modo oscuro. En Mac o Linux se abre con `python interfaz.py`.

## Uso desde la terminal

```bash
python traducir_audio.py entrevista.mp3 --a es
```

Esto crea `entrevista.es.txt` y `entrevista.es.srt` junto al audio.

Más ejemplos:

```bash
python traducir_audio.py clase.mp4 --a en --formato srt
```

```bash
python traducir_audio.py audio1.wav audio2.m4a --a fr --modelo medium --salida traducciones
```

| Opción | Qué hace | Por defecto |
| --- | --- | --- |
| `--a` | Idioma de salida (`es`, `en`, `fr`, `pt`, `de`...); `original` para no traducir | `es` |
| `--de` | Idioma del audio; indicarlo mejora el resultado | se detecta solo |
| `--modelo` | `tiny`, `base`, `small`, `medium`, `large-v3`, `large-v3-turbo` (más grande = mejor y más lento) | `small` |
| `--formato` | `txt`, `srt` o `ambos` | `ambos` |
| `--salida` | Carpeta donde guardar | junto al audio |
| `--dispositivo` | `cpu` o `cuda` (GPU NVIDIA) | se elige solo |

## Usar la tarjeta gráfica (opcional)

Con una tarjeta NVIDIA va mucho más rápido. Instala sus librerías una sola vez:

```bash
pip install nvidia-cublas-cu12 nvidia-cudnn-cu12
```

Si no están instaladas, el programa usa el procesador automáticamente.

## Cómo funciona

1. [faster-whisper](https://github.com/SYSTRAN/faster-whisper) escucha el audio en tu
   computadora y lo pasa a texto. El modelo se descarga la primera vez que lo usas.
2. Si pides inglés (`--a en`), el mismo modelo traduce, sin usar internet
   (salvo con `large-v3-turbo`, que solo transcribe).
3. Para cualquier otro idioma, el texto (no el audio) se envía a Google Translate
   mediante [deep-translator](https://github.com/nidhaloff/deep-translator), así que
   ese paso necesita internet.
4. Si el audio ya está en el idioma pedido, solo se transcribe.
5. Si la traducción falla (sin internet o Google rechaza la petición), se guarda
   el texto en el idioma original para no perder el trabajo.

## Pruebas

```bash
pip install pytest
```

```bash
pytest
```
