"""Tests de `ingrocz/main.py`: la correa completa, de las cargas a las verificaciones."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from ingrocz.dominio import (
    GeometriaPortico,
    HipotesisDeCarga,
    OpcionesCombinacion,
    PerfilCZ,
    Solape,
    TipoAccion,
)
from ingrocz.geometria_seccion import propiedades_brutas
from ingrocz.materiales import F_24
from ingrocz.catalogo import CATALOGO_C, CATALOGO_Z
from ingrocz.main import (
    calcular_correa, ConfiguracionCorrea, ConfigLTBGravedad, ConfigLTBSuccion, ConfigApoyo,
    calcular_correa_dos_secciones, calcular_correa_verificacion_empalmes, coeficiente_Cb,
)
from ingrocz.verif_corte import PHI_V, resistencia_nominal_corte
from ingrocz.verif_flexion import PHI_B_ALA_RIGIDIZADA, resistencia_nominal_flexion, resistencia_nominal_flexion_debil
from ingrocz.verif_ltb import verificar_ltb
from ingrocz.zonas import (
    apoyos_con_solape,
    apoyos_de_vano,
    rangos_de_vano,
    rangos_fuera_de_solapes,
    segmentos_no_arriostrados,
    x_tillas,
    zonas_de_solape,
)

PERFIL = CATALOGO_C[92].a_perfil_cz(F_24)   # C 180x100x30x2.5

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


def test_configuracion_invalida_lanza_valueerror():
    for crear in (lambda: ConfigLTBGravedad(metodo="invalido"), lambda: ConfigLTBSuccion(metodo="invalido"),
                  lambda: ConfigLTBGravedad(metodo="abulonada"),            # falta la separación de tornillos
                  lambda: ConfigApoyo(5.0, "unida", "un_ala", posicion="otra")):
        with pytest.raises(ValueError):
            crear()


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
        assert rangos_de_vano(geo, "extremo") == [(0.0, 12.0)]
        assert rangos_de_vano(geo, "intermedio") == []
        assert apoyos_de_vano(geo, "extremo") == [0, 1, 2]
        assert apoyos_de_vano(geo, "intermedio") == []

    def test_cuatro_luces_separa_extremos_de_intermedios(self):
        assert rangos_de_vano(GEO_CONTINUA, "extremo") == [(0.0, 6.0), (18.0, 24.0)]
        assert rangos_de_vano(GEO_CONTINUA, "intermedio") == [(6.0, 18.0)]
        assert apoyos_de_vano(GEO_CONTINUA, "extremo") == [0, 1, 3, 4]
        assert apoyos_de_vano(GEO_CONTINUA, "intermedio") == [1, 2, 3]

    def test_tipo_invalido_lanza_valueerror(self):
        with pytest.raises(ValueError):
            rangos_de_vano(GEO_CONTINUA, "otro")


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
        """Con las dos secciones IDÉNTICAS, la viga es la misma de
        `calcular_correa`: el mayor de los dos tramos es el de toda la correa."""
        p_ext, _ = self._perfiles()
        r_dos = calcular_correa_dos_secciones(p_ext, p_ext, geo=GEO_CONTINUA, hipotesis=HIPOTESIS,
                                               config=CONFIG_CONTINUA)
        r_uno = calcular_correa(p_ext, GEO_CONTINUA, HIPOTESIS, config=CONFIG_CONTINUA)
        assert max(r_dos.extremo.M_pos_max, r_dos.intermedio.M_pos_max) == pytest.approx(r_uno.M_pos_max, rel=1e-9)
        assert min(r_dos.extremo.M_neg_min, r_dos.intermedio.M_neg_min) == pytest.approx(r_uno.M_neg_min, rel=1e-9)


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


def test_x_tillas_y_segmentos_entre_arriostramientos():
    geo = replace(GEO_CONTINUA, n_luces=2, n_tillas=2, solapes=[])
    assert x_tillas(geo) == [2.0, 4.0, 8.0, 10.0]
    segmentos = segmentos_no_arriostrados(geo)
    assert len(segmentos) == 6 and segmentos[0] == (0.0, 2.0) and segmentos[-1] == pytest.approx((10.0, 12.0))


def test_con_solape_la_viga_es_mas_rigida_en_el_apoyo():
    """La rigidez del solape sale sola de los dos perfiles superpuestos, 2·EI: igual que
    si se la indica a mano, y con más momento en el apoyo que sin duplicarla."""
    def M_apoyo(**config):
        r = calcular_correa_verificacion_empalmes(PERFIL, GEO_CONTINUA, HIPOTESIS,
                                                  config=replace(CONFIG_CONTINUA, **config))
        return max(r.con_empalme.M_pos_max, -r.con_empalme.M_neg_min)
    EI = PERFIL.acero.E * propiedades_brutas(PERFIL).Ix * 1e-4
    assert M_apoyo() == pytest.approx(M_apoyo(EI_solape=2.0 * EI))
    assert M_apoyo() > M_apoyo(EI_solape=EI)


PERFIL_Z = CATALOGO_Z[0].a_perfil_cz(F_24)


class TestCalcularCorreaVerificacionEmpalmes:
    def test_sin_solapes_lanza_valueerror(self):
        geo = GeometriaPortico(separacion_porticos=6.0, separacion_correas=1.5,
                                condicion_apoyo="continua", n_luces=2, pendiente_grados=10.0)
        with pytest.raises(ValueError):
            calcular_correa_verificacion_empalmes(PERFIL_Z, geo, HIPOTESIS, config=CONFIG_CONTINUA)

    def test_da_dos_reportes_completos(self):
        r = calcular_correa_verificacion_empalmes(PERFIL_Z, GEO_CONTINUA, HIPOTESIS, config=CONFIG_CONTINUA)
        assert r.con_empalme.seccion.capas == 2 and r.sin_empalme.seccion.capas == 1
        assert r.con_empalme.perfil is r.sin_empalme.perfil is PERFIL_Z
        assert len(r.con_empalme.verificaciones_normativas) == 9
        assert len(r.sin_empalme.verificaciones_normativas) == 9
        assert r.verifica_global == (r.con_empalme.verifica_global and r.sin_empalme.verifica_global)

    def test_el_empalme_resiste_el_doble_que_una_seccion_no_mas(self):
        """Son dos chapas superpuestas, cada una con su espesor: la resistencia es el doble
        de la de una. Tomarlas como una sola chapa de espesor 2t daba de más, sobre todo en
        corte (hasta casi el triple) y en torsión (J ∝ t³)."""
        esbelto = PerfilCZ("Z", H=30.0, B=8.0, B2=7.2, D=2.5, t=0.2, R=0.3, acero=F_24)
        config = replace(CONFIG_CONTINUA, ltb_succion=ConfigLTBSuccion(metodo="general"))
        r = calcular_correa_verificacion_empalmes(esbelto, GEO_CONTINUA, HIPOTESIS, config=config)
        for nombre in ("v_gravedad", "v_succion", "v_corte", "v_corte_debil"):
            assert getattr(r.con_empalme, nombre).capacidad == pytest.approx(
                2.0 * getattr(r.sin_empalme, nombre).capacidad), nombre
        una_chapa_2t = PHI_V * resistencia_nominal_corte(replace(esbelto, t=0.4))
        assert una_chapa_2t > 2.0 * r.con_empalme.v_corte.capacidad

    def test_rangos_y_apoyos_de_solape_cubren_solo_las_zonas_de_solape(self):
        # GEO_CONTINUA: 4 luces de 6m, Solape(1,0.6)/Solape(2,0.6)/Solape(3,0.6) -> apoyos internos 1,2,3
        assert apoyos_con_solape(GEO_CONTINUA) == {1, 2, 3}
        assert zonas_de_solape(GEO_CONTINUA) == [(5.7, 6.3), (11.7, 12.3), (17.7, 18.3)]
        assert rangos_fuera_de_solapes(GEO_CONTINUA) == [(0.0, 5.7), (6.3, 11.7), (12.3, 17.7), (18.3, 24.0)]
        assert rangos_fuera_de_solapes(GEO) is None

    def test_solapes_que_se_tocan_se_unen(self):
        geo = replace(GEO_CONTINUA, solapes=[Solape(1, 6.0), Solape(2, 6.0)])
        assert zonas_de_solape(geo) == [(3.0, 15.0)]

    def test_cada_reporte_mira_solo_su_zona(self):
        r = calcular_correa_verificacion_empalmes(PERFIL_Z, GEO_CONTINUA, HIPOTESIS, config=CONFIG_CONTINUA)
        zonas = zonas_de_solape(GEO_CONTINUA)
        def en_solape(x):
            return any(a - 1e-6 < x < b + 1e-6 for a, b in zonas)
        assert r.con_empalme.M_neg_min < 0.0 and r.sin_empalme.M_neg_min < 0.0
        assert en_solape(r.con_empalme.x_M_neg) and en_solape(r.con_empalme.x_M_pos)
        assert not any(a + 1e-6 < r.sin_empalme.x_M_pos < b - 1e-6 for a, b in zonas)      # el borde es de los dos


# ---------------------------------------------------------------------------
#  Apoyos: aplastamiento (C.3.4.1) e interacción con flexión (C.3.5)
# ---------------------------------------------------------------------------
def _con_apoyo(posicion="automatica", union_apoyo="unida"):
    return ConfiguracionCorrea(
        ltb_gravedad=ConfigLTBGravedad(metodo="general"), ltb_succion=ConfigLTBSuccion(metodo="general"),
        apoyo=ConfigApoyo(N_cm=5.0, union_apoyo=union_apoyo, caso_carga="un_ala", posicion=posicion))


def test_interaccion_aplastamiento_usa_el_ala_que_comprime_el_momento_del_apoyo():
    """C.3.5 es en la sección del apoyo: en una continua con carga de gravedad el momento
    ahí es negativo aunque el máximo de la correa sea positivo. Con una Z anidable (B≠B2)
    las dos alas dan Mnxo distinto y se ve cuál se usó."""
    perfil = PerfilCZ("Z", H=20.0, B=8.0, B2=6.0, D=2.0, t=0.2, R=0.3, acero=F_24)
    geo = replace(GEO_CONTINUA, solapes=[])
    r = calcular_correa(perfil, geo, [HipotesisDeCarga("D", TipoAccion.D, 0.6)], config=_con_apoyo("interior"))
    Mnxo = next(p.valor for p in r.v_interaccion_aplastamiento.pasos if p.variable == "Mnxo")
    inferior, superior = (resistencia_nominal_flexion(perfil, lado) for lado in ("inferior", "superior"))
    assert inferior != pytest.approx(superior)
    assert Mnxo == pytest.approx(inferior)


def test_posicion_automatica_distingue_apoyos_extremos_e_interiores():
    """Un apoyo extremo resiste bastante menos que uno interior."""
    auto, interior = (calcular_correa(PERFIL, GEO, HIPOTESIS, config=_con_apoyo(p)) for p in ("automatica", "interior"))
    assert "/extrema;" in auto.v_aplastamiento.notas and "/interior;" in interior.v_aplastamiento.notas
    assert auto.v_aplastamiento.capacidad < 0.6 * interior.v_aplastamiento.capacidad
    continua = calcular_correa(PERFIL, replace(GEO_CONTINUA, solapes=[]), HIPOTESIS, config=_con_apoyo())
    assert "/interior;" in continua.v_aplastamiento.notas              # ahí manda el segundo apoyo, con más reacción
    assert not auto.avisos and any("interior" in a for a in interior.avisos)


def test_en_los_apoyos_con_solape_aplastan_dos_almas():
    r = calcular_correa_verificacion_empalmes(PERFIL_Z, GEO_CONTINUA, HIPOTESIS, config=_con_apoyo("interior"))
    n = {tramo: [p.valor for p in reporte.v_aplastamiento.pasos if p.variable == "n"]
         for tramo, reporte in (("con", r.con_empalme), ("sin", r.sin_empalme))}
    assert r.con_empalme.v_aplastamiento.capacidad == pytest.approx(2.0 * r.sin_empalme.v_aplastamiento.capacidad)
    assert n == {"con": [2], "sin": []}


def test_sin_reaccion_que_comprima_no_hay_interaccion():
    """Con solo succión la correa tira de la unión en todos los apoyos: el momento del
    apoyo no cuenta para C.3.5."""
    geo = replace(GEO_CONTINUA, solapes=[])
    solo_viento = [HipotesisDeCarga("Viento", TipoAccion.W, -0.9)]
    r = calcular_correa(PERFIL, geo, solo_viento, config=_con_apoyo())
    assert r.v_aplastamiento.ratio == 0.0 and r.v_interaccion_aplastamiento.demanda == 0.0
    emp = calcular_correa_verificacion_empalmes(PERFIL_Z, GEO_CONTINUA, solo_viento, config=_con_apoyo())
    assert emp.con_empalme.v_interaccion_aplastamiento.demanda == 0.0


def test_tillas_reducen_el_momento_y_la_flecha_del_eje_debil():
    """Las tillas son apoyo del plano débil: con una tilla al medio la correa
    simple pasa a ser, en ese plano, una continua de dos tramos de L/2
    (M+ = 9/128·q·(L/2)², contra q·L²/8 sin tillas). La flecha débil se
    compara contra la luz entre tillas (Lu), no contra la de pórticos."""
    config = ConfiguracionCorrea(
        ltb_gravedad=ConfigLTBGravedad(metodo="abulonada", separacion_tornillos_cm=30.0),
        ltb_succion=ConfigLTBSuccion(metodo="general"),
    )
    sin = calcular_correa(PERFIL, replace(GEO, n_tillas=0), HIPOTESIS, config=config)
    con = calcular_correa(PERFIL, replace(GEO, n_tillas=1), HIPOTESIS, config=config)
    assert con.My_pos_max == pytest.approx(sin.My_pos_max * (9 / 128) / 4 / (1 / 8), rel=1e-3)
    assert con.flecha_debil_max < sin.flecha_debil_max / 10
    assert con.v_flecha_debil.capacidad == pytest.approx(GEO.separacion_porticos / 2 / 150)


def test_biaxial_no_es_menos_exigente_que_el_pandeo_del_mismo_lado():
    """Sin tillas el pandeo lateral-torsional del ala inferior gobierna la
    flexión; la interacción biaxial (C.5.2.1, Mnx de C.3.1 completo) no
    puede dar un ratio menor que esa verificación sola."""
    config = ConfiguracionCorrea(
        ltb_gravedad=ConfigLTBGravedad(metodo="abulonada", separacion_tornillos_cm=30.0),
        ltb_succion=ConfigLTBSuccion(metodo="general"),
    )
    r = calcular_correa(PERFIL, replace(GEO, n_tillas=0), HIPOTESIS, config=config)
    assert r.v_succion.ratio > 1.0
    assert r.v_biaxial.ratio >= r.v_succion.ratio - 1e-9
    assert "pandeo lateral-torsional" in r.v_biaxial.notas


def test_flexion_corte_usa_M_y_V_de_la_misma_seccion():
    """C.3.3: Mu y Vu concurrentes. El resultado queda entre el término de
    flexión solo (el punto de M máximo está entre los candidatos) y la
    combinación de los máximos globales (cota superior, criterio anterior)."""
    geo = GeometriaPortico(separacion_porticos=6.0, separacion_correas=1.5, n_tillas=1,
                           condicion_apoyo="continua", n_luces=3, pendiente_grados=10.0)
    r = calcular_correa(PERFIL, geo, HIPOTESIS, config=ConfiguracionCorrea(
        ltb_gravedad=ConfigLTBGravedad(metodo="abulonada", separacion_tornillos_cm=30.0),
        ltb_succion=ConfigLTBSuccion(metodo="general")))
    Vd = PHI_V * resistencia_nominal_corte(PERFIL)
    for v, M, lado in ((r.v_interaccion_grav, r.M_pos_max, "superior"),
                       (r.v_interaccion_succ, r.M_neg_min, "inferior")):
        Md = PHI_B_ALA_RIGIDIZADA * resistencia_nominal_flexion(PERFIL, lado)
        assert (M / Md) ** 2 - 1e-9 <= v.ratio < (M / Md) ** 2 + (r.V_max_abs / Vd) ** 2
        assert "concurrentes" in v.notas


def test_biaxial_usa_la_resistencia_de_cada_punto():
    """Con el Cb calculado, cada segmento entre tillas tiene su propia resistencia a
    pandeo: el peor punto de Mx/Mdx + My/Mdy se busca con la de cada uno, no con la del
    segmento que gobierna la flexión sola."""
    config = ConfiguracionCorrea(
        ltb_gravedad=ConfigLTBGravedad(metodo="abulonada", separacion_tornillos_cm=30.0),
        ltb_succion=ConfigLTBSuccion(metodo="general", Cb_calculado=True))
    geo = replace(GEO, n_tillas=2)
    r = calcular_correa(PERFIL, geo, HIPOTESIS, config=config)
    Mdy = PHI_B_ALA_RIGIDIZADA * min(resistencia_nominal_flexion_debil(PERFIL, lado) for lado in ("izquierda", "derecha"))
    peor = 0.0
    for a, b in segmentos_no_arriostrados(geo):                       # a mano, segmento por segmento
        for f, d in zip(r.envolvente.ultimas, r.envolvente_debil.ultimas, strict=True):
            en = (f.resultado.x >= a - 1e-9) & (f.resultado.x <= b + 1e-9)
            M, My = f.resultado.M[en], np.abs(d.resultado.M[en])
            Cb = np.floor(float(coeficiente_Cb(M, f.resultado.x[en])) * 100 + 1e-6) / 100
            Md_inf = verificar_ltb(PERFIL, "inferior", 0.0, 1.0, (b - a) * 100, 1.0, (b - a) * 100, Cb).capacidad
            Md_inf = min(Md_inf, PHI_B_ALA_RIGIDIZADA * resistencia_nominal_flexion(PERFIL, "inferior"))
            Md_sup = r.v_gravedad.capacidad
            peor = max(peor, float(np.max(np.abs(M) / np.where(M >= 0, Md_sup, Md_inf) + My / Mdy)))
    assert r.v_biaxial.ratio == pytest.approx(peor, rel=1e-6)


def test_correa_lateral_lleva_el_peso_al_eje_debil():
    geo = replace(GEO, correa_lateral=True, pendiente_grados=0.0)
    config = ConfiguracionCorrea(tipo_elemento_flecha="lateral")
    r = calcular_correa(PERFIL, geo, [HipotesisDeCarga("Revestimiento", TipoAccion.D, 0.2)], config=config)
    assert r.M_pos_max == 0.0 and r.My_pos_max > 0.0
    assert any("eje DÉBIL" in a or "DÉBIL" in a for a in r.avisos)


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
    from ingrocz.geometria_seccion import anchos_planos
    # Elegir un perfil donde H/t y h_plana/t caen a distinto lado de 60.
    for e in CATALOGO_C:
        p = e.a_perfil_cz(F_24)
        if anchos_planos(p)["alma"] / p.t < 60.0 <= p.H / p.t:
            assert verificar_limites_R(p).esbeltez_alma_ok
            break
    else:
        pytest.skip("ningún perfil del catálogo separa ambos criterios")


class TestCbCalculado:
    def test_coeficiente_Cb_casos_clasicos(self):
        x = np.linspace(0.0, 1.0, 101)
        assert coeficiente_Cb(np.full_like(x, 5.0), x) == pytest.approx(1.0)
        assert coeficiente_Cb(5.0 * x, x) == pytest.approx(12.5 / 7.5)                 # triangular
        assert coeficiente_Cb(4.0 * x * (1 - x), x) == pytest.approx(12.5 / 11.0)       # parábola
        assert coeficiente_Cb(np.zeros_like(x), x) == 1.0

    def test_opcional_y_mas_favorable_que_Cb_1(self):
        base = ConfiguracionCorrea(
            ltb_gravedad=ConfigLTBGravedad(metodo="abulonada", separacion_tornillos_cm=30.0),
            ltb_succion=ConfigLTBSuccion(metodo="general"))
        con_cb = replace(base, ltb_succion=ConfigLTBSuccion(metodo="general", Cb_calculado=True))
        geo = replace(GEO, n_tillas=0)
        r1 = calcular_correa(PERFIL, geo, HIPOTESIS, config=base)
        r2 = calcular_correa(PERFIL, geo, HIPOTESIS, config=con_cb)
        # viga simple con succión uniforme, un solo segmento: Cb = 12,5/11 (redondeado a 0,01)
        assert "Cb=1.13" in r2.v_succion.notas and "Cb calculado" in r2.v_succion.notas
        assert r2.v_succion.demanda == pytest.approx(r1.v_succion.demanda)
        assert r2.v_succion.ratio < r1.v_succion.ratio
        assert "Cb calculado" not in r1.v_succion.notas
