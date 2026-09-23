"""Tests del informe: agrupamiento, combinaciones críticas y recomendaciones."""

from fundar.core.geometria import Base, Columna, columna_excentrica
from fundar.core.materiales import Hormigon, Acero
from fundar.core.suelo import Suelo
from fundar.core.acciones import TipoAccion, Solicitacion, HipotesisCarga
from fundar.calculo.combinaciones import generar_todas
from fundar.calculo.pipeline import calcular_zapata
from fundar.reporte.informe import (
    construir_informe, segmentos, texto_plano, marcar, texto_de_runs, recomendacion,
)


def _hip(nombre, tipo, N=0.0, Vx=0.0, Vy=0.0, Mx=0.0, My=0.0):
    return HipotesisCarga(nombre, tipo, Solicitacion(N, Vx, Vy, Mx, My))


def _resultado(base=None, col=None):
    base = base or Base(L=2.6, B=2.6, h=0.55, Df=1.2, recubrimiento=0.075)
    col = col or Columna(bx=0.4, by=0.4)
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0, delta=25.0)
    horm, acero = Hormigon(fc=25.0), Acero(fy=420.0)
    hip = [
        _hip("PP", TipoAccion.D, N=785.0),
        _hip("Sob", TipoAccion.L, N=440.0, Mx=30.0),
        _hip("V", TipoAccion.W, N=-50.0, Vx=40.0, My=60.0),
    ]
    combos = generar_todas(hip)
    return calcular_zapata(base, col, suelo, horm, acero, combos)


# --- Marcado de símbolos ---------------------------------------------------
def test_marcar_subindices_superindices():
    # "A_s = 10 mm^2" no tiene una fracción ("A/B"): queda como texto normal
    # con sub/superíndices apilados (runs "sub"/"sup"), sin volverse una
    # imagen de ecuación aparte — solo las fracciones reales se renderizan
    # como bloque en el PDF.
    runs = marcar("A_s = 10 mm^2")
    assert not any(r.bloque for r in runs)
    assert any(r.estilo == "sub" and r.texto == "s" for r in runs)
    assert any(r.estilo == "sup" and r.texto == "2" for r in runs)
    # El texto plano (UI / fallback) no debe perder la información.
    assert texto_de_runs(runs) == "As = 10 mm²"


def test_marcar_simbolos_compactos():
    # Sin fracción: texto normal (no bloque), con los símbolos ya expandidos.
    runs = marcar("Vu ≤ φVc")
    assert not any(r.bloque for r in runs)
    assert any(r.estilo == "sub" and r.texto == "u" for r in runs)
    assert any(r.estilo == "sub" and r.texto == "c" for r in runs)


def test_marcar_fraccion_real_se_renderiza_como_bloque():
    # Con una fracción real ("A/B"), sí se arma la imagen de ecuación
    # apilada (numerador/denominador), usando \frac (no \dfrac).
    runs = marcar("e_x = (My + N)/Ntotal")
    tex = next(r.tex[0] for r in runs if r.bloque)
    assert r"\frac{" in tex
    assert r"\dfrac{" not in tex


def test_texto_de_runs_convierte_super_digitos():
    assert "²" in texto_de_runs(marcar("mm^2"))


# --- Agrupamiento ----------------------------------------------------------
def test_agrupa_por_tipo_de_verificacion():
    rz = _resultado()
    inf = construir_informe(rz)
    # Muchas combinaciones, pero pocos GRUPOS de verificación.
    assert len(inf.grupos_servicio) <= 6      # A.2, A.3, A.4, A.6 (+A.5 si hay datos)
    # Cada grupo tiene un gobernante y ≥1 caso.
    for g in inf.grupos_servicio + inf.grupos_ultima:
        assert g.gobernante in g.casos
        assert len(g.casos) >= 1


def test_gobernante_es_el_de_mayor_aprovechamiento():
    rz = _resultado()
    inf = construir_informe(rz)
    for g in inf.grupos_ultima:
        assert all(g.gobernante.aprovechamiento >= c.aprovechamiento
                   for c in g.casos if c.estado is g.gobernante.estado)


# --- Combinaciones críticas ------------------------------------------------
def test_criticas_compresion_y_traccion():
    rz = _resultado()
    inf = construir_informe(rz)
    for etiq in ("servicio", "ultima"):
        crit = inf.criticas[etiq]
        assert crit is not None
        # La pésima en compresión tiene N máximo; la de tracción, N mínimo.
        assert crit["compresion"].N >= crit["traccion"].N


