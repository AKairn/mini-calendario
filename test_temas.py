"""Tests de los temas de color y de los dibujos. No abren ninguna ventana.

Ejecutar con:  python -m unittest -v
"""

import ast
import struct
import unittest
from pathlib import Path

import modelo
import temas

AQUI = Path(__file__).parent


class TestTemas(unittest.TestCase):
    def test_cada_tema_tiene_todos_los_colores_y_sin_repetir(self):
        self.assertEqual(len(modelo.COLORES), 10)
        for clave, t in temas.TEMAS.items():
            self.assertEqual(list(t.colores), modelo.COLORES, clave)
            self.assertEqual(len(set(t.colores.values())), len(modelo.COLORES), clave)

    def test_tema_desconocido_es_el_normal(self):
        # config.json es un fichero de texto: puede traer cualquier cosa.
        for clave in (None, "", "oscuro", 3, ["gatos"], "Gatos"):
            self.assertIs(temas.tema(clave), temas.TEMAS["normal"], repr(clave))
        self.assertIs(temas.tema("gatos"), temas.TEMAS["gatos"])

    def test_funciones_de_color(self):
        self.assertAlmostEqual(temas.contraste("#000000", "#ffffff"), 21, places=1)
        self.assertEqual(temas.aclarar("#000000", 0.5), "#808080")
        self.assertEqual(temas.aclarar("#3b6fd1", 0), "#3b6fd1")
        normal = temas.TEMAS["normal"].colores
        self.assertEqual(temas.texto_sobre(normal["amarillo"]), temas.TEXTO_OSCURO)
        self.assertEqual(temas.texto_sobre(normal["naranja"]), temas.TEXTO_OSCURO)
        self.assertGreaterEqual(temas.contraste(normal["verde"], "#ffffff"), 4.5)

    def test_se_lee_bien_en_los_dos_temas(self):
        for clave, t in temas.TEMAS.items():
            for nombre, color in t.colores.items():
                elegido = temas.texto_sobre(color)
                otro = temas.TEXTO_OSCURO if elegido == "#ffffff" else "#ffffff"
                self.assertGreaterEqual(temas.contraste(color, elegido), temas.contraste(color, otro), nombre)
                self.assertGreaterEqual(temas.contraste(color, elegido), 4, f"{nombre} en {clave}")
        gatos = temas.TEMAS["gatos"]
        for fondo in (gatos.tarjeta, gatos.fondo, gatos.fondo_hoy, gatos.fondo_finde, gatos.fondo_otro_mes):
            self.assertGreaterEqual(temas.contraste(gatos.texto, fondo), 7, fondo)
            self.assertGreaterEqual(temas.contraste(gatos.texto_suave, fondo), 3.4, fondo)
        for nombre, color in gatos.colores.items():
            self.assertGreaterEqual(temas.contraste(gatos.texto_pasado_mes, temas.aclarar(color)), 3.4, nombre)


class TestDibujos(unittest.TestCase):
    def test_estan_todos_los_png_con_su_ancho(self):
        # Se lee ANCHOS_IMG del código sin ejecutarlo: calendario.pyw necesita tkinter.
        arbol = ast.parse((AQUI / "calendario.pyw").read_text(encoding="utf-8"))
        anchos = next(ast.literal_eval(n.value) for n in arbol.body
                      if isinstance(n, ast.Assign) and n.targets[0].id == "ANCHOS_IMG")
        self.assertEqual(set(anchos), {"gato_dormido", "gato_despierto", "huella"})
        for nombre, lista in anchos.items():
            self.assertTrue((AQUI / "img" / f"{nombre}.svg").exists(), "el original del que salen los PNG")
            for ancho in lista:
                datos = (AQUI / "img" / f"{nombre}_{ancho}.png").read_bytes()
                self.assertTrue(datos.startswith(b"\x89PNG"), nombre)
                self.assertEqual(struct.unpack(">I", datos[16:20])[0], ancho, nombre)


if __name__ == "__main__":
    unittest.main()
