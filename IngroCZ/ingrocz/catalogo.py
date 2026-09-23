"""
Catálogo de perfiles C y Z conformados en frío — IngroCZ.

Fuente: catálogos comerciales PENTA-KA S.A. ("Perfil C standard" y "Perfil Z
anidable"), planillas de dimensiones out-to-out (ht/D, bt/Bi/Bj, dt/d, t=r).
Transcripción verbatim de esas tablas (unidades ORIGINALES en mm, tal como
figuran en el catálogo).

Principio de diseño (por qué NO se copian también las propiedades de sección
que trae el catálogo del fabricante — a, g, Jy, Wy, Jz, etc.):
  el Bloque 1 de este proyecto (`geometria_seccion.py`) calcula esas
  propiedades de forma independiente por el método lineal (línea media),
  validado contra referencia analítica y tests de simetría. Guardar además
  los valores del fabricante crearía DOS fuentes de verdad que podrían
  divergir (redondeo, criterio de área, etc.) sin que quede claro cuál usar.
  Este catálogo solo aporta la GEOMETRÍA (ht, bt, dt, t=r) — las propiedades
  se recalculan siempre acá con `geometria_seccion.propiedades_brutas`.

Convención de radio interior: el catálogo publica una sola columna "t=r"
(el radio interior de doblado coincide con el espesor), consistente con la
práctica habitual de perfiles livianos conformados en frío.

Nombres de perfil: se arman como "C {ht}x{bt}x{dt}x{t}" / "Z {D}x{Bi}/{Bj}x{d}x{t}"
(dimensiones en mm, como las conoce el usuario al pedir un perfil).
"""

from __future__ import annotations
from dataclasses import dataclass

from .dominio import PerfilCZ, Acero


# ---------------------------------------------------------------------------
#  PERFIL C STANDARD (PENTA-KA) — columnas: ht, bt, dt, t=r  [mm]
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class PerfilCatalogoC:
    ht: float   # alma, alto total [mm]
    bt: float   # ala, ancho total [mm]
    dt: float   # labio/pestaña, longitud total [mm]
    t: float    # espesor = radio interior [mm]

    @property
    def nombre(self) -> str:
        return f"C {self.ht:g}x{self.bt:g}x{self.dt:g}x{self.t:g}"

    def a_perfil_cz(self, acero: Acero) -> PerfilCZ:
        """Arma un PerfilCZ (en cm, ver convención de unidades del proyecto)."""
        return PerfilCZ(
            tipo="C", H=self.ht / 10.0, B=self.bt / 10.0, D=self.dt / 10.0,
            t=self.t / 10.0, R=self.t / 10.0, acero=acero,
        )


