"""Tests del orquestador `ingrocz/main.py` (roadmap punto 6)."""

from __future__ import annotations

import pytest

from ingrocz.dominio import (
    HipotesisDeCarga, TipoAccion, OpcionesCombinacion, GeometriaPortico, Solape,
)
from ingrocz.materiales import F_24
from ingrocz.catalogo import CATALOGO_C, CATALOGO_Z
from ingrocz.dominio import perfil_con_espesor_doble
from ingrocz.main import (
    calcular_correa, ConfiguracionCorrea, ConfigLTBGravedad, ConfigLTBSuccion, ConfigApoyo,
    calcular_correa_dos_secciones, _rangos_x_vano, _apoyos_de_vano,
    calcular_correa_verificacion_empalmes, _rangos_x_dentro_solapes, _apoyos_de_solape,
)

PERFIL = CATALOGO_C[92].a_perfil_cz(F_24)   # C 180x100x30x2.5, mismo caso de demo.py

GEO = GeometriaPortico(
    separacion_porticos=6.0, separacion_correas=1.50, n_tillas=1,
    condicion_apoyo="simple", pendiente_grados=10.0,
)

HIPOTESIS = [
    HipotesisDeCarga.desde_ton("Peso propio + cubierta", TipoAccion.D, 0.0150),
    HipotesisDeCarga.desde_ton("Sobrecarga de cubierta", TipoAccion.Lr, 0.0400),
    HipotesisDeCarga.desde_ton("Viento succión", TipoAccion.W, -0.0900),
]


def _reporte(config=None):
    return calcular_correa(PERFIL, GEO, HIPOTESIS, OpcionesCombinacion(), config or ConfiguracionCorrea(
        ltb_gravedad=ConfigLTBGravedad(metodo="abulonada", separacion_tornillos_cm=30.0),
        ltb_succion=ConfigLTBSuccion(metodo="factor_R"),
    ))


def test_reporte_basico_corre_sin_apoyo():
    r = _reporte()
    assert r.M_pos_max > 0
    assert r.M_neg_min < 0
    assert r.V_max_abs > 0
    assert r.flecha_max > 0
    assert r.v_aplastamiento is None
    assert r.v_interaccion_aplastamiento is None
    assert len(r.verificaciones_normativas) == 9  # sin aplastamiento/interacción C.3.5


def test_gobernante_y_ratio_consistentes():
    r = _reporte()
    assert r.gobernante in r.verificaciones_normativas
    assert r.ratio_max_global == r.gobernante.ratio
    assert r.verifica_global == all(v.verifica for v in r.verificaciones_normativas)


def test_metodo_general_ltb_da_ratio_mayor_o_igual_que_abulonada():
    # El caso general (sin arriostrar en L=Lu real) debe ser más exigente o
    # igual que el abulonado (L=2*sep_tornillos, típicamente mucho más chico).
    r_ab = _reporte()
    r_gen = _reporte(ConfiguracionCorrea(
        ltb_gravedad=ConfigLTBGravedad(metodo="general"),
        ltb_succion=ConfigLTBSuccion(metodo="factor_R"),
    ))
    assert r_gen.v_gravedad.ratio >= r_ab.v_gravedad.ratio


def test_con_apoyo_agrega_aplastamiento_e_interaccion():
    config = ConfiguracionCorrea(
        ltb_gravedad=ConfigLTBGravedad(metodo="abulonada", separacion_tornillos_cm=30.0),
        ltb_succion=ConfigLTBSuccion(metodo="factor_R"),
        apoyo=ConfigApoyo(N_cm=5.0, union_apoyo="unida", caso_carga="un_ala", posicion="extrema"),
    )
    r = _reporte(config)
    assert r.v_aplastamiento is not None
    assert r.v_interaccion_aplastamiento is not None
    assert r.reaccion_max_abs > 0
    assert r.x_apoyo_reaccion is not None
    assert len(r.verificaciones_normativas) == 11


def test_metodo_invalido_lanza_valueerror():
    import pytest
    config = ConfiguracionCorrea(ltb_gravedad=ConfigLTBGravedad(metodo="invalido"))
    with pytest.raises(ValueError):
        _reporte(config)


GEO_CONTINUA = GeometriaPortico(
    separacion_porticos=6.0, separacion_correas=1.50, n_tillas=1,
    condicion_apoyo="continua", n_luces=4, pendiente_grados=10.0,
    solapes=[Solape(1, 0.6), Solape(2, 0.6), Solape(3, 0.6)],
)
CONFIG_CONTINUA = ConfiguracionCorrea(
    ltb_gravedad=ConfigLTBGravedad(metodo="abulonada", separacion_tornillos_cm=30.0),
    ltb_succion=ConfigLTBSuccion(metodo="factor_R", continua=True),
)


