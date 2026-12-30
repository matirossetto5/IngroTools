"""Puente de IngroCZ para la versión web (Pyodide, en el navegador).

Reutiliza tal cual el motor de escritorio (`ingrocz.entrada.calcular_caso` y todo lo que cuelga de él): acá solo vive lo
que en la aplicación de escritorio hace la interfaz Qt:

* la **especificación de los formularios** (una pestaña por tipo de correa: cubierta, lateral, frente/posterior y
  entrepiso), con sus secciones, campos, unidades y condiciones de visibilidad;
* el paso de los datos de la web (textos planos) al «caso» (dict anidado) que lee el motor;
* el **informe** (verificaciones, memoria de cálculo con todos los pasos) convertido a HTML.

Todo entra y sale como JSON (texto).
"""

from __future__ import annotations

import json
import math
import re
from html import escape, unescape

from ingrocz import entrada, etiquetas
from ingrocz.cargas import carga_correa_local
from ingrocz.catalogo import CATALOGO_C, CATALOGO_Z
from ingrocz.dominio import TipoAccion, valor_con_unidad
from ingrocz.geometria_seccion import polilineas_seccion
from ingrocz.materiales import CATALOGO_ACEROS
from ingrocz.proyecto import NOMBRES_TIPO_CORREA, TIPOS_CORREA
from ingrocz.zonas import x_tillas

NOMBRES_C = [c.nombre for c in CATALOGO_C]
NOMBRES_Z = [z.nombre for z in CATALOGO_Z]

ES_C = {"tipo": ["C"]}
ES_Z = {"tipo": ["Z"]}
C_CONTINUA = {**ES_C, "condicion_apoyo": ["continua"]}
CON_APOYO = {"apoyo_incluir": ["1"]}
CON_PENDIENTE = {"tipo_elemento_flecha": ["cubierta", "lateral"]}      # la de entrepiso es horizontal

AYUDAS = {
    "tipo": "C (un eje de simetría) o Z (continua, con empalme en cada apoyo interno).",
    "modo": "Perfil del catálogo de fabricantes o dimensiones manuales.",
    "H_mm": "Altura total del alma (exterior).", "B_mm": "Ancho del ala superior (exterior).",
    "B2_mm": "Ancho del ala inferior. Vacío = igual a B.", "D_mm": "Longitud del labio.",
    "t_mm": "Espesor de la chapa.", "R_mm": "Radio interior de doblado.",
    "armado_tipo": "Un perfil solo, dos espalda con espalda, o dos C enfrentadas por las alas formando un tubo.",
    "armado_separacion_almas_mm": "Distancia entre las dos almas. 0 = en contacto (caso típico).",
    "separacion_porticos_m": "Luz de la correa entre pórticos.",
    "separacion_correas_m": "Separación entre correas = ancho tributario de carga.",
    "n_tillas": "Tillas (arriostramientos laterales) por luz, equiespaciadas. Definen la longitud no arriostrada.",
    "condicion_apoyo": "Simplemente apoyada o continua sobre varios pórticos. Las correas Z siempre son continuas.",
    "n_porticos": "Cantidad de pórticos de apoyo de la correa corrida (luces = pórticos − 1).",
    "pendiente_grados": "Las cargas gravitatorias se descomponen en los ejes fuerte y débil según la pendiente.",
    "correa_lateral": "Correa de pared: el perfil va con el alma horizontal, el viento carga el eje fuerte y el peso del "
                      "revestimiento, íntegro, el eje débil.",
    "longitud_solape_m": "Longitud total del empalme en cada apoyo interno (correa C continua). 0 = sin empalme.",
    "usar_t_intermedio": "Correa continua con espesor distinto en los vanos intermedios.",
    "t_intermedio_mm": "Espesor de los vanos intermedios.",
    "factor_viento": "Factor de W en las combinaciones últimas, según el nivel con que se cargó el viento. Ingrowind "
                     "entrega viento último (CIRSOC 102-2025): usar 1,0.",
    "tipo_elemento_flecha": "Define el límite de flecha, y en entrepiso además que la correa es horizontal.",
    "denominador_flecha": "Vacío = el del tipo de elemento. CIRSOC 303 no fija la flecha de las correas: indicá otro si "
                          "lo pide el revestimiento o el pliego (p. ej. 200 para L/200).",
    "ltb_Cb_calculado": "Opcional, menos conservador: Cb de cada segmento entre tillas a partir del diagrama de momentos.",
    "apoyo_incluir": "Verifica el aplastamiento del alma bajo la reacción de apoyo (C.3.4.1) y su interacción con la flexión (C.3.5).",
    "apoyo_N_cm": "Longitud real de apoyo, medida a lo largo de la correa.",
    "apoyo_union_apoyo": "Si el ala está atornillada al apoyo o apenas apoyada.",
    "apoyo_caso_carga": etiquetas.AYUDA_CASO_CARGA,
    "apoyo_posicion": etiquetas.AYUDA_POSICION,
    "apoyo_theta_grados": "Entre el plano del alma y el del apoyo: 90° = alma perpendicular (caso normal).",
    "EI_solape_kNm2": "Rigidez a flexión en el empalme. Vacío = la de los dos perfiles superpuestos (2·EI).",
    "EI_debil_solape_kNm2": "Rigidez a flexión en el empalme. Vacío = la de los dos perfiles superpuestos (2·EI).",
}


