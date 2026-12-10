"""Convierte el texto de una memoria de cálculo en una vista guiada (HTML para ``QTextBrowser``).

Las memorias las escriben generadores de texto distintos (uno por tipología), con una estructura común: título entre
reglas «═══», secciones «1. TÍTULO», subsecciones «  2.1 Título», líneas «Fuente: …», ecuaciones «x = …», tablas con
una regla «───» bajo el encabezado y viñetas «·». Acá se reconoce esa estructura y se la presenta para quien lee:

* cada sección es un **paso** numerado, con un índice de contenido navegable;
* cada ecuación se muestra como **ecuación → reemplazo con los datos → resultado**, con subíndices y exponentes;
* debajo de las ecuaciones, un **«Donde:»** explica cada símbolo la primera vez que aparece;
* las tablas son tablas, los datos son «chips», las observaciones y advertencias se destacan;
* las citas normativas (Art., Fig., Tabla) son enlaces.

No cambia ningún número: todo lo que se muestra sale del texto original, que sigue disponible tal cual. Módulo puro
(sin Qt): ``a_html(texto)`` devuelve ``(html, citas)`` y cada enlace ``cita:N`` apunta a ``citas[N]``.
Ante cualquier línea que no se reconoce, se muestra tal cual en monoespaciado (nunca se pierde información)."""

from __future__ import annotations

import html
import re
from collections.abc import Sequence
from collections import Counter

from ui.citas import Cita, encontrar_citas

# --------------------------------------------------------------------------------------------- estilo
AZUL = "#1d5fa8"
AZUL_OSCURO = "#16365a"
TEXTO = "#1f2937"
SUAVE = "#6b7a8d"
VERDE = "#0b6a45"
AMBAR = "#b45309"
FONDO_FORMULA = "#f5f8fc"
FONDO_TITULO = "#eaf1f9"
BORDE = "#d6dee8"
FUENTE_MATEMATICA = "'Cambria Math','STIX Two Math','Cambria','Times New Roman',serif"
FUENTE_MONO = "'Cascadia Mono','Consolas','DejaVu Sans Mono',monospace"

ACRONIMOS = {"SPRFV", "C&R", "CIRSOC", "GCPI", "GCP", "CN", "CF", "ASCE", "AS/NZS", "I", "II", "III", "IV"}

# --------------------------------------------------------------------------------------------- símbolos
# (subíndice, significado) por símbolo; la base es el prefijo antes del subíndice.
_SUBINDICES = {
    "Kzt": ("K", "zt"), "Kd": ("K", "d"), "Kh": ("K", "h"), "Ke": ("K", "e"), "Kz": ("K", "z"),
    "qh": ("q", "h"), "qz": ("q", "z"), "qi": ("q", "i"), "qp": ("q", "p"),
    "GCpi": ("GC", "pi"), "GCpn": ("GC", "pn"), "GCrn": ("GC", "rn"), "GCp": ("GC", "p"),
    "Cp": ("C", "p"), "Cf": ("C", "f"), "CN": ("C", "N"), "Cpn": ("C", "pn"),
    "Gf": ("G", "f"), "zg": ("z", "g"), "As": ("A", "s"), "Af": ("A", "f"), "Ar": ("A", "r"), "An": ("A", "n"),
    "h2": ("h", "2"), "d0": ("d", "0"), "d1": ("d", "1"), "d2": ("d", "2"),
}
GLOSARIO = {
    "V": "velocidad básica del viento [m/s]",
    "qh": "presión dinámica a la altura media de cubierta [N/m²]",
    "q": "presión dinámica a la altura de referencia (qz o qh según la superficie) [N/m²]",
    "qz": "presión dinámica a la altura z [N/m²]",
    "qi": "presión dinámica para la presión interna [N/m²]",
    "Kh": "coeficiente de exposición de la presión dinámica a z = h (depende del terreno y la altura)",
    "Kz": "coeficiente de exposición de la presión dinámica a la altura z",
    "Kzt": "factor topográfico (1,0 = terreno llano, sin colinas ni escarpas)",
    "Kd": "factor de direccionalidad del viento (tabulado según el tipo de estructura)",
    "Ke": "factor de elevación según la altitud del terreno",
    "G": "factor de efecto de ráfaga",
    "Gf": "factor de efecto de ráfaga de una estructura flexible",
    "Cp": "coeficiente de presión externa de la superficie",
    "GCp": "coeficiente de presión externa para componentes y revestimientos (ya incluye la ráfaga)",
    "GCpi": "coeficiente de presión interna (según el cerramiento: + empuja hacia adentro, − succiona)",
    "GCpn": "coeficiente de presión neta (suma de cara superior e inferior)",
    "CN": "coeficiente de fuerza normal neta sobre la cubierta",
    "Cf": "coeficiente de fuerza de la estructura",
    "p": "presión neta de diseño sobre la superficie [N/m²]; positiva = hacia la superficie, negativa = succión",
    "F": "fuerza resultante del viento [N]",
    "As": "área de la cara del cartel o panel [m²]",
    "Af": "área proyectada sobre un plano normal al viento [m²]",
    "θ": "ángulo de la cubierta respecto de la horizontal [°]",
    "h": "altura media de la cubierta [m]",
    "z": "altura sobre el terreno donde se evalúa la presión [m]",
    "zg": "altura nominal de la capa límite atmosférica [m] (depende de la exposición)",
    "α": "exponente de la ley de variación del viento con la altura (depende de la exposición)",
    "I": "factor de importancia de la estructura (CIRSOC 102-2005)",
}
_IDENT = re.compile(r"[A-Za-zΑ-Ωα-ωθΘ][A-Za-z0-9Α-Ωα-ωθΘ]*")
_UNIDADES = {"N", "kN", "m", "s", "Hz", "kg", "Pa", "kPa", "mm", "cm", "km", "m2", "m3", "mi", "min", "ha", "grados"}

