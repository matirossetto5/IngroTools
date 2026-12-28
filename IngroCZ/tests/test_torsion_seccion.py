"""
Tests de `ingrocz/torsion_seccion.py` (centro de corte x0,y0 y Cw).

No hay ejemplos de aplicación de CIRSOC 303, así que la validación se hace contra tres resultados de LIBRO
DE TEXTO, ajenos al método de coordenada sectorial implementado acá:

  1. Ángulo (L, dos alas rectas que se cruzan en un vértice, sin dobleces
     intermedios): el centro de corte de un ángulo de pared delgada está
     EXACTAMENTE en el vértice (resultado clásico y muy conocido — con el
     vértice como polo, el radio vector polo->punto es siempre paralelo a
     cada ala, así que el área sectorial barrida es cero en todo punto:
     ω≡0 y por lo tanto también Cw=0 exactamente). Es una prueba fuerte:
     dos cantidades (x0,y0 y Cw) que deben dar CERO con precisión exacta,
     no aproximada.

  2. Canal SIN labio (perfil U de pared delgada, espesor uniforme):
     fórmula clásica de Timoshenko para la distancia del centro de corte
     al eje del alma, e = 3b²/(6b+h) (b=proyección del ala desde el eje
     del alma, h=altura entre ejes de alas). No se deduce con coordenada
     sectorial en este archivo — es una fórmula de resistencia de
     materiales independiente.

  3. Perfiles C/Z reales del catálogo: chequeos de simetría (C: y0≈0 por
     estar el eje x sobre el eje de simetría; Z simétrica B=B2: x0≈y0≈0,
     resultado conocido de que el centro de corte de una sección con
     simetría PUNTUAL coincide con el baricentro).

ω es lineal en cada tramo recto, así que las integrales son exactas: partir
un tramo en otros más chicos no puede cambiar el resultado.
"""
import pytest

from ingrocz.geometria_seccion import polilineas_seccion, propiedades_brutas, propiedades_desde_segmentos, segmentos_de
from ingrocz.torsion_seccion import propiedades_torsion, propiedades_torsion_desde_segmentos
from ingrocz.dominio import Acero, PerfilCZ
from ingrocz.catalogo import CATALOGO_C, CATALOGO_Z


ACERO = Acero(Fy=23.5, Fu=41.0)


def _partir(segmentos, n):
    """Cada segmento recto, en `n` iguales."""
    def punto(p, q, k):
        return (p[0] + (q[0] - p[0]) * k / n, p[1] + (q[1] - p[1]) * k / n)
    return [(punto(p, q, k), punto(p, q, k + 1)) for p, q in segmentos for k in range(n)]


# ---------------------------------------------------------------------------
#  1) ÁNGULO (L) — centro de corte exactamente en el vértice, Cw exacto = 0
# ---------------------------------------------------------------------------
def test_angulo_centro_de_corte_en_el_vertice():
    t = 0.3
    # Vértice en el origen; alas de distinta longitud (caso asimétrico, para
    # que el resultado no dependa de una simetría oculta que enmascare un bug).
    a1, a2 = (0.0, 0.0)
    ala1 = (6.0, 0.0)   # ala horizontal, longitud 6
    ala2 = (0.0, 4.0)   # ala vertical, longitud 4
    nodos = [ala1, (a1, a2), ala2]

    segmentos = list(zip(nodos[:-1], nodos[1:]))
    bruta = propiedades_desde_segmentos(segmentos, t)

    r = propiedades_torsion_desde_segmentos(segmentos, t, bruta)

    # Vértice relativo al baricentro:
    vertice_x0 = (a1 - bruta.xg)
    vertice_y0 = (a2 - bruta.yg)

    assert r.x0 == pytest.approx(vertice_x0, abs=1e-9)
    assert r.y0 == pytest.approx(vertice_y0, abs=1e-9)
    assert r.Cw == pytest.approx(0.0, abs=1e-9)


def test_angulo_alas_iguales_tambien():
    """Caso simétrico (alas iguales) como chequeo adicional, mismo resultado exacto."""
    t = 0.25
    L = 5.0
    nodos = [(L, 0.0), (0.0, 0.0), (0.0, L)]
    segmentos = list(zip(nodos[:-1], nodos[1:]))
    bruta = propiedades_desde_segmentos(segmentos, t)
    r = propiedades_torsion_desde_segmentos(segmentos, t, bruta)
    assert r.x0 == pytest.approx(-bruta.xg, abs=1e-9)
    assert r.y0 == pytest.approx(-bruta.yg, abs=1e-9)
    assert r.Cw == pytest.approx(0.0, abs=1e-9)


