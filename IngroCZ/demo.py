"""
LANZADOR DE DEMOSTRACIÓN — IngroCZ.

Corre TODO el flujo de cálculo, de punta a punta, con un ejemplo numérico
concreto (una correa C real del catálogo), e imprime en pantalla un
reporte legible de cada paso. Sirve para ver, en cualquier momento del
desarrollo, qué partes de la herramienta ya están funcionando y con qué
números — NO es todavía el `main.py` final del proyecto (eso incluye
lectura/escritura de Excel, ver `ingrocz-roadmap.md`, punto 6): este
script tiene los datos de entrada escritos a mano, más abajo, para que se
puedan editar directamente y volver a correr.

Cómo correrlo:
    python demo.py

Qué hace, en orden (cada paso usa un módulo ya cerrado del proyecto):
    1. Arma el perfil (catálogo) y la geometría del sistema.
    2. Calcula las propiedades de la sección BRUTA (Bloque 1) y las de
       TORSIÓN (centro de corte, Cw — bloque de pandeo lateral-torsional).
    3. Ingresa las hipótesis de carga (en Ton, como en Ingroma Fundar) y
       genera TODAS las combinaciones (servicio + últimas, CIRSOC 101).
    4. Resuelve la viga continua para cada combinación y arma la
       envolvente de solicitaciones (M, V, flecha).
    5. Corre las verificaciones de resistencia y de servicio:
         - Flexión con ala arriostrada (C.3.1.1) — valor de referencia,
           el máximo teórico si no hubiera pandeo lateral-torsional.
         - Pandeo lateral-torsional en GRAVEDAD, ala superior comprimida
           y atornillada a la cubierta (C.3.1.4).
         - Pandeo lateral-torsional en SUCCIÓN, ala inferior comprimida y
           libre, con el ala superior (traccionada) atornillada a la
           cubierta (C.3.1.3, factor R).
         - Corte (C.3.2.1).
         - Flecha de servicio vs. límite admisible.
    6. Imprime un resumen final con los ratios demanda/capacidad.
"""

from __future__ import annotations

import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from ingrocz.dominio import (
    Acero, GeometriaPortico, HipotesisDeCarga, TipoAccion, OpcionesCombinacion,
)
from ingrocz.catalogo import CATALOGO_C
from ingrocz.geometria_seccion import propiedades_brutas
from ingrocz.torsion_seccion import propiedades_torsion
from ingrocz.cargas import generar_todas
from ingrocz.dominio import TipoCombinacion
from ingrocz.viga_continua import construir_malla_correa, resolver_viga_continua
from ingrocz.seccion_efectiva import propiedades_efectivas_flexion
from ingrocz.verif_flexion import resistencia_nominal_flexion_arriostrada
from ingrocz.verif_corte import verificar_corte
from ingrocz.verif_ltb import (
    verificar_ltb_ala_comprimida_abulonada, verificar_flexion_ala_traccionada_R,
    factor_R, verificar_limites_R,
)

import numpy as np


# ===========================================================================
#  1) DATOS DE ENTRADA — editar acá para probar otro caso
# ===========================================================================
ACERO = Acero(Fy=23.5, Fu=41.0)                      # kN/cm² (~235/410 MPa)
PERFIL_CATALOGO = CATALOGO_C[92]                      # C 180x100x30x2.5 -- elegir índice del catálogo
PERFIL = PERFIL_CATALOGO.a_perfil_cz(ACERO)

GEO = GeometriaPortico(
    separacion_porticos=6.0,     # m — luz de la correa
    separacion_correas=1.50,     # m — ancho tributario
    n_tillas=1,                  # -> Lu = 6.0/2 = 3.0 m
    condicion_apoyo="simple",
    pendiente_grados=10.0,
)

SEPARACION_TORNILLOS_CM = 30.0   # separación de tornillos autoperforantes al ala comprimida (C.3.1.4)
LIMITE_FLECHA = 180.0            # L/180, ajustar según el caso (p.ej. L/240 con cielorraso)

HIPOTESIS = [
    HipotesisDeCarga.desde_ton("Peso propio + cubierta", TipoAccion.D, 0.0150),   # Ton/m²
    HipotesisDeCarga.desde_ton("Sobrecarga de cubierta", TipoAccion.Lr, 0.0400),  # Ton/m²
    HipotesisDeCarga.desde_ton("Viento succión", TipoAccion.W, -0.0900),          # Ton/m²
]
OPCIONES = OpcionesCombinacion()


# ===========================================================================
#  Utilidades de impresión
# ===========================================================================
def _titulo(txt: str) -> None:
    print()
    print("=" * 78)
    print(txt)
    print("=" * 78)


def _linea(etiqueta: str, valor) -> None:
    print(f"  {etiqueta:<42} {valor}")


