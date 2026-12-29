"""Mini calendario: ventana ligera para ver lo pendiente de los próximos días, la semana y el mes.

Solo usa la librería estándar (tkinter). Los datos viven en eventos.json, junto a este fichero.
Extensión .pyw para que en Windows se abra sin consola al ejecutarlo con pythonw.exe.
"""

from __future__ import annotations

import calendar
import platform
import sys
import tkinter as tk
import traceback
import webbrowser
from datetime import date, datetime, timedelta
from pathlib import Path
from tkinter import messagebox, ttk

import modelo
import temas
from modelo import Evento
from temas import aclarar, texto_sobre

# Versión de la app: se cambia a mano en cada versión nueva. Sale en el título de la ventana y en
# «Acerca de». No confundir con modelo.VERSION_FORMATO (la del formato de eventos.json).
VERSION = "1.0.0"
REPO_URL = "https://github.com/AKairn/mini-calendario"

# --- constantes de presentación ---------------------------------------------

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio",
         "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
DIAS_CORTOS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
DIAS_LARGOS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
NOMBRES_RELATIVOS = {-1: "Ayer", 0: "Hoy", 1: "Mañana", 2: "Pasado mañana"}

FUENTE = ("Segoe UI", 10)
FUENTE_PEQ = ("Segoe UI", 9)
FUENTE_TITULO = ("Segoe UI", 13, "bold")
FUENTE_CABECERA = ("Segoe UI", 10, "bold")

DIAS_VISTA_TRES = 3

# Dibujos del tema de gatos: anchos en píxeles que hay en la carpeta img (ver App.imagen()).
CARPETA_IMG = Path(__file__).with_name("img")
ANCHOS_IMG = {"gato_dormido": (64, 96, 150, 225, 300), "gato_despierto": (64, 96, 150, 225, 300),
              "huella": (14, 21, 28)}

# Vistas: clave interna -> texto del botón (en el orden en que aparecen en la barra).
VISTAS = {"tres": "3 días", "dia": "Día", "semana": "Semana", "mes": "Mes"}

# Valor de "repetir" en el JSON -> texto del desplegable del formulario (mismo orden que modelo.REPETICIONES).
REPETIR_TEXTOS = {"no": "No", "diaria": "Cada día", "semanal": "Cada semana",
                  "mensual": "Cada mes", "anual": "Cada año"}

# Atajos de teclado tal como se explican en «Acerca de» (los enlaza App.__init__).
ATAJOS_TEXTO = [
    ("← →", "Día, semana o mes anterior / siguiente"),
    ("h", "Hoy"),
    ("1 2 3 4", "Vistas 3 días, Día, Semana y Mes"),
    ("n", "Nuevo evento"),
    ("F1", "Esta ventana"),
    ("Esc", "Cerrar"),
]


def ahora() -> datetime:
    """La fecha y hora actuales. Todo lo que depende de "hoy" pasa por aquí: así los tests (y
    las capturas del README) pueden simular otro momento."""
    return datetime.now()


def activar_dpi_windows() -> None:
    """Evita que Windows escale la ventana como un mapa de bits borroso en pantallas con zoom (125 %, 150 %...).

    Hay que llamarlo ANTES de crear la ventana. Fuera de Windows no hace nada.
    """
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass


def fecha_larga(d: date) -> str:
    return f"{DIAS_LARGOS[d.weekday()]} {d.day} de {MESES[d.month - 1]}"


def texto_rango(desde: date, hasta: date) -> str:
    """'16–22 de noviembre 2026', '30 nov – 6 dic 2026' o '29 dic 2026 – 4 ene 2027'."""
    if (desde.year, desde.month) == (hasta.year, hasta.month):
        return f"{desde.day}–{hasta.day} de {MESES[desde.month - 1]} {desde.year}"
    if desde.year == hasta.year:
        return f"{desde.day} {MESES[desde.month - 1][:3]} – {hasta.day} {MESES[hasta.month - 1][:3]} {hasta.year}"
    return (f"{desde.day} {MESES[desde.month - 1][:3]} {desde.year} – "
            f"{hasta.day} {MESES[hasta.month - 1][:3]} {hasta.year}")


def titulo_y_subtitulo(dia: date, hoy: date) -> tuple[str, str]:
    """Cabecera de cada columna de la vista 3 días: ('Mañana', 'domingo 22 de noviembre') o ('Jueves', '26 de noviembre')."""
    relativo = NOMBRES_RELATIVOS.get((dia - hoy).days)
    if relativo:
        return relativo, fecha_larga(dia)
    return DIAS_LARGOS[dia.weekday()].capitalize(), f"{dia.day} de {MESES[dia.month - 1]}"


def titulo_evento(e: Evento, dia: date) -> str:
    """Título con los años cumplidos si se repite cada año y tiene la edad activada.

    La vista Mes no lo usa a propósito: en sus celdas no sobra espacio.
    """
    n = e.anios(dia)
    return f"{e.titulo} ({n})" if n else e.titulo


def ajustar_al_ancho(etiqueta: tk.Label, minimo: int = 40) -> None:
    """Hace que el texto de la etiqueta se parta en líneas según el ancho que tenga en cada momento.

    Se empieza con un ancho de línea pequeño para que la etiqueta no pida más espacio del que hay
    (una etiqueta con un título largo sin partir ensancharía la columna entera). Después, cada vez que
    cambia de tamaño (<Configure>), el ancho de línea se iguala a su ancho real.
    """
    etiqueta.configure(wraplength=minimo)

    def al_cambiar(ev):
        nuevo = max(ev.width - 6, 10)
        if int(float(str(ev.widget.cget("wraplength")))) != nuevo:
            ev.widget.configure(wraplength=nuevo)

    etiqueta.bind("<Configure>", al_cambiar, add="+")


# --- lista con desplazamiento -------------------------------------------------

