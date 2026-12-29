"""Tests de la GUI: vistas, navegación, casos extremos (muchos eventos, títulos largos) y formulario.

Se saltan automáticamente si no hay pantalla (p. ej. en un servidor Linux sin X).
En GitHub Actions corren en el runner de Windows, que sí tiene escritorio.
Ejecutar con:  python -m unittest -v
"""

import importlib.util
import platform
import shutil
import tempfile
import time as time_mod
import unittest
from datetime import date, datetime, time, timedelta
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest import mock

import modelo
import temas
from modelo import Evento

AQUI = Path(__file__).parent
TITULO_LARGO = ("Reunión de seguimiento del proyecto de análisis de datos con el equipo de "
                "bioinformática y revisión de los resultados preliminares del modelo")
PALABRA_LARGA = "Supercalifragilisticoespialidosamentelarguísimo"


def _cargar_calendario():
    # calendario.pyw no tiene extensión .py, así que no se puede hacer `import calendario`.
    spec = importlib.util.spec_from_loader("calendario", SourceFileLoader("calendario", str(AQUI / "calendario.pyw")))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _hay_pantalla() -> bool:
    try:
        import tkinter
        raiz = tkinter.Tk()
        raiz.destroy()
        return True
    except Exception:
        return False


def _todos(widget):
    """Todos los descendientes de un widget."""
    for hijo in widget.winfo_children():
        yield hijo
        yield from _todos(hijo)


