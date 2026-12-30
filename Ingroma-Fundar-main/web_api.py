"""Puente de Fundar para la versión web (Pyodide, en el navegador).

Reutiliza tal cual el motor de escritorio (`fundar.controlador`, `fundar.calculo`, `fundar.reporte.informe`): acá solo
vive lo que en la aplicación de escritorio hace la interfaz Qt:

* la **especificación de los formularios** (secciones, campos, unidades, ayudas y cuándo se ve cada campo) para dos
  tipos de fundación: zapata aislada y base combinada de N columnas;
* el paso de los datos de la web (textos) a los `campos` que lee el controlador (casillas, diámetros en mm);
* el **informe** (los mismos segmentos que alimentan el PDF) convertido a HTML;
* los **esquemas** (planta, cortes, tronco, cargas, 3D y diagramas de la base combinada): las mismas figuras de
  matplotlib del escritorio (`fundar/reporte/esquemas.py`), entregadas como SVG. matplotlib se carga en el navegador
  recién cuando se pide el primer esquema.

Todo entra y sale como JSON (texto), así el puente con JavaScript no depende de conversiones de objetos.
"""

from __future__ import annotations

import json
import math
from html import escape

from fundar import controlador as ctrl
from fundar.calculo.computos import computar_materiales
from fundar.core.resultado import Estado
from fundar.core.unidades import desde_canonico
from fundar.reporte import informe as inf

TIPOS_ACCION = ["D", "L", "Lr", "W", "E", "S", "R", "H", "F", "T"]
ECC_LADOS = ctrl.LADOS_EXCENTRICIDAD
DIAMETROS_MM = ["6", "8", "10", "12", "16", "20", "25", "30"]
N_COLUMNAS_MIN, N_COLUMNAS_MAX = ctrl.MIN_COLUMNAS, ctrl.MAX_COLUMNAS
CASILLAS = {"incluir_sup", "tronco_verificar", "tronco_gancho", "incluir_industrial"}
# Claves cuyo valor se guarda en mm en la web y el controlador espera en m.
EN_MM_A_M = {"db", "db_top"}

