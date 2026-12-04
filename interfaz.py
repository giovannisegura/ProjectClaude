#!/usr/bin/env python3
"""Ventana para traducir un audio a texto: eliges el archivo, los idiomas y listo."""

from __future__ import annotations

import contextlib
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

import traducir_audio

DETECTAR = "Detectar automáticamente"
MISMO_IDIOMA = "Mismo idioma (sin traducir)"
IDIOMAS = {
    "Español": "es",
    "Inglés": "en",
    "Portugués": "pt",
    "Francés": "fr",
    "Italiano": "it",
    "Alemán": "de",
    "Catalán": "ca",
    "Neerlandés": "nl",
    "Sueco": "sv",
    "Polaco": "pl",
    "Ruso": "ru",
    "Ucraniano": "uk",
    "Griego": "el",
    "Turco": "tr",
    "Árabe": "ar",
    "Hebreo": "he",
    "Hindi": "hi",
    "Chino": "zh",
    "Japonés": "ja",
    "Coreano": "ko",
}
CALIDADES = {
    "Rápida": ("base", "Para salir del paso: rápida, con más errores."),
    "Normal": ("small", "Buen equilibrio entre rapidez y aciertos."),
    "Alta": ("medium", "Acierta más; tarda bastante sin tarjeta gráfica."),
    "Máxima": ("large-v3-turbo", "La mejor. Recomendada si tienes tarjeta gráfica NVIDIA."),
}
TIPOS_DE_ARCHIVO = [
    ("Audio y video", "*.mp3 *.m4a *.wav *.ogg *.opus *.flac *.aac *.wma *.mp4 *.mkv *.mov *.avi *.webm"),
    ("Todos los archivos", "*.*"),
]