class ListaDesplazable(tk.Frame):
    """Contenedor con desplazamiento vertical. Los widgets se añaden a `self.interior`.

    La barra de desplazamiento solo aparece si el contenido no cabe. La rueda del ratón
    la gestiona la App (ver App._rueda), que busca la lista que hay bajo el puntero.
    """

    def __init__(self, padre, bg: str):
        super().__init__(padre, bg=bg)
        # width/height=1: que el Canvas no pida tamaño propio. Por defecto pide ~380×270 px
        # y eso ensancharía las columnas de la vista Semana más allá de la ventana.
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0, width=1, height=1)
        self.barra = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.barra_visible = False
        self.interior = tk.Frame(self.canvas, bg=bg)
        self._id = self.canvas.create_window(0, 0, window=self.interior, anchor="nw")
        self.canvas.configure(yscrollcommand=self._al_desplazar)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.interior.bind("<Configure>", self._actualizar_region)
        self.canvas.bind("<Configure>", self._al_redimensionar)

    def _al_redimensionar(self, ev):
        # El interior ocupa siempre el ancho visible del Canvas (así las etiquetas se parten bien).
        self.canvas.itemconfigure(self._id, width=ev.width)
        self._actualizar_region()

    def _actualizar_region(self, _ev=None):
        alto = max(self.interior.winfo_reqheight(), self.canvas.winfo_height())
        self.canvas.configure(scrollregion=(0, 0, self.canvas.winfo_width(), alto))

    def _al_desplazar(self, primero, ultimo):
        self.barra.set(primero, ultimo)
        cabe = float(primero) <= 0.0 and float(ultimo) >= 1.0
        if cabe and self.barra_visible:
            self.barra.pack_forget()
            self.barra_visible = False
        elif not cabe and not self.barra_visible:
            self.barra.pack(side="right", fill="y", before=self.canvas)
            self.barra_visible = True

    def desplazar(self, pasos: int):
        if self.barra_visible:
            self.canvas.yview_scroll(pasos * 2, "units")


# --- aplicación -------------------------------------------------------------

class CambioExterno(Exception):
    """eventos.json ha cambiado por fuera de esta ventana y no se puede guardar sin perder algo."""