AYUDAS = {
    "L": "Largo de la base, en la dirección x (planta).",
    "B": "Ancho de la base, en la dirección y (planta).",
    "h": "Canto (espesor) de la base.",
    "Df": "Profundidad de fundación: desde el nivel del terreno natural hasta el plano de apoyo de la base.",
    "recub": "Recubrimiento de hormigón sobre la armadura inferior de la base.",
    "bx": "Lado de la columna en la dirección x.",
    "by": "Lado de la columna en la dirección y.",
    "ecc_lado": "Lado o esquina hacia donde se corre la columna, para bases de medianera o lindero. «centrada» = en el centro.",
    "ecc_dist": "Distancia libre entre el borde de la columna y el borde de la base, en el lado/esquina elegido.",
    "fc": "f'c: resistencia característica a compresión del hormigón.",
    "fy": "fy: tensión de fluencia del acero de la armadura.",
    "q_adm": "Tensión admisible del suelo, ingresada en forma directa (alternativa a calcularla con c y φ).",
    "gamma_suelo": "γ: peso específico del suelo.",
    "delta": "δ: ángulo de fricción entre la base y el suelo (deslizamiento).",
    "cohesion": "c: cohesión del suelo (Mohr-Coulomb). Se usa si no se ingresó q_adm.",
    "phi": "φ: ángulo de fricción interna del suelo. Se usa si no se ingresó q_adm.",
    "Es": "Es: módulo de elasticidad del suelo, para el asentamiento inmediato (A.5, opcional).",
    "nu": "ν: coeficiente de Poisson del suelo (A.5, opcional).",
    "Cc": "Cc: índice de compresión, para el asentamiento por consolidación (A.5, opcional).",
    "e0": "e0: relación de vacíos inicial (A.5, opcional).",
    "H_compresible": "Espesor del estrato compresible bajo la base (A.5, opcional).",
    "db": "d_b: diámetro de la barra de la armadura inferior de la base.",
    "incluir_sup": "Considera la armadura superior de la base (flexión invertida bajo levantamiento, B.9).",
    "db_top": "d_b de la armadura superior. Vacío = el mismo que la inferior.",
    "d_agg": "Tamaño máximo del agregado grueso (incide en recubrimiento y separación de barras).",
    "patilla_inf": "Patilla (tramo recto del gancho a 90°) de la armadura inferior. Vacío = 12·db (art. 25.3.1).",
    "patilla_sup": "Patilla de la armadura superior. Vacío = barra recta sin gancho.",
    "tipo_columna": "Ubicación de la columna en la planta (interior/borde/esquina), para el punzonado (αs).",
    "superficie_junta": "Rugosidad de la junta hormigón-hormigón columna-base (corte por fricción).",
    "f1": "f₁: factor de la sobrecarga L en las combinaciones últimas 3, 4 y 5 (CIRSOC 101-2025, art. 2.3.2). 1.0 en garajes, "
          "lugares de reunión y más de 500 kg/m².",
    "f2": "f₂: factor de la nieve S en la combinación sísmica. 0.7 en cubiertas que la retienen.",
    "factor_viento": "Factor de la carga de viento W: 1.6 con viento de servicio (CIRSOC 102-2005); "
                     "1.0 con viento a nivel último (CIRSOC 102-2025 / Ingrowind).",
    "incluir_industrial": "Agrega 1,2·D + 1,6·L + W de acompañamiento, para edificios con puentes grúa.",
    "tronco_h": "Altura del tronco que sobresale del NTN. La altura total suma Df − h. Vacío = sin tronco.",
    "tronco_n_esquina": "Barras de esquina del tronco: 0 (sin esquineros) o 4.",
    "tronco_n_cara_x": "Barras intermedias (sin esquinas) en CADA una de las dos caras normales a x.",
    "tronco_n_cara_y": "Barras intermedias (sin esquinas) en CADA una de las dos caras normales a y.",
    "tronco_de_esq": "Diámetro de las barras de esquina del tronco.",
    "tronco_de_cx": "Diámetro de las barras intermedias de las caras ±x.",
    "tronco_de_cy": "Diámetro de las barras intermedias de las caras ±y.",
    "tronco_de": "Diámetro de los estribos del tronco.",
    "tronco_se": "Separación entre estribos del tronco.",
    "tronco_recub": "Recubrimiento del tronco (vacío = el de la base).",
    "tronco_gancho": "Hierros de espera con gancho estándar a 90° (art. 25.4.3).",
    "tronco_patilla": "Patilla de los hierros longitudinales del tronco. Vacío = 12·db. Solo con gancho.",
    "tronco_verificar": "Corre las comprobaciones del tronco (Bloque C). Destildada: sigue contando para el peso propio y el cómputo.",
}


def _num(k: str, etiqueta: str, unidad: str = "", **kw) -> dict:
    return {"k": k, "tipo": "num", "etiqueta": etiqueta, "unidad": unidad, "ayuda": AYUDAS.get(k.rsplit("_", 1)[0] if k[-1].isdigit() and k not in AYUDAS else k, ""), **kw}


def _combo(k: str, etiqueta: str, opciones: list[str] | dict[str, str], unidad: str = "", **kw) -> dict:
    pares = list(opciones.items()) if isinstance(opciones, dict) else [(o, o) for o in opciones]
    return {"k": k, "tipo": "combo", "etiqueta": etiqueta, "unidad": unidad, "opciones": [list(p) for p in pares],
            "ayuda": AYUDAS.get(k, ""), **kw}


def _check(k: str, etiqueta: str, **kw) -> dict:
    return {"k": k, "tipo": "check", "etiqueta": etiqueta, "ayuda": AYUDAS.get(k.rsplit("_", 1)[0] if k[-1].isdigit() and k not in AYUDAS else k, ""), **kw}


def _nota(texto: str, **kw) -> dict:
    return {"tipo": "nota", "etiqueta": texto, **kw}


def _seccion(titulo: str, campos: list[dict], abierta: bool = True, **kw) -> dict:
    return {"titulo": titulo, "abierta": abierta, "campos": campos, **kw}


# ------------------------------------------------------------------------------------------------ zapata aislada
CON_EXCENTRICIDAD = [x for x in ECC_LADOS if x != "centrada"]
DIAMETROS_TRONCO = {"tronco_de_esq": "12", "tronco_de_cx": "12", "tronco_de_cy": "12", "tronco_de": "6"}


