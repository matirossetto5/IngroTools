"""C&R de Edificio, Parte 2: edificios cerrados, parcialmente cerrados o
parcialmente abiertos con h > 20 m (CIRSOC 102-25, Cap. 5, Art. 5.4).

A diferencia de la Parte 1 (Procedimiento Envolvente, qh único para todo
el edificio), la Parte 2 usa el Procedimiento Direccional: la presión
dinámica varía según la superficie (pared a barlovento evaluada a la
altura z del punto; el resto, a la altura h) y según si la presión
interna que corresponde es positiva o negativa (Art. 5.4.2).

Fuente normativa:
- Art. 5.4.1 "Condiciones", Art. 5.4.2 "Presiones de viento de diseño",
  Ec. (5.4-1), Tabla 5.4-1 (pág. Cap.5-148 a 151 del PDF).
- Figura 5.4-1 "Coeficientes de presión externa (GCp) - Paredes y
  cubiertas", para paredes y cubiertas con theta<=7° (pág. Cap.5-182,
  verificada renderizando la imagen a 600dpi -- sin tabla de ecuaciones
  en el texto, igual que las Figs. 5.3-4, 5.3-5 y 5.3-6; método de
  calibración píxel-a-píxel documentado en ESTADO_PROYECTO.md).

Para theta>7°, el Art. 5.4.2 remite a figuras YA implementadas en
``coeficientes_presion_cr`` (Figs. 5.3-2A-G para dos/cuatro aguas,
5.3-5A/B para vertiente única, 5.3-7 cúpula, 5.3-8 abovedada,
consumiendo qh según la exposición) -- no se duplica esa lógica acá; la
Tabla 5.4-1, Paso 6, es la referencia normativa de este dispatch por
theta, a cargo de quien arme el pipeline completo.
"""

from __future__ import annotations

from dataclasses import dataclass

from .coeficientes_presion_cr import CasosCpCR, ZonaCubierta, ZonaPared, gcp_multitramo_log

# --- Figura 5.4-1: paredes y cubiertas con theta<=7° ------------------------
# Sin tabla de ecuaciones en el texto. Valores leídos de la imagen de la
# pág. 200 del PDF a 600dpi, con el mismo método de calibración píxel-a-píxel
# (regresión lineal sobre grillas detectadas + seguimiento de curvas por
# continuidad) usado para la Fig. 5.3-6. Las 5 curvas negativas resultaron
# ser, cada una, un único tramo log-lineal de A=1 a A=50 m2 (sin quiebre
# intermedio, a diferencia de la Fig. 5.3-6) -- verificado con desviación
# estándar del ajuste <=0,03 en GCp sobre todo el rango.

_H_MAYOR_20_TECHO_NEGATIVO: dict[ZonaCubierta, list[tuple[float, float]]] = {
    ZonaCubierta.ZONA_1: [(1.0, -1.4), (50.0, -0.9)],
    ZonaCubierta.ZONA_2: [(1.0, -2.3), (50.0, -1.6)],
    ZonaCubierta.ZONA_3: [(1.0, -3.2), (50.0, -2.3)],
}

_H_MAYOR_20_PARED_NEGATIVO: dict[ZonaPared, list[tuple[float, float]]] = {
    ZonaPared.ZONA_4: [(1.0, -0.9), (50.0, -0.7)],
    ZonaPared.ZONA_5: [(1.0, -1.8), (50.0, -1.0)],
}

_H_MAYOR_20_PARED_POSITIVO: list[tuple[float, float]] = [(2.0, 0.90), (50.0, 0.60)]
"""Fig. 5.4-1: una única curva positiva, compartida por Zona 4 y Zona 5
(el gráfico solo rotula "(4)(5)" juntas). El quiebre está en A=2 m2, no
en A=1 m2 como en el resto de las figuras del capítulo -- verificado
explícitamente por ser un valor atípico (la curva permanece plana hasta
la línea de grilla A=2, no A=1)."""


def gcp_cubierta_pared_h_mayor_20(zona: ZonaCubierta, area_m2: float) -> CasosCpCR:
    """GCp de cubierta (Fig. 5.4-1), edificios h>20 m, theta<=7°.

    Fuente: CIRSOC 102-25, Fig. 5.4-1, Nota 6: "Los coeficientes son
    para techos con ángulo theta<=7°. Para otras configuraciones de
    cubierta ver el artículo 5.4.2" (que remite a las Figs. 5.3-2A-G,
    5.3-5A/B, 5.3-7 y 5.3-8, ya implementadas en
    ``coeficientes_presion_cr``).

    Sin caso positivo: la Fig. 5.4-1 solo grafica una curva positiva
    para las Zonas 4 y 5 (paredes); las Zonas 1/2/3 (cubierta) no
    tienen curva positiva en esta figura -- se devuelve positivo=0,0,
    documentado explícitamente (no es "no verificado", es lo que
    literalmente muestra el gráfico: sin succión externa positiva
    definida para cubiertas de baja pendiente en edificios altos).
    """

    if zona not in _H_MAYOR_20_TECHO_NEGATIVO:
        raise ValueError(f"Fig. 5.4-1 no define la zona de cubierta {zona} (solo Zonas 1, 2 y 3).")
    negativo = gcp_multitramo_log(area_m2, _H_MAYOR_20_TECHO_NEGATIVO[zona])
    return CasosCpCR(positivo=0.0, negativo=negativo)