# (ht, bt, dt, t) en mm — Perfil C standard PENTA-KA, tablas pág. 5-8.
_DATOS_C: list[tuple[float, float, float, float]] = [
    (51.2, 26.2, 11.60, 1.60), (52.0, 27.0, 12.00, 2.00),
    (60, 40, 15, 0.90), (60, 40, 15, 1.25), (60, 40, 15, 1.60),
    (60, 40, 15, 2.00), (60, 40, 15, 2.50), (60, 40, 15, 3.20),
    (80, 40, 15, 0.90), (80, 40, 15, 1.25), (80, 40, 15, 1.60),
    (80, 40, 15, 2.00), (80, 40, 15, 2.50), (80, 40, 20, 3.20),
    (80, 50, 15, 0.90), (80, 50, 15, 1.25), (80, 50, 15, 1.60),
    (80, 50, 15, 2.00), (80, 50, 20, 2.50), (80, 50, 20, 3.20),
    (93, 50, 22.5, 1.60), (93, 50, 22.5, 2.00), (93, 50, 22.5, 2.50), (93, 50, 22.5, 3.20),
    (100, 40, 15, 0.90), (100, 40, 15, 1.25), (100, 40, 15, 1.60),
    (100, 40, 15, 2.00), (100, 40, 15, 2.50), (100, 40, 20, 3.20),
    (100, 50, 15, 0.90), (100, 50, 15, 1.25), (100, 50, 15, 1.60),
    (100, 50, 15, 2.00), (100, 50, 20, 2.50), (100, 50, 20, 3.20),
    (103, 25, 20, 1.60), (103, 25, 20, 2.00),
    (120, 40, 15, 1.60), (120, 40, 15, 2.00), (120, 40, 15, 2.50),
    (120, 50, 15, 1.60), (120, 50, 15, 2.00), (120, 50, 15, 2.50), (120, 50, 15, 3.20),
    (120, 50, 20, 1.60), (120, 50, 20, 2.00), (120, 50, 20, 2.50), (120, 50, 20, 3.20),
    (140, 50, 20, 1.60), (140, 50, 20, 2.00), (140, 50, 20, 2.50), (140, 50, 20, 3.20),
    (140, 60, 20, 1.60), (140, 60, 20, 2.00), (140, 60, 20, 2.50), (140, 60, 20, 3.20),
    (140, 80, 30, 2.00), (140, 80, 30, 2.50), (140, 80, 30, 3.20), (140, 80, 30, 4.75),
    (140, 100, 30, 4.75),
    (150, 50, 20, 1.60), (150, 50, 20, 2.00), (150, 50, 20, 2.50), (150, 50, 20, 3.20),
    (160, 50, 20, 1.60), (160, 50, 20, 2.00), (160, 50, 20, 2.50), (160, 50, 20, 3.20),
    (160, 60, 20, 1.60), (160, 60, 20, 2.00), (160, 60, 20, 2.50), (160, 60, 20, 3.20),
    (160, 80, 30, 4.75), (160, 100, 30, 4.75),
    (180, 50, 20, 1.60), (180, 50, 20, 2.00), (180, 50, 20, 2.50), (180, 50, 20, 3.20),
    (180, 60, 20, 1.60), (180, 60, 20, 2.00), (180, 60, 20, 2.50), (180, 60, 20, 3.20),
    (180, 70, 25, 1.60), (180, 70, 25, 2.00), (180, 70, 25, 2.50), (180, 70, 25, 3.20),
    (180, 80, 30, 2.00), (180, 80, 30, 2.50), (180, 80, 30, 3.20), (180, 80, 30, 4.75),
    (180, 100, 30, 2.50), (180, 100, 30, 3.20), (180, 100, 30, 4.75),
    (200, 40, 15, 1.25),
    (200, 60, 20, 1.60), (200, 60, 20, 2.00), (200, 60, 20, 2.50), (200, 60, 20, 3.20),
    (200, 80, 30, 1.60), (200, 80, 30, 2.00), (200, 80, 30, 2.50), (200, 80, 30, 3.20), (200, 80, 30, 4.75),
    (200, 100, 30, 2.00), (200, 100, 30, 2.50), (200, 100, 30, 3.20), (200, 100, 30, 4.75),
    (220, 80, 30, 1.60), (220, 80, 30, 2.00), (220, 80, 30, 2.50), (220, 80, 30, 3.20), (220, 80, 30, 4.75),
    (220, 100, 30, 2.50), (220, 100, 30, 3.20), (220, 100, 30, 4.75),
    (240, 80, 30, 1.60), (240, 80, 30, 2.00), (240, 80, 30, 2.50), (240, 80, 30, 3.20), (240, 80, 30, 4.75),
    (240, 100, 30, 2.50), (240, 100, 30, 3.20), (240, 100, 30, 4.75),
    (260, 80, 30, 2.50), (260, 80, 30, 3.20), (260, 80, 30, 4.75),
    (260, 100, 30, 2.50), (260, 100, 30, 3.20), (260, 100, 30, 4.75),
    (280, 80, 30, 2.50), (280, 80, 30, 3.20), (280, 80, 30, 4.75),
    (280, 100, 30, 2.50), (280, 100, 30, 3.20), (280, 100, 30, 4.75),
    (300, 80, 30, 2.00), (300, 80, 30, 2.50), (300, 80, 30, 3.20), (300, 80, 30, 4.75),
    (300, 90, 30, 2.50), (300, 90, 30, 3.20), (300, 90, 30, 4.75),
    (300, 100, 35, 3.20), (300, 100, 35, 4.75),
    (320, 80, 35, 3.20), (320, 80, 35, 4.75),
    (320, 100, 35, 3.20), (320, 100, 35, 4.75),
    (340, 80, 35, 3.20), (340, 80, 35, 4.75),
    (340, 100, 35, 3.20), (340, 100, 35, 4.75),
    (360, 80, 35, 3.20), (360, 80, 35, 4.75),
    (360, 100, 35, 3.20), (360, 100, 35, 4.75),
    (380, 80, 35, 3.20), (380, 80, 35, 4.75),
    (380, 100, 35, 3.20), (380, 100, 35, 4.75),
    (400, 80, 35, 3.20), (400, 80, 35, 4.75),
    (400, 100, 35, 3.20), (400, 100, 35, 4.75),
    (420, 80, 35, 3.20), (420, 80, 35, 4.75),
    (420, 100, 35, 3.20), (420, 100, 35, 4.75),
    (440, 80, 35, 3.20), (440, 80, 35, 4.75),
    (440, 100, 35, 3.20), (440, 100, 35, 4.75),
    (460, 80, 35, 3.20), (460, 80, 35, 4.75),
    (460, 100, 35, 3.20), (460, 100, 35, 4.75),
    (480, 80, 35, 3.20), (480, 80, 35, 4.75),
    (480, 100, 35, 3.20), (480, 100, 35, 4.75),
    (500, 80, 30, 4.75),
    (500, 100, 35, 4.75),
]