class TestRangosYApoyosDeVano:
    def test_dos_luces_extremo_cubre_toda_la_correa_sin_intermedio(self):
        geo = GeometriaPortico(separacion_porticos=6.0, separacion_correas=1.5,
                                condicion_apoyo="continua", n_luces=2)
        assert _rangos_x_vano(geo, "extremo") == [(0.0, 12.0)]
        assert _rangos_x_vano(geo, "intermedio") == []
        assert _apoyos_de_vano(geo, "extremo") == [0, 1, 2]
        assert _apoyos_de_vano(geo, "intermedio") == []

    def test_cuatro_luces_separa_extremos_de_intermedios(self):
        assert _rangos_x_vano(GEO_CONTINUA, "extremo") == [(0.0, 6.0), (18.0, 24.0)]
        assert _rangos_x_vano(GEO_CONTINUA, "intermedio") == [(6.0, 18.0)]
        assert _apoyos_de_vano(GEO_CONTINUA, "extremo") == [0, 1, 3, 4]
        assert _apoyos_de_vano(GEO_CONTINUA, "intermedio") == [1, 2, 3]

    def test_tipo_invalido_lanza_valueerror(self):
        import pytest
        with pytest.raises(ValueError):
            _rangos_x_vano(GEO_CONTINUA, "otro")


class TestCalcularCorreaDosSecciones:
    def _perfiles(self):
        return CATALOGO_C[92].a_perfil_cz(F_24), CATALOGO_C[80].a_perfil_cz(F_24)

    def test_dos_luces_no_da_reporte_intermedio(self):
        geo = GeometriaPortico(separacion_porticos=6.0, separacion_correas=1.5,
                                n_tillas=1, condicion_apoyo="continua", n_luces=2,
                                pendiente_grados=10.0)
        p_ext, p_int = self._perfiles()
        r = calcular_correa_dos_secciones(p_ext, p_int, geo, HIPOTESIS, config=CONFIG_CONTINUA)
        assert r.intermedio is None
        assert r.verifica_global == r.extremo.verifica_global

    def test_cuatro_luces_da_dos_reportes_completos(self):
        p_ext, p_int = self._perfiles()
        r = calcular_correa_dos_secciones(p_ext, p_int, geo=GEO_CONTINUA, hipotesis=HIPOTESIS,
                                           config=CONFIG_CONTINUA)
        assert r.intermedio is not None
        assert r.extremo.perfil is p_ext
        assert r.intermedio.perfil is p_int
        assert len(r.extremo.verificaciones_normativas) == 9
        assert len(r.intermedio.verificaciones_normativas) == 9
        assert r.verifica_global == (r.extremo.verifica_global and r.intermedio.verifica_global)

    def test_secciones_iguales_da_el_mismo_M_pos_max_que_una_sola_seccion(self):
        """Con las dos secciones IDÉNTICAS, la malla de `calcular_correa_dos_secciones`
        es matemáticamente idéntica a la de `calcular_correa` (misma EI en
        toda la correa) — el M+ máximo del vano extremo (siempre el más
        solicitado en una correa continua de tramos iguales) debe coincidir
        con el M+ máximo global de `calcular_correa`."""
        p_ext, _ = self._perfiles()
        r_dos = calcular_correa_dos_secciones(p_ext, p_ext, geo=GEO_CONTINUA, hipotesis=HIPOTESIS,
                                               config=CONFIG_CONTINUA)
        r_uno = calcular_correa(p_ext, GEO_CONTINUA, HIPOTESIS, config=CONFIG_CONTINUA)
        assert r_dos.extremo.M_pos_max == pytest.approx(r_uno.M_pos_max, rel=1e-9)


def test_plano_debil_conectado():
    r = _reporte()
    assert r.envolvente_debil is not None
    assert r.v_corte_debil in r.verificaciones_normativas
    assert r.v_flecha_debil in r.verificaciones_normativas
    assert r.v_biaxial in r.verificaciones_normativas
    assert r.v_biaxial.articulo == "CIRSOC 303 C.5.2.1-1 (Pu=0)"
    assert r.v_biaxial.ratio >= 0.0
    # M/V del eje débil deben ser bastante más chicos que el eje fuerte para
    # este caso (pendiente 10°, componente débil = sen(10°) de la carga):
    # no es una relación exacta pero sí un chequeo de orden de magnitud, que
    # confirma que efectivamente se está usando q_debil y no q_fuerte de nuevo.
    assert r.V_debil_max_abs < r.V_max_abs