def _reporte_verificacion(v) -> None:
    estado = "VERIFICA" if v.verifica else "NO VERIFICA"
    print(f"  [{estado:>11}] {v.nombre}  ({v.articulo}, {v.plano})")
    print(f"               demanda={v.demanda:.4f}  capacidad={v.capacidad:.4f}  ratio={v.ratio:.3f}")
    if v.notas:
        print(f"               {v.notas}")


# ===========================================================================
#  2) GEOMETRÍA Y SECCIÓN
# ===========================================================================
_titulo("1) PERFIL Y SECCIÓN")
_linea("Perfil de catálogo", PERFIL_CATALOGO.nombre)
_linea("tipo / H / B / B2 / D / t / R [cm]",
       f"{PERFIL.tipo} / {PERFIL.H:.2f} / {PERFIL.B:.2f} / {PERFIL.B2:.2f} / {PERFIL.D:.2f} / {PERFIL.t:.3f} / {PERFIL.R:.3f}")
_linea("Acero Fy / Fu [kN/cm²]", f"{ACERO.Fy:.2f} / {ACERO.Fu:.2f}")

bruta = propiedades_brutas(PERFIL)
_linea("Área bruta A [cm²]", f"{bruta.area:.3f}")
_linea("Ix bruta [cm4]", f"{bruta.Ix:.1f}")
_linea("Iy bruta [cm4]", f"{bruta.Iy:.1f}")
_linea("Ixy bruta [cm4]", f"{bruta.Ixy:.1f}")
_linea("Sx_sup / Sx_inf brutos [cm3]", f"{bruta.Sx_sup:.2f} / {bruta.Sx_inf:.2f}")

torsion = propiedades_torsion(PERFIL)
_linea("Centro de corte x0,y0 (rel. baricentro) [cm]", f"{torsion.x0:.3f}, {torsion.y0:.3f}")
_linea("Constante de alabeo Cw [cm6]", f"{torsion.Cw:.1f}")
_linea("J (St. Venant) [cm4]", f"{bruta.J:.4f}")

_linea("Luz / separación correas / pendiente", f"{GEO.separacion_porticos:.2f} m / {GEO.separacion_correas:.2f} m / {GEO.pendiente_grados:.1f}°")
_linea("Longitud no arriostrada Lu (tillas)", f"{GEO.longitud_no_arriostrada:.2f} m")


# ===========================================================================
#  3) CARGAS Y COMBINACIONES
# ===========================================================================
_titulo("2) HIPÓTESIS DE CARGA Y COMBINACIONES")
for h in HIPOTESIS:
    _linea(f"{h.nombre} ({h.tipo.value})", f"{h.valor:.4f} kN/m²  [{h.tipo.etiqueta}]")

combinaciones = generar_todas(HIPOTESIS, GEO, OPCIONES)
n_serv = sum(1 for c in combinaciones if c.tipo is TipoCombinacion.SERVICIO)
n_ult = sum(1 for c in combinaciones if c.tipo is TipoCombinacion.ULTIMA)
_linea("Combinaciones generadas", f"{len(combinaciones)}  ({n_serv} servicio + {n_ult} última)")


# ===========================================================================
#  4) VIGA CONTINUA — resolver cada combinación
# ===========================================================================
EI_normal = ACERO.E * bruta.Ix * 1e-4   # kN/cm² · cm4 · 1e-4 -> kN·m²

resultados = []
for c in combinaciones:
    malla = construir_malla_correa(GEO, EI_normal, EI_normal, q=c.q_fuerte)
    r = resolver_viga_continua(malla)
    resultados.append((c, r))

# Envolvente de momento, separando por SIGNO (no solo |M|): el signo define
# qué ala está comprimida (M>0 -> ala superior comprimida = gravedad;
# M<0 -> ala inferior comprimida = succión). Solo entre combinaciones ÚLTIMA.
M_pos_max, c_M_pos = 0.0, None
M_neg_min, c_M_neg = 0.0, None
V_max_abs, c_V = 0.0, None
for c, r in resultados:
    if c.tipo is TipoCombinacion.ULTIMA:
        m_max, m_min = float(np.max(r.M)), float(np.min(r.M))
        if m_max > M_pos_max:
            M_pos_max, c_M_pos = m_max, c
        if m_min < M_neg_min:
            M_neg_min, c_M_neg = m_min, c
        v_abs = float(np.max(np.abs(r.V)))
        if v_abs > V_max_abs:
            V_max_abs, c_V = v_abs, c

flecha_max, c_flecha = 0.0, None
for c, r in resultados:
    if c.tipo is TipoCombinacion.SERVICIO:
        f = float(np.max(np.abs(r.v_diag)))
        if f > flecha_max:
            flecha_max, c_flecha = f, c

