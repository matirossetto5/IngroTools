"""
Proyecto: agrupa varias Fundaciones (cálculos de zapata) y se persiste en
un archivo JSON por proyecto.

No se serializa el `ResultadoZapata` calculado (contiene `Verificacion` /
`Referencia` con enums, no es JSON-nativo). En cambio se guardan las
ENTRADAS de cada fundación — los mismos dicts que ya usa la UI/controlador
(`campos` con la forma de `ctrl.campos_por_defecto()` y `hipotesis` con la
forma de `ctrl.hipotesis_por_defecto()`) — y el resultado se recalcula al
abrir con `ctrl.calcular_desde_hipotesis(campos, hipotesis)`. Esto es 100%
JSON nativo (solo strings/listas/dicts) y consistente con el principio del
proyecto: el motor es puro, todo se puede rehacer desde la entrada.
"""

from __future__ import annotations

import glob
import json
import os
import tempfile
from dataclasses import dataclass, field
from enum import Enum


class TipoFundacion(str, Enum):
    """Tipo de fundación a calcular.

    ZAPATA_AISLADA: única implementada por el motor de cálculo (v1).
    BASE_COMBINADA: base que vincula dos (o más) columnas.
    MURO_CONTENCION: reservado para una futura versión — todavía no tiene
        motor de cálculo (`fundar.calculo`); se puede seleccionar en la UI
        pero se muestra como "en desarrollo".
    """

    ZAPATA_AISLADA = "zapata_aislada"
    BASE_COMBINADA = "base_combinada"
    MURO_CONTENCION = "muro_contencion"

    @property
    def etiqueta(self) -> str:
        return {
            "zapata_aislada": "Zapata aislada",
            "base_combinada": "Base combinada",
            "muro_contencion": "Muro de contención",
        }[self.value]

    @property
    def implementado(self) -> bool:
        """False para tipos todavía sin motor de cálculo (en desarrollo)."""
        return self is not TipoFundacion.MURO_CONTENCION


@dataclass
class Fundacion:
    """Una fundación (zapata) dentro de un proyecto: entrada cruda de la UI."""

    nombre: str
    tipo: TipoFundacion = TipoFundacion.ZAPATA_AISLADA
    campos: dict = field(default_factory=dict)
    hipotesis: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "nombre": self.nombre, "tipo": self.tipo.value,
            "campos": self.campos, "hipotesis": self.hipotesis,
        }

    @staticmethod
    def from_dict(d: dict) -> "Fundacion":
        # Proyectos guardados antes de existir `tipo` no lo traen: se
        # asumen zapata aislada (única fundación soportada en ese momento).
        tipo_txt = d.get("tipo", TipoFundacion.ZAPATA_AISLADA.value)
        try:
            tipo = TipoFundacion(tipo_txt)
        except ValueError:
            tipo = TipoFundacion.ZAPATA_AISLADA
        return Fundacion(
            nombre=d.get("nombre", ""),
            tipo=tipo,
            campos=dict(d.get("campos", {})),
            hipotesis=[dict(h) for h in d.get("hipotesis", [])],
        )


def etiqueta_eje_x(i: int) -> str:
    """Rótulo del eje X número `i` (0-based) con letras, como en un plano
    estructural: A, B, …, Z, AA, AB, … (estilo columnas de planilla)."""
    i = int(i)
    letras = ""
    while True:
        i, resto = divmod(i, 26)
        letras = chr(ord("A") + resto) + letras
        if i == 0:
            break
        i -= 1
    return letras


def etiqueta_eje_y(j: int) -> str:
    """Rótulo del eje Y número `j` (0-based) con números: 1, 2, 3, …"""
    return str(int(j) + 1)