def _suelo_materiales() -> list[dict]:
    return [
        _seccion("Materiales", [_num("fc", "f'c", "kg/cm²"), _num("fy", "fy", "kg/cm²")]),
        _seccion("Suelo", [
            _num("q_adm", "q_adm (directo)", "t/m²"), _num("gamma_suelo", "γ suelo", "t/m³"),
            _num("delta", "δ base-suelo", "°"),
            _num("cohesion", "c (si se calcula)", "t/m²"), _num("phi", "φ (si se calcula)", "°"),
            _nota("Con q_adm cargado se usa directo; si está vacío se calcula la capacidad con c y φ."),
        ]),
        _seccion("Asentamientos (A.5, opcional)", [
            _num("Es", "Es (inmediato)", "kg/cm²"), _num("nu", "ν Poisson"),
            _num("Cc", "Cc (consolidación)"), _num("e0", "e0"), _num("H_compresible", "H estrato compresible", "m"),
        ], abierta=False),
    ]


def _factores() -> dict:
    return _seccion("Factores de combinación (CIRSOC 101-2025, 2.3.2)", [
        _combo("f1", "f₁ (sobrecarga L)", ["0.5", "1.0"]),
        _combo("f2", "f₂ (nieve)", ["0.2", "0.7"]),
        _combo("factor_viento", "Factor de viento", ["1.6", "1.5", "1.0"]),
        _check("incluir_industrial", "Combinación industrial"),
    ], abierta=False)


SPEC_AISLADA = [
    _seccion("Base", [
        _num("L", "L (largo, x)", "m"), _num("B", "B (ancho, y)", "m"), _num("h", "h (canto)", "m"),
        _num("Df", "D_f (profundidad)", "m"), _num("recub", "Recubrimiento", "m"),
    ]),
    _seccion("Columna y excentricidad (medianera)", [
        _num("bx", "b_x (columna)", "m"), _num("by", "b_y (columna)", "m"),
        _combo("ecc_lado", "Lado / esquina", ECC_LADOS),
        _num("ecc_dist", "Distancia al borde", "m", si={"ecc_lado": CON_EXCENTRICIDAD}),
    ]),
    _seccion("Tronco de columna (armadura)", [
        _num("tronco_h", "Altura del tronco sobre NTN", "m"),
        _num("tronco_n_esquina", "Barras de esquina"), _num("tronco_n_cara_x", "Barras cara X (c/u)"),
        _num("tronco_n_cara_y", "Barras cara Y (c/u)"),
        _combo("tronco_de_esq", "d_b esquina", DIAMETROS_MM, "mm"), _combo("tronco_de_cx", "d_b cara X", DIAMETROS_MM, "mm"),
        _combo("tronco_de_cy", "d_b cara Y", DIAMETROS_MM, "mm"), _combo("tronco_de", "d_b estribos", DIAMETROS_MM, "mm"),
        _num("tronco_se", "Separación de estribos", "cm"), _num("tronco_recub", "Recubrimiento del tronco", "m"),
        _check("tronco_gancho", "Gancho en la espera"),
        _num("tronco_patilla", "Longitud de patilla", "cm", si={"tronco_gancho": ["1"]}),
        _check("tronco_verificar", "Verificar el tronco (Bloque C)"),
    ], abierta=False),
    *_suelo_materiales(),
    _seccion("Opciones de armado", [
        _combo("db", "d_b (barra de la base)", DIAMETROS_MM, "mm"),
        _check("incluir_sup", "Armadura superior"),
        _combo("db_top", "d_b superior (opcional)", {"": "(igual a la inferior)", **{d: d for d in DIAMETROS_MM}}, "mm",
               si={"incluir_sup": ["1"]}),
        _num("d_agg", "d_agg (agregado)", "m"),
        _combo("tipo_columna", "Columna", ["interior", "borde", "esquina"]),
        _combo("superficie_junta", "Junta columna-base", ["no_rugoso", "rugoso", "monolitico"]),
        _num("patilla_inf", "Patilla inferior", "cm"),
        _num("patilla_sup", "Patilla superior", "cm", si={"incluir_sup": ["1"]}),
    ], abierta=False),
    _factores(),
]


