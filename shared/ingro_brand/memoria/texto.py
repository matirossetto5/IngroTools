"""Memoria como texto plano (.txt)."""

from __future__ import annotations

from ingro_brand.memoria import mathmarkup as mk
from ingro_brand.memoria.modelo import MATEMATICOS, Memoria


def a_texto(memoria: Memoria) -> str:
    lineas = [f"{k}: {v}" for k, v in memoria.proyecto.encabezado()]
    if lineas:
        lineas.append("")
    for b in memoria.bloques:
        if b.tipo == "figura":
            lineas.append(f"[Figura: {b.texto}]" if b.texto else "[Figura]")
        elif b.tipo == "tabla":
            if b.texto:
                lineas.append(b.texto)
            n = max((len(f) for f in b.filas), default=0)
            anchos = [max((len(f[i]) for f in b.filas if i < len(f)), default=0) for i in range(n)]
            for f in b.filas:
                lineas.append("  ".join(c.ljust(anchos[i]) for i, c in enumerate(f)).rstrip())
        elif b.tipo == "titulo":
            cab = f"{memoria.producto.upper()} — MEMORIA DE CÁLCULO — {b.texto.strip().upper()}"
            lineas += ["═" * 70, cab, "═" * 70]
        elif b.tipo == "seccion":
            lineas += ["─" * 70, b.texto.strip(), "─" * 70]
        elif b.tipo in MATEMATICOS:
            lineas.append(mk.to_plain(b.texto))
        elif b.tipo == "sep":
            lineas.append("")
        else:
            lineas.append(b.texto)
    return "\n".join(lineas)


def exportar_texto(memoria: Memoria, ruta: str) -> str:
    with open(ruta, "w", encoding="utf-8") as fh:
        fh.write(a_texto(memoria))
    return ruta
