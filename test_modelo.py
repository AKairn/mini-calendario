"""Tests del modelo. Ejecutar con:  python -m unittest -v"""

import codecs
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

import modelo
from modelo import Evento

AQUI = Path(__file__).parent


class TestEvento(unittest.TestCase):
    def test_evento_normal_solo_en_su_fecha(self):
        e = Evento("Dentista", "2026-11-17", todo_el_dia=False, inicio="10:00", fin="10:30")
        self.assertTrue(e.ocurre_en(date(2026, 11, 17)))
        self.assertFalse(e.ocurre_en(date(2026, 11, 18)))
        self.assertFalse(e.ocurre_en(date(2027, 11, 17)))

    def test_evento_anual_se_repite(self):
        e = Evento("Cumple Bestie", "1990-03-14", repetir="anual")
        self.assertTrue(e.ocurre_en(date(2026, 3, 14)))
        self.assertTrue(e.ocurre_en(date(2030, 3, 14)))
        self.assertFalse(e.ocurre_en(date(2026, 3, 15)))
        self.assertFalse(e.ocurre_en(date(1989, 3, 14)))  # antes de nacer no
        self.assertEqual(e.anios(date(2026, 3, 14)), 36)

    def test_anual_29_febrero(self):
        e = Evento("Bisiesto", "2000-02-29", repetir="anual")
        self.assertTrue(e.ocurre_en(date(2024, 2, 29)))
        self.assertTrue(e.ocurre_en(date(2026, 2, 28)))
        self.assertFalse(e.ocurre_en(date(2024, 2, 28)))
        # Antes de nacer tampoco: hasta la v0.3.1 salía el 28 de febrero de 1999.
        self.assertFalse(e.ocurre_en(date(1999, 2, 28)))

    def test_repeticion_diaria(self):
        e = Evento("Pastilla", "2026-11-25", repetir="diaria")
        self.assertFalse(e.ocurre_en(date(2026, 11, 24)))   # antes de empezar no
        for dia in (date(2026, 11, 25), date(2026, 11, 26), date(2027, 2, 28)):
            self.assertTrue(e.ocurre_en(dia), dia)

    def test_repeticion_semanal(self):
        e = Evento("Clase de japonés", "2026-11-17", repetir="semanal")   # martes
        for dia in (date(2026, 11, 17), date(2026, 11, 24), date(2027, 1, 5)):
            self.assertTrue(e.ocurre_en(dia), dia)
        self.assertFalse(e.ocurre_en(date(2026, 11, 18)))
        self.assertFalse(e.ocurre_en(date(2026, 11, 10)))   # martes, pero antes de empezar

    def test_repeticion_mensual(self):
        e = Evento("Copia de seguridad", "2026-11-01", repetir="mensual")
        for dia in (date(2026, 11, 1), date(2026, 12, 1), date(2027, 2, 1)):
            self.assertTrue(e.ocurre_en(dia), dia)
        self.assertFalse(e.ocurre_en(date(2026, 12, 2)))
        self.assertFalse(e.ocurre_en(date(2026, 10, 1)))    # antes de empezar

    def test_mensual_en_meses_cortos_cae_el_ultimo_dia(self):
        # Como los cumpleaños del 29 de febrero: si el mes no tiene ese día, el último del mes.
        e = Evento("Alquiler", "2026-01-31", repetir="mensual")
        for (anio, mes), dia in {(2026, 2): 28, (2028, 2): 29, (2026, 4): 30, (2026, 3): 31}.items():
            self.assertTrue(e.ocurre_en(date(anio, mes, dia)), f"{anio}-{mes}-{dia}")
            self.assertFalse(e.ocurre_en(date(anio, mes, dia - 1)), f"{anio}-{mes}-{dia - 1}")
        # Un 30 sale el 30 en marzo (no también el 31) y el 28 en febrero.
        e = Evento("Recibo", "2026-01-30", repetir="mensual")
        self.assertTrue(e.ocurre_en(date(2026, 3, 30)))
        self.assertFalse(e.ocurre_en(date(2026, 3, 31)))
        self.assertTrue(e.ocurre_en(date(2026, 2, 28)))

    def test_hora_texto(self):
        self.assertEqual(Evento("A", "2026-01-01").hora_texto(), "Todo el día")
        self.assertEqual(Evento("A", "2026-01-01", False, "09:00", "10:00").hora_texto(), "09:00–10:00")
        self.assertEqual(Evento("A", "2026-01-01", False, "09:00").hora_texto(), "09:00")

    def test_validar(self):
        Evento("Ok", "2026-01-01").validar()
        Evento("Ok", "2026-01-01", False, "09:00", "10:00").validar()
        with self.assertRaises(ValueError):
            Evento("", "2026-01-01").validar()
        with self.assertRaises(ValueError):
            Evento("X", "01/01/2026").validar()
        with self.assertRaises(ValueError):
            Evento("X", "2026-01-01", False, None).validar()
        with self.assertRaises(ValueError):
            Evento("X", "2026-01-01", False, "9h").validar()
        with self.assertRaises(ValueError):
            Evento("X", "2026-01-01", False, "10:00", "09:00").validar()
        with self.assertRaises(ValueError):
            Evento("X", "2026-01-01", color="fucsia").validar()

    def test_validar_normaliza_horas_de_una_cifra(self):
        # Regresión v0.3: "9:00"-"10:00" daba "fin anterior al inicio" porque se comparaba texto.
        e = Evento("X", "2026-01-01", False, "9:00", "10:00")
        e.validar()
        self.assertEqual((e.inicio, e.fin), ("09:00", "10:00"))
        e = Evento("X", "2026-01-01", False, " 9:5 ", "9:30")
        e.validar()
        self.assertEqual((e.inicio, e.fin), ("09:05", "09:30"))
        with self.assertRaises(ValueError):
            Evento("X", "2026-01-01", False, "10:00", "9:00").validar()

    def test_validar_normaliza_la_fecha(self):
        # Desde Python 3.11 fromisoformat acepta "20261121"; se guarda siempre con guiones.
        e = Evento("X", "2026-11-21")
        e.validar()
        self.assertEqual(e.fecha, "2026-11-21")
        for mala in ("2026-13-01", "2026-02-30", "21/11/2026", "", None):
            with self.assertRaises(ValueError, msg=repr(mala)):
                Evento("X", mala).validar()

    def test_leer_fecha(self):
        # v1.0.0: el formulario acepta también la fecha con el día primero.
        for texto in ("23/12/2026", " 23/12/2026 ", "23-12-2026", "23.12.2026", "23 / 12 / 2026", "2026-12-23"):
            self.assertEqual(modelo.leer_fecha(texto), "2026-12-23", texto)
        self.assertEqual(modelo.leer_fecha("3/1/2027"), "2027-01-03")      # 3 de enero, no 1 de marzo
        self.assertEqual(modelo.leer_fecha("29/02/2028"), "2028-02-29")
        for mala in ("31/02/2026", "29/02/2027", "12/23/2026", "23/12/26", "23/12", "0/1/2026", "hoy", ""):
            with self.assertRaises(ValueError, msg=mala) as ctx:
                modelo.leer_fecha(mala)
            self.assertIn(f"'{mala}'", str(ctx.exception))
            self.assertIn("23/12/2026", str(ctx.exception))

    def test_validar_todo_el_dia_borra_las_horas(self):
        # Regresión v0.3.2: una hora que no es texto en un evento de todo el día (solo editando a
        # mano) hacía saltar TypeError al ordenar: la app no abría o no guardaba, sin avisar.
        e = Evento("Puente", "2026-11-21", inicio=9, fin="10:00")
        e.validar()
        self.assertEqual((e.inicio, e.fin), (None, None))

    def test_validar_repetir(self):
        for valor in modelo.REPETICIONES:
            Evento("X", "2026-01-01", repetir=valor).validar()
        for malo in ("Cada mes", "mensualmente", "Anual", "", None, True):
            with self.assertRaises(ValueError, msg=repr(malo)) as ctx:
                Evento("X", "2026-01-01", repetir=malo).validar()
            self.assertIn('"repetir"', str(ctx.exception))

    def test_mostrar_edad(self):
        dia = date(2026, 3, 14)
        self.assertEqual(Evento("A", "1990-03-14", repetir="anual").anios(dia), 36)
        self.assertIsNone(Evento("A", "1990-03-14", repetir="anual", mostrar_edad=False).anios(dia))
        self.assertIsNone(Evento("A", "1990-03-14").anios(dia))
        self.assertIsNone(Evento("A", "1990-03-14", repetir="mensual").anios(dia))

    def test_validar_exige_booleanos(self):
        # Regresión v0.3.1: "anual": "false" (con comillas) se tomaba como verdadero y el evento
        # se repetía cada año sin avisar. "anual" ya no existe (ver test_cargar_formato_antiguo).
        for campo in ("todo_el_dia", "mostrar_edad"):
            for malo in ("false", "true", "", 0, 1, None):
                with self.assertRaises(ValueError, msg=f"{campo}={malo!r}") as ctx:
                    Evento("X", "2026-01-01", **{campo: malo}).validar()
                self.assertIn(f'"{campo}"', str(ctx.exception))

    def test_ha_terminado(self):
        ahora = datetime(2026, 11, 25, 12, 0)
        hoy, ayer, manana = date(2026, 11, 25), date(2026, 11, 24), date(2026, 11, 26)
        acaba_ahora = Evento("Dentista", "2026-11-25", False, "10:00", "12:00")
        sin_fin = Evento("Llamar", "2026-11-25", False, "11:59")
        en_curso = Evento("Reunión", "2026-11-25", False, "11:00", "13:00")
        mas_tarde = Evento("Cena", "2026-11-25", False, "21:00", "23:00")
        todo_el_dia = Evento("Festivo", "2026-11-25")
        self.assertTrue(acaba_ahora.ha_terminado(hoy, ahora))
        self.assertTrue(sin_fin.ha_terminado(hoy, ahora))        # sin fin cuenta la hora de inicio
        self.assertFalse(en_curso.ha_terminado(hoy, ahora))
        self.assertFalse(mas_tarde.ha_terminado(hoy, ahora))
        self.assertFalse(todo_el_dia.ha_terminado(hoy, ahora))   # lo de todo el día de hoy, nunca
        self.assertTrue(todo_el_dia.ha_terminado(ayer, ahora))   # lo de días anteriores, siempre
        self.assertTrue(mas_tarde.ha_terminado(ayer, ahora))
        self.assertFalse(acaba_ahora.ha_terminado(manana, ahora))