def _defectos_aislada() -> dict[str, str]:
    d = {k: ("1" if v is True else "" if v is False else str(v)) for k, v in ctrl.campos_por_defecto().items()}
    d["db"] = "16"
    d["db_top"] = ""
    d["ecc_lado"] = "centrada"
    for k, v in DIAMETROS_TRONCO.items():
        d[k] = d.get(k) or v
    return d


# ------------------------------------------------------------------------------------------------ base combinada
def _seccion_columna(i: int) -> list[dict]:
    mas = {"n_columnas": [str(n) for n in range(max(i, N_COLUMNAS_MIN), N_COLUMNAS_MAX + 1)]}
    s = f"_{i}"
    return [
        _seccion(f"Columna {i}", [
            _num("bx" + s, "b_x", "m"), _num("by" + s, "b_y", "m"),
            _num("pos_x" + s, "pos_x (desde el centro de la base)", "m"), _num("pos_y" + s, "pos_y", "m"),
            _combo("tipo_columna" + s, "Tipo (punzonado)", ["interior", "borde", "esquina"]),
        ], si=mas),
        _seccion(f"Tronco de la columna {i}", [
            _num("tronco_h" + s, "Altura sobre NTN", "m"),
            _num("tronco_n_esquina" + s, "Barras de esquina"), _num("tronco_n_cara_x" + s, "Barras cara X (c/u)"),
            _num("tronco_n_cara_y" + s, "Barras cara Y (c/u)"),
            _num("tronco_de_esq" + s, "d_b esquina", "mm"), _num("tronco_de_cx" + s, "d_b cara X", "mm"),
            _num("tronco_de_cy" + s, "d_b cara Y", "mm"), _num("tronco_de" + s, "d_b estribos", "mm"),
            _num("tronco_se" + s, "Separación de estribos", "cm"), _num("tronco_recub" + s, "Recubrimiento", "m"),
            _check("tronco_gancho" + s, "Gancho en la espera"),
            _num("tronco_patilla" + s, "Longitud de patilla", "cm", si={"tronco_gancho" + s: ["1"]}),
        ], abierta=False, si=mas),
    ]


SPEC_COMBINADA = [
    _seccion("Base combinada", [
        _num("L", "L (largo, eje x)", "m"), _num("B", "B (ancho, eje y)", "m"), _num("h", "h (canto)", "m"),
        _num("Df", "D_f (profundidad)", "m"), _num("recub", "Recubrimiento", "m"),
        _combo("n_columnas", "Cantidad de columnas", [str(n) for n in range(N_COLUMNAS_MIN, N_COLUMNAS_MAX + 1)]),
        _nota("Columnas alineadas en x. Al aumentar la cantidad, las nuevas se reparten dentro de L."),
    ]),
    *[s for i in range(1, N_COLUMNAS_MAX + 1) for s in _seccion_columna(i)],
    *_suelo_materiales(),
    _seccion("Opciones de armado", [
        _combo("db", "d_b (barra de flexión)", DIAMETROS_MM, "mm"),
        _num("d_agg", "d_agg (agregado)", "m"),
        _combo("superficie_junta", "Junta columna-base", ["no_rugoso", "rugoso", "monolitico"]),
        _check("tronco_verificar", "Verificar los troncos (Bloque C)"),
    ], abierta=False),
    _factores(),
]


def _defectos_combinada() -> dict[str, str]:
    d = {k: ("1" if v is True else "" if v is False else str(v)) for k, v in ctrl.campos_por_defecto_combinada(N_COLUMNAS_MIN).items()}
    d["db"] = "16"
    for i in range(N_COLUMNAS_MIN + 1, N_COLUMNAS_MAX + 1):  # columnas que todavía no existen: valores genéricos
        d.update({f"bx_{i}": "", f"by_{i}": "", f"pos_x_{i}": "", f"pos_y_{i}": "0", f"tipo_columna_{i}": "interior",
                  f"tronco_h_{i}": "-0.15", f"tronco_se_{i}": "15", f"tronco_gancho_{i}": ""})
        for k in ("tronco_n_esquina", "tronco_n_cara_x", "tronco_n_cara_y", "tronco_de_esq", "tronco_de_cx",
                  "tronco_de_cy", "tronco_de", "tronco_recub", "tronco_patilla"):
            d.setdefault(f"{k}_{i}", "")
    for i in range(1, N_COLUMNAS_MAX + 1):
        d.setdefault(f"tronco_recub_{i}", "")
        d.setdefault(f"tronco_gancho_{i}", "")
    return d


