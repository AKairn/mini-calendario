"""Modelo de datos del mini calendario: eventos y persistencia en JSON.

No depende de tkinter, así que se puede importar y probar desde Jupyter
o con `python -m unittest` sin que se abra ninguna ventana.
"""

from __future__ import annotations

import calendar
import json
import re
import shutil
from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path

# Colores disponibles. La GUI traduce el nombre a un código hex;
# en el JSON solo se guarda el nombre.
COLORES = ["azul", "verde", "rojo", "naranja", "morado", "gris", "rosa", "turquesa", "amarillo", "marrón"]
COLOR_POR_DEFECTO = "azul"

# Valores posibles del campo "repetir". La GUI los muestra como "No", "Cada día"...
REPETICIONES = ["no", "diaria", "semanal", "mensual", "anual"]

# Versión del formato de eventos.json. La 1 (hasta la v0.3.1) usaba "anual": true/false;
# la 2 usa "repetir". cargar() lee las dos; guardar() escribe siempre la última.
VERSION_FORMATO = 2

RUTA_POR_DEFECTO = Path(__file__).with_name("eventos.json")

# Copias automáticas (ver copia_del_dia): carpeta junto a eventos.json y cuántas se conservan.
# La carpeta está en el .gitignore: son datos personales.
CARPETA_COPIAS = "copias"
COPIAS_A_CONSERVAR = 7

# Preferencias de la app (de momento, solo el tema), junto a eventos.json. También en el .gitignore.
FICHERO_CONFIG = "config.json"


@dataclass
class Evento:
    titulo: str
    fecha: str                 # ISO "YYYY-MM-DD". En los repetidos, la primera vez que ocurre.
    todo_el_dia: bool = True
    inicio: str | None = None  # "HH:MM" o None
    fin: str | None = None     # "HH:MM" o None (opcional aunque haya inicio)
    color: str = COLOR_POR_DEFECTO
    repetir: str = "no"        # uno de REPETICIONES
    notas: str = ""
    # Solo para los que se repiten cada año: mostrar los años cumplidos. Va al final para no
    # cambiar el orden de los campos anteriores; los JSON antiguos, que no lo tienen, toman el
    # valor por defecto.
    mostrar_edad: bool = True

    # --- helpers ---------------------------------------------------------

    @property
    def fecha_date(self) -> date:
        return date.fromisoformat(self.fecha)

    def ocurre_en(self, dia: date) -> bool:
        """True si el evento cae en `dia`, teniendo en cuenta las repeticiones.

        Ninguna repetición empieza antes de la fecha del evento. Si el día del mes no existe
        (un 31 en abril, un 29 de febrero en año no bisiesto), cae el último día de ese mes.
        """
        f = self.fecha_date
        if dia < f:
            return False
        if self.repetir == "diaria":
            return True
        if self.repetir == "semanal":
            return (dia - f).days % 7 == 0
        if self.repetir == "mensual":
            return dia.day == min(f.day, _ultimo_dia(dia.year, dia.month))
        if self.repetir == "anual":
            return dia.month == f.month and dia.day == min(f.day, _ultimo_dia(dia.year, dia.month))
        return dia == f

    def hora_texto(self) -> str:
        if self.todo_el_dia or not self.inicio:
            return "Todo el día"
        return f"{self.inicio}–{self.fin}" if self.fin else self.inicio

    def anios(self, dia: date) -> int | None:
        """Para los que se repiten cada año con la edad activada: años cumplidos en `dia` (si no, None)."""
        if not (self.repetir == "anual" and self.mostrar_edad):
            return None
        return dia.year - self.fecha_date.year

    def ha_terminado(self, dia: date, ahora: datetime) -> bool:
        """True si la vez que el evento ocurre en `dia` ya ha pasado en el momento `ahora`.

        Todo lo de días anteriores ha pasado. De hoy, lo que tiene hora ha pasado al llegar la hora
        de fin o, si no tiene fin, la de inicio (no se sabe cuánto dura). Lo de todo el día de hoy,
        nunca: pasa a ser de ayer a medianoche.
        """
        hoy = ahora.date()
        if dia != hoy:
            return dia < hoy
        if self.todo_el_dia or not self.inicio:
            return False
        return (self.fin or self.inicio) <= ahora.strftime("%H:%M")

    def validar(self) -> None:
        """Comprueba que el evento es coherente y normaliza fecha y horas.

        Lanza ValueError con un mensaje legible si algo está mal. Si todo está bien, deja la
        fecha como "AAAA-MM-DD" y las horas como "HH:MM" con dos cifras ("9:5" -> "09:05"):
        el orden y las comparaciones se hacen sobre el texto, y "10:00" < "9:00" como texto.
        En los eventos de todo el día borra las horas.
        """
        if not isinstance(self.titulo, str) or not self.titulo.strip():
            raise ValueError("El título no puede estar vacío.")
        try:
            # Desde Python 3.11, fromisoformat también acepta "20261121"; se reescribe con guiones.
            self.fecha = date.fromisoformat(self.fecha).isoformat()
        except (TypeError, ValueError):
            raise ValueError(f"Fecha no válida: '{self.fecha}'. Tiene que ser una fecha que exista, "
                             "con el formato AAAA-MM-DD.") from None
        if self.color not in COLORES:
            raise ValueError(f"Color desconocido: '{self.color}'. Usa uno de: {', '.join(COLORES)}.")
        if not isinstance(self.repetir, str) or self.repetir not in REPETICIONES:
            raise ValueError(f'El campo "repetir" tiene que ser uno de: {", ".join(REPETICIONES)}; '
                             f"no {_como_json(self.repetir)}.")
        # En un JSON editado a mano, "false" (con comillas) es un texto no vacío y Python lo
        # trataría como verdadero.
        for campo in ("todo_el_dia", "mostrar_edad"):
            _exigir_booleano(campo, getattr(self, campo))
        if self.todo_el_dia:
            # Las horas no se usan, pero si alguien dejara una a mano (p. ej. "inicio": 9), al
            # ordenar se compararía 9 con un texto y saltaría TypeError. El formulario ya las borra.
            self.inicio = self.fin = None
            return
        if not self.inicio:
            raise ValueError("Indica una hora de inicio o marca 'Todo el día'.")
        self.inicio = _normalizar_hora(self.inicio)
        if self.fin:
            self.fin = _normalizar_hora(self.fin)
            if self.fin <= self.inicio:
                raise ValueError("La hora de fin debe ser posterior a la de inicio.")