# --------------------------------------------------------------------------------------------- patrones
_RE_REGLA_DOBLE = re.compile(r"^\s*═{10,}\s*$")
_RE_REGLA = re.compile(r"^\s*(?:─{10,}|-{10,})\s*$")
_RE_SECCION = re.compile(r"^(\d+)\.\s+(\S.*)$")
_RE_SUBSECCION = re.compile(r"^\s{2}(\d+\.\d+)\s+(\S.*)$")
_RE_SIMBOLO = re.compile(r"^[A-Za-zΑ-Ωα-ωθΘ][A-Za-z0-9Α-Ωα-ωθΘ_,'’′*]{0,9}(?:\s?\([^()=]{1,26}\))?$")
_RE_OTRA_ASIGNACION = re.compile(r",\s+[A-Za-zΑ-Ωα-ωθΘ][\w'’′]*\s*=")
_RE_VALOR = re.compile(r"^[+\-−]?\s*\d[\d.,]*(?:\s*[%°]|\s*[A-Za-z][A-Za-z/²³·]*(?:\s*/\s*[A-Za-z²³]+)?)?(?:\s*\(.*\)|\s*\[.*\])?\s*$")
_RE_NUMERICA = re.compile(r"^[+\-−]?\s*\d[\d.,]*$")
_RE_CLAVE_VALOR = re.compile(r"^\s{2,}([A-Za-zÁ-ú][^:=\[\]]{1,44}?)\s*:\s+(\S.*)$")
_RE_CITA_CORCHETE = re.compile(r"\s*(\[[^\[\]]+\])\s*$")
_RE_BORDE_NUMERO = re.compile(r"^[+\-−]?\d[\d.,]*[*]?$")
_RE_PIE_OBSERVACIONES = re.compile(r"^(observaciones|advertencias|notas)\b", re.I)
_RE_ADVERTENCIA = re.compile(r"^\s*(?:⚠|ADVERTENCIA|AVISO|ATENCIÓN)", re.I)


def _esc(texto: str) -> str:
    return html.escape(texto, quote=False)


# --------------------------------------------------------------------------------------------- matemática
def _math(texto: str) -> str:
    """Texto de una ecuación a HTML: símbolos con subíndice, exponentes, signos y espacios finos."""
    s = _esc(texto)
    s = re.sub(r"\^\(([^()]*)\)", r"<sup>\1</sup>", s)
    s = re.sub(r"\^([A-Za-z0-9.,+\-−]+)", r"<sup>\1</sup>", s)

    def sub(m: re.Match) -> str:
        palabra = m.group(0)
        if palabra in _SUBINDICES:
            base, ind = _SUBINDICES[palabra]
            return f"<i>{base}<sub>{ind}</sub></i>"
        if _IDENT.fullmatch(palabra) and palabra not in _UNIDADES and (palabra in GLOSARIO or len(palabra) == 1):
            return f"<i>{palabra}</i>"
        return palabra

    s = re.sub(r"(?<![\w<&;/])[A-Za-zΑ-Ωα-ωθΘ][A-Za-z0-9Α-Ωα-ωθΘ]*(?![\w;>])", sub, s)
    return s.replace(" · ", " &middot; ").replace("  ", "&nbsp; ")


def _prosa(texto: str) -> str:
    """Texto corrido: solo se da forma a los símbolos conocidos (Kd, qh, GCpi…); las letras sueltas no se tocan."""
    s = _esc(texto)
    s = re.sub(r"\^\(([^()]*)\)", r"<sup>\1</sup>", s)

    def sub(m: re.Match) -> str:
        base, ind = _SUBINDICES.get(m.group(0), (None, None))
        return f"<i>{base}<sub>{ind}</sub></i>" if base else m.group(0)

    return re.sub(r"(?<![\w<&;/])(?:%s)(?![\w;>])" % "|".join(sorted(_SUBINDICES, key=len, reverse=True)), sub, s)


def _con_citas(texto: str, citas: list[Cita], activas: bool, formato=_esc) -> str:
    """Aplica ``formato`` al texto y vuelve enlace cada cita normativa (si las citas están activas)."""
    if not activas:
        return formato(texto)
    salida, pos = [], 0
    for c in encontrar_citas(texto):
        salida.append(formato(texto[pos:c.inicio]))
        citas.append(c)
        salida.append(f'<a href="cita:{len(citas) - 1}" style="color:{AZUL}">{_esc(texto[c.inicio:c.fin])}</a>')
        pos = c.fin
    salida.append(formato(texto[pos:]))
    return "".join(salida)


def _simbolos_de(texto: str) -> list[str]:
    """Símbolos con significado conocido que aparecen en una ecuación (en orden, sin repetir)."""
    vistos: list[str] = []
    for m in _IDENT.finditer(texto):
        palabra = m.group(0)
        if palabra in GLOSARIO and palabra not in vistos:
            vistos.append(palabra)
    return vistos


def _etiqueta_simbolo(simbolo: str) -> str:
    return _math(simbolo)


# --------------------------------------------------------------------------------------------- ecuaciones
class _Linea:
    __slots__ = ("sangria", "texto")

    def __init__(self, bruta: str) -> None:
        self.sangria = len(bruta) - len(bruta.lstrip())
        self.texto = bruta.strip()


def _partes(texto: str) -> list[str]:
    """Parte una línea por los «=» que no están dentro de paréntesis o corchetes."""
    partes, actual, nivel = [], [], 0
    for ch in texto:
        if ch in "([":
            nivel += 1
        elif ch in ")]":
            nivel = max(0, nivel - 1)
        if ch == "=" and nivel == 0:
            partes.append("".join(actual).strip())
            actual = []
        else:
            actual.append(ch)
    partes.append("".join(actual).strip())
    return partes


def _es_ecuacion(texto: str) -> bool:
    if "=" not in texto or "   " in texto:
        return False
    partes = _partes(texto)
    if len(partes) < 2 or not partes[1] or not _RE_SIMBOLO.match(partes[0]):
        return False
    otra = _RE_OTRA_ASIGNACION.search(texto)
    return not (otra and ", " in texto[:otra.start()])


def _dividir_parametros(texto: str) -> tuple[str, str]:
    """«Kh = 2,41 · (z/zg)^(2/α), z = h = 8 m, α = 9.8» -> («Kh = 2,41 · (z/zg)^(2/α)», «z = h = 8 m, α = 9.8»)."""
    m = _RE_OTRA_ASIGNACION.search(texto)
    if m is None or "=" not in texto[:m.start()]:
        return texto, ""
    return texto[:m.start()].strip(), texto[m.start() + 1:].strip()


def _separar_cita(texto: str) -> tuple[str, str]:
    """(ecuación, «[fuente]» final) — el corchete final es la referencia normativa de la línea."""
    m = _RE_CITA_CORCHETE.search(texto)
    return (texto[:m.start()], m.group(1)) if m else (texto, "")