@dataclass
class Grilla:
    """Grilla de replanteo de fundaciones del proyecto.

    Es un plano de ejes ortogonales: `sep_x`/`sep_y` son las separaciones
    (luces, en metros) entre ejes consecutivos, de modo que hay
    ``len(sep_x) + 1`` ejes en X (rotulados A, B, C…) y ``len(sep_y) + 1``
    ejes en Y (rotulados 1, 2, 3…). En cada intersección (nudo ``(i, j)``,
    ``i`` = índice de eje X, ``j`` = índice de eje Y, ambos 0-based) se puede
    asignar, por nombre, una de las fundaciones del proyecto.

    `asignaciones` mapea la clave ``"i,j"`` (string, para ser JSON-nativo) al
    nombre de la fundación asignada. Los nudos sin fundación simplemente no
    aparecen en el dict.
    """

    sep_x: list[float] = field(default_factory=list)
    sep_y: list[float] = field(default_factory=list)
    asignaciones: dict[str, str] = field(default_factory=dict)

    # ---- ejes / geometría ---------------------------------------------
    @property
    def n_ejes_x(self) -> int:
        return len(self.sep_x) + 1

    @property
    def n_ejes_y(self) -> int:
        return len(self.sep_y) + 1

    def posiciones_x(self) -> list[float]:
        """Coordenadas X acumuladas de cada eje desde el origen (0, s0, s0+s1…)."""
        pos, acum = [0.0], 0.0
        for s in self.sep_x:
            acum += float(s)
            pos.append(acum)
        return pos

    def posiciones_y(self) -> list[float]:
        pos, acum = [0.0], 0.0
        for s in self.sep_y:
            acum += float(s)
            pos.append(acum)
        return pos

    @staticmethod
    def clave(i: int, j: int) -> str:
        return f"{int(i)},{int(j)}"

    # ---- asignaciones --------------------------------------------------
    def asignar(self, i: int, j: int, nombre: str | None) -> None:
        """Asigna (o quita, si `nombre` es falsy) una fundación al nudo (i, j)."""
        k = self.clave(i, j)
        if nombre:
            self.asignaciones[k] = nombre
        else:
            self.asignaciones.pop(k, None)

    def asignada(self, i: int, j: int) -> str | None:
        return self.asignaciones.get(self.clave(i, j))

    def renombrar_fundacion(self, viejo: str, nuevo: str) -> None:
        """Propaga a los nudos el renombre de una fundación del proyecto."""
        for k, nombre in self.asignaciones.items():
            if nombre == viejo:
                self.asignaciones[k] = nuevo

    def quitar_fundacion(self, nombre: str) -> None:
        """Borra de la grilla todos los nudos asignados a `nombre` (fundación
        eliminada del proyecto)."""
        self.asignaciones = {
            k: v for k, v in self.asignaciones.items() if v != nombre
        }

    def podar(self, nombres_validos: set[str] | None = None) -> None:
        """Descarta nudos fuera de la grilla actual (ejes que ya no existen) y,
        si se da `nombres_validos`, nudos que apuntan a fundaciones inexistentes."""
        limpio: dict[str, str] = {}
        for k, nombre in self.asignaciones.items():
            try:
                i, j = (int(p) for p in k.split(","))
            except (ValueError, AttributeError):
                continue
            if not (0 <= i < self.n_ejes_x and 0 <= j < self.n_ejes_y):
                continue
            if nombres_validos is not None and nombre not in nombres_validos:
                continue
            limpio[k] = nombre
        self.asignaciones = limpio

    def conteo(self, nombres_validos: set[str] | None = None) -> dict[str, int]:
        """Cantidad de nudos asignados a cada fundación (solo las existentes,
        si se pasa `nombres_validos`), ordenado por nombre."""
        cuenta: dict[str, int] = {}
        for nombre in self.asignaciones.values():
            if nombres_validos is not None and nombre not in nombres_validos:
                continue
            cuenta[nombre] = cuenta.get(nombre, 0) + 1
        return dict(sorted(cuenta.items()))

    @property
    def vacia(self) -> bool:
        """True si no hay ninguna fundación asignada en la grilla."""
        return not self.asignaciones

    def to_dict(self) -> dict:
        return {
            "sep_x": [float(s) for s in self.sep_x],
            "sep_y": [float(s) for s in self.sep_y],
            "asignaciones": dict(self.asignaciones),
        }

    @staticmethod
    def from_dict(d: dict | None) -> "Grilla":
        d = d or {}
        def _floats(xs):
            out = []
            for x in xs or []:
                try:
                    out.append(float(x))
                except (TypeError, ValueError):
                    pass
            return out
        asign = {
            str(k): str(v)
            for k, v in (d.get("asignaciones") or {}).items() if v
        }
        return Grilla(sep_x=_floats(d.get("sep_x")), sep_y=_floats(d.get("sep_y")),
                      asignaciones=asign)