def ajustar(tipo: str, datos_json: str, n_anterior: str) -> str:
    """Al cambiar la cantidad de columnas de una base combinada, las nuevas se reparten dentro de la L cargada
    (igual que `CombinadaPage._aplicar_n_columnas`). Devuelve los datos completos."""
    datos = json.loads(datos_json)
    if tipo != "combinada":
        return json.dumps(datos)
    try:
        n, previo = int(float(datos.get("n_columnas", "2"))), int(float(n_anterior))
    except ValueError:
        return json.dumps(datos)
    try:
        largo = float(str(datos.get("L", "")).replace(",", "."))
    except ValueError:
        largo = 0.0
    if largo <= 0:
        largo = 2.4 * n
    paso = largo / (n + 1)
    for i in range(previo + 1, n + 1):
        for clave, valor in (("bx", "0.4"), ("by", "0.4"), ("pos_x", f"{-largo / 2.0 + paso * i:g}"), ("pos_y", "0")):
            if not str(datos.get(f"{clave}_{i}", "")).strip():
                datos[f"{clave}_{i}"] = valor
    return json.dumps(datos, ensure_ascii=False)


# ------------------------------------------------------------------------------------------------ hipótesis
def _hipotesis_aislada() -> list[dict]:
    return ctrl.hipotesis_por_defecto()


def _hipotesis_combinada() -> list[dict]:
    return ctrl.hipotesis_por_defecto_combinada(N_COLUMNAS_MAX)


TIPOLOGIAS = {
    "aislada": {
        "titulo": "Zapata aislada", "spec": SPEC_AISLADA, "defectos": _defectos_aislada,
        "hipotesis": _hipotesis_aislada, "por_columna": False, "columnas_hip": ["Rx", "Ry", "Rz", "Mx", "My", "Mz"],
    },
    "combinada": {
        "titulo": "Base combinada", "spec": SPEC_COMBINADA, "defectos": _defectos_combinada,
        "hipotesis": _hipotesis_combinada, "por_columna": True, "columnas_hip": ["Rx", "Ry", "Rz", "Mx", "My"],
    },
}


def catalogos() -> str:
    return json.dumps({
        "tipologias": [{
            "id": k, "titulo": t["titulo"], "secciones": t["spec"], "defectos": t["defectos"](),
            "hipotesis": t["hipotesis"](), "por_columna": t["por_columna"], "columnas_hip": t["columnas_hip"],
            "n_max": N_COLUMNAS_MAX,
        } for k, t in TIPOLOGIAS.items()],
        "tipos_accion": TIPOS_ACCION,
    }, ensure_ascii=False)


# ------------------------------------------------------------------------------------------------ cálculo
def _campos(datos: dict) -> dict:
    """Datos de la web (textos) -> `campos` del controlador (casillas booleanas, diámetros de barra en m)."""
    campos: dict = {}
    for k, v in datos.items():
        v = "" if v is None else v
        base = k.rsplit("_", 1)[0] if k.rsplit("_", 1)[-1].isdigit() else k
        if base in CASILLAS:
            campos[k] = str(v) in ("1", "true", "True")
        elif k in EN_MM_A_M:
            try:
                campos[k] = str(float(str(v).replace(",", ".")) / 1000.0) if str(v).strip() else ""
            except ValueError:
                campos[k] = str(v)
        else:
            campos[k] = str(v)
    return campos


