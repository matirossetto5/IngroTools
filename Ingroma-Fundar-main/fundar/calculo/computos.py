"""
Cómputo de materiales y trabajos de la fundación, a efectos de
presupuesto/pedido de materiales. Cubre, agrupado por rubro:

- **Movimiento de suelos**: excavación (con sobreancho de trabajo) y relleno
  con compactación del perímetro hasta el nivel de terreno.
- **Hormigón**: capa de limpieza (H° pobre), base y tronco de columna
  (H° estructural), con subtotal.
- **Encofrado**: superficie lateral de base y tronco.
- **Acero**: armadura de la base (x/y) y del tronco (longitudinal +
  estribos), con subtotal y cuantía de acero (kg/m³ de hormigón estructural).

No es una verificación estructural: usa los datos ya adoptados por el
pipeline (`ResultadoZapata.armaduras`) y, opcionalmente, el `Tronco` cargado
en `rz.entrada["tronco"]` (altura y armadura, ver `core/geometria.Tronco`).
Las longitudes de barra se aproximan descontando el recubrimiento en los
extremos; los volúmenes de suelo y las superficies de encofrado se calculan
de la geometría con las hipótesis de `ParametrosComputo`. Es un cómputo de
referencia, no un plano de despiece.
"""

from __future__ import annotations

from dataclasses import dataclass, field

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


def _items_suelos(base, columna, tronco, p: ParametrosComputo) -> list[ItemComputo]:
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
    # del tronco que queda por debajo del nivel de terreno.
    vol_limp = base.area * e_limp
    vol_base = base.volumen
    vol_tronco_ent = 0.0
    if tronco is not None:
        h_enterrado = min(tronco.altura, base.suelo_sobre_base)
        vol_tronco_ent = columna.area * h_enterrado

    vol_relleno = max(vol_exc - vol_limp - vol_base - vol_tronco_ent, 0.0)

    return [
        ItemComputo(
            "Excavación", round(vol_exc, 3), "m³", RUBRO_SUELOS,
            detalle=(f"{L_exc:.2f}×{B_exc:.2f}×{prof:.2f} m "
                     f"(sobreancho {s*100:.0f} cm/lado)")),
        ItemComputo(
            "Relleno y compactación", round(vol_relleno, 3), "m³", RUBRO_SUELOS,
            detalle="perímetro de la base hasta el nivel de terreno"),
    ]


def _items_hormigon(base, columna, tronco, p: ParametrosComputo) -> list[ItemComputo]:
    """Hormigón de limpieza (pobre) y estructural (base + tronco)."""
    items: list[ItemComputo] = []
    vol_estruct = 0.0

    if p.incluir_limpieza and p.espesor_limpieza > 0:
        vol_limp = base.area * p.espesor_limpieza
        items.append(ItemComputo(
            "Hormigón de limpieza (H° pobre)", round(vol_limp, 3), "m³",
            RUBRO_HORMIGON,
            detalle=f"{base.L:.2f}×{base.B:.2f}×{p.espesor_limpieza:.2f} m"))

    items.append(ItemComputo(
        "Hormigón de la base", round(base.volumen, 3), "m³", RUBRO_HORMIGON,
        detalle=f"{base.L:.2f}×{base.B:.2f}×{base.h:.2f} m"))
    vol_estruct += base.volumen

    if tronco is not None:
        vol_tronco = columna.area * tronco.altura
        items.append(ItemComputo(
            "Hormigón del tronco", round(vol_tronco, 3), "m³", RUBRO_HORMIGON,
            detalle=f"{columna.bx:.2f}×{columna.by:.2f}×{tronco.altura:.2f} m"))
        vol_estruct += vol_tronco

    items.append(ItemComputo(
        "Subtotal hormigón estructural", round(vol_estruct, 3), "m³",
        RUBRO_HORMIGON, destacado=True))
    return items


def _items_encofrado(base, columna, tronco) -> list[ItemComputo]:
    """Superficie lateral de encofrado de base y tronco."""
    items: list[ItemComputo] = []
    enc_base = 2 * (base.L + base.B) * base.h
    items.append(ItemComputo(
        "Encofrado lateral de la base", round(enc_base, 2), "m²",
        RUBRO_ENCOFRADO,
        detalle=f"perímetro {2*(base.L+base.B):.2f} m × h {base.h:.2f} m"))
    total = enc_base
    if tronco is not None:
        per_col = 2 * (columna.bx + columna.by)
        enc_tronco = per_col * tronco.altura
        items.append(ItemComputo(
            "Encofrado lateral del tronco", round(enc_tronco, 2), "m²",
            RUBRO_ENCOFRADO,
            detalle=f"perímetro {per_col:.2f} m × altura {tronco.altura:.2f} m"))
        total += enc_tronco
        items.append(ItemComputo(
            "Subtotal encofrado", round(total, 2), "m²", RUBRO_ENCOFRADO,
            destacado=True))
    return items


