"""
CIRSOC 303-2009, art. C.3.1.1 — Resistencia nominal a flexión de secciones
con el ala comprimida lateralmente arriostrada en forma CONTINUA
(Procedimiento I: iniciación de la fluencia en la sección efectiva).

    Mn = Se · Fy                                          (C.3.1.1-1)

En el reglamento: Fy en MPa, Se en cm³, Mn en kN·m (con factor (10)⁻³). En
este proyecto Fy está en kN/cm² (convención de `dominio.py::Acero`) y Se en
cm³ (convención de `PropiedadesBrutas`), lo que da Mn en kN·cm — se divide
por 100 para expresarlo en kN·m, la unidad que usa `viga_continua.py` /
`analisis_correa.py` para las solicitaciones (1 kN/cm² = 10 MPa, y el
factor 10 se cancela exactamente contra el (10)⁻³ del reglamento, ver
verif_corte.py para la misma verificación en el caso de corte).

Se: "módulo elástico de la sección efectiva calculado para la fibra extrema
COMPRIMIDA... con Fy" — en el Procedimiento I esa fibra es siempre la
comprimida (f=Fy ahí es la hipótesis de partida de todo el cálculo de
sección efectiva, ver `seccion_efectiva.propiedades_efectivas_flexion`), no
"la que dé menor Se" entre ambos bordes. Por eso `modulo_resistente_efectivo`
toma Sx_sup o Sx_inf según cuál lado esté comprimido, nunca el mínimo/máximo
de los dos indiscriminadamente.

φb = 0,95 para alas comprimidas rigidizadas o parcialmente rigidizadas.
Es el único caso que soporta este proyecto: `PerfilCZ` siempre tiene labio
de borde (B.4.2), por lo que el ala comprimida SIEMPRE es "rigidizada" en
el sentido del artículo. φb = 0,90 (ala no rigidizada) no aplica acá y no
se ofrece como opción para no insinuar un caso que el resto del proyecto no
calcula correctamente.

Procedimiento II (reserva de capacidad flexional inelástica) NO se
implementa: su condición (1) exige que "la barra no esté... sometida a
pandeo lateral-torsional", y este proyecto evalúa SIEMPRE el pandeo
lateral-torsional en ambos sentidos (ver ARQUITECTURA_FASE0.md) — el
Procedimiento I es el único aplicable en el alcance actual.

Este mismo art. C.3.1.1 (Mn=Se·Fy) es el que exige C.5.2 para Mny (la
resistencia nominal a flexión respecto del eje DÉBIL, "eje principal de
menor inercia" — el texto de C.5.2 dice literalmente "Mnx, Mny... de
acuerdo con el artículo C.3.1", sin distinguir eje): `Mny` acá abajo
reusa la MISMA fórmula, con `ResultadoSeccionEfectivaDebil` (ver
`seccion_efectiva_debil.py`) y `Sy_izq`/`Sy_der` en vez de `Sx_sup`/
`Sx_inf`. No se ofrece un `verificar_flexion_debil` con LTB propio: el
eje débil no tiene un artículo de pandeo lateral-torsional análogo en
CIRSOC 303 (los C.3.1.2/1.3/1.4 están redactados específicamente para el
ala comprimida del eje fuerte) — para el eje débil el proyecto solo
verifica C.3.1.1, dentro de la interacción biaxial de
`verif_interacciones.verificar_interaccion_biaxial`.
"""

from __future__ import annotations

from .dominio import PasoCalculo, PerfilCZ, ResultadoVerificacion
from .seccion_efectiva import ResultadoSeccionEfectiva
from .seccion_efectiva_debil import ResultadoSeccionEfectivaDebil

PHI_B_ALA_RIGIDIZADA = 0.95


def modulo_resistente_efectivo(resultado_efectiva: ResultadoSeccionEfectiva) -> float:
    """
    Se [cm³]: módulo resistente de la sección EFECTIVA, referido a la fibra
    extrema del lado que está comprimido en `resultado_efectiva` (el que se
    forzó a f=Fy al construir la sección efectiva).
    """
    p = resultado_efectiva.propiedades
    return p.Sx_sup if resultado_efectiva.lado_comprimido == "superior" else p.Sx_inf