def gcp_pared_h_mayor_20(zona: ZonaPared, area_m2: float) -> CasosCpCR:
    """GCp de pared (Fig. 5.4-1), edificios h>20 m.

    Fuente: CIRSOC 102-25, Fig. 5.4-1. Nota 4: "Con valores positivos
    de (GCp) se debe usar qz y con valores negativos se debe usar qh"
    -- la selección de q según el signo la resuelve
    ``calcular_presion_h_mayor_20`` (Ec. 5.4-1), no esta función.
    """

    negativo = gcp_multitramo_log(area_m2, _H_MAYOR_20_PARED_NEGATIVO[zona])
    positivo = gcp_multitramo_log(area_m2, _H_MAYOR_20_PARED_POSITIVO)
    return CasosCpCR(positivo=positivo, negativo=negativo)


def zona_techo_con_parapeto(zona: ZonaCubierta, altura_parapeto_m: float, theta: float) -> ZonaCubierta:
    """Fuente: Fig. 5.4-1, Nota 7: "Si se proporciona un parapeto de 1 m
    o más alto alrededor del perímetro de la cubierta con theta<=10°,
    la Zona 3 se tratará como Zona 2." Sustituye Zona 3 por Zona 2
    cuando corresponde; para el resto de las zonas no hace nada.
    """

    if zona == ZonaCubierta.ZONA_3 and theta <= 10.0 and altura_parapeto_m >= 1.0:
        return ZonaCubierta.ZONA_2
    return zona


def calcular_a_h_mayor_20(menor_dimension_horizontal: float) -> float:
    """Distancia de borde 'a' (m) de la Fig. 5.4-1.

    Fuente: Fig. 5.4-1, Notación: "a = 10% de la menor dimensión
    horizontal, pero no menos de 1 m" -- fórmula más simple que la de
    la Fig. 5.3-1 (``calcular_a``): sin el término 0,4h ni el piso del
    4% de la dimensión horizontal, solo el piso de 1 m.
    """

    if menor_dimension_horizontal <= 0:
        raise ValueError("menor_dimension_horizontal debe ser > 0.")
    return max(0.10 * menor_dimension_horizontal, 1.0)


# --- Ensamblado: Ec. (5.4-1) -------------------------------------------------


@dataclass(frozen=True)
class PresionesDinamicasH20:
    """Conjunto de presiones dinámicas (N/m2) que requiere la Ec. 5.4-1
    para UN punto de la envolvente del edificio.

    Fuente: Art. 5.4.2:
    - ``q``: qz (pared a barlovento, a la altura z del punto) o qh
      (resto de las superficies).
    - ``qi_negativo``: siempre qh (paredes y cubiertas de edificios
      cerrados, y presión interna negativa en parcialmente
      cerrados/abiertos).
    - ``qi_positivo``: qz evaluada a la altura de la abertura más alta
      que podría afectar la presión interna positiva (parcialmente
      cerrados/abiertos); conservadoramente puede tomarse = qh (mismo
      criterio que el Bloque 1f del SPRFV, Art. 2.4.1).
    """

    q: float
    qi_negativo: float
    qi_positivo: float


def calcular_presion_h_mayor_20(
    dinamicas: PresionesDinamicasH20,
    gcp: CasosCpCR,
    gcpi_positivo: float,
    gcpi_negativo: float,
) -> CasosCpCR:
    """Presiones de viento de diseño (positiva y negativa), en N/m2, para
    un punto de C&R de un edificio h>20 m.

    Fuente: CIRSOC 102-25, Art. 5.4.2, Ec. (5.4-1):
    p = q*(GCp) - qi*(GCpi)

    Se evalúan los dos casos de la envolvente (Nota 5 de la Fig. 5.4-1 /
    Nota 4 de las figs. de Parte 1: cada elemento se diseña para las
    presiones máximas positivas y negativas), combinando GCp con el
    GCpi que MÁS desfavorece (no el que alivia):
    - positivo: ``gcp.positivo`` con presión interna negativa
      (``gcpi_negativo`` y ``dinamicas.qi_negativo``).
    - negativo: ``gcp.negativo`` con presión interna positiva
      (``gcpi_positivo`` y ``dinamicas.qi_positivo``).

    ``dinamicas.q`` es el mismo para ambos casos (Nota 4 de la Fig.
    5.4-1 selecciona q según el signo de GCp, no de GCpi; ``dinamicas``
    ya debe traer el q correcto para la superficie en cuestión -- ver
    docstring de ``PresionesDinamicasH20``).
    """

    p_positivo = dinamicas.q * gcp.positivo - dinamicas.qi_negativo * gcpi_negativo
    p_negativo = dinamicas.q * gcp.negativo - dinamicas.qi_positivo * gcpi_positivo
    return CasosCpCR(positivo=p_positivo, negativo=p_negativo)