_ESTILOS_RUN = {
    "normal": "", "muted": "color:#6b7280;font-size:.85em", "dato": "font-weight:700", "ok": "color:#15803d;font-weight:700",
    "fail": "color:#b91c1c;font-weight:700", "checkname": "font-weight:700;font-size:1.05em",
    "ref": "color:#6b7280;font-style:italic;font-size:.85em", "form": "color:#0b3d91;font-family:monospace",
    "devel": "color:#374151;font-family:monospace;font-size:.85em",
    "paso_num": "color:#4b5a28;font-family:monospace;font-weight:700;font-size:.85em",
    "reco_h": "color:#b45309;font-weight:700", "reco": "",
    "badge_ok": "color:#fff;background:#15803d;font-weight:700;padding:0 .4em;border-radius:3px",
    "badge_fail": "color:#fff;background:#b91c1c;font-weight:700;padding:0 .4em;border-radius:3px",
    "compresion": "color:#1d4ed8;font-weight:700", "traccion": "color:#b45309;font-weight:700",
}
_PARRAFOS = {
    "titulo": "font-size:1.35em;font-weight:700;color:#4b5a28;margin:0 0 6px", "subtitulo": "margin:0 0 10px",
    "estado": "margin:2px 0 12px", "seccion": "font-size:1.15em;font-weight:700;color:#4b5a28;margin:18px 0 6px",
    "sub": "margin:6px 0 0 16px;font-weight:700", "indent": "margin:0 0 0 30px", "dato": "margin:2px 0 0 30px",
    "check": "margin:10px 0 0 12px", "reco": "margin:0 0 4px 30px", "paso": "margin:2px 0 0 50px",
}


def _span(texto: str, estilo: str) -> str:
    if estilo == "sub":
        return f"<sub>{escape(texto)}</sub>"
    if estilo == "sup":
        return f"<sup>{escape(texto)}</sup>"
    css = _ESTILOS_RUN.get(estilo, "")
    return f'<span style="{css}">{escape(texto).replace("  ", "&nbsp; ")}</span>'


def informe_html(segs) -> str:
    """Segmentos del informe -> HTML (las ecuaciones apiladas del PDF salen en una línea de texto)."""
    partes = []
    for estilo, runs in segs:
        if estilo == "espacio":
            partes.append("<p style='margin:0'>&nbsp;</p>")
            continue
        if estilo == "check":
            partes.append("<hr>")
        cuerpo = "".join(_span(r.texto, r.estilo) for r in runs if r.texto)
        partes.append(f'<p style="{_PARRAFOS.get(estilo, _PARRAFOS["indent"])}">{cuerpo}</p>')
    return "\n".join(partes)


def _resumen(rz) -> list[dict]:
    orden, falla, uso = [], {}, {}
    for v in rz.verificaciones:
        if v.nombre not in falla:
            orden.append(v.nombre)
            falla[v.nombre], uso[v.nombre] = False, 0.0
        if v.estado is Estado.NO_VERIFICA:
            falla[v.nombre] = True
        uso[v.nombre] = max(uso[v.nombre], v.aprovechamiento)
    orden.sort(key=lambda n: not falla[n])
    # Sin capacidad (p. ej. compresión con Nu de tracción) el uso es infinito, que JSON no admite: va None.
    return [{"nombre": n, "verifica": not falla[n],
             "uso": round(uso[n] * 100, 1) if math.isfinite(uso[n]) else None} for n in orden]


def _combos(combos) -> list[dict]:
    t = lambda x, u, m: f"{desde_canonico(x, u, m):.2f}"  # noqa: E731
    return [{"nombre": c.nombre, "tipo": "servicio" if c.es_servicio else "última", "N": t(c.N, "tonf", "fuerza"),
             "Vx": t(c.Vx, "tonf", "fuerza"), "Vy": t(c.Vy, "tonf", "fuerza"),
             "Mx": t(c.Mx, "tonf.m", "momento"), "My": t(c.My, "tonf.m", "momento")} for c in combos]


def _computo(rz) -> list[dict]:
    rubros: dict[str, list[dict]] = {}
    for it in computar_materiales(rz):
        rubros.setdefault(it.rubro or "Otros", []).append(
            {"nombre": it.nombre, "detalle": it.detalle, "cantidad": f"{it.cantidad:g}", "unidad": it.unidad,
             "destacado": it.destacado})
    return [{"rubro": r, "items": its} for r, its in rubros.items()]


def _armaduras(rz) -> list[str]:
    """Las líneas de «Armaduras adoptadas» del informe (texto plano)."""
    segs = (inf.segmentos_combinada if "columnas" in rz.entrada else inf.segmentos)(inf.construir_informe(rz))
    salida, dentro = [], False
    for estilo, runs in segs:
        t = inf.texto_de_runs(runs)
        if estilo == "seccion":
            dentro = t == "Armaduras adoptadas"
        elif dentro and t.strip():
            salida.append(t)
    return salida