def _items_acero(base, columna, tronco, db, a) -> list[ItemComputo]:
    """Armadura de la base (x/y) y del tronco (longitudinal + estribos)."""
    items: list[ItemComputo] = []

    # Longitud recta entre extremos (descontando recubrimientos) más las dos
    # patillas de gancho a 90° (una en cada extremo) de la armadura inferior.
    patilla_inf = a.get("patilla") or 0.0
    largo_x = max(base.L - 2 * base.recubrimiento, 0.0) + 2 * patilla_inf
    largo_y = max(base.B - 2 * base.recubrimiento, 0.0) + 2 * patilla_inf
    peso_x = _peso_barras(a.get("n_barras_x", 0), largo_x, db)
    peso_y = _peso_barras(a.get("n_barras_y", 0), largo_y, db)
    items.append(ItemComputo(
        "Armadura base, dirección x", round(peso_x, 1), "kg", RUBRO_ACERO,
        detalle=(f"{a.get('n_barras_x', 0)} Ø{db*1000:.0f} mm, "
                 f"L≈{largo_x:.2f} m")))
    items.append(ItemComputo(
        "Armadura base, dirección y", round(peso_y, 1), "kg", RUBRO_ACERO,
        detalle=(f"{a.get('n_barras_y', 0)} Ø{db*1000:.0f} mm, "
                 f"L≈{largo_y:.2f} m")))

    if tronco is not None:
        def _largo_long(db_barra: float) -> float:
            """Altura del tronco + la patilla del gancho de anclaje en la base
            (si `gancho_espera`), para el largo de un hierro longitudinal."""
            return tronco.altura + (tronco.patilla_efectiva(db_barra)
                                    if tronco.gancho_espera else 0.0)

        if tronco.n_esquina or tronco.n_cara_x or tronco.n_cara_y:
            for etiqueta, n, db_g in (
                ("esquina", tronco.n_esquina, tronco.diametro_esquina),
                ("cara X", 2 * tronco.n_cara_x, tronco.diametro_cara_x),
                ("cara Y", 2 * tronco.n_cara_y, tronco.diametro_cara_y),
            ):
                if n <= 0:
                    continue
                largo = _largo_long(db_g)
                peso = _peso_barras(n, largo, db_g)
                items.append(ItemComputo(
                    f"Armadura long. tronco, {etiqueta}", round(peso, 1), "kg",
                    RUBRO_ACERO,
                    detalle=f"{n} Ø{db_g*1000:.0f} mm, L≈{largo:.2f} m"))
        else:
            largo = _largo_long(tronco.d_barras_long)
            peso_long = _peso_barras(
                tronco.n_barras_long, largo, tronco.d_barras_long)
            items.append(ItemComputo(
                "Armadura long. tronco", round(peso_long, 1), "kg", RUBRO_ACERO,
                detalle=(f"{tronco.n_barras_long} "
                         f"Ø{tronco.d_barras_long*1000:.0f} mm, L≈{largo:.2f} m")))
        if tronco.d_estribos > 0 and tronco.n_estribos > 0:
            perimetro = 2 * (columna.bx + columna.by)
            peso_estribos = _peso_barras(
                tronco.n_estribos, perimetro, tronco.d_estribos)
            items.append(ItemComputo(
                "Estribos del tronco", round(peso_estribos, 1), "kg", RUBRO_ACERO,
                detalle=(f"{tronco.n_estribos} Ø{tronco.d_estribos*1000:.0f} mm, "
                         f"perímetro≈{perimetro:.2f} m")))

    peso_total = sum(it.cantidad for it in items)
    items.append(ItemComputo(
        "Subtotal acero", round(peso_total, 1), "kg", RUBRO_ACERO,
        destacado=True))
    return items


def computar_materiales(rz, params: ParametrosComputo | None = None) -> list[ItemComputo]:
    """Cómputo completo de la fundación (base y tronco, si está cargado),
    agrupado por rubro: movimiento de suelos, hormigón, encofrado y acero.

    `params` define las hipótesis constructivas (espesor de limpieza,
    sobreancho de excavación); si se omite se usan los valores por defecto.
    """
    p = params or ParametrosComputo()
    base = rz.entrada["base"]
    columna = rz.entrada["columna"]
    db = rz.entrada.get("db", 0.016)
    tronco = rz.entrada.get("tronco")
    a = rz.armaduras

    items: list[ItemComputo] = []
    items += _items_suelos(base, columna, tronco, p)
    items_horm = _items_hormigon(base, columna, tronco, p)
    items += items_horm
    items += _items_encofrado(base, columna, tronco)
    items_ac = _items_acero(base, columna, tronco, db, a)
    items += items_ac

    # Indicador de cuantía de acero por m³ de hormigón estructural (métrica
    # habitual de presupuesto/control de obra).
    vol_estruct = next(
        (it.cantidad for it in items_horm
         if it.nombre.startswith("Subtotal")), 0.0)
    peso_acero = next(
        (it.cantidad for it in items_ac
         if it.nombre.startswith("Subtotal")), 0.0)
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

    - `resultados`: dict {nombre_fundacion: ResultadoZapata}, ya calculados.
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
