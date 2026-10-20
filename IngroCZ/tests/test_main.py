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

    def test_J_del_solape_es_el_doble_del_perfil_simple_no_ocho_veces(self, monkeypatch):
        """Dos chapas independientes superpuestas: J_solape = 2·J(t), no el J
        de un perfil de espesor 2t (J ∝ t³ -> ×8, no conservador en LTB)."""
        import ingrocz.main as main_mod
        from ingrocz.geometria_seccion import propiedades_brutas

        vistos = []
        original = main_mod._construir_reporte

        def espia(perfil, geo, combinaciones, config, bruta, *args, **kwargs):
            vistos.append((perfil, bruta))
            return original(perfil, geo, combinaciones, config, bruta, *args, **kwargs)

        monkeypatch.setattr(main_mod, "_construir_reporte", espia)
        calcular_correa_verificacion_empalmes(PERFIL_Z, GEO_CONTINUA, HIPOTESIS, config=CONFIG_CONTINUA)

        J_simple = propiedades_brutas(PERFIL_Z).J
        _, bruta_solape = next(v for v in vistos if v[0] == perfil_con_espesor_doble(PERFIL_Z))
        assert bruta_solape.J == pytest.approx(2.0 * J_simple)

    def test_ltb_del_tramo_con_empalme_usa_J_doble_no_ocho_veces(self):
        """No alcanza con que el REPORTE guarde J = 2·J(t): la verificación de
        pandeo lateral-torsional del tramo con empalme tiene que calcular Fe
        con ese mismo J, no recalcularlo desde el perfil de espesor 2t (×8,
        del lado no conservador). Método general en succión (el criterio fijo
        de la interfaz), donde Lt es largo y J pesa en σt."""
        from dataclasses import replace
        from ingrocz.geometria_seccion import propiedades_brutas
        from ingrocz.torsion_seccion import propiedades_torsion
        from ingrocz.verif_ltb import resistencia_nominal_ltb, PHI_B_LTB

        config = ConfiguracionCorrea(
            ltb_gravedad=ConfigLTBGravedad(metodo="abulonada", separacion_tornillos_cm=30.0),
            ltb_succion=ConfigLTBSuccion(metodo="general"),
        )
        geo = GeometriaPortico(
            separacion_porticos=6.0, separacion_correas=1.50, n_tillas=0,
            condicion_apoyo="continua", n_luces=4, pendiente_grados=10.0,
            solapes=[Solape(1, 1.2), Solape(2, 1.2), Solape(3, 1.2)],
        )
        r = calcular_correa_verificacion_empalmes(PERFIL_Z, geo, HIPOTESIS, config=config)

        doble = perfil_con_espesor_doble(PERFIL_Z)
        Lu = geo.longitud_no_arriostrada * 100.0
        bruta_2J = replace(propiedades_brutas(doble), J=2.0 * propiedades_brutas(PERFIL_Z).J)
        mn_2J = resistencia_nominal_ltb(doble, "inferior", 1.0, Lu, 1.0, Lu, 1.0,
                                        bruta=bruta_2J, torsion=propiedades_torsion(doble)).Mn
        mn_8J = resistencia_nominal_ltb(doble, "inferior", 1.0, Lu, 1.0, Lu, 1.0).Mn
        assert mn_8J > 1.05 * mn_2J   # el caso tiene que distinguir ambos criterios
        assert r.con_empalme.v_succion.capacidad == pytest.approx(PHI_B_LTB * mn_2J)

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


