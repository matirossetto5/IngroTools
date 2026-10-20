"""
Tests del motor de viga continua (ingrocz/viga_continua.py).

Validación contra soluciones cerradas / coeficientes clásicos de análisis
estructural — ver ARQUITECTURA_FASE0.md Punto 4 y el docstring del módulo.
"""
import math
import numpy as np
import pytest

from ingrocz.viga_continua import (
    ElementoViga, Apoyo, MallaViga, resolver_viga_continua,
    construir_malla_correa,
)
from ingrocz.dominio import GeometriaPortico, Solape

L = 6.0
EI = 20000.0 * 100.0   # kN·cm2 -> arbitrario, valor de ejemplo en kN·m2
Q = 5.0                 # kN/m


def _viga_simple(n_elementos: int, EIs=None) -> MallaViga:
    """Viga simplemente apoyada de luz L, subdividida en n_elementos tramos
    (con EI eventualmente distinto por tramo, para probar EI variable)."""
    xs = list(np.linspace(0.0, L, n_elementos + 1))
    EIs = EIs or [EI] * n_elementos
    elementos = [ElementoViga(i, i + 1, EIs[i], Q) for i in range(n_elementos)]
    return MallaViga(x_nodos=xs, elementos=elementos, apoyos=[Apoyo(0), Apoyo(n_elementos)])