class TestPersistencia(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ruta = Path(self.tmp.name) / "eventos.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_cargar_sin_fichero_devuelve_lista_vacia(self):
        self.assertEqual(modelo.cargar(self.ruta), [])

    def test_guardar_y_cargar_ida_y_vuelta(self):
        eventos = [
            Evento("Cumple Bestie", "1990-03-14", repetir="anual", color="verde"),
            Evento("Reunión", "2026-11-17", todo_el_dia=False, inicio="10:00", fin="10:30",
                   notas="Llevar tarjeta", color="marrón", repetir="semanal"),
        ]
        modelo.guardar(eventos, self.ruta)
        cargados = modelo.cargar(self.ruta)
        self.assertEqual(sorted(cargados, key=lambda e: e.titulo), sorted(eventos, key=lambda e: e.titulo))
        texto = self.ruta.read_text(encoding="utf-8")
        # Con tildes de verdad: hasta la v0.3.2 el test buscaba "Cumple Bestie", que no tiene
        # ninguna, y habría pasado aunque se escribiera "Reunión".
        self.assertIn("Reunión", texto)
        self.assertIn("marrón", texto)
        self.assertNotIn("\\u00", texto)
        self.assertIn(f'"version": {modelo.VERSION_FORMATO}', texto)

    def test_cargar_ignora_claves_desconocidas(self):
        self.ruta.write_text('{"eventos": [{"titulo": "X", "fecha": "2026-01-01", "campo_futuro": 1}]}', encoding="utf-8")
        self.assertEqual(modelo.cargar(self.ruta)[0].titulo, "X")

    def test_cargar_formato_antiguo(self):
        # Ficheros guardados hasta la v0.3.1 (formato 1): "anual" en lugar de "repetir", y los
        # anteriores a la v0.3, sin "mostrar_edad".
        self.ruta.write_text(
            '{"version": 1, "eventos": ['
            '{"titulo": "Cumple", "fecha": "1990-03-14", "anual": true},'
            '{"titulo": "Dentista", "fecha": "2026-11-17", "anual": false, "mostrar_edad": true},'
            '{"titulo": "A mano", "fecha": "2026-11-17", "anual": true, "repetir": "mensual"}]}',
            encoding="utf-8")
        cumple, dentista, a_mano = modelo.cargar(self.ruta)
        self.assertEqual((cumple.repetir, cumple.mostrar_edad), ("anual", True))
        self.assertEqual(dentista.repetir, "no")
        self.assertEqual(a_mano.repetir, "mensual")   # con los dos campos, manda "repetir"
        # Al guardar se escribe en el formato nuevo.
        modelo.guardar([cumple, dentista, a_mano], self.ruta)
        texto = self.ruta.read_text(encoding="utf-8")
        self.assertNotIn('"anual":', texto)   # la clave antigua ya no se escribe
        self.assertIn('"repetir": "anual"', texto)
        self.assertIn('"version": 2', texto)

    def test_cargar_normaliza_horas_guardadas_sin_cero(self):
        # Datos guardados con la v0.2, que permitía "9:00".
        self.ruta.write_text('{"eventos": [{"titulo": "X", "fecha": "2026-01-01", "todo_el_dia": false,'
                             ' "inicio": "9:00", "fin": "9:30"}]}', encoding="utf-8")
        e = modelo.cargar(self.ruta)[0]
        self.assertEqual((e.inicio, e.fin), ("09:00", "09:30"))

    def test_todo_el_dia_con_hora_numerica_se_puede_ordenar_y_guardar(self):
        # Regresión v0.3.2: con "inicio": 9 en un evento de todo el día, al dibujar ese día (si
        # tenía otro de todo el día) o al guardar (si había otro evento esa fecha) saltaba
        # TypeError: '<' not supported between instances of 'str' and 'int'.
        self.ruta.write_text('{"eventos": [{"titulo": "Puente", "fecha": "2026-11-21", "inicio": 9},'
                             ' {"titulo": "Festivo", "fecha": "2026-11-21"},'
                             ' {"titulo": "Cita", "fecha": "2026-11-21", "todo_el_dia": false, "inicio": "10:00"}]}',
                             encoding="utf-8")
        eventos = modelo.cargar(self.ruta)
        self.assertEqual([e.titulo for e in modelo.eventos_del_dia(eventos, date(2026, 11, 21))],
                         ["Festivo", "Puente", "Cita"])
        modelo.guardar(eventos, self.ruta)
        puente = next(e for e in modelo.cargar(self.ruta) if e.titulo == "Puente")
        self.assertIsNone(puente.inicio)

    def test_cargar_sin_lista_eventos_no_abre_vacio(self):
        # Regresión v0.3.1: con la clave mal escrita ("Eventos") se cargaba una lista vacía sin
        # avisar y, al guardar el primer evento, se sobrescribía el fichero: se perdía todo.
        for contenido in ('{"version": 1, "Eventos": [{"titulo": "Cumple", "fecha": "1990-03-14", "anual": true}]}',
                          '{"version": 1}', '{}', '{"eventos": null}', '{"eventos": {"titulo": "X"}}'):
            self.ruta.write_text(contenido, encoding="utf-8")
            with self.assertRaises(modelo.ErrorDatos, msg=contenido) as ctx:
                modelo.cargar(self.ruta)
            self.assertIn('"eventos"', str(ctx.exception), contenido)
            self.assertEqual(self.ruta.read_text(encoding="utf-8"), contenido, "cargar() no debe tocar el fichero")

    def test_cargar_fichero_con_bom(self):
        # Regresión v0.3.1: un fichero "UTF-8 con BOM" (p. ej. `Set-Content -Encoding UTF8` en
        # Windows PowerShell 5.1) no abría: "Unexpected UTF-8 BOM".
        contenido = '{"eventos": [{"titulo": "Cumpleaños", "fecha": "2026-01-01"}]}'
        self.ruta.write_bytes(codecs.BOM_UTF8 + contenido.encode("utf-8"))
        eventos = modelo.cargar(self.ruta)
        self.assertEqual([e.titulo for e in eventos], ["Cumpleaños"])
        modelo.guardar(eventos, self.ruta)
        self.assertFalse(self.ruta.read_bytes().startswith(codecs.BOM_UTF8), "guardar() no debe escribir BOM")

    def test_cargar_fichero_roto_lanza_error_legible(self):
        casos = {
            '{"eventos": [{"titulo": "X", "fe': "línea 1",                                       # JSON a medias
            '': "JSON válido",                                                                       # vacío
            '[1, 2]': '"eventos"',                                                                   # no es un objeto
            '{"eventos": [{"titulo": "Cena", "fecha": "2026-13-01"}]}': "«Cena»",                   # fecha imposible
            '{"eventos": [{"titulo": "Cena"}]}': "le falta el campo fecha",
            '{"eventos": [{"titulo": "Cena", "fecha": "2026-01-01", "color": "fucsia"}]}': "fucsia",
            '{"eventos": [{"titulo": "Cena", "fecha": "2026-01-01", "todo_el_dia": false,'
            ' "inicio": "25:00"}]}': "25:00",
            '{"eventos": ["texto suelto"]}': "evento nº 1",
            # Formato antiguo con el booleano entre comillas (regresión v0.3.1).
            '{"eventos": [{"titulo": "Cena", "fecha": "2026-01-01", "anual": "false"}]}': '"anual"',
            '{"eventos": [{"titulo": "Cena", "fecha": "2026-01-01", "repetir": "cada mes"}]}': '"repetir"',
        }
        for contenido, se_espera in casos.items():
            self.ruta.write_text(contenido, encoding="utf-8")
            with self.assertRaises(modelo.ErrorDatos, msg=contenido) as ctx:
                modelo.cargar(self.ruta)
            self.assertIn(se_espera, str(ctx.exception), contenido)
            self.assertEqual(self.ruta.read_text(encoding="utf-8"), contenido, "cargar() no debe tocar el fichero")

    def test_firma_cambia_al_escribir_en_el_fichero(self):
        # v1.0.0: así sabe una ventana que otra (o una edición a mano) ha cambiado los datos.
        self.assertIsNone(modelo.firma(self.ruta))
        modelo.guardar([Evento("Uno", "2026-01-01")], self.ruta)
        primera = modelo.firma(self.ruta)
        self.assertEqual(modelo.firma(self.ruta), primera)
        modelo.cargar(self.ruta)
        self.assertEqual(modelo.firma(self.ruta), primera, "leerlo no la cambia")
        modelo.guardar([Evento("Uno", "2026-01-01"), Evento("Dos", "2026-01-02")], self.ruta)
        self.assertNotEqual(modelo.firma(self.ruta), primera)

    def test_config(self):
        # v1.0.0: preferencias junto a los datos. Si faltan o están rotas, valores por defecto.
        self.assertEqual(modelo.cargar_config(self.ruta), {})
        modelo.guardar_config({"tema": "gatos"}, self.ruta)
        self.assertEqual(modelo.ruta_config(self.ruta), self.ruta.with_name("config.json"))
        self.assertEqual(modelo.cargar_config(self.ruta), {"tema": "gatos"})
        for roto in ("", "{", "[1]", "null"):
            modelo.ruta_config(self.ruta).write_text(roto, encoding="utf-8")
            self.assertEqual(modelo.cargar_config(self.ruta), {}, roto)
        self.assertFalse(self.ruta.exists(), "no toca los datos")


class TestCopias(unittest.TestCase):
    """v0.3.3: copia automática antes del primer cambio de cada día (modelo.copia_del_dia)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ruta = Path(self.tmp.name) / "eventos.json"
        self.carpeta = Path(self.tmp.name) / "copias"

    def tearDown(self):
        self.tmp.cleanup()

    def test_sin_fichero_no_hace_nada(self):
        self.assertIsNone(modelo.copia_del_dia(self.ruta, date(2026, 12, 6)))
        self.assertFalse(self.carpeta.exists())

    def test_una_copia_al_dia_con_los_datos_de_antes_del_primer_cambio(self):
        self.ruta.write_text('{"eventos": ["por la mañana"]}', encoding="utf-8")
        copia = modelo.copia_del_dia(self.ruta, date(2026, 12, 6))
        self.assertEqual(copia, self.carpeta / "eventos-2026-12-06.json")
        self.assertEqual(modelo.carpeta_copias(self.ruta), self.carpeta)
        # Más cambios el mismo día: la copia sigue siendo la de antes del primero.
        self.ruta.write_text('{"eventos": ["por la tarde"]}', encoding="utf-8")
        self.assertIsNone(modelo.copia_del_dia(self.ruta, date(2026, 12, 6)))
        self.assertIn("por la mañana", copia.read_text(encoding="utf-8"))
        # Otro día, otra copia.
        self.assertIsNotNone(modelo.copia_del_dia(self.ruta, date(2026, 12, 7)))
        self.assertIn("por la tarde", (self.carpeta / "eventos-2026-12-07.json").read_text(encoding="utf-8"))

    def test_conserva_las_ultimas_y_no_toca_otros_ficheros(self):
        self.ruta.write_text('{"eventos": []}', encoding="utf-8")
        self.carpeta.mkdir()
        mio = self.carpeta / "eventos-antes-de-reorganizar.json"   # no sigue el patrón: no se borra
        mio.write_text("{}", encoding="utf-8")
        # 10 días con cambios (no seguidos: cuenta los días en que cambió algo).
        dias = [date(2026, 12, 1) + timedelta(days=3 * i) for i in range(10)]
        for dia in dias:
            modelo.copia_del_dia(self.ruta, dia)
        copias = sorted(p.name for p in self.carpeta.glob("eventos-????-??-??.json"))
        self.assertEqual(copias, [f"eventos-{d.isoformat()}.json" for d in dias[-modelo.COPIAS_A_CONSERVAR:]])
        self.assertTrue(mio.exists())


class TestFicherosDelRepo(unittest.TestCase):
    def test_datos_de_ejemplo(self):
        # v0.3.3: los datos de ejemplo (y las capturas del README) enseñan los 10 colores y un
        # evento con hora de inicio y sin hora de fin.
        eventos = modelo.cargar(AQUI / "eventos.ejemplo.json")
        self.assertEqual({e.color for e in eventos}, set(modelo.COLORES))
        self.assertTrue(any(not e.todo_el_dia and e.inicio and not e.fin for e in eventos))

    def test_gitignore_deja_fuera_los_datos_personales(self):
        lineas = (AQUI / ".gitignore").read_text(encoding="utf-8").splitlines()
        for ruta in ("eventos.json", "eventos.json.tmp", modelo.FICHERO_CONFIG, f"{modelo.CARPETA_COPIAS}/",
                     "PROYECTO.md"):
            self.assertIn(ruta, lineas)


class TestConsultas(unittest.TestCase):
    def setUp(self):
        self.eventos = [
            Evento("Reunión", "2026-11-17", todo_el_dia=False, inicio="12:00", fin="13:00"),
            Evento("Dentista", "2026-11-17", todo_el_dia=False, inicio="10:00", fin="10:30"),
            Evento("Festivo", "2026-11-17"),
            Evento("Cumple Bestie", "1990-11-17", repetir="anual"),
            Evento("Otro día", "2026-11-18"),
        ]

    def test_eventos_del_dia_orden(self):
        hoy = modelo.eventos_del_dia(self.eventos, date(2026, 11, 17))
        self.assertEqual([e.titulo for e in hoy], ["Cumple Bestie", "Festivo", "Dentista", "Reunión"])

    def test_eventos_por_dia(self):
        d = modelo.eventos_por_dia(self.eventos, date(2026, 11, 16), date(2026, 11, 18))
        self.assertEqual(sorted(d), [date(2026, 11, 16), date(2026, 11, 17), date(2026, 11, 18)])
        self.assertEqual(d[date(2026, 11, 16)], [])
        self.assertEqual([e.titulo for e in d[date(2026, 11, 18)]], ["Otro día"])

    def test_inicio_semana(self):
        self.assertEqual(modelo.inicio_semana(date(2026, 11, 16)), date(2026, 11, 16))  # lunes
        self.assertEqual(modelo.inicio_semana(date(2026, 11, 22)), date(2026, 11, 16))  # domingo

    def test_proximo_cambio(self):
        # Cuándo hay que redibujar para que un evento de hoy se vea en gris al terminar.
        eventos = [
            Evento("Dentista", "2026-11-25", False, "10:00", "10:30"),
            Evento("Llamar", "2026-11-25", False, "12:15"),
            Evento("Clase", "2026-11-18", False, "18:00", "19:30", repetir="semanal"),  # también hoy
            Evento("Festivo", "2026-11-25"),
            Evento("Mañana", "2026-11-26", False, "08:00", "09:00"),
        ]

        def cambio(h, m):
            return modelo.proximo_cambio(eventos, datetime(2026, 11, 25, h, m))
        self.assertEqual(cambio(9, 0), datetime(2026, 11, 25, 10, 30))
        self.assertEqual(cambio(10, 30), datetime(2026, 11, 25, 12, 15))   # el dentista ya ha terminado
        self.assertEqual(cambio(13, 0), datetime(2026, 11, 25, 19, 30))    # la clase semanal de hoy
        self.assertEqual(cambio(20, 0), datetime(2026, 11, 26, 0, 0))      # nada más hoy: medianoche


if __name__ == "__main__":
    unittest.main()