def _rol(texto: str) -> str:
    """«ecuacion» | «reemplazo» | «resultado» según la forma de la línea."""
    cuerpo, _ = _separar_cita(texto)
    partes = _partes(cuerpo)
    derecha = partes[1:]
    simbolica = any(_hay_identificador(p) for p in derecha[:1])
    if len(partes) == 2:
        if simbolica:
            return "ecuacion"
        sin_unidades = re.sub(r"[A-Za-z°]+/[A-Za-z²³]+", "", derecha[0].split("(")[0])
        if _RE_VALOR.match(derecha[0]) and not re.search(r"[·×/^]|\s[+\-−]\s", sin_unidades):
            return "resultado"
        return "reemplazo"
    return "reemplazo"


def _hay_identificador(texto: str) -> bool:
    sin_parentesis = re.sub(r"\([^()]*\)", lambda m: m.group(0) if re.search(r"[A-Za-z]{2}", m.group(0)) else "", texto)
    for m in _IDENT.finditer(sin_parentesis):
        palabra = m.group(0)
        if palabra in _UNIDADES or re.fullmatch(r"[eE]\d*", palabra):
            continue
        if palabra in {"N", "kN", "m", "s", "mm", "Hz"}:
            continue
        return True
    return False


_ROTULOS = {"ecuacion": "Ecuación", "reemplazo": "Reemplazo", "resultado": "Resultado"}


def _separar_aclaracion(cuerpo: str) -> tuple[str, str]:
    """«qh = 1006.6 N/m² (a h = 8 m)» -> («qh = 1006.6 N/m²», «(a h = 8 m)»): la aclaración final en prosa."""
    m = re.search(r"\s+(\([^()]*[a-zA-Záéíóú]{3,}[^()]*\))$", cuerpo)
    if m and "=" in cuerpo[:m.start()]:
        return cuerpo[:m.start()], m.group(1)
    return cuerpo, ""


def _fila_ecuacion(linea: str, citas: list[Cita], activas: bool) -> str:
    if linea.startswith("\x00"):  # dato intermedio ya convertido a HTML
        return f'<tr><td></td><td>{linea[1:]}</td></tr>'
    linea, nota = _dividir_parametros(linea)
    cuerpo, fuente = _separar_cita(linea)
    cuerpo, aclaracion = _separar_aclaracion(cuerpo)
    rol = _rol(linea)
    partes = _partes(cuerpo)
    if len(partes) > 2:
        rol = "reemplazo"
    # El último miembro es el resultado cuando es un valor; se resalta.
    if len(partes) >= 2 and _RE_VALOR.match(partes[-1]) and (len(partes) > 2 or rol == "resultado"):
        cabeza = " = ".join(partes[:-1])
        cola = partes[-1]
        valor = (f'<span style="color:{AZUL_OSCURO}">{_math(cabeza)} = </span>'
                 f'<b style="color:{VERDE}">{_math(cola)}</b>')
        if len(partes) > 2:
            rol = "resultado" if rol != "ecuacion" else rol
            etiqueta = "Cálculo"
        else:
            etiqueta = _ROTULOS["resultado"]
    else:
        valor = _math(cuerpo.replace(" = ", " = "))
        etiqueta = _ROTULOS[rol]
    color_etiqueta = {"ecuacion": AZUL, "reemplazo": SUAVE, "resultado": VERDE}[rol]
    fuente_html = (f' <span style="color:{SUAVE}; font-size:9pt">{_con_citas(fuente, citas, activas)}</span>'
                   if fuente else "")
    if aclaracion:
        fuente_html = (f' <span style="color:{SUAVE}; font-family:\'Segoe UI\',sans-serif; font-size:9.5pt">'
                       f'{_con_citas(aclaracion, citas, activas, _prosa)}</span>' + fuente_html)
    fila = (f'<tr><td width="92" style="color:{color_etiqueta}; font-size:8pt" valign="middle">'
            f'{_esc(etiqueta.upper())}</td>'
            f'<td style="font-family:{FUENTE_MATEMATICA}; font-size:12pt; color:{TEXTO}">{valor}{fuente_html}</td></tr>')
    if nota:
        fila += (f'<tr><td></td><td style="color:{SUAVE}; font-size:9.5pt">con '
                 f'{_con_citas(nota, citas, activas, _math)}</td></tr>')
    return fila


def _donde(simbolos: list[str], vistos: set[str]) -> str:
    """Tabla «Donde» con los símbolos que todavía no se explicaron en la memoria."""
    nuevos = [x for x in simbolos if x not in vistos]
    if not nuevos:
        return ""
    vistos.update(nuevos)
    items = "".join(
        f'<tr><td width="60" style="font-family:{FUENTE_MATEMATICA}; font-size:11pt" valign="top">'
        f'{_etiqueta_simbolo(x)}</td><td style="color:{SUAVE}; font-size:9.5pt">= {_esc(GLOSARIO[x])}</td></tr>'
        for x in nuevos)
    return (f'<table cellspacing="0" cellpadding="1" style="margin-left:14px; margin-bottom:6px">'
            f'<tr><td colspan="2" style="color:{SUAVE}; font-size:8pt"><b>DONDE</b></td></tr>{items}</table>')


def _bloque_ecuaciones(lineas: list[str], citas: list[Cita], activas: bool, vistos: set[str],
                       con_donde: bool = True, compacto: bool = False) -> str:
    filas = "".join(_fila_ecuacion(linea, citas, activas) for linea in lineas)
    relleno = 4 if compacto else 7
    tarjeta = (f'<table width="100%" cellspacing="0" cellpadding="{relleno}" style="margin-top:3px; margin-bottom:3px">'
               f'<tr><td style="background-color:{FONDO_FORMULA}; border-left:3px solid {AZUL}">'
               f'<table width="100%" cellspacing="0" cellpadding="2">{filas}</table></td></tr></table>')
    if not con_donde:
        return tarjeta
    return tarjeta + _donde(_simbolos_de(" ".join(x for x in lineas if not x.startswith("\x00"))), vistos)


