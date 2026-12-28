"""
Cómputo de materiales y trabajos de la fundación, a efectos de
presupuesto/pedido de materiales. Cubre, agrupado por rubro:

- **Movimiento de suelos**: excavación (con sobreancho de trabajo) y relleno
  con compactación del perímetro hasta el nivel de terreno.
- **Hormigón**: capa de limpieza (H° pobre), base y tronco de columna
  (H° estructural), con subtotal.
- **Encofrado**: superficie lateral de base y tronco.
- **Acero**: armadura de la base (inferior y superior) y de los troncos
  (longitudinal + estribos), con subtotal y cuantía de acero (kg/m³ de
  hormigón estructural).

No es una verificación estructural: usa los datos ya adoptados por el cálculo
(`ResultadoZapata.armaduras` o `ResultadoBaseCombinada.armaduras`) y los troncos
cargados. Las longitudes de barra se aproximan descontando el recubrimiento en
los extremos; los volúmenes de suelo y las superficies de encofrado se calculan
de la geometría con las hipótesis de `ParametrosComputo`. Es un cómputo de
referencia, no un plano de despiece.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from .estructural import area_barra

DENSIDAD_ACERO = 7850.0  # kg/m³

# Rótulos de rubro (orden de aparición en la planilla).
RUBRO_SUELOS = "Movimiento de suelos"
RUBRO_HORMIGON = "Hormigón"
RUBRO_ENCOFRADO = "Encofrado"
RUBRO_ACERO = "Acero"


@dataclass
class ParametrosComputo:
    """Hipótesis constructivas para el cómputo de suelos, limpieza y encofrado.

    espesor_limpieza: espesor de la capa de hormigón de limpieza (H° pobre)
        bajo la base [m].
    sobreancho_excavacion: sobreancho de excavación por cada lado, respecto
        del contorno de la base, para espacio de trabajo/encofrado [m].
    incluir_limpieza: si False, no computa capa de limpieza (la base se cuela
        directamente sobre el fondo de excavación).
    """

    espesor_limpieza: float = 0.05
    sobreancho_excavacion: float = 0.10
    incluir_limpieza: bool = True

    def __post_init__(self) -> None:
        for nombre, val in (("espesor_limpieza", self.espesor_limpieza),
                            ("sobreancho_excavacion", self.sobreancho_excavacion)):
            if val < 0:
                raise ValueError(f"{nombre} no puede ser negativo")


@dataclass
class ItemComputo:
    nombre: str
    cantidad: float
    unidad: str
    rubro: str = ""
    destacado: bool = False  # subtotales/totales/indicadores (resaltar)
    detalle: str = ""        # aclaración secundaria (fórmula/geometría)


def _peso_barras(n: int, largo_m: float, db_m: float) -> float:
    """Peso total [kg] de `n` barras de diámetro `db_m` y largo `largo_m`."""
    if n <= 0 or largo_m <= 0 or db_m <= 0:
        return 0.0
    area_m2 = area_barra(db_m) * 1e-6
    return n * largo_m * area_m2 * DENSIDAD_ACERO


def _columnas(rz) -> list[tuple]:
    """[(columna, tronco o None), …]: una en la zapata aislada, N en la base combinada."""
    e = rz.entrada
    if "columnas" in e:
        return list(zip(e["columnas"], e["troncos"]))
    return [(e["columna"], e.get("tronco"))]


def _detalle(partes: list[str]) -> str:
    """Une los detalles de varias columnas; los repetidos, como «3 × (…)»."""
    veces = Counter(partes)
    return "; ".join(f"{n} × ({p})" if n > 1 else p for p, n in veces.items())


def _items_suelos(base, columnas, p: ParametrosComputo) -> list[ItemComputo]:
    """Excavación y relleno/compactación (movimiento de suelos)."""
    e_limp = p.espesor_limpieza if p.incluir_limpieza else 0.0
    s = p.sobreancho_excavacion

    # Excavación: prisma que contiene la base más el sobreancho de trabajo en
    # planta, hasta la cota de fondo (bajo la capa de limpieza).
    prof = base.Df + e_limp
    L_exc = base.L + 2 * s
    B_exc = base.B + 2 * s
    vol_exc = L_exc * B_exc * prof

    # Volúmenes que ocupan el pozo (no se rellenan): limpieza, base y la parte
    # de cada tronco que queda por debajo del nivel de terreno.
    vol_troncos = sum(columna.area * min(tronco.altura, base.suelo_sobre_base)
                      for columna, tronco in columnas if tronco is not None)
    vol_relleno = max(vol_exc - base.area * e_limp - base.volumen - vol_troncos, 0.0)

    return [
        ItemComputo(
            "Excavación", round(vol_exc, 3), "m³", RUBRO_SUELOS,
            detalle=(f"{L_exc:.2f}×{B_exc:.2f}×{prof:.2f} m "
                     f"(sobreancho {s*100:.0f} cm/lado)")),
        ItemComputo(
            "Relleno y compactación", round(vol_relleno, 3), "m³", RUBRO_SUELOS,
            detalle="sobre la base y en su perímetro, hasta el nivel de terreno"),
    ]


def _items_hormigon(base, columnas, p: ParametrosComputo) -> list[ItemComputo]:
    """Hormigón de limpieza (pobre) y estructural (base + troncos)."""
    items: list[ItemComputo] = []
    if p.incluir_limpieza and p.espesor_limpieza > 0:
        items.append(ItemComputo(
            "Hormigón de limpieza (H° pobre)", round(base.area * p.espesor_limpieza, 3), "m³",
            RUBRO_HORMIGON,
            detalle=f"{base.L:.2f}×{base.B:.2f}×{p.espesor_limpieza:.2f} m"))
    items.append(ItemComputo(
        "Hormigón de la base", round(base.volumen, 3), "m³", RUBRO_HORMIGON,
        detalle=f"{base.L:.2f}×{base.B:.2f}×{base.h:.2f} m"))

    armados = [(c, t) for c, t in columnas if t is not None]
    vol_troncos = sum(c.area * t.altura for c, t in armados)
    if armados:
        items.append(ItemComputo(
            "Hormigón del tronco", round(vol_troncos, 3), "m³", RUBRO_HORMIGON,
            detalle=_detalle([f"{c.bx:.2f}×{c.by:.2f}×{t.altura:.2f} m" for c, t in armados])))

    items.append(ItemComputo(
        "Subtotal hormigón estructural", round(base.volumen + vol_troncos, 3), "m³",
        RUBRO_HORMIGON, destacado=True))
    return items


def _items_encofrado(base, columnas) -> list[ItemComputo]:
    """Superficie lateral de encofrado de la base y los troncos."""
    enc_base = 2 * (base.L + base.B) * base.h
    items = [ItemComputo(
        "Encofrado lateral de la base", round(enc_base, 2), "m²",
        RUBRO_ENCOFRADO,
        detalle=f"perímetro {2*(base.L+base.B):.2f} m × h {base.h:.2f} m")]
    armados = [(c, t) for c, t in columnas if t is not None]
    if armados:
        enc_troncos = sum(2 * (c.bx + c.by) * t.altura for c, t in armados)
        items.append(ItemComputo(
            "Encofrado lateral del tronco", round(enc_troncos, 2), "m²",
            RUBRO_ENCOFRADO,
            detalle=_detalle([f"perímetro {2*(c.bx+c.by):.2f} m × altura {t.altura:.2f} m"
                              for c, t in armados])))
        items.append(ItemComputo(
            "Subtotal encofrado", round(enc_base + enc_troncos, 2), "m²", RUBRO_ENCOFRADO,
            destacado=True))
    return items


def _barras_base(rz) -> list[tuple[str, int, float, float]]:
    """Armadura de la base: [(ítem, cantidad, largo [m], diámetro [m]), …]. El largo es el
    recto entre recubrimientos más las patillas de los ganchos a 90° de los dos extremos."""
    base, db, a = rz.entrada["base"], rz.entrada.get("db", 0.016), rz.armaduras
    recto_x = max(base.L - 2 * base.recubrimiento, 0.0)
    recto_y = max(base.B - 2 * base.recubrimiento, 0.0)
    ganchos = 2 * (a.get("patilla") or 0.0)
    if "columnas" in rz.entrada:
        return [
            ("Armadura base, longitudinal inferior", a["n_barras_bot"], recto_x + ganchos, db),
            ("Armadura base, longitudinal superior", a["n_barras_top"], recto_x, db),
            ("Armadura base, transversal inferior", sum(a["n_barras_y"]), recto_y + ganchos, db),
        ]
    db_top = a.get("db_top") or db
    ganchos_top = 2 * (a.get("patilla_top") or 0.0)
    return [
        ("Armadura base, dirección x", a.get("n_barras_x", 0), recto_x + ganchos, db),
        ("Armadura base, dirección y", a.get("n_barras_y", 0), recto_y + ganchos, db),
        ("Armadura superior de la base, dirección x", a.get("n_barras_x_top") or 0, recto_x + ganchos_top, db_top),
        ("Armadura superior de la base, dirección y", a.get("n_barras_y_top") or 0, recto_y + ganchos_top, db_top),
    ]


def _barras_tronco(base, columna, tronco) -> list[tuple[str, int, float, float]]:
    """Armadura de un tronco, como en `_barras_base`. Las barras longitudinales bajan hasta la
    parrilla de la base (como se dibujan) y llevan la patilla del gancho, si tienen."""
    def largo(db: float) -> float:
        return (tronco.altura + base.h - base.recubrimiento
                + (tronco.patilla_efectiva(db) if tronco.gancho_espera else 0.0))

    if tronco.n_esquina or tronco.n_cara_x or tronco.n_cara_y:
        grupos = [("Armadura long. tronco, esquina", tronco.n_esquina, tronco.diametro_esquina),
                  ("Armadura long. tronco, cara X", 2 * tronco.n_cara_x, tronco.diametro_cara_x),
                  ("Armadura long. tronco, cara Y", 2 * tronco.n_cara_y, tronco.diametro_cara_y)]
    else:
        grupos = [("Armadura long. tronco", tronco.n_barras_long, tronco.d_barras_long)]
    barras = [(nombre, n, largo(d), d) for nombre, n, d in grupos if n > 0]
    if tronco.d_estribos > 0 and tronco.n_estribos > 0:
        barras.append(("Estribos del tronco", tronco.n_estribos, 2 * (columna.bx + columna.by), tronco.d_estribos))
    return barras


def _items_acero(rz) -> list[ItemComputo]:
    """Armadura de la base y de los troncos, sumada por ítem."""
    base = rz.entrada["base"]
    barras = [b for b in _barras_base(rz) if b[1] > 0]
    for columna, tronco in _columnas(rz):
        if tronco is not None:
            barras += _barras_tronco(base, columna, tronco)
    por_item: dict[str, list[tuple[int, float, float]]] = {}
    for nombre, n, largo, d in barras:
        por_item.setdefault(nombre, []).append((n, largo, d))
    items = [ItemComputo(
        nombre, round(sum(_peso_barras(*g) for g in grupos), 1), "kg", RUBRO_ACERO,
        detalle=_detalle([f"{n} Ø{d*1000:.0f} mm, L≈{largo:.2f} m" for n, largo, d in grupos]))
        for nombre, grupos in por_item.items()]
    items.append(ItemComputo(
        "Subtotal acero", round(sum(it.cantidad for it in items), 1), "kg", RUBRO_ACERO,
        destacado=True))
    return items


def computar_materiales(rz, params: ParametrosComputo | None = None) -> list[ItemComputo]:
    """Cómputo completo de una fundación —zapata aislada o base combinada, con sus
    troncos—, agrupado por rubro: movimiento de suelos, hormigón, encofrado y acero.

    `params` define las hipótesis constructivas (espesor de limpieza,
    sobreancho de excavación); si se omite se usan los valores por defecto.
    """
    p = params or ParametrosComputo()
    base, columnas = rz.entrada["base"], _columnas(rz)
    hormigon, acero = _items_hormigon(base, columnas, p), _items_acero(rz)
    items = _items_suelos(base, columnas, p) + hormigon + _items_encofrado(base, columnas) + acero

    # Indicador de cuantía de acero por m³ de hormigón estructural (métrica
    # habitual de presupuesto/control de obra). Los subtotales van al final de su rubro.
    vol_estruct, peso_acero = hormigon[-1].cantidad, acero[-1].cantidad
    if vol_estruct > 0:
        items.append(ItemComputo(
            "Cuantía de acero", round(peso_acero / vol_estruct, 1), "kg/m³",
            RUBRO_ACERO, destacado=True,
            detalle="acero / hormigón estructural"))
    return items


def _redondeo_por_unidad(unidad: str) -> int:
    """Decimales de redondeo habituales por unidad (volúmenes con más
    precisión que superficies o pesos)."""
    return {"m³": 3, "m²": 2}.get(unidad, 1)


def computar_materiales_proyecto(
    resultados: dict, conteo: dict[str, int],
    params: ParametrosComputo | None = None,
) -> list[ItemComputo]:
    """Cómputo TOTAL de materiales y trabajos de la obra: suma el cómputo de
    cada fundación multiplicado por la cantidad de veces que aparece en el
    plano de replanteo (`conteo`, ver `Grilla.conteo`).

    - `resultados`: dict {nombre_fundacion: ResultadoZapata | ResultadoBaseCombinada}.
    - `conteo`: dict {nombre_fundacion: cantidad} (cuántas de cada una hay en
      la obra según la grilla). Las fundaciones con cantidad ≤ 0 se ignoran.

    Los ítems se agrupan por rubro/nombre (sumando cantidades) y los
    subtotales/indicadores (hormigón estructural, encofrado, acero, cuantía)
    se RECALCULAN sobre el total —no se suman los subtotales de cada
    fundación, para que el resultado sea coherente aun mezclando fundaciones
    con y sin tronco. La cuantía de acero, al ser una relación (kg/m³), se
    obtiene del total (acero / hormigón estructural), nunca sumando.
    """
    p = params or ParametrosComputo()

    # Acumula las líneas de material (no los destacados) por (rubro, nombre,
    # unidad), conservando el orden de aparición.
    acum: dict[tuple, ItemComputo] = {}
    orden: list[tuple] = []
    for nombre, rz in resultados.items():
        n = conteo.get(nombre, 0)
        if n <= 0:
            continue
        for it in computar_materiales(rz, p):
            if it.destacado:
                continue  # subtotales/indicadores: se recomputan sobre el total
            clave = (it.rubro, it.nombre, it.unidad)
            if clave not in acum:
                acum[clave] = ItemComputo(it.nombre, 0.0, it.unidad, it.rubro)
                orden.append(clave)
            acum[clave].cantidad += it.cantidad * n

    lineas = [acum[k] for k in orden]
    for it in lineas:
        it.cantidad = round(it.cantidad, _redondeo_por_unidad(it.unidad))

    def _por_rubro(rubro: str) -> list[ItemComputo]:
        return [it for it in lineas if it.rubro == rubro]

    items: list[ItemComputo] = []
    items += _por_rubro(RUBRO_SUELOS)

    horm = _por_rubro(RUBRO_HORMIGON)
    items += horm
    vol_estruct = round(sum(
        it.cantidad for it in horm
        if not it.nombre.startswith("Hormigón de limpieza")), 3)
    items.append(ItemComputo(
        "Subtotal hormigón estructural", vol_estruct, "m³",
        RUBRO_HORMIGON, destacado=True))

    enc = _por_rubro(RUBRO_ENCOFRADO)
    items += enc
    total_enc = round(sum(it.cantidad for it in enc), 2)
    items.append(ItemComputo(
        "Subtotal encofrado", total_enc, "m²", RUBRO_ENCOFRADO, destacado=True))

    acero = _por_rubro(RUBRO_ACERO)
    items += acero
    peso_acero = round(sum(it.cantidad for it in acero), 1)
    items.append(ItemComputo(
        "Subtotal acero", peso_acero, "kg", RUBRO_ACERO, destacado=True))
    if vol_estruct > 0:
        items.append(ItemComputo(
            "Cuantía de acero", round(peso_acero / vol_estruct, 1), "kg/m³",
            RUBRO_ACERO, destacado=True, detalle="acero / hormigón estructural"))

    return items