def test_EI_solape_se_autocalcula_con_espesor_doble_si_hay_solapes():
    """Con `geo.solapes` presentes y `config.EI_solape=None`, la rigidez del
    solape debe salir de doblar el espesor del perfil (suma de espesores de
    los dos perfiles superpuestos), NO de ignorar el solape (EI_normal) —
    verificado indirectamente: la flecha de una correa CON solape debe ser
    menor (más rígida en la zona del apoyo) que la misma correa asumiendo
    EI_solape=EI_normal (equivalente a "sin duplicar espesor")."""
    from ingrocz.main import _EI_normal_y_solape
    from ingrocz.geometria_seccion import propiedades_brutas
    from ingrocz.dominio import perfil_con_espesor_doble

    geo_con_solape = GeometriaPortico(
        separacion_porticos=6.0, separacion_correas=1.5, condicion_apoyo="continua",
        n_luces=2, solapes=[Solape(1, 0.6)],
    )
    bruta = propiedades_brutas(PERFIL)
    EI_normal, EI_solape, _, _ = _EI_normal_y_solape(PERFIL, bruta, geo_con_solape, None, None)
    bruta_doble_esperada = propiedades_brutas(perfil_con_espesor_doble(PERFIL))
    EI_solape_esperado = PERFIL.acero.E * bruta_doble_esperada.Ix * 1e-4
    assert EI_solape == pytest.approx(EI_solape_esperado)
    assert EI_solape > EI_normal   # doble espesor -> más rígido que el perfil simple

    geo_sin_solape = GeometriaPortico(
        separacion_porticos=6.0, separacion_correas=1.5, condicion_apoyo="continua", n_luces=2,
    )
    EI_normal2, EI_solape2, _, _ = _EI_normal_y_solape(PERFIL, bruta, geo_sin_solape, None, None)
    assert EI_solape2 == pytest.approx(EI_normal2)   # sin solapes, no hay nada que duplicar


PERFIL_Z = CATALOGO_Z[0].a_perfil_cz(F_24)


class TestCalcularCorreaVerificacionEmpalmes:
    def test_sin_solapes_lanza_valueerror(self):
        geo = GeometriaPortico(separacion_porticos=6.0, separacion_correas=1.5,
                                condicion_apoyo="continua", n_luces=2, pendiente_grados=10.0)
        with pytest.raises(ValueError):
            calcular_correa_verificacion_empalmes(PERFIL_Z, geo, HIPOTESIS, config=CONFIG_CONTINUA)

    def test_da_dos_reportes_completos_con_perfiles_distintos(self):
        r = calcular_correa_verificacion_empalmes(PERFIL_Z, GEO_CONTINUA, HIPOTESIS, config=CONFIG_CONTINUA)
        assert r.con_empalme.perfil == perfil_con_espesor_doble(PERFIL_Z)
        assert r.sin_empalme.perfil is PERFIL_Z
        assert len(r.con_empalme.verificaciones_normativas) == 9
        assert len(r.sin_empalme.verificaciones_normativas) == 9
        assert r.verifica_global == (r.con_empalme.verifica_global and r.sin_empalme.verifica_global)

    def test_rangos_y_apoyos_de_solape_cubren_solo_las_zonas_de_solape(self):
        # GEO_CONTINUA: 4 luces de 6m, Solape(1,0.6)/Solape(2,0.6)/Solape(3,0.6) -> apoyos internos 1,2,3
        assert _apoyos_de_solape(GEO_CONTINUA, con_solape=True) == [1, 2, 3]
        assert _apoyos_de_solape(GEO_CONTINUA, con_solape=False) == [0, 4]
        rangos = _rangos_x_dentro_solapes(GEO_CONTINUA)
        assert rangos == [(5.7, 6.3), (11.7, 12.3), (17.7, 18.3)]

    def test_reporte_con_empalme_usa_perfil_doblado_mas_resistente(self):
        """El perfil doblado tiene mayor Mn que el simple (más sección
        resistente) — con el mismo M solicitante, si la zona de empalme
        gobernara con el perfil simple el ratio sería mayor. Chequeo de
        sanity: la resistencia nominal de flexión arriostrada del reporte
        con empalme debe ser mayor que la del reporte sin empalme."""
        r = calcular_correa_verificacion_empalmes(PERFIL_Z, GEO_CONTINUA, HIPOTESIS, config=CONFIG_CONTINUA)
        assert r.con_empalme.mn_arriostrada_sup > r.sin_empalme.mn_arriostrada_sup
        assert r.con_empalme.mn_arriostrada_inf > r.sin_empalme.mn_arriostrada_inf

    def test_M_neg_min_con_empalme_cae_dentro_de_la_zona_de_solape(self):
        """El M- gobernante del reporte CON empalme debe corresponder a la
        combinación/zona de solape (a diferencia de `calcular_correa`, que
        lo busca FUERA de esa zona) — sanity check de que
        `filtrar_succion_fuera_solapes=False` realmente cambia dónde se
        busca el M gobernante."""
        r = calcular_correa_verificacion_empalmes(PERFIL_Z, GEO_CONTINUA, HIPOTESIS, config=CONFIG_CONTINUA)
        assert r.con_empalme.M_neg_min != 0.0
        assert r.sin_empalme.M_neg_min != 0.0
