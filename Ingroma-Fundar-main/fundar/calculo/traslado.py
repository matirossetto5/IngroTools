"""
Paso previo §4 — traslado de esfuerzos al plano de fundación.

Suma al axial el peso propio de la base y el relleno de suelo sobre ella, y
calcula las excentricidades de la resultante según la convención de signos
fijada en `convencion.py`.

Referencia de método: Bowles, *Foundation Analysis and Design* (equilibrio de
la base); la convención de signos está documentada en `convencion.py`.
"""

from __future__ import annotations

from dataclasses import replace

from ..core.geometria import Base, Columna, Tronco
from ..core.materiales import Hormigon
from ..core.solicitaciones import Combinacion, EsfuerzosFundacion
from ..core.suelo import Suelo


def peso_propio_base(base: Base, hormigon: Hormigon) -> float:
    """Peso propio del hormigón de la base [kN]."""
    return base.volumen * hormigon.peso_especifico


def peso_tronco(tronco: Tronco | None, columna: Columna, hormigon: Hormigon) -> float:
    """Peso propio del hormigón del tronco de columna sobre la base [kN]
    (0.0 si no se cargó `Tronco`). Se asume el mismo hormigón que la base."""
    if tronco is None:
        return 0.0
    return columna.area * tronco.altura * hormigon.peso_especifico


def referir_a_la_base(
    combo: Combinacion, tronco: Tronco | None, columna: Columna, hormigon: Hormigon,
) -> Combinacion:
    """Lleva las solicitaciones del arranque de la estructura (cabeza del tronco)
    a la cara superior de la base (pie del tronco).

    El corte recorre la altura del tronco, así que suma momento; el peso propio
    del tronco suma axial (con el factor de la carga permanente si la combinación
    es última). Sin tronco, las cargas ya actúan sobre la base.
    """
    if tronco is None or tronco.altura <= 0.0:
        return combo
    factor = combo.factor_D if combo.es_ultima else 1.0
    W_tronco = peso_tronco(tronco, columna, hormigon)
    return replace(
        combo,
        N=combo.N + factor * W_tronco,
        N_permanente=None if combo.N_permanente is None else combo.N_permanente + W_tronco,
        Mx=combo.Mx + combo.Vy * tronco.altura,
        My=combo.My + combo.Vx * tronco.altura,
    )


def pasos_pie_de_tronco(
    combo: Combinacion, al_pie: Combinacion, tronco: Tronco | None,
) -> list[str]:
    """Desarrollo de `referir_a_la_base` (vacío si no hay tronco)."""
    if al_pie is combo or tronco is None:
        return []
    ht = tronco.altura
    factor = f"{combo.factor_D:g}·" if combo.es_ultima else ""
    return [
        "Solicitaciones en la cara superior de la base (pie del tronco): las cargas actúan en la "
        f"cabeza del tronco, a h_t = {ht:g} m sobre la base, y el corte suma momento en esa altura.",
        f"    N = {combo.N:.1f} + {factor}W_tronco = {combo.N:.1f} + {al_pie.N - combo.N:.1f} = {al_pie.N:.1f} kN",
        f"    My = My + Vx·h_t = {combo.My:.1f} + {combo.Vx:.1f}·{ht:g} = {al_pie.My:.1f} kN·m",
        f"    Mx = Mx + Vy·h_t = {combo.Mx:.1f} + {combo.Vy:.1f}·{ht:g} = {al_pie.Mx:.1f} kN·m",
    ]


def peso_relleno(base: Base, columna: Columna, suelo: Suelo) -> float:
    """Peso del suelo de relleno apoyado sobre la base [kN].

    Se descuenta la huella de la columna (por donde no hay relleno).
    """
    area_relleno = max(base.area - columna.area, 0.0)
    return area_relleno * base.suelo_sobre_base * suelo.peso_especifico