def _num(k, etiqueta, unidad="", **kw):
    return {"k": k, "tipo": "num", "etiqueta": etiqueta, "unidad": unidad, "ayuda": AYUDAS.get(k, ""), **kw}


def _combo(k, etiqueta, opciones, unidad="", **kw):
    pares = list(opciones.items()) if isinstance(opciones, dict) else [(o, o) for o in opciones]
    return {"k": k, "tipo": "combo", "etiqueta": etiqueta, "unidad": unidad, "opciones": [list(p) for p in pares],
            "ayuda": AYUDAS.get(k, ""), **kw}


def _check(k, etiqueta, **kw):
    return {"k": k, "tipo": "check", "etiqueta": etiqueta, "ayuda": AYUDAS.get(k, ""), **kw}


def _nota(texto, **kw):
    return {"tipo": "nota", "etiqueta": texto, **kw}


def _seccion(titulo, campos, abierta=True, **kw):
    return {"titulo": titulo, "abierta": abierta, "campos": campos, **kw}


def _si_continua(campo, *args) -> list[dict]:
    """El campo dos veces, porque las condiciones no admiten «o»: en las Z (siempre continuas) y en las C continuas."""
    return [campo(*args, si=ES_Z), campo(*args, si=C_CONTINUA)]


CATALOGO = {"modo": ["catalogo"]}
MANUAL = {"modo": ["manual"]}


