"""
Conducciones a presion: perdida de carga por friccion (Darcy-Weisbach) y
localizadas, con el factor de friccion del diagrama de Moody.

A diferencia de los conductales pluviales (seccion llena por gravedad, Manning)
o las bajantes (flujo anular), un conducto a presion corre lleno y empujado por
una diferencia de carga. Para un tramo de diametro D y longitud L:

    V   = Q / A,  A = pi*D^2/4                         velocidad media   [m/s]
    Re  = V*D / nu                                     Reynolds          [-]
    hf  = f * (L/D) * V^2 / (2g)                       friccion          [m]
    hm  = (sum K) * V^2 / (2g)                         localizadas       [m]
    H   = hf + hm                                      perdida total     [m]

El factor de friccion f sale de:
    - Re <= 2000 (laminar):  f = 64/Re  (Hagen-Poiseuille).
    - Re >= 4000 (turbulento): ecuacion de Colebrook-White,
          1/sqrt(f) = -2*log10( (e/D)/3,7 + 2,51/(Re*sqrt(f)) )
      resuelta por iteracion (es la misma curva del diagrama de Moody).
    - 2000 < Re < 4000 (transicion, flujo inestable): el diagrama de Moody no
      da curva; se interpola linealmente entre f(2000) laminar y f(4000)
      turbulento, y el resultado lo marca como "transicion" (debe tomarse
      como orientativo).

Rugosidades y viscosidades: `datos.rugosidad` y `datos.viscosidad`.
Sin dependencias externas (solo la libreria estandar).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

GRAVEDAD = 9.80665  # [m/s2]

RE_LAMINAR_MAX = 2000.0
RE_TURBULENTO_MIN = 4000.0


@dataclass
class ResultadoPresion:
    caudal: float            # Q [m3/s]
    diametro: float          # D [m]
    longitud: float          # L [m]
    velocidad: float         # V [m/s]
    reynolds: float          # Re [-]
    rugosidad_relativa: float  # e/D [-]
    factor_friccion: float   # f [-]
    regimen: str             # "laminar" | "transicion" | "turbulento"
    perdida_friccion: float  # hf [m]
    perdida_localizada: float  # hm [m]
    perdida_total: float     # H = hf + hm [m]
    gradiente: float         # J = hf / L [m/m]

    def presion_perdida_kpa(self, densidad: float) -> float:
        """Caida de presion equivalente a la perdida total [kPa]. La perdida esta en metros de columna DEL FLUIDO, asi
        que hace falta su densidad [kg/m3] (`datos.viscosidad.densidad`)."""
        return densidad * GRAVEDAD * self.perdida_total / 1000.0


REGIMENES = {"laminar": "laminar", "transicion": "transición", "turbulento": "turbulento"}  # clave -> como se muestra


def reynolds(velocidad: float, diametro: float, nu: float) -> float:
    """Re = V*D/nu, con nu la viscosidad cinematica [m2/s]."""
    if diametro <= 0 or nu <= 0:
        raise ValueError("El diámetro y la viscosidad deben ser mayores que cero.")
    return abs(velocidad) * diametro / nu


def _colebrook(re: float, e_rel: float) -> float:
    """Factor de friccion turbulento por Colebrook-White (iteracion en 1/sqrt(f))."""
    # Semilla: Swamee-Jain (explicita, error < 1-2 %).
    f0 = 0.25 / math.log10(e_rel / 3.7 + 5.74 / re ** 0.9) ** 2
    x = 1.0 / math.sqrt(f0)
    for _ in range(100):
        x_nuevo = -2.0 * math.log10(e_rel / 3.7 + 2.51 * x / re)
        if abs(x_nuevo - x) < 1e-13:
            x = x_nuevo
            break
        x = x_nuevo
    return 1.0 / (x * x)


def factor_friccion(re: float, rugosidad_relativa: float) -> tuple[float, str]:
    """(f, regimen) segun el diagrama de Moody para Re y e/D dados."""
    if re <= 0:
        raise ValueError("El número de Reynolds debe ser mayor que cero.")
    if rugosidad_relativa < 0:
        raise ValueError("La rugosidad relativa no puede ser negativa.")
    if re <= RE_LAMINAR_MAX:
        return 64.0 / re, "laminar"
    if re >= RE_TURBULENTO_MIN:
        return _colebrook(re, rugosidad_relativa), "turbulento"
    f_lam = 64.0 / RE_LAMINAR_MAX
    f_turb = _colebrook(RE_TURBULENTO_MIN, rugosidad_relativa)
    t = (re - RE_LAMINAR_MAX) / (RE_TURBULENTO_MIN - RE_LAMINAR_MAX)
    return f_lam + t * (f_turb - f_lam), "transicion"


def perdida_tramo(caudal_m3s: float, diametro_m: float, longitud_m: float,
                  rugosidad_m: float, nu: float,
                  suma_k: float = 0.0) -> ResultadoPresion:
    """Perdida de carga de un tramo recto de diametro constante.

    `rugosidad_m` es la rugosidad absoluta e en METROS (ojo: las tablas de
    `datos.rugosidad` estan en mm). `suma_k` es la suma de coeficientes de
    perdida localizada de accesorios (codos, valvulas, entradas, ...)."""
    if caudal_m3s <= 0:
        raise ValueError("El caudal debe ser mayor que cero.")
    if diametro_m <= 0 or longitud_m <= 0:
        raise ValueError("El diámetro y la longitud deben ser mayores que cero.")
    if rugosidad_m < 0 or suma_k < 0:
        raise ValueError("La rugosidad y la suma de K no pueden ser negativas.")

    area = math.pi * diametro_m ** 2 / 4.0
    v = caudal_m3s / area
    re = reynolds(v, diametro_m, nu)
    e_rel = rugosidad_m / diametro_m
    f, regimen = factor_friccion(re, e_rel)

    carga_velocidad = v ** 2 / (2.0 * GRAVEDAD)
    hf = f * (longitud_m / diametro_m) * carga_velocidad
    hm = suma_k * carga_velocidad
    return ResultadoPresion(
        caudal=caudal_m3s, diametro=diametro_m, longitud=longitud_m, velocidad=v,
        reynolds=re, rugosidad_relativa=e_rel, factor_friccion=f, regimen=regimen,
        perdida_friccion=hf, perdida_localizada=hm, perdida_total=hf + hm,
        gradiente=hf / longitud_m)


def caudal_para_perdida(perdida_total_m: float, diametro_m: float, longitud_m: float,
                        rugosidad_m: float, nu: float, suma_k: float = 0.0) -> float:
    """Caudal [m3/s] que produce exactamente `perdida_total_m` de carga en el
    tramo (problema inverso: carga disponible -> caudal). Biseccion sobre
    `perdida_tramo`, que crece monotonamente con Q."""
    if perdida_total_m <= 0:
        raise ValueError("La carga disponible debe ser mayor que cero.")
    bajo, alto = 1e-9, 1.0
    while perdida_tramo(alto, diametro_m, longitud_m, rugosidad_m, nu, suma_k).perdida_total \
            < perdida_total_m:
        alto *= 2.0
        if alto > 1e6:
            raise ValueError("No se pudo acotar el caudal para esa carga.")
    for _ in range(200):
        medio = 0.5 * (bajo + alto)
        h = perdida_tramo(medio, diametro_m, longitud_m, rugosidad_m, nu, suma_k).perdida_total
        if h < perdida_total_m:
            bajo = medio
        else:
            alto = medio
        if alto - bajo < 1e-12 * alto:
            break
    return 0.5 * (bajo + alto)
