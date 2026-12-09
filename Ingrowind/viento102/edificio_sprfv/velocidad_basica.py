"""Velocidad básica de viento, V.

Fuente normativa: CIRSOC 102-25, Art. 1.5.1 "Velocidad básica de viento"
(Cap. 1, pág. 19-20).

Los mapas de viento (Figuras 1.5-1 A/B/C) son gráficos georreferenciados
que no están digitalizados en este núcleo -- para cualquier punto que no
sea una de las ciudades de la Figura 1.5-1D, la lectura del mapa queda a
cargo del usuario y la interfaz de este bloque recibe V directamente en
m/s.

**Corrección de una nota anterior**: este docstring afirmaba que "el
reglamento no incluye una tabla de localidades con V asociada" -- eso
era incorrecto, se pasó por alto la Figura 1.5-1D ("Velocidades básicas
del viento en ciudades", pág. 41 del PDF) en la verificación original de
este bloque. Esa tabla sí está transcripta y disponible en
``ciudades_viento.py`` (capitales de provincia + algunas ciudades
adicionales que trae el propio reglamento) -- ver ese módulo para la
lista completa y la función ``v_por_ciudad``.

Lo que sí resuelve este módulo es:

1. Qué figura corresponde leer según la Categoría de Riesgo (Art. 1.5.1,
   texto reglamentario literal), para guiar al usuario.
2. Validación básica de la V ingresada.

Pendiente de verificación / fuera de alcance de este bloque: régimen de
excepción de Regiones especiales de viento (Art. 1.5.2) y estimación de V
a partir de datos climáticos regionales (Art. 1.5.3) -- no se implementan
acá porque el prompt de arranque no los pide para el Bloque 1a; si en el
futuro se requieren, hay que verificar sus condiciones de aplicación
contra el PDF antes de codificarlos.
"""

from __future__ import annotations

from .tipos import CategoriaRiesgo

# Art. 1.5.1, texto reglamentario:
#   - Categoría de Riesgo II -> Figura 1.5-1A
#   - Categoría de Riesgo III y IV -> Figura 1.5-1B
#   - Categoría de Riesgo I -> Figura 1.5-1C
_FIGURA_POR_CATEGORIA_RIESGO: dict[CategoriaRiesgo, str] = {
    CategoriaRiesgo.II: "Figura 1.5-1A",
    CategoriaRiesgo.III: "Figura 1.5-1B",
    CategoriaRiesgo.IV: "Figura 1.5-1B",
    CategoriaRiesgo.I: "Figura 1.5-1C",
}


def figura_mapa_viento(categoria_riesgo: CategoriaRiesgo) -> str:
    """Devuelve qué figura del mapa de riesgo de viento corresponde leer.

    Fuente: CIRSOC 102-25, Art. 1.5.1.
    """

    return _FIGURA_POR_CATEGORIA_RIESGO[categoria_riesgo]


_V_PLAUSIBLE_MIN = 30.0  # m/s — por debajo de esto es sospechoso de error de tipeo/unidad
_V_PLAUSIBLE_MAX = 90.0  # m/s — la Fig. 1.5-1D llega a 88,7 m/s (Comodoro Rivadavia, Cat. III/IV)
# Antes era 70 m/s: avisaba en falso para ciudades de la propia Fig. 1.5-1D (Comodoro Rivadavia 77,1/82,7/88,7;
# Bahía Blanca, Rawson, Río Gallegos, Ushuaia y Viedma en Cat. III/IV). Detectado al contrastar con la
# calculadora web «CIRSOC Viento» (2026-12-09, ver estado/13-contraste-cirsoc-viento-web.md).


def validar_velocidad_basica(v: float, categoria_riesgo: CategoriaRiesgo) -> float:
    """Valida una velocidad básica de viento V (m/s) leída por el usuario.

    Fuente: CIRSOC 102-25, Art. 1.5.1. Verifica que el valor sea
    físicamente plausible (positivo) y deja constancia, vía el mensaje de
    error, de qué figura debía haberse consultado. No reemplaza la
    lectura del mapa: este núcleo no digitaliza las Figuras 1.5-1 A/B/C.

    Además emite un `UserWarning` (no bloqueante) si `v` cae fuera del
    rango [30, 90] m/s: el mapa normativo no digitalizado no se puede
    acotar con una excepción dura, pero un valor fuera de ese rango es en
    la práctica casi siempre un error de tipeo o de unidad (p. ej. cargar
    km/h en vez de m/s) y conviene advertirlo.

    Parameters
    ----------
    v:
        Velocidad básica de viento en m/s, leída por el usuario en la
        figura que corresponda según ``categoria_riesgo``.
    categoria_riesgo:
        Categoría de riesgo del edificio (Art. 1.14.1, Tabla 1.14-1).
    """

    if v <= 0:
        figura = figura_mapa_viento(categoria_riesgo)
        raise ValueError(
            f"La velocidad básica de viento V debe ser positiva. "
            f"Verificar el valor leído en {figura} (Art. 1.5.1) "
            f"para Categoría de Riesgo {categoria_riesgo.value}."
        )
    if not (_V_PLAUSIBLE_MIN <= v <= _V_PLAUSIBLE_MAX):
        import warnings
        figura = figura_mapa_viento(categoria_riesgo)
        warnings.warn(
            f"Velocidad básica de viento V={v:g} m/s fuera del rango habitual "
            f"[{_V_PLAUSIBLE_MIN:g}, {_V_PLAUSIBLE_MAX:g}] m/s del mapa de {figura}. "
            "Verificar unidades (¿se cargó km/h en vez de m/s?) y el valor leído.",
            stacklevel=2,
        )
    return v