# --------------------------------------------------------------------------------------------- piezas sueltas
def _chips(texto: str, citas: list[Cita], activas: bool) -> str:
    """Datos «x = valor» sueltos en una línea: uno por chip."""
    elementos: list[str] = []
    for tramo in re.split(r"\s{3,}", texto.strip()):
        n_asig = len(_partes(tramo)) - 1
        trozos = re.split(r",\s+(?=[^,]*=)", tramo) if n_asig >= 2 else [tramo]
        elementos += [t.strip() for t in trozos if t.strip()]
    salida = []
    for e in elementos:
        cuerpo, fuente = _separar_cita(e)
        chip = _con_citas(cuerpo, citas, activas, _prosa)
        extra = (f' <span style="color:{SUAVE}; font-size:9pt">{_con_citas(fuente, citas, activas)}</span>'
                 if fuente else "")
        salida.append(f'<span style="background-color:{FONDO_TITULO}; color:{AZUL_OSCURO}; '
                      f'font-family:{FUENTE_MATEMATICA}; font-size:11pt">&nbsp;{chip}&nbsp;</span>{extra}')
    return ('<p style="margin-top:3px; margin-bottom:3px; line-height:170%">' + "&nbsp;&nbsp; ".join(salida) + "</p>")


def _parece_dato(texto: str) -> bool:
    """Línea del estilo «Ancho B = 12 m, …»: lo que está antes del «=» es una etiqueta corta."""
    if "=" not in texto or len(texto) >= 220:
        return False
    return all(len(t.split("=", 1)[0].split()) <= 7 for t in re.split(r"\s{3,}", texto.strip()) if "=" in t)


_RE_UNIDO_AL_ANTERIOR = re.compile(r"^(?:05|25|2005|2025|\[.*\]|\(.*\)|N/m²|kN/m²|kN|N|m²|m)$")
_RE_DELTA = re.compile(r"^(?:Δ\s?%?|Var\.)$")


def _tramos(linea: str) -> list[tuple[int, int, str]]:
    """Tramos de texto separados por 2 o más espacios, con su posición en la línea."""
    salida, pos = [], 0
    for trozo in re.split(r"(\s{2,})", linea):
        if trozo.strip():
            salida.append((pos, pos + len(trozo), trozo))
        pos += len(trozo)
    return salida


def _encabezado_por_palabras(linea: str) -> list[tuple[int, int, str]]:
    """Encabezado con una palabra por columna («GCp+ 05 GCp+ 25 …»): se une «05», «[m²]», «(+)» a la anterior."""
    columnas: list[list] = []
    for m in re.finditer(r"\S+", linea):
        if columnas and _RE_UNIDO_AL_ANTERIOR.match(m.group(0)):
            columnas[-1][1] = m.end()
            columnas[-1][2] += " " + m.group(0)
        else:
            columnas.append([m.start(), m.end(), m.group(0)])
    return [(a, b, t) for a, b, t in columnas]


def _clase_edicion(titulo: str) -> str:
    """«2005» / «2025» según el encabezado (las columnas de cada edición llevan un tinte propio)."""
    if re.search(r"(?:^|\s)(?:20)?05\b", titulo):
        return "2005"
    if re.search(r"(?:^|\s)(?:20)?25\b", titulo):
        return "2025"
    return ""


def _tabla(encabezado: str, filas: list[str], citas: list[Cita], activas: bool) -> str:
    """Tabla HTML de un bloque de texto alineado en columnas. Cada celda de una fila se asigna a la columna del
    encabezado con la que más se superpone en pantalla (el texto original está alineado a espacios), así un
    encabezado como «Elemento Zona» sobre filas «Pared   Zona 4» no desordena las columnas."""
    reales = [f for f in filas if f.strip()]
    cab = _tramos(encabezado.rstrip())
    cuentas = Counter(len(_tramos(f)) for f in reales)
    if reales and cuentas.most_common(1)[0][0] > len(cab):
        cab = _encabezado_por_palabras(encabezado.rstrip())
    n = len(cab)
    fin_cab = max((c1 for _, c1, _ in cab), default=0)
    con_nota = any(any(ini > fin_cab for ini, _, _ in _tramos(f)) for f in reales)
    nombres = [t for _, _, t in cab] + (["Nota"] if con_nota else [])
    total_cols = len(nombres)

    def celdas(linea: str) -> list[str]:
        vacio: list[list[str]] = [[] for _ in range(total_cols)]
        for ini, fin, texto in _tramos(linea.rstrip()):
            if con_nota and ini > fin_cab:
                vacio[n].append(texto)
                continue
            mejor, mejor_valor = 0, None
            for j, (c0, c1, _) in enumerate(cab):
                valor = (min(fin, c1) - max(ini, c0), -abs((ini + fin) / 2 - (c0 + c1) / 2))
                if mejor_valor is None or valor > mejor_valor:
                    mejor, mejor_valor = j, valor
            vacio[mejor].append(texto)
        return [" ".join(v) for v in vacio]

    delta = [bool(_RE_DELTA.match(t.strip())) for t in nombres]
    cuerpo = []
    for k, linea in enumerate(filas):
        if not linea.strip():  # bloque nuevo de la misma tabla (otro valor del parámetro)
            cuerpo.append(f'<tr><td colspan="{total_cols}" bgcolor="{FONDO_TITULO}" style="font-size:3pt">&nbsp;</td></tr>')
            continue
        fondo = "#ffffff" if k % 2 == 0 else "#f6f8fb"
        tds = []
        for j, c in enumerate(celdas(linea)):
            numero = bool(_RE_BORDE_NUMERO.match(c.replace(" ", "")))
            alinea = "right" if numero or re.match(r"^[+\-−]?\d[\d.,]*\s*[A-Za-z%/²³]*$", c) or c == "—" else "left"
            estilo = f"font-family:{FUENTE_MONO}; font-size:9.5pt" if numero else "font-size:10pt"
            if delta[j]:
                valor = c.replace("−", "-").replace("+", "").replace("%", "").strip()
                try:
                    v = float(valor)
                    color = "#9a3412" if v > 0 else "#0b6a45" if v < 0 else SUAVE
                    estilo += f"; color:{color}; font-weight:bold"
                except ValueError:
                    estilo += f"; color:{SUAVE}"
            tds.append(f'<td align="{alinea}" style="{estilo}">{_con_citas(c, citas, activas, _esc)}</td>')
        cuerpo.append(f'<tr bgcolor="{fondo}">{"".join(tds)}</tr>')
    largos = [max([len(nombres[j])] + [len(celdas(f)[j]) for f in reales]) for j in range(total_cols)]
    total = sum(largos) or 1
    tintes = {"2005": ("#f7efe0", "#7a4b0b"), "2025": ("#e1eefa", AZUL_OSCURO)}
    ths = []
    for j, c in enumerate(nombres):
        fondo_h, color_h = tintes.get(_clase_edicion(c), (FONDO_TITULO, AZUL_OSCURO))
        ths.append(f'<th align="left" width="{max(6, round(100 * largos[j] / total))}%" bgcolor="{fondo_h}" '
                   f'style="color:{color_h}; font-size:9.5pt">{_esc(c)}</th>')
    return (f'<table width="100%" cellspacing="0" cellpadding="4" style="margin-top:4px; margin-bottom:6px; '
            f'border:1px solid {BORDE}"><tr>{"".join(ths)}</tr>{"".join(cuerpo)}</table>')