# Colores como (modo claro, modo oscuro).
FONDO = ("#F1F3F8", "#0F1420")
TARJETA = ("#FFFFFF", "#1A2130")
BORDE = ("#E2E6EE", "#2A3345")
TEXTO = ("#141A26", "#EEF1F7")
TENUE = ("#667085", "#98A2B3")
ACENTO = ("#4F46E5", "#6366F1")
ACENTO_ENCIMA = ("#4338CA", "#4F46E5")
SUAVE = ("#EEF0FB", "#252E42")
SUAVE_ENCIMA = ("#E0E4F8", "#303B54")
CAMPO = ("#F6F7FB", "#131926")
APAGADO = ("#C4C9D6", "#3A4458")
ELEGIDO = ("#D9DCFC", "#4F46E5")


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
    def __init__(self, raiz: ctk.CTk):
        self.raiz = raiz
        self.cola: queue.Queue = queue.Queue()
        self.archivo: Path | None = None
        self.carpeta: Path | None = None
        self.trabajando = False
        self.barra_girando = False

        raiz.title("Traductor de audio a texto")
        raiz.geometry("860x760")
        raiz.minsize(700, 620)
        raiz.configure(fg_color=FONDO)

        self.titulo_f = ctk.CTkFont(size=24, weight="bold")
        self.seccion_f = ctk.CTkFont(size=13, weight="bold")
        self.normal_f = ctk.CTkFont(size=14)
        self.chica_f = ctk.CTkFont(size=12)
        self.boton_f = ctk.CTkFont(size=15, weight="bold")

        cuerpo = ctk.CTkFrame(raiz, fg_color="transparent")
        cuerpo.pack(fill="both", expand=True, padx=24, pady=20)

        self.armar_cabecera(cuerpo)
        self.armar_archivo(cuerpo)
        self.armar_idiomas(cuerpo)
        self.armar_calidad(cuerpo)
        self.armar_accion(cuerpo)
        self.armar_resultado(cuerpo)

        self.escribir("Elige un audio o video, revisa los idiomas y pulsa «Transcribir».\n")
        raiz.after(100, self.revisar_cola)

    # ---------- construcción ----------

    def tarjeta(self, padre, titulo: str) -> ctk.CTkFrame:
        marco = ctk.CTkFrame(padre, fg_color=TARJETA, corner_radius=14, border_width=1, border_color=BORDE)
        marco.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(marco, text=titulo.upper(), font=self.seccion_f, text_color=TENUE).pack(
            anchor="w", padx=18, pady=(12, 4)
        )
        dentro = ctk.CTkFrame(marco, fg_color="transparent")
        dentro.pack(fill="x", padx=18, pady=(0, 14))
        return dentro

    def boton_suave(self, padre, texto: str, accion, **extra) -> ctk.CTkButton:
        return ctk.CTkButton(
            padre, text=texto, command=accion, font=self.normal_f, height=36, corner_radius=10,
            fg_color=SUAVE, hover_color=SUAVE_ENCIMA, text_color=ACENTO, text_color_disabled=APAGADO, **extra,
        )

    def menu(self, padre, valores: list[str]) -> ctk.CTkOptionMenu:
        return ctk.CTkOptionMenu(
            padre, values=valores, font=self.normal_f, dropdown_font=self.normal_f, height=36, corner_radius=10,
            fg_color=CAMPO, button_color=SUAVE, button_hover_color=SUAVE_ENCIMA, text_color=TEXTO,
            dropdown_fg_color=TARJETA, dropdown_text_color=TEXTO, dropdown_hover_color=SUAVE, dynamic_resizing=False,
        )

    def armar_cabecera(self, padre) -> None:
        cabecera = ctk.CTkFrame(padre, fg_color="transparent")
        cabecera.pack(fill="x", pady=(0, 16))
        textos = ctk.CTkFrame(cabecera, fg_color="transparent")
        textos.pack(side="left")
        ctk.CTkLabel(textos, text="Traductor de audio a texto", font=self.titulo_f, text_color=TEXTO).pack(anchor="w")
        ctk.CTkLabel(
            textos, text="Convierte grabaciones en texto, en el idioma que elijas.",
            font=self.normal_f, text_color=TENUE,
        ).pack(anchor="w")
        self.interruptor = ctk.CTkSwitch(
            cabecera, text="Modo oscuro", font=self.normal_f, text_color=TEXTO,
            progress_color=ACENTO, command=self.cambiar_tema,
        )
        self.interruptor.pack(side="right")
        if ctk.get_appearance_mode() == "Dark":
            self.interruptor.select()

    def armar_archivo(self, padre) -> None:
        dentro = self.tarjeta(padre, "1 · Archivo")
        self.boton_elegir = self.boton_suave(dentro, "Elegir audio o video…", self.elegir, width=200)
        self.boton_elegir.pack(side="left")
        self.nombre = ctk.CTkLabel(dentro, text="Ningún archivo elegido", font=self.normal_f, text_color=TENUE, anchor="w")
        self.nombre.pack(side="left", padx=14, fill="x", expand=True)

    def armar_idiomas(self, padre) -> None:
        dentro = self.tarjeta(padre, "2 · Idiomas")
        dentro.columnconfigure((0, 2), weight=1, uniform="idiomas")
        ctk.CTkLabel(dentro, text="El audio está en", font=self.chica_f, text_color=TENUE).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(dentro, text="Quiero el texto en", font=self.chica_f, text_color=TENUE).grid(row=0, column=2, sticky="w")
        self.origen = self.menu(dentro, [DETECTAR, *IDIOMAS])
        self.origen.grid(row=1, column=0, sticky="ew")
        ctk.CTkLabel(dentro, text="→", font=self.titulo_f, text_color=ACENTO).grid(row=1, column=1, padx=14)
        self.destino = self.menu(dentro, [MISMO_IDIOMA, *IDIOMAS])
        self.destino.set("Español")
        self.destino.grid(row=1, column=2, sticky="ew")
        ctk.CTkLabel(
            dentro, text="Si sabes en qué idioma está el audio, elígelo: la transcripción sale mejor.",
            font=self.chica_f, text_color=TENUE,
        ).grid(row=2, column=0, columnspan=3, sticky="w", pady=(8, 0))

    def armar_calidad(self, padre) -> None:
        dentro = self.tarjeta(padre, "3 · Calidad")
        self.calidad = ctk.CTkSegmentedButton(
            dentro, values=list(CALIDADES), font=self.normal_f, height=36, corner_radius=10,
            fg_color=CAMPO, unselected_color=CAMPO, unselected_hover_color=SUAVE,
            selected_color=ELEGIDO, selected_hover_color=ELEGIDO,
            text_color=TEXTO, command=self.explicar_calidad,
        )
        self.calidad.pack(fill="x")
        self.nota_calidad = ctk.CTkLabel(dentro, text="", font=self.chica_f, text_color=TENUE, anchor="w")
        self.nota_calidad.pack(fill="x", pady=(8, 0))
        inicial = "Máxima" if traducir_audio.hay_gpu() else "Normal"
        self.calidad.set(inicial)
        self.explicar_calidad(inicial)

    def armar_accion(self, padre) -> None:
        fila = ctk.CTkFrame(padre, fg_color="transparent")
        fila.pack(fill="x", pady=(2, 12))
        self.boton_iniciar = ctk.CTkButton(
            fila, text="Transcribir", command=self.iniciar, state="disabled", font=self.boton_f,
            width=180, height=44, corner_radius=12, fg_color=ACENTO, hover_color=ACENTO_ENCIMA,
            text_color="#FFFFFF", text_color_disabled=("#E5E7F5", "#8088A8"),
        )
        self.boton_iniciar.pack(side="left")
        avance = ctk.CTkFrame(fila, fg_color="transparent")
        avance.pack(side="left", fill="x", expand=True, padx=(16, 0))
        self.estado = ctk.CTkLabel(avance, text="Listo para empezar", font=self.normal_f, text_color=TENUE, anchor="w")
        self.estado.pack(fill="x")
        self.barra = ctk.CTkProgressBar(avance, height=8, corner_radius=4, fg_color=BORDE, progress_color=ACENTO)
        self.barra.set(0)
        self.barra.pack(fill="x", pady=(6, 0))

    def armar_resultado(self, padre) -> None:
        marco = ctk.CTkFrame(padre, fg_color=TARJETA, corner_radius=14, border_width=1, border_color=BORDE)
        marco.pack(fill="both", expand=True)
        arriba = ctk.CTkFrame(marco, fg_color="transparent")
        arriba.pack(fill="x", padx=18, pady=(12, 6))
        ctk.CTkLabel(arriba, text="TEXTO", font=self.seccion_f, text_color=TENUE).pack(side="left")
        self.boton_carpeta = self.boton_suave(arriba, "Abrir carpeta", self.abrir_carpeta, width=130, state="disabled")
        self.boton_carpeta.pack(side="right")
        self.boton_copiar = self.boton_suave(arriba, "Copiar texto", self.copiar, width=130, state="disabled")
        self.boton_copiar.pack(side="right", padx=8)
        self.texto = ctk.CTkTextbox(
            marco, wrap="word", font=ctk.CTkFont(size=15), fg_color=CAMPO, text_color=TEXTO,
            corner_radius=10, border_width=0, state="disabled",
        )
        self.texto.pack(fill="both", expand=True, padx=14, pady=(0, 14))

    # ---------- acciones ----------

    def cambiar_tema(self) -> None:
        ctk.set_appearance_mode("dark" if self.interruptor.get() else "light")

    def explicar_calidad(self, nombre: str) -> None:
        self.nota_calidad.configure(text=CALIDADES[nombre][1])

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
            self.poner_archivo(Path(ruta))

    def poner_archivo(self, archivo: Path) -> None:
        self.archivo = archivo
        self.nombre.configure(text=archivo.name, text_color=TEXTO)
        self.boton_iniciar.configure(state="normal")

    def argumentos(self):
        destino = self.destino.get()
        modelo = CALIDADES[self.calidad.get()][0]
        lista = [str(self.archivo), "--modelo", modelo]
        lista += ["--a", traducir_audio.SIN_TRADUCIR if destino == MISMO_IDIOMA else IDIOMAS[destino]]
        if self.origen.get() != DETECTAR:
            lista += ["--de", IDIOMAS[self.origen.get()]]
        return traducir_audio.leer_argumentos(lista)

    def iniciar(self) -> None:
        if self.archivo is None or self.trabajando:
            return
        self.trabajando = True
        for boton in (self.boton_iniciar, self.boton_elegir, self.boton_carpeta, self.boton_copiar):
            boton.configure(state="disabled")
        self.estado.configure(text="Preparando el modelo… (la primera vez se descarga)", text_color=TENUE)
        self.girar_barra(True)
        self.escribir("", limpiar=True)
        threading.Thread(target=self.trabajar, args=(self.argumentos(),), daemon=True).start()

    def trabajar(self, args) -> None:
        """Corre en segundo plano para que la ventana no se congele."""
        salida = Salida(self.cola)
        try:
            with contextlib.redirect_stdout(salida), contextlib.redirect_stderr(salida):
                guardados = traducir_audio.ejecutar(args, lambda parte: self.cola.put(("avance", parte)))
            self.cola.put(("fin", guardados))
        except Exception as error:
            self.cola.put(("error", f"{type(error).__name__}: {error}"))

    def girar_barra(self, girar: bool) -> None:
        if girar == self.barra_girando:
            return
        self.barra_girando = girar
        if girar:
            self.barra.configure(mode="indeterminate")
            self.barra.start()
        else:
            self.barra.stop()
            self.barra.configure(mode="determinate")

    def revisar_cola(self) -> None:
        try:
            while True:
                tipo, dato = self.cola.get_nowait()
                if tipo == "texto":
                    self.escribir(dato)
                    if "Traduciendo" in dato:
                        self.estado.configure(text="Traduciendo el texto…")
                elif tipo == "avance":
                    self.girar_barra(False)
                    self.barra.set(dato)
                    self.estado.configure(text=f"Transcribiendo… {dato:.0%}")
                elif tipo == "fin":
                    self.terminar(dato)
                else:
                    self.fallar(dato)
        except queue.Empty:
            pass
        self.raiz.after(100, self.revisar_cola)

    def reactivar(self) -> None:
        self.trabajando = False
        self.girar_barra(False)
        self.boton_iniciar.configure(state="normal")
        self.boton_elegir.configure(state="normal")

    def fallar(self, mensaje: str) -> None:
        self.reactivar()
        self.barra.set(0)
        self.escribir(f"\nOcurrió un error:\n{mensaje}\n")
        self.estado.configure(text="No se pudo terminar. Revisa el mensaje de abajo.", text_color=("#B42318", "#F97066"))

    def terminar(self, guardados: list[Path]) -> None:
        self.reactivar()
        archivo_txt = next((g for g in guardados if g.suffix == ".txt"), None)
        if archivo_txt is None:
            self.barra.set(0)
            self.estado.configure(text="No se detectó voz en el archivo.")
            return
        self.barra.set(1)
        self.carpeta = archivo_txt.parent
        self.escribir(archivo_txt.read_text(encoding="utf-8"), limpiar=True)
        self.estado.configure(text=f"Listo. Guardado como {archivo_txt.name}", text_color=("#067647", "#47CD89"))
        self.boton_carpeta.configure(state="normal")
        self.boton_copiar.configure(state="normal")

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
        self.estado.configure(text="Texto copiado al portapapeles.")


def main() -> None:
    ctk.set_appearance_mode("system")
    raiz = ctk.CTk()
    Ventana(raiz)
    raiz.mainloop()


if __name__ == "__main__":
    main()