class App(tk.Tk):
    def __init__(self, ruta=modelo.RUTA_POR_DEFECTO):
        # Se cargan los datos ANTES de crear la ventana: si el JSON está roto, modelo.cargar
        # lanza ErrorDatos y no queda ninguna ventana a medio crear (ver main()).
        # La firma se toma antes de leer: si el fichero cambiara justo entre medias, se volvería a leer.
        firma = modelo.firma(ruta)
        eventos = modelo.cargar(ruta)
        activar_dpi_windows()
        super().__init__()
        self.ruta = ruta
        self.eventos: list[Evento] = eventos
        self._firma = firma            # cómo estaba el fichero al leerlo o guardarlo (ver _recargar_si_ha_cambiado())
        self._firma_rota = None        # firma de un fichero cambiado por fuera que no se puede leer
        self._id_recarga = None        # recarga pedida con after_idle() (ver _al_volver())
        self._errores_vistos: set[str] = set()   # ver report_callback_exception()
        self.tema = temas.tema(modelo.cargar_config(ruta).get("tema"))
        self._imagenes: dict[tuple[str, int], tk.PhotoImage | None] = {}
        self._fondos_ttk: dict[str, str] = {}
        self._momento = ahora()        # el "ahora" con el que se dibujó la vista actual (ver mostrar())
        self.fecha = self._momento.date()   # fecha de referencia de la vista actual (la misma para todas)
        self.vista = "tres"
        self._id_redibujo = None       # redibujado programado con after() (ver _programar_redibujo())
        self.ms_hasta_redibujo = None
        self._cambio = None            # momento para el que está programado ese redibujado
        # Factor de escala de la pantalla (1.0 a 96 ppp, 1.5 con zoom del 150 %...).
        # Las fuentes en puntos ya escalan solas; esto es para los tamaños fijos en píxeles.
        self.escala = self.winfo_fpixels("1i") / 96

        self.title(f"Mini calendario {VERSION}")
        self.geometry(f"{self.px(820)}x{self.px(560)}")
        self.minsize(self.px(640), self.px(420))
        self.option_add("*Font", FUENTE)
        self._aplicar_colores()
        # Atajos de teclado (se explican en «Acerca de», ver ATAJOS_TEXTO). Se guardan en
        # self.atajos para que los tests puedan comprobar qué hace cada uno.
        self.atajos = {
            "<Escape>": self.destroy,
            "<Left>": self.anterior,
            "<Right>": self.siguiente,
            "<n>": self.nuevo_evento,
            "<N>": self.nuevo_evento,       # con Bloq Mayús, Tk recibe la letra en mayúscula
            "<h>": self.ir_a_hoy,
            "<H>": self.ir_a_hoy,
            "<F1>": self.acerca_de,
        }
        for i, clave in enumerate(VISTAS, start=1):     # 1 = 3 días, 2 = Día, 3 = Semana, 4 = Mes
            self.atajos[f"<Key-{i}>"] = lambda c=clave: self.mostrar(c)
        for secuencia, accion in self.atajos.items():
            self.bind(secuencia, lambda _e, a=accion: a())
        # Rueda del ratón: Windows/macOS usan <MouseWheel>; Linux, los botones 4 y 5.
        for secuencia in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind_all(secuencia, self._rueda)
        # Al volver a la ventana (recibe el foco o entra el ratón), redibujar si el redibujado
        # programado ya debería haber ocurrido (por si llega tarde, p. ej. con el PC suspendido) o si
        # los datos han cambiado por fuera (otra ventana de la app, una edición a mano).
        for secuencia in ("<FocusIn>", "<Enter>"):
            self.bind(secuencia, self._al_volver, add="+")

        self._construir_barra()
        self.contenido: tk.Frame | None = None   # lo crea mostrar()
        self.mostrar("tres")
        # Al arrancar con Windows, que salga por encima de lo demás un momento.
        self.lift()
        self.attributes("-topmost", True)
        self._id_topmost = self.after(1500, lambda: self.attributes("-topmost", False))

    def destroy(self):
        # Cancelar las órdenes pendientes (quitar el "siempre encima" a los 1,5 s, el redibujado
        # programado y la recarga); si no, se ejecutarían sobre una ventana que ya no existe
        # ("invalid command name ...<lambda>").
        for nombre in ("_id_topmost", "_id_redibujo", "_id_recarga"):
            if getattr(self, nombre, None):
                self.after_cancel(getattr(self, nombre))
        super().destroy()

    def px(self, n: int) -> int:
        """Píxeles ajustados al escalado de la pantalla."""
        return round(n * self.escala)

    def report_callback_exception(self, exc, val, tb):
        """Error inesperado al pulsar algo: se avisa con una ventana.

        tkinter lo escribe en la consola, pero con pythonw no hay consola: el clic "no haría nada".
        Cada error distinto se avisa una sola vez, para no encadenar ventanas si se repite.
        """
        if sys.stderr is not None:
            super().report_callback_exception(exc, val, tb)
        ultimo = traceback.extract_tb(tb)[-1]
        donde = f"{Path(ultimo.filename).name}, línea {ultimo.lineno}"
        error = f"{exc.__name__}: {val}\n({donde})"
        if error in self._errores_vistos:
            return
        self._errores_vistos.add(error)
        try:
            messagebox.showerror("Error inesperado",
                                 "Algo ha fallado y puede que lo último que has hecho no se haya guardado.\n\n"
                                 f"{error}\n\nCierra el calendario y vuelve a abrirlo. Los eventos que ya "
                                 "estaban guardados no se pierden.", parent=self)
        except tk.TclError:
            pass    # la ventana ya se ha cerrado

    # --- tema ---------------------------------------------------------------

    def _aplicar_colores(self):
        """Fondo de la ventana y, si el tema no es el normal, de los widgets que dibuja Windows (ttk).

        Con el tema normal, los ttk se quedan con sus colores de siempre: solo se tocan para
        devolvérselos después de haber usado otro tema.
        """
        self.configure(bg=self.tema.fondo)
        estilo = ttk.Style(self)
        normal = self.tema is temas.TEMAS[temas.TEMA_POR_DEFECTO]
        for clase in ("TFrame", "TLabel", "TCheckbutton", "TRadiobutton", "TButton"):
            if clase not in self._fondos_ttk:
                self._fondos_ttk[clase] = str(estilo.lookup(clase, "background"))
                if normal:
                    continue
            estilo.configure(clase, background=self._fondos_ttk[clase] if normal else self.tema.fondo)

    def cambiar_tema(self, clave: str):
        """Pone otro tema, lo recuerda para la próxima vez y redibuja la ventana entera."""
        self.tema = temas.tema(clave)
        self._aplicar_colores()
        self.barra.destroy()
        self._construir_barra()
        self.mostrar()      # crea de nuevo el contenido, así que queda debajo de la barra
        try:
            modelo.guardar_config({**modelo.cargar_config(self.ruta), "tema": clave}, self.ruta)
        except OSError as err:
            messagebox.showwarning("Aspecto", f"No se pudo guardar el tema en {modelo.ruta_config(self.ruta)}:\n{err}\n\n"
                                              "Se usará hasta que cierres el calendario.", parent=self)

    def imagen(self, nombre: str, ancho: int) -> tk.PhotoImage | None:
        """Dibujo de la carpeta img con ese ancho (o el mayor que no lo pase), según el escalado.

        Tk no sabe reducir bien una imagen, por eso hay un PNG por tamaño. Se guarda la referencia
        porque tkinter borra las imágenes que nadie guarda. Si falta el fichero, None: sin dibujo.
        """
        anchos = ANCHOS_IMG[nombre]
        elegido = max((a for a in anchos if a <= self.px(ancho)), default=anchos[0])
        if (nombre, elegido) not in self._imagenes:
            try:
                foto = tk.PhotoImage(master=self, file=str(CARPETA_IMG / f"{nombre}_{elegido}.png"))
            except tk.TclError:
                foto = None
            self._imagenes[nombre, elegido] = foto
        return self._imagenes[nombre, elegido]

    def _poner_huella(self, cabecera, fondo: str):
        """Huella junto al nombre del día de hoy (solo en el tema de gatos)."""
        foto = self.imagen("huella", 14) if self.tema.gatos else None
        if foto:
            tk.Label(cabecera, image=foto, bg=fondo, bd=0).pack(side="left", padx=(2, 0))

    # --- barra superior ---------------------------------------------------

    def _construir_barra(self):
        self.barra = barra = tk.Frame(self, bg=self.tema.fondo)
        barra.pack(fill="x", padx=10, pady=8)

        ttk.Button(barra, text="◀", width=3, command=self.anterior).pack(side="left")
        ttk.Button(barra, text="▶", width=3, command=self.siguiente).pack(side="left", padx=(2, 8))
        ttk.Button(barra, text="Hoy", command=self.ir_a_hoy).pack(side="left")

        # side="right" coloca de derecha a izquierda: "?" queda en el extremo derecho.
        ttk.Button(barra, text="?", width=2, command=self.acerca_de).pack(side="right", padx=(6, 0))
        ttk.Button(barra, text="+ Nuevo", command=self.nuevo_evento).pack(side="right")
        self.var_vista = tk.StringVar(value=self.vista)
        # side="right" coloca de derecha a izquierda, por eso se recorren al revés.
        for clave, texto in reversed(list(VISTAS.items())):
            ttk.Radiobutton(barra, text=texto, value=clave, variable=self.var_vista,
                            command=lambda c=clave: self.mostrar(c)).pack(side="right", padx=3)

        # El título del periodo se coloca el ÚLTIMO a propósito: si la ventana es estrecha, el
        # empaquetador recorta lo último que se colocó, así se corta el título y no los botones.
        self.etiqueta_periodo = tk.Label(barra, text="", font=FUENTE_TITULO, bg=self.tema.fondo,
                                         fg=self.tema.texto, anchor="w")
        self.etiqueta_periodo.pack(side="left", padx=14, fill="x", expand=True)

    # --- navegación ---------------------------------------------------------

    def mostrar(self, vista: str | None = None):
        if vista:
            self.vista = vista
            self.var_vista.set(vista)
        # El mismo "ahora" para toda la vista: qué día es hoy y qué eventos ya han pasado.
        self._momento = ahora()
        # Se destruye y se crea de nuevo el frame entero, no solo sus hijos: el frame guarda
        # la configuración de filas/columnas (columnconfigure/rowconfigure) de la vista anterior,
        # y si se reutilizaba, tras ver Mes (7 columnas) la vista Día ocupaba 1/7 del ancho.
        if self.contenido is not None:
            self.contenido.destroy()
        self.contenido = tk.Frame(self, bg=self.tema.fondo)
        self.contenido.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        {"tres": self._vista_tres, "dia": self._vista_dia,
         "semana": self._vista_semana, "mes": self._vista_mes}[self.vista]()
        self._programar_redibujo()

    def _programar_redibujo(self):
        """Programa un único redibujado para cuando un evento de hoy termine (o a medianoche).

        Así un evento se ve en gris en cuanto pasa, aunque la ventana siga abierta. Mientras
        espera no consume nada. Sustituye al redibujado que hubiera pendiente.
        """
        if self._id_redibujo:
            self.after_cancel(self._id_redibujo)
        self._cambio = modelo.proximo_cambio(self.eventos, self._momento)
        # +1 s de margen: así, al redibujar, la hora del cambio ya ha llegado seguro.
        self.ms_hasta_redibujo = max(1000, int((self._cambio - self._momento).total_seconds() * 1000) + 1000)
        self._id_redibujo = self.after(self.ms_hasta_redibujo, self._al_llegar_el_cambio)

    def _al_llegar_el_cambio(self):
        """El redibujado programado: un evento de hoy acaba de terminar o ha cambiado el día.

        Si ha cambiado el día (medianoche, o el PC estaba suspendido) y la vista estaba en el que
        era hoy, pasa al nuevo hoy: si no, la vista 3 días quedaría en "Ayer | Hoy | Mañana". Si
        se había navegado a otra fecha, se queda en ella.
        """
        anterior = self._momento.date()
        nuevo = ahora().date()
        if nuevo != anterior and self.fecha == anterior:
            self.fecha = nuevo
        self.mostrar()

    def _al_volver(self, _ev=None):
        """Al volver a la ventana: si el redibujado programado ya debería haber ocurrido o si los
        datos han cambiado por fuera, se redibuja ya.

        Solo compara dos horas y pregunta la fecha del fichero, así que no importa que <Enter> llegue
        a menudo. El redibujado se hace con after_idle, fuera del evento, porque destruye y crea
        widgets. Con el formulario abierto no se recarga: se hace al guardar (ver _poner_al_dia()).
        """
        if self._cambio is not None and ahora() >= self._cambio:
            self._cambio = None          # que otro <FocusIn>/<Enter> no lo vuelva a pedir
            if self._id_redibujo:
                self.after_cancel(self._id_redibujo)
            self._id_redibujo = self.after_idle(self._al_llegar_el_cambio)
        # "grab current" con call() y no con grab_current(): con un desplegable abierto, este
        # lanzaría KeyError (la lista es un widget interno que tkinter no conoce).
        if (not self._id_recarga and not self.tk.call("grab", "current", self._w)
                and modelo.firma(self.ruta) not in (None, self._firma, self._firma_rota)):
            self._id_recarga = self.after_idle(self._recargar_y_mostrar)

    def _recargar_y_mostrar(self):
        self._id_recarga = None
        firma = modelo.firma(self.ruta)
        try:
            cambiado = self._recargar_si_ha_cambiado()
        except (modelo.ErrorDatos, OSError):
            # P. ej. una edición a mano a medias. Se sigue viendo lo que había; si se intenta
            # guardar algo, _poner_al_dia() avisa y no sobrescribe el fichero.
            self._firma_rota = firma
            return
        if cambiado:
            self.mostrar()

    def _recargar_si_ha_cambiado(self) -> bool:
        """Vuelve a leer los datos si el fichero ha cambiado por fuera desde que se leyó o se guardó.

        Si el fichero ha desaparecido no hace nada: se conserva lo que hay en memoria, y el próximo
        guardado lo vuelve a crear. Lanza ErrorDatos u OSError si ha cambiado y no se puede leer.
        """
        firma = modelo.firma(self.ruta)
        if firma in (None, self._firma):
            return False
        self.eventos = modelo.cargar(self.ruta)
        self._firma = firma
        return True

    def ir_a_hoy(self):
        """Vuelve a la fecha de hoy sin cambiar de vista."""
        self.fecha = ahora().date()
        self.mostrar()

    def anterior(self):
        self._desplazar(-1)

    def siguiente(self):
        self._desplazar(+1)

    def _desplazar(self, signo: int):
        if self.vista in ("tres", "dia"):
            self.fecha += timedelta(days=signo)
        elif self.vista == "semana":
            self.fecha += timedelta(days=7 * signo)
        elif self.vista == "mes":
            mes = self.fecha.month + signo
            anio = self.fecha.year + (mes - 1) // 12
            mes = (mes - 1) % 12 + 1
            self.fecha = date(anio, mes, min(self.fecha.day, calendar.monthrange(anio, mes)[1]))
        self.mostrar()

    def _rueda(self, ev):
        """Desplaza la lista de eventos que hay bajo el puntero, si la hay."""
        try:
            w = self.winfo_containing(ev.x_root, ev.y_root)
        except KeyError:
            # Bajo el puntero hay un widget interno de Tk que tkinter no conoce, como la lista
            # desplegable del Combobox de Color ("popdown"). Ahí no hay nada que desplazar.
            return
        while w is not None and not isinstance(w, ListaDesplazable):
            w = w.master
        if w is None:
            return
        if ev.num == 4:
            w.desplazar(-1)
        elif ev.num == 5:
            w.desplazar(+1)
        elif ev.delta:
            w.desplazar(-1 if ev.delta > 0 else +1)

    # --- vistas -------------------------------------------------------------

    def _vista_tres(self):
        hoy = self._momento.date()
        dias = [self.fecha + timedelta(days=i) for i in range(DIAS_VISTA_TRES)]
        self.etiqueta_periodo.config(text=texto_rango(dias[0], dias[-1]))
        self.contenido.rowconfigure(0, weight=1)
        for i, dia in enumerate(dias):
            self.contenido.columnconfigure(i, weight=1, uniform="col")
            titulo, subtitulo = titulo_y_subtitulo(dia, hoy)
            self._panel_dia(self.contenido, dia, titulo, subtitulo, modo="apilado").grid(
                row=0, column=i, sticky="nsew", padx=(0 if i == 0 else self.px(6), 0))

    def _vista_dia(self):
        self.etiqueta_periodo.config(text=f"{fecha_larga(self.fecha).capitalize()} de {self.fecha.year}")
        self.contenido.columnconfigure(0, weight=1)
        self.contenido.rowconfigure(0, weight=1)
        self._panel_dia(self.contenido, self.fecha, None, modo="ancho").grid(row=0, column=0, sticky="nsew")

    def _vista_semana(self):
        lunes = modelo.inicio_semana(self.fecha)
        self.etiqueta_periodo.config(text=texto_rango(lunes, lunes + timedelta(days=6)))
        self.contenido.rowconfigure(0, weight=1)
        for i in range(7):
            dia = lunes + timedelta(days=i)
            self.contenido.columnconfigure(i, weight=1, uniform="col")
            panel = self._panel_dia(self.contenido, dia, f"{DIAS_CORTOS[i]} {dia.day}", modo="compacto")
            panel.grid(row=0, column=i, sticky="nsew", padx=1)

    def _vista_mes(self):
        anio, mes = self.fecha.year, self.fecha.month
        self.etiqueta_periodo.config(text=f"{MESES[mes - 1].capitalize()} {anio}")
        hoy = self._momento.date()
        semanas = calendar.Calendar(firstweekday=0).monthdatescalendar(anio, mes)
        por_dia = modelo.eventos_por_dia(self.eventos, semanas[0][0], semanas[-1][-1])

        for c, nombre in enumerate(DIAS_CORTOS):
            tk.Label(self.contenido, text=nombre, font=FUENTE_CABECERA, bg=self.tema.fondo, fg=self.tema.texto_suave
                     ).grid(row=0, column=c, sticky="ew", pady=(0, 2))
            self.contenido.columnconfigure(c, weight=1, uniform="col")

        for f, semana in enumerate(semanas, start=1):
            self.contenido.rowconfigure(f, weight=1, uniform="fila")
            for c, dia in enumerate(semana):
                self._celda_mes(dia, por_dia[dia], es_hoy=(dia == hoy), otro_mes=(dia.month != mes)
                                ).grid(row=f, column=c, sticky="nsew", padx=1, pady=1)

    # --- componentes --------------------------------------------------------

    def _panel_dia(self, padre, dia: date, titulo: str | None, subtitulo: str | None = None,
                   modo: str = "ancho") -> tk.Frame:
        """Cabecera + lista desplazable de eventos de un día.

        modo: "ancho" (vista Día: hora a la izquierda), "apilado" (vista 3 días: hora encima del
        título, para dejar todo el ancho al texto) o "compacto" (vista Semana: columnas estrechas).
        """
        t = self.tema
        compacto = modo == "compacto"
        es_hoy = dia == self._momento.date()
        fondo = t.fondo_hoy if es_hoy else t.tarjeta
        panel = tk.Frame(padre, bg=fondo, highlightbackground=t.borde, highlightthickness=1)

        cabecera = tk.Frame(panel, bg=fondo)
        cabecera.pack(fill="x", padx=8, pady=(6, 2))
        if compacto:
            tk.Label(cabecera, text=titulo, font=FUENTE_CABECERA, bg=fondo, fg=t.texto, anchor="w").pack(side="left")
            if es_hoy:
                self._poner_huella(cabecera, fondo)
            self._bind_recursivo(cabecera, lambda _e, d=dia: self._ir_a_dia(d))
        else:
            ttk.Button(cabecera, text="+", width=2, command=lambda: self.nuevo_evento(dia)
                       ).pack(side="right", anchor="n")
            if titulo:
                textos = tk.Frame(cabecera, bg=fondo)
                textos.pack(side="left", fill="x", expand=True)
                linea = tk.Frame(textos, bg=fondo)
                linea.pack(fill="x")
                tk.Label(linea, text=titulo, font=FUENTE_CABECERA, bg=fondo, fg=t.texto, anchor="w").pack(side="left")
                if es_hoy:
                    self._poner_huella(linea, fondo)
                if subtitulo:
                    tk.Label(textos, text=subtitulo, fg=t.texto_suave, bg=fondo, font=FUENTE_PEQ, anchor="w"
                             ).pack(fill="x")

        lista = ListaDesplazable(panel, bg=fondo)
        lista.pack(fill="both", expand=True, pady=(0, 4))

        eventos = modelo.eventos_del_dia(self.eventos, dia)
        if not eventos:
            tk.Label(lista.interior, text="— nada —" if compacto else "Nada pendiente", fg=t.texto_suave,
                     bg=fondo, font=FUENTE_PEQ).pack(anchor="w", padx=10, pady=4)
            # Los dos gatos se turnan según el día: cada fecha tiene siempre el mismo.
            nombre = "gato_despierto" if dia.toordinal() % 2 else "gato_dormido"
            foto = self.imagen(nombre, 64 if compacto else 150) if t.gatos else None
            if foto:
                tk.Label(lista.interior, image=foto, bg=fondo, bd=0).pack(pady=self.px(12))
        for e in eventos:
            self._fila_evento(lista.interior, e, dia, modo).pack(fill="x", padx=6, pady=2)
        return panel

    def _fila_evento(self, padre, e: Evento, dia: date, modo: str) -> tk.Frame:
        t = self.tema
        color = t.colores.get(e.color, t.colores["gris"])
        # Los eventos que ya han pasado se "apagan": barra de color aclarada y todo el texto en gris.
        pasado = e.ha_terminado(dia, self._momento)
        texto = t.texto_pasado if pasado else t.texto
        suave = t.texto_pasado if pasado else t.texto_suave
        fila = tk.Frame(padre, bg=t.tarjeta, highlightbackground=t.borde, highlightthickness=1, cursor="hand2")
        fila.pasado = pasado
        tk.Frame(fila, bg=aclarar(color) if pasado else color, width=self.px(5)).pack(side="left", fill="y")
        if modo == "compacto":
            texto_fila = titulo_evento(e, dia) if (e.todo_el_dia or not e.inicio) else f"{e.inicio}\n{titulo_evento(e, dia)}"
            etiqueta = tk.Label(fila, text=texto_fila, bg=t.tarjeta, fg=texto, anchor="w", font=FUENTE_PEQ,
                                justify="left")
            etiqueta.pack(side="left", fill="x", expand=True, padx=4, pady=2)
            ajustar_al_ancho(etiqueta)
        else:
            if modo == "ancho":
                tk.Label(fila, text=e.hora_texto(), bg=t.tarjeta, fg=suave, width=12, anchor="w"
                         ).pack(side="left", anchor="n", padx=(6, 2), pady=4)
            textos = tk.Frame(fila, bg=t.tarjeta)
            textos.pack(side="left", fill="x", expand=True, padx=(0 if modo == "ancho" else 6, 6), pady=4)
            if modo == "apilado":
                tk.Label(textos, text=e.hora_texto(), bg=t.tarjeta, fg=suave, font=FUENTE_PEQ, anchor="w"
                         ).pack(fill="x")
            titulo = tk.Label(textos, text=titulo_evento(e, dia), bg=t.tarjeta, fg=texto, anchor="w", justify="left")
            titulo.pack(fill="x")
            ajustar_al_ancho(titulo)
            if e.notas:
                notas = tk.Label(textos, text=e.notas, bg=t.tarjeta, fg=suave, font=FUENTE_PEQ,
                                 anchor="w", justify="left")
                notas.pack(fill="x")
                ajustar_al_ancho(notas)
        self._bind_recursivo(fila, lambda _ev, ev=e: self.editar_evento(ev))
        return fila

    def _celda_mes(self, dia: date, eventos: list[Evento], es_hoy: bool, otro_mes: bool) -> tk.Frame:
        t = self.tema
        if es_hoy:
            fondo = t.fondo_hoy
        elif otro_mes:
            fondo = t.fondo_otro_mes
        elif dia.weekday() >= 5:
            fondo = t.fondo_finde
        else:
            fondo = t.tarjeta
        celda = tk.Frame(self.contenido, bg=fondo, highlightbackground=t.borde, highlightthickness=1,
                         width=self.px(100), height=self.px(70), cursor="hand2")
        celda.grid_propagate(False)
        celda.pack_propagate(False)
        celda.dia = dia

        # Número del día a la izquierda y, si no caben todos, "+N más" a la derecha en la misma línea:
        # así el aviso se ve siempre, aunque la celda sea pequeña.
        cabecera = tk.Frame(celda, bg=fondo)
        cabecera.pack(fill="x")
        tk.Label(cabecera, text=str(dia.day), bg=fondo, anchor="w", padx=4,
                 font=FUENTE_CABECERA if es_hoy else FUENTE_PEQ,
                 fg=t.texto if (es_hoy or not otro_mes) else t.texto_suave).pack(side="left")
        if es_hoy:
            self._poner_huella(cabecera, fondo)
        celda.mas = tk.Label(cabecera, text="", bg=fondo, fg=t.texto_suave, font=FUENTE_PEQ, padx=4)
        celda.mas.pack(side="right")
        self._bind_recursivo(celda, lambda _ev, d=dia: self._ir_a_dia(d))

        # Se crean etiquetas para todos los eventos, pero solo se colocan las que caben.
        # Cuántas caben se recalcula cada vez que la celda cambia de tamaño (<Configure>):
        # con la ventana pequeña se ven menos y con la ventana maximizada, más.
        celda.cabecera = cabecera
        celda.etiquetas = []
        for e in eventos:
            color = t.colores.get(e.color, t.colores["gris"])
            texto = e.titulo if (e.todo_el_dia or not e.inicio) else f"{e.inicio} {e.titulo}"
            if e.ha_terminado(dia, self._momento):
                fondo_et, texto_et = aclarar(color), t.texto_pasado_mes
            else:
                fondo_et, texto_et = color, texto_sobre(color)
            et = tk.Label(celda, text=texto, bg=fondo_et, fg=texto_et, anchor="w", font=FUENTE_PEQ, padx=3)
            et.bind("<Button-1>", lambda _ev, ev=e: self.editar_evento(ev))
            celda.etiquetas.append(et)
        celda.bind("<Configure>", lambda _ev, c=celda: self._repartir_celda(c), add="+")
        return celda

    @staticmethod
    def _repartir_celda(celda) -> None:
        """Coloca en la celda del mes tantos eventos como quepan enteros y actualiza el "+N más"."""
        etiquetas = celda.etiquetas
        if not etiquetas:
            return
        borde = 2 * int(celda.cget("highlightthickness"))
        alto_libre = celda.winfo_height() - borde - celda.cabecera.winfo_reqheight()
        alto_linea = etiquetas[0].winfo_reqheight() + 2      # pady=1 arriba y abajo
        mostrar = min(len(etiquetas), max(0, alto_libre // alto_linea))
        for et in etiquetas:
            et.pack_forget()
        for et in etiquetas[:mostrar]:
            et.pack(fill="x", padx=3, pady=1)
        ocultos = len(etiquetas) - mostrar
        celda.mas.configure(text=f"+{ocultos} más" if ocultos else "")

    def _ir_a_dia(self, dia: date):
        self.fecha = dia
        self.mostrar("dia")

    @staticmethod
    def _bind_recursivo(widget, callback):
        widget.bind("<Button-1>", callback)
        for hijo in widget.winfo_children():
            App._bind_recursivo(hijo, callback)

    # --- eventos ------------------------------------------------------------

    def nuevo_evento(self, dia: date | None = None):
        if dia is None:
            dia = self.fecha
        FormularioEvento(self, Evento(titulo="", fecha=dia.isoformat()), es_nuevo=True)

    def editar_evento(self, evento: Evento):
        FormularioEvento(self, evento, es_nuevo=False)

    def guardar_evento(self, datos: Evento, original: Evento | None = None):
        """Añade `datos` como evento nuevo o, si se da `original`, cambia ese evento por `datos`.

        Lanza CambioExterno, sin guardar nada, si no se puede hacer sin pisar cambios de fuera.
        """
        original = self._poner_al_dia(original)
        if original is None:
            self.eventos.append(datos)
        else:
            # Se copian los campos: la lista de la app guarda la misma referencia.
            original.__dict__.update(datos.__dict__)
        self._persistir()

    def borrar_evento(self, evento: Evento):
        evento = self._poner_al_dia(evento)     # antes que self.eventos: puede cambiar la lista por otra
        self.eventos.remove(evento)
        self._persistir()

    def _poner_al_dia(self, evento: Evento | None) -> Evento | None:
        """Antes de cambiar nada, recoge lo que se haya guardado desde otra ventana o a mano.

        Al guardar se escribe el fichero entero: sin esto, con dos ventanas abiertas, la última que
        guardaba borraba lo añadido en la otra. Devuelve el equivalente de `evento` en la lista
        recién leída. Lanza CambioExterno si ya no está o si el fichero no se puede leer.
        """
        try:
            self._recargar_si_ha_cambiado()
        except (modelo.ErrorDatos, OSError) as err:
            raise CambioExterno(f"No se ha cambiado nada, para no perder datos: el fichero {self.ruta} ha cambiado "
                                f"y tiene un problema.\n\n{err}\n\nCorrígelo y vuelve a intentarlo.") from None
        if evento is None or any(actual is evento for actual in self.eventos):
            return evento
        for actual in self.eventos:     # se ha vuelto a leer: el mismo evento es ahora otro objeto
            if actual == evento:
                return actual
        self.mostrar()
        raise CambioExterno("Este evento se ha cambiado o borrado desde otra ventana del calendario, así que no se "
                            "ha tocado. Ciérralo y mira cómo está ahora.\n\nSi quieres conservar lo que has "
                            "escrito aquí, pulsa «Guardar como nuevo».")

    def _persistir(self):
        # Antes del primer cambio de cada día, una copia de cómo estaban los datos (modelo.copia_del_dia).
        # Si la copia falla, se avisa pero el cambio se guarda igual.
        try:
            modelo.copia_del_dia(self.ruta, ahora().date())
        except OSError as err:
            messagebox.showwarning("Copia de seguridad",
                                   f"No se pudo hacer la copia de hoy en {modelo.carpeta_copias(self.ruta)}:\n"
                                   f"{err}\n\nEl cambio se guarda igualmente.", parent=self)
        try:
            modelo.guardar(self.eventos, self.ruta)
        except OSError as err:
            messagebox.showerror("Error al guardar", f"No se pudo escribir {self.ruta}:\n{err}", parent=self)
        else:
            self._firma = modelo.firma(self.ruta)
        self.mostrar()

    def acerca_de(self):
        return VentanaAcercaDe(self)


# --- formulario ---------------------------------------------------------------

class FormularioEvento(tk.Toplevel):
    """Diálogo modal para crear o editar un evento. Al guardar, pasa los datos a App.guardar_evento()."""

    def __init__(self, app: App, evento: Evento, es_nuevo: bool):
        super().__init__(app)
        self.app = app
        self.evento = evento
        self.es_nuevo = es_nuevo
        self.title("Nuevo evento" if es_nuevo else "Editar evento")
        self.resizable(False, False)
        self.transient(app)
        self.configure(bg=app.tema.fondo)
        suave = app.tema.texto_suave

        self.v_titulo = tk.StringVar(value=evento.titulo)
        self.v_fecha = tk.StringVar(value=evento.fecha)
        self.v_todo_el_dia = tk.BooleanVar(value=evento.todo_el_dia)
        self.v_inicio = tk.StringVar(value=evento.inicio or "")
        self.v_fin = tk.StringVar(value=evento.fin or "")
        self.v_color = tk.StringVar(value=evento.color)
        self.v_repetir = tk.StringVar(value=REPETIR_TEXTOS.get(evento.repetir, REPETIR_TEXTOS["no"]))
        self.v_mostrar_edad = tk.BooleanVar(value=evento.mostrar_edad)
        self.v_notas = tk.StringVar(value=evento.notas)

        cuerpo = ttk.Frame(self, padding=12)
        cuerpo.pack(fill="both", expand=True)
        cuerpo.columnconfigure(1, weight=1)

        def fila(r, etiqueta, widget):
            ttk.Label(cuerpo, text=etiqueta).grid(row=r, column=0, sticky="w", pady=3, padx=(0, 8))
            widget.grid(row=r, column=1, sticky="ew", pady=3)
            return widget

        entrada_titulo = fila(0, "Título", ttk.Entry(cuerpo, textvariable=self.v_titulo, width=34))
        fecha = ttk.Frame(cuerpo)
        ttk.Entry(fecha, textvariable=self.v_fecha, width=12).pack(side="left")
        ttk.Label(fecha, text="  (2026-12-23 o 23/12/2026)", foreground=suave).pack(side="left")
        fila(1, "Fecha", fecha)
        ttk.Checkbutton(cuerpo, text="Todo el día", variable=self.v_todo_el_dia,
                        command=self._alternar_horas).grid(row=2, column=1, sticky="w", pady=3)

        horas = ttk.Frame(cuerpo)
        self.e_inicio = ttk.Entry(horas, textvariable=self.v_inicio, width=7)
        self.e_fin = ttk.Entry(horas, textvariable=self.v_fin, width=7)
        self.e_inicio.pack(side="left")
        ttk.Label(horas, text=" a ").pack(side="left")
        self.e_fin.pack(side="left")
        ttk.Label(horas, text="  (HH:MM; el fin es opcional)", foreground=suave).pack(side="left")
        fila(3, "Horario", horas)

        fila(4, "Color", ttk.Combobox(cuerpo, textvariable=self.v_color, values=modelo.COLORES, state="readonly", width=10))
        # Semanal: el mismo día de la semana que la fecha; mensual: el mismo día del mes (o el último).
        self.c_repetir = fila(5, "Repetir", ttk.Combobox(cuerpo, textvariable=self.v_repetir, state="readonly",
                                                         values=list(REPETIR_TEXTOS.values()), width=12))
        self.c_repetir.bind("<<ComboboxSelected>>", lambda _e: self._alternar_edad())
        # Solo con "Cada año". Desmárcalo si no sabes el año de nacimiento: la edad saldría mal.
        self.c_mostrar_edad = ttk.Checkbutton(
            cuerpo, text="Mostrar la edad (años desde la fecha)", variable=self.v_mostrar_edad)
        self.c_mostrar_edad.grid(row=6, column=1, sticky="w", padx=(20, 0), pady=(0, 3))
        fila(7, "Notas", ttk.Entry(cuerpo, textvariable=self.v_notas))

        botones = ttk.Frame(cuerpo)
        botones.grid(row=8, column=0, columnspan=2, sticky="e", pady=(12, 0))
        if not es_nuevo:
            ttk.Button(botones, text="Borrar", command=self._borrar).pack(side="left", padx=(0, 16))
            # Crea un evento con lo que haya en el formulario y deja el original como estaba.
            ttk.Button(botones, text="Guardar como nuevo",
                       command=lambda: self._guardar(como_nuevo=True)).pack(side="left", padx=(0, 4))
        ttk.Button(botones, text="Cancelar", command=self.destroy).pack(side="left", padx=4)
        ttk.Button(botones, text="Guardar", command=self._guardar).pack(side="left")

        self._alternar_horas()
        self._alternar_edad()
        # Colocar el diálogo sobre la ventana principal, no en la esquina de la pantalla.
        self.update_idletasks()
        self.geometry(f"+{app.winfo_rootx() + app.px(80)}+{app.winfo_rooty() + app.px(60)}")
        self.bind("<Return>", lambda _e: self._guardar())
        self.bind("<Escape>", lambda _e: self.destroy())
        entrada_titulo.focus_set()
        self.grab_set()

    def _alternar_horas(self):
        estado = "disabled" if self.v_todo_el_dia.get() else "normal"
        self.e_inicio.config(state=estado)
        self.e_fin.config(state=estado)

    def _alternar_edad(self):
        anual = self.v_repetir.get() == REPETIR_TEXTOS["anual"]
        self.c_mostrar_edad.config(state="normal" if anual else "disabled")

    def _clave_repetir(self) -> str:
        """Texto del desplegable ("Cada mes") -> valor del JSON ("mensual")."""
        return {texto: clave for clave, texto in REPETIR_TEXTOS.items()}[self.v_repetir.get()]

    def _guardar(self, como_nuevo: bool = False):
        """Guarda los cambios en el evento. Con como_nuevo=True (solo al editar), añade un evento
        nuevo con los datos del formulario y el original no cambia."""
        todo_el_dia = self.v_todo_el_dia.get()
        try:
            candidato = Evento(
                titulo=self.v_titulo.get().strip(),
                fecha=modelo.leer_fecha(self.v_fecha.get()),
                todo_el_dia=todo_el_dia,
                inicio=None if todo_el_dia else (self.v_inicio.get().strip() or None),
                fin=None if todo_el_dia else (self.v_fin.get().strip() or None),
                color=self.v_color.get(),
                repetir=self._clave_repetir(),
                notas=self.v_notas.get().strip(),
                mostrar_edad=self.v_mostrar_edad.get(),
            )
            candidato.validar()   # también normaliza las horas ("9:00" -> "09:00")
        except ValueError as err:
            messagebox.showwarning("Revisa el evento", str(err), parent=self)
            return
        try:
            self.app.guardar_evento(candidato, None if self.es_nuevo or como_nuevo else self.evento)
        except CambioExterno as err:
            # El formulario sigue abierto: no se pierde lo escrito.
            messagebox.showwarning("No se ha guardado", str(err), parent=self)
            return
        self.destroy()

    def _borrar(self):
        if messagebox.askyesno("Borrar", f"¿Borrar «{self.evento.titulo}»?", parent=self):
            try:
                self.app.borrar_evento(self.evento)
            except CambioExterno as err:
                messagebox.showwarning("No se ha borrado", str(err), parent=self)
                return
            self.destroy()


# --- acerca de ------------------------------------------------------------------

class VentanaAcercaDe(tk.Toplevel):
    """Versión, enlace al repo, dónde están los datos y las copias, tema, atajos, licencia y versiones
    de Python y Tk (para saber qué falla si algo va mal en otro ordenador). Se abre con "?" o F1."""

    def __init__(self, app: App):
        super().__init__(app)
        self.title("Acerca de Mini calendario")
        self.resizable(False, False)
        self.transient(app)
        self.configure(bg=app.tema.fondo)

        cuerpo = ttk.Frame(self, padding=14)
        cuerpo.pack(fill="both", expand=True)
        ttk.Label(cuerpo, text=f"Mini calendario {VERSION}", font=FUENTE_TITULO).pack(anchor="w")
        self.enlace = ttk.Label(cuerpo, text=REPO_URL, foreground="#1a5fb4", cursor="hand2",
                                font=(*FUENTE, "underline"))
        self.enlace.pack(anchor="w", pady=(2, 12))
        self.enlace.bind("<Button-1>", lambda _e: webbrowser.open(REPO_URL))

        # Las rutas van en campos de solo lectura: así se pueden seleccionar y copiar.
        ruta = Path(app.ruta).resolve()
        self._ruta(cuerpo, "Tus datos (para una copia de seguridad, copia este fichero):", ruta)
        self._ruta(cuerpo, f"Copias automáticas (antes del primer cambio de cada día; las "
                           f"{modelo.COPIAS_A_CONSERVAR} últimas):", modelo.carpeta_copias(ruta))

        aspecto = ttk.Frame(cuerpo)
        aspecto.pack(anchor="w", pady=(10, 0))
        ttk.Label(aspecto, text="Aspecto", font=FUENTE_CABECERA).pack(side="left", padx=(0, 12))
        self.v_tema = tk.StringVar(value=next(clave for clave, tema in temas.TEMAS.items() if tema is app.tema))
        self.botones_tema = {}
        for clave, tema in temas.TEMAS.items():
            self.botones_tema[clave] = ttk.Radiobutton(aspecto, text=tema.nombre, value=clave, variable=self.v_tema,
                                                       command=lambda c=clave: app.cambiar_tema(c))
            self.botones_tema[clave].pack(side="left", padx=(0, 10))

        ttk.Label(cuerpo, text="Atajos de teclado", font=FUENTE_CABECERA).pack(anchor="w", pady=(10, 2))
        tabla = ttk.Frame(cuerpo)
        tabla.pack(anchor="w")
        for fila, (tecla, accion) in enumerate(ATAJOS_TEXTO):
            ttk.Label(tabla, text=tecla, font=FUENTE_CABECERA).grid(row=fila, column=0, sticky="w", padx=(0, 12))
            ttk.Label(tabla, text=accion).grid(row=fila, column=1, sticky="w")

        tk_version = app.tk.call("package", "provide", "Tk")
        ttk.Label(cuerpo, text=f"Licencia MIT  ·  Python {platform.python_version()}  ·  Tk {tk_version}",
                  foreground=app.tema.texto_suave).pack(anchor="w", pady=(12, 0))
        ttk.Button(cuerpo, text="Cerrar", command=self.destroy).pack(anchor="e", pady=(10, 0))

        self.update_idletasks()
        self.geometry(f"+{app.winfo_rootx() + app.px(80)}+{app.winfo_rooty() + app.px(60)}")
        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<F1>", lambda _e: self.destroy())
        self.focus_set()
        self.grab_set()

    @staticmethod
    def _ruta(padre, explicacion: str, ruta: Path) -> None:
        ttk.Label(padre, text=explicacion).pack(anchor="w")
        texto = str(ruta)
        campo = ttk.Entry(padre, width=max(40, min(70, len(texto) + 2)))
        campo.insert(0, texto)
        campo.configure(state="readonly")
        campo.pack(anchor="w", fill="x", pady=(2, 6))


def avisar_error_datos(ruta, err: Exception) -> None:
    """Ventana de error cuando eventos.json no se puede usar. Se ve aunque la app se abra con pythonw."""
    raiz = tk.Tk()
    raiz.withdraw()
    raiz.attributes("-topmost", True)   # que no quede escondida detrás de otras ventanas al iniciar sesión
    messagebox.showerror(
        "Mini calendario",
        f"No se puede abrir el calendario porque hay un problema en:\n{ruta}\n\n{err}\n\n"
        "Corrígelo (por ejemplo, en VS Code) y vuelve a abrir la app. Si no sabes cómo, en la carpeta "
        f"«{modelo.CARPETA_COPIAS}» están las copias de los últimos días. No se ha modificado nada.",
        parent=raiz)
    raiz.destroy()


def main(ruta=modelo.RUTA_POR_DEFECTO) -> None:
    try:
        app = App(ruta)
    except (modelo.ErrorDatos, OSError) as err:
        # OSError: el fichero existe pero Windows no deja leerlo (permisos, bloqueado por otro programa).
        avisar_error_datos(ruta, err)
        return
    app.mainloop()


if __name__ == "__main__":
    main()