# ---------------------------------------------------------------------------------------------- esquemas
# (clave, etiqueta, ¿necesita tronco armado?) — las mismas vistas que la pestaña «Esquemas» del escritorio
# (`fundar/ui_pyside/esquemas.py`), más las cargas pésimas y el 3D, que allá están en sus propias pestañas.
VISTAS = {
    "aislada": [("planta", "Planta", False), ("corte_x", "Corte X-X", False), ("corte_y", "Corte Y-Y", False),
                ("cargas", "Cargas pésimas", False), ("3d", "Vista 3D", False),
                ("tronco_seccion", "Tronco: sección", True), ("tronco_x", "Tronco: corte X-X", True),
                ("tronco_y", "Tronco: corte Y-Y", True)],
    "combinada": [("planta", "Planta", False), ("corte_x", "Corte X-X", False), ("corte_y", "Corte Y-Y", False),
                  ("diagramas", "Diagramas V / M", False), ("3d", "Vista 3D", False),
                  ("tronco_seccion", "Troncos: sección", True), ("tronco_x", "Troncos: corte X-X", True),
                  ("tronco_y", "Troncos: corte Y-Y", True)],
}
_ultimo: dict = {}  # el último cálculo: los esquemas se piden después, con los mismos datos


def _tronco_armado(tipo: str, rz) -> bool:
    if tipo == "combinada":
        return any(t is not None and t.n_barras_long > 0 for t in (rz.entrada.get("troncos") or []))
    t = rz.entrada.get("tronco")
    return t is not None and t.n_barras_long > 0


def _vistas(tipo: str, rz) -> list[dict]:
    armado = _tronco_armado(tipo, rz)
    return [{"clave": k, "etiqueta": e} for k, e, tronco in VISTAS[tipo] if armado or not tronco]


def _resolver(tipo: str, datos_json: str):
    if _ultimo.get("clave") == (tipo, datos_json):
        return _ultimo["rz"], _ultimo["combos"]
    entrada = json.loads(datos_json)
    campos = _campos(entrada.get("datos", {}))
    hipotesis = entrada.get("hipotesis", [])
    calc = ctrl.calcular_desde_hipotesis_combinada if tipo == "combinada" else ctrl.calcular_desde_hipotesis
    rz, combos = calc(campos, hipotesis)
    _ultimo.update(clave=(tipo, datos_json), rz=rz, combos=combos)
    return rz, combos


def _figura(tipo: str, rz, vista: str, elev: float, azim: float):
    from fundar.reporte import esquemas as esq  # matplotlib: solo al pedir un esquema

    comb = tipo == "combinada"
    fabricas = {
        "planta": lambda: (esq.fig_planta_combinada if comb else esq.fig_planta)(rz),
        "corte_x": lambda: (esq.fig_corte_combinada if comb else esq.fig_corte)(rz, "x"),
        "corte_y": lambda: (esq.fig_corte_combinada if comb else esq.fig_corte)(rz, "y"),
        "cargas": lambda: esq.fig_cargas(rz),
        "diagramas": lambda: esq.fig_diagramas_combinada(rz),
        "3d": lambda: (esq.fig_3d_combinada if comb else esq.fig_3d)(rz),
        "tronco_seccion": lambda: (esq.fig_tronco_seccion_combinada if comb else esq.fig_tronco_seccion)(rz),
        "tronco_x": lambda: (esq.fig_tronco_elevacion_combinada if comb else esq.fig_tronco_elevacion)(rz, "x"),
        "tronco_y": lambda: (esq.fig_tronco_elevacion_combinada if comb else esq.fig_tronco_elevacion)(rz, "y"),
    }
    if vista not in fabricas:
        raise KeyError(f"Vista desconocida: {vista}")
    fig = fabricas[vista]()
    if fig is not None and vista == "3d":
        fig.axes[0].view_init(elev=elev, azim=azim)
    return fig