def _spec() -> list[dict]:
    return [
        _seccion("Perfil", [
            _combo("modo", "Origen", {"catalogo": "Catálogo", "manual": "Dimensiones manuales"}),
            _combo("tipo", "Tipo de perfil", ["C", "Z"]),
            _combo("nombre_catalogo_C", "Perfil C del catálogo", NOMBRES_C, si={**CATALOGO, **ES_C}),
            _combo("nombre_catalogo_Z", "Perfil Z del catálogo", NOMBRES_Z, si={**CATALOGO, **ES_Z}),
            _num("H_mm", "H (altura del alma)", "mm", si=MANUAL), _num("B_mm", "B (ala superior)", "mm", si=MANUAL),
            _num("B2_mm", "B2 (ala inferior, vacío = B)", "mm", si=MANUAL), _num("D_mm", "D (labio)", "mm", si=MANUAL),
            _num("t_mm", "t (espesor)", "mm", si=MANUAL), _num("R_mm", "R (radio interior)", "mm", si=MANUAL),
            _combo("acero_modo", "Acero", {"catalogo": "Del catálogo", "manual": "Fy y Fu manuales"}),
            _combo("acero_nombre", "Acero normalizado", list(CATALOGO_ACEROS), si={"acero_modo": ["catalogo"]}),
            _num("Fy", "Fy", "kN/cm²", si={"acero_modo": ["manual"]}), _num("Fu", "Fu", "kN/cm²", si={"acero_modo": ["manual"]}),
            _combo("armado_tipo", "Armado", etiquetas.ARMADOS, si=ES_C),
            _num("armado_separacion_almas_mm", "Separación entre almas", "mm",
                 si={**ES_C, "armado_tipo": ["espalda_espalda"]}),
        ]),
        _seccion("Geometría del sistema", [
            _num("separacion_porticos_m", "Luz entre pórticos", "m"),
            _num("separacion_correas_m", "Separación entre correas", "m"),
            _num("n_tillas", "Tillas por luz"),
            _combo("condicion_apoyo", "Condición de apoyo", etiquetas.CONDICIONES_APOYO, si=ES_C),
            *_si_continua(_num, "n_porticos", "Cantidad de pórticos"),
            _num("pendiente_grados", "Pendiente del techo", "°", si={**CON_PENDIENTE, "correa_lateral": [""]}),
            _check("correa_lateral", "Correa lateral (de pared)", si=CON_PENDIENTE),
            _nota("Las correas Z son siempre continuas, con un empalme en cada apoyo interno de "
                  f"{entrada.FRACCION_EMPALME_Z_POR_LADO:.0%} de la luz a cada lado.", si=ES_Z),
            _num("longitud_solape_m", "Longitud de empalme", "m", si=C_CONTINUA),
            _check("usar_t_intermedio", "Espesor distinto en los vanos intermedios", si=C_CONTINUA),
            _num("t_intermedio_mm", "Espesor de vanos intermedios", "mm", si={**C_CONTINUA, "usar_t_intermedio": ["1"]}),
        ]),
        _seccion("Combinaciones y servicio", [
            _combo("factor_viento", "Nivel de la carga de viento W", etiquetas.NIVELES_VIENTO),
            _combo("tipo_elemento_flecha", "Tipo de elemento (flecha admisible)", etiquetas.ELEMENTOS_FLECHA),
            _num("denominador_flecha", "Límite de flecha propio, L/"),
            _check("ltb_Cb_calculado", "Cb calculado por segmento (pandeo lateral)"),
            _nota("Combinaciones del CIRSOC 101-2025, art. 2.3.2, con f1, f2 y sobrecarga alternada por luces fijos."),
        ], abierta=False),
        _seccion("Apoyo: aplastamiento C.3.4.1 / interacción C.3.5", [
            _check("apoyo_incluir", "Verificar aplastamiento del alma"),
            _num("apoyo_N_cm", "Longitud de apoyo N", "cm", si=CON_APOYO),
            _combo("apoyo_union_apoyo", "Unión al apoyo", etiquetas.UNIONES_APOYO, si=CON_APOYO),
            _combo("apoyo_caso_carga", "Caso de carga", etiquetas.CASOS_CARGA_APOYO, si=CON_APOYO),
            _combo("apoyo_posicion", "Posición del apoyo", etiquetas.POSICIONES_APOYO, si=CON_APOYO),
            _num("apoyo_theta_grados", "Ángulo θ del apoyo", "°", si=CON_APOYO),
        ], abierta=False),
        _seccion("Avanzado: rigidez en el empalme", [
            _nota("Solo para correas continuas con empalme en los apoyos."),
            *_si_continua(_num, "EI_solape_kNm2", "EI en el empalme, eje fuerte", "kN·m²"),
            *_si_continua(_num, "EI_debil_solape_kNm2", "EI en el empalme, eje débil", "kN·m²"),
        ], abierta=False),
    ]


