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

from ..core.geometria import Base, Columna, Tronco, validar_columna_en_base
from ..core.materiales import Hormigon, Acero
from ..core.parametros import FactoresProyecto
from ..core.resultado import Verificacion, Estado, verificacion_gobernante
from ..core.solicitaciones import Combinacion, EsfuerzosFundacion
from ..core.suelo import Suelo
from .traslado import (
    trasladar, peso_propio_base, peso_relleno, pasos_traslado, referir_a_la_base, pasos_pie_de_tronco,
)
from .presiones import PresionesContacto, distribucion_presiones, pasos_presiones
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
        return verificacion_gobernante(self.verificaciones)


def _tag(combo: Combinacion, v: Verificacion) -> Verificacion:
    """Etiqueta la verificación con la combinación que la origina (sin alterar
    el nombre del chequeo, para poder agrupar por tipo de verificación)."""
    return dataclasses.replace(v, combinacion=combo.nombre)


def con_pasos(previos: list[str], v: Verificacion) -> Verificacion:
    """Antepone a la memoria de la verificación los pasos de donde salen sus datos."""
    return dataclasses.replace(v, pasos=[*previos, *v.pasos])


def verifs_servicio(
    esf: EsfuerzosFundacion, base: Base, suelo: Suelo, pres: PresionesContacto,
    factores: FactoresProyecto, pasos_previos: list[str],
) -> list[Verificacion]:
    """Bloque A completo para una combinación de servicio con compresión neta.

    Lo usan la zapata aislada y la base combinada: depende solo de la base y de la
    resultante. `pasos_previos` (traslado de cargas y presiones A.1) se muestra con
    A.2, que es donde se usa."""
    verifs = [
        con_pasos(pasos_previos, geo.verif_capacidad_portante(esf, base, suelo, pres, factores)),
        geo.verif_vuelco(esf, base, factores),
        geo.verif_deslizamiento(esf, base, suelo, pres, factores),
        geo.verif_despegue(esf, base),
        geo.verif_asentamiento_total(esf, base, suelo, factores),
    ]
    return [v for v in verifs if v is not None]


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
        esbeltez — ver `calculo.estructural`, sección "Bloque C"). Las cargas
        actúan en su cabeza y se llevan a la base (`traslado.referir_a_la_base`).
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
    incluir_armadura_superior: si es False no se adopta (ni se dibuja) armadura
        superior; donde haría falta (levantamiento o despegue parcial) se verifica
        la cara superior como hormigón simple, y se informa si no alcanza.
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
    ancho = {"x": base.B, "y": base.L}                    # ancho en que se reparte cada armadura
    d = {"x": d_x, "y": d_y}

    # Las cargas se ingresan en la cabeza del tronco: el corte suma momento en su
    # altura y su peso suma axial. Todo lo que ocurre en la base usa `al_pie`.
    al_pie = {id(c): referir_a_la_base(c, tronco, columna, hormigon) for c in combos}
    ultimas = [c for c in combos if c.es_ultima]
    As_espera = est.armadura_espera(
        [al_pie[id(c)] for c in ultimas], columna, acero, superficie_junta)

    # Chequeos que no dependen de la combinación.
    if ultimas:
        rz.verif_ultima.append(est.verif_recubrimiento_minimo(
            base, db, con_capa_limpieza=con_capa_limpieza))
        rz.verif_ultima.append(est.verif_altura_util_min(d_x, base, db))
        if tronco is not None and verificar_tronco:
            rz.verif_ultima += est.verifs_tronco(
                tronco, columna, hormigon, acero, db_espera=db_espera, d_agg=d_agg,
                hay_traccion=any(est.es_traccion(al_pie[id(c)]) for c in ultimas))

    # Armadura por dirección: la inferior nunca baja de la mínima (art. 8.6.1.1);
    # la superior solo aparece si alguna combinación la pide.
    As_inf = {k: est.armadura_minima(ancho[k], base) for k in ancho}
    As_sup = {"x": 0.0, "y": 0.0}
    Mu_caras = {"x": (0.0, 0.0), "y": (0.0, 0.0)}      # envolvente en cada cara de columna, para B.6

    for combo in combos:
        pie = al_pie[id(combo)]
        if combo.es_servicio:
            # --- Bloque A (geotécnicas, presiones de servicio) ---------------
            if pie.N + peso_propio_base(base, hormigon) + peso_relleno(base, columna, suelo) > 0:
                esf = trasladar(pie, base, columna, suelo, hormigon)
                pres = distribucion_presiones(esf, base)
                rz.verif_servicio += [_tag(combo, v) for v in verifs_servicio(
                    esf, base, suelo, pres, factores,
                    pasos_previos=(pasos_pie_de_tronco(combo, pie, tronco)
                                   + pasos_traslado(pie, base, columna, suelo, hormigon, esf)
                                   + pasos_presiones(esf, base, pres)))]
            else:
                # Tracción neta: no hay presión de contacto. Se verifica el
                # equilibrio al levantamiento con las cargas de servicio (mismo FS que B.9).
                rz.verif_servicio.append(_tag(combo, est.verif_levantamiento(
                    combo, base, columna, suelo, hormigon, factores, tronco=tronco)))
            continue

        # --- Bloques B y C (estructurales, cargas mayoradas) ------------------
        verifs: list[Verificacion] = []
        if tronco is not None and verificar_tronco:
            verifs.append(est.verif_resistencia_tronco(combo, tronco, columna, hormigon, acero))

        traccion = est.es_traccion(pie)
        if traccion:
            # B.9: el peso de la base y del relleno retiene a la columna.
            verifs.append(est.verif_levantamiento(
                combo, base, columna, suelo, hormigon, factores, tronco=tronco))
        verifs += est.verifs_transferencia(
            pie, base, columna, hormigon, acero, As_espera, db_espera=db_espera, db_flexion=db,
            superficie_junta=superficie_junta, confinamiento_dowels=confinamiento_dowels, tronco=tronco)

        # Contacto con el suelo, con el peso propio que acompaña a la combinación.
        campo = est.campo_presion_mayorada(pie, base, columna, suelo, hormigon)
        W = est.peso_base_mayorado(pie, base, columna, suelo, hormigon)
        if pie.N + W > 0.0 and (campo is None or campo.hay_despegue):
            verifs.append(est.verif_estabilidad_vuelco(
                pie.N, *est.momentos_en_fundacion(pie, base, columna), W, pie.factor_D, base))
        if campo is not None:
            previos = pasos_pie_de_tronco(combo, pie, tronco) + [est.paso_campo(pie.N, campo, base)]
            verifs.append(con_pasos(previos, est.verif_punzonado_biaxial(
                pie, base, columna, d_x, d_y, hormigon, campo, tipo_columna)))
            for k in ("x", "y"):
                verifs.append(con_pasos(previos, est.verif_corte_una_direccion(
                    est.corte_una_direccion_Vu(campo, base, columna, d[k], k), ancho[k], d[k], hormigon)))
                Mu_inf, Mu_sup = est.momentos_mayorados(campo, base, columna, k)
                Mu_caras[k] = tuple(map(max, Mu_caras[k], est.momentos_en_caras(campo, base, columna, k)))
                rf = est.dimensionar_flexion(Mu_inf, ancho[k], d[k], base, hormigon, acero)
                verifs.append(con_pasos(previos, rf.verificacion))
                As_inf[k] = max(As_inf[k], rf.As_adoptada)
                if Mu_sup > 0.0 and not traccion:
                    # Despegue parcial: armadura superior solo si el hormigón simple no alcanza.
                    v_sup = est.cara_superior_sin_armar(Mu_sup, ancho[k], base, hormigon, k)
                    if v_sup.estado is Estado.VERIFICA or not incluir_armadura_superior:
                        verifs.append(con_pasos(previos, v_sup))
                    else:
                        rf = est.dimensionar_flexion(Mu_sup, ancho[k], d[k], base, hormigon, acero)
                        verifs.append(con_pasos(previos + v_sup.pasos, dataclasses.replace(
                            rf.verificacion, nombre=f"B.4 Flexión armadura superior — despegue parcial (dir. {k})")))
                        As_sup[k] = max(As_sup[k], rf.As_adoptada)
        if traccion:
            # B.9 Flexión invertida: la base cuelga de la columna.
            for k in ("x", "y"):
                rf = est.dimensionar_armadura_superior_levantamiento(
                    base, columna, k, hormigon, acero, suelo, d[k], factor_D=combo.factor_D)
                if incluir_armadura_superior:
                    verifs.append(rf.verificacion)
                    As_sup[k] = max(As_sup[k], rf.As_adoptada)
                else:
                    verifs.append(est.cara_superior_sin_armar(
                        rf.verificacion.demanda, ancho[k], base, hormigon, k))
        rz.verif_ultima += [_tag(combo, v) for v in verifs]

    if ultimas:
        rz.verif_ultima += [est.verif_anclaje(
            base, columna, k, db, hormigon, acero, confinamiento_anclaje, Mu_caras=Mu_caras[k]) for k in ("x", "y")]

    # B.8 Barras y separación, con la As finalmente adoptada en cada dirección.
    s_max = est.separacion_maxima(base)
    barras: dict[str, tuple[int, float] | tuple[None, None]] = {}
    for capa, As_dir, diametro in (("", As_inf, db), ("_top", As_sup, db_top)):
        for k in ("x", "y"):
            if As_dir[k] <= 0.0:
                barras[k + capa] = (None, None)
                continue
            n, sep, pasos_barras = est.separacion_barras(
                As_dir[k], ancho[k], diametro, base.recubrimiento, s_max)
            barras[k + capa] = (n, sep)
            sufijo = f" ({'superior, ' if capa else ''}dir. {k})"
            for v in (est.verif_separacion_maxima(sep, base),
                      est.verif_separacion_minima(sep, diametro, d_agg)):
                rz.verif_ultima.append(con_pasos(pasos_barras, dataclasses.replace(v, nombre=v.nombre + sufijo)))

    # Distribución en franja central para bases rectangulares (art. 13.3.3.3).
    rz.franja = est.distribucion_franja_central(base, As_inf["x"], As_inf["y"])

    # Gancho a 90° de la armadura inferior (art. 25.4.3 y 25.3.1), para el detalle
    # y el cómputo aunque la barra recta llegue a anclar sin contarlo.
    ldh, _ = est.ldh_traccion_con_pasos(db, hormigon, acero, base.recubrimiento, base.recubrimiento)
    # Patilla de la armadura inferior: la que cargó el usuario, o la mínima
    # reglamentaria 12·db (art. 25.3.1) por defecto.
    patilla = patilla_inferior if patilla_inferior is not None else est.patilla_gancho_90(db)

    rz.armaduras = {
        "As_x": As_inf["x"], "As_y": As_inf["y"], "espera": As_espera,
        "As_x_top": As_sup["x"], "As_y_top": As_sup["y"],
        "d_x": d_x, "d_y": d_y,
        "n_barras_x": barras["x"][0], "separacion_x": barras["x"][1],
        "n_barras_y": barras["y"][0], "separacion_y": barras["y"][1],
        "n_barras_x_top": barras["x_top"][0], "separacion_x_top": barras["x_top"][1],
        "n_barras_y_top": barras["y_top"][0], "separacion_y_top": barras["y_top"][1],
        "db_top": db_top,
        "ldh": ldh, "patilla": patilla,
        "patilla_top": patilla_superior,
        "patilla_inferior_manual": patilla_inferior is not None,
    }
    rz.combinaciones = list(combos)
    return rz