# ---------------------------------------------------------------------------
#  2) CANAL SIN LABIO — fórmula clásica de Timoshenko, e = 3b²/(6b+h)
# ---------------------------------------------------------------------------
def test_canal_sin_labio_shear_center_timoshenko():
    t = 0.2
    b = 4.0   # proyección del ala desde el eje del alma
    h = 10.0  # altura entre ejes de alas

    # Canal "[" con alma vertical en x=0 de y=0 a y=h, alas horizontales en
    # y=0 e y=h, de x=0 a x=b (abre hacia +x).
    nodos = [(b, 0.0), (0.0, 0.0), (0.0, h), (b, h)]
    segmentos = list(zip(nodos[:-1], nodos[1:]))
    bruta = propiedades_desde_segmentos(segmentos, t)
    r = propiedades_torsion_desde_segmentos(segmentos, t, bruta)

    # x0 medido desde el EJE DEL ALMA (x=0) hacia +x (fuera de la sección,
    # del lado opuesto a donde abren las alas): e = xg - x0_absoluto... el
    # centro de corte cae en x = xg + r.x0 (coordenadas absolutas); el eje
    # del alma está en x=0, así que la distancia buscada es -(xg + r.x0)
    # (negativa: el centro de corte cae del lado opuesto a las alas, x<0).
    x_centro_corte_absoluto = bruta.xg + r.x0
    e_calculado = -x_centro_corte_absoluto
    e_teorico = 3 * b ** 2 / (6 * b + h)

    assert e_calculado == pytest.approx(e_teorico, rel=1e-9)
    # Simetría: el canal es simétrico respecto de y=h/2 -> y0 (relativo al
    # baricentro, que está en y=h/2) debe ser 0.
    assert r.y0 == pytest.approx(0.0, abs=1e-6)


def test_canal_partir_los_tramos_no_cambia_nada():
    t, b, h = 0.2, 4.0, 10.0
    nodos = [(b, 0.0), (0.0, 0.0), (0.0, h), (b, h)]
    segmentos = list(zip(nodos[:-1], nodos[1:]))
    bruta = propiedades_desde_segmentos(segmentos, t)

    r = propiedades_torsion_desde_segmentos(segmentos, t, bruta)
    r_fino = propiedades_torsion_desde_segmentos(_partir(segmentos, 40), t, bruta)

    assert r_fino.x0 == pytest.approx(r.x0, rel=1e-9)
    assert r_fino.Cw == pytest.approx(r.Cw, rel=1e-9)


# ---------------------------------------------------------------------------
#  3) Perfiles C/Z reales del catálogo
# ---------------------------------------------------------------------------
def _perfil_c_real():
    pc = CATALOGO_C[0]
    return pc.a_perfil_cz(ACERO)


def _perfil_z_simetrico():
    """El catálogo real (PENTA-KA) es siempre Z ANIDABLE (Bi!=Bj) -> se arma
    una Z sintética simétrica (B2=B, por defecto de `PerfilCZ`) a mano,
    con dimensiones realistas, para poder probar el caso de simetría
    puntual pura."""
    return PerfilCZ(tipo="Z", H=20.0, B=6.5, D=2.0, t=0.15, R=0.3, acero=ACERO)


def _perfil_z_anidable_asimetrico():
    for pz in CATALOGO_Z:
        if abs(pz.Bi - pz.Bj) > 1e-6:
            return pz.a_perfil_cz(ACERO)
    pytest.skip("no hay Z anidable (Bi!=Bj) en el catálogo")


def test_perfil_c_shear_center_sobre_eje_de_simetria():
    perfil = _perfil_c_real()
    r = propiedades_torsion(perfil)
    # El eje x (horizontal) es el eje de simetría de la C -> y0 = 0.
    assert r.y0 == pytest.approx(0.0, abs=1e-6)
    # El centro de corte cae fuera del alma, del lado opuesto a las alas.
    assert abs(r.x0) > 0.1


def test_perfil_z_simetrica_centro_de_corte_en_el_baricentro():
    perfil = _perfil_z_simetrico()
    r = propiedades_torsion(perfil)
    # Simetría PUNTUAL -> centro de corte coincide con el baricentro.
    assert r.x0 == pytest.approx(0.0, abs=1e-6)
    assert r.y0 == pytest.approx(0.0, abs=1e-6)


def test_perfil_z_anidable_partir_los_tramos_no_cambia_nada():
    """Z anidable (B!=B2, no es puntualmente simétrica): no hay fórmula de
    libro para compararla, pero el método tiene que ser exacto igual."""
    perfil = _perfil_z_anidable_asimetrico()
    r = propiedades_torsion(perfil)
    r_fino = propiedades_torsion_desde_segmentos(
        _partir(segmentos_de(polilineas_seccion(perfil)), 7), perfil.t, propiedades_brutas(perfil))
    assert (r_fino.x0, r_fino.y0, r_fino.Cw) == pytest.approx((r.x0, r.y0, r.Cw), rel=1e-9)


def test_celda_cerrada_y_partes_sueltas_se_rechazan():
    """El método es para secciones abiertas de una sola pieza."""
    cuadrado = [((0, 0), (4, 0)), ((4, 0), (4, 4)), ((4, 4), (0, 4)), ((0, 4), (0, 0))]
    with pytest.raises(ValueError, match="cerrada"):
        propiedades_torsion_desde_segmentos(cuadrado, 0.2, propiedades_desde_segmentos(cuadrado, 0.2))
    sueltos = [((0, 0), (4, 0)), ((0, 4), (4, 4))]
    with pytest.raises(ValueError, match="sueltas"):
        propiedades_torsion_desde_segmentos(sueltos, 0.2, propiedades_desde_segmentos(sueltos, 0.2))


def test_Cw_positivo_para_perfiles_reales():
    """Cw es una integral de un cuadrado -> siempre >= 0."""
    for perfil in (_perfil_c_real(), _perfil_z_simetrico()):
        r = propiedades_torsion(perfil)
        assert r.Cw >= 0.0
