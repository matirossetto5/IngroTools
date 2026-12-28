"""Conducciones a presion (Darcy-Weisbach / Colebrook). Los valores esperados
vienen de formulas independientes (Hagen-Poiseuille, Swamee-Jain, Blasius) y de
valores clasicos del diagrama de Moody, no de la propia implementacion."""

import math

import pytest

from ingrohydra.core import presion as p
from ingrohydra.datos import viscosidad
from ingrohydra.procedimientos import presion as proc

NU_AGUA = 1.007e-6


def test_factor_laminar_es_64_sobre_re():
    f, regimen = p.factor_friccion(1000.0, 0.001)
    assert f == pytest.approx(0.064)
    assert regimen == "laminar"


@pytest.mark.parametrize("re, e_rel, esperado", [
    (1e5, 0.001, 0.0222),     # Moody clasico
    (1e6, 1e-4, 0.0134),
    (1e5, 0.0, 0.0180),       # tubo liso (Colebrook; Blasius da 0,0178)
    (1e7, 0.01, 0.0380),      # casi totalmente rugoso: f ~ 1/(2log10(3,7/(e/D)))^2
])
def test_colebrook_reproduce_el_diagrama_de_moody(re, e_rel, esperado):
    f, regimen = p.factor_friccion(re, e_rel)
    assert regimen == "turbulento"
    assert f == pytest.approx(esperado, rel=0.01)


def test_colebrook_cumple_su_propia_ecuacion():
    re, e_rel = 3.2e5, 0.00075
    f, _ = p.factor_friccion(re, e_rel)
    lado_derecho = -2 * math.log10(e_rel / 3.7 + 2.51 / (re * math.sqrt(f)))
    assert 1 / math.sqrt(f) == pytest.approx(lado_derecho, rel=1e-9)


def test_colebrook_coincide_con_swamee_jain():
    re, e_rel = 3.2e5, 0.00075
    f, _ = p.factor_friccion(re, e_rel)
    swamee_jain = 0.25 / math.log10(e_rel / 3.7 + 5.74 / re ** 0.9) ** 2
    assert f == pytest.approx(swamee_jain, rel=0.015)


def test_transicion_interpola_y_se_marca():
    f2000, _ = p.factor_friccion(2000.0, 0.001)
    f4000, _ = p.factor_friccion(4000.0, 0.001)
    f3000, regimen = p.factor_friccion(3000.0, 0.001)
    assert regimen == "transicion"
    assert f3000 == pytest.approx(0.5 * (f2000 + f4000))


def test_flujo_laminar_coincide_con_hagen_poiseuille():
    # Glicerina, tubo de 50 mm, 10 m, caudal chico -> laminar
    nu, d, l, q = 663e-6, 0.05, 10.0, 0.0002
    r = p.perdida_tramo(q, d, l, 0.0, nu)
    assert r.regimen == "laminar"
    hf_poiseuille = 128 * nu * l * q / (math.pi * p.GRAVEDAD * d ** 4)
    assert r.perdida_friccion == pytest.approx(hf_poiseuille, rel=1e-9)


def test_perdida_de_un_tramo_con_calculo_manual():
    # D=0,2 m, L=100 m, Q=0,05 m3/s, hierro galvanizado (e=0,15 mm), agua
    r = p.perdida_tramo(0.05, 0.2, 100.0, 0.00015, NU_AGUA)
    v = 0.05 / (math.pi * 0.2 ** 2 / 4)
    assert r.velocidad == pytest.approx(v)
    assert r.velocidad == pytest.approx(1.5915, abs=1e-4)
    assert r.reynolds == pytest.approx(v * 0.2 / NU_AGUA)
    assert r.regimen == "turbulento"
    assert r.rugosidad_relativa == pytest.approx(0.00075)
    # hf = f*(L/D)*V^2/2g con f de Colebrook ~ 0,0192
    assert r.factor_friccion == pytest.approx(0.0192, rel=0.02)
    assert r.perdida_friccion == pytest.approx(
        r.factor_friccion * (100 / 0.2) * v ** 2 / (2 * p.GRAVEDAD))
    assert r.gradiente == pytest.approx(r.perdida_friccion / 100.0)


def test_perdidas_localizadas_son_k_por_carga_de_velocidad():
    r = p.perdida_tramo(0.05, 0.2, 100.0, 0.00015, NU_AGUA, suma_k=3.5)
    assert r.perdida_localizada == pytest.approx(3.5 * r.velocidad ** 2 / (2 * p.GRAVEDAD))
    assert r.perdida_total == pytest.approx(r.perdida_friccion + r.perdida_localizada)


def test_caida_de_presion_equivalente():
    r = p.perdida_tramo(0.05, 0.2, 100.0, 0.00015, NU_AGUA)
    for fluido, ro in (("Agua", 998.0), ("Gasolina", 680.0)):      # la columna es DEL fluido: pesa según su densidad
        kpa = r.presion_perdida_kpa(viscosidad.densidad(fluido))
        assert kpa == pytest.approx(ro * 9.80665 * r.perdida_total / 1000)