_titulo("3) SOLICITACIONES GOBERNANTES (envolvente)")
_linea("M+ máx. (gravedad, ala SUP comprimida) [kN·m]", f"{M_pos_max:.3f}   <- {c_M_pos.nombre if c_M_pos else '-'}")
_linea("M- mín. (succión, ala INF comprimida) [kN·m]", f"{M_neg_min:.3f}   <- {c_M_neg.nombre if c_M_neg else '-'}")
_linea("V máx. |V| [kN]", f"{V_max_abs:.3f}   <- {c_V.nombre if c_V else '-'}")
_linea("Flecha máx. [cm]", f"{flecha_max * 100:.3f}   <- {c_flecha.nombre if c_flecha else '-'}")


# ===========================================================================
#  5) VERIFICACIONES
# ===========================================================================
_titulo("4) VERIFICACIONES DE RESISTENCIA (combinaciones ÚLTIMAS)")

print("\n-- Referencia: flexión con ala arriostrada en forma continua (C.3.1.1) --")
ef_sup = propiedades_efectivas_flexion(PERFIL, "superior")
ef_inf = propiedades_efectivas_flexion(PERFIL, "inferior")
_linea("Mn arriostrada, ala SUP comprimida [kN·m]", f"{resistencia_nominal_flexion_arriostrada(PERFIL, ef_sup):.3f}")
_linea("Mn arriostrada, ala INF comprimida [kN·m]", f"{resistencia_nominal_flexion_arriostrada(PERFIL, ef_inf):.3f}")

print("\n-- Gravedad: ala superior comprimida, atornillada a cubierta (C.3.1.4) --")
v_grav = verificar_ltb_ala_comprimida_abulonada(
    PERFIL, "superior", Mu=M_pos_max, separacion_tornillos=SEPARACION_TORNILLOS_CM,
)
_reporte_verificacion(v_grav)

print("\n-- Succión: ala inferior comprimida (libre), ala superior traccionada")
print("   atornillada a cubierta -> factor R (C.3.1.3) --")
lim_R = verificar_limites_R(PERFIL, luz_m=GEO.separacion_porticos)
_linea("Factor R (Tabla C.3-1)", f"{factor_R(PERFIL):.2f}")
_linea("Límites geométricos C.3.1.3 cumplidos", lim_R.todas_ok)
if not lim_R.todas_ok:
    _linea("  detalle", lim_R)
v_succ = verificar_flexion_ala_traccionada_R(PERFIL, "inferior", Mu=M_neg_min)
_reporte_verificacion(v_succ)

print("\n-- Corte (C.3.2.1) --")
v_corte = verificar_corte(PERFIL, Vu=V_max_abs)
_reporte_verificacion(v_corte)

_titulo("5) SERVICIO — FLECHA")
flecha_admisible_m = GEO.separacion_porticos / LIMITE_FLECHA
ratio_flecha = flecha_max / flecha_admisible_m
estado_flecha = "VERIFICA" if ratio_flecha <= 1.0 else "NO VERIFICA"
_linea("Límite adoptado", f"L/{LIMITE_FLECHA:.0f}")
_linea("Flecha admisible [cm]", f"{flecha_admisible_m * 100:.3f}")
_linea("Flecha máx. calculada [cm]", f"{flecha_max * 100:.3f}")
print(f"  [{estado_flecha:>11}] ratio = {ratio_flecha:.3f}")


# ===========================================================================
#  6) RESUMEN FINAL
# ===========================================================================
_titulo("RESUMEN")
todas = [v_grav, v_succ, v_corte]
for v in todas:
    _reporte_verificacion(v)
print(f"\n  [{estado_flecha:>11}] Flecha de servicio, ratio={ratio_flecha:.3f}")

gobierna = max(todas, key=lambda v: v.ratio)
ratio_max_global = max(gobierna.ratio, ratio_flecha)
print()
print(f"  Verificación más exigida (resistencia): {gobierna.nombre} — ratio {gobierna.ratio:.3f}")
print(f"  Ratio máximo global (resistencia + servicio): {ratio_max_global:.3f}")
print()
print("  Nota: este demo repite el flujo A MANO con datos hardcodeados, por eso")
print("  NO corre aplastamiento (C.3.4.1), interacciones M-V/M-aplastamiento")
print("  (C.3.3/C.3.5) ni el plano débil (q_debil, interacción biaxial C.5.2.1)")
print("  — todo eso YA está cerrado y conectado en ingrocz/main.py::calcular_correa()")
print("  (y en io_excel.py, el pipeline real Excel->cálculo->Excel). El roadmap")
print("  del proyecto está CERRADO salvo el 'plano débil biaxial con carga axial'")
print("  (Pu != 0, C.4 + C.5.2.1 completo), sin bloque asignado — ver ingrocz-roadmap.md.")