def _aplanar(caso: dict) -> dict[str, str]:
    """Caso anidado del motor -> dict plano de textos (valores iniciales de la web)."""
    p, g, c = caso["perfil"], caso["geometria"], caso["configuracion"]
    d: dict[str, str] = {}

    def t(v) -> str:
        if v is True:
            return "1"
        if v is False or v is None:
            return ""
        return f"{v:g}" if isinstance(v, float) else str(v)

    es_cat = p["modo"] == "catalogo"
    tipo = (p["nombre_catalogo"].strip()[:1].upper() if es_cat else p["tipo"])
    d.update(modo=p["modo"], tipo=tipo, nombre_catalogo_C=NOMBRES_C[0], nombre_catalogo_Z=NOMBRES_Z[0])
    if es_cat:
        d["nombre_catalogo_" + tipo] = p["nombre_catalogo"]
    for k in ("H_mm", "B_mm", "B2_mm", "D_mm", "t_mm", "R_mm", "acero_modo", "acero_nombre", "Fy", "Fu", "armado_tipo",
              "armado_separacion_almas_mm"):
        d[k] = t(p[k])
    for k in ("separacion_porticos_m", "separacion_correas_m", "n_tillas", "condicion_apoyo", "pendiente_grados",
              "longitud_solape_m", "usar_t_intermedio", "t_intermedio_mm", "correa_lateral"):
        d[k] = t(g[k])
    d["n_porticos"] = str(int(g["n_luces"]) + 1)
    d["factor_viento"] = etiquetas.clave_viento(caso["opciones"]["factor_viento"])
    for k in ("tipo_elemento_flecha", "denominador_flecha", "ltb_Cb_calculado", "apoyo_incluir", "apoyo_N_cm", "apoyo_union_apoyo",
              "apoyo_caso_carga", "apoyo_posicion", "apoyo_theta_grados", "EI_solape_kNm2", "EI_debil_solape_kNm2"):
        d[k] = t(c[k])
    return d


def _hipotesis_web(caso: dict) -> list[dict]:
    return [{"tipo": h["tipo"], "nombre": h["nombre"], "valor_ton": f"{h['valor_ton']:g}",
             "es_valor_lineal": "1" if h["es_valor_lineal"] else ""} for h in caso["hipotesis"]]


def catalogos() -> str:
    spec = _spec()
    tipologias = []
    for tc in TIPOS_CORREA:
        caso = entrada.caso_por_defecto(tc)
        tipologias.append({"id": tc, "titulo": NOMBRES_TIPO_CORREA[tc], "secciones": spec,
                           "defectos": _aplanar(caso), "hipotesis": _hipotesis_web(caso)})
    tipos_accion = [[t.value, f"{t.value} — {t.etiqueta}"] for t in TipoAccion]
    return json.dumps({"tipologias": tipologias, "tipos_accion": tipos_accion}, ensure_ascii=False)


_DE_PERFIL = ("modo", "tipo", "H_mm", "B_mm", "B2_mm", "D_mm", "t_mm", "R_mm", "acero_modo", "acero_nombre", "Fy", "Fu",
              "armado_separacion_almas_mm")
_DE_GEOMETRIA = ("separacion_porticos_m", "separacion_correas_m", "n_tillas", "condicion_apoyo", "pendiente_grados",
                 "longitud_solape_m", "t_intermedio_mm")
_DE_CONFIGURACION = ("tipo_elemento_flecha", "denominador_flecha", "apoyo_N_cm", "apoyo_union_apoyo", "apoyo_caso_carga",
                     "apoyo_posicion", "apoyo_theta_grados", "EI_solape_kNm2", "EI_debil_solape_kNm2")