def test_caudal_para_perdida_es_la_inversa_de_perdida_tramo():
    q = 0.037
    h = p.perdida_tramo(q, 0.15, 250.0, 0.00015, NU_AGUA, suma_k=2.0).perdida_total
    assert p.caudal_para_perdida(h, 0.15, 250.0, 0.00015, NU_AGUA, 2.0) == pytest.approx(q, rel=1e-6)


@pytest.mark.parametrize("args", [
    (0.0, 0.2, 100.0, 0.0, NU_AGUA), (0.05, 0.0, 100.0, 0.0, NU_AGUA),
    (0.05, 0.2, 0.0, 0.0, NU_AGUA), (0.05, 0.2, 100.0, -1e-4, NU_AGUA),
])
def test_entradas_invalidas(args):
    with pytest.raises(ValueError):
        p.perdida_tramo(*args)


# --- procedimiento -------------------------------------------------------

def test_rugosidad_con_rango_toma_el_extremo_seguro():
    assert proc.rugosidad_mm("Concreto") == 3.0
    assert proc.rugosidad_mm("Concreto", "minimo") == 0.3
    assert proc.rugosidad_mm("Concreto", "medio") == pytest.approx(1.65)
    assert proc.rugosidad_mm("Hierro galvanizado") == 0.15


def test_calcular_tramo_convierte_unidades():
    r = proc.calcular_tramo(50.0, 200.0, 100.0, "Hierro galvanizado")      # l/s, mm
    ref = p.perdida_tramo(0.05, 0.2, 100.0, 0.00015, 1.007e-6)
    assert r.perdida_total == pytest.approx(ref.perdida_total)


def test_seleccionar_diametro_respeta_velocidad_y_perdida():
    sin_limite_de_perdida = proc.seleccionar_diametro(50.0, 100.0, "PVC", velocidad_max=2.0)
    assert sin_limite_de_perdida.velocidad <= 2.0
    # un diametro menor excede la velocidad maxima
    menor = max(d for d in (110, 160, 200, 250, 315, 355, 400)
                if d / 1000 < sin_limite_de_perdida.diametro)
    assert proc.calcular_tramo(50.0, menor, 100.0, "PVC").velocidad > 2.0
    # limitar la perdida fuerza un diametro mayor o igual
    exigente = proc.seleccionar_diametro(50.0, 100.0, "PVC", velocidad_max=2.0, perdida_max_m=0.5)
    assert exigente.diametro >= sin_limite_de_perdida.diametro
    assert exigente.perdida_total <= 0.5


def test_seleccionar_diametro_sin_solucion_devuelve_none():
    assert proc.seleccionar_diametro(500.0, 100.0, "PVC", diametros_mm=[110, 160]) is None


# ------------------------------------------------------------------ memoria de la pestaña
def _memoria(regimen_caudal_ls, diametro_mm=110.0):
    from ingrohydra.reporte import memoria_presion as mp
    res = proc.calcular_tramo(regimen_caudal_ls, diametro_mm, 100.0, "PVC", "Agua", 2.0)
    return res, mp.memoria_presion_segmentos(res, "Agua", "PVC", proc.rugosidad_mm("PVC"),
                                             viscosidad.viscosidad("Agua"), 2.0, 2.0, 5.0)


def test_memoria_presion_tiene_los_pasos_y_los_numeros_del_resultado():
    res, seg = _memoria(20.0)
    tags = {t for t, _ in seg}
    assert {"titulo", "seccion", "formula", "calculo", "resultado", "nok"} <= tags
    texto = "\n".join(x for _, x in seg)
    assert f"{res.perdida_total:.3f}" in texto
    assert "Colebrook" in texto


def test_memoria_presion_pasa_por_el_motor_comun(tmp_path):
    from ingro_brand import memoria as motor
    from ingrohydra.reporte import comun
    _, seg = _memoria(20.0)
    m = comun.memoria_de("Presión", seg, {"Obra": "Impulsión"})
    motor.exportar_pdf(m, str(tmp_path / "p.pdf"))
    assert (tmp_path / "p.pdf").read_bytes().startswith(b"%PDF")
    motor.exportar_texto(m, str(tmp_path / "p.txt"))
    assert "Darcy" in (tmp_path / "p.txt").read_text(encoding="utf-8") or "hf" in (tmp_path / "p.txt").read_text(encoding="utf-8")


def test_memoria_presion_laminar_y_transicion():
    for caudal_ls, texto in ((0.01, "Hagen"), (0.26, "transición")):
        _, seg = _memoria(caudal_ls)
        assert texto in "\n".join(x for _, x in seg), caudal_ls