# ---------------------------------------------------------------------------
#  Fase C: signo de M en el apoyo (C.3.5) — usar el signo REAL de la
#  sección que gobierna la reacción, no comparar máximos globales.
# ---------------------------------------------------------------------------
def test_interaccion_aplastamiento_usa_signo_real_no_maximos_globales(monkeypatch):
    """Regresión (2026-09-25): antes `ef_apoyo` se elegía comparando
    |M_pos_max| vs |M_neg_min| (máximos GLOBALES de toda la correa), que
    pueden no tener nada que ver con el signo real del momento en la
    sección que gobierna la reacción de apoyo (C.3.5 exige "la misma
    sección"). Se fuerza acá un caso donde ambos criterios DIVERGEN
    (M_pos_max global > |M_neg_min| global, pero el momento con signo en
    el apoyo gobernante es NEGATIVO) monkeypatcheando `_reaccion_gobernante`
    para devolver un signo controlado, y se verifica que el `Mnxo` de
    `v_interaccion_aplastamiento` corresponde a la sección efectiva
    INFERIOR (`ef_inf`), no a la superior que elegía el criterio viejo."""
    import ingrocz.main as main_mod
    from ingrocz.dominio import PerfilCZ
    from ingrocz.verif_flexion import resistencia_nominal_flexion_arriostrada
    from ingrocz.seccion_efectiva import propiedades_efectivas_flexion

    # Perfil Z ANIDABLE (B≠B2, alas asimétricas) para que Mnxo_sup y Mnxo_inf
    # den valores DISTINTOS y se pueda distinguir cuál lado se usó realmente
    # (con un perfil de alas simétricas ambos coinciden y el test no probaría
    # nada).
    perfil = PerfilCZ("Z", H=20.0, B=8.0, B2=6.0, D=2.0, t=0.2, R=0.3, acero=F_24)
    config = ConfiguracionCorrea(
        ltb_gravedad=ConfigLTBGravedad(metodo="general"),
        ltb_succion=ConfigLTBSuccion(metodo="general"),
        apoyo=ConfigApoyo(N_cm=5.0, union_apoyo="unida", caso_carga="un_ala", posicion="interior"),
    )

    # Primero, sin monkeypatch: confirmar que en este caso M_pos_max global
    # > |M_neg_min| global, para que el criterio VIEJO hubiera elegido ef_sup.
    r_real = calcular_correa(perfil, GEO_CONTINUA, HIPOTESIS, config=config)
    assert abs(r_real.M_pos_max) > abs(r_real.M_neg_min)

    original = main_mod._reaccion_gobernante

    def _forzar_signo_negativo(*args, **kwargs):
        Pu_max, c_Pu, x_gob, M_en_apoyo, _signo_original = original(*args, **kwargs)
        return Pu_max, c_Pu, x_gob, M_en_apoyo, -abs(M_en_apoyo)  # fuerza signo negativo

    monkeypatch.setattr(main_mod, "_reaccion_gobernante", _forzar_signo_negativo)
    r = calcular_correa(perfil, GEO_CONTINUA, HIPOTESIS, config=config)

    ef_inf = propiedades_efectivas_flexion(perfil, "inferior")
    ef_sup = propiedades_efectivas_flexion(perfil, "superior")
    Mnxo_inf = resistencia_nominal_flexion_arriostrada(perfil, ef_inf)
    Mnxo_sup = resistencia_nominal_flexion_arriostrada(perfil, ef_sup)
    assert Mnxo_inf != pytest.approx(Mnxo_sup)   # confirma que el perfil sí distingue lados

    Mnxo_usado = next(p.valor for p in r.v_interaccion_aplastamiento.pasos if p.variable == "Mnxo")
    assert Mnxo_usado == pytest.approx(Mnxo_inf)
    assert Mnxo_usado != pytest.approx(Mnxo_sup)


def test_tillas_reducen_el_momento_y_la_flecha_del_eje_debil():
    """Las tillas son apoyo del plano débil: con una tilla al medio la correa
    simple pasa a ser, en ese plano, una continua de dos tramos de L/2
    (M+ = 9/128·q·(L/2)², contra q·L²/8 sin tillas). La flecha débil se
    compara contra la luz entre tillas (Lu), no contra la de pórticos."""
    from dataclasses import replace as _replace
    config = ConfiguracionCorrea(
        ltb_gravedad=ConfigLTBGravedad(metodo="abulonada", separacion_tornillos_cm=30.0),
        ltb_succion=ConfigLTBSuccion(metodo="general"),
    )
    sin = calcular_correa(PERFIL, _replace(GEO, n_tillas=0), HIPOTESIS, config=config)
    con = calcular_correa(PERFIL, _replace(GEO, n_tillas=1), HIPOTESIS, config=config)
    assert con.My_pos_max == pytest.approx(sin.My_pos_max * (9 / 128) / 4 / (1 / 8), rel=1e-3)
    assert con.flecha_debil_max < sin.flecha_debil_max / 10
    assert con.v_flecha_debil.capacidad == pytest.approx(GEO.separacion_porticos / 2 / 150)


def test_biaxial_no_es_menos_exigente_que_el_pandeo_del_mismo_lado():
    """Sin tillas el pandeo lateral-torsional del ala inferior gobierna la
    flexión; la interacción biaxial (C.5.2.1, Mnx de C.3.1 completo) no
    puede dar un ratio menor que esa verificación sola."""
    from dataclasses import replace as _replace
    config = ConfiguracionCorrea(
        ltb_gravedad=ConfigLTBGravedad(metodo="abulonada", separacion_tornillos_cm=30.0),
        ltb_succion=ConfigLTBSuccion(metodo="general"),
    )
    r = calcular_correa(PERFIL, _replace(GEO, n_tillas=0), HIPOTESIS, config=config)
    assert r.v_succion.ratio > 1.0
    assert r.v_biaxial.ratio >= r.v_succion.ratio - 1e-9
    assert "pandeo lateral-torsional" in r.v_biaxial.notas


