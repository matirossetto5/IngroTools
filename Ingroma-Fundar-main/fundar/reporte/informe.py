"""
Informe de cálculo — modelo estructurado y renderizado.

Reorganiza el resultado (que tiene una verificación por combinación) en un
INFORME claro:

  - Resumen ejecutivo (estado global, verificación gobernante).
  - Combinaciones críticas (pésima en compresión y en tracción, servicio y últimas).
  - Verificaciones AGRUPADAS por tipo: para cada chequeo se muestra el caso
    GOBERNANTE (la combinación que da el mayor aprovechamiento), su desarrollo
    numérico y su fundamento normativo.
  - Verificaciones que NO cumplen, con recomendaciones concretas.

El informe se expresa como una lista de "segmentos" (párrafos con estilo),
donde cada párrafo es una lista de "runs" (texto + estilo). Esto permite
renderizar sub/superíndices reales tanto en la UI (tk.Text con offset) como en
texto plano (para el PDF). Ver `segmentos()` y `texto_plano()`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..core.resultado import Verificacion, Estado
from ..core.solicitaciones import Combinacion
from ..core.unidades import desde_canonico


# ===========================================================================
# Runs y marcado de símbolos (sub/superíndices)
# ===========================================================================
# Símbolos compactos -> marcado con "_" (subíndice) y "^" (superíndice).
# Se aplica solo a títulos, fórmulas y líneas cortas (no al texto libre largo).
# Símbolos compactos (sin "_") -> marcado. Los símbolos que ya vienen con "_"
# en el texto (σ_max, q_adm, As_req, e_x, N_total...) los resuelve el parser
# directamente, que agarra la palabra completa después de "_".
_SIMBOLOS = [
    ("f'c", "f′_c"), ("√f'c", "√f′_c"),
    ("σmax", "σ_max"),
    ("Vu", "V_u"), ("Vc", "V_c"), ("Vn", "V_n"),
    ("Mu", "M_u"), ("Mn", "M_n"),
    ("Nu", "N_u"), ("Ag", "A_g"), ("Ac", "A_c"),
    ("As", "A_s"), ("vu", "v_u"), ("vc", "v_c"),
    ("bw", "b_w"), ("εt", "ε_t"), ("λs", "λ_s"),
    ("Bn", "B_n"), ("Bu", "B_u"), ("ldc", "l_dc"), ("ld", "l_d"),
    ("bo", "b_o"), ("Jc", "J_c"), ("γv", "γ_v"), ("γs", "γ_s"),
    ("A1", "A_1"), ("A2", "A_2"), ("Si", "S_i"), ("Sc", "S_c"),
]

_SUB = "₀₁₂₃₄₅₆₇₈₉"


# ---------------------------------------------------------------------------
# Unidades — el motor calcula SIEMPRE en kN/kN·m (canónico interno, ver
# `core/unidades.py`); el informe se presenta en toneladas (Ton, Ton·m),
# igual que el resto de la UI (`esquemas.py`, `ui/app.py`). La conversión se
# hace acá, en el borde de presentación, sin tocar el motor de cálculo.
# ---------------------------------------------------------------------------
def _a_ton(valor_kn: float) -> float:
    return desde_canonico(valor_kn, "tonf", "fuerza")


def _a_tonm(valor_knm: float) -> float:
    return desde_canonico(valor_knm, "tonf.m", "momento")


_RE_KN_MOMENTO = re.compile(r"(-?\d+(?:\.\d+)?)\s*kN·m")
_RE_KN_FUERZA = re.compile(r"(-?\d+(?:\.\d+)?)\s*kN(?!/|·)")


def _kn_a_ton_texto(texto: str) -> str:
    """Convierte los valores de fuerza/momento en kN embebidos en `texto`
    (memoria de cálculo generada en unidades canónicas por el motor) a
    toneladas, para la presentación en el informe. No toca "kN/m", "kN/m³"
    (peso específico/carga distribuida) ni otras unidades (MPa, kPa, m)."""
    def _mom(m: re.Match) -> str:
        return f"{_a_tonm(float(m.group(1))):.2f} Ton·m"

    def _fza(m: re.Match) -> str:
        return f"{_a_ton(float(m.group(1))):.2f} Ton"

    texto = _RE_KN_MOMENTO.sub(_mom, texto)
    texto = _RE_KN_FUERZA.sub(_fza, texto)
    return texto


def _valor_unidad_ton(valor: float, unidad: str) -> tuple[float, str]:
    """Convierte (demanda/capacidad, unidad) de kN/kN·m a Ton/Ton·m; deja
    cualquier otra unidad (MPa, kPa, m, (FS)...) sin cambios."""
    if unidad == "kN":
        return _a_ton(valor), "Ton"
    if unidad == "kN·m":
        return _a_tonm(valor), "Ton·m"
    return valor, unidad


@dataclass
class Run:
    texto: str
    estilo: str = "normal"      # normal, sub, sup, ok, fail, muted, dato, form
    # Fórmula en mathtext (una línea por sub-expresión) para renderizar como
    # ecuación tipo Word en el PDF (ver reporte/matexpr.py). Si está vacía,
    # se usa `texto` tal cual (texto plano / UI).
    tex: tuple[str, ...] = ()
    # True si `tex` reemplaza TODO el contenido del run (la "Expresión:" de
    # una referencia normativa, en su propio bloque). False (default) cuando
    # `tex` es solo una fracción embebida en medio de texto normal (un paso).
    bloque: bool = False


def _aplicar_simbolos(texto: str) -> str:
    for a, b in _SIMBOLOS:
        if a in ("f'c", "√f'c"):
            texto = texto.replace(a, b)
        else:
            # Boundary ASCII (una letra griega o símbolo cuenta como borde),
            # para captar casos como "φVc" o "≤vc".
            texto = re.sub(r"(?<![A-Za-z0-9_])" + re.escape(a) + r"(?![A-Za-z0-9_])",
                           b, texto)
    return texto


def _marcar_subsup(texto: str, estilo_base: str) -> list[Run]:
    """Convierte una cadena con marcado `_x`, `_{xx}`, `^x`, `^{xx}` en runs."""
    runs: list[Run] = []
    i, n = 0, len(texto)
    buf = ""

    def _flush():
        nonlocal buf
        if buf:
            runs.append(Run(buf, estilo_base))
            buf = ""

    while i < n:
        ch = texto[i]
        if ch in "_^" and i + 1 < n:
            _flush()
            estilo = "sub" if ch == "_" else "sup"
            if texto[i + 1] == "{":
                j = texto.find("}", i + 2)
                if j == -1:
                    j = n
                runs.append(Run(texto[i + 2:j], estilo))
                i = j + 1
            else:
                # Agarra la palabra completa (letras/dígitos) tras _ o ^.
                j = i + 1
                while j < n and texto[j].isalnum():
                    j += 1
                if j == i + 1:      # el siguiente no es alfanumérico: un solo char
                    j = i + 2
                runs.append(Run(texto[i + 1:j], estilo))
                i = j
        else:
            buf += ch
            i += 1
    _flush()
    return runs


# ---------------------------------------------------------------------------
# Detección de fracciones matemáticas ("A/B" -> numerador/denominador
# apilados, como una fracción convencional) dentro de fórmulas y pasos.
#
# Solo se trata un "/" como división cuando alguno de los dos operandos
# tiene una señal matemática clara (dígito, operador, grupo entre paréntesis
# / corchetes / barras de valor absoluto, o un token de 1-2 letras). Esto
# evita convertir usos de "/" como "o" en texto libre (p. ej. "flexión/corte",
# "placa/perno"), que quedan como texto normal.
# ---------------------------------------------------------------------------
_TOKEN_CHARS = set(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789.,'√_^{}°′"
    "αβγδεζηθικλμνξοπρστυφχψωΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩ"
)
# Vocales acentuadas / eñe: nunca aparecen en la notación matemática de este
# proyecto, solo en palabras del texto libre en español (p. ej. "flexión",
# "área"). Se incluyen en el escaneo de tokens para no cortar la palabra a
# la mitad, pero un token que las contiene jamás se considera matemático
# (ver `_es_matematico`).
_TOKEN_CHARS_ACENTUADOS = set("áéíóúñÁÉÍÓÚÑüÜ")
_TOKEN_CHARS_EXT = _TOKEN_CHARS | _TOKEN_CHARS_ACENTUADOS
_CIERRES = {"(": ")", "[": "]"}
_ABRES = {v: k for k, v in _CIERRES.items()}


def _token_izq(texto: str, i: int) -> tuple[int, int]:
    """Extremo [inicio, i) del token inmediatamente a la izquierda de la
    posición `i` (el '/'), respetando grupos balanceados y barras │·│.
    "{"/"}" quedan fuera de este balanceo: en este proyecto son solo el
    delimitador de un subíndice/superíndice ("^{6}"), ya cubierto por el
    escaneo simple vía `_TOKEN_CHARS_EXT`."""
    if i > 0 and texto[i - 1] in ")]|":
        cierre = texto[i - 1]
        if cierre == "|":
            k = texto.rfind("|", 0, i - 1)
            ini = k if k != -1 else i - 1
        else:
            abre = _ABRES[cierre]
            profundidad = 1
            k = i - 2
            while k >= 0 and profundidad:
                if texto[k] == cierre:
                    profundidad += 1
                elif texto[k] == abre:
                    profundidad -= 1
                k -= 1
            ini = k + 1
        return ini, i
    k = i
    while k > 0 and texto[k - 1] in _TOKEN_CHARS_EXT:
        k -= 1
    return k, i


def _token_der(texto: str, i: int) -> tuple[int, int]:
    """Extremo [i+1, fin) del token inmediatamente a la derecha de la
    posición `i` (el '/'), respetando grupos balanceados y barras │·│."""
    n = len(texto)
    j = i + 1
    if j < n and texto[j] in "([|":
        abre = texto[j]
        if abre == "|":
            k = texto.find("|", j + 1)
            fin = (k + 1) if k != -1 else j + 1
        else:
            cierre = _CIERRES[abre]
            profundidad = 1
            k = j + 1
            while k < n and profundidad:
                if texto[k] == abre:
                    profundidad += 1
                elif texto[k] == cierre:
                    profundidad -= 1
                k += 1
            fin = k
        return j, fin
    k = j
    while k < n and texto[k] in _TOKEN_CHARS_EXT:
        k += 1
    return j, k


def _es_matematico(token: str) -> bool:
    if not token:
        return False
    if any(c in _TOKEN_CHARS_ACENTUADOS for c in token):
        return False   # palabra en español (flexión, área...), no variable
    if token[0] in "([{|":
        return True
    if any(c.isdigit() for c in token):
        return True
    if re.search(r"[·√^_±≤≥°]", token):
        return True
    return len(token) <= 2


_GRIEGAS_TEX = {
    "φ": r"\varphi", "λ": r"\lambda", "γ": r"\gamma", "σ": r"\sigma",
    "ε": r"\varepsilon", "β": r"\beta", "μ": r"\mu", "ν": r"\nu",
    "θ": r"\theta", "α": r"\alpha", "δ": r"\delta", "Δ": r"\Delta",
    "ρ": r"\rho", "Σ": r"\Sigma", "ψ": r"\psi", "χ": r"\chi",
}


def _a_mathtext(token: str) -> str:
    """Convierte un operando (numerador/denominador) en notación compacta
    (·, √, _x, ^x, letras griegas) a mathtext, para insertarlo en \\dfrac{}{}."""
    t = token
    for a, b in _GRIEGAS_TEX.items():
        t = t.replace(a, f" {b} ")
    t = t.replace("·", r" \cdot ")
    t = re.sub(r"√\(([^()]*)\)", lambda m: r"\sqrt{" + m.group(1) + "}", t)
    t = re.sub(r"√([A-Za-zΑ-Ωα-ω0-9']+)", lambda m: r"\sqrt{" + m.group(1) + "}", t)
    t = re.sub(r"_\{([^}]+)\}", r"_{\1}", t)
    t = re.sub(r"_([A-Za-zÁÉÍÓÚÑáéíóúñ0-9]+)", r"_{\1}", t)
    t = re.sub(r"\^\{([^}]+)\}", r"^{\1}", t)
    t = re.sub(r"\^([A-Za-zÁÉÍÓÚÑáéíóúñ0-9]+)", r"^{\1}", t)
    # mathtext ignora los espacios sueltos y no espacía símbolos unicode
    # como ≤/≥/→/≈ (que sí lleva "=" o "\leq"), así que se agrega un espacio
    # fino explícito en ambos casos: entre dos tokens "de palabra" (para no
    # pegar "900.0" con "kN") y alrededor de esos símbolos de comparación.
    t = re.sub(r"\s*([≤≥≈→±])\s*", r"\\,\1\\,", t)
    t = re.sub(
        r"(?<=[0-9A-Za-zÁÉÍÓÚÑáéíóúñ}])\s+(?=[0-9A-Za-zÁÉÍÓÚÑáéíóúñ])", r"\\,", t,
    )
    return t


def _candidatos_fraccion(texto: str) -> list[tuple[int, int, str, str]]:
    """Todas las fracciones "A/B" detectadas en `texto` (ver `_es_matematico`),
    como (inicio, fin, izq, der), incluyendo posibles anidadas (p. ej. la
    "B/2" dentro de "(B/2)/|e_y|")."""
    candidatos = []
    i, n = 0, len(texto)
    while i < n:
        if texto[i] == "/":
            ini_i, fin_i = _token_izq(texto, i)
            ini_d, fin_d = _token_der(texto, i)
            izq, der = texto[ini_i:fin_i], texto[ini_d:fin_d]
            if izq and der and (_es_matematico(izq) or _es_matematico(der)):
                candidatos.append((ini_i, fin_d, izq, der))
        i += 1
    return candidatos


def _mathtext_expr(texto: str) -> str:
    """Convierte una expresión (·, √, _x, ^x, letras griegas, "A/B") a
    mathtext, anidando fracciones \\dfrac{}{} cuando corresponde — p. ej.
    "(B/2)/|e_y|" -> \\dfrac{\\dfrac{B}{2}}{|e_y|}."""
    candidatos = _candidatos_fraccion(texto)
    # Los intervalos más anchos ganan sobre los anidados que contienen.
    candidatos.sort(key=lambda c: c[1] - c[0], reverse=True)
    elegidos: list[tuple[int, int, str, str]] = []
    for c in candidatos:
        ini, fin = c[0], c[1]
        if not any(ini < e[1] and fin > e[0] for e in elegidos):
            elegidos.append(c)
    elegidos.sort(key=lambda c: c[0])

    piezas: list = []
    cursor = 0
    for ini, fin, izq, der in elegidos:
        if ini > cursor:
            piezas.append(texto[cursor:ini])
        piezas.append(("frac", izq, der))
        cursor = fin
    if cursor < len(texto):
        piezas.append(texto[cursor:])

    salida = []
    for pieza in piezas:
        if isinstance(pieza, tuple):
            _, izq, der = pieza
            # \frac (no \dfrac): estilo texto, no fuerza tamaño de display
            # completo — se mantiene proporcionado al resto del paso.
            salida.append(r"\frac{%s}{%s}" % (_mathtext_expr(izq), _mathtext_expr(der)))
        else:
            salida.append(_a_mathtext(pieza))
    return "".join(salida)


# ---------------------------------------------------------------------------
# Agrupamiento de tramos matemáticos dentro de un paso/expresión, para
# mostrarlos como ecuación aparte (numerador y denominador en renglones
# distintos, como una fracción convencional) en lugar de texto corrido con
# "/". Se clasifica palabra por palabra, en positivo: una palabra SOLO se
# considera parte de la ecuación si tiene una señal matemática clara (dígito,
# operador, mayúscula inicial, letra griega, o está en la lista de variables
# cortas en minúscula de este proyecto). Cualquier otra palabra —incluida
# cualquier palabra en español no reconocida— corta el tramo. Esto evita
# arrastrar texto libre ("de la base", "respecto del kern"...) a la ecuación,
# donde mathtext lo pegaría todo sin espacios (interpretándolo como variables
# multiplicándose entre sí).
# ---------------------------------------------------------------------------
_VARIABLES_MINUSCULAS = {
    "vu", "vc", "vn", "db", "dagg", "smin", "xcol", "ycol", "ldc", "ld",
    "bw", "bo", "bx", "by", "cx", "cy", "dx", "dy", "fy", "fc", "nu", "mu",
    "mn", "as", "ag", "ac", "bn", "bu", "jc", "gv", "si", "sc", "ip", "fs",
    "kpa",
}
# Conjunciones/preposiciones/artículos cortos: nunca son una variable suelta
# (si lo fueran, vendrían con mayúscula o alguna otra señal matemática).
_CONECTORES_CORTOS = {
    "y", "o", "u", "e", "a", "la", "el", "lo", "de", "en", "un", "es", "su",
    "al", "mi", "tu", "se", "si", "no", "le", "les", "un", "los", "las",
}


def _limpiar_token(tok: str) -> str:
    return tok.strip(".,;:()[]{}¡!¿?\"'—")


def _es_palabra_matematica(tok: str) -> bool:
    t = _limpiar_token(tok)
    if not t:
        return True    # solo puntuación: no rompe un tramo matemático
    # Señales matemáticas fuertes primero: si aparecen, es matemático aunque
    # el token también tenga una tilde (p. ej. "γ_hormigón", "W_relleno").
    if any(c.isdigit() for c in t):
        return True
    if re.search(r"[=·√^_±≤≥°≈→²³]", t):
        return True
    # El "/" solo cuenta si es una fracción de verdad (ver _es_matematico);
    # si no, es el "o" de un par de palabras en español ("mayoradas/área").
    if "/" in t and _candidatos_fraccion(t):
        return True
    if any(c in "αβγδεζηθικλμνξοπρστυφχψωΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩ" for c in t):
        return True
    if any(c in _TOKEN_CHARS_ACENTUADOS for c in t):
        return False   # palabra en español con tilde/eñe, sin otra señal
    if t[:1].isupper():
        return True     # identificador tipo "Ntotal", "FS", "Vu"...
    if t.lower() in _CONECTORES_CORTOS:
        return False    # "y", "o"... como conjunción, no como variable
    if len(t) <= 2:
        return True      # variable de una/dos letras: d, b, c, e, m, kN...
    return t.lower() in _VARIABLES_MINUSCULAS


_OPERADOR_PURO_RE = re.compile(r"^[=+\-−·/≤≥≈±^]+$")


def _bloques_ecuacion(texto: str) -> list:
    """Divide `texto` en piezas alternadas: `str` (narrativa) y tuplas
    `("eq", subtexto)` para los tramos matemáticos (ver arriba) que además
    contienen un signo "=", "/" u otro operador de comparación — así una
    unidad o símbolo suelto no arma un "bloque" de una sola palabra."""
    tokens = list(re.finditer(r"\S+", texto))
    n = len(tokens)
    es_math = [_es_palabra_matematica(t.group()) for t in tokens]
    # "Puentea" una palabra que de otro modo cortaría el tramo (p. ej.
    # "recubrimiento" en "h − recubrimiento − db/2") cuando está apretada
    # entre dos operadores puros — ahí casi seguro es un nombre de variable
    # escrito como palabra, no texto libre.
    for idx in range(1, n - 1):
        if not es_math[idx] and _OPERADOR_PURO_RE.match(tokens[idx - 1].group()) \
                and _OPERADOR_PURO_RE.match(tokens[idx + 1].group()):
            es_math[idx] = True

    piezas: list = []
    cursor = 0
    i = 0
    while i < n:
        if es_math[i]:
            j = i
            while j < n and es_math[j]:
                j += 1
            # No dejar un "(" sin cerrar colgando en el bloque: p. ej.
            # "... = 486.15 kN (N_total del paso previo" — el paréntesis
            # abre acá pero cierra recién en la narrativa que sigue.
            k = j
            while k > i + 1 and texto[tokens[i].start():tokens[k - 1].end()].count("(") \
                    > texto[tokens[i].start():tokens[k - 1].end()].count(")"):
                k -= 1
            ini, fin = tokens[i].start(), tokens[k - 1].end()
            sub = texto[ini:fin]
            if (k - i) >= 2 and re.search(r"[=/≥≤≈]", sub):
                if ini > cursor:
                    piezas.append(texto[cursor:ini])
                piezas.append(("eq", sub))
                cursor = fin
            i = j
        else:
            i += 1
    if cursor < len(texto):
        piezas.append(texto[cursor:])
    return piezas


def marcar(texto: str, estilo_base: str = "form") -> list[Run]:
    """Convierte una cadena con marcado `_x`, `_{xx}`, `^x`, `^{xx}` en runs,
    aplicando antes el diccionario de símbolos compactos. En fórmulas y pasos
    ("form"/"devel"), los tramos que son una ecuación (ver `_bloques_ecuacion`)
    y contienen una fracción real ("A/B") se marcan con `Run.tex` +
    `bloque=True` para renderizarse como ecuación apilada (numerador/
    denominador en renglones distintos). Un tramo matemático SIN fracción
    (p. ej. "N_total = N + W_base = 1394.5 kN") no necesita apilarse: queda
    como texto normal con sub/superíndices, del mismo tamaño que el resto
    del paso — evita que cada paso aritmético se vuelva una imagen aparte."""
    texto = _aplicar_simbolos(texto)
    runs: list[Run] = []
    piezas = _bloques_ecuacion(texto) if estilo_base in ("form", "devel") else [texto]
    for pieza in piezas:
        if isinstance(pieza, tuple):
            _, sub = pieza
            mathtext_expr = _mathtext_expr(sub)
            if r"\frac{" in mathtext_expr:
                # `texto` queda "limpio" (subíndices ya resueltos) para el
                # uso en texto plano / UI; `tex` es la ecuación para el PDF.
                texto_plano = texto_de_runs(_marcar_subsup(sub, estilo_base))
                runs.append(Run(texto_plano, estilo_base, tex=(mathtext_expr,), bloque=True))
            else:
                runs += _marcar_subsup(sub, estilo_base)
        else:
            runs += _marcar_subsup(pieza, estilo_base)
    return runs


def texto_de_runs(runs: list[Run]) -> str:
    """Aplana runs a texto plano, convirtiendo subíndices numéricos a Unicode
    y dejando el resto en línea (para el PDF)."""
    out = []
    for r in runs:
        if r.estilo == "sub" and r.texto.isdigit():
            out.append("".join(_SUB[int(c)] for c in r.texto))
        elif r.estilo == "sup" and r.texto == "2":
            out.append("²")
        elif r.estilo == "sup" and r.texto == "3":
            out.append("³")
        elif r.estilo == "sub":
            out.append(r.texto)   # subíndice de letras: en línea
        else:
            out.append(r.texto)
    return "".join(out)


# ===========================================================================
# Agrupamiento por tipo de verificación
# ===========================================================================
@dataclass
class GrupoVerificacion:
    nombre: str
    gobernante: Verificacion
    casos: list[Verificacion] = field(default_factory=list)

    @property
    def verifica(self) -> bool:
        return all(v.estado is Estado.VERIFICA for v in self.casos)

    @property
    def aprovechamiento(self) -> float:
        return self.gobernante.aprovechamiento


def _agrupar(verifs: list[Verificacion]) -> list[GrupoVerificacion]:
    """Agrupa por nombre de chequeo, tomando como gobernante el de mayor
    aprovechamiento (o el peor estado). Conserva el orden de aparición."""
    orden: list[str] = []
    por_nombre: dict[str, list[Verificacion]] = {}
    for v in verifs:
        if v.nombre not in por_nombre:
            por_nombre[v.nombre] = []
            orden.append(v.nombre)
        por_nombre[v.nombre].append(v)

    grupos = []
    for nombre in orden:
        casos = por_nombre[nombre]
        gob = max(casos, key=lambda v: (v.estado is Estado.NO_VERIFICA, v.aprovechamiento))
        grupos.append(GrupoVerificacion(nombre, gob, casos))
    return grupos


# ===========================================================================
# Combinaciones críticas
# ===========================================================================
def _criticas(combos: list[Combinacion]) -> dict:
    """Pésima en compresión (máx N) y en tracción (mín N) para servicio y últimas."""
    res = {}
    for etiqueta, filtro in (("servicio", lambda c: c.es_servicio),
                             ("ultima", lambda c: c.es_ultima)):
        grupo = [c for c in combos if filtro(c)]
        if not grupo:
            res[etiqueta] = None
            continue
        res[etiqueta] = {
            "compresion": max(grupo, key=lambda c: c.N),
            "traccion": min(grupo, key=lambda c: c.N),
        }
    return res


# ===========================================================================
# Recomendaciones para verificaciones que no cumplen
# ===========================================================================
_RECOMENDACIONES = [
    ("Capacidad portante", "Aumentar el área de la base (B×L) o revisar/mejorar la "
     "capacidad portante admisible del suelo."),
    # La estabilidad al vuelco bajo cargas MAYORADAS (B.0) es la condición de que
    # la resultante de TODAS las cargas verticales (axial de columna + peso propio
    # estabilizante) caiga dentro de la planta. Debe ir ANTES de "Vuelco" (matcheo
    # por substring): A.3 (servicio) exige además el margen FS ≥ FS_vuelco, así que
    # sus recomendaciones no son idénticas.
    ("Estabilidad al vuelco", "Ampliar las dimensiones EN PLANTA (L y/o B) en la "
     "dirección de la excentricidad, o reducir la excentricidad de las cargas de "
     "columna (menor M/V, o columna más centrada). El chequeo ya computa el peso "
     "propio estabilizante (base + relleno + tronco): aumentar el canto o el "
     "relleno suma peso estabilizante, pero también agranda el brazo V·h del corte "
     "de columna, por lo que su efecto neto depende del caso — el recurso más "
     "directo son las dimensiones en planta. El margen de seguridad al vuelco "
     "(FS ≥ FS_vuelco) se exige en servicio (A.3)."),
    ("Vuelco", "Aumentar las dimensiones de la base (mayor brazo estabilizante) o el "
     "peso propio; reducir la excentricidad de las cargas."),
    ("Deslizamiento", "Aumentar Df para movilizar empuje pasivo, prever un dentellón, "
     "o aumentar la carga vertical permanente."),
    ("Despegue", "Aumentar las dimensiones de la base para que la resultante caiga "
     "dentro del núcleo central (tercio medio)."),
    ("Asentamiento", "Aumentar el área de la base para reducir la presión, mejorar el "
     "suelo, o revisar el límite admisible adoptado."),
    ("Altura útil", "Aumentar el canto h de la base."),
    ("Recubrimiento", "Aumentar el recubrimiento adoptado hasta el mínimo reglamentario."),
    ("Corte en una dirección", "Aumentar el canto h de la base (mayor altura útil d)."),
    ("Punzonado", "Aumentar el canto h (mayor d y perímetro), o aumentar la sección de "
     "la columna; como último recurso, armadura de punzonado."),
    ("Flexión", "Aumentar el canto h o f′c, o incrementar la armadura de flexión."),
    ("Anclaje", "Usar barras de menor diámetro, disponer ganchos normales, o aumentar "
     "la dimensión de la base en voladizo."),
    ("Aplastamiento", "Aumentar la sección de la columna o la resistencia f′c del "
     "hormigón de columna/base."),
    ("Corte por fricción", "Aumentar la armadura de espera que cruza la junta, o rugosar "
     "la superficie de contacto (mayor μ)."),
    ("Separación máxima", "Aumentar el número de barras (menor separación)."),
    ("Separación mínima", "Reducir el número de barras o usar mayor diámetro (más "
     "separación libre)."),
    ("Cuantía mínima de armadura longitudinal (tronco)", "Agregar barras o aumentar "
     "el diámetro de la armadura longitudinal del tronco."),
    ("Cuantía máxima de armadura longitudinal (tronco)", "Reducir el número de "
     "barras/diámetro del tronco o aumentar su sección."),
    ("Cantidad mínima de barras longitudinales (tronco)", "Disponer al menos 4 "
     "barras longitudinales en el tronco (estribos rectangulares)."),
    ("Separación mínima de armadura longitudinal (tronco)", "Reducir el número de "
     "barras del tronco o usar mayor diámetro de sección."),
    ("Separación de estribos (tronco)", "Reducir la separación de estribos del "
     "tronco, o cargar su diámetro/separación si no se cargaron."),
    ("Empalme espera-tronco", "Aumentar la altura del tronco, reducir el diámetro "
     "de barra, o disponer ganchos en el empalme."),
    ("Flexocompresión biaxial (tronco)", "Aumentar la sección del tronco/columna, "
     "incrementar su armadura longitudinal, o reducir la excentricidad de carga."),
    ("Esbeltez del tronco", "Reducir la altura libre del tronco o arriostrarlo "
     "(menor factor de longitud efectiva k)."),
    ("pedestal de hormigón simple", "Armar el tronco con barras longitudinales y "
     "estribos, o reducir su altura/excentricidad de carga."),
]


def recomendacion(nombre_check: str) -> str:
    for clave, texto in _RECOMENDACIONES:
        if clave.lower() in nombre_check.lower():
            return texto
    return "Revisar las dimensiones o materiales del elemento."


# ===========================================================================
# Informe
# ===========================================================================
@dataclass
class Informe:
    resultado: object
    grupos_servicio: list[GrupoVerificacion]
    grupos_ultima: list[GrupoVerificacion]
    criticas: dict
    fallas: list[GrupoVerificacion]

    @property
    def verifica(self) -> bool:
        return self.resultado.verifica


def construir_informe(rz) -> Informe:
    grupos_serv = _agrupar(rz.verif_servicio)
    grupos_ult = _agrupar(rz.verif_ultima)
    fallas = [g for g in (grupos_serv + grupos_ult) if not g.verifica]
    return Informe(
        resultado=rz,
        grupos_servicio=grupos_serv,
        grupos_ultima=grupos_ult,
        criticas=_criticas(rz.combinaciones),
        fallas=fallas,
    )


# ===========================================================================
# Segmentos para renderizar: (estilo_parrafo, [Run, ...])
# ===========================================================================
def _t(texto: str, estilo: str = "normal") -> list[Run]:
    return [Run(texto, estilo)]


def _badge(verifica: bool) -> Run:
    return Run("  VERIFICA  " if verifica else "  NO VERIFICA  ",
               "badge_ok" if verifica else "badge_fail")


def _fmt(x: float) -> str:
    if x == float("inf"):
        return "∞"
    return f"{x:.4g}"


def _combo_linea(prefijo: str, combo, resaltar: str) -> tuple[str, list[Run]]:
    runs = [Run(prefijo, "muted"),
            Run(combo.nombre, "dato"),
            Run(f"    N = {_a_ton(combo.N):.2f} Ton", resaltar)]
    if abs(combo.Vx) > 1e-6 or abs(combo.Vy) > 1e-6:
        runs.append(Run(
            f"   V = ({_a_ton(combo.Vx):.2f}, {_a_ton(combo.Vy):.2f}) Ton", "muted"))
    if abs(combo.Mx) > 1e-6 or abs(combo.My) > 1e-6:
        runs.append(Run(
            f"   M = ({_a_tonm(combo.Mx):.2f}, {_a_tonm(combo.My):.2f}) Ton·m", "muted"))
    return ("dato", runs)


def _card_grupo(g: GrupoVerificacion) -> list[tuple[str, list[Run]]]:
    v = g.gobernante
    ok = g.verifica
    segs: list[tuple[str, list[Run]]] = []
    # Encabezado del chequeo con badge y aprovechamiento.
    enc = [_badge(ok), Run("  ", "normal")]
    enc += marcar(g.nombre, "checkname")
    uso = "" if v.aprovechamiento == float("inf") else f"   —   uso {v.aprovechamiento*100:.1f}%"
    if uso:
        enc.append(Run(uso, "ok" if ok else "fail"))
    segs.append(("check", enc))
    # Combinación gobernante.
    if v.combinacion:
        segs.append(("indent", [Run("Gobierna: ", "muted"), Run(v.combinacion, "dato")]))
    # Demanda ≤ capacidad.
    demanda, unidad = _valor_unidad_ton(v.demanda, v.unidad)
    capacidad, _ = _valor_unidad_ton(v.capacidad, v.unidad)
    segs.append(("indent", [
        Run("demanda ", "muted"), Run(f"{_fmt(demanda)} {unidad}", "dato"),
        Run("   ≤   ", "normal"),
        Run("capacidad ", "muted"), Run(f"{_fmt(capacidad)} {unidad}", "dato"),
    ]))
    # Desarrollo: paso a paso si está disponible; si no, el detalle breve.
    if v.pasos:
        segs.append(("indent", [Run("Cálculo detallado:", "muted")]))
        n_paso = 0
        for paso in v.pasos:
            paso = _kn_a_ton_texto(paso)
            if paso.startswith(("—", " ")):
                # Encabezado de sub-bloque o línea de continuación: sin numerar.
                segs.append(("paso", marcar(paso.strip(), "devel")))
            else:
                n_paso += 1
                segs.append(("paso", [Run(f"{n_paso}. ", "paso_num")]
                             + marcar(paso, "devel")))
    elif v.detalle:
        segs.append(("indent", [Run("Desarrollo: ", "muted")]
                     + marcar(_kn_a_ton_texto(v.detalle), "devel")))
    # Fundamento normativo.
    r = v.referencia
    segs.append(("indent", [Run("Fundamento: ", "muted"),
                            Run(f"{r.reglamento} — {r.articulo}", "ref")]))
    if r.expresion:
        runs_expr = ([Run(r.expresion, "form", tex=r.expresion_tex, bloque=True)]
                     if r.expresion_tex else marcar(r.expresion, "form"))
        segs.append(("indent", [Run("Expresión: ", "muted")] + runs_expr))
    segs.append(("espacio", []))
    return segs


def _texto_excentricidad(base, col) -> str:
    """Frase que describe la excentricidad de la columna respecto del centro
    de la base (medianera/esquina), vacía si la columna está centrada."""
    if not col.excentrica:
        return ""
    lados = []
    if col.pos_x != 0.0:
        lados.append("+x" if col.pos_x > 0 else "-x")
    if col.pos_y != 0.0:
        lados.append("+y" if col.pos_y > 0 else "-y")
    tipo = "esquina" if len(lados) == 2 else "lado"
    dist_borde = min(
        (base.L / 2.0 - col.cara_x_pos if "+x" in lados else
         col.cara_x_neg + base.L / 2.0 if "-x" in lados else float("inf")),
        (base.B / 2.0 - col.cara_y_pos if "+y" in lados else
         col.cara_y_neg + base.B / 2.0 if "-y" in lados else float("inf")),
    )
    return (
        f" · excéntrica hacia {'/'.join(lados)} ({tipo}), "
        f"{dist_borde*1000:.0f} mm al borde"
    )


def _encabezado(titulo: str, verifica: bool) -> list[tuple[str, list[Run]]]:
    return [
        ("titulo", _t(f"INFORME DE CÁLCULO — {titulo}")),
        ("subtitulo", _t("Reglamento CIRSOC 201-2025 · unidades Ton, m, kPa, MPa")),
        ("estado", [_badge(verifica)]),
        ("espacio", []),
    ]


def _linea_materiales(horm, acero, suelo) -> list[Run]:
    linea = _t(f"Hormigón {horm.nombre} · Acero {acero.nombre}   |   ", "normal")
    if suelo.q_adm is not None:
        linea += _t(f"q_adm {suelo.q_adm:g} kPa", "normal")
    else:
        linea += _t(f"c {suelo.cohesion:g} kPa · φ {suelo.phi:g}°", "normal")
    return linea


# ===========================================================================
# Símbolos y variables — referencia para leer el desarrollo simbólico de
# cada demostración (paso a paso) que sigue en el informe. Se muestra una
# única vez, agrupada por tema, en vez de repetirla en cada verificación
# (cuyos `pasos` ya definen en el propio texto los símbolos que introducen,
# pero sin un glosario consolidado al que volver).
# ===========================================================================
_GLOSARIO: list[tuple[str, list[tuple[str, str]]]] = [
    ("Geometría de la fundación", [
        ("L, B", "lados en planta de la base, direcciones x e y [m]"),
        ("h", "altura (espesor) de la base [m]"),
        ("Df", "profundidad de fundación, desde el terreno natural (NTN) "
               "hasta el fondo de la base [m]"),
        ("bx, by", "lados de la sección de columna/tronco, direcciones x e y [m]"),
        ("d", "altura útil de la sección (desde la fibra comprimida extrema "
              "hasta el baricentro de la armadura traccionada) [m ó mm]"),
        ("recub / d′", "recubrimiento de hormigón de la armadura [m ó mm]"),
        ("db", "diámetro de la barra de armadura considerada [m ó mm]"),
        ("d_agg", "tamaño máximo nominal del agregado grueso [m]"),
    ]),
    ("Materiales", [
        ("f'c", "resistencia especificada a compresión del hormigón [MPa]"),
        ("fy", "tensión de fluencia del acero de armadura [MPa]"),
        ("Es", "módulo de elasticidad del acero (armadura) o del suelo "
               "(asentamientos), según el contexto [MPa]"),
        ("β1", "factor del bloque rectangular equivalente de tensiones "
               "(Tabla 22.2.2.4.3), función de f'c"),
        ("εt", "deformación específica del acero traccionado más alejado, "
               "para verificar que la sección esté controlada por tracción"),
    ]),
    ("Solicitaciones (esfuerzos en el arranque de columna)", [
        ("N", "esfuerzo axial (+ compresión, − tracción/levantamiento) [kN]"),
        ("Vx, Vy", "esfuerzos de corte según x e y [kN]"),
        ("Mx, My", "momentos flectores según x e y [kN·m]"),
        ("Mu, Vu, Nu", "momento, corte y axial MAYORADOS (combinación última) "
                       "usados en las verificaciones estructurales (Bloque B/C)"),
        ("qu(x,y) / σmax", "presión de contacto suelo-base, de servicio o "
                           "mayorada según el bloque [kPa]"),
        ("γD·W", "peso de la base y el relleno, con el factor de la carga "
                 "permanente de la combinación; se descuenta de la presión de "
                 "contacto para obtener la presión neta que flexiona la base [kN]"),
        ("e", "excentricidad de la resultante respecto del centro de la "
              "base, = M/N [m]"),
    ]),
    ("Resistencia estructural (Bloque B/C, CIRSOC 201-2025)", [
        ("φ (resistencia)", "factor de reducción de resistencia (φMn, φVn, "
                            "etc.) — no confundir con el φ de ángulo de "
                            "fricción del suelo, Bloque A"),
        ("As, As_req, As_min, As_adopt",
         "área de armadura: necesaria por resistencia, mínima reglamentaria "
         "y finalmente adoptada [mm²]"),
        ("ρ", "cuantía de armadura, = As/(b·d)"),
        ("Rn", "resistencia unitaria requerida, = Mu/(φ·b·d²) [MPa]"),
        ("Mn, Vn, Bn", "resistencia nominal a flexión, corte y punzonado, "
                       "respectivamente, antes de aplicar φ"),
        ("Ag, Ac", "área bruta y área del núcleo de hormigón, respectivamente [mm²]"),
        ("bo", "perímetro crítico de punzonado [mm]"),
        ("Jc, γv", "módulo de inercia polar y fracción del momento "
                   "transferida por corte excéntrico en punzonado (art. 8.4.4)"),
        ("λs", "factor de tamaño en corte/punzonado (art. 22.5.5.1.3)"),
        ("ld, ldh, ldc", "longitud de anclaje: recta en tracción, con gancho "
                         "estándar a 90° en tracción, y en compresión [mm]"),
        ("patilla", "altura de la patilla del gancho estándar a 90°, = 12·db "
                    "(art. 25.3.1) [mm]"),
        ("s", "separación entre ejes de barras consecutivas [mm]"),
    ]),
    ("Geotecnia (Bloque A, cargas de servicio)", [
        ("q_adm", "tensión admisible del suelo [kPa]"),
        ("γ", "peso específico del suelo [kN/m³]"),
        ("c", "cohesión del suelo [kPa]"),
        ("φ (suelo)", "ángulo de fricción interna del suelo [°] — no "
                      "confundir con el φ de reducción de resistencia del "
                      "Bloque B/C"),
        ("δ", "ángulo de fricción base-suelo, para deslizamiento [°]"),
        ("FS", "factor de seguridad exigido para el chequeo geotécnico "
              "correspondiente (capacidad, vuelco, deslizamiento)"),
    ]),
]


def _seccion_simbolos() -> list[tuple[str, list[Run]]]:
    S: list[tuple[str, list[Run]]] = [
        ("seccion", _t("Símbolos y variables")),
        ("indent", _t(
            "Referencia de la notación usada en el desarrollo simbólico de "
            "cada verificación ('Cálculo detallado') más adelante en este "
            "informe.", "muted")),
    ]
    for titulo_grupo, entradas in _GLOSARIO:
        S.append(("sub", _t(titulo_grupo)))
        for simbolo, descripcion in entradas:
            S.append(("indent", marcar(f"{simbolo}: {descripcion}.", "normal")))
    S.append(("espacio", []))
    return S


def _seccion_criticas(inf: Informe) -> list[tuple[str, list[Run]]]:
    S: list[tuple[str, list[Run]]] = [("seccion", _t("Combinaciones críticas"))]
    for etiq, titulo in (("servicio", "Servicio"), ("ultima", "Últimas")):
        crit = inf.criticas.get(etiq)
        if not crit:
            continue
        S.append(("sub", _t(titulo)))
        comp, trac = crit["compresion"], crit["traccion"]
        S.append(_combo_linea("Pésima en compresión:  ", comp, "compresion"))
        if trac.N < -1e-6:
            S.append(_combo_linea("Pésima en tracción:      ", trac, "traccion"))
        else:
            S.append(_combo_linea("Mínima compresión:      ", trac, "muted"))
    S.append(("espacio", []))
    return S


def _seccion_hipotesis(inf: Informe) -> list[tuple[str, list[Run]]]:
    """Hipótesis de carga ingresadas por el usuario (una por tipo de acción,
    D/L/Lr/W/E/S/R/H/F/T), previas a la generación automática de
    combinaciones. Ausente si el cálculo no vino de ese camino (p. ej.
    solicitaciones cargadas directamente sin pasar por hipótesis)."""
    hipotesis = inf.resultado.entrada.get("hipotesis")
    S: list[tuple[str, list[Run]]] = [("seccion", _t("Hipótesis de carga"))]
    if not hipotesis:
        S.append(("indent", _t(
            "No se cargaron hipótesis de carga por tipo de acción (solicitación "
            "ingresada directamente).", "muted")))
        S.append(("espacio", []))
        return S
    for h in hipotesis:
        runs = [Run(f"{h.nombre}", "dato"),
                Run(f"   [{h.tipo.value} — {h.tipo.etiqueta}]", "muted"),
                Run(f"    N = {_a_ton(h.solic.N):.2f} Ton", "normal")]
        if abs(h.solic.Vx) > 1e-6 or abs(h.solic.Vy) > 1e-6:
            runs.append(Run(
                f"   V = ({_a_ton(h.solic.Vx):.2f}, {_a_ton(h.solic.Vy):.2f}) Ton", "muted"))
        if abs(h.solic.Mx) > 1e-6 or abs(h.solic.My) > 1e-6:
            runs.append(Run(
                f"   M = ({_a_tonm(h.solic.Mx):.2f}, {_a_tonm(h.solic.My):.2f}) Ton·m",
                "muted"))
        S.append(("dato", runs))
    S.append(("espacio", []))
    return S


def _seccion_combinaciones(inf: Informe) -> list[tuple[str, list[Run]]]:
    """Listado completo de las combinaciones de carga generadas a partir de
    las hipótesis (CIRSOC 101-2025 art. 2.3.2 para últimas, ASD para servicio) — a
    diferencia de "Combinaciones críticas", que solo muestra las dos
    envolventes por plano."""
    combos = inf.resultado.combinaciones
    S: list[tuple[str, list[Run]]] = [("seccion", _t("Combinaciones generadas"))]
    if not combos:
        S.append(("indent", _t("No hay combinaciones registradas.", "muted")))
        S.append(("espacio", []))
        return S
    for etiq, titulo in (("servicio", "Servicio"), ("ultima", "Últimas")):
        grupo = [c for c in combos if
                 (c.es_servicio if etiq == "servicio" else c.es_ultima)]
        if not grupo:
            continue
        S.append(("sub", _t(f"{titulo} ({len(grupo)})")))
        for combo in grupo:
            S.append(_combo_linea("", combo, "normal"))
    S.append(("espacio", []))
    return S


def _seccion_fallas(inf: Informe) -> list[tuple[str, list[Run]]]:
    S: list[tuple[str, list[Run]]] = [("seccion", _t("Verificaciones que no cumplen"))]
    if not inf.fallas:
        S.append(("indent", [Run("Todas las verificaciones cumplen.  ", "ok"),
                             _badge(True)]))
    else:
        for g in inf.fallas:
            v = g.gobernante
            enc = [_badge(False), Run("  ", "normal")] + marcar(g.nombre, "checkname")
            S.append(("check", enc))
            demanda, unidad = _valor_unidad_ton(v.demanda, v.unidad)
            capacidad, _ = _valor_unidad_ton(v.capacidad, v.unidad)
            S.append(("indent", [
                Run("demanda ", "muted"), Run(f"{_fmt(demanda)} {unidad}", "fail"),
                Run("  >  ", "fail"),
                Run("capacidad ", "muted"), Run(f"{_fmt(capacidad)} {unidad}", "fail"),
                Run(f"   (uso {v.aprovechamiento*100:.0f}%)", "fail")
                if v.aprovechamiento != float("inf") else Run("", "normal"),
            ]))
            if v.combinacion:
                S.append(("indent", [Run("Gobierna: ", "muted"), Run(v.combinacion, "dato")]))
            S.append(("reco", [Run("→ Recomendación: ", "reco_h"),
                               Run(recomendacion(g.nombre), "reco")]))
            S.append(("espacio", []))
    S.append(("espacio", []))
    return S


def _es_bloque_c(g: GrupoVerificacion) -> bool:
    """Bloque C: verificaciones del tronco de columna, identificadas por el
    prefijo "C." del nombre del chequeo (ver `fundar/calculo/estructural.py`
    y `combinada.py`, p. ej. "C.7 Flexocompresión biaxial (tronco)")."""
    return g.nombre.lstrip().startswith("C.")


def _seccion_detalle(inf: Informe) -> list[tuple[str, list[Run]]]:
    grupos_b = [g for g in inf.grupos_ultima if not _es_bloque_c(g)]
    grupos_c = [g for g in inf.grupos_ultima if _es_bloque_c(g)]

    S: list[tuple[str, list[Run]]] = [
        ("seccion", _t("Verificaciones geotécnicas — cargas de servicio (Bloque A)")),
    ]
    for g in inf.grupos_servicio:
        S += _card_grupo(g)
    S.append(("seccion", _t("Verificaciones estructurales — cargas últimas (Bloque B)")))
    for g in grupos_b:
        S += _card_grupo(g)
    if grupos_c:
        S.append(("seccion", _t(
            "Verificaciones del tronco de columna — cargas últimas (Bloque C)")))
        for g in grupos_c:
            S += _card_grupo(g)
    return S


def segmentos(inf: Informe) -> list[tuple[str, list[Run]]]:
    rz = inf.resultado
    e = rz.entrada
    base, col = e["base"], e["columna"]
    horm, acero, suelo = e["hormigon"], e["acero"], e["suelo"]
    S = _encabezado(rz.titulo, inf.verifica)

    # Datos.
    S.append(("seccion", _t("Datos")))
    S.append(("indent", _t(
        f"Base {base.L:g}×{base.B:g}×{base.h:g} m · Df {base.Df:g} m · "
        f"recub {base.recubrimiento*1000:.0f} mm   |   Columna {col.bx:g}×{col.by:g} m"
        f"{_texto_excentricidad(base, col)}",
        "normal")))
    S.append(("indent", _linea_materiales(horm, acero, suelo)))
    S.append(("espacio", []))

    S += _seccion_hipotesis(inf)
    S += _seccion_combinaciones(inf)
    S += _seccion_simbolos()
    S += _seccion_criticas(inf)
    S += _seccion_fallas(inf)
    S += _seccion_detalle(inf)

    # Armaduras.
    a = rz.armaduras
    S.append(("seccion", _t("Armaduras adoptadas")))
    S.append(("indent", marcar(
        f"Dirección x (ancho B={base.B:g} m): As = {a['As_x']:.0f} mm² "
        f"→ {a['n_barras_x']} barras, s = {a['separacion_x']*1000:.0f} mm", "normal")))
    S.append(("indent", marcar(
        f"Dirección y (ancho L={base.L:g} m): As = {a['As_y']:.0f} mm² "
        f"→ {a['n_barras_y']} barras, s = {a['separacion_y']*1000:.0f} mm", "normal")))
    if a.get("As_x_top", 0.0) > 0.0:
        S.append(("indent", marcar(
            f"Armadura superior, dirección x (ancho "
            f"B={base.B:g} m): As = {a['As_x_top']:.0f} mm² → "
            f"{a['n_barras_x_top']} barras, s = {a['separacion_x_top']*1000:.0f} mm",
            "normal")))
    if a.get("As_y_top", 0.0) > 0.0:
        S.append(("indent", marcar(
            f"Armadura superior, dirección y (ancho "
            f"L={base.L:g} m): As = {a['As_y_top']:.0f} mm² → "
            f"{a['n_barras_y_top']} barras, s = {a['separacion_y_top']*1000:.0f} mm",
            "normal")))
    S.append(("indent", marcar(
        f"Armadura de espera (dowels): As = {a['espera']:.0f} mm² (la mayor entre 0.005·Ag, art. "
        "16.3.4.1, y la que piden el corte por fricción y la tracción)", "normal")))
    if "ldh" in a and "patilla" in a:
        origen_pat = ("adoptada" if a.get("patilla_inferior_manual") else "12·db, art. 25.3.1")
        S.append(("indent", marcar(
            f"Gancho estándar a 90° (si la barra recta no ancla, art. 25.4.3): "
            f"ldh = {a['ldh']*1000:.0f} mm, altura de patilla inferior = "
            f"{a['patilla']*1000:.0f} mm ({origen_pat})", "normal")))
    if a.get("patilla_top"):
        S.append(("indent", marcar(
            f"Armadura superior con gancho a 90°: altura de patilla adoptada = "
            f"{a['patilla_top']*1000:.0f} mm", "normal")))
    if rz.franja is not None:
        f_ = rz.franja
        S.append(("indent", _t(
            f"Base rectangular — franja central (art. 13.3.3.3), dir. corta {f_.direccion_corta}: "
            f"β={f_.beta:.2f}, γs={f_.gamma_s:.2f} → banda {f_.As_banda:.0f} mm² / "
            f"resto {f_.As_resto:.0f} mm²", "normal")))
    return S


# ===========================================================================
# Segmentos — base combinada (N columnas alineadas, ver
# `fundar.calculo.combinada`). Comparte con `segmentos()` el encabezado,
# "Combinaciones críticas", "Verificaciones que no cumplen" y el detalle de
# verificaciones (`_encabezado`/`_seccion_criticas`/`_seccion_fallas`/
# `_seccion_detalle`); solo difieren "Datos" y "Armaduras adoptadas", que
# dependen de la geometría propia de N columnas en vez de una sola.
# ===========================================================================
def segmentos_combinada(inf: Informe) -> list[tuple[str, list[Run]]]:
    rc = inf.resultado
    e = rc.entrada
    base, columnas = e["base"], e["columnas"]
    horm, acero, suelo = e["hormigon"], e["acero"], e["suelo"]
    S = _encabezado(rc.titulo, inf.verifica)

    # Datos.
    S.append(("seccion", _t("Datos")))
    S.append(("indent", _t(
        f"Base combinada {base.L:g}×{base.B:g}×{base.h:g} m · Df {base.Df:g} m · "
        f"recub {base.recubrimiento*1000:.0f} mm   |   {len(columnas)} columnas",
        "normal")))
    for i, col in enumerate(columnas, start=1):
        S.append(("indent", _t(
            f"Columna {i}: {col.bx:g}×{col.by:g} m, pos_x={col.pos_x:g} m, "
            f"pos_y={col.pos_y:g} m{_texto_excentricidad(base, col)}",
            "normal")))
    S.append(("indent", _linea_materiales(horm, acero, suelo)))
    S.append(("espacio", []))

    S += _seccion_simbolos()
    S += _seccion_criticas(inf)
    S += _seccion_fallas(inf)
    S += _seccion_detalle(inf)

    # Armaduras.
    a = rc.armaduras
    S.append(("seccion", _t("Armaduras adoptadas")))
    for i, col in enumerate(columnas):
        S.append(("indent", marcar(
            f"Columna {i+1} — transversal (franja tributaria "
            f"{a['trib'][i]:.2f} m): As = {a['As_y'][i]:.0f} mm² → "
            f"{a['n_barras_y'][i]} barras, s = {a['separacion_y'][i]*1000:.0f} mm; "
            f"espera As = {a['espera'][i]:.0f} mm²", "normal")))
    S.append(("indent", marcar(
        f"Longitudinal, capa superior (entre columnas, ancho B={base.B:g} m): "
        f"As = {a['As_x_top']:.0f} mm² → {a['n_barras_top']} barras, "
        f"s = {a['separacion_top']*1000:.0f} mm", "normal")))
    S.append(("indent", marcar(
        f"Longitudinal, capa inferior (bajo las columnas y voladizos, ancho B={base.B:g} m): "
        f"As = {a['As_x_bot']:.0f} mm² → {a['n_barras_bot']} barras, "
        f"s = {a['separacion_bot']*1000:.0f} mm", "normal")))
    if "ldh" in a and "patilla" in a:
        S.append(("indent", marcar(
            f"Gancho estándar a 90° (si la barra recta no ancla, art. 25.4.3): "
            f"ldh = {a['ldh']*1000:.0f} mm, altura de patilla = "
            f"{a['patilla']*1000:.0f} mm (12·db, art. 25.3.1)", "normal")))
    return S


def texto_plano(inf: Informe, fn_segmentos=segmentos) -> str:
    """Versión en texto plano del informe (para el PDF).

    fn_segmentos: `segmentos` (zapata aislada, por defecto) o
        `segmentos_combinada` (base combinada de N columnas)."""
    indent = {"titulo": "", "subtitulo": "", "estado": "", "seccion": "\n",
              "sub": "  ", "indent": "    ", "dato": "    ", "check": "  ",
              "reco": "      ", "paso": "      ", "espacio": "", "normal": ""}
    lineas = []
    for estilo, runs in fn_segmentos(inf):
        if estilo == "espacio":
            lineas.append("")
            continue
        texto = texto_de_runs(runs)
        pre = indent.get(estilo, "")
        if estilo == "seccion":
            lineas.append("")
            lineas.append("=" * 76)
            lineas.append(texto)
            lineas.append("-" * 76)
        elif estilo == "titulo":
            lineas.append("=" * 76)
            lineas.append(texto)
            lineas.append("=" * 76)
        else:
            lineas.append(pre + texto)
    return "\n".join(lineas)