def _datos(pares: list[tuple[str, str]], citas: list[Cita], activas: bool) -> str:
    filas = "".join(
        f'<tr bgcolor="{"#ffffff" if k % 2 == 0 else "#f6f8fb"}"><td width="38%" style="color:{SUAVE}; font-size:10pt">{_con_citas(a, citas, activas, _prosa)}</td>'
        f'<td style="font-size:10.5pt"><b>{_con_citas(b, citas, activas, _prosa)}</b></td></tr>'
        for k, (a, b) in enumerate(pares))
    return (f'<table cellspacing="0" cellpadding="4" style="margin-top:4px; margin-bottom:6px; '
            f'border:1px solid {BORDE}" width="100%">{filas}</table>')


def _fuente(texto: str, citas: list[Cita], activas: bool) -> str:
    resto = re.sub(r"^Fuente(?:s)?\s*:?\s*", "", texto)
    return (f'<p style="margin-top:1px; margin-bottom:3px; color:{SUAVE}; font-size:9.5pt">'
            f'📖 <i>Fuente:</i> {_con_citas(resto, citas, activas)}</p>')


def _parrafo(texto: str, citas: list[Cita], activas: bool, color: str = TEXTO) -> str:
    return (f'<p style="margin-top:2px; margin-bottom:2px; color:{color}; font-size:10.5pt">'
            f'{_con_citas(texto, citas, activas)}</p>')


_PALABRAS_FUNCION = {"DE", "LA", "EL", "Y", "A", "EN", "DEL", "LOS", "LAS", "POR", "CON", "SIN", "AL", "O", "SU", "UN", "UNA"}


def _titulo_legible(titulo: str) -> str:
    """«PRESIONES DE DISEÑO — VIENTO NORMAL» -> «Presiones de diseño — viento normal»: las palabras en mayúsculas
    pasan a minúsculas salvo siglas (SPRFV, C&R, CIRSOC…), números y lo que está entre paréntesis."""
    letras = [c for c in re.sub(r"\([^)]*\)", "", titulo) if c.isalpha()]
    if len(letras) < 4:
        return titulo
    minimo = 3 if sum(c.isupper() for c in letras) >= 0.5 * len(letras) else 5  # mayúsculas sueltas: solo palabras largas
    salida, dentro = [], 0
    for palabra in titulo.split(" "):
        base = palabra.strip("()—-,.:")
        prohibida = dentro > 0 or "(" in palabra or ")" in palabra
        dentro += palabra.count("(") - palabra.count(")")
        if prohibida or base in ACRONIMOS or not base.isupper() or any(ch.isdigit() for ch in base) or (len(base) < minimo and base not in _PALABRAS_FUNCION):
            salida.append(palabra)
        else:
            salida.append(palabra.lower())
    texto = " ".join(salida)
    return texto[:1].upper() + texto[1:]