def trasladar(
    combo: Combinacion,
    base: Base,
    columna: Columna,
    suelo: Suelo,
    hormigon: Hormigon,
) -> EsfuerzosFundacion:
    """Traslada N, Vx, Vy, Mx, My al plano de fundación (§4).

    `combo` se toma en la cara superior de la base: si hay tronco, pasarla antes
    por `referir_a_la_base`. El brazo del corte es el canto h de la base.

    Devuelve EsfuerzosFundacion con N_total, e_x, e_y, excentricidad respecto
    del CENTRO DE LA BASE (convención §7):
        e_x = (My + Vx*h + N*pos_x) / N_total
        e_y = (Mx + Vy*h + N*pos_y) / N_total

    El término N*pos_x/pos_y suma el momento que introduce el eje de la
    columna al no coincidir con el centro de la base (columna excéntrica,
    `columna.pos_x`/`pos_y`); es 0 para columna centrada (caso general
    anterior).
    """
    h = base.h
    W_base = peso_propio_base(base, hormigon)
    W_suelo = peso_relleno(base, columna, suelo)
    N_total = combo.N + W_base + W_suelo

    if N_total <= 0:
        raise ValueError(
            f"N_total <= 0 en combinación {combo.nombre!r}: no hay compresión "
            "neta sobre el suelo (¿tracción/levantamiento?). Caso a tratar aparte."
        )

    e_x = (combo.My + combo.Vx * h + combo.N * columna.pos_x) / N_total
    e_y = (combo.Mx + combo.Vy * h + combo.N * columna.pos_y) / N_total

    return EsfuerzosFundacion(
        N_total=N_total,
        e_x=e_x,
        e_y=e_y,
        Vx=combo.Vx,
        Vy=combo.Vy,
        origen=combo.nombre,
    )


def pasos_traslado(
    combo: Combinacion,
    base: Base,
    columna: Columna,
    suelo: Suelo,
    hormigon: Hormigon,
    esf: EsfuerzosFundacion,
) -> list[str]:
    """Desarrollo paso a paso del traslado de esfuerzos §4 (para la memoria).

    Mismos números que `trasladar` (recibe el `esf` ya calculado y reconstruye
    los términos intermedios para mostrarlos).
    """
    h = base.h
    W_base = peso_propio_base(base, hormigon)
    W_suelo = peso_relleno(base, columna, suelo)
    pasos = [
        "— Paso previo §4: traslado de esfuerzos al plano de fundación —",
        f"Esfuerzos de la combinación en la cara superior de la base: "
        f"N = {combo.N:.1f} kN, Vx = {combo.Vx:.1f} kN, Vy = {combo.Vy:.1f} kN, "
        f"Mx = {combo.Mx:.1f} kN·m, My = {combo.My:.1f} kN·m.",
        f"Peso propio de la base: W_base = L·B·h·γ_hormigón = "
        f"{base.L:g}·{base.B:g}·{base.h:g}·{hormigon.peso_especifico:g} "
        f"= {W_base:.1f} kN.",
        f"Peso del relleno sobre la base (descontando la huella de columna): "
        f"W_relleno = (A_base − A_col)·(Df − h)·γ_suelo = "
        f"({base.area:.3f} − {columna.area:.3f})·{base.suelo_sobre_base:g}·"
        f"{suelo.peso_especifico:g} = {W_suelo:.1f} kN.",
        f"Axial total sobre el suelo: N_total = N + W_base + W_relleno = "
        f"{combo.N:.1f} + {W_base:.1f} + {W_suelo:.1f} = {esf.N_total:.1f} kN.",
        "Excentricidades de la resultante respecto del CENTRO de la base, "
        "trasladando momentos y cortes el canto h hasta el plano de apoyo"
        + (" (el término N·pos suma el momento por la columna excéntrica)"
           if columna.excentrica else "") + ":",
        f"    e_x = (My + Vx·h + N·x_col)/N_total = ({combo.My:.1f} + "
        f"{combo.Vx:.1f}·{h:g} + {combo.N:.1f}·{columna.pos_x:g})/{esf.N_total:.1f} "
        f"= {esf.e_x:.4f} m",
        f"    e_y = (Mx + Vy·h + N·y_col)/N_total = ({combo.Mx:.1f} + "
        f"{combo.Vy:.1f}·{h:g} + {combo.N:.1f}·{columna.pos_y:g})/{esf.N_total:.1f} "
        f"= {esf.e_y:.4f} m",
    ]
    return pasos
