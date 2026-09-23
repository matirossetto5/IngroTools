"""
Tests de distribución de presiones (§4 / A.1).

Estrategia de validación:
  - LINEAL: comparación con fórmula analítica σ = N/A(1 ± 6e/dim).
  - UNIAXIAL: fórmula cerrada de la cuña (Bowles) + equilibrio de fuerza.
  - BIAXIAL: auto-consistencia de equilibrio (integrar el plano hallado debe
    recuperar N, N·e_x, N·e_y). Cross-check con Bowles pendiente (# TODO).
"""

import math

import pytest

from fundar.core.geometria import Base
from fundar.core.solicitaciones import EsfuerzosFundacion
from fundar.calculo.presiones import (
    distribucion_presiones,
    esta_en_kern,
    CasoPresion,
    _despegue_biaxial,
)


def _base():
    return Base(L=2.0, B=3.0, h=0.4, Df=1.0, recubrimiento=0.075)


def test_centrica_uniforme():
    base = _base()
    esf = EsfuerzosFundacion(N_total=600.0, e_x=0.0, e_y=0.0, Vx=0, Vy=0)
    p = distribucion_presiones(esf, base)
    assert p.caso is CasoPresion.LINEAL
    assert not p.hay_despegue
    # σ uniforme = 600 / (2*3) = 100 kPa... en MPa: 600/6 = 100 (unidades kN/m² = kPa)
    esperado = 600.0 / base.area
    assert all(math.isclose(s, esperado, rel_tol=1e-12) for s in p.sigma_esquinas)


def test_lineal_en_borde_del_kern():
    base = _base()  # L=2 -> kern en x: L/6 = 0.3333
    # e_x justo en el vértice del kern: sigma_min debe dar ~0
    esf = EsfuerzosFundacion(N_total=600.0, e_x=base.L / 6.0, e_y=0.0, Vx=0, Vy=0)
    assert esta_en_kern(esf.e_x, esf.e_y, base)
    p = distribucion_presiones(esf, base)
    assert p.caso is CasoPresion.LINEAL
    assert math.isclose(p.sigma_min, 0.0, abs_tol=1e-9)
    # σ_max = N/A (1 + 6*(L/6)/L) = 2 N/A
    assert math.isclose(p.sigma_max, 2.0 * 600.0 / base.area, rel_tol=1e-9)


def test_despegue_uniaxial_cuna():
    base = _base()  # L=2, B=3
    N = 600.0
    e = 0.5  # > L/6=0.333 -> despegue en dirección x
    esf = EsfuerzosFundacion(N_total=N, e_x=e, e_y=0.0, Vx=0, Vy=0)
    assert not esta_en_kern(esf.e_x, esf.e_y, base)
    p = distribucion_presiones(esf, base)
    assert p.caso is CasoPresion.DESPEGUE_UNIAXIAL
    # largo comprimido = 3(L/2 - e) = 3(1 - 0.5) = 1.5 ; area = B*1.5 = 4.5
    assert math.isclose(p.area_comprimida, 3.0 * (base.L / 2 - e) * base.B, rel_tol=1e-12)
    # σ_max = 2N/(B*largo) ; equilibrio: 0.5*σ_max*area = N
    assert math.isclose(0.5 * p.sigma_max * p.area_comprimida, N, rel_tol=1e-9)


def test_despegue_biaxial_equilibrio():
    base = _base()  # L=2, B=3
    N = 600.0
    # Ambas excentricidades fuera del kern combinado: 6ex/L + 6ey/B > 1
    e_x, e_y = 0.45, 0.65
    assert (6 * e_x / base.L + 6 * e_y / base.B) > 1.0
    esf = EsfuerzosFundacion(N_total=N, e_x=e_x, e_y=e_y, Vx=0, Vy=0)
    p = distribucion_presiones(esf, base)
    assert p.caso is CasoPresion.DESPEGUE_BIAXIAL
    assert p.hay_despegue
    assert p.plano is not None
    # Auto-consistencia: re-integrar el plano hallado y recuperar N, N·e_x, N·e_y.
    import numpy as np
    from fundar.calculo.presiones import _integrar_plano

    a, b, c = p.plano
    n = 400
    xs = np.linspace(-base.L / 2, base.L / 2, n, endpoint=False) + base.L / (2 * n)
    ys = np.linspace(-base.B / 2, base.B / 2, n, endpoint=False) + base.B / (2 * n)
    XC, YC = np.meshgrid(xs, ys, indexing="ij")
    dA = (base.L / n) * (base.B / n)
    F, Mx, My = _integrar_plano(a, b, c, XC.ravel(), YC.ravel(), dA)
    assert math.isclose(F, N, rel_tol=2e-3)
    assert math.isclose(Mx, N * e_x, rel_tol=3e-3)
    assert math.isclose(My, N * e_y, rel_tol=3e-3)
    # Todas las presiones de contacto deben ser de compresión (>=0).
    assert p.sigma_min >= 0.0
    assert p.sigma_max > 0.0


def test_despegue_biaxial_resultante_fuera_de_base_levanta_error():
    """Con la resultante fuera de la planta de la base (|e_y| ≥ B/2) no existe
    distribución de presión de contacto de equilibrio: el solver debe levantar
    ValueError en lugar de devolver un plano divergente con σ ~ 10¹⁵ kPa."""
    base = _base()   # L=2, B=3 -> B/2 = 1.5
    N = 500.0
    esf = EsfuerzosFundacion(N_total=N, e_x=0.1, e_y=2.0, Vx=0, Vy=0)  # e_y > B/2
    with pytest.raises(ValueError):
        _despegue_biaxial(esf, base)


def test_despegue_biaxial_valido_produce_presiones_fisicas():
    """Despegue biaxial con la resultante dentro de la base (aunque fuera del
    kern): la presión máxima debe ser finita y físicamente razonable, no
    divergir (contra-prueba del guard de convergencia)."""
    base = _base()   # L=2, B=3
    esf = EsfuerzosFundacion(N_total=600.0, e_x=0.1, e_y=1.2, Vx=0, Vy=0)  # < B/2=1.5
    p = _despegue_biaxial(esf, base)
    assert p.caso is CasoPresion.DESPEGUE_BIAXIAL
    assert 0.0 < p.sigma_max < 1.0e4   # kPa, orden físico (no 10¹⁵)