def esquema(tipo: str, datos_json: str, vista: str, opciones_json: str = "{}") -> str:
    """SVG de una vista (planta, cortes, tronco, cargas, 3D, diagramas) para los datos del formulario. En la vista 3D,
    `opciones_json` puede traer {elev, azim} (grados) para girar el modelo. Devuelve {ok, svg} o {ok: False, error}."""
    import io
    import warnings

    import matplotlib

    matplotlib.rcParams["svg.fonttype"] = "none"  # texto como texto: más liviano y nítido
    matplotlib.rcParams["svg.hashsalt"] = "fundar"  # mismo SVG para los mismos datos
    op = json.loads(opciones_json or "{}")
    try:
        rz, _ = _resolver(tipo, datos_json)
        fig = _figura(tipo, rz, vista, float(op.get("elev", 30)), float(op.get("azim", -60)))
        if fig is None:
            return json.dumps({"ok": False, "error": "No hay nada que dibujar en esta vista."}, ensure_ascii=False)
        salida = io.StringIO()
        with warnings.catch_warnings():  # las figuras 3D/gridspec avisan; ya vienen ajustadas
            warnings.simplefilter("ignore", UserWarning)
            fig.savefig(salida, format="svg", bbox_inches="tight", facecolor="white", metadata={"Date": None})
        return json.dumps({"ok": True, "svg": salida.getvalue()}, ensure_ascii=False)
    except ctrl.EntradaInvalida as exc:
        return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)
    except (ValueError, KeyError, ZeroDivisionError, OverflowError, TypeError, IndexError, AttributeError) as exc:
        return json.dumps({"ok": False, "error": f"No se pudo dibujar esta vista: {exc}"}, ensure_ascii=False)


def escena(tipo: str, datos_json: str) -> str:
    """Modelo 3D (caras, armadura y cotas) para el visor de la página: {ok, escena} o {ok: False, error}."""
    from fundar.reporte.escena3d import escena as armar
    try:
        return json.dumps({"ok": True, "escena": armar(_resolver(tipo, datos_json)[0])}, ensure_ascii=False)
    except ctrl.EntradaInvalida as exc:
        return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)
    except (ValueError, KeyError, ZeroDivisionError, OverflowError, TypeError, IndexError, AttributeError) as exc:
        return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)


def calcular(tipo: str, datos_json: str) -> str:
    """Calcula una fundación. Entrada: {datos, hipotesis}. Salida: estado, resumen de verificaciones, combinaciones,
    armaduras, cómputo, las vistas de esquemas disponibles e informe (HTML y texto)."""
    try:
        rz, combos = _resolver(tipo, datos_json)
        if tipo == "combinada":
            fn = inf.segmentos_combinada
            combos_web = []
        else:
            fn = inf.segmentos
            combos_web = _combos(combos)
        informe = inf.construir_informe(rz)
        segs = fn(informe)
        return json.dumps({
            "ok": True, "verifica": bool(rz.verifica), "titulo": rz.titulo,
            "resumen": _resumen(rz), "combos": combos_web, "armaduras": _armaduras(rz),
            "computo": _computo(rz), "vistas": _vistas(tipo, rz),
            "informe_html": informe_html(segs), "informe_txt": inf.texto_plano(informe, fn),
        }, ensure_ascii=False)
    except ctrl.EntradaInvalida as exc:
        return json.dumps({"ok": False, "incompleto": True, "error": str(exc)}, ensure_ascii=False)
    except (ValueError, KeyError, ZeroDivisionError, OverflowError, TypeError, IndexError) as exc:
        return json.dumps({"ok": False, "error": f"Error de cálculo: {exc}"}, ensure_ascii=False)


def exportar(formato: str, pedido_json: str) -> str:
    """La memoria en PDF o Word, con los esquemas y el cómputo: la misma del escritorio (`fundar.reporte.comun`).
    Pedido: {tipo, datos, hipotesis, ident}."""
    from fundar.reporte import comun  # matplotlib: solo al exportar
    from ingro_brand.memoria import web
    p = json.loads(pedido_json)

    def armar():
        rz, _ = _resolver(p["tipo"], json.dumps({"datos": p["datos"], "hipotesis": p.get("hipotesis", [])}))
        memoria = (comun.memoria_combinada if p["tipo"] == "combinada" else comun.memoria_zapata)(rz)
        memoria.proyecto = web.proyecto(p.get("ident"))
        return memoria

    return web.exportar(armar, formato)