def _caso(d: dict, hipotesis: list[dict]) -> dict:
    """Datos planos de la web -> «caso» anidado del motor. Los números van como texto: `ingrocz.entrada` convierte los
    que usa el cálculo, así que lo que haya quedado en un campo que no se ve no molesta."""
    tipo = d["tipo"]
    es_z = tipo == "Z"
    return {
        "perfil": {k: d[k] for k in _DE_PERFIL} | {
            "nombre_catalogo": d["nombre_catalogo_" + tipo], "armado_tipo": "simple" if es_z else d["armado_tipo"]},
        "geometria": {k: d[k] for k in _DE_GEOMETRIA} | {
            "n_luces": (entrada.entero(d["n_porticos"], "Cantidad de pórticos") - 1
                        if es_z or d["condicion_apoyo"] == "continua" else 1),
            "usar_t_intermedio": bool(d["usar_t_intermedio"]), "correa_lateral": bool(d["correa_lateral"])},
        "configuracion": {k: d[k] for k in _DE_CONFIGURACION} | {
            "ltb_Cb_calculado": bool(d["ltb_Cb_calculado"]), "apoyo_incluir": bool(d["apoyo_incluir"])},
        "opciones": entrada.opciones_combinacion_dict(entrada.numero(d["factor_viento"], "Factor de viento")),
        "hipotesis": [{"tipo": h["tipo"], "nombre": h.get("nombre", ""), "valor_ton": h.get("valor_ton", ""),
                       "es_valor_lineal": bool(h.get("es_valor_lineal"))} for h in hipotesis],
    }


# ---------------------------------------------------------------------------------------------- informe
def _verificacion_html(v) -> str:
    estado = ("<span style='color:#fff;background:#15803d;padding:0 .4em;border-radius:3px;font-weight:700'>VERIFICA</span>"
              if v.verifica else
              "<span style='color:#fff;background:#b91c1c;padding:0 .4em;border-radius:3px;font-weight:700'>NO VERIFICA</span>")
    h = [f"<h4 style='margin:14px 0 2px'>{escape(v.nombre)} {estado}</h4>",
         f"<p style='margin:0;color:#6b7280;font-size:.85em'>{escape(v.articulo)} · plano {escape(v.plano.lower())}</p>"]
    if v.formula:
        h.append(f"<p style='margin:2px 0;font-family:monospace'>{escape(v.formula)}</p>")
    h.append(f"<p style='margin:2px 0'>Demanda <b>{escape(v.demanda_texto)}</b> · Capacidad <b>{escape(v.capacidad_texto)}</b> · "
             f"Ratio <b>{valor_con_unidad(round(v.ratio, 3), '')}</b></p>")
    if v.notas:
        h.append(f"<p style='margin:2px 0;color:#374151;font-size:.9em'>{escape(v.notas)}</p>")
    if v.pasos:
        filas = "".join(
            f"<tr><td style='padding:1px 8px 1px 0;font-family:monospace'>{escape(p.variable)}</td>"
            f"<td style='padding:1px 8px 1px 0'>{escape(p.descripcion)}</td>"
            f"<td style='padding:1px 8px 1px 0;text-align:right'><b>{escape(p.valor_texto)}</b></td>"
            f"<td style='padding:1px 0;color:#6b7280;font-size:.85em'>{escape(p.origen)}</td></tr>" for p in v.pasos)
        h.append(f"<table style='border-collapse:collapse;font-size:.88em;margin-top:4px'>{filas}</table>")
    return "".join(h)


def _fmt_gob(valor: float, unidad: str, comb) -> str:
    return "—" if comb is None else f"{valor:.3f} {unidad} — {comb.nombre}"


def _ratio(x: float, decimales: int) -> float | None:
    """`None` si es infinito (capacidad nula): el JSON del navegador no tiene infinitos."""
    return round(x, decimales) if math.isfinite(x) else None


