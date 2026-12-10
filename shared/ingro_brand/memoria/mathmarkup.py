"""
Marcado matematico ligero para las formulas de la memoria.

Un lenguaje minimo (estilo LaTeX) que permite escribir formulas y unidades y
renderizarlas de dos formas:

  - `parse(s)`     -> arbol de nodos, que la GUI dibuja en un Canvas con
                      fracciones reales, superindices y subindices.
  - `to_plain(s)`  -> texto plano legible (para exportar la memoria a .txt).

Sintaxis:
    \\frac{num}{den}   fraccion (numerador sobre denominador)
    x^{exp}           superindice   (tambien x^e para un solo caracter)
    x_{sub}           subindice     (tambien x_s)
    \\sqrt{arg}        raiz cuadrada
    ·                 producto

Este modulo es puro (sin tkinter) para no acoplar el nucleo a la interfaz.

Nodos: ('text', s) | ('row', [nodos]) | ('sup', base, exp) |
       ('sub', base, sub) | ('frac', num, den) | ('sqrt', arg)
"""

from __future__ import annotations


# ------------------------------------------------------------- constructores
def sup(base: str, exp: str) -> str:
    """Superindice: base^{exp}."""
    return base + "^{" + exp + "}"


def sub(base: str, s: str) -> str:
    """Subindice: base_{s}."""
    return base + "_{" + s + "}"


def frac(num: str, den: str) -> str:
    """Fraccion: \\frac{num}{den}."""
    return "\\frac{" + num + "}{" + den + "}"


def sqrt(arg: str) -> str:
    """Raiz cuadrada: \\sqrt{arg}."""
    return "\\sqrt{" + arg + "}"


# ------------------------------------------------------------------- parser
def parse(s: str) -> list:
    """Convierte el marcado en una lista de nodos (una fila horizontal)."""
    items, _ = _seq(s, 0)
    return items


def _seq(s: str, i: int):
    items = []
    n = len(s)
    while i < n and s[i] != "}":
        node, i = _token(s, i)
        while i < n and s[i] in "^_":
            op = s[i]
            arg, i = _token(s, i + 1)
            node = ("sup" if op == "^" else "sub", node, arg)
        items.append(node)
    return items, i


def _token(s: str, i: int):
    n = len(s)
    c = s[i]
    if c == "{":
        items, j = _seq(s, i + 1)
        return ("row", items), (j + 1 if j < n and s[j] == "}" else j)
    if c == "\\":
        j = i + 1
        name = ""
        while j < n and s[j].isalpha():
            name += s[j]
            j += 1
        if name == "frac":
            num, j = _group(s, j)
            den, j = _group(s, j)
            return ("frac", num, den), j
        if name == "sqrt":
            arg, j = _group(s, j)
            return ("sqrt", arg), j
        return ("text", "\\" + name), j
    # Un caracter suelto de texto (asi el sup/sub se ancla al caracter previo).
    return ("text", c), i + 1


def _group(s: str, i: int):
    n = len(s)
    if i < n and s[i] == "{":
        items, j = _seq(s, i + 1)
        return ("row", items), (j + 1 if j < n and s[j] == "}" else j)
    return _token(s, i)


# --------------------------------------------------------------- texto plano
_SUP = {"0": "⁰", "1": "¹", "2": "²", "3": "³",
        "4": "⁴", "5": "⁵", "6": "⁶", "7": "⁷",
        "8": "⁸", "9": "⁹"}
_SUB = {"0": "₀", "1": "₁", "2": "₂", "3": "₃",
        "4": "₄", "5": "₅", "6": "₆", "7": "₇",
        "8": "₈", "9": "₉"}


def to_plain(s: str) -> str:
    """Serializa el marcado a texto plano legible."""
    return "".join(_plain(node) for node in parse(s))


def _plain(node) -> str:
    k = node[0]
    if k == "text":
        return node[1]
    if k == "row":
        return "".join(_plain(c) for c in node[1])
    if k == "sup":
        return _plain(node[1]) + _sup_plain(_plain(node[2]))
    if k == "sub":
        return _plain(node[1]) + _sub_plain(_plain(node[2]))
    if k == "frac":
        a = _plain(node[1])
        b = _plain(node[2])
        if _compuesto(a):
            a = f"({a})"
        if _compuesto(b):
            b = f"({b})"
        return f"{a}/{b}"
    if k == "sqrt":
        return f"raiz({_plain(node[1])})"
    return ""


