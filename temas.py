"""Temas de color del mini calendario ("Normal" y "Gatos") y funciones de color.

Son solo datos y cálculos: no depende de tkinter, así que se puede probar sin abrir ventanas.
Para añadir un tema, basta con otra entrada en TEMAS (los tests comprueban que esté completo).
"""

from __future__ import annotations

from dataclasses import dataclass

TEXTO_OSCURO = "#333333"       # texto de las etiquetas del Mes sobre colores claros
ACLARADO_PASADO = 0.6          # cuánto se mezcla con blanco el color de un evento pasado


@dataclass(frozen=True)
class Tema:
    nombre: str                # texto del selector de «Acerca de»
    fondo: str
    fondo_hoy: str
    fondo_finde: str
    fondo_otro_mes: str
    tarjeta: str               # fondo de los días y de cada evento
    borde: str
    texto: str
    texto_suave: str
    texto_pasado: str          # eventos que ya han pasado
    texto_pasado_mes: str      # lo mismo, sobre el color aclarado de las etiquetas del Mes
    colores: dict[str, str]    # nombre del color de un evento (modelo.COLORES) -> hex
    gatos: bool = False        # dibujos de la carpeta img en los días sin eventos y en el de hoy


TEMA_POR_DEFECTO = "normal"
TEMAS = {
    "normal": Tema(
        nombre="Normal",
        fondo="#f7f7f7", fondo_hoy="#fff4d6", fondo_finde="#efefef", fondo_otro_mes="#fafafa",
        tarjeta="white", borde="#d9d9d9",
        texto="black", texto_suave="#8a8a8a", texto_pasado="#9a9a9a", texto_pasado_mes="#6e6e6e",
        colores={
            "azul": "#3b6fd1",
            "verde": "#27854c",     # hasta la v0.3.1, #2e9e5b: con texto blanco se leía mal (3,4:1)
            "rojo": "#d1483b",
            "naranja": "#e08a2e",
            "morado": "#8a5cc9",
            "gris": "#7a7a7a",
            "rosa": "#d81b60",
            "turquesa": "#00838f",
            "amarillo": "#f2c200",
            "marrón": "#795548",
        }),
    "gatos": Tema(
        nombre="Gatos",
        fondo="#fdeef2", fondo_hoy="#ffe1e9", fondo_finde="#fbe4ec", fondo_otro_mes="#fdf6f8",
        tarjeta="#fffdfb", borde="#efc6d3",
        texto="#4f3641", texto_suave="#94697a", texto_pasado="#ab8f9a", texto_pasado_mes="#7d5f6b",
        colores={
            "azul": "#86aeea",
            "verde": "#7fc998",
            "rojo": "#ee7f78",
            "naranja": "#f6ac6a",
            "morado": "#b796e2",
            "gris": "#b5abb1",
            "rosa": "#f58fba",
            "turquesa": "#5fc6c6",
            "amarillo": "#f7d85f",
            "marrón": "#c09783",
        },
        gatos=True),
}


def tema(clave) -> Tema:
    """El tema con esa clave o, si no existe (p. ej. config.json editado a mano), el normal."""
    return TEMAS.get(clave if isinstance(clave, str) else "", TEMAS[TEMA_POR_DEFECTO])


def _luminancia(color: str) -> float:
    """Luminancia relativa de un color "#rrggbb" (fórmula de las pautas de accesibilidad WCAG)."""
    def canal(c: int) -> float:
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * canal(r) + 0.7152 * canal(g) + 0.0722 * canal(b)


def contraste(a: str, b: str) -> float:
    """Contraste entre dos colores "#rrggbb": de 1 (iguales) a 21 (negro sobre blanco)."""
    claro, oscuro = sorted((_luminancia(a), _luminancia(b)), reverse=True)
    return (claro + 0.05) / (oscuro + 0.05)


def texto_sobre(fondo: str) -> str:
    """Blanco u oscuro, el que mejor se lea sobre `fondo` (en Mes, el título va sobre el color)."""
    return "#ffffff" if contraste(fondo, "#ffffff") >= contraste(fondo, TEXTO_OSCURO) else TEXTO_OSCURO


def aclarar(color: str, cuanto: float = ACLARADO_PASADO) -> str:
    """Mezcla un color "#rrggbb" con blanco: 0 lo deja igual y 1 lo vuelve blanco.

    tkinter no tiene transparencia por widget (solo la de la ventana entera), así que los
    eventos pasados se "apagan" con colores más claros.
    """
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return "#{:02x}{:02x}{:02x}".format(*(round(c + (255 - c) * cuanto) for c in (r, g, b)))
