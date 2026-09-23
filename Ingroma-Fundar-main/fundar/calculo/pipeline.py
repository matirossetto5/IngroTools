"""
Pipeline de cálculo de zapata aislada — orquestador.

Enruta cada combinación según su tipo (PRINCIPIO RECTOR §3):
  - SERVICIO  -> Bloque A (geotécnicas)   [presiones sin mayorar]
  - ÚLTIMA    -> Bloque B (estructurales)  [cargas mayoradas]

sobre TODAS las combinaciones, y reporta el conjunto de verificaciones, las
armaduras adoptadas y la verificación gobernante (mayor aprovechamiento).

Cada verificación conserva su objeto `Verificacion` con la referencia normativa,
de modo que la memoria de cálculo (`reporte/memoria.py`) se arma automáticamente.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
import math

from ..core.geometria import Base, Columna, Tronco, validar_columna_en_base
from ..core.materiales import Hormigon, Acero
from ..core.parametros import FactoresProyecto
from ..core.resultado import Verificacion, Estado
from ..core.solicitaciones import Combinacion
from ..core.suelo import Suelo
from .traslado import trasladar, peso_propio_base, peso_relleno, pasos_traslado
from .presiones import distribucion_presiones, pasos_presiones
from . import geotecnia as geo
from . import estructural as est


@dataclass
class ResultadoZapata:
    """Resultado completo del cálculo de una zapata aislada."""

    titulo: str
    entrada: dict = field(default_factory=dict)
    verif_servicio: list[Verificacion] = field(default_factory=list)
    verif_ultima: list[Verificacion] = field(default_factory=list)
    armaduras: dict = field(default_factory=dict)   # As_x, As_y, espera [mm²]
    franja: est.DistribucionFranja | None = None    # reparto franja central (13.3.3.3)
    combinaciones: list[Combinacion] = field(default_factory=list)

    @property
    def verificaciones(self) -> list[Verificacion]:
        return self.verif_servicio + self.verif_ultima

    @property
    def verifica(self) -> bool:
        return all(v.estado is Estado.VERIFICA for v in self.verificaciones)

    @property
    def gobernante(self) -> Verificacion | None:
        """Verificación con mayor aprovechamiento (excluye ratios infinitos)."""
        finitas = [v for v in self.verificaciones if math.isfinite(v.aprovechamiento)]
        return max(finitas, key=lambda v: v.aprovechamiento) if finitas else None


def _tag(combo: Combinacion, v: Verificacion) -> Verificacion:
    """Etiqueta la verificación con la combinación que la origina (sin alterar
    el nombre del chequeo, para poder agrupar por tipo de verificación)."""
    return dataclasses.replace(v, combinacion=combo.nombre)


_ADVERTENCIA_ARMADURA_SUPERIOR = (
    "Advertencia (buena práctica): con la resultante fuera del núcleo central "
    "(despegue) o sin verificar el vuelco, conviene revisar si corresponde "
    "disponer una armadura superior de repartición/control de fisuración "
    "dada la gran excentricidad — aunque el mecanismo de flexión de una base "
    "de una sola columna bajo presión de contacto no la exige por sí solo "
    "(el único caso que sí la exige estrictamente es el de levantamiento neto, "
    "B.9, ya armado en ese caso con `dimensionar_armadura_superior_levantamiento`)."
)


def _con_advertencia_armadura_superior(v: Verificacion) -> Verificacion:
    return dataclasses.replace(v, pasos=v.pasos + [_ADVERTENCIA_ARMADURA_SUPERIOR])


def calcular_zapata(
    base: Base,
    columna: Columna,
    suelo: Suelo,
    hormigon: Hormigon,
    acero: Acero,
    combos: list[Combinacion],
    *,
    db: float = 0.016,
    db_espera: float | None = None,
    db_top: float | None = None,
    d_agg: float = 0.020,
    factores: FactoresProyecto | None = None,
    tipo_columna: str = "interior",
    superficie_junta: str = "no_rugoso",
    confinamiento_anclaje: bool = True,
    confinamiento_dowels: bool = False,
    con_capa_limpieza: bool = True,
    tronco: Tronco | None = None,
    verificar_tronco: bool = True,
    patilla_inferior: float | None = None,
    patilla_superior: float | None = None,
    incluir_armadura_superior: bool = True,
) -> ResultadoZapata:
    """Calcula y verifica una zapata aislada para un juego de combinaciones.

    db: diámetro de barra de flexión, supuesto para la altura útil, el
        anclaje en tracción y la separación [m].
    db_espera: diámetro de la armadura de espera (dowels); por defecto = db.
    db_top: diámetro de la armadura superior (levantamiento, B.9), si
        corresponde adoptarla; por defecto = db.
    d_agg: tamaño máximo nominal del agregado grueso [m] (para separación
        mínima, art. 25.2.1); 20 mm por defecto — confirmar contra la
        granulometría real del hormigón del proyecto.
    factores: FactoresProyecto (FS geotécnicos). Por defecto los reglamentarios.
    tipo_columna: interior / borde / esquina (para αs de punzonado).
    superficie_junta: para el coeficiente μ de corte por fricción.
    tronco: datos del tronco de columna sobre la base (altura y armadura).
        Si se pasa, corre además el Bloque C (cálculo estructural del propio
        tronco: cuantía/pedestal simple, cantidad de barras, separación,
        estribos, empalme espera-tronco, flexocompresión biaxial y
        esbeltez — ver `calculo.estructural`, sección "Bloque C").
    verificar_tronco: si es False, NO se corre ninguna verificación del
        Bloque C aunque se haya pasado `tronco`; el tronco sigue existiendo
        a todos los demás efectos (aporta su peso propio estabilizante al
        vuelco y al levantamiento B.9, y se dibuja/computa en la memoria).
        Es una decisión del usuario: "cargar el tronco pero no verificarlo".
        Por defecto True (se verifica).
    patilla_inferior: longitud de patilla (tramo recto del gancho a 90°) de
        la armadura inferior de flexión de la base [m]. Por defecto (None)
        se adopta la mínima reglamentaria 12·db (art. 25.3.1).
    patilla_superior: longitud de patilla de la armadura superior de la base
        (levantamiento, B.9) [m]. Por defecto (None) las barras superiores
        se representan rectas (sin gancho); si se carga, se dibujan con
        gancho a 90° de esa altura.
    incluir_armadura_superior: si es False, no se adopta (ni se dibuja) la
        armadura superior de la base aunque el levantamiento neto (B.9) la
        requiera; el chequeo de flexión invertida sigue corriendo e
        informando si hiciera falta, es una decisión de detallado, no de
        verificación.
    """
    validar_columna_en_base(base, columna)
    db_espera = db_espera if db_espera is not None else db
    db_top = db_top if db_top is not None else db
    factores = factores or FactoresProyecto()
    rz = ResultadoZapata(
        titulo=f"Zapata aislada {base.L:g}×{base.B:g}×{base.h:g} m",
        entrada={
            "base": base, "columna": columna, "suelo": suelo,
            "hormigon": hormigon, "acero": acero, "db": db,
            "factores": factores, "tipo_columna": tipo_columna,
            "superficie_junta": superficie_junta,
            "n_combos": len(combos), "tronco": tronco,
            "verificar_tronco": verificar_tronco,
        },
    )

    # Altura útil de cada capa (art. 13.3.1.2).
    d_x = est.altura_util(base, db, capa_inferior=True)   # barras dir. x (capa inferior)
    d_y = est.altura_util(base, db, capa_inferior=False)  # barras dir. y (capa superior)

    # B.1 Recubrimiento mínimo (no depende de la combinación; se agrega una sola vez
    # si hay al menos una combinación última, ya que es un chequeo estructural).
    if any(c.es_ultima for c in combos):
        rz.verif_ultima.append(est.verif_recubrimiento_minimo(
            base, db, con_capa_limpieza=con_capa_limpieza))

    # Armadura mínima de espera (no depende de la combinación).
    As_espera = est.armadura_espera_minima(columna)

    # --- Bloque C: cálculo estructural del tronco de columna -------------
    # Chequeos que no dependen de la combinación (geometría/armadura del
    # tronco), corridos una sola vez si hay al menos una combinación ÚLTIMA.
    if tronco is not None and verificar_tronco and any(c.es_ultima for c in combos):
        rz.verif_ultima.append(est.verif_recubrimiento_tronco(tronco))
        if tronco.n_barras_long > 0:
            rz.verif_ultima.append(est.verif_cuantia_minima_tronco(tronco, columna))
            rz.verif_ultima.append(est.verif_cuantia_maxima_tronco(tronco, columna))
            rz.verif_ultima.append(est.verif_n_barras_tronco(tronco))
            rz.verif_ultima.append(est.verif_separacion_barras_tronco(tronco, columna, d_agg))
            rz.verif_ultima.append(est.verif_estribos_tronco(tronco, columna))
            rz.verif_ultima.append(est.verif_empalme_compresion_tronco(tronco, db_espera, hormigon, acero))
            if any(est.es_traccion(c) for c in combos if c.es_ultima):
                rz.verif_ultima.append(est.verif_empalme_traccion_tronco(tronco, db_espera, hormigon, acero))
        else:
            rz.verif_ultima.append(est.verif_esbeltez_pedestal_simple(tronco, columna))
        rz.verif_ultima.append(est.verif_esbeltez_tronco(columna, tronco))

    As_x_max = 0.0
    As_y_max = 0.0
    As_x_top_max = 0.0    # armadura superior (levantamiento, B.9), dir. x
    As_y_top_max = 0.0    # armadura superior (levantamiento, B.9), dir. y

    for combo in combos:
        if combo.es_servicio:
            # --- Bloque A (geotécnicas, presiones de servicio) ---------------
            N_total_serv = (
                combo.N + peso_propio_base(base, hormigon) + peso_relleno(base, columna, suelo)
            )
            if N_total_serv > 0:
                esf = trasladar(combo, base, columna, suelo, hormigon)
                pres = distribucion_presiones(esf, base)
                # El desarrollo del paso previo §4 (traslado) y de A.1
                # (presiones) se muestra junto con A.2, que es donde se usan.
                v_cap = geo.verif_capacidad_portante(esf, base, suelo, pres, factores)
                pasos_previos = (
                    pasos_traslado(combo, base, columna, suelo, hormigon, esf)
                    + pasos_presiones(esf, base, pres)
                )
                v_cap = dataclasses.replace(v_cap, pasos=pasos_previos + v_cap.pasos)
                rz.verif_servicio.append(_tag(combo, v_cap))
                v_vuelco = geo.verif_vuelco(esf, base, factores)
                if v_vuelco.estado is Estado.NO_VERIFICA:
                    v_vuelco = _con_advertencia_armadura_superior(v_vuelco)
                rz.verif_servicio.append(_tag(combo, v_vuelco))
                rz.verif_servicio.append(_tag(combo, geo.verif_deslizamiento(
                    esf, base, suelo, pres, factores)))
                v_despegue = geo.verif_despegue(esf, base)
                if v_despegue.estado is Estado.NO_VERIFICA:
                    v_despegue = _con_advertencia_armadura_superior(v_despegue)
                rz.verif_servicio.append(_tag(combo, v_despegue))
                v_asent = geo.verif_asentamiento_total(esf, base, suelo, factores)
                if v_asent is not None:
                    rz.verif_servicio.append(_tag(combo, v_asent))
            else:
                # N_total <= 0: tracción/levantamiento neto, no hay compresión
                # sobre el suelo. No aplican los chequeos por presión de contacto
                # (A.1-A.5, parten de la reacción del suelo); se verifica en cambio
                # el equilibrio al levantamiento con las cargas de servicio (sin
                # mayorar), misma lógica de FS que B.9 (`est.verif_levantamiento`).
                rz.verif_servicio.append(_tag(combo, est.verif_levantamiento(
                    combo, base, columna, suelo, hormigon, factores, tronco=tronco)))

        elif combo.es_ultima:
            # --- Bloque B (estructurales, cargas mayoradas) ------------------
            # B.1 Altura útil mínima
            rz.verif_ultima.append(_tag(combo, est.verif_altura_util_min(d_x, base, db)))

            Vu_h = (combo.Vx ** 2 + combo.Vy ** 2) ** 0.5

            # Bloque C — flexocompresión/compresión del tronco (por combinación).
            if tronco is not None and verificar_tronco:
                if tronco.n_barras_long > 0:
                    rz.verif_ultima.append(_tag(combo, est.verif_flexocompresion_tronco(
                        combo, columna, tronco, hormigon, acero)))
                else:
                    rz.verif_ultima.append(_tag(combo, est.verif_compresion_pedestal_simple(
                        combo, tronco, columna, hormigon)))

            if not est.es_traccion(combo):
                # Nu > 0: hay reacción de suelo. Los chequeos por presión de
                # contacto (B.2/B.3/B.4) solo aplican si la resultante mayorada
                # cae dentro de la planta de la base; si no, la base vuelca bajo
                # esta combinación y no existe presión de contacto que integrar
                # (misma lógica de ruteo que el caso Nu ≤ 0 -> B.9).
                if est.resultante_dentro_de_base(combo, base, columna):
                    # B.2 Corte en una dirección (x e y)
                    Vu_x = est.corte_una_direccion_Vu(combo, base, columna, d_x, "x")
                    Vu_y = est.corte_una_direccion_Vu(combo, base, columna, d_y, "y")
                    rz.verif_ultima.append(_tag(combo, est.verif_corte_una_direccion(
                        Vu_x, base.B, d_x, hormigon)))
                    rz.verif_ultima.append(_tag(combo, est.verif_corte_una_direccion(
                        Vu_y, base.L, d_y, hormigon)))

                    # B.4/B.5 Flexión (x e y)
                    Mu_x = est.momento_mayorado(combo, base, columna, "x")
                    Mu_y = est.momento_mayorado(combo, base, columna, "y")
                    rf_x = est.dimensionar_flexion(Mu_x, base.B, d_x, base, hormigon, acero)
                    rf_y = est.dimensionar_flexion(Mu_y, base.L, d_y, base, hormigon, acero)
                    rz.verif_ultima.append(_tag(combo, rf_x.verificacion))
                    rz.verif_ultima.append(_tag(combo, rf_y.verificacion))
                    As_x_max = max(As_x_max, rf_x.As_adoptada)
                    As_y_max = max(As_y_max, rf_y.As_adoptada)

                    # B.3 Punzonado biaxial
                    rz.verif_ultima.append(_tag(combo, est.verif_punzonado_biaxial(
                        combo, base, columna, d_x, d_y, hormigon, tipo_columna)))
                else:
                    # Resultante de columna fuera de la base: se evalúa el vuelco
                    # como equilibrio de cuerpo rígido incluyendo el peso propio
                    # estabilizante (base + relleno + tronco). Si la resultante
                    # total igual cae fuera, no hay campo de presión de contacto
                    # que integrar y las verificaciones B.2/B.3/B.4 no aplican
                    # (evita el aprovechamiento espurio de millones de % que daba
                    # antes); si el peso propio la reingresa, B.0 verifica.
                    rz.verif_ultima.append(_tag(combo, est.verif_estabilidad_vuelco(
                        combo, base, columna, suelo, hormigon, tronco=tronco)))

                # B.7 Transferencia columna-base (Nu > 0; no depende de la presión
                # de contacto, así que aplica también en el caso de vuelco).
                rz.verif_ultima.append(_tag(combo, est.verif_aplastamiento(
                    combo.N, columna, base, hormigon)))
                rz.verif_ultima.append(_tag(combo, est.verif_corte_friccion(
                    Vu_h, As_espera, combo.N, columna, hormigon, acero,
                    superficie=superficie_junta, compresion_permanente=True)))
                ldc, pasos_ldc = est.ldc_compresion_con_pasos(
                    db_espera, hormigon, acero, confinada=confinamiento_dowels)
                rz.verif_ultima.append(_tag(combo, est.verif_anclaje_compresion(
                    ldc, base, pasos_ldc)))
            else:
                # B.9 Nu ≤ 0: tracción neta, no hay reacción de suelo que equilibrar.
                # No aplican B.2/B.3/B.4/aplastamiento (parten de presión de contacto).
                rz.verif_ultima.append(_tag(combo, est.verif_levantamiento(
                    combo, base, columna, suelo, hormigon, factores, tronco=tronco)))
                rz.verif_ultima.append(_tag(combo, est.verif_corte_friccion(
                    Vu_h, As_espera, combo.N, columna, hormigon, acero,
                    superficie=superficie_junta, compresion_permanente=False)))
                ld_espera, pasos_ld_esp = est.ld_traccion_con_pasos(
                    db_espera, hormigon, acero, confinamiento_favorable=confinamiento_dowels)
                rz.verif_ultima.append(_tag(combo, est.verif_anclaje_traccion_espera(
                    ld_espera, base, pasos_ld_esp,
                    db=db_espera, horm=hormigon, acero=acero,
                    con_gancho=bool(tronco and tronco.gancho_espera),
                    confinamiento_favorable=confinamiento_dowels)))

                # B.9 Flexión invertida — armadura superior (x e y).
                rf_top_x = est.dimensionar_armadura_superior_levantamiento(
                    base, columna, "x", hormigon, acero, suelo, d_x)
                rf_top_y = est.dimensionar_armadura_superior_levantamiento(
                    base, columna, "y", hormigon, acero, suelo, d_y)
                rz.verif_ultima.append(_tag(combo, rf_top_x.verificacion))
                rz.verif_ultima.append(_tag(combo, rf_top_y.verificacion))
                As_x_top_max = max(As_x_top_max, rf_top_x.As_adoptada)
                As_y_top_max = max(As_y_top_max, rf_top_y.As_adoptada)

            # B.6 Anclaje de flexión (x e y) — no depende de la presión de contacto.
            ld, pasos_ld = est.ld_traccion_con_pasos(
                db, hormigon, acero, confinamiento_favorable=confinamiento_anclaje)
            rz.verif_ultima.append(_tag(combo, est.verif_anclaje(
                ld, base, columna, "x", pasos_ld, db=db, horm=hormigon, acero=acero)))
            rz.verif_ultima.append(_tag(combo, est.verif_anclaje(
                ld, base, columna, "y", pasos_ld, db=db, horm=hormigon, acero=acero)))

    # B.8 Separación de armadura (con la As finalmente adoptada en cada dirección).
    n_x, s_x = est.separacion_barras(As_x_max, base.B, db, base.recubrimiento)
    n_y, s_y = est.separacion_barras(As_y_max, base.L, db, base.recubrimiento)
    anchos = {"x": base.B, "y": base.L}
    As_dir = {"x": As_x_max, "y": As_y_max}
    for direccion, (n, s) in {"x": (n_x, s_x), "y": (n_y, s_y)}.items():
        ancho = anchos[direccion]
        paso_adopcion = (
            f"Adopción de barras (dir. {direccion}): As = {As_dir[direccion]:.0f} mm², "
            f"barra Ø{db*1000:.0f} (Ab = {est.area_barra(db):.0f} mm²) → "
            f"n = As/Ab redondeado hacia arriba = {n} barras; separación entre ejes s = "
            f"[ancho − 2·(recub + db/2)]/(n − 1) = [{ancho*1000:.0f} − "
            f"2·({base.recubrimiento*1000:.0f} + {db*1000:.0f}/2)]/{n - 1} "
            f"= {s*1000:.0f} mm."
        )
        v_max = est.verif_separacion_maxima(s, base, seccion_critica=True)
        v_min = est.verif_separacion_minima(s, db, d_agg)
        v_max = dataclasses.replace(v_max, nombre=f"{v_max.nombre} (dir. {direccion})",
                                    pasos=[paso_adopcion] + v_max.pasos)
        v_min = dataclasses.replace(v_min, nombre=f"{v_min.nombre} (dir. {direccion})",
                                    pasos=[paso_adopcion] + v_min.pasos)
        rz.verif_ultima.append(v_max)
        rz.verif_ultima.append(v_min)

    # B.8 (cont.) — Separación de la armadura superior (levantamiento, B.9),
    # solo si hubo alguna combinación de tracción neta.
    n_x_top = s_x_top = n_y_top = s_y_top = None
    anchos_top = {"x": base.B, "y": base.L}
    if incluir_armadura_superior:
        As_dir_top = {"x": As_x_top_max, "y": As_y_top_max}
    else:
        As_dir_top = {"x": 0.0, "y": 0.0}
    for direccion, As_top in As_dir_top.items():
        if As_top <= 0.0:
            continue
        ancho = anchos_top[direccion]
        n, s = est.separacion_barras(As_top, ancho, db_top, base.recubrimiento)
        if direccion == "x":
            n_x_top, s_x_top = n, s
        else:
            n_y_top, s_y_top = n, s
        paso_adopcion = (
            f"Adopción de barras, armadura superior (dir. {direccion}): "
            f"As = {As_top:.0f} mm², barra Ø{db_top*1000:.0f} "
            f"(Ab = {est.area_barra(db_top):.0f} mm²) → n = As/Ab redondeado hacia "
            f"arriba = {n} barras; separación entre ejes s = [ancho − "
            f"2·(recub + db/2)]/(n − 1) = [{ancho*1000:.0f} − "
            f"2·({base.recubrimiento*1000:.0f} + {db_top*1000:.0f}/2)]/{n - 1} "
            f"= {s*1000:.0f} mm."
        )
        v_max = est.verif_separacion_maxima(s, base, seccion_critica=True)
        v_min = est.verif_separacion_minima(s, db_top, d_agg)
        rz.verif_ultima.append(dataclasses.replace(
            v_max, nombre=f"{v_max.nombre} (superior, dir. {direccion})",
            pasos=[paso_adopcion] + v_max.pasos))
        rz.verif_ultima.append(dataclasses.replace(
            v_min, nombre=f"{v_min.nombre} (superior, dir. {direccion})",
            pasos=[paso_adopcion] + v_min.pasos))

    # Distribución en franja central para bases rectangulares (art. 13.3.3.3).
    rz.franja = est.distribucion_franja_central(base, As_x_max, As_y_max)

    # Gancho estándar a 90° (art. 25.4.3/25.3.1): altura de patilla y ldh,
    # calculados siempre para la barra de flexión (db), útil para el detalle/
    # cómputo aunque la barra recta llegue a anclar sin gancho.
    ldh, _pasos_ldh = est.ldh_traccion_con_pasos(db, hormigon, acero)
    # Patilla de la armadura inferior: la que cargó el usuario, o la mínima
    # reglamentaria 12·db (art. 25.3.1) por defecto.
    patilla = patilla_inferior if patilla_inferior is not None else est.patilla_gancho_90(db)

    rz.armaduras = {
        "As_x": As_x_max, "As_y": As_y_max, "espera": As_espera,
        "As_x_top": As_dir_top["x"], "As_y_top": As_dir_top["y"],
        "d_x": d_x, "d_y": d_y,
        "n_barras_x": n_x, "separacion_x": s_x,
        "n_barras_y": n_y, "separacion_y": s_y,
        "n_barras_x_top": n_x_top, "separacion_x_top": s_x_top,
        "n_barras_y_top": n_y_top, "separacion_y_top": s_y_top,
        "db_top": db_top,
        "ldh": ldh, "patilla": patilla,
        "patilla_top": patilla_superior,
        "patilla_inferior_manual": patilla_inferior is not None,
    }
    rz.combinaciones = list(combos)
    return rz