# --- Recomendaciones -------------------------------------------------------
def test_recomendacion_por_tipo():
    assert "área de la base" in recomendacion("A.2 Capacidad portante (σ_max ≤ q_adm)")
    assert "canto" in recomendacion("B.2 Corte en una dirección (Vu ≤ φVc)")
    assert recomendacion("algo desconocido")   # no vacío


def test_recomendacion_vuelco_mayorado_no_hereda_la_de_servicio():
    """B.0 (vuelco bajo cargas MAYORADAS) no debe heredar por substring la
    recomendación de A.3 (servicio). Ambos computan el peso propio estabilizante,
    pero A.3 exige además el margen FS ≥ FS_vuelco, así que la recomendación de
    B.0 apunta primero a las dimensiones en planta / excentricidad."""
    rec_b0 = recomendacion("B.0 Estabilidad al vuelco (cargas mayoradas)")
    rec_a3 = recomendacion("A.3 Vuelco")
    # Matcheo por substring distinto -> recomendaciones distintas.
    assert rec_b0 != rec_a3
    # La de A.3 (servicio) menciona el peso propio y el brazo estabilizante.
    assert "peso propio" in rec_a3 and "brazo estabilizante" in rec_a3
    # La de B.0 apunta a las dimensiones en planta / excentricidad y menciona el
    # peso propio estabilizante ya computado.
    assert "planta" in rec_b0.lower()
    assert "canto" in rec_b0.lower()
    assert "peso propio estabilizante" in rec_b0.lower()


def test_fallas_detectadas_con_base_chica():
    # Base muy chica -> varias fallas geotécnicas/estructurales.
    rz = _resultado(Base(L=1.4, B=1.4, h=0.35, Df=1.0, recubrimiento=0.075))
    inf = construir_informe(rz)
    assert len(inf.fallas) >= 1
    assert not inf.verifica


# --- Excentricidad ----------------------------------------------------------
def test_texto_menciona_excentricidad_de_esquina():
    base = Base(L=2.6, B=2.6, h=0.55, Df=1.2, recubrimiento=0.075)
    col = columna_excentrica(0.4, 0.4, base, {"+x", "+y"}, distancia_borde=0.05)
    rz = _resultado(base, col)
    inf = construir_informe(rz)
    texto = texto_plano(inf)
    assert "excéntrica" in texto
    assert "+x/+y" in texto
    assert "esquina" in texto
    assert "50 mm al borde" in texto


def test_texto_no_menciona_excentricidad_si_centrada():
    rz = _resultado()
    inf = construir_informe(rz)
    assert "excéntrica" not in texto_plano(inf)


# --- Segmentos y texto plano ----------------------------------------------
def test_segmentos_y_texto_plano():
    rz = _resultado()
    inf = construir_informe(rz)
    segs = segmentos(inf)
    assert any(estilo == "seccion" for estilo, _ in segs)
    texto = texto_plano(inf)
    assert "INFORME DE CÁLCULO" in texto
    assert "Combinaciones críticas" in texto
    assert "Pésima en compresión" in texto


# --- Cálculo detallado (pasos) ----------------------------------------------
def test_verificaciones_traen_pasos_detallados():
    """Cada verificación del pipeline debe traer su desarrollo paso a paso
    (fórmula, sustitución numérica y resultado)."""
    rz = _resultado()
    con_pasos = [v for v in rz.verificaciones if v.pasos]
    # Todas las verificaciones generadas por el pipeline llevan pasos.
    assert len(con_pasos) == len(rz.verificaciones)
    # A.2 incluye el paso previo §4 (traslado) y A.1 (presiones).
    a2 = next(v for v in rz.verif_servicio if "A.2" in v.nombre)
    texto_a2 = " ".join(a2.pasos)
    assert "Paso previo §4" in texto_a2
    assert "distribución de presiones" in texto_a2
    assert "N_total" in texto_a2
    # B.4 muestra el desarrollo completo del bloque rectangular.
    b4 = next(v for v in rz.verif_ultima if "B.4" in v.nombre)
    texto_b4 = " ".join(b4.pasos)
    for frag in ("Rn", "As_req", "As_min", "Mn", "β1"):
        assert frag in texto_b4, frag


def test_texto_plano_incluye_calculo_detallado():
    inf = construir_informe(_resultado())
    texto = texto_plano(inf)
    assert "Cálculo detallado:" in texto
    assert "Paso previo §4" in texto
    # Los pasos van numerados.
    assert "1. " in texto and "2. " in texto