def _normalizar_hora(texto: str) -> str:
    """'9:5' -> '09:05'. Lanza ValueError si no es una hora válida."""
    try:
        t = datetime.strptime(texto.strip(), "%H:%M")
    except (AttributeError, ValueError):
        raise ValueError(f"Hora no válida: '{texto}'. Usa el formato HH:MM.") from None
    return f"{t.hour:02d}:{t.minute:02d}"


def leer_fecha(texto: str) -> str:
    """Fecha escrita por una persona -> "AAAA-MM-DD". Lanza ValueError si no es una fecha que exista.

    Acepta "23/12/2026" (también con guiones o puntos; siempre primero el día) y "2026-12-23". El
    año, con cuatro cifras: "23/12/26" podría ser 1926 en un cumpleaños.
    """
    texto = texto.strip()
    partes = re.fullmatch(r"(\d{1,2})\s*[/.-]\s*(\d{1,2})\s*[/.-]\s*(\d{4})", texto)
    try:
        if partes:
            dia, mes, anio = map(int, partes.groups())
            return date(anio, mes, dia).isoformat()
        return date.fromisoformat(texto).isoformat()
    except ValueError:
        raise ValueError(f"Fecha no válida: '{texto}'. Escribe una fecha que exista, como 23/12/2026 "
                         "o 2026-12-23, con el año de cuatro cifras.") from None


def _ultimo_dia(anio: int, mes: int) -> int:
    return calendar.monthrange(anio, mes)[1]


def _como_json(valor) -> str:
    return json.dumps(valor, ensure_ascii=False, default=str)


def _exigir_booleano(campo: str, valor) -> None:
    if not isinstance(valor, bool):
        raise ValueError(f'El campo "{campo}" tiene que ser true o false (sin comillas), '
                         f"no {_como_json(valor)}.")


# --- persistencia ----------------------------------------------------------

class ErrorDatos(Exception):
    """eventos.json no se puede usar: JSON mal formado o algún evento inválido."""


