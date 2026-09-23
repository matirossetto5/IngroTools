"""
Paso previo §4 — traslado de esfuerzos al plano de fundación.

Suma al axial el peso propio de la base y el relleno de suelo sobre ella, y
calcula las excentricidades de la resultante según la convención de signos
fijada en `convencion.py`.

Referencia de método: Bowles, *Foundation Analysis and Design* (equilibrio de
la base); la convención de signos está documentada en `convencion.py`.
"""

from __future__ import annotations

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
    altura_esfuerzos: float | None = None,
) -> EsfuerzosFundacion:
    """Traslada N, Vx, Vy, Mx, My al plano de fundación (§4).

    altura_esfuerzos: altura h desde el plano donde se midieron los esfuerzos
        hasta el plano de fundación. Por defecto = canto de la base (esfuerzos
        medidos en el arranque de columna, arriba de la base). Pasar 0 si los
        esfuerzos ya vienen referidos al plano de fundación.

    Devuelve EsfuerzosFundacion con N_total, e_x, e_y, excentricidad respecto
    del CENTRO DE LA BASE (convención §7):
        e_x = (My + Vx*h + N*pos_x) / N_total
        e_y = (Mx + Vy*h + N*pos_y) / N_total

    El término N*pos_x/pos_y suma el momento que introduce el eje de la
    columna al no coincidir con el centro de la base (columna excéntrica,
    `columna.pos_x`/`pos_y`); es 0 para columna centrada (caso general
    anterior).
    """
    h = base.h if altura_esfuerzos is None else altura_esfuerzos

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
        f"Esfuerzos de la combinación (en el arranque de columna): "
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
