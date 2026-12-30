"""Modelo 3D de la fundación como datos (caras, armadura y cotas), para el visor de la versión web.

La geometría es la de `dibujo3d.py` (la misma del escritorio y del PDF): acá solo se la pasa al formato del visor
(`shared/web/camara3d.ts`). El piso del visor es z = 0, así que el modelo se sube hasta apoyar el fondo de la base ahí.
No usa matplotlib."""

from __future__ import annotations

from .dibujo3d import C_ARM, C_COL, C_TERRENO, Recolector, dibujar_base_combinada_3d, dibujar_zapata_3d, rgb

# (índices de los vértices, normal) de las seis caras de una caja.
_CARAS = [((4, 5, 6, 7), (0, 0, 1)), ((0, 3, 2, 1), (0, 0, -1)), ((0, 1, 5, 4), (0, -1, 0)),
          ((2, 3, 7, 6), (0, 1, 0)), ((3, 0, 4, 7), (-1, 0, 0)), ((1, 2, 6, 5), (1, 0, 0))]


def _caja(caja: tuple, subir: float, cuerpo: int, alfa: float) -> list[dict]:
    x0, x1, y0, y1, z0, z1, color = caja
    z0, z1 = z0 + subir, z1 + subir
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    es_tronco = color == C_COL
    titulo = "Tronco de columna" if es_tronco else "Base"
    detalle = f"{x1 - x0:.2f} × {y1 - y0:.2f} m, alto {z1 - z0:.2f} m"
    return [{"poligono": [v[i] for i in idx], "color": rgb(color), "normal": n, "titulo": titulo, "detalle": detalle,
             "cuerpo": cuerpo, "capa": int(es_tronco), "borde": True, "alfa": alfa} for idx, n in _CARAS]


def _relacion_terreno(tope: float) -> str:
    if abs(tope) < 0.005:
        return "tope del tronco a nivel del terreno"
    return f"tope del tronco {abs(tope):.2f} m {'sobre' if tope > 0 else 'bajo'} el terreno"


def escena(rz) -> dict:
    """Escena de una zapata aislada o de una base combinada ya calculada."""
    e, geo = rz.entrada, Recolector()
    base, arm = e["base"], rz.armaduras
    if "columnas" in e:
        from ..calculo.combinada import limites_tributarios
        columnas = e["columnas"]
        dibujar_base_combinada_3d(geo, base.L, base.B, base.h, base.Df, columnas,
                                  limites_tributarios=limites_tributarios(base, columnas),
                                  troncos=e.get("troncos"), arm=arm, recub=base.recubrimiento)
    else:
        col, tronco = e["columna"], e.get("tronco")
        dibujar_zapata_3d(geo, base.L, base.B, base.h, base.Df, col.bx, col.by, pos_x=col.pos_x, pos_y=col.pos_y,
                          arm=arm, recub=base.recubrimiento, tronco=tronco)
    x, y, df = base.L / 2, base.B / 2, base.Df
    m = 0.14 * max(base.L, base.B)          # separación de las cotas
    caras = [c for n, caja in enumerate(geo.cajas) for c in _caja(caja, df, n, 0.45 if arm else 1.0)]
    lineas = [{"a": (a[0], a[1], a[2] + df), "b": (b[0], b[1], b[2] + df), "color": rgb(C_ARM), "grosor": grosor}
              for puntos, grosor in geo.segmentos for a, b in zip(puntos, puntos[1:], strict=False)]
    borde = [(-x - m, -y - m, df), (x + m, -y - m, df), (x + m, y + m, df), (-x - m, y + m, df)]
    lineas += [{"a": a, "b": b, "color": rgb(C_TERRENO), "grosor": 1.2}
               for a, b in zip(borde, borde[1:] + borde[:1], strict=True)]
    cotas = [
        {"a": (-x, -y, 0), "b": (x, -y, 0), "texto": f"L = {base.L:g} m", "desplazamiento": (0, -m, 0)},
        {"a": (x, -y, 0), "b": (x, y, 0), "texto": f"B = {base.B:g} m", "desplazamiento": (m, 0, 0)},
        {"a": (x, y, 0), "b": (x, y, base.h), "texto": f"h = {base.h:g} m", "desplazamiento": (m, m, 0)},
        {"a": (-x, -y, 0), "b": (-x, -y, df), "texto": f"Df = {df:g} m", "desplazamiento": (-m, -m, 0)},
    ]
    tope = max(c[5] for c in geo.cajas)
    return {"caras": caras, "flechas": [], "cotas": cotas, "lineas": lineas, "viento": None, "leyenda": None,
            "titulo": rz.titulo, "subtitulo": f"Recuadro marrón: terreno natural · {_relacion_terreno(tope)}", "aviso": "",
            "huella": [(-x, -y, 0), (x, -y, 0), (x, y, 0), (-x, y, 0)], "vista": None}