def _compuesto(s: str) -> bool:
    return any(ch in s for ch in " ·+-*/()")


def _sup_plain(s: str) -> str:
    if s and all(c in _SUP for c in s):
        return "".join(_SUP[c] for c in s)
    return f"^({s})"


def _sub_plain(s: str) -> str:
    if s and all(c in _SUB for c in s):
        return "".join(_SUB[c] for c in s)
    if s.isalnum():
        return "_" + s
    return f"_({s})"


# ---------------------------------------------------------------- runs (Word)
def to_runs(s: str) -> list[tuple[str, str]]:
    """Serializa el marcado a una lista de tramos (texto, estilo) para Word.

    `estilo` es "" (normal), "sup" (superindice) o "sub" (subindice). Las
    fracciones se aplanan como "num/den" (con parentesis si son compuestas), que
    es la forma legible en un procesador de texto sin editor de ecuaciones.
    Reutiliza `to_plain` para el contenido de super/subindices y fracciones.
    """
    runs: list[tuple[str, str]] = []

    def emitir(texto: str, estilo: str) -> None:
        if not texto:
            return
        if runs and runs[-1][1] == estilo:      # fusiona tramos contiguos
            runs[-1] = (runs[-1][0] + texto, estilo)
        else:
            runs.append((texto, estilo))

    for node in parse(s):
        _runs_node(node, "", emitir)
    return runs


def _runs_node(node, estilo: str, emitir) -> None:
    k = node[0]
    if k == "text":
        emitir(node[1], estilo)
    elif k == "row":
        for c in node[1]:
            _runs_node(c, estilo, emitir)
    elif k == "sup":
        _runs_node(node[1], estilo, emitir)
        emitir(_serial(node[2]), "sup")
    elif k == "sub":
        _runs_node(node[1], estilo, emitir)
        emitir(_serial(node[2]), "sub")
    elif k in ("frac", "sqrt"):
        # Fracciones y raices se aplanan al mismo estilo del contexto.
        emitir(_serial(node), estilo)


def _serial(node) -> str:
    """Texto plano de un unico nodo (sin numeros a super/subindice Unicode)."""
    k = node[0]
    if k == "sup":
        return _serial(node[1]) + "^(" + _serial(node[2]) + ")"
    if k == "sub":
        return _serial(node[1]) + "_" + _serial(node[2])
    return _plain(node)


# ------------------------------------------------------------ mathtext (PDF)
_ESCAPES_MT = {"\\": r"\backslash ", "{": r"\{", "}": r"\}", "$": r"\$", "%": r"\%", "#": r"\#", "&": r"\&",
               "_": r"\_", "^": r"\^{}", "~": r"\sim ", " ": r"\ "}


def _mt(node) -> str:
    k = node[0]
    if k == "text":
        t = "".join(_ESCAPES_MT.get(c, c) for c in node[1])
        return r"\mathrm{" + t + "}" if t else ""
    if k == "row":
        return _mt_lista(node[1])
    if k == "sup":
        return "{" + _mt(node[1]) + "}^{" + _mt(node[2]) + "}"
    if k == "sub":
        return "{" + _mt(node[1]) + "}_{" + _mt(node[2]) + "}"
    if k == "frac":
        return r"\frac{" + _mt(node[1]) + "}{" + _mt(node[2]) + "}"
    if k == "sqrt":
        return r"\sqrt{" + _mt(node[1]) + "}"
    return ""


def _mt_lista(nodos) -> str:
    """Une los tramos de texto contiguos en un solo \\mathrm (los números no se parten: «0.034» sin huecos)."""
    salida: list[str] = []
    pendiente: list[str] = []

    def cerrar() -> None:
        if pendiente:
            texto = "".join(pendiente)
            salida.append(r"\mathrm{" + "".join(_ESCAPES_MT.get(c, c) for c in texto) + "}")
            pendiente.clear()

    for n in nodos:
        if n[0] == "text":
            pendiente.append(n[1])
        else:
            cerrar()
            salida.append(_mt(n))
    cerrar()
    return "".join(salida)


def to_mathtext(s: str) -> str:
    """Marcado -> cadena de matplotlib mathtext (``$...$``) para dibujar la ecuación en un PDF."""
    return "$" + _mt_lista(parse(s)) + "$"


def tiene_fraccion(s: str) -> bool:
    return "\\frac" in s or "\\sqrt" in s