class TestVigaSimple:
    def test_reacciones(self):
        r = resolver_viga_continua(_viga_simple(1))
        assert r.reacciones == pytest.approx([Q * L / 2, Q * L / 2])

    def test_momento_maximo_qL2_8(self):
        r = resolver_viga_continua(_viga_simple(1))
        assert r.M.max() == pytest.approx(Q * L ** 2 / 8, rel=1e-9)

    def test_flecha_maxima_5qL4_384EI(self):
        # Un único elemento alcanza: `v_diag` interpola la flecha en TODO
        # el tramo (Hermite + solución particular empotrada-empotrada), no
        # solo en los nodos. `v_diag` sale con signo opuesto a `q` (ver
        # docstring del módulo) — la flecha física es abs(v_diag).
        r = resolver_viga_continua(_viga_simple(1))
        flecha_mid = abs(r.v_diag[len(r.v_diag) // 2])
        assert flecha_mid == pytest.approx(5 * Q * L ** 4 / (384 * EI), rel=1e-9)

    def test_momento_independiente_de_EI_variable(self):
        """Viga isostática: M(x) depende solo de equilibrio, NUNCA de EI.
        Si el ensamble multi-elemento con EI distinto por tramo estuviera
        mal, este test lo revelaría aunque los otros pasen."""
        r_uniforme = resolver_viga_continua(_viga_simple(3, EIs=[EI, EI, EI]))
        r_variable = resolver_viga_continua(_viga_simple(3, EIs=[EI * 0.3, EI * 5.0, EI * 0.8]))
        assert r_variable.M == pytest.approx(r_uniforme.M, abs=1e-6)
        assert r_variable.reacciones == pytest.approx(r_uniforme.reacciones)
        assert r_variable.M.max() == pytest.approx(Q * L ** 2 / 8, rel=1e-9)


class TestVigaContinuaDosTramos:
    """2 tramos iguales, EI constante — coeficientes clásicos de tabla."""

    def _resolver(self):
        xs = [0.0, L, 2 * L]
        elementos = [ElementoViga(0, 1, EI, Q), ElementoViga(1, 2, EI, Q)]
        malla = MallaViga(x_nodos=xs, elementos=elementos,
                           apoyos=[Apoyo(0), Apoyo(1), Apoyo(2)])
        return resolver_viga_continua(malla)

    def test_reacciones_1_25_y_0_375(self):
        r = self._resolver()
        assert r.reacciones == pytest.approx([0.375 * Q * L, 1.25 * Q * L, 0.375 * Q * L])

    def test_momento_apoyo_central_qL2_8_negativo(self):
        r = self._resolver()
        i_central = np.argmin(np.abs(r.x - L))
        assert r.M[i_central] == pytest.approx(-Q * L ** 2 / 8, rel=1e-6)

    def test_momento_positivo_maximo_0_070_qL2(self):
        r = self._resolver()
        assert r.M.max() == pytest.approx(0.0703 * Q * L ** 2, rel=2e-3)


class TestConstruirMallaCorrea:
    def test_simple_un_tramo(self):
        geo = GeometriaPortico(separacion_porticos=L, separacion_correas=1.5)
        malla = construir_malla_correa(geo, EI_normal=EI, EI_solape=2 * EI, q=Q)
        r = resolver_viga_continua(malla)
        assert r.reacciones == pytest.approx([Q * L / 2, Q * L / 2])
        assert r.M.max() == pytest.approx(Q * L ** 2 / 8, rel=1e-9)

    def test_continua_sin_solape_replica_coeficientes_clasicos(self):
        geo = GeometriaPortico(separacion_porticos=L, separacion_correas=1.5,
                                condicion_apoyo="continua", n_luces=2)
        malla = construir_malla_correa(geo, EI_normal=EI, EI_solape=EI, q=Q)
        r = resolver_viga_continua(malla)
        assert r.reacciones == pytest.approx([0.375 * Q * L, 1.25 * Q * L, 0.375 * Q * L])

    def test_equilibrio_global_con_solapes(self):
        """Con solapes de EI distinto, la suma de reacciones debe igualar
        siempre la carga total (equilibrio global), independientemente de
        cómo se reparta entre apoyos."""
        geo = GeometriaPortico(separacion_porticos=L, separacion_correas=1.5,
                                condicion_apoyo="continua", n_luces=3,
                                solapes=[Solape(1, 0.6), Solape(2, 0.6)])
        malla = construir_malla_correa(geo, EI_normal=EI, EI_solape=2 * EI, q=Q)
        r = resolver_viga_continua(malla)
        assert sum(r.reacciones) == pytest.approx(Q * 3 * L, rel=1e-9)
        # Simetría del problema (solapes simétricos): reacciones extremas
        # iguales entre sí y reacciones internas iguales entre sí.
        assert r.reacciones[0] == pytest.approx(r.reacciones[3])
        assert r.reacciones[1] == pytest.approx(r.reacciones[2])

    def test_solape_en_apoyo_extremo_no_se_duplica(self):
        """Un Solape en el apoyo 0 (extremo) solo tiene luz vecina de un
        lado: su longitud completa debe caer del lado único, sin mitad
        'perdida' hacia afuera de la correa."""
        geo = GeometriaPortico(separacion_porticos=L, separacion_correas=1.5,
                                condicion_apoyo="continua", n_luces=2,
                                solapes=[Solape(0, 0.6)])
        malla = construir_malla_correa(geo, EI_normal=EI, EI_solape=2 * EI, q=Q)
        # Debe existir un nodo exactamente en x=0.6 (fin de la zona de solape)
        assert any(abs(x - 0.6) < 1e-6 for x in malla.x_nodos)
        primer_elemento = malla.elementos[0]
        assert primer_elemento.EI == pytest.approx(2 * EI)

    def test_solapes_que_exceden_la_luz_lanzan_error(self):
        """B.4: si la suma de medias longitudes de solape de una luz supera
        la luz del tramo, antes se generaba silenciosamente un hueco en la
        malla (segmento descartado, `xb<=xa`) en vez de avisar."""
        geo = GeometriaPortico(separacion_porticos=L, separacion_correas=1.5,
                                condicion_apoyo="continua", n_luces=2,
                                solapes=[Solape(1, 3 * L)])
        with pytest.raises(ValueError):
            construir_malla_correa(geo, EI_normal=EI, EI_solape=2 * EI, q=Q)


class TestMallaCorreaDosSecciones:
    """`EI_intermedio` distingue los vanos extremos (más solicitados) de
    los intermedios — ver conversación de diseño (2026-08-06)."""

    def test_sin_EI_intermedio_es_identico_a_una_sola_seccion(self):
        geo = GeometriaPortico(separacion_porticos=L, separacion_correas=1.5,
                                condicion_apoyo="continua", n_luces=4)
        m1 = construir_malla_correa(geo, EI_normal=EI, EI_solape=EI, q=Q)
        m2 = construir_malla_correa(geo, EI_normal=EI, EI_solape=EI, q=Q, EI_intermedio=None)
        assert [e.EI for e in m1.elementos] == [e.EI for e in m2.elementos]

    def test_vanos_extremos_e_intermedios_reciben_su_propia_EI(self):
        geo = GeometriaPortico(separacion_porticos=L, separacion_correas=1.5,
                                condicion_apoyo="continua", n_luces=4)
        EI_ext, EI_int = EI, EI * 0.4
        malla = construir_malla_correa(geo, EI_normal=EI_ext, EI_solape=EI_ext, q=Q,
                                        EI_intermedio=EI_int)
        # luz 0 (extremo, x en [0,L]) y luz 3 (extremo, x en [3L,4L]) -> EI_ext
        # luz 1 y 2 (intermedias) -> EI_int
        for e in malla.elementos:
            x_mid = (malla.x_nodos[e.nodo_i] + malla.x_nodos[e.nodo_j]) / 2.0
            luz = int(x_mid // L)
            esperado = EI_ext if luz in (0, 3) else EI_int
            assert e.EI == pytest.approx(esperado)

    def test_dos_luces_no_tiene_vano_intermedio(self):
        """Con n_luces=2 ambos tramos son 'extremo' (luz==0 y luz==n_luces-1
        coinciden en cubrir toda la correa) — EI_intermedio no debe afectar."""
        geo = GeometriaPortico(separacion_porticos=L, separacion_correas=1.5,
                                condicion_apoyo="continua", n_luces=2)
        malla = construir_malla_correa(geo, EI_normal=EI, EI_solape=EI, q=Q,
                                        EI_intermedio=EI * 0.1)
        assert all(e.EI == pytest.approx(EI) for e in malla.elementos)

    def test_solape_sigue_gobernado_por_EI_solape_con_dos_secciones(self):
        geo = GeometriaPortico(separacion_porticos=L, separacion_correas=1.5,
                                condicion_apoyo="continua", n_luces=3,
                                solapes=[Solape(1, 0.6)])
        malla = construir_malla_correa(geo, EI_normal=EI, EI_solape=3 * EI, q=Q,
                                        EI_intermedio=EI * 0.5)
        elementos_solape = [e for e in malla.elementos if e.EI == pytest.approx(3 * EI)]
        assert len(elementos_solape) == 2  # mitad hacia luz0 (extremo) + mitad hacia luz1 (intermedio)


class TestTillasComoApoyoDelPlanoDebil:
    """Las tillas son apoyo SOLO en el plano débil (`apoyos_en_tillas=True`)."""

    def test_una_tilla_en_viga_simple_equivale_a_continua_de_dos_tramos(self):
        geo = GeometriaPortico(separacion_porticos=L, separacion_correas=1.5, n_tillas=1)
        r = resolver_viga_continua(construir_malla_correa(
            geo, EI_normal=EI, EI_solape=EI, q=Q, apoyos_en_tillas=True))
        l = L / 2
        # Pórticos primero (índices 0..n_apoyos-1), la tilla después.
        assert r.reacciones == pytest.approx([0.375 * Q * l, 0.375 * Q * l, 1.25 * Q * l])
        assert r.M.min() == pytest.approx(-Q * l ** 2 / 8, rel=1e-9)

    def test_sin_apoyos_en_tillas_el_plano_fuerte_no_cambia(self):
        geo = GeometriaPortico(separacion_porticos=L, separacion_correas=1.5, n_tillas=2)
        r = resolver_viga_continua(construir_malla_correa(geo, EI_normal=EI, EI_solape=EI, q=Q))
        assert r.reacciones == pytest.approx([Q * L / 2, Q * L / 2])
        assert r.M.max() == pytest.approx(Q * L ** 2 / 8, rel=1e-6)

    def test_mallas_fuerte_y_debil_tienen_los_mismos_puntos(self):
        """`main._biaxial_gobernante` combina ambos diagramas por índice."""
        geo = GeometriaPortico(separacion_porticos=L, separacion_correas=1.5, n_tillas=3,
                                condicion_apoyo="continua", n_luces=3,
                                solapes=[Solape(1, 1.2), Solape(2, 1.2)])
        rf = resolver_viga_continua(construir_malla_correa(geo, EI, 2 * EI, q=Q))
        rd = resolver_viga_continua(construir_malla_correa(geo, EI, 2 * EI, q=Q, apoyos_en_tillas=True))
        assert np.array_equal(rf.x, rd.x)

    def test_en_cada_tilla_la_flecha_es_nula(self):
        geo = GeometriaPortico(separacion_porticos=L, separacion_correas=1.5, n_tillas=2,
                                condicion_apoyo="continua", n_luces=2)
        malla = construir_malla_correa(geo, EI, EI, q=Q, apoyos_en_tillas=True)
        r = resolver_viga_continua(malla)
        for x in (2.0, 4.0, 8.0, 10.0):
            i = malla.x_nodos.index(x)
            assert r.v[i] == pytest.approx(0.0, abs=1e-12)


class TestGeometriaPorticoValidacion:
    def test_simple_exige_una_luz(self):
        with pytest.raises(ValueError):
            GeometriaPortico(separacion_porticos=L, separacion_correas=1.5, n_luces=2)

    def test_continua_exige_al_menos_dos_luces(self):
        with pytest.raises(ValueError):
            GeometriaPortico(separacion_porticos=L, separacion_correas=1.5,
                              condicion_apoyo="continua", n_luces=1)

    def test_n_apoyos(self):
        geo = GeometriaPortico(separacion_porticos=L, separacion_correas=1.5,
                                condicion_apoyo="continua", n_luces=4)
        assert geo.n_apoyos == 5
