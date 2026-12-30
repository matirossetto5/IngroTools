"""La propuesta rápida para el cliente por el motor común (`shared/ingro_brand/memoria`): PDF y Word con el formato de
todas las herramientas. Dice lo mismo que la propuesta HTML (`quick_proposal.py`), con las mismas filas y notas."""

from __future__ import annotations

from collections.abc import Sequence

from engine.formatting import num
from engine.reports.quick_proposal import (
    ESTIMATE_NOTE,
    OPTION_HEADERS,
    SAVINGS_NOTE,
    QuickProposalData,
    condition_rows,
    environment_rows,
    monthly_note,
    option_rows,
    savings_rows,
    tiles,
)
from engine.reports.technical_common import PRODUCTO, DatosProyecto, Memoria


def propuesta(d: QuickProposalData, figuras: Sequence[tuple[str, object]] = ()) -> Memoria:
    """`figuras`: (título, imagen RGBA) de los gráficos de la opción elegida, ya dibujados."""
    o, c, a = d.offer, d.company, d.quote.assumptions
    contacto = " · ".join(x for x in (c.phone, c.email, c.website) if x)
    m = Memoria(
        f"Sistema solar de {num(o.array_kwp, 2)} kWp", f"Opción {o.name.lower()} · {o.n_panels} paneles", PRODUCTO,
        clase="Propuesta de energía solar",
        proyecto=DatosProyecto(obra=d.site_name, comitente=d.client_name, calculista=c.professional, fecha=d.issue_date),
        datos=[(k, v) for k, v in (("Propuesta N.º", d.number), ("Válida hasta", f"{d.valid_until:%d/%m/%Y}"),
                                   ("Empresa", c.name), ("Contacto", contacto)) if v],
        resultados=[*zip(("Potencia instalada", "Energía generada por año", "Parte del consumo que cubre", "Recupero de la inversión"),
                         (v for v, _ in tiles(d)), strict=True), ("Inversión estimada", f"US$ {num(o.capex_usd)}")],
        aviso="Estimación preliminar. El diseño y el precio finales se confirman\ndespués de una visita técnica al lugar.",
        alcance=[("Estimación preliminar", [ESTIMATE_NOTE]), *([("A tener en cuenta", list(d.quote.warnings))] if d.quote.warnings else [])],
    )

    def tabla(encabezado: tuple[str, ...], filas, estilos=None) -> None:
        m.agregar("tabla", filas=[list(encabezado), *map(list, filas)], estilos=["", *(estilos or [""] * len(filas))])

    m.agregar("titulo", "Propuesta")
    m.agregar("seccion", "1. Inversión y ahorro")
    tabla(("Concepto", "Valor"), [("Inversión estimada", f"US$ {num(o.capex_usd)} (≈ $ {num(o.capex_ars)})"), *savings_rows(d)])
    m.agregar("texto", f"Instalación llave en mano, estimada al dólar de $ {num(a.usd_rate)} del {d.issue_date:%d/%m/%Y}. "
                       "El precio final se confirma tras la visita técnica.")
    m.agregar("texto", SAVINGS_NOTE)
    m.agregar("seccion", "2. Comparación de opciones")
    opciones = option_rows(d)
    tabla(OPTION_HEADERS, [f for _, f in opciones], ["destacado" if elegida else "" for elegida, _ in opciones])
    if figuras:
        m.agregar("seccion", "3. Mes a mes y recupero")
        for titulo, imagen in figuras:
            m.agregar("figura", titulo, imagen)
        m.agregar("texto", monthly_note(d.quote))
    n = 4 if figuras else 3
    m.agregar("seccion", f"{n}. Impacto ambiental")
    tabla(("Concepto", "Valor"), environment_rows(d))
    m.agregar("seccion", f"{n + 1}. Condiciones comerciales")
    tabla(("Condición", "Detalle"), condition_rows(d.terms))
    for titulo, items in (("Incluye", d.terms.includes), ("No incluye", d.terms.excludes)):
        items = [x for x in items if x.strip()]
        if items:
            m.agregar("sub", titulo)
            m.agregar("texto", "\n".join(f"• {x}" for x in items))
    return m