def _convertir_formato_antiguo(e: dict) -> dict:
    """Formato 1 (hasta la v0.3.1): "anual": true/false en lugar de "repetir".

    Si el evento tiene los dos campos (solo editándolo a mano), manda "repetir".
    """
    if "anual" not in e or "repetir" in e:
        return e
    _exigir_booleano("anual", e["anual"])
    return {**e, "repetir": "anual" if e["anual"] else "no"}


def cargar(ruta: Path = RUTA_POR_DEFECTO) -> list[Evento]:
    """Lee y valida los eventos del JSON. Si el fichero no existe, devuelve lista vacía.

    Si el fichero está roto o algún evento es inválido (p. ej. editado a mano con una fecha
    imposible), lanza ErrorDatos con un mensaje que dice qué evento falla y por qué.
    Lee también el formato antiguo ("anual"); se guardará en el nuevo la próxima vez que se guarde.
    Nunca modifica el fichero.
    """
    try:
        # "utf-8-sig" lee igual un fichero con o sin BOM (la marca que añaden algunos editores y
        # `Set-Content -Encoding UTF8` en Windows PowerShell 5.1). guardar() escribe sin BOM.
        with open(ruta, encoding="utf-8-sig") as f:
            datos = json.load(f)
    except FileNotFoundError:
        return []
    except json.JSONDecodeError as err:
        raise ErrorDatos(f"El fichero no es JSON válido (línea {err.lineno}, columna {err.colno}): {err.msg}.") from None
    except UnicodeDecodeError:
        raise ErrorDatos("El fichero no está guardado en UTF-8.") from None

    # La lista "eventos" es obligatoria: guardar() siempre la escribe. Si faltara (p. ej. la clave
    # mal escrita a mano) y se abriera la app vacía, al guardar el primer evento se sobrescribiría
    # el fichero y se perderían todos los demás.
    if not isinstance(datos, dict) or not isinstance(datos.get("eventos"), list):
        raise ErrorDatos('El fichero debe ser un objeto con la lista "eventos" (en minúsculas): '
                         '{"eventos": [...]}.')
    lista = datos["eventos"]

    campos = Evento.__dataclass_fields__
    eventos = []
    for n, e in enumerate(lista, start=1):
        nombre = f"evento nº {n}"
        try:
            if not isinstance(e, dict):
                raise ValueError("no tiene el formato {\"titulo\": ..., \"fecha\": ...}.")
            if e.get("titulo"):
                nombre += f" («{e['titulo']}»)"
            faltan = [c for c in ("titulo", "fecha") if c not in e]
            if faltan:
                raise ValueError(f"le falta el campo {', '.join(faltan)}.")
            e = _convertir_formato_antiguo(e)
            # Se ignoran claves desconocidas para que un JSON de una versión futura no rompa esta.
            evento = Evento(**{k: v for k, v in e.items() if k in campos})
            evento.validar()   # también normaliza horas ("9:00" -> "09:00") y fecha
        except (TypeError, ValueError) as err:
            raise ErrorDatos(f"Problema en el {nombre}: {err}") from None
        eventos.append(evento)
    return eventos


def guardar(eventos: list[Evento], ruta: Path = RUTA_POR_DEFECTO) -> None:
    """Escribe todos los eventos al JSON (ordenados por fecha y hora)."""
    ordenados = sorted(eventos, key=lambda e: (e.fecha, e.inicio or ""))
    datos = {"version": VERSION_FORMATO, "eventos": [asdict(e) for e in ordenados]}
    # Se escribe en un temporal y luego se renombra: si falla a medias, no se pierde el JSON anterior.
    tmp = ruta.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)
    tmp.replace(ruta)


def firma(ruta: Path) -> tuple[int, int] | None:
    """Fecha de modificación y tamaño del fichero, o None si no existe (o no se puede consultar).

    Si cambia entre dos momentos, alguien ha escrito en él: otra ventana de la app o una edición a
    mano. Solo pregunta al sistema, no lee el fichero, así que se puede llamar a menudo.
    """
    try:
        datos = Path(ruta).stat()
    except OSError:
        return None
    return datos.st_mtime_ns, datos.st_size