def _tramo(clave: str, r, un_solo_tramo: bool) -> dict:
    verifs = r.verificaciones_normativas
    verif_html = "".join(_verificacion_html(v) for v in verifs)
    return {
        "clave": clave, "titulo": "Correa" if un_solo_tramo else etiquetas.TRAMOS[clave],
        "verifica": bool(r.verifica_global), "ratio": _ratio(r.ratio_max_global, 4),
        "gobernante": r.gobernante.nombre, "articulo": r.gobernante.articulo,
        "advertencias": list(r.advertencias_limites),
        "verificaciones": [{"nombre": v.nombre, "articulo": v.articulo, "plano": v.plano.title(), "demanda": v.demanda_texto,
                            "capacidad": v.capacidad_texto, "ratio": _ratio(v.ratio, 3), "verifica": bool(v.verifica)}
                           for v in verifs],
        "solicitaciones": [
            {"nombre": "M⁺ máx. (ala superior comprimida)", "valor": _fmt_gob(r.M_pos_max, "kN·m", r.c_M_pos)},
            {"nombre": "M⁻ mín. (ala inferior comprimida)", "valor": _fmt_gob(r.M_neg_min, "kN·m", r.c_M_neg)},
            {"nombre": "V máx.", "valor": _fmt_gob(r.V_max_abs, "kN", r.c_V)},
            {"nombre": "Flecha máx. (servicio)", "valor": _fmt_gob(r.flecha_max * 1000, "mm", r.c_flecha)},
            {"nombre": "Reacción máx. de apoyo", "valor": _fmt_gob(r.reaccion_max_abs, "kN", r.c_reaccion)},
        ],
        "propiedades": [
            {"nombre": "Área bruta", "valor": f"{r.bruta.area:.3f} cm²"}, {"nombre": "Ix (eje fuerte)", "valor": f"{r.bruta.Ix:.2f} cm⁴"},
            {"nombre": "Iy (eje débil)", "valor": f"{r.bruta.Iy:.2f} cm⁴"},
            {"nombre": "Wx sup. / inf.", "valor": f"{r.bruta.Sx_sup:.2f} / {r.bruta.Sx_inf:.2f} cm³"},
            {"nombre": "Acero", "valor": f"Fy = {r.perfil.acero.Fy:g} kN/cm² · Fu = {r.perfil.acero.Fu:g} kN/cm²"},
        ],
        "html": verif_html,
    }


def _cargas_html(r) -> str:
    filas = []
    for h in r.hipotesis:
        s = carga_correa_local(h, r.geo)
        filas.append(f"<tr><td>{escape(h.tipo.value)} — {escape(h.nombre)}</td><td>{escape(h.tipo.etiqueta)}</td>"
                     f"<td style='text-align:right'>{s.q_fuerte:.4f}</td><td style='text-align:right'>{s.q_debil:.4f}</td></tr>")
    comb = [f"<tr><td>{escape(c.nombre)}</td><td>{'Servicio' if c.es_servicio else 'Última'}</td>"
            f"<td style='text-align:right'>{c.q_fuerte:.4f}</td><td style='text-align:right'>{c.q_debil:.4f}</td></tr>"
            for c in r.combinaciones]
    cab = "<tr style='color:#6b7280'><th align=left></th><th align=left></th><th>q fuerte [kN/m]</th><th>q débil [kN/m]</th></tr>"
    return (f"<h3>Análisis de cargas</h3><p style='margin:0'><b>Paso 1.</b> Hipótesis → carga lineal sobre la correa</p>"
            f"<table style='font-size:.88em;border-collapse:collapse'>{cab}{''.join(filas)}</table>"
            f"<p style='margin:8px 0 0'><b>Paso 2.</b> Combinaciones (CIRSOC 101-2025, art. 2.3.2)</p>"
            f"<table style='font-size:.88em;border-collapse:collapse'>{cab}{''.join(comb)}</table>")


