"""
Registro de referencias normativas.

Cada cálculo del sistema debe poder citar la fuente (reglamento, artículo,
expresión). Este módulo centraliza esas referencias para que:

  1. Estén en un solo lugar, fáciles de auditar contra el texto oficial.
  2. Puedan marcarse como POR_CONFIRMAR mientras no se valide el artículo.
  3. La memoria de cálculo las inserte automáticamente.

Los artículos de CIRSOC 201-2025 y las combinaciones de CIRSOC 101-2025 se
contrastaron con el texto oficial (Resolución 11/2026, argentina.gob.ar). Lo que
queda en `POR_CONFIRMAR` son criterios de proyecto, no artículos de norma.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class EstadoRef(str, Enum):
    """Grado de confianza de una referencia normativa."""

    CONFIRMADA = "confirmada"        # verificada contra texto oficial
    POR_CONFIRMAR = "por_confirmar"  # número de artículo tentativo


@dataclass(frozen=True)
class Referencia:
    """Una cita normativa concreta."""

    reglamento: str          # ej. "CIRSOC 201-2025"
    articulo: str            # ej. "art. 11.11 (corte en dos direcciones)"
    tema: str                # descripción corta de qué regula
    expresion: str = ""      # fórmula/criterio aplicado (texto plano)
    # Misma fórmula en notación mathtext (una línea por cada sub-expresión),
    # para renderizarla como ecuación tipo Word/Equation Editor en el PDF
    # (ver fundar/reporte/matexpr.py). Sin delimitadores "$".
    expresion_tex: tuple[str, ...] = ()
    estado: EstadoRef = EstadoRef.POR_CONFIRMAR

    def cita(self) -> str:
        marca = "" if self.estado is EstadoRef.CONFIRMADA else "  [POR CONFIRMAR]"
        return f"{self.reglamento} — {self.articulo}{marca}"

    def __str__(self) -> str:  # pragma: no cover - conveniencia
        return self.cita()


# ---------------------------------------------------------------------------
# Catálogo de referencias.
#
# Se declaran acá para reutilizarlas desde los módulos de verificación.
# ---------------------------------------------------------------------------

REGL_201 = "CIRSOC 201-2025"
REGL_101 = "CIRSOC 101-2025"


CATALOGO: dict[str, Referencia] = {
    "combinaciones_carga": Referencia(
        reglamento=REGL_101,
        articulo="art. 2.3.2 (estados límite últimos), igual a la Tabla 5.3.1 de CIRSOC 201-2025",
        tema="Combinaciones de carga mayoradas",
        estado=EstadoRef.CONFIRMADA,
    ),
    "presion_suelo_servicio": Referencia(
        reglamento=REGL_201,
        articulo="art. 13.3.1.1 (área de la base sin exceder la capacidad portante admisible) + 13.2.6.1",
        tema="Verificación geotécnica en servicio: sigma_max <= q_adm",
        estado=EstadoRef.CONFIRMADA,
    ),
    "capacidad_portante": Referencia(
        reglamento="Bibliografía geotécnica",
        articulo="Vesić (1973/75); Meyerhof (1963); Bowles §4; Das",
        tema="Capacidad de carga última (ecuación general) y área efectiva",
        expresion="q_ult = c·Nc·sc·dc·ic + q·Nq·sq·dq·iq + 0.5·γ·B'·Nγ·sγ·dγ·iγ",
        expresion_tex=(
            r"q_{ult} = c \cdot N_c s_c d_c i_c + q \cdot N_q s_q d_q i_q "
            r"+ 0.5 \cdot \gamma \cdot B' \cdot N_\gamma s_\gamma d_\gamma i_\gamma",
        ),
        estado=EstadoRef.CONFIRMADA,
    ),
    "vuelco": Referencia(
        reglamento="Bibliografía geotécnica",
        articulo="Bowles; Das — estabilidad al vuelco",
        tema="FS al vuelco = M_estab / M_volcador",
        estado=EstadoRef.CONFIRMADA,
    ),
    "deslizamiento": Referencia(
        reglamento="Bibliografía geotécnica",
        articulo="Bowles; Das; Coduto — deslizamiento en la base",
        tema="FS al deslizamiento = (N·tanδ + c_a·A) / H",
        estado=EstadoRef.CONFIRMADA,
    ),
    "despegue_limite": Referencia(
        reglamento=REGL_201,
        articulo="criterio de proyecto — despegue / regla del tercio medio",
        tema="Límite de despegue de la base (resultante en el kern)",
    ),
    "asentamiento_inmediato": Referencia(
        reglamento="Bibliografía geotécnica",
        articulo="Solución elástica de Boussinesq/Schleicher (centro de un área rectangular flexible = "
                  "4 esquinas de (B/2)×(L/2)); ver Poulos & Davis (1974); Bowles; Das",
        tema="Asentamiento inmediato (elástico) de la base",
        expresion="Si = Ip(m)·q·B·(1-ν²)/Es ; m=L/B",
        expresion_tex=(
            r"S_i = \dfrac{I_p(m) \cdot q \cdot B \cdot (1-\nu^2)}{E_s}",
            r"m = \dfrac{L}{B}",
        ),
        estado=EstadoRef.CONFIRMADA,
    ),
    "asentamiento_consolidacion": Referencia(
        reglamento="Bibliografía geotécnica",
        articulo="Terzaghi–Peck–Mesri; Das — consolidación unidimensional, suelo normalmente consolidado",
        tema="Asentamiento por consolidación primaria",
        expresion="Sc = Cc·H/(1+e0)·log10((σ'0+Δσ)/σ'0)",
        expresion_tex=(
            r"S_c = \dfrac{C_c \cdot H}{1+e_0} \cdot "
            r"\log_{10}\!\left(\dfrac{\sigma'_0+\Delta\sigma}{\sigma'_0}\right)",
        ),
        estado=EstadoRef.CONFIRMADA,
    ),
    "asentamiento_limite": Referencia(
        reglamento="Criterio de proyecto",
        articulo="Valor de referencia en el entorno de Skempton & MacDonald (1956) / Sowers — "
                  "el límite exacto depende del tipo de estructura y debe fijarlo el proyectista",
        tema="Límite de asentamiento total admisible",
        expresion="S_total = Si + Sc ≤ asentamiento_admisible (configurable)",
        expresion_tex=(r"S_{total} = S_i + S_c \leq S_{adm}",),
    ),
    "flexion": Referencia(
        reglamento=REGL_201,
        articulo="art. 22.3 y 22.2.2.4 (bloque rectangular); sección crítica art. 13.2.7.1 (cara de columna); φ art. 21.2",
        tema="Armadura de flexión de la base",
        expresion="Mn = As·fy·(d − a/2), a = As·fy/(0.85·f'c·b); β1 Tabla 22.2.2.4.3",
        expresion_tex=(
            r"M_n = A_s f_y \left(d - \dfrac{a}{2}\right)",
            r"a = \dfrac{A_s f_y}{0.85\, f'_c\, b}",
        ),
        estado=EstadoRef.CONFIRMADA,
    ),
    "corte_una_direccion": Referencia(
        reglamento=REGL_201,
        articulo="art. 22.5.5 y exención art. 13.2.6.2(a); sección crítica art. 13.2.7.2 (a 'd' de la cara); φ art. 21.2",
        tema="Corte en una dirección (viga ancha) en bases superficiales",
        expresion="Vc = 0.17·λ·√f'c·bw·d ; √f'c ≤ 8.3 MPa (art. 22.5.3.1); Vu ≤ φ(Vc+0.66√f'c·bw·d) (art. 22.5.1.2)",
        expresion_tex=(
            r"V_c = 0.17\, \lambda \sqrt{f'_c}\, b_w d",
            r"V_u \leq \varphi\,(V_c + 0.66\sqrt{f'_c}\, b_w d)",
        ),
        estado=EstadoRef.CONFIRMADA,
    ),
    "altura_util_min": Referencia(
        reglamento=REGL_201,
        articulo="art. 13.3.1.2 (altura útil de la armadura inferior ≥ 150 mm)",
        tema="Altura útil mínima de la base",
        estado=EstadoRef.CONFIRMADA,
    ),
    "distribucion_armadura": Referencia(
        reglamento=REGL_201,
        articulo="art. 13.3.3.2 y 13.3.3.3 (franja central en bases rectangulares)",
        tema="Distribución de armadura en dos direcciones",
        expresion="γs = 2/(β + 1), β = lado largo / lado corto (Ec. 13.3.3.3)",
        expresion_tex=(
            r"\gamma_s = \dfrac{2}{\beta+1}, \quad "
            r"\beta = \dfrac{\mathrm{lado\ largo}}{\mathrm{lado\ corto}}",
        ),
        estado=EstadoRef.CONFIRMADA,
    ),
    "corte_dos_direcciones": Referencia(
        reglamento=REGL_201,
        articulo="art. 22.6.5.2 (Tabla) con λs=1.0 para bases (art. 13.2.6.2(b)); sección crítica a d/2 (art. 22.6.4.1); transferencia de momento art. 8.4.4",
        tema="Punzonado (corte en dos direcciones) con transferencia de momento biaxial",
        expresion="vc = λs·√f'c·min{0.33; 0.17(1+2/β); 0.083(2+αs·d/bo)}; vu = Vu/(bo·d) + Σ γv·Msc·c/Jc",
        expresion_tex=(
            r"v_c = \lambda_s \sqrt{f'_c}\, "
            r"\min\left\{0.33;\ 0.17\left(1+\dfrac{2}{\beta}\right);\ "
            r"0.083\left(2+\dfrac{\alpha_s d}{b_o}\right)\right\}",
            r"v_u = \dfrac{V_u}{b_o d} + \sum \dfrac{\gamma_v M_{sc}\, c}{J_c}",
        ),
        estado=EstadoRef.CONFIRMADA,
    ),
    "anclaje": Referencia(
        reglamento=REGL_201,
        articulo="art. 25.4.2 (Tabla 25.4.2.3); ld ≥ 300 mm (25.4.2.1); √f'c ≤ 8.3 MPa (25.4.1.4); factores Tabla 25.4.2.5; ganchos art. 25.4.3.1 y Tabla 25.4.3.2",
        tema="Longitud de anclaje de barras conformadas en tracción",
        expresion="ld = (fy·ψt·ψe·ψg / (C·λ·√f'c))·db ; C=1.7(db>16)/2.1(db≤16) favorable, 1.1/1.4 otros ; "
                  "con gancho ldh = (0.24·fy·ψe·ψs·ψcc·ψr/(λ·√f'c))·db ≥ máx(8·db; 150 mm)",
        expresion_tex=(
            r"l_d = \dfrac{f_y\, \psi_t \psi_e \psi_g}{C \cdot \lambda \sqrt{f'_c}} \cdot d_b",
        ),
        estado=EstadoRef.CONFIRMADA,
    ),
    "aplastamiento": Referencia(
        reglamento=REGL_201,
        articulo="art. 22.8.3.2 (Tabla) + 16.3.3.4 (menor de columna y base); φ=0.65 (Cap. 21)",
        tema="Aplastamiento del hormigón bajo la columna",
        expresion="Bn = min(√(A2/A1); 2)·0.85·f'c·A1 (base) ; Bn = 0.85·f'c·A1 (columna)",
        expresion_tex=(
            r"B_n = \min\!\left(\sqrt{A_2/A_1};\ 2\right)\cdot 0.85\, f'_c\, A_1 "
            r"\quad \mathrm{(base)}",
            r"B_n = 0.85\, f'_c\, A_1 \quad \mathrm{(columna)}",
        ),
        estado=EstadoRef.CONFIRMADA,
    ),
    "armadura_espera": Referencia(
        reglamento=REGL_201,
        articulo="art. 16.3.4.1 (armadura mínima a través de la interfaz columna-base)",
        tema="Armadura de espera (dowels) mínima",
        expresion="As ≥ 0.005·Ag (Ag = área bruta de la columna)",
        expresion_tex=(r"A_s \geq 0.005 \cdot A_g",),
        estado=EstadoRef.CONFIRMADA,
    ),
    "corte_friccion": Referencia(
        reglamento=REGL_201,
        articulo="art. 22.9.4 (Vn=μ·Avf·fy, Tabla 22.9.4.2; límites Tabla 22.9.4.4; compresión permanente 22.9.4.5); φ=0.75",
        tema="Corte por fricción en la junta columna-base",
        expresion="Vn = μ·(Avf·fy + Nc) ; μ = 1.4 monolítico / 1.0 rugoso / 0.6 no rugoso",
        expresion_tex=(r"V_n = \mu \cdot (A_{vf} f_y + N_c)",),
        estado=EstadoRef.CONFIRMADA,
    ),
    "anclaje_compresion": Referencia(
        reglamento=REGL_201,
        articulo="art. 25.4.9 (ldc ≥ 200 mm, factores Tabla 25.4.9.3)",
        tema="Longitud de anclaje de barras en compresión (dowels)",
        expresion="ldc = max[(0.24·fy·ψr/(λ√f'c)); 0.043·fy·ψr]·db ; ldc ≥ 200 mm",
        expresion_tex=(
            r"l_{dc} = \max\!\left[\dfrac{0.24\, f_y \psi_r}{\lambda\sqrt{f'_c}};"
            r"\ 0.043\, f_y \psi_r\right]\cdot d_b",
        ),
        estado=EstadoRef.CONFIRMADA,
    ),
    "separacion_maxima": Referencia(
        reglamento=REGL_201,
        articulo="art. 8.7.2.2 (losas macizas en dos direcciones, aplicable a bases vía Cap. 13)",
        tema="Separación máxima de armadura de flexión",
        expresion="s ≤ min(2h; 300mm) en secciones críticas ; s ≤ min(3h; 300mm) en otras",
        expresion_tex=(
            r"s \leq \min(2h;\ 300\ \mathrm{mm}) \quad \mathrm{(secciones\ críticas)}",
            r"s \leq \min(3h;\ 300\ \mathrm{mm}) \quad \mathrm{(otras)}",
        ),
        estado=EstadoRef.CONFIRMADA,
    ),
    "separacion_minima": Referencia(
        reglamento=REGL_201,
        articulo="art. 25.2.1 (una capa horizontal) y 25.2.3 (armadura longitudinal de columnas)",
        tema="Separación mínima libre entre barras",
        expresion="s_libre ≥ max(25mm; db; (4/3)·dagg) ; columnas: max(40mm; 1.5·db; (4/3)·dagg)",
        expresion_tex=(
            r"s_{libre} \geq \max\!\left(25\ \mathrm{mm};\ d_b;\ "
            r"\frac{4}{3}\, d_{agg}\right)",
        ),
        estado=EstadoRef.CONFIRMADA,
    ),
    "recubrimiento_minimo": Referencia(
        reglamento=REGL_201,
        articulo="Tabla 20.5.1.3.1 (a: fundación sobre capa de limpieza; b: contacto directo con el suelo)",
        tema="Recubrimiento especificado mínimo de la armadura",
        expresion="55 mm o 60 mm (sobre limpieza) o 40 mm o 45 mm (contacto directo, "
                  "db>16), según control de ejecución",
        estado=EstadoRef.CONFIRMADA,
    ),
    "cuantia_minima": Referencia(
        reglamento=REGL_201,
        articulo="art. 8.6.1.1 (armadura mínima a flexión en bases en dos direcciones = retracción y temperatura)",
        tema="Cuantía mínima de armadura de la base",
        expresion="As_min = 0.0018·Ag",
        expresion_tex=(r"A_{s,min} = 0.0018 \cdot A_g",),
        estado=EstadoRef.CONFIRMADA,
    ),
    "traccion_espera": Referencia(
        reglamento=REGL_201,
        articulo="art. 16.3.1.2(b) (la armadura toma toda la tracción que cruza la interfaz); φ art. 21.2",
        tema="Armadura de espera con tracción neta en la columna",
        expresion="φ·As·fy ≥ |Nu|, φ = 0.90",
        expresion_tex=(r"\varphi A_s f_y \geq |N_u|",),
        estado=EstadoRef.CONFIRMADA,
    ),
    "cara_superior_simple": Referencia(
        reglamento=REGL_201,
        articulo="art. 14.5.2.1(a) (hormigón simple a flexión); espesor h − 50 mm art. 14.5.1.7; φ = 0.60 art. 21.2",
        tema="Cara superior de la base sin armadura, con despegue parcial",
        expresion="Mu ≤ φ·0.42·λ·√f'c·Sm",
        expresion_tex=(r"M_u \leq \varphi\, 0.42\, \lambda \sqrt{f'_c}\, S_m",),
        estado=EstadoRef.CONFIRMADA,
    ),
    "levantamiento": Referencia(
        reglamento="Bibliografía geotécnica/estructural",
        articulo="Analogía con el FS al vuelco (Bowles; Das), aplicada al arranque de "
                  "columna en combinaciones ÚLTIMAS con Nu ≤ 0 (tracción neta)",
        tema="FS al levantamiento cuando la combinación mayorada da axial neto de "
             "tracción en la columna (no hay reacción de suelo que equilibrar)",
        expresion="FS = (peso propio de la base + peso de relleno) / |Nu|",
        expresion_tex=(r"FS = \dfrac{W_{base} + W_{relleno}}{|N_u|}",),
    ),
    "cuantia_tronco": Referencia(
        reglamento=REGL_201,
        articulo="art. 10.6.1.1 (armadura longitudinal de columnas: mínima 1%, máxima 8% de Ag)",
        tema="Cuantía de armadura longitudinal del tronco de columna",
        expresion="0.01·Ag ≤ Ast ≤ 0.08·Ag",
        expresion_tex=(r"0.01 \cdot A_g \leq A_{st} \leq 0.08 \cdot A_g",),
        estado=EstadoRef.CONFIRMADA,
    ),
    "n_barras_tronco": Referencia(
        reglamento=REGL_201,
        articulo="art. 10.7.3.1 (cantidad mínima de barras longitudinales, columnas con estribos rectangulares)",
        tema="Cantidad mínima de barras longitudinales del tronco",
        expresion="n ≥ 4 (estribos rectangulares)",
        estado=EstadoRef.CONFIRMADA,
    ),
    "estribos_tronco": Referencia(
        reglamento=REGL_201,
        articulo="art. 25.7.2.1 (separación) y 25.7.2.2 (diámetro mínimo) de estribos en columnas",
        tema="Estribos del tronco de columna",
        expresion="s ≤ min(16·db_long; 48·db_estribo; menor lado de la sección)",
        expresion_tex=(
            r"s \leq \min(16\, d_{b,long};\ 48\, d_{b,estribo};\ "
            r"\text{menor lado})",
        ),
        estado=EstadoRef.CONFIRMADA,
    ),
    "empalme_tronco": Referencia(
        reglamento=REGL_201,
        articulo="art. 25.5.5.1 y 25.5.5.4 (empalme por yuxtaposición en compresión) y "
                 "25.5.2.1 (empalme por yuxtaposición en tracción, Clase B: 100% de barras empalmadas en la misma sección)",
        tema="Empalme por yuxtaposición entre la armadura de espera y la armadura longitudinal del tronco",
        expresion="Compresión: lsc = 0.07·fy·db ≥ 300 mm (fy ≤ 420), y ldc de la barra mayor si difieren; "
                  "Tracción: 1.3·ld (Clase B)",
        estado=EstadoRef.CONFIRMADA,
    ),
    "flexocompresion_tronco": Referencia(
        reglamento=REGL_201,
        articulo="art. 22.4.2 (resistencia axial y flexión, diagrama de interacción; bloque rectangular art. 22.2.2.4) "
                 "+ Bresler (1960), carga recíproca, para la interacción biaxial",
        tema="Resistencia a flexocompresión biaxial del tronco de columna",
        expresion="1/Pn ≈ 1/Pnx + 1/Pny − 1/Po (Pu ≥ 0.10·Po); interacción lineal de momentos para Pu menor",
        expresion_tex=(
            r"\dfrac{1}{P_n} \approx \dfrac{1}{P_{nx}} + \dfrac{1}{P_{ny}} - \dfrac{1}{P_o}",
        ),
        estado=EstadoRef.CONFIRMADA,
    ),
    "esbeltez_tronco": Referencia(
        reglamento=REGL_201,
        articulo="art. 6.2.5 (límite de columna corta, sin amplificación de momentos)",
        tema="Esbeltez del tronco de columna",
        expresion="k·Lu/r ≤ 22 (límite más exigente, no arriostrada/curvatura simple); r = 0.3·h",
        expresion_tex=(r"\dfrac{k \cdot L_u}{r} \leq 22",),
        estado=EstadoRef.CONFIRMADA,
    ),
    "pedestal_simple_tronco": Referencia(
        reglamento=REGL_201,
        articulo="art. 14.3.3.1 (altura/menor lado ≤ 3), 14.5.2.1, 14.5.3.1 y Tabla 14.5.4.1; φ = 0.60 art. 21.2",
        tema="Pedestal de hormigón simple (tronco sin armar)",
        expresion="Mu/φMn + Pu/φPn ≤ 1 (cara comprimida); Mu/S − Pu/Ag ≤ φ·0.42·λ·√f'c (cara traccionada); "
                  "Pn = 0.60·f'c·Ag·[1 − (lc/32h)²]",
        estado=EstadoRef.CONFIRMADA,
    ),
    "tension_controlada": Referencia(
        reglamento=REGL_201,
        articulo="Tabla 21.2.2 (εt ≥ εty + 0.003 → sección controlada por tracción, φ=0.90)",
        tema="Condición de sección controlada por tracción",
        expresion="εt ≥ fy/Es + 0.003",
        expresion_tex=(r"\varepsilon_t \geq \dfrac{f_y}{E_s} + 0.003",),
        estado=EstadoRef.CONFIRMADA,
    ),
}


def ref(clave: str) -> Referencia:
    """Devuelve una referencia del catálogo por su clave."""
    try:
        return CATALOGO[clave]
    except KeyError as exc:  # pragma: no cover - error de programación
        raise KeyError(
            f"Referencia normativa desconocida: {clave!r}. "
            f"Claves válidas: {sorted(CATALOGO)}"
        ) from exc