def ruta_config(ruta: Path = RUTA_POR_DEFECTO) -> Path:
    """Fichero de preferencias: `config.json`, junto al fichero de datos."""
    return Path(ruta).with_name(FICHERO_CONFIG)


def cargar_config(ruta: Path = RUTA_POR_DEFECTO) -> dict:
    """Preferencias guardadas junto al fichero de datos `ruta`, o {} si no hay o no se pueden leer.

    Al contrario que con los eventos, aquí un fichero roto no es un problema: se usan los valores
    por defecto.
    """
    try:
        config = json.loads(ruta_config(ruta).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return config if isinstance(config, dict) else {}


def guardar_config(config: dict, ruta: Path = RUTA_POR_DEFECTO) -> None:
    ruta_config(ruta).write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")


def carpeta_copias(ruta: Path = RUTA_POR_DEFECTO) -> Path:
    """Carpeta de las copias automáticas: `copias`, junto al fichero de datos."""
    return Path(ruta).with_name(CARPETA_COPIAS)


def copia_del_dia(ruta: Path, hoy: date, conservar: int = COPIAS_A_CONSERVAR) -> Path | None:
    """Copia el fichero de datos en copias/eventos-AAAA-MM-DD.json si hoy aún no hay copia.

    La GUI la llama antes de cada guardado, así que la copia de cada día guarda cómo estaban los
    datos antes del primer cambio de ese día (sirve para recuperar un evento borrado por error).
    Después borra las más antiguas y deja las `conservar` últimas: son de los últimos días en que
    cambió algo, no de los últimos días del calendario. Solo toca los ficheros con ese patrón de
    nombre. Si el fichero de datos aún no existe o ya hay copia de hoy, no hace nada.
    Devuelve la ruta de la copia nueva o None.
    """
    ruta = Path(ruta)
    if not ruta.exists():
        return None
    carpeta = carpeta_copias(ruta)
    destino = carpeta / f"{ruta.stem}-{hoy.isoformat()}.json"
    if destino.exists():
        return None
    carpeta.mkdir(exist_ok=True)
    shutil.copy2(ruta, destino)
    # Los nombres llevan la fecha ISO: ordenados por nombre quedan ordenados por fecha.
    copias = sorted(carpeta.glob(f"{ruta.stem}-????-??-??.json"))
    for vieja in copias[:-conservar]:
        vieja.unlink()
    return destino


# --- consultas -------------------------------------------------------------

def _clave_orden(e: Evento) -> tuple:
    # Primero los de todo el día, después por hora de inicio, después por título.
    return (not (e.todo_el_dia or not e.inicio), e.inicio or "", e.titulo.lower())


def eventos_del_dia(eventos: list[Evento], dia: date) -> list[Evento]:
    return sorted((e for e in eventos if e.ocurre_en(dia)), key=_clave_orden)


def eventos_por_dia(eventos: list[Evento], desde: date, hasta: date) -> dict[date, list[Evento]]:
    """Diccionario {dia: [eventos]} para cada día del intervalo cerrado [desde, hasta]."""
    resultado: dict[date, list[Evento]] = {}
    dia = desde
    while dia <= hasta:
        resultado[dia] = eventos_del_dia(eventos, dia)
        dia += timedelta(days=1)
    return resultado


def inicio_semana(dia: date) -> date:
    """Lunes de la semana a la que pertenece `dia`."""
    return dia - timedelta(days=dia.weekday())


def proximo_cambio(eventos: list[Evento], ahora: datetime) -> datetime:
    """Próximo momento en que cambia qué eventos cuentan como pasados (ver Evento.ha_terminado).

    Es la hora a la que termina el siguiente evento de hoy o, si no queda ninguno, la medianoche:
    entonces todo lo de hoy pasa a ser de ayer. La GUI programa un redibujado para ese momento.
    """
    hoy = ahora.date()
    hhmm = ahora.strftime("%H:%M")
    pendientes = [e.fin or e.inicio for e in eventos
                  if not e.todo_el_dia and e.inicio and e.ocurre_en(hoy) and (e.fin or e.inicio) > hhmm]
    if pendientes:
        return datetime.combine(hoy, time.fromisoformat(min(pendientes)))
    return datetime.combine(hoy + timedelta(days=1), time())