def _a_texto(html: str) -> str:
    """HTML del informe -> texto plano (para descargar)."""
    t = re.sub(r"</(p|h3|h4|tr|table)>", "\n", html)
    t = re.sub(r"</t[dh]>", "  ", t)
    t = re.sub(r"<[^>]+>", "", t)
    return re.sub(r"\n{3,}", "\n\n", unescape(t)).strip() + "\n"


# ---------------------------------------------------------------------------------------------- diagramas
# Lo que en el escritorio dibuja matplotlib (`ui_dibujos.py`): acá solo se mandan los datos ya resueltos por el motor y
# la web los dibuja en SVG. Las curvas se adelgazan (sin perder extremos ni los saltos del corte en los apoyos).
PUNTOS_CURVA = 240


def _r(v: float, nd: int = 5) -> float:
    return round(float(v), nd)


def _indices_curva(x, *curvas) -> list[int]:
    n = len(x)
    if n <= PUNTOS_CURVA:
        return list(range(n))
    paso = max(1, n // PUNTOS_CURVA)
    idx = set(range(0, n, paso)) | {n - 1}
    for c in curvas:
        if len(c) == n:
            idx |= {max(range(n), key=lambda i: c[i]), min(range(n), key=lambda i: c[i])}
    idx |= {j for i in range(n - 1) if abs(x[i + 1] - x[i]) < 1e-9 for j in (i, i + 1)}
    return sorted(idx)


def _plano(res, plano: str, n_luces: int) -> dict:
    rv = res.resultado
    x, M, V, v = list(rv.x), list(rv.M), list(rv.V), list(rv.v_diag)
    idx = _indices_curva(x, M, V, v)
    q_por_luz = res.combinacion.q_por_luz(plano, n_luces)
    return {
        "q": _r(res.combinacion.q_fuerte if plano == "fuerte" else res.combinacion.q_debil, 4),
        "q_por_luz": None if q_por_luz is None else [_r(q, 4) for q in q_por_luz],
        "x": [_r(x[i], 4) for i in idx], "M": [_r(M[i]) for i in idx], "V": [_r(V[i]) for i in idx],
        # flecha en mm, en el sentido de la carga (`v_diag` sale con signo opuesto a q)
        "d": [_r(-v[i] * 1000.0, 4) for i in idx],
        "reacciones": [_r(r, 4) for r in rv.reacciones],
    }


def _seccion_dibujo(perfil, armado) -> dict:
    lineas = [[[_r(x * 10, 3), _r(y * 10, 3)] for x, y in linea] for linea in polilineas_seccion(perfil, armado)]  # en mm
    return {"tipo": perfil.tipo, "armado": armado.tipo.value, "lineas": lineas, "H": _r(perfil.H * 10, 2),
            "B": _r(perfil.B * 10, 2), "B2": _r(perfil.B2 * 10, 2), "D": _r(perfil.D * 10, 2),
            "t": _r(perfil.t * 10, 3), "R": _r(perfil.R * 10, 3), "separacion": _r(armado.separacion_almas * 10, 2)}


def _indice(resultados, comb) -> int | None:
    return next((i for i, res in enumerate(resultados) if res.combinacion is comb), None)


def _diagramas(reportes: dict) -> dict:
    r = next(iter(reportes.values()))
    geo = r.geo
    L = geo.separacion_porticos
    fuertes, debiles = r.envolvente.resultados, r.envolvente_debil.resultados
    gob = r.envolvente.gobernante_momento or r.envolvente.gobernante_flecha
    combinaciones = [{
        "nombre": res.combinacion.nombre, "ultima": bool(res.combinacion.es_ultima),
        "fuerte": _plano(res, "fuerte", geo.n_luces),
        "debil": _plano(debiles[i], "debil", geo.n_luces) if i < len(debiles) else None,
    } for i, res in enumerate(fuertes)]
    marcas = {}
    for k, rep in reportes.items():
        marcas[k] = {
            "rangos": None if rep.rangos_x is None else [[_r(a, 4), _r(b, 4)] for a, b in rep.rangos_x],
            "M_pos": {"comb": _indice(fuertes, rep.c_M_pos), "x": rep.x_M_pos},
            "M_neg": {"comb": _indice(fuertes, rep.c_M_neg), "x": rep.x_M_neg},
            "V": {"comb": _indice(fuertes, rep.c_V), "x": rep.x_V},
        }
    return {
        "geo": {"luz": L, "n_apoyos": geo.n_apoyos, "n_luces": geo.n_luces, "n_tillas": geo.n_tillas,
                "lu": _r(geo.longitud_no_arriostrada, 4), "condicion": geo.condicion_apoyo,
                "pendiente": geo.pendiente_grados, "lateral": bool(geo.correa_lateral),
                "x_tillas": [_r(x, 4) for x in x_tillas(geo)],
                "solapes": [[_r(s.apoyo_id * L, 4), _r(s.longitud, 4)] for s in geo.solapes]},
        "seccion": _seccion_dibujo(r.perfil, r.armado),
        "combinaciones": combinaciones,
        "gobernante": _indice(fuertes, gob.combinacion) if gob is not None else 0,
        "flecha_adm_mm": {"fuerte": _r(r.v_flecha.capacidad * 1000, 3), "debil": _r(r.v_flecha_debil.capacidad * 1000, 3)},
        "marcas": marcas,
    }


def calcular(tipo: str, datos_json: str) -> str:
    """Calcula una correa. Entrada: {datos, hipotesis}. Salida: por tramo, el estado, las verificaciones, las
    solicitaciones gobernantes y la memoria de cálculo completa (HTML), más el análisis de cargas."""
    entrada_web = json.loads(datos_json)
    try:
        caso = _caso(entrada_web["datos"], entrada_web.get("hipotesis", []))
        reportes = entrada.calcular_caso(caso)
        un_solo = len(reportes) == 1
        tramos = [_tramo(k, r, un_solo) for k, r in reportes.items()]
        primero = next(iter(reportes.values()))
        informe = "".join(f"<h3 style='margin:18px 0 0;color:#4b5a28'>{escape(t['titulo'])}</h3>{t['html']}" for t in tramos)
        informe = _cargas_html(primero) + informe
        return json.dumps({
            "ok": True, "verifica": all(t["verifica"] for t in tramos),
            "tramos": [{k: v for k, v in t.items() if k != "html"} for t in tramos],
            "informe_html": informe, "informe_txt": _a_texto(informe),
            "diagramas": _diagramas(reportes),
        }, ensure_ascii=False)
    except (ValueError, KeyError, ZeroDivisionError, OverflowError, TypeError, IndexError) as exc:
        return json.dumps({"ok": False, "error": f"{exc}" if isinstance(exc, ValueError) else f"Error de cálculo: {exc}"},
                          ensure_ascii=False)


def exportar(formato: str, pedido_json: str) -> str:
    """La memoria de la correa en PDF o Word, con los esquemas y diagramas: la misma del escritorio (`informe_pdf`), para
    un proyecto de una sola correa. Pedido: {tipo, datos, hipotesis, ident}."""
    from ingro_brand.memoria import web
    from ingrocz.informe_pdf import memoria_proyecto  # matplotlib: solo al exportar
    from ingrocz.proyecto import CorreaProyecto, Proyecto
    p = json.loads(pedido_json)

    def armar():
        obra = web.proyecto(p.get("ident"))
        correa = CorreaProyecto(1, p["tipo"], "Correa", _caso(p["datos"], p.get("hipotesis", [])))
        memoria, con_error = memoria_proyecto(Proyecto(obra.obra or f"Correa de {NOMBRES_TIPO_CORREA[p['tipo']].lower()}", [correa]))
        if con_error:
            raise ValueError(con_error[0][1])
        memoria.proyecto = obra
        return memoria

    return web.exportar(armar, formato)