@dataclass
class Proyecto:
    """Proyecto: datos de portada (cliente/obra/profesional) + fundaciones."""

    nombre: str
    cliente: str = ""
    obra: str = ""
    ingeniero: str = ""
    matricula: str = ""
    logo_path: str = ""
    fundaciones: list[Fundacion] = field(default_factory=list)
    grilla: Grilla = field(default_factory=Grilla)

    def to_dict(self) -> dict:
        return {
            "nombre": self.nombre,
            "cliente": self.cliente,
            "obra": self.obra,
            "ingeniero": self.ingeniero,
            "matricula": self.matricula,
            "logo_path": self.logo_path,
            "fundaciones": [f.to_dict() for f in self.fundaciones],
            "grilla": self.grilla.to_dict(),
        }

    @staticmethod
    def from_dict(d: dict) -> "Proyecto":
        return Proyecto(
            nombre=d.get("nombre", ""),
            cliente=d.get("cliente", ""),
            obra=d.get("obra", ""),
            ingeniero=d.get("ingeniero", ""),
            matricula=d.get("matricula", ""),
            logo_path=d.get("logo_path", ""),
            fundaciones=[Fundacion.from_dict(f) for f in d.get("fundaciones", [])],
            grilla=Grilla.from_dict(d.get("grilla")),
        )


def carpeta_por_defecto() -> str:
    """Carpeta donde se listan/guardan los proyectos por defecto: la de Fundar dentro de la obra si se abrió desde
    una obra del tablero de IngroTools; si no, Documentos/IngromaFundar/Proyectos."""
    try:
        from ingro_brand.obras import carpeta_activa
        en_obra = carpeta_activa()
    except ImportError:  # núcleo usado sin la carpeta shared/ (scripts, tests del núcleo)
        en_obra = None
    if en_obra is not None:
        return str(en_obra)
    carpeta = os.path.join(os.path.expanduser("~"), "Documents", "IngromaFundar", "Proyectos")
    os.makedirs(carpeta, exist_ok=True)
    return carpeta


def guardar(proyecto: Proyecto, ruta: str) -> None:
    """Guarda `proyecto` como JSON en `ruta` (crea la carpeta si hace falta). Escritura atómica (archivo temporal +
    `os.replace`): si se corta a mitad de camino, el archivo anterior queda intacto."""
    carpeta = os.path.dirname(os.path.abspath(ruta))
    os.makedirs(carpeta, exist_ok=True)
    fd, temporal = tempfile.mkstemp(dir=carpeta, prefix=".tmp_", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(proyecto.to_dict(), f, ensure_ascii=False, indent=2)
        os.replace(temporal, ruta)
    except BaseException:
        try:
            os.remove(temporal)
        except OSError:
            pass            # no tapar el error original con uno de limpieza
        raise


def cargar(ruta: str) -> Proyecto:
    """Carga un `Proyecto` desde un archivo JSON. Lanza `ValueError` si el archivo no es un proyecto de Fundar (si no,
    un JSON de otra herramienta abriría como un proyecto vacío y al guardar se lo pisaría)."""
    with open(ruta, "r", encoding="utf-8") as f:
        try:
            datos = json.load(f)
        except ValueError as exc:
            raise ValueError(f"El archivo está dañado o no es un proyecto ({exc}).") from exc
    if not isinstance(datos, dict) or not isinstance(datos.get("fundaciones"), list):
        raise ValueError("El archivo no es un proyecto de Ingroma Fundar.")
    return Proyecto.from_dict(datos)


def listar_proyectos(carpeta: str | None = None) -> list[str]:
    """Lista las rutas de los `.json` de proyecto en `carpeta` (por defecto,
    `carpeta_por_defecto()`), ordenadas por fecha de modificación descendente."""
    carpeta = carpeta or carpeta_por_defecto()
    rutas = glob.glob(os.path.join(carpeta, "*.json"))
    rutas.sort(key=os.path.getmtime, reverse=True)
    return rutas