# --------------------------------------------------------------------------------------------- documento
class _Conversor:
    def __init__(self, lineas: list[str], activas: bool, figuras: Sequence[tuple] = ()) -> None:
        self.lineas = lineas
        self.activas = activas
        # (título, recurso de imagen, alto en px a 620 de ancho, destino): el destino es un texto que debe aparecer en el
        # título del paso donde va la figura; sin destino (o sin paso que coincida) va al bloque del principio.
        self.figuras = [(*f, *([""] * (4 - len(f)))) if len(f) < 4 else tuple(f) for f in figuras]
        self._colocadas: set[int] = set()
        self.citas: list[Cita] = []
        self.vistos: set[str] = set()
        self.indice: list[tuple[str, str, str, bool]] = []  # (ancla, número, título, es_subsección)
        self.cuerpo: list[str] = []
        self.paso = 0

    # ----- bloques de una sección
    def _flush_ecuaciones(self, grupo: list[str], donde: bool = True) -> None:
        if grupo:
            self.cuerpo.append(_bloque_ecuaciones(grupo, self.citas, self.activas, self.vistos, con_donde=donde))
            grupo.clear()

    def _seccion(self, lineas: list[_Linea], es_observacion: bool) -> None:
        i, n = 0, len(lineas)
        ecuaciones: list[str] = []
        datos: list[tuple[str, str]] = []
        lista: list[str] = []

        def cerrar() -> None:
            nonlocal datos, lista
            self._flush_ecuaciones(ecuaciones)
            if datos:
                self.cuerpo.append(_datos(datos, self.citas, self.activas))
                datos = []
            if lista:
                self.cuerpo.append(self._lista(lista, es_observacion))
                lista = []

        while i < n:
            ln = lineas[i]
            t = ln.texto
            if not t:
                cerrar()
                i += 1
                continue
            # Tabla de parámetros de una comparación: sin regla; el encabezado es «2005   2025».
            if re.fullmatch(r"(?:20(?:05|25)\s+)+(?:20(?:05|25)|Var\.|Δ\s?%)(?:\s+(?:Var\.|Δ\s?%))?", t) and ln.sangria > 0:
                cerrar()
                inicio = ln.sangria
                j, filas = i + 1, []
                while j < n and lineas[j].texto and not _RE_REGLA.match(lineas[j].texto):
                    crudo_fila = " " * lineas[j].sangria + lineas[j].texto
                    if len(_tramos(crudo_fila)) < 3:
                        break
                    filas.append(crudo_fila)
                    j += 1
                margen = min((len(f) - len(f.lstrip()) for f in filas), default=0)
                etiqueta = "Parámetro" if inicio - margen >= 11 else "Dato"
                encabezado = (" " * margen + etiqueta).ljust(inicio) + t
                # Las columnas del encabezado deben quedar sobre los valores: se alinea por el final de cada año.
                self.cuerpo.append(_tabla(encabezado, filas, self.citas, self.activas))
                i = j
                continue
            # Tabla: línea de encabezado seguida de una regla.
            if i + 1 < n and _RE_REGLA.match(lineas[i + 1].texto) and not _RE_REGLA.match(t):
                cerrar()
                j, filas = i + 2, []
                ancho = len([c for c in re.split(r"\s{2,}", t.strip()) if c])
                while j < n and not _RE_REGLA.match(lineas[j].texto):
                    if not lineas[j].texto:
                        # Línea en blanco: la tabla sigue si lo que viene tiene la misma forma de fila.
                        k = j
                        while k < n and not lineas[k].texto:
                            k += 1
                        sigue = (k < n and lineas[k].sangria == ln.sangria and not _RE_SECCION.match(lineas[k].texto)
                                 and not lineas[k].texto.startswith(("·", "Fuente"))
                                 and len([c for c in re.split(r"\s{2,}", lineas[k].texto) if c]) >= max(3, ancho)
                                 and not (k + 1 < n and _RE_REGLA.match(lineas[k + 1].texto)))
                        if not sigue:
                            break
                        filas.append("")
                        j = k
                        continue
                    filas.append(" " * lineas[j].sangria + lineas[j].texto)
                    j += 1
                self.cuerpo.append(_tabla(" " * ln.sangria + t, filas, self.citas, self.activas))
                i = j
                continue
            if _RE_REGLA.match(t) or _RE_REGLA_DOBLE.match(t):
                i += 1
                continue
            if t.startswith(("Fuente:", "Fuente ", "Fuentes:")):
                cerrar()
                j, texto = i + 1, t
                while (j < n and lineas[j].texto and lineas[j].sangria >= ln.sangria and "=" not in lineas[j].texto
                       and lineas[j].texto[0].islower() and not texto.rstrip().endswith(".")):
                    texto += " " + lineas[j].texto
                    j += 1
                self.cuerpo.append(_fuente(texto, self.citas, self.activas))
                i = j
                continue
            if t.startswith("·"):
                # Viñeta; si le siguen líneas más sangradas con ecuaciones, forman su tarjeta.
                texto = t.lstrip("· ").strip()
                j, hijas = i + 1, []
                while j < n and lineas[j].texto and lineas[j].sangria > ln.sangria:
                    hijas.append(lineas[j].texto)
                    j += 1
                if hijas and all(_es_ecuacion(h) for h in hijas):
                    cerrar()
                    self.cuerpo.append(self._tarjeta_demostracion(texto, hijas))
                else:
                    lista.append(texto + ("".join(" " + h for h in hijas)))
                i = j
                continue
            if _RE_ADVERTENCIA.match(t):
                cerrar()
                self.cuerpo.append(self._caja(t, AMBAR, "#fff7ed"))
                i += 1
                continue
            if _es_ecuacion(t) and "=" in t.split(":")[0]:
                if datos or lista:
                    cerrar()
                ecuaciones.append(t)
                i += 1
                continue
            m = _RE_CLAVE_VALOR.match(" " * max(ln.sangria, 2) + t)
            if (m and "=" not in m.group(1) and len(m.group(1).split()) <= 6
                    and len(m.group(2).split()) < 9
                    and not m.group(1).startswith("Variación")
                    and m.group(1).count("(") == m.group(1).count(")")):
                if ecuaciones or lista:
                    cerrar()
                datos.append((m.group(1).strip(), m.group(2).strip()))
                i += 1
                continue
            if (ecuaciones and _parece_dato(t) and not t.endswith(":")
                    and not t.startswith(("Demostración", "Resumen"))):
                # Dato intermedio de una cuenta («Cf de diseño = 1.762»): queda dentro de la misma tarjeta.
                ecuaciones.append("\x00" + _chips(t, self.citas, self.activas))
                i += 1
                continue
            cerrar()
            if t.endswith(":") and len(t) < 60 or t.startswith(("Demostración", "Resumen")):
                self.cuerpo.append(f'<p style="margin-top:8px; margin-bottom:2px; color:{AZUL_OSCURO}; '
                                   f'font-size:10.5pt"><b>{_con_citas(t, self.citas, self.activas, _prosa)}</b></p>')
                if "=" in t:  # «Demostración — … (Ec. 2.4-1: p = q·G·Cp − qi·(GCpi))»: explica sus símbolos
                    self.cuerpo.append(_donde(_simbolos_de(t.split(":", 1)[-1]), self.vistos))
            elif _parece_dato(t):
                self.cuerpo.append(_chips(t, self.citas, self.activas))
            else:
                self.cuerpo.append(_parrafo(t, self.citas, self.activas))
            i += 1
        cerrar()

    def _lista(self, items: list[str], observacion: bool) -> str:
        color = AMBAR if observacion else AZUL
        lis = "".join(f'<tr><td width="14" valign="top" style="color:{color}">●</td>'
                      f'<td style="font-size:10.5pt">{_con_citas(x, self.citas, self.activas)}</td></tr>' for x in items)
        tabla = f'<table cellspacing="0" cellpadding="3" width="100%">{lis}</table>'
        if not observacion:
            return tabla
        return (f'<table width="100%" cellspacing="0" cellpadding="6" style="margin-top:4px"><tr>'
                f'<td style="background-color:#fff7ed; border-left:3px solid {AMBAR}">{tabla}</td></tr></table>')

    def _caja(self, texto: str, color: str, fondo: str) -> str:
        return (f'<table width="100%" cellspacing="0" cellpadding="7" style="margin-top:4px; margin-bottom:4px"><tr>'
                f'<td style="background-color:{fondo}; border-left:3px solid {color}; color:{color}">'
                f'{_con_citas(texto, self.citas, self.activas)}</td></tr></table>')

    def _tarjeta_demostracion(self, titulo: str, ecuaciones: list[str]) -> str:
        cabeza, fuente = _separar_cita(titulo) if titulo.rstrip().endswith("]") else (titulo, "")
        if "  [" in titulo:
            cabeza, _, resto = titulo.partition("  [")
            fuente = "[" + resto
        encabezado = (f'<p style="margin-top:7px; margin-bottom:0px; font-size:10.5pt"><b>'
                      f'{_con_citas(cabeza.strip(), self.citas, self.activas, _prosa)}</b>'
                      + (f' <span style="color:{SUAVE}; font-size:9pt">{_con_citas(fuente, self.citas, self.activas)}</span>'
                         if fuente else "") + "</p>")
        return encabezado + _bloque_ecuaciones(ecuaciones, self.citas, self.activas, self.vistos,
                                               con_donde=True, compacto=True)

    # ----- documento completo
    def convertir(self) -> str:
        lineas = [_Linea(x) for x in self.lineas]
        titulo, subtitulo, k = "", [], 0
        # Encabezado: «═══ / título / ═══ / subtítulo…».
        while k < len(lineas) and not lineas[k].texto:
            k += 1
        if k < len(lineas) and _RE_REGLA_DOBLE.match(lineas[k].texto):
            if k + 2 < len(lineas) and _RE_REGLA_DOBLE.match(lineas[k + 2].texto):
                titulo = lineas[k + 1].texto
                k += 3
                while (k < len(lineas) and lineas[k].texto and lineas[k].sangria == 0
                       and not _RE_SECCION.match(lineas[k].texto)):
                    subtitulo.append(lineas[k].texto)
                    k += 1
        secciones: list[tuple[str, str, list[_Linea]]] = []  # (número, título completo, líneas)
        previo: list[_Linea] = []
        resto = lineas[k:]
        for idx, ln in enumerate(resto):
            m = _RE_SECCION.match(ln.texto) if ln.sangria == 0 else None
            sin_numero = (ln.sangria == 0 and re.fullmatch(r"[A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ ]{3,}", ln.texto) is not None
                          and idx + 1 < len(resto) and _RE_REGLA.match(resto[idx + 1].texto) is not None)
            if sin_numero:
                secciones.append(("!" if _RE_PIE_OBSERVACIONES.match(ln.texto) else "•", ln.texto, []))
            elif m and not _RE_REGLA.match(ln.texto):
                secciones.append((m.group(1), m.group(2), []))
            elif secciones:
                secciones[-1][2].append(ln)
            else:
                previo.append(ln)

        partes: list[str] = []
        partes.append(self._portada(titulo, subtitulo))
        if previo and any(x.texto for x in previo):
            self._seccion(previo, False)
            partes.append("".join(self.cuerpo))
            self.cuerpo = []
        cuerpo_secciones: list[str] = []
        for numero, titulo_sec, contenido in secciones:
            cuerpo_secciones.append(self._render_seccion(numero, titulo_sec, contenido))
        sueltas = [k for k in range(len(self.figuras)) if k not in self._colocadas]
        if sueltas:
            self.indice.insert(0, ("figuras", "▣", "Figuras del modelo", False))
        partes.append(self._indice())
        partes.append(self._bloque_figuras(sueltas))
        partes += cuerpo_secciones
        return ('<html><body style="font-family:\'Segoe UI\',\'Inter\',\'DejaVu Sans\',sans-serif; '
                f'color:{TEXTO}; font-size:10.5pt">' + "".join(partes) + "</body></html>")

    def _portada(self, titulo: str, subtitulo: list[str]) -> str:
        sub = "".join(f'<div style="color:#dbe7f5; font-size:10.5pt">{_esc(s)}</div>' for s in subtitulo)
        if not titulo:
            return ""
        return (f'<table width="100%" cellspacing="0" cellpadding="14" style="margin-bottom:8px"><tr>'
                f'<td bgcolor="{AZUL_OSCURO}"><div style="color:#ffffff; font-size:17pt"><b>{_esc(_titulo_legible(titulo))}'
                f'</b></div>{sub}</td></tr></table>'
                + self._como_leer(titulo))

    @staticmethod
    def _como_leer(titulo: str) -> str:
        if titulo.upper().startswith("COMPARACI"):
            texto = (f'<b>Cómo leer esta comparación.</b> Cada fila muestra el mismo dato calculado con el '
                     f'<span style="color:#7a4b0b"><b>CIRSOC 102-2005</b></span> y con el '
                     f'<span style="color:{AZUL_OSCURO}"><b>CIRSOC 102-25</b></span>. La columna <b>Δ %</b> es la '
                     f'variación de la 2025 respecto de la 2005: '
                     f'<span style="color:#9a3412"><b>«+» = más carga en la 2025</b></span>, '
                     f'<span style="color:#0b6a45"><b>«−» = menos carga</b></span>. Un «—» indica que ese '
                     f'valor no existe en esa edición. Con «Ver texto original» ves la comparación sin formato.')
        else:
            texto = (f'<b>Cómo leer esta memoria.</b> El cálculo va <b>paso a paso</b>: datos de entrada → coeficientes '
                     f'generales → presión dinámica → presiones o fuerzas de diseño. En cada paso se ve la '
                     f'<span style="color:{AZUL}"><b>ecuación</b></span>, el <b>reemplazo</b> con los datos y el '
                     f'<span style="color:{VERDE}"><b>resultado</b></span>; debajo, <b>«Donde»</b> explica cada símbolo la '
                     f'primera vez que aparece. Las citas <span style="color:{AZUL}"><u>Art. / Fig. / Tabla</u></span> '
                     f'abren la página del reglamento. Con «Ver texto original» ves la memoria sin formato (la misma que '
                     f'se exporta).')
        return (f'<table width="100%" cellspacing="0" cellpadding="8" style="margin-bottom:6px"><tr>'
                f'<td style="background-color:{FONDO_TITULO}; border-left:3px solid {AZUL}; font-size:10pt">'
                f'{texto}</td></tr></table>')

    def _render_seccion(self, numero: str, titulo_completo: str, contenido: list[_Linea]) -> str:
        titulo, _, extra = titulo_completo.partition("  —  ") if "  —  " in titulo_completo else (titulo_completo, "", "")
        if not extra and " — " in titulo_completo and titulo_completo.count("=") == 0 and False:
            titulo, _, extra = titulo_completo.partition(" — ")
        es_obs = bool(_RE_PIE_OBSERVACIONES.match(titulo))
        ancla = f"paso{numero}" if numero.isdigit() else f"seccion{len(self.indice)}"
        self.indice.append((ancla, numero, _titulo_legible(titulo), False))
        insignia_color = AMBAR if es_obs else AZUL
        cabecera = (f'<a name="{ancla}"></a><table width="100%" cellspacing="0" cellpadding="7" '
                    f'style="margin-top:16px; margin-bottom:4px"><tr>'
                    f'<td width="34" align="center" bgcolor="{insignia_color}" style="color:#ffffff; font-size:13pt">'
                    f'<b>{_esc(numero)}</b></td>'
                    f'<td bgcolor="{FONDO_TITULO}" style="color:{AZUL_OSCURO}; font-size:13pt">'
                    f'<b>{_esc(_titulo_legible(titulo))}</b></td></tr></table>')
        self.cuerpo = []
        if extra:
            if "=" in extra:
                ec, fuente = _separar_cita(extra)
                partes_extra = re.split(r"\s{2,}", extra.strip(), maxsplit=1)
                if len(partes_extra) == 2 and partes_extra[1].startswith("["):
                    ec, fuente = partes_extra
                self.cuerpo.append(_bloque_ecuaciones([f"{ec.strip()} {fuente}".strip()], self.citas, self.activas,
                                                      self.vistos))
            else:
                self.cuerpo.append(_parrafo(extra, self.citas, self.activas, SUAVE))
        # Subsecciones: «  2.1 Título» abre un sub-paso.
        bloque: list[_Linea] = []
        for ln in contenido:
            m = _RE_SUBSECCION.match(" " * ln.sangria + ln.texto) if ln.sangria == 2 else None
            if m:
                self._seccion(bloque, es_obs)
                bloque = []
                sub_ancla = f"paso{m.group(1).replace('.', '_')}"
                self.indice.append((sub_ancla, m.group(1), m.group(2).strip(), True))
                self.cuerpo.append(
                    f'<a name="{sub_ancla}"></a><p style="margin-top:12px; margin-bottom:1px; color:{AZUL_OSCURO}; '
                    f'font-size:11.5pt"><span style="color:{AZUL}">{_esc(m.group(1))}</span>&nbsp; '
                    f'<b>{_con_citas(m.group(2).strip(), self.citas, self.activas, _prosa)}</b></p>')
            else:
                bloque.append(ln)
        self._seccion(bloque, es_obs)
        return cabecera + "".join(self.cuerpo) + self._figuras_del_paso(titulo_completo)

    def _tabla_figuras(self, ks: list[int]) -> str:
        """Figuras en una columna (620 px) o, si son tres o más, en dos columnas (350 px)."""
        columnas = 2 if len(ks) >= 3 else 1
        ancho = 350 if columnas == 2 else 620
        celdas = []
        for k in ks:
            titulo, recurso, alto, _ = self.figuras[k]
            rotulo = f'<b>Figura {k + 1}.</b> {_esc(titulo)}' if titulo and titulo != "—" else f'<b>Figura {k + 1}</b>'
            medidas = f' width="{ancho}" height="{round(alto * ancho / 620)}"' if alto else ""
            celdas.append(f'<td align="center" style="border:1px solid {BORDE}"><img src="{recurso}"{medidas}>'
                          f'<br><span style="color:{SUAVE}; font-size:9pt">{rotulo}</span></td>')
        filas = ["<tr>" + "".join(celdas[i:i + columnas]) + "</tr>" for i in range(0, len(celdas), columnas)]
        return f'<table width="100%" cellspacing="0" cellpadding="6">{"".join(filas)}</table>'

    def _pie_figuras(self) -> str:
        return (f'<p style="color:{SUAVE}; font-size:9pt">Vistas esquemáticas: las flechas son normales a cada cara y '
                f'su largo es proporcional a |p| (la presión llega a la cara, la succión sale de ella).</p>')

    def _figuras_del_paso(self, titulo: str) -> str:
        """Las figuras cuyo destino aparece en el título de este paso (cada figura se coloca una sola vez)."""
        ks = [k for k, f in enumerate(self.figuras)
              if k not in self._colocadas and f[3] and f[3].casefold() in titulo.casefold()]
        if not ks:
            return ""
        self._colocadas.update(ks)
        return self._tabla_figuras(ks) + self._pie_figuras()

    def _bloque_figuras(self, ks: list[int]) -> str:
        """Las vistas que no tienen un paso propio, para leer la memoria con el dibujo al lado."""
        if not ks:
            return ""
        return (f'<a name="figuras"></a><table width="100%" cellspacing="0" cellpadding="7" '
                f'style="margin-top:16px; margin-bottom:4px"><tr>'
                f'<td width="34" align="center" bgcolor="{AZUL}" style="color:#ffffff; font-size:13pt"><b>▣</b></td>'
                f'<td bgcolor="{FONDO_TITULO}" style="color:{AZUL_OSCURO}; font-size:13pt"><b>Figuras del modelo</b>'
                f'</td></tr></table>{self._tabla_figuras(ks)}{self._pie_figuras()}')

    def _indice(self) -> str:
        if len(self.indice) < 2:
            return ""
        filas = []
        for ancla, numero, titulo, sub in self.indice:
            if sub:
                filas.append(f'<tr><td></td><td style="font-size:9.5pt; color:{SUAVE}">'
                             f'&nbsp;&nbsp;&nbsp;<a href="#{ancla}" style="color:{SUAVE}">{_esc(numero)}&nbsp; '
                             f'{_con_citas(titulo, [], False, _esc)}</a></td></tr>')
            else:
                filas.append(f'<tr><td width="28" style="color:{AZUL}"><b>{_esc(numero)}</b></td>'
                             f'<td style="font-size:10.5pt"><a href="#{ancla}" style="color:{AZUL_OSCURO}">'
                             f'<b>{_esc(titulo)}</b></a></td></tr>')
        return (f'<table width="100%" cellspacing="0" cellpadding="8" style="margin-bottom:4px"><tr>'
                f'<td style="border:1px solid {BORDE}"><span style="color:{SUAVE}; font-size:8.5pt"><b>CONTENIDO</b>'
                f'</span><table cellspacing="0" cellpadding="1">{"".join(filas)}</table></td></tr></table>')


def a_html(texto: str, citas_activas: bool = True,
           figuras: Sequence[tuple] = ()) -> tuple[str, list[Cita]]:
    """HTML de la memoria y la lista de citas a las que apuntan los enlaces ``cita:N``. ``figuras`` son pares
    (título, recurso de imagen[, alto]) que se muestran entre el contenido y los pasos."""
    try:
        conversor = _Conversor(texto.splitlines(), citas_activas, figuras)
        return conversor.convertir(), conversor.citas
    except Exception:  # noqa: BLE001 -- una memoria nunca debe quedar en blanco por un formato inesperado
        return (f'<html><body><pre style="font-family:{FUENTE_MONO}">{_esc(texto)}</pre></body></html>', [])
