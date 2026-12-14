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
from html import escape

from ingrocz import entrada
from ingrocz.cargas import carga_correa_local
from ingrocz.catalogo import CATALOGO_C, CATALOGO_Z
from ingrocz.dominio import TipoAccion, TipoArmado
from ingrocz.materiales import CATALOGO_ACEROS
from ingrocz.proyecto import NOMBRES_TIPO_CORREA, TIPOS_CORREA

TIPOS_ACCION = [t.value for t in TipoAccion]
TIPOS_FLECHA = ["cubierta", "lateral", "entrepiso"]
NOMBRES_C = [c.nombre for c in CATALOGO_C]
NOMBRES_Z = [z.nombre for z in CATALOGO_Z]
CASILLAS = {"correa_lateral", "usar_t_intermedio", "ltb_Cb_calculado", "apoyo_incluir"}

ES_C = {"tipo": ["C"]}
ES_Z = {"tipo": ["Z"]}

AYUDAS = {
    "tipo": "C (un eje de simetría) o Z (continua, con empalme en cada apoyo interno).",
    "modo": "Perfil del catálogo de fabricantes o dimensiones manuales.",
    "H_mm": "Altura total del alma (exterior).", "B_mm": "Ancho del ala superior (exterior).",
    "B2_mm": "Ancho del ala inferior. Vacío = igual a B.", "D_mm": "Longitud del labio.",
    "t_mm": "Espesor de la chapa.", "R_mm": "Radio interior de doblado.",
    "armado_tipo": "Sección simple, dos perfiles espalda con espalda, o tubo (dos perfiles enfrentados).",
    "separacion_porticos_m": "Luz de la correa entre pórticos.",
    "separacion_correas_m": "Separación entre correas = ancho tributario de carga.",
    "n_tillas": "Tillas (arriostramientos laterales) por luz, equiespaciadas. Definen la longitud no arriostrada.",
    "condicion_apoyo": "Simplemente apoyada o continua sobre varios pórticos. Las correas Z siempre son continuas.",
    "n_porticos": "Cantidad de pórticos de apoyo de la correa corrida (luces = pórticos − 1).",
    "pendiente_grados": "Pendiente del techo: las cargas gravitatorias se descomponen en eje fuerte y débil.",
    "correa_lateral": "Correa de cerramiento lateral (paramento): las cargas gravitatorias no se proyectan con la pendiente.",
    "longitud_solape_m": "Longitud total del empalme en cada apoyo interno (correa C continua). 0 = sin empalme.",
    "usar_t_intermedio": "Correa continua con espesor distinto en los vanos intermedios.",
    "t_intermedio_mm": "Espesor de los vanos intermedios.",
    "factor_viento": "Nivel con que se cargó W: 1,6 (o 1,5) = viento de servicio (CIRSOC 102-2005); 1,0 = viento último "
                     "(CIRSOC 102-25, lo que entrega Ingrowind).",
    "tipo_elemento_flecha": "Define el límite de flecha: cubierta y lateral L/150; entrepiso L/300.",
    "ltb_Cb_calculado": "Opcional, menos conservador: Cb de cada segmento entre tillas a partir del diagrama de momentos.",
    "apoyo_incluir": "Verifica el aplastamiento del alma bajo la reacción de apoyo (C.3.4.1) y su interacción con la flexión (C.3.5).",
    "apoyo_N_cm": "Longitud real de apoyo, medida a lo largo de la correa.",
    "apoyo_union_apoyo": "«unida»: el ala está atornillada al apoyo. «sin_unir»: apenas apoyada.",
    "apoyo_caso_carga": "«un_ala»: la próxima carga o reacción opuesta está a más de 1,5·h. «dos_alas»: a 1,5·h o menos.",
    "apoyo_posicion": "«extrema»: a menos de 1,5·h del extremo de la barra. «interior»: cualquier otro apoyo.",
    "apoyo_theta_grados": "90° = correa apoyada plana (caso normal).",
    "EI_solape_kNm2": "Solo tramos solapados: rigidez a flexión en el solape, eje fuerte. Vacío = la calcula con espesor doble.",
    "EI_debil_solape_kNm2": "Ídem, eje débil. Vacío = la calcula.",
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
            _combo("armado_tipo", "Armado", {"simple": "Simple", "espalda_espalda": "Espalda con espalda", "tubo": "Tubo"},
                   si=ES_C),
            _num("armado_separacion_almas_mm", "Separación entre almas", "mm",
                 si={"tipo": ["C"], "armado_tipo": ["espalda_espalda", "tubo"]}),
        ]),
        _seccion("Geometría del sistema", [
            _num("separacion_porticos_m", "Luz entre pórticos", "m"),
            _num("separacion_correas_m", "Separación entre correas", "m"),
            _num("n_tillas", "Cantidad de tillas"),
            _combo("condicion_apoyo", "Condición de apoyo", ["simple", "continua"], si=ES_C),
            _num("n_porticos", "Cantidad de pórticos", si={"tipo": ["C"], "condicion_apoyo": ["continua"]}),
            _num("n_porticos", "Cantidad de pórticos", si=ES_Z),
            _num("pendiente_grados", "Pendiente del techo", "°"),
            _check("correa_lateral", "Correa lateral (paramento, sin proyección por pendiente)"),
            _nota("Las correas Z son siempre continuas, con un empalme en cada apoyo interno de 10 % de la luz a cada lado.",
                  si=ES_Z),
            _num("longitud_solape_m", "Longitud de empalme", "m", si={"tipo": ["C"], "condicion_apoyo": ["continua"]}),
            _check("usar_t_intermedio", "Espesor distinto en los vanos intermedios",
                   si={"tipo": ["C"], "condicion_apoyo": ["continua"]}),
            _num("t_intermedio_mm", "Espesor de vanos intermedios", "mm",
                 si={"tipo": ["C"], "condicion_apoyo": ["continua"], "usar_t_intermedio": ["1"]}),
        ]),
        _seccion("Combinaciones y servicio", [
            _combo("factor_viento", "Nivel de la carga de viento W", {"1.6": "W de servicio (1,6)", "1.5": "W de servicio (1,5)",
                                                                      "1.0": "W último (1,0)"}),
            _combo("tipo_elemento_flecha", "Tipo de elemento (flecha admisible)", TIPOS_FLECHA),
            _check("ltb_Cb_calculado", "Cb calculado por segmento (pandeo lateral)"),
            _nota("Factores f1, f2, industriales y sobrecarga alternada por luces: fijos (CIRSOC 101)."),
        ], abierta=False),
        _seccion("Apoyo: aplastamiento C.3.4.1 / interacción C.3.5", [
            _check("apoyo_incluir", "Verificar aplastamiento del alma"),
            _num("apoyo_N_cm", "Longitud de apoyo N", "cm", si={"apoyo_incluir": ["1"]}),
            _combo("apoyo_union_apoyo", "Unión al apoyo", ["unida", "sin_unir"], si={"apoyo_incluir": ["1"]}),
            _combo("apoyo_caso_carga", "Caso de carga", ["un_ala", "dos_alas"], si={"apoyo_incluir": ["1"]}),
            _combo("apoyo_posicion", "Posición del apoyo", ["extrema", "interior"], si={"apoyo_incluir": ["1"]}),
            _num("apoyo_theta_grados", "Ángulo θ del apoyo", "°", si={"apoyo_incluir": ["1"]}),
        ], abierta=False),
        _seccion("Avanzado (solapes)", [
            _num("EI_solape_kNm2", "EI en el solape, eje fuerte", "kN·m²"),
            _num("EI_debil_solape_kNm2", "EI en el solape, eje débil", "kN·m²"),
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
    d["factor_viento"] = f"{caso['opciones']['factor_viento']:.1f}"
    for k in ("tipo_elemento_flecha", "ltb_Cb_calculado", "apoyo_incluir", "apoyo_N_cm", "apoyo_union_apoyo",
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
        caso = entrada.caso_por_defecto_para_tipo(tc)
        tipologias.append({"id": tc, "titulo": NOMBRES_TIPO_CORREA[tc], "secciones": spec,
                           "defectos": _aplanar(caso), "hipotesis": _hipotesis_web(caso)})
    return json.dumps({"tipologias": tipologias, "tipos_accion": TIPOS_ACCION}, ensure_ascii=False)


def _f(v, nombre: str) -> float:
    try:
        return float(str(v).replace(",", "."))
    except ValueError:
        raise ValueError(f"El campo «{nombre}» no es un número: {v!r}.") from None


def _f_opt(v, nombre: str):
    return "" if str(v).strip() == "" else _f(v, nombre)


def _caso(d: dict, hipotesis: list[dict]) -> dict:
    """Datos planos de la web -> «caso» anidado del motor (`ingrocz.entrada`)."""
    tipo = d["tipo"]
    perfil = {
        "modo": d["modo"], "nombre_catalogo": d["nombre_catalogo_" + tipo], "tipo": tipo,
        "H_mm": _f(d["H_mm"], "H"), "B_mm": _f(d["B_mm"], "B"), "B2_mm": _f_opt(d["B2_mm"], "B2"),
        "D_mm": _f(d["D_mm"], "D"), "t_mm": _f(d["t_mm"], "t"), "R_mm": _f(d["R_mm"], "R"),
        "acero_modo": d["acero_modo"], "acero_nombre": d["acero_nombre"],
        "Fy": _f(d["Fy"], "Fy"), "Fu": _f(d["Fu"], "Fu"),
        "armado_tipo": d["armado_tipo"] if tipo == "C" else "simple",
        "armado_separacion_almas_mm": _f(d["armado_separacion_almas_mm"] or "0", "Separación entre almas"),
    }
    continua = d["condicion_apoyo"] == "continua"
    n_porticos = int(_f(d["n_porticos"] or "2", "Cantidad de pórticos"))
    geom = {
        "separacion_porticos_m": _f(d["separacion_porticos_m"], "Luz entre pórticos"),
        "separacion_correas_m": _f(d["separacion_correas_m"], "Separación entre correas"),
        "n_tillas": int(_f(d["n_tillas"] or "0", "Cantidad de tillas")),
        "condicion_apoyo": d["condicion_apoyo"],
        "n_luces": max(1, n_porticos - 1) if (continua or tipo == "Z") else 1,
        "pendiente_grados": _f(d["pendiente_grados"] or "0", "Pendiente"),
        "longitud_solape_m": _f(d["longitud_solape_m"] or "0", "Longitud de empalme") if continua else 0.0,
        "usar_t_intermedio": bool(d["usar_t_intermedio"]) and continua,
        "t_intermedio_mm": _f(d["t_intermedio_mm"] or "0", "Espesor de vanos intermedios"),
        "correa_lateral": bool(d["correa_lateral"]),
    }
    config = {
        **entrada.configuracion_ltb_dict(),
        "tipo_elemento_flecha": d["tipo_elemento_flecha"], "ltb_Cb_calculado": bool(d["ltb_Cb_calculado"]),
        "apoyo_incluir": bool(d["apoyo_incluir"]),
        "apoyo_N_cm": _f(d["apoyo_N_cm"] or "10", "Longitud de apoyo N"),
        "apoyo_union_apoyo": d["apoyo_union_apoyo"], "apoyo_caso_carga": d["apoyo_caso_carga"],
        "apoyo_posicion": d["apoyo_posicion"], "apoyo_theta_grados": _f(d["apoyo_theta_grados"] or "90", "θ del apoyo"),
        "EI_solape_kNm2": _f_opt(d["EI_solape_kNm2"], "EI en el solape"),
        "EI_debil_solape_kNm2": _f_opt(d["EI_debil_solape_kNm2"], "EI débil en el solape"),
    }
    return {
        "perfil": perfil, "geometria": geom, "configuracion": config,
        "opciones": entrada.opciones_combinacion_dict(_f(d["factor_viento"], "Factor de viento")),
        "hipotesis": [{"tipo": h["tipo"], "nombre": h.get("nombre", ""),
                       "valor_ton": _f(h.get("valor_ton", "") or "0", f"Hipótesis {h.get('nombre') or h['tipo']}"),
                       "es_valor_lineal": bool(h.get("es_valor_lineal"))} for h in hipotesis],
    }


# ---------------------------------------------------------------------------------------------- informe
TRAMOS = {"extremo": "Correa", "intermedio": "Vanos intermedios (espesor distinto)",
          "con_empalme": "Tramo con empalme (zona solapada)", "sin_empalme": "Tramo fuera del empalme"}
SOLO_EXTREMO = "Correa"


def _n(x: float) -> str:
    return f"{x:.4g}" if abs(x) < 1e-3 or abs(x) >= 1e5 else f"{x:.4f}".rstrip("0").rstrip(".")


def _verificacion_html(v) -> str:
    estado = ("<span style='color:#fff;background:#15803d;padding:0 .4em;border-radius:3px;font-weight:700'>VERIFICA</span>"
              if v.verifica else
              "<span style='color:#fff;background:#b91c1c;padding:0 .4em;border-radius:3px;font-weight:700'>NO VERIFICA</span>")
    h = [f"<h4 style='margin:14px 0 2px'>{escape(v.nombre)} {estado}</h4>",
         f"<p style='margin:0;color:#6b7280;font-size:.85em'>{escape(v.articulo)} · plano {escape(v.plano.lower())}</p>"]
    if v.formula:
        h.append(f"<p style='margin:2px 0;font-family:monospace'>{escape(v.formula)}</p>")
    h.append(f"<p style='margin:2px 0'>Demanda <b>{_n(v.demanda)}</b> · Capacidad <b>{_n(v.capacidad)}</b> · "
             f"Ratio <b>{v.ratio:.3f}</b></p>")
    if v.notas:
        h.append(f"<p style='margin:2px 0;color:#374151;font-size:.9em'>{escape(v.notas)}</p>")
    if v.pasos:
        filas = "".join(
            f"<tr><td style='padding:1px 8px 1px 0;font-family:monospace'>{escape(p.variable)}</td>"
            f"<td style='padding:1px 8px 1px 0'>{escape(p.descripcion)}</td>"
            f"<td style='padding:1px 8px 1px 0;text-align:right'><b>{_n(p.valor)}</b> {escape(p.unidad)}</td>"
            f"<td style='padding:1px 0;color:#6b7280;font-size:.85em'>{escape(p.origen)}</td></tr>" for p in v.pasos)
        h.append(f"<table style='border-collapse:collapse;font-size:.88em;margin-top:4px'>{filas}</table>")
    return "".join(h)


def _fmt_gob(valor: float, unidad: str, comb) -> str:
    return f"{valor:.3f} {unidad}" + (f" — {comb.nombre}" if comb is not None else "")


def _tramo(clave: str, r, un_solo_tramo: bool) -> dict:
    verifs = r.verificaciones_normativas
    verif_html = "".join(_verificacion_html(v) for v in verifs)
    return {
        "clave": clave, "titulo": SOLO_EXTREMO if (un_solo_tramo and clave == "extremo") else TRAMOS.get(clave, clave),
        "verifica": bool(r.verifica_global), "ratio": round(r.ratio_max_global, 4),
        "gobernante": r.gobernante.nombre, "articulo": r.gobernante.articulo,
        "advertencias": list(r.advertencias_limites),
        "verificaciones": [{"nombre": v.nombre, "articulo": v.articulo, "plano": v.plano.title(), "demanda": _n(v.demanda),
                            "capacidad": _n(v.capacidad), "ratio": round(v.ratio, 3), "verifica": bool(v.verifica)}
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
            f"<p style='margin:8px 0 0'><b>Paso 2.</b> Combinaciones CIRSOC 101</p>"
            f"<table style='font-size:.88em;border-collapse:collapse'>{cab}{''.join(comb)}</table>")


def _a_texto(html: str) -> str:
    """HTML del informe -> texto plano (para descargar)."""
    import re
    t = re.sub(r"</(p|h3|h4|tr|table)>", "\n", html)
    t = re.sub(r"</t[dh]>", "  ", t)
    t = re.sub(r"<[^>]+>", "", t)
    from html import unescape
    return re.sub(r"\n{3,}", "\n\n", unescape(t)).strip() + "\n"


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
        }, ensure_ascii=False)
    except (ValueError, KeyError, ZeroDivisionError, OverflowError, TypeError, IndexError) as exc:
        return json.dumps({"ok": False, "error": f"{exc}" if isinstance(exc, ValueError) else f"Error de cálculo: {exc}"},
                          ensure_ascii=False)