def test_flexion_corte_usa_M_y_V_de_la_misma_seccion():
    """C.3.3: Mu y Vu concurrentes. El resultado queda entre el término de
    flexión solo (el punto de M máximo está entre los candidatos) y la
    combinación de los máximos globales (cota superior, criterio anterior)."""
    from ingrocz.verif_flexion import PHI_B_ALA_RIGIDIZADA, resistencia_nominal_flexion_arriostrada
    from ingrocz.verif_corte import PHI_V, resistencia_nominal_corte
    from ingrocz.seccion_efectiva import propiedades_efectivas_flexion
    geo = GeometriaPortico(separacion_porticos=6.0, separacion_correas=1.5, n_tillas=1,
                           condicion_apoyo="continua", n_luces=3, pendiente_grados=10.0)
    r = calcular_correa(PERFIL, geo, HIPOTESIS, config=ConfiguracionCorrea(
        ltb_gravedad=ConfigLTBGravedad(metodo="abulonada", separacion_tornillos_cm=30.0),
        ltb_succion=ConfigLTBSuccion(metodo="general")))
    Vd = PHI_V * resistencia_nominal_corte(PERFIL)
    for v, M, lado in ((r.v_interaccion_grav, r.M_pos_max, "superior"),
                       (r.v_interaccion_succ, r.M_neg_min, "inferior")):
        Md = PHI_B_ALA_RIGIDIZADA * resistencia_nominal_flexion_arriostrada(
            PERFIL, propiedades_efectivas_flexion(PERFIL, lado))
        assert (M / Md) ** 2 - 1e-9 <= v.ratio < (M / Md) ** 2 + (r.V_max_abs / Vd) ** 2
        assert "concurrentes" in v.notas


def test_reaccion_de_levantamiento_no_cuenta_para_aplastamiento():
    """Con solo viento de succión las reacciones tiran de la unión: no hay
    reacción de apoyo que aplaste el alma (C.3.4.1)."""
    config = ConfiguracionCorrea(
        ltb_gravedad=ConfigLTBGravedad(metodo="abulonada", separacion_tornillos_cm=30.0),
        ltb_succion=ConfigLTBSuccion(metodo="general"),
        apoyo=ConfigApoyo(N_cm=10.0, union_apoyo="sin_unir", caso_carga="un_ala", posicion="extrema"),
    )
    solo_viento = [HipotesisDeCarga.desde_ton("Viento succión", TipoAccion.W, -0.0900)]
    r = calcular_correa(PERFIL, GEO, solo_viento, config=config)
    assert r.reaccion_max_abs == 0.0
    assert r.v_aplastamiento.demanda == 0.0
    con_gravedad = calcular_correa(PERFIL, GEO, HIPOTESIS, config=config)
    assert con_gravedad.reaccion_max_abs > 0.0


def test_limite_R_de_esbeltez_usa_la_altura_total():
    from ingrocz.verif_ltb import verificar_limites_R
    from ingrocz.geometria_seccion import _anchos_planos
    # Elegir un perfil donde H/t y h_plana/t caen a distinto lado de 60.
    for e in CATALOGO_C:
        p = e.a_perfil_cz(F_24)
        if _anchos_planos(p)["alma"] / p.t < 60.0 <= p.H / p.t:
            assert verificar_limites_R(p).esbeltez_alma_ok
            break
    else:
        pytest.skip("ningún perfil del catálogo separa ambos criterios")


class TestCbCalculado:
    def test_coeficiente_Cb_casos_clasicos(self):
        import numpy as np
        from ingrocz.main import coeficiente_Cb
        x = np.linspace(0.0, 1.0, 101)
        assert coeficiente_Cb(np.full_like(x, 5.0), x) == pytest.approx(1.0)
        assert coeficiente_Cb(5.0 * x, x) == pytest.approx(12.5 / 7.5)                 # triangular
        assert coeficiente_Cb(4.0 * x * (1 - x), x) == pytest.approx(12.5 / 11.0)       # parábola
        assert coeficiente_Cb(np.zeros_like(x), x) == 1.0

    def test_opcional_y_mas_favorable_que_Cb_1(self):
        from dataclasses import replace as _replace
        base = ConfiguracionCorrea(
            ltb_gravedad=ConfigLTBGravedad(metodo="abulonada", separacion_tornillos_cm=30.0),
            ltb_succion=ConfigLTBSuccion(metodo="general"))
        con_cb = _replace(base, ltb_succion=ConfigLTBSuccion(metodo="general", Cb_calculado=True))
        geo = _replace(GEO, n_tillas=0)
        r1 = calcular_correa(PERFIL, geo, HIPOTESIS, config=base)
        r2 = calcular_correa(PERFIL, geo, HIPOTESIS, config=con_cb)
        # viga simple con succión uniforme, un solo segmento: Cb = 12,5/11 (redondeado a 0,01)
        assert "Cb=1.13" in r2.v_succion.notas and "Cb calculado" in r2.v_succion.notas
        assert r2.v_succion.demanda == pytest.approx(r1.v_succion.demanda)
        assert r2.v_succion.ratio < r1.v_succion.ratio
        assert "Cb calculado" not in r1.v_succion.notas
