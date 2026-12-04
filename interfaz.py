#!/usr/bin/env python3
"""Ventana sencilla para traducir un audio a texto: eliges el archivo y listo."""

from __future__ import annotations

import contextlib
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk
from tkinter.scrolledtext import ScrolledText

import traducir_audio

IDIOMAS = {
    "Español": "es",
    "Inglés": "en",
    "Francés": "fr",
    "Portugués": "pt",
    "Alemán": "de",
    "Italiano": "it",
}
MODELOS = {
    "Rápido": "base",
    "Normal": "small",
    "Preciso (lento)": "medium",
    "Máxima calidad (muy lento)": "large-v3",
}
TIPOS_DE_ARCHIVO = [
    ("Audio y video", "*.mp3 *.m4a *.wav *.ogg *.opus *.flac *.aac *.wma *.mp4 *.mkv *.mov *.avi *.webm"),
    ("Todos los archivos", "*.*"),
]


class Salida:
    """Recibe lo que el traductor escribe y lo pasa a la ventana."""

    def __init__(self, cola: queue.Queue):
        self.cola = cola

    def write(self, texto: str) -> int:
        # Las barras de progreso de la descarga se reescriben con \r: se omiten.
        if texto and "\r" not in texto:
            self.cola.put(("texto", texto))
        return len(texto)

    def flush(self) -> None:
        pass


class Ventana:
    def __init__(self, raiz: tk.Tk):
        self.raiz = raiz
        self.cola: queue.Queue = queue.Queue()
        self.archivo: Path | None = None
        self.carpeta: Path | None = None

        raiz.title("Traductor de audio a texto")
        raiz.geometry("760x560")
        raiz.minsize(560, 400)

        arriba = ttk.Frame(raiz, padding=12)
        arriba.pack(fill="x")
        arriba.columnconfigure(1, weight=1)

        self.boton_elegir = ttk.Button(arriba, text="Elegir audio…", command=self.elegir)
        self.boton_elegir.grid(row=0, column=0, sticky="w")
        self.nombre = ttk.Label(arriba, text="Ningún archivo elegido")
        self.nombre.grid(row=0, column=1, columnspan=3, sticky="w", padx=10)

        ttk.Label(arriba, text="Traducir a:").grid(row=1, column=0, sticky="w", pady=(10, 0))
        self.idioma = ttk.Combobox(arriba, values=list(IDIOMAS), state="readonly", width=14)
        self.idioma.set("Español")
        self.idioma.grid(row=1, column=1, sticky="w", padx=10, pady=(10, 0))

        ttk.Label(arriba, text="Calidad:").grid(row=1, column=2, sticky="e", pady=(10, 0))
        self.modelo = ttk.Combobox(arriba, values=list(MODELOS), state="readonly", width=26)
        self.modelo.set("Normal")
        self.modelo.grid(row=1, column=3, sticky="e", padx=(10, 0), pady=(10, 0))

        botones = ttk.Frame(raiz, padding=(12, 0))
        botones.pack(fill="x")
        self.boton_iniciar = ttk.Button(botones, text="Transcribir", command=self.iniciar, state="disabled")
        self.boton_iniciar.pack(side="left")
        self.boton_carpeta = ttk.Button(botones, text="Abrir carpeta", command=self.abrir_carpeta, state="disabled")
        self.boton_carpeta.pack(side="left", padx=10)
        self.boton_copiar = ttk.Button(botones, text="Copiar texto", command=self.copiar, state="disabled")
        self.boton_copiar.pack(side="left")
        self.estado = ttk.Label(botones, text="")
        self.estado.pack(side="right")

        self.texto = ScrolledText(raiz, wrap="word", font=("Segoe UI", 11), padx=8, pady=8)
        self.texto.pack(fill="both", expand=True, padx=12, pady=12)
        self.escribir("Elige un audio o video y pulsa «Transcribir».\n")

        raiz.after(100, self.revisar_cola)

    def escribir(self, texto: str, limpiar: bool = False) -> None:
        self.texto.configure(state="normal")
        if limpiar:
            self.texto.delete("1.0", "end")
        self.texto.insert("end", texto)
        self.texto.see("1.0" if limpiar else "end")
        self.texto.configure(state="disabled")

    def elegir(self) -> None:
        ruta = filedialog.askopenfilename(title="Elegir audio o video", filetypes=TIPOS_DE_ARCHIVO)
        if ruta:
            self.archivo = Path(ruta)
            self.nombre.configure(text=self.archivo.name)
            self.boton_iniciar.configure(state="normal")

    def iniciar(self) -> None:
        if self.archivo is None:
            return
        for boton in (self.boton_iniciar, self.boton_elegir, self.boton_carpeta, self.boton_copiar):
            boton.configure(state="disabled")
        self.estado.configure(text="Trabajando… puede tardar varios minutos")
        self.escribir("", limpiar=True)
        args = traducir_audio.leer_argumentos(
            [str(self.archivo), "--a", IDIOMAS[self.idioma.get()], "--modelo", MODELOS[self.modelo.get()]]
        )
        threading.Thread(target=self.trabajar, args=(args,), daemon=True).start()

    def trabajar(self, args) -> None:
        """Corre en segundo plano para que la ventana no se congele."""
        salida = Salida(self.cola)
        try:
            with contextlib.redirect_stdout(salida), contextlib.redirect_stderr(salida):
                guardados = traducir_audio.ejecutar(args)
            self.cola.put(("fin", guardados))
        except Exception as error:
            self.cola.put(("error", f"{type(error).__name__}: {error}"))

    def revisar_cola(self) -> None:
        try:
            while True:
                tipo, dato = self.cola.get_nowait()
                if tipo == "texto":
                    self.escribir(dato)
                elif tipo == "fin":
                    self.terminar(dato)
                else:
                    self.escribir(f"\nOcurrió un error:\n{dato}\n")
                    self.estado.configure(text="Error")
                    self.reactivar()
        except queue.Empty:
            pass
        self.raiz.after(100, self.revisar_cola)

    def terminar(self, guardados: list[Path]) -> None:
        self.reactivar()
        archivo_txt = next((g for g in guardados if g.suffix == ".txt"), None)
        if archivo_txt is None:
            self.estado.configure(text="No se detectó voz")
            return
        self.carpeta = archivo_txt.parent
        self.escribir(archivo_txt.read_text(encoding="utf-8"), limpiar=True)
        self.estado.configure(text=f"Listo. Guardado como {archivo_txt.name}")
        self.boton_carpeta.configure(state="normal")
        self.boton_copiar.configure(state="normal")

    def reactivar(self) -> None:
        self.boton_iniciar.configure(state="normal")
        self.boton_elegir.configure(state="normal")

    def abrir_carpeta(self) -> None:
        if self.carpeta is None:
            return
        if sys.platform == "win32":
            os.startfile(self.carpeta)
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(self.carpeta)])

    def copiar(self) -> None:
        self.raiz.clipboard_clear()
        self.raiz.clipboard_append(self.texto.get("1.0", "end-1c"))
        self.estado.configure(text="Texto copiado")


def main() -> None:
    raiz = tk.Tk()
    Ventana(raiz)
    raiz.mainloop()


if __name__ == "__main__":
    main()