def resistencia_nominal_flexion_arriostrada(
    perfil: PerfilCZ, resultado_efectiva: ResultadoSeccionEfectiva,
) -> float:
    """Mn [kN·m], art. C.3.1.1-1 (Procedimiento I)."""
    Se = modulo_resistente_efectivo(resultado_efectiva)
    Fy = perfil.acero.Fy
    return Se * Fy / 100.0


def verificar_flexion_arriostrada(
    perfil: PerfilCZ,
    resultado_efectiva: ResultadoSeccionEfectiva,
    Mu: float,
    plano: str = "MAYORADA",
    phi_b: float = PHI_B_ALA_RIGIDIZADA,
    nombre: str = "Flexión — sección lateralmente arriostrada",
) -> ResultadoVerificacion:
    """
    Verifica Mu <= φb·Mn (art. C.3.1.1). `Mu` es el momento requerido
    [kN·m] (típicamente `EnvolventeCorrea.gobernante_momento.M_max_abs`,
    ver `analisis_correa.py`) — se toma en valor absoluto: el signo de M ya
    define, aguas arriba, cuál ala está comprimida (y por lo tanto qué
    `resultado_efectiva` corresponde usar).
    """
    Mn = resistencia_nominal_flexion_arriostrada(perfil, resultado_efectiva)
    Md = phi_b * Mn
    ratio = abs(Mu) / Md if Md > 0 else float("inf")
    Se = modulo_resistente_efectivo(resultado_efectiva)
    return ResultadoVerificacion(
        nombre=nombre,
        articulo="CIRSOC 303 C.3.1.1",
        plano=plano,
        metodo="NORMATIVO",
        demanda=abs(Mu),
        capacidad=Md,
        ratio=ratio,
        verifica=ratio <= 1.0,
        notas=(f"lado comprimido: {resultado_efectiva.lado_comprimido}; "
               f"Se={Se:.3f} cm³; Mn={Mn:.3f} kN·m; phi_b={phi_b}"
               + ("" if resultado_efectiva.convergio
                  else " — ADVERTENCIA: la iteración de ancho efectivo NO convergió "
                       f"(iteraciones={resultado_efectiva.iteraciones}); resultado a revisar")),
        formula="Mu ≤ φb·Mn",
        formula_tex=r"M_u \leq \phi_b M_n",
        pasos=[
            PasoCalculo("Se", f"Módulo resistente efectivo (lado {resultado_efectiva.lado_comprimido})",
                        Se, "cm³", simbolo_tex="S_e"),
            PasoCalculo("Fy", "Tensión de fluencia del acero", perfil.acero.Fy, "kN/cm²", simbolo_tex="F_y"),
            PasoCalculo("Mn", "Resistencia nominal a flexión", Mn, "kN·m", "CIRSOC 303 C.3.1.1-1",
                        simbolo_tex="M_n"),
            PasoCalculo("phi_b", "Factor de resistencia", phi_b, "-", simbolo_tex=r"\phi_b"),
        ],
    )


def modulo_resistente_efectivo_debil(resultado_efectiva: ResultadoSeccionEfectivaDebil) -> float:
    """
    Se [cm³]: módulo resistente de la sección EFECTIVA respecto del eje
    DÉBIL, referido a la fibra extrema del lado que está comprimido en
    `resultado_efectiva` — análogo a `modulo_resistente_efectivo`, con
    `Sy_izq`/`Sy_der` en vez de `Sx_sup`/`Sx_inf` (ver
    `seccion_efectiva_debil.py`).
    """
    p = resultado_efectiva.propiedades
    return p.Sy_izq if resultado_efectiva.lado_comprimido == "izquierda" else p.Sy_der


def resistencia_nominal_flexion_debil(
    perfil: PerfilCZ, resultado_efectiva: ResultadoSeccionEfectivaDebil,
) -> float:
    """Mny [kN·m], art. C.3.1.1-1 aplicado al eje débil (ver art. C.5.2,
    que define Mny "de acuerdo con el artículo C.3.1")."""
    Se = modulo_resistente_efectivo_debil(resultado_efectiva)
    Fy = perfil.acero.Fy
    return Se * Fy / 100.0