CATALOGO_C: list[PerfilCatalogoC] = [PerfilCatalogoC(*d) for d in _DATOS_C]


# ---------------------------------------------------------------------------
#  PERFIL Z ANIDABLE (PENTA-KA) — columnas: D, Bi, Bj, d, t=r  [mm]
#  Bi (ala 1) y Bj (ala 2) son DISTINTOS a propósito: es lo que permite que
#  un perfil anide dentro del otro. Ver PerfilCZ.B2 en dominio.py.
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class PerfilCatalogoZ:
    D: float    # alma, alto total [mm]
    Bi: float   # ala 1, ancho [mm]
    Bj: float   # ala 2, ancho [mm]
    d: float    # labio/pestaña, longitud total [mm]
    t: float    # espesor = radio interior [mm]

    @property
    def nombre(self) -> str:
        return f"Z {self.D:g}x{self.Bi:g}/{self.Bj:g}x{self.d:g}x{self.t:g}"

    def a_perfil_cz(self, acero: Acero) -> PerfilCZ:
        """Arma un PerfilCZ (en cm) con B2 ≠ B (alas anidables)."""
        return PerfilCZ(
            tipo="Z", H=self.D / 10.0, B=self.Bi / 10.0, B2=self.Bj / 10.0,
            D=self.d / 10.0, t=self.t / 10.0, R=self.t / 10.0, acero=acero,
        )


# (D, Bi, Bj, d, t) en mm — Perfil Z anidable PENTA-KA, tabla pág. 2.
_DATOS_Z: list[tuple[float, float, float, float, float]] = [
    (80, 50, 45, 15, 1.60), (80, 50, 45, 15, 2.00),
    (100, 60, 55, 15, 1.60), (100, 60, 55, 15, 2.00), (100, 60, 55, 15, 2.50), (100, 60, 55, 15, 3.20),
    (120, 60, 55, 15, 1.60), (120, 60, 55, 15, 2.00), (120, 60, 55, 15, 2.50), (120, 60, 55, 15, 3.20),
    (140, 60, 55, 20, 1.60), (140, 60, 55, 20, 2.00), (140, 60, 55, 20, 2.50), (140, 60, 55, 20, 3.20),
    (160, 60, 55, 20, 1.60), (160, 60, 55, 20, 2.00), (160, 60, 55, 20, 2.50), (160, 60, 55, 20, 3.20),
    (180, 60, 55, 25, 2.00), (180, 60, 55, 25, 2.50), (180, 60, 55, 25, 3.20),
    (180, 80, 72, 25, 2.00), (180, 80, 72, 25, 2.50), (180, 80, 72, 25, 3.20),
    (200, 60, 55, 25, 2.00), (200, 60, 55, 25, 2.50), (200, 60, 55, 25, 3.20),
    (200, 80, 72, 25, 2.00), (200, 80, 72, 25, 2.50), (200, 80, 72, 25, 3.20),
    (220, 80, 72, 25, 2.00), (220, 80, 72, 25, 2.50), (220, 80, 72, 25, 3.20),
    (240, 80, 72, 25, 2.00), (240, 80, 72, 25, 2.50), (240, 80, 72, 25, 3.20),
    (260, 80, 72, 25, 2.00), (260, 80, 72, 25, 2.50), (260, 80, 72, 25, 3.20),
    (280, 80, 72, 25, 2.00), (280, 80, 72, 25, 2.50), (280, 80, 72, 25, 3.20),
    (300, 80, 72, 25, 2.00), (300, 80, 72, 25, 2.50), (300, 80, 72, 25, 3.20),
]

CATALOGO_Z: list[PerfilCatalogoZ] = [PerfilCatalogoZ(*d) for d in _DATOS_Z]


# ---------------------------------------------------------------------------
#  Búsqueda
# ---------------------------------------------------------------------------
def buscar_c(nombre: str) -> PerfilCatalogoC:
    for p in CATALOGO_C:
        if p.nombre == nombre:
            return p
    raise KeyError(f"Perfil C {nombre!r} no está en el catálogo.")


def buscar_z(nombre: str) -> PerfilCatalogoZ:
    for p in CATALOGO_Z:
        if p.nombre == nombre:
            return p
    raise KeyError(f"Perfil Z {nombre!r} no está en el catálogo.")