@unittest.skipUnless(_hay_pantalla(), "no hay pantalla disponible para tkinter")
class TestGUI(unittest.TestCase):
    def setUp(self):
        self.cal = _cargar_calendario()
        # Las ventanas de aviso bloquearían los tests: se apuntan en self.avisos en lugar de abrirse.
        self.avisos = []
        self.responder = True      # lo que "contesta" a las preguntas de sí o no
        for tipo in ("showerror", "showwarning", "askyesno"):
            parche = mock.patch.object(self.cal.messagebox, tipo, self._aviso_falso(tipo))
            parche.start()
            self.addCleanup(parche.stop)
        self.tmp = tempfile.mkdtemp()
        self.ruta = Path(self.tmp) / "eventos.json"
        shutil.copy(AQUI / "eventos.ejemplo.json", self.ruta)
        self.app = self.cal.App(self.ruta)
        self.app.geometry("820x560")
        self.app.update()
        self.hoy = date.today()

    def tearDown(self):
        self.app.destroy()
        shutil.rmtree(self.tmp, ignore_errors=True)
        # Ningún test debe provocar un error inesperado (el que lo hace a propósito vacía la lista).
        self.assertEqual([a for a in self.avisos if a[1] == "Error inesperado"], [])

    # --- utilidades -----------------------------------------------------------

    def _aviso_falso(self, tipo):
        def aviso(titulo, mensaje, **_opciones):
            self.avisos.append((tipo, titulo, mensaje))
            return self.responder
        return aviso

    def _formulario(self):
        return [w for w in self.app.winfo_children() if isinstance(w, self.cal.FormularioEvento)][-1]

    def _mostrar(self, vista=None):
        self.app.mostrar(vista)
        self.app.update()

    def _paneles(self):
        return [h for h in self.app.contenido.winfo_children() if h.winfo_manager() == "grid"]

    def _textos(self, widget):
        return [w.cget("text") for w in _todos(widget) if w.winfo_class() == "Label"]

    def _anadir_eventos_hoy(self, n):
        for i in range(n):
            self.app.eventos.append(Evento(f"Evento de prueba {i}", self.hoy.isoformat(),
                                           todo_el_dia=False, inicio=f"{8 + i % 12:02d}:00",
                                           notas="Una nota bastante larga para ocupar espacio" if i % 2 else ""))

    def _celda_mes(self, dia):
        for c in self.app.contenido.winfo_children():
            if getattr(c, "dia", None) == dia:
                return c
        self.fail(f"no encuentro la celda del día {dia}")

    def _simular_ahora(self, momento):
        """Hace que la app crea que es `momento` (ver calendario.ahora). Devuelve una lista de un
        elemento para poder cambiar la hora a mitad del test."""
        reloj = [momento]
        self.cal.ahora = lambda: reloj[0]
        return reloj

    def _ejecutar_redibujo_programado(self):
        """Ejecuta ya lo que after() tiene programado para el redibujado (lo mismo que hará Tk a esa hora)."""
        pendientes = self.app.tk.splitlist(self.app.tk.call("after", "info"))
        self.assertIn(self.app._id_redibujo, pendientes, "no hay redibujado programado")
        script = self.app.tk.splitlist(self.app.tk.call("after", "info", self.app._id_redibujo))[0]
        self.app.tk.call(script)
        self.app.update()

    def _textos_ventana(self, ventana):
        """Textos de las etiquetas (tk y ttk) y de los campos de una ventana."""
        textos = []
        for w in _todos(ventana):
            if w.winfo_class() in ("Label", "TLabel"):
                textos.append(str(w.cget("text")))
            elif w.winfo_class() == "TEntry":
                textos.append(w.get())
        return textos

    def _filas_por_titulo(self, titulos):
        """{titulo: fila} de las filas de evento visibles (3 días, Día y Semana)."""
        filas = {}
        for f in _todos(self.app.contenido):
            if hasattr(f, "pasado"):
                texto = " ".join(self._textos(f))
                filas.update({t: f for t in titulos if t in texto})
        return filas

    # --- vistas y navegación ----------------------------------------------------

    def test_todas_las_vistas_se_dibujan(self):
        for vista in self.cal.VISTAS:
            self._mostrar(vista)
            self.assertTrue(self.app.contenido.winfo_children(), f"la vista {vista} está vacía")
        self.app.siguiente(); self.app.update()
        self.app.anterior(); self.app.update()

    def test_cambiar_de_vista_no_arrastra_la_rejilla(self):
        # Regresión v0.1.1: tras ver Mes (rejilla de 7 columnas), Día salía diminuto
        # porque el frame de contenido conservaba la configuración de filas/columnas de Mes.
        for anterior in ["mes", "semana", "tres"]:
            self._mostrar(anterior)
            self._mostrar("dia")
            c = self.app.contenido
            panel = self._paneles()[0]
            self.assertGreater(c.winfo_width(), 100)
            self.assertGreater(panel.winfo_width(), 0.9 * c.winfo_width(), f"Día estrecho después de {anterior}")
            self.assertGreater(panel.winfo_height(), 0.9 * c.winfo_height(), f"Día bajo después de {anterior}")

        self._mostrar("mes")
        self._mostrar("tres")
        c = self.app.contenido
        paneles = self._paneles()
        self.assertEqual(len(paneles), 3)
        self.assertGreater(sum(p.winfo_width() for p in paneles), 0.9 * c.winfo_width())
        self.assertTrue(all(p.winfo_height() > 0.9 * c.winfo_height() for p in paneles))

    def test_la_app_abre_en_tres_dias_desde_hoy(self):
        self.assertEqual(self.app.vista, "tres")
        self.assertEqual(self.app.fecha, self.hoy)
        textos = [self._textos(p) for p in self._paneles()]
        self.assertIn("Hoy", textos[0])
        self.assertIn("Mañana", textos[1])
        self.assertIn("Pasado mañana", textos[2])

    def test_tres_dias_se_mueve_de_dia_en_dia(self):
        self.app.siguiente(); self.app.update()
        self.assertEqual(self.app.vista, "tres")
        self.assertEqual(self.app.fecha, self.hoy + timedelta(days=1))
        self.assertIn("Mañana", self._textos(self._paneles()[0]))
        self.app.anterior(); self.app.anterior(); self.app.update()
        self.assertIn("Ayer", self._textos(self._paneles()[0]))

    def test_boton_hoy_vuelve_a_hoy_sin_cambiar_de_vista(self):
        # Antes: tras navegar a otro mes y volver a Inicio, Semana y Día seguían en ese otro mes.
        self._mostrar("mes")
        self.app.siguiente(); self.app.siguiente(); self.app.update()
        self.assertNotEqual(self.app.fecha.month, self.hoy.month)
        self.app.ir_a_hoy(); self.app.update()
        self.assertEqual(self.app.vista, "mes")
        self.assertEqual(self.app.fecha, self.hoy)
        self._mostrar("semana")
        # Se compara el texto completo: comprobar solo que aparece el número del lunes no
        # servía (si el lunes es día 2, 6, 20 o 26, "2026" ya lo contiene).
        lunes = modelo.inicio_semana(self.hoy)
        self.assertEqual(self.app.etiqueta_periodo.cget("text"),
                         self.cal.texto_rango(lunes, lunes + timedelta(days=6)))

    # --- casos extremos -----------------------------------------------------------

    def test_mes_muestra_solo_los_eventos_que_caben_y_cuenta_el_resto(self):
        self._anadir_eventos_hoy(12)
        visibles_por_tamano = []
        for tamano in ["700x450", "820x560", "1400x900"]:
            self.app.geometry(tamano)
            self._mostrar("mes")
            self.app.update()
            celda = self._celda_mes(self.hoy)
            total = len(celda.etiquetas)
            visibles = [e for e in celda.etiquetas if e.winfo_manager()]
            self.assertGreaterEqual(len(visibles), 1, tamano)
            for e in visibles:
                self.assertLessEqual(e.winfo_y() + e.winfo_height(), celda.winfo_height(),
                                     f"evento cortado en la celda del mes con la ventana a {tamano}")
            self.assertEqual(celda.mas.cget("text"), f"+{total - len(visibles)} más", tamano)
            self.assertTrue(celda.mas.winfo_ismapped(), f"'+N más' no visible a {tamano}")
            visibles_por_tamano.append(len(visibles))
        self.assertGreater(visibles_por_tamano[-1], visibles_por_tamano[0],
                           "con la ventana grande deberían verse más eventos por celda")

    def test_mes_sin_contador_si_caben_todos(self):
        # Sin los datos de ejemplo: tienen eventos que se repiten y alguno podría caer hoy.
        self.app.eventos.clear()
        self._anadir_eventos_hoy(1)
        self._mostrar("mes")
        celda = self._celda_mes(self.hoy)
        self.assertEqual(celda.mas.cget("text"), "")

    def test_muchos_eventos_activan_el_scroll(self):
        self._anadir_eventos_hoy(20)
        for vista in ["dia", "tres", "semana"]:
            self.app.fecha = self.hoy
            self._mostrar(vista)
            listas = [w for w in _todos(self.app.contenido) if isinstance(w, self.cal.ListaDesplazable)]
            con_barra = [l for l in listas if l.barra_visible]
            self.assertTrue(con_barra, f"sin barra de desplazamiento en {vista} con 20 eventos")
            antes = con_barra[0].canvas.yview()
            con_barra[0].desplazar(+3); self.app.update()
            self.assertGreater(con_barra[0].canvas.yview()[0], antes[0], f"el scroll no se mueve en {vista}")

    def test_pocos_eventos_no_muestran_barra(self):
        self._mostrar("dia")
        listas = [w for w in _todos(self.app.contenido) if isinstance(w, self.cal.ListaDesplazable)]
        self.assertFalse(any(l.barra_visible for l in listas))

    def test_titulos_largos_no_ensanchan_las_columnas(self):
        for titulo in (TITULO_LARGO, PALABRA_LARGA):
            self.app.eventos.append(Evento(titulo, self.hoy.isoformat(), notas=TITULO_LARGO))
        for vista in ["tres", "semana", "mes", "dia"]:
            self.app.fecha = self.hoy
            self._mostrar(vista)
            c = self.app.contenido
            for p in self._paneles():
                self.assertLessEqual(p.winfo_x() + p.winfo_width(), c.winfo_width() + 2,
                                     f"una columna se sale de la ventana en {vista}")
            for etiqueta in (w for w in _todos(c) if w.winfo_class() == "Label" and w.winfo_ismapped()):
                wl = int(float(str(etiqueta.cget("wraplength"))))
                if wl:
                    self.assertLessEqual(wl, etiqueta.winfo_width(), f"texto más ancho que su etiqueta en {vista}")

    def test_barra_superior_no_pierde_botones_con_ventana_minima(self):
        self.app.geometry(f"{self.app.px(640)}x{self.app.px(420)}")
        for vista in self.cal.VISTAS:
            self._mostrar(vista)
            barra = self.app.etiqueta_periodo.master
            for w in barra.winfo_children():
                if w is self.app.etiqueta_periodo:
                    continue
                self.assertLessEqual(w.winfo_x() + w.winfo_width(), barra.winfo_width() + 1,
                                     f"botón '{w.cget('text')}' cortado en {vista} con la ventana mínima")

    def test_rueda_sobre_widget_interno_de_tk_no_falla(self):
        # Regresión v0.3: con el desplegable de Color abierto, winfo_containing lanzaba
        # KeyError('popdown') porque esa lista es un widget interno de Tk.
        def containing(*_a):
            raise KeyError("popdown")
        self.app.winfo_containing = containing

        class Ev:
            x_root = y_root = 10
            num, delta = 5, 0
        self.app._rueda(Ev())   # no debe lanzar nada

    def test_json_roto_avisa_y_no_abre_la_app(self):
        roto = Path(self.tmp) / "roto.json"
        roto.write_text('{"eventos": [{"titulo": "Cena", "fecha": "2026-13-01"}]}', encoding="utf-8")
        with self.assertRaises(modelo.ErrorDatos):
            self.cal.App(roto)
        avisos = []
        original = self.cal.avisar_error_datos
        self.cal.avisar_error_datos = lambda ruta, err: avisos.append((ruta, str(err)))
        try:
            self.cal.main(roto)
        finally:
            self.cal.avisar_error_datos = original
        self.assertEqual(len(avisos), 1)
        self.assertIn("«Cena»", avisos[0][1])
        self.assertIn("2026-13-01", roto.read_text(encoding="utf-8"), "no debe modificar el fichero")

    # --- formulario -------------------------------------------------------------

    def test_horas_de_una_cifra_desde_el_formulario(self):
        self.app.nuevo_evento(self.hoy)
        form = self._formulario()
        form.v_titulo.set("A las nueve")
        form.v_todo_el_dia.set(False); form._alternar_horas()
        form.v_inicio.set("9:00"); form.v_fin.set("10:00")
        form._guardar(); self.app.update()
        guardado = next(e for e in modelo.cargar(self.ruta) if e.titulo == "A las nueve")
        self.assertEqual((guardado.inicio, guardado.fin), ("09:00", "10:00"))

    def test_casilla_mostrar_edad(self):
        # 32 años: múltiplo de 4, así la fecha también existe si hoy es 29 de febrero.
        nacimiento = self.hoy.replace(year=self.hoy.year - 32).isoformat()
        for titulo, mostrar in (("Cumple con edad", True), ("Cumple sin edad", False)):
            self.app.nuevo_evento(self.hoy)
            form = self._formulario()
            self.assertIn("disabled", form.c_mostrar_edad.state(), "con 'Repetir: No' no aplica")
            form.v_repetir.set("Cada mes"); form._alternar_edad()
            self.assertIn("disabled", form.c_mostrar_edad.state(), "con 'Cada mes' tampoco")
            form.v_repetir.set("Cada año"); form._alternar_edad()
            self.assertNotIn("disabled", form.c_mostrar_edad.state())
            form.v_titulo.set(titulo)
            form.v_fecha.set(nacimiento)
            form.v_mostrar_edad.set(mostrar)
            form._guardar(); self.app.update()
            guardado = next(e for e in modelo.cargar(self.ruta) if e.titulo == titulo)
            self.assertEqual(guardado.mostrar_edad, mostrar)
        self._mostrar("tres")
        textos = self._textos(self._paneles()[0])
        # Los dos casos: sin el primero, el test pasaría aunque la edad no saliera nunca.
        self.assertIn("Cumple con edad (32)", textos)
        self.assertIn("Cumple sin edad", textos)
        self.assertNotIn("Cumple sin edad (32)", textos)

    def test_fin_opcional_desde_el_formulario(self):
        # v0.3.2: ya se podía dejar el fin vacío, pero el formulario no lo decía.
        self.app.nuevo_evento(self.hoy)
        form = self._formulario()
        ayudas = [w.cget("text") for w in _todos(form) if w.winfo_class() == "TLabel"]
        self.assertTrue(any("el fin es opcional" in str(t) for t in ayudas), ayudas)
        form.v_titulo.set("Solo inicio")
        form.v_todo_el_dia.set(False); form._alternar_horas()
        form.v_inicio.set("9:00"); form.v_fin.set("")
        form._guardar(); self.app.update()
        guardado = next(e for e in modelo.cargar(self.ruta) if e.titulo == "Solo inicio")
        self.assertEqual((guardado.inicio, guardado.fin), ("09:00", None))
        self.app.fecha = self.hoy
        self._mostrar("dia")
        self.assertIn("09:00", self._textos(self._filas_por_titulo(["Solo inicio"])["Solo inicio"]))

    def test_repetir_desde_el_formulario(self):
        # v0.3.2: desplegable "Repetir" en lugar de la casilla "Se repite cada año".
        self.assertEqual(list(self.cal.REPETIR_TEXTOS), modelo.REPETICIONES)
        self.app.nuevo_evento(date(2026, 1, 31))
        form = self._formulario()
        self.assertEqual(form.v_repetir.get(), "No")
        self.assertEqual(list(self.app.tk.splitlist(form.c_repetir.cget("values"))),
                         list(self.cal.REPETIR_TEXTOS.values()))
        form.v_titulo.set("Alquiler")
        form.v_repetir.set("Cada mes")
        form._guardar(); self.app.update()
        guardado = next(e for e in modelo.cargar(self.ruta) if e.titulo == "Alquiler")
        self.assertEqual(guardado.repetir, "mensual")
        # Mes de febrero de 2026 (la cuadrícula va del lunes 26 de enero al domingo 1 de marzo):
        # sale el 31 de enero (su fecha) y el 28 de febrero (último día del mes), una vez cada uno.
        self.app.fecha = date(2026, 2, 10)
        self._mostrar("mes")
        dias = [c.dia for c in self.app.contenido.winfo_children()
                if hasattr(c, "etiquetas") and any(et.cget("text") == "Alquiler" for et in c.etiquetas)]
        self.assertEqual(dias, [date(2026, 1, 31), date(2026, 2, 28)])
        # Al editarlo, el desplegable muestra lo guardado.
        self.app.editar_evento(next(e for e in self.app.eventos if e.titulo == "Alquiler"))
        self.assertEqual(self._formulario().v_repetir.get(), "Cada mes")

    def test_eventos_pasados_en_gris(self):
        # v0.3.2: lo de días anteriores y lo de hoy que ya ha terminado se ve apagado.
        hoy, ayer, manana = self.hoy, self.hoy - timedelta(days=1), self.hoy + timedelta(days=1)
        self._simular_ahora(datetime.combine(hoy, time(12, 0)))
        self.app.eventos[:] = [
            Evento("Recado de ayer", ayer.isoformat(), color="amarillo"),
            Evento("Terminado", hoy.isoformat(), False, "09:00", "10:00", color="verde"),
            Evento("Sin fin", hoy.isoformat(), False, "11:00"),
            Evento("En curso", hoy.isoformat(), False, "11:00", "13:00"),
            Evento("Festivo", hoy.isoformat(), color="amarillo"),
            Evento("Recado de mañana", manana.isoformat()),
        ]
        pasados = {"Recado de ayer", "Terminado", "Sin fin"}
        titulos = [e.titulo for e in self.app.eventos]
        for vista, fecha in (("tres", ayer), ("dia", hoy), ("semana", hoy)):
            self.app.fecha = fecha
            self._mostrar(vista)
            filas = self._filas_por_titulo(titulos)
            self.assertIn("Terminado", filas, vista)
            for titulo, fila in filas.items():
                self.assertEqual(fila.pasado, titulo in pasados, f"{titulo} en {vista}")
                color_texto = {str(w.cget("fg")) for w in _todos(fila)
                               if w.winfo_class() == "Label" and titulo in str(w.cget("text"))}
                esperado = self.app.tema.texto_pasado if titulo in pasados else self.app.tema.texto
                self.assertEqual(color_texto, {esperado}, f"{titulo} en {vista}")
        # Mes: etiqueta con el color aclarado y texto gris; las demás, con su color.
        self.app.fecha = hoy
        self._mostrar("mes")
        for c in self.app.contenido.winfo_children():
            for et, e in zip(getattr(c, "etiquetas", []), modelo.eventos_del_dia(self.app.eventos, getattr(c, "dia", hoy))):
                color = self.app.tema.colores[e.color]
                if e.titulo in pasados:
                    esperado = (temas.aclarar(color), self.app.tema.texto_pasado_mes)
                else:
                    esperado = (color, temas.texto_sobre(color))
                self.assertEqual((str(et.cget("bg")), str(et.cget("fg"))), esperado, e.titulo)

    def test_redibujo_programado_al_terminar_un_evento(self):
        # v0.3.2: con la ventana abierta, el evento se apaga en cuanto termina (after()).
        reloj = self._simular_ahora(datetime.combine(self.hoy, time(10, 29, 30)))
        self.app.eventos[:] = [Evento("Dentista", self.hoy.isoformat(), False, "10:00", "10:30")]
        self.app.fecha = self.hoy
        self._mostrar("dia")
        self.assertEqual(self.app.ms_hasta_redibujo, 31_000)   # 30 s hasta las 10:30 + 1 s de margen
        primero = self.app._id_redibujo
        self.assertIn(primero, self.app.tk.splitlist(self.app.tk.call("after", "info")))
        self.assertFalse(self._filas_por_titulo(["Dentista"])["Dentista"].pasado)
        # Lo que hará after() a esa hora:
        reloj[0] = datetime.combine(self.hoy, time(10, 30, 1))
        self._ejecutar_redibujo_programado()
        self.assertTrue(self._filas_por_titulo(["Dentista"])["Dentista"].pasado)
        self.assertEqual(self.app.fecha, self.hoy, "un evento que termina no cambia la fecha de la vista")
        pendientes = self.app.tk.splitlist(self.app.tk.call("after", "info"))
        self.assertNotIn(primero, pendientes, "el redibujado anterior debe cancelarse")
        self.assertIn(self.app._id_redibujo, pendientes)
        # No queda nada más hoy: el siguiente es a medianoche.
        hasta_medianoche = datetime.combine(self.hoy + timedelta(days=1), time()) - reloj[0]
        self.assertEqual(self.app.ms_hasta_redibujo, int(hasta_medianoche.total_seconds() * 1000) + 1000)

    def test_cambio_de_dia_con_la_ventana_abierta(self):
        # v0.3.3: antes, pasada la medianoche (o al volver de una suspensión), la vista seguía en
        # el día anterior: en 3 días salía "Ayer | Hoy | Mañana".
        dia = date(2027, 1, 31)                       # último día del mes: en Mes cambia el mes
        siguiente = dia + timedelta(days=1)
        reloj = self._simular_ahora(datetime.combine(dia, time(23, 59, 30)))
        for vista, periodo in (("tres", self.cal.texto_rango(siguiente, siguiente + timedelta(days=2))),
                               ("dia", "Lunes 1 de febrero de 2027"),
                               ("mes", "Febrero 2027")):
            reloj[0] = datetime.combine(dia, time(23, 59, 30))
            self.app.fecha = dia
            self._mostrar(vista)
            self.assertEqual(self.app.ms_hasta_redibujo, 31_000, vista)   # medianoche + 1 s
            reloj[0] = datetime.combine(siguiente, time(0, 0, 1))
            self._ejecutar_redibujo_programado()
            self.assertEqual(self.app.fecha, siguiente, vista)
            self.assertEqual(self.app.etiqueta_periodo.cget("text"), periodo, vista)
        self._mostrar("tres")
        self.assertEqual([self._textos(p)[0] for p in self._paneles()], ["Hoy", "Mañana", "Pasado mañana"])
        # Si se había ido a otra fecha, se queda en ella.
        otra = dia + timedelta(days=10)
        reloj[0] = datetime.combine(dia, time(23, 59, 30))
        self.app.fecha = otra
        self._mostrar("tres")
        reloj[0] = datetime.combine(siguiente, time(0, 0, 1))
        self._ejecutar_redibujo_programado()
        self.assertEqual(self.app.fecha, otra)

    def test_al_volver_a_la_ventana_redibuja_si_el_redibujado_llega_tarde(self):
        # v0.3.3: por si el after() programado llega tarde (PC suspendido), al recibir el foco o
        # entrar el ratón se comprueba la hora y, si ya tocaba, se redibuja.
        self.assertTrue(self.app.bind("<FocusIn>") and self.app.bind("<Enter>"))
        dia = date(2027, 3, 10)
        reloj = self._simular_ahora(datetime.combine(dia, time(22, 0)))
        self.app.fecha = dia
        self._mostrar("tres")
        programado = self.app._id_redibujo
        self.app._al_volver(); self.app.update()          # aún no toca: no cambia nada
        self.assertEqual(self.app._id_redibujo, programado)
        self.assertEqual(self.app.fecha, dia)
        reloj[0] = datetime.combine(dia + timedelta(days=1), time(7, 30))   # 9 h y media después
        self.app._al_volver()
        self.app._al_volver()                              # un segundo evento no pide otro redibujado
        self.app.update()
        self.assertEqual(self.app.fecha, dia + timedelta(days=1))
        self.assertEqual([self._textos(p)[0] for p in self._paneles()], ["Hoy", "Mañana", "Pasado mañana"])
        pendientes = self.app.tk.splitlist(self.app.tk.call("after", "info"))
        self.assertNotIn(programado, pendientes, "el redibujado atrasado debe cancelarse")
        self.assertIn(self.app._id_redibujo, pendientes, "y programarse el siguiente")

    def test_colores_y_texto_legible_en_mes(self):
        # v0.3.2: en Mes, texto blanco u oscuro según cuál se lea mejor. Un evento de todo el día de
        # cada color hoy (nunca cuentan como pasados), con los dos temas.
        for clave, tema in temas.TEMAS.items():
            self.app.cambiar_tema(clave)
            self.app.eventos[:] = [Evento(f"Color {n}", self.hoy.isoformat(), color=n) for n in modelo.COLORES]
            self.app.fecha = self.hoy
            self._mostrar("mes")
            vistos = {}
            for et in self._celda_mes(self.hoy).etiquetas:
                nombre = et.cget("text").removeprefix("Color ")
                vistos[nombre] = (str(et.cget("bg")), str(et.cget("fg")))
            self.assertEqual(vistos, {n: (h, temas.texto_sobre(h)) for n, h in tema.colores.items()}, clave)

    def test_crear_editar_borrar_desde_formulario(self):
        self.app.nuevo_evento(self.hoy)
        form = self._formulario()
        form.v_titulo.set("Prueba GUI")
        form.v_todo_el_dia.set(False); form._alternar_horas()
        form.v_inicio.set("16:00"); form.v_fin.set("17:00")
        form.v_color.set("naranja")
        form._guardar(); self.app.update()
        self.assertIn("Prueba GUI", [e.titulo for e in modelo.cargar(self.ruta)])

        evento = next(e for e in self.app.eventos if e.titulo == "Prueba GUI")
        self.app.editar_evento(evento)
        form = self._formulario()
        form.v_titulo.set("Prueba editada")
        form._guardar(); self.app.update()
        self.assertIn("Prueba editada", [e.titulo for e in modelo.cargar(self.ruta)])

        self.app.borrar_evento(evento); self.app.update()
        self.assertNotIn("Prueba editada", [e.titulo for e in modelo.cargar(self.ruta)])

    def test_guardar_como_nuevo(self):
        # v0.3.3: botón en el formulario de edición que crea otro evento y deja el original igual.
        self.app.nuevo_evento(self.hoy)
        form = self._formulario()
        nombres = [w.cget("text") for w in _todos(form) if w.winfo_class() == "TButton"]
        self.assertNotIn("Guardar como nuevo", nombres, "al crear un evento no tiene sentido")
        form.destroy()

        original = next(e for e in self.app.eventos if e.titulo == "Dentista")
        self.app.editar_evento(original)
        form = self._formulario()
        form.v_fecha.set("2026-11-23")
        form.v_inicio.set("9:00"); form.v_fin.set("9:30")
        boton = next(w for w in _todos(form) if w.winfo_class() == "TButton" and w.cget("text") == "Guardar como nuevo")
        boton.invoke(); self.app.update()
        dentistas = sorted((e.fecha, e.inicio, e.fin) for e in modelo.cargar(self.ruta) if e.titulo == "Dentista")
        self.assertEqual(dentistas, [("2026-11-16", "10:00", "10:30"), ("2026-11-23", "09:00", "09:30")])
        self.assertEqual((original.fecha, original.inicio), ("2026-11-16", "10:00"))
        self.assertEqual(len([e for e in self.app.eventos if e.titulo == "Dentista"]), 2)

    def test_copia_antes_del_primer_cambio_del_dia(self):
        # v0.3.3: al guardar, antes se copia eventos.json en copias/ (una vez al día).
        antes = self.ruta.read_text(encoding="utf-8")
        hoy = date(2027, 5, 3)
        self._simular_ahora(datetime.combine(hoy, time(9, 0)))
        self.app.eventos.append(Evento("Primero", hoy.isoformat()))
        self.app._persistir()
        self.app.eventos.append(Evento("Segundo", hoy.isoformat()))
        self.app._persistir()
        copias = list((Path(self.tmp) / "copias").iterdir())
        self.assertEqual([c.name for c in copias], ["eventos-2027-05-03.json"])
        self.assertEqual(copias[0].read_text(encoding="utf-8"), antes, "la copia es de antes del primer cambio")
        self.assertIn("Segundo", [e.titulo for e in modelo.cargar(self.ruta)])

    def test_si_la_copia_falla_avisa_y_guarda_igual(self):
        (Path(self.tmp) / "copias").write_text("un fichero donde debería ir la carpeta", encoding="utf-8")
        self.app.eventos.append(Evento("Se guarda", self.hoy.isoformat()))
        self.app._persistir()
        self.assertEqual([a[:2] for a in self.avisos], [("showwarning", "Copia de seguridad")])
        self.assertIn("Se guarda", [e.titulo for e in modelo.cargar(self.ruta)])

    def test_version_en_el_titulo(self):
        # v0.3.3
        self.assertRegex(self.cal.VERSION, r"^\d+\.\d+\.\d+$")
        self.assertEqual(self.app.title(), f"Mini calendario {self.cal.VERSION}")

    def test_acerca_de(self):
        # v0.3.3: se abre con el botón "?" de la barra superior y con F1.
        barra = self.app.etiqueta_periodo.master
        boton = [w for w in barra.winfo_children() if w.winfo_class() == "TButton" and w.cget("text") == "?"]
        self.assertEqual(len(boton), 1)
        self.assertTrue(self.app.bind("<F1>"))
        for abrir in (boton[0].invoke, self.app.atajos["<F1>"]):
            abrir(); self.app.update()
            ventanas = [w for w in self.app.winfo_children() if isinstance(w, self.cal.VentanaAcercaDe)]
            self.assertEqual(len(ventanas), 1)
            textos = "\n".join(self._textos_ventana(ventanas[0]))
            for dato in (f"Mini calendario {self.cal.VERSION}", self.cal.REPO_URL, str(self.ruta.resolve()),
                         str(modelo.carpeta_copias(self.ruta.resolve())), "MIT",
                         f"Python {platform.python_version()}",
                         f"Tk {self.app.tk.call('package', 'provide', 'Tk')}"):
                self.assertIn(dato, textos)
            for tecla, accion in self.cal.ATAJOS_TEXTO:
                self.assertIn(tecla, textos)
                self.assertIn(accion, textos)
            ventanas[0].destroy(); self.app.update()

    def test_atajos_de_teclado(self):
        # v0.3.3: h = Hoy; 1-4 = las cuatro vistas (además de los que ya había).
        for secuencia in ("<Escape>", "<Left>", "<Right>", "<n>", "<N>", "<h>", "<H>", "<F1>",
                          "<Key-1>", "<Key-2>", "<Key-3>", "<Key-4>"):
            self.assertIn(secuencia, self.app.atajos)
            self.assertTrue(self.app.bind(secuencia), f"{secuencia} sin enlazar")
        for i, vista in enumerate(self.cal.VISTAS, start=1):
            self.app.atajos[f"<Key-{i}>"](); self.app.update()
            self.assertEqual((self.app.vista, self.app.var_vista.get()), (vista, vista))
        self.app.atajos["<Right>"](); self.app.atajos["<Right>"](); self.app.update()
        self.assertNotEqual(self.app.fecha, self.hoy)
        self.app.atajos["<h>"](); self.app.update()
        self.assertEqual((self.app.fecha, self.app.vista), (self.hoy, "mes"))
        # v1.0.0: con Bloq Mayús, Tk recibe "H" y "N"; tienen que hacer lo mismo.
        self.assertEqual(self.app.atajos["<H>"], self.app.atajos["<h>"])
        self.assertEqual(self.app.atajos["<N>"], self.app.atajos["<n>"])

    def test_evento_invalido_no_se_guarda(self):
        self.app.nuevo_evento(self.hoy)
        form = self._formulario()
        form.v_titulo.set("Mala"); form.v_todo_el_dia.set(False); form.v_inicio.set("25:99")
        form._guardar()
        form.destroy()
        self.assertEqual([a[:2] for a in self.avisos], [("showwarning", "Revisa el evento")])
        self.assertNotIn("Mala", [e.titulo for e in self.app.eventos])

    # --- v1.0.0: datos cambiados por fuera (dos ventanas, edición a mano) ------------

    def _titulos_guardados(self):
        return [e.titulo for e in modelo.cargar(self.ruta)]

    def _otra_ventana(self):
        otra = self.cal.App(self.ruta)
        self.addCleanup(otra.destroy)
        otra.update()
        return otra

    def test_dos_ventanas_no_se_pisan(self):
        # Hasta la v0.3.3, la última ventana que guardaba borraba lo añadido en la otra, sin avisar.
        original = next(e for e in self.app.eventos if e.titulo == "Gimnasio")
        borrado = next(e for e in self.app.eventos if e.titulo == "Pagar recibos")
        antes = len(self.app.eventos)
        otra = self._otra_ventana()
        otra.guardar_evento(Evento("Añadido en la otra", self.hoy.isoformat()))
        # Nuevo, editado y borrado, cada uno después de un cambio en la otra ventana.
        self.app.guardar_evento(Evento("Añadido en esta", self.hoy.isoformat()))
        otra.guardar_evento(Evento("Otro más en la otra", self.hoy.isoformat()))
        self.app.guardar_evento(Evento("Piscina", original.fecha), original)
        otra.guardar_evento(Evento("Y otro", self.hoy.isoformat()))
        self.app.borrar_evento(borrado)
        titulos = self._titulos_guardados()
        for titulo in ("Añadido en la otra", "Añadido en esta", "Otro más en la otra", "Piscina", "Y otro"):
            self.assertEqual(titulos.count(titulo), 1, titulo)
        self.assertNotIn("Gimnasio", titulos)
        self.assertNotIn("Pagar recibos", titulos)
        self.assertEqual(len(titulos), antes + 4 - 1)
        self.assertEqual(self.avisos, [])

    def test_mismo_evento_cambiado_en_las_dos_ventanas(self):
        # No se puede saber cuál vale: avisa, no guarda y deja el formulario abierto con lo escrito.
        otra = self._otra_ventana()
        self.app.editar_evento(next(e for e in self.app.eventos if e.titulo == "Dentista"))
        form = self._formulario()
        form.v_titulo.set("Dentista (cambiado aquí)")
        en_otra = next(e for e in otra.eventos if e.titulo == "Dentista")
        otra.guardar_evento(Evento("Dentista (cambiado en la otra)", en_otra.fecha), en_otra)
        for _ in range(2):      # insistir tampoco lo guarda a medias ni en silencio
            form._guardar(); self.app.update()
            self.assertTrue(form.winfo_exists())
        self.assertEqual([a[:2] for a in self.avisos], [("showwarning", "No se ha guardado")] * 2)
        self.assertIn("Dentista (cambiado en la otra)", self._titulos_guardados())
        self.assertNotIn("Dentista (cambiado aquí)", self._titulos_guardados())
        form._borrar()          # borrarlo, lo mismo
        self.assertEqual(self.avisos[-1][:2], ("showwarning", "No se ha borrado"))
        self.assertTrue(form.winfo_exists())
        form._guardar(como_nuevo=True); self.app.update()     # la salida que propone el aviso
        self.assertFalse(form.winfo_exists())
        titulos = self._titulos_guardados()
        self.assertIn("Dentista (cambiado aquí)", titulos)
        self.assertIn("Dentista (cambiado en la otra)", titulos)

    def test_al_volver_a_la_ventana_se_ven_los_cambios_de_fuera(self):
        programado = self.app._id_redibujo
        self.app._al_volver(); self.app.update()               # sin cambios: ni recarga ni redibuja
        self.assertEqual(self.app._id_redibujo, programado)
        otra = self._otra_ventana()
        otra.guardar_evento(Evento("Desde la otra", self.hoy.isoformat()))
        # Con un formulario abierto no se recarga (el formulario apunta a un evento de la lista).
        self.app.nuevo_evento(self.hoy); self.app.update()
        self.app._al_volver(); self.app.update()
        self.assertNotIn("Desde la otra", [e.titulo for e in self.app.eventos])
        self._formulario().destroy(); self.app.update()
        self.app._al_volver(); self.app._al_volver(); self.app.update()
        self.assertIn("Desde la otra", " ".join(self._textos(self.app.contenido)))

    def test_fichero_roto_por_fuera_no_se_sobrescribe(self):
        # Una edición a mano a medias con la app abierta: no se guarda encima y no se pierde lo escrito.
        self.ruta.write_text('{"eventos": [{"titulo": "A medias", ', encoding="utf-8")
        roto = self.ruta.read_text(encoding="utf-8")
        self.app._al_volver(); self.app.update()
        self.assertEqual(self.avisos, [], "al volver no molesta; sigue viéndose lo que había")
        self.assertTrue(self.app.eventos)
        self.app.nuevo_evento(self.hoy)
        form = self._formulario()
        form.v_titulo.set("Importante")
        form._guardar(); self.app.update()
        self.assertEqual([a[:2] for a in self.avisos], [("showwarning", "No se ha guardado")])
        self.assertIn("línea 1", self.avisos[0][2])
        self.assertEqual(self.ruta.read_text(encoding="utf-8"), roto)
        self.assertTrue(form.winfo_exists())
        # Arreglado el fichero, el mismo formulario guarda sin perder lo que haya en él.
        modelo.guardar([Evento("Arreglado a mano", self.hoy.isoformat())], self.ruta)
        form._guardar(); self.app.update()
        self.assertEqual(sorted(self._titulos_guardados()), ["Arreglado a mano", "Importante"])

    def test_si_el_fichero_desaparece_no_se_pierde_lo_que_hay_abierto(self):
        cuantos = len(self.app.eventos)
        self.ruta.unlink()
        self.app._al_volver(); self.app.update()
        self.app.guardar_evento(Evento("Nuevo", self.hoy.isoformat()))
        self.assertEqual(len(self._titulos_guardados()), cuantos + 1)

    # --- v1.0.0: fallos que con pythonw no se veían -----------------------------------

    def test_fichero_que_no_se_puede_leer_avisa_y_no_abre(self):
        # Con pythonw, un OSError al abrir (permisos, bloqueado) dejaba la app sin abrir y sin avisar.
        carpeta = Path(self.tmp) / "no_es_un_fichero.json"
        carpeta.mkdir()
        self.cal.main(carpeta)
        self.assertEqual([a[0] for a in self.avisos], ["showerror"])
        self.assertIn(str(carpeta), self.avisos[0][2])

    def test_error_inesperado_avisa_una_vez(self):
        def falla():
            raise RuntimeError("fallo de prueba")
        with mock.patch("sys.stderr", None):        # como con pythonw
            for _ in range(3):
                self.app.after(1, falla)
                time_mod.sleep(0.01)
                self.app.update()
        inesperados = [a for a in self.avisos if a[1] == "Error inesperado"]
        self.assertEqual(len(inesperados), 1)
        self.assertIn("RuntimeError: fallo de prueba", inesperados[0][2])
        self.assertIn("test_gui.py, línea", inesperados[0][2])
        self.avisos.clear()

    # --- v1.0.0: fecha escrita como 23/12/2026 ------------------------------------------

    def test_fecha_con_el_dia_primero_desde_el_formulario(self):
        self.app.nuevo_evento(date(2026, 12, 23))
        form = self._formulario()
        self.assertEqual(form.v_fecha.get(), "2026-12-23")
        form.v_titulo.set("Reyes")
        form.v_fecha.set("6/1/2027")
        form._guardar(); self.app.update()
        self.assertEqual(next(e for e in modelo.cargar(self.ruta) if e.titulo == "Reyes").fecha, "2027-01-06")
        self.app.nuevo_evento(self.hoy)
        form = self._formulario()
        form.v_titulo.set("Imposible")
        form.v_fecha.set("31/02/2027")
        form._guardar()
        self.assertTrue(form.winfo_exists())
        self.assertIn("31/02/2027", self.avisos[-1][2])
        self.assertNotIn("Imposible", self._titulos_guardados())

    # --- v1.0.0: temas -------------------------------------------------------------------

    def _imagenes_a_la_vista(self):
        return [str(w.cget("image")) for w in _todos(self.app.contenido)
                if w.winfo_class() == "Label" and str(w.cget("image"))]

    def test_tema_de_gatos_se_elige_en_acerca_de_y_se_recuerda(self):
        self.assertIs(self.app.tema, temas.TEMAS["normal"])
        self.assertFalse(modelo.ruta_config(self.ruta).exists())
        self.app.vista, self.app.fecha = "semana", self.hoy + timedelta(days=30)
        self._mostrar()
        ventana = self.app.acerca_de(); self.app.update()
        self.assertEqual({c: b.cget("text") for c, b in ventana.botones_tema.items()},
                         {"normal": "Normal", "gatos": "Gatos"})
        ventana.botones_tema["gatos"].invoke(); self.app.update()
        self.assertIs(self.app.tema, temas.TEMAS["gatos"])
        self.assertEqual((self.app.vista, self.app.fecha), ("semana", self.hoy + timedelta(days=30)))
        self.assertEqual(str(self.app.cget("bg")), temas.TEMAS["gatos"].fondo)
        # La barra se ha vuelto a crear y sigue encima del contenido.
        self.assertLess(self.app.barra.winfo_y(), self.app.contenido.winfo_y())
        ventana.destroy()
        otra = self._otra_ventana()
        self.assertIs(otra.tema, temas.TEMAS["gatos"], "al volver a abrir, sigue el mismo tema")
        # Y de vuelta al normal, con los colores de siempre también en los widgets ttk.
        self.app.cambiar_tema("normal"); self.app.update()
        self.assertEqual(modelo.cargar_config(self.ruta), {"tema": "normal"})
        estilo = self.cal.ttk.Style(self.app)
        for clase, fondo in self.app._fondos_ttk.items():
            self.assertEqual(str(estilo.lookup(clase, "background")), fondo, clase)

    def test_config_editada_a_mano_con_un_tema_que_no_existe(self):
        for valor in ("oscuro", ["gatos"], None, 3):
            modelo.guardar_config({"tema": valor}, self.ruta)
            otra = self._otra_ventana()
            self.assertIs(otra.tema, temas.TEMAS["normal"], repr(valor))
            ventana = otra.acerca_de()
            self.assertEqual(ventana.v_tema.get(), "normal")
            ventana.destroy()       # solo puede haber una ventana modal a la vez

    def test_gatos_en_los_dias_sin_eventos_y_huella_en_hoy(self):
        self.app.eventos[:] = [Evento("Algo", self.hoy.isoformat())]
        for clave, gatos in (("normal", False), ("gatos", True)):
            self.app.cambiar_tema(clave)
            for vista, vacios in (("tres", 2), ("semana", 6), ("mes", 0), ("dia", 0)):
                self.app.fecha = self.hoy
                self._mostrar(vista)
                # En Día la cabecera no lleva el nombre del día: ahí no hay sitio para la huella.
                esperadas = (vacios + (vista != "dia")) if gatos else 0
                self.assertEqual(len(self._imagenes_a_la_vista()), esperadas, f"{vista}, tema {clave}")
        self.app.fecha = self.hoy + timedelta(days=1)       # un día vacío en Día
        self._mostrar("dia")
        self.assertEqual(len(self._imagenes_a_la_vista()), 1)

    def test_tema_de_gatos_con_la_ventana_minima(self):
        self.app.cambiar_tema("gatos")
        self.app.geometry(f"{self.app.px(640)}x{self.app.px(420)}")
        for vista in self.cal.VISTAS:
            for eventos in ([], [Evento(PALABRA_LARGA, self.hoy.isoformat(), notas=TITULO_LARGO)] * 15):
                self.app.eventos[:] = eventos
                self.app.fecha = self.hoy
                self._mostrar(vista)
                c = self.app.contenido
                for p in self._paneles():
                    self.assertLessEqual(p.winfo_x() + p.winfo_width(), c.winfo_width() + 2, vista)
                if not eventos:
                    listas = [w for w in _todos(c) if isinstance(w, self.cal.ListaDesplazable)]
                    self.assertFalse(any(l.barra_visible for l in listas), f"el gato no cabe en {vista}")
                for w in self.app.barra.winfo_children():
                    if w is not self.app.etiqueta_periodo:
                        self.assertLessEqual(w.winfo_x() + w.winfo_width(), self.app.barra.winfo_width() + 1, vista)

    def test_sin_los_dibujos_el_tema_de_gatos_funciona_igual(self):
        with mock.patch.object(self.cal, "CARPETA_IMG", Path(self.tmp) / "no_existe"):
            self.app.cambiar_tema("gatos")
            for vista in self.cal.VISTAS:
                self._mostrar(vista)
                self.assertEqual(self._imagenes_a_la_vista(), [])

    def test_si_no_se_puede_guardar_el_tema_avisa_y_lo_usa_igual(self):
        modelo.ruta_config(self.ruta).mkdir()
        self.app.cambiar_tema("gatos")
        self.assertEqual([a[:2] for a in self.avisos], [("showwarning", "Aspecto")])
        self.assertIs(self.app.tema, temas.TEMAS["gatos"])


if __name__ == "__main__":
    unittest.main()
