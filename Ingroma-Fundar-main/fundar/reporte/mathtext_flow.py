"""
Composición de fórmulas como TEXTO NATIVO del PDF (no imágenes).

`memoria.py` solía insertar cada ecuación como un PNG rasterizado con el motor
mathtext de matplotlib (ver `matexpr.py`), lo que se veía borroso al escalar y
no permitía seleccionar/copiar el texto. Este módulo compone la misma notación
(`\\frac`, `\\sqrt`, sub/superíndices, letras griegas, `\\min`/`\\max`/`\\log`,
`\\left...\\right`, etc.) dibujándola directamente sobre el lienzo de reportlab
con caracteres reales: fracciones apiladas con su línea, radicales, índices y
delimitadores que crecen con el contenido.

Uso: `MathFlowable(tex, fontsize=..., color=..., max_width=...)` como flowable
de platypus. `render_disponible()` indica si están las fuentes necesarias; si
no, `memoria.py` puede caer al render por imagen como respaldo.

El texto de entrada es el mismo mathtext que ya produce `informe.py`
(`Run.tex`) y `core/normativa.py` (`Referencia.expresion_tex`).
"""

from __future__ import annotations

import os
from functools import lru_cache

# ---------------------------------------------------------------------------
# Fuentes: DejaVu Sans (viene con matplotlib, ya es dependencia) tiene
# cobertura completa de griegas y símbolos matemáticos (≤ ≥ ≈ √ Σ …), a
# diferencia de las Helvetica base-14. Se registra una vez; si no se
# encuentran las TTF se cae a Helvetica (sin griegas) y `render_disponible()`
# devuelve False para que memoria.py use el respaldo por imagen.
# ---------------------------------------------------------------------------
ROMAN = "MathRoman"
ITALIC = "MathItalic"
BOLD = "MathBold"

_FUENTES_OK: bool | None = None


def _registrar_fuentes() -> bool:
    global _FUENTES_OK
    if _FUENTES_OK is not None:
        return _FUENTES_OK
    try:
        import matplotlib
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont

        ttf = os.path.join(matplotlib.get_data_path(), "fonts", "ttf")
        registros = {
            ROMAN: "DejaVuSans.ttf",
            ITALIC: "DejaVuSans-Oblique.ttf",
            BOLD: "DejaVuSans-Bold.ttf",
        }
        registrados = set(pdfmetrics.getRegisteredFontNames())
        for nombre, archivo in registros.items():
            if nombre in registrados:
                continue
            ruta = os.path.join(ttf, archivo)
            if not os.path.isfile(ruta):
                _FUENTES_OK = False
                return False
            pdfmetrics.registerFont(TTFont(nombre, ruta))
        _FUENTES_OK = True
    except Exception:
        _FUENTES_OK = False
    return _FUENTES_OK


def render_disponible() -> bool:
    """True si se pueden componer las fórmulas como texto (fuentes presentes)."""
    return _registrar_fuentes()


def _sw(texto: str, fuente: str, fs: float) -> float:
    from reportlab.pdfbase.pdfmetrics import stringWidth
    try:
        return stringWidth(texto, fuente, fs)
    except Exception:
        return stringWidth(texto, "Helvetica", fs)


# ---------------------------------------------------------------------------
# Constantes de composición (en "em" = fracción del cuerpo de la fórmula).
# ---------------------------------------------------------------------------
ASC = 0.72       # altura sobre la línea base de una caja de texto
DESC = 0.22      # profundidad bajo la línea base
AXIS = 0.26      # altura del eje matemático (línea de fracción, signos)
SS = 0.72        # factor de tamaño de sub/superíndices
SUP_SHIFT = 0.42
SUB_SHIFT = 0.20
FRAC_GAP = 0.20
FRAC_PAD = 0.16
RULE = 0.055
SQRT_HOOK = 0.62
SQRT_GAP = 0.12


# ===========================================================================
# Cajas (box model). Cada una: measure(fs) -> (w, alto, prof); draw(c, x, y, fs)
# con `y` = línea base y (x, y) en el sistema del lienzo (origen abajo-izq).
# ===========================================================================
class _Box:
    def measure(self, fs):  # pragma: no cover - interfaz
        raise NotImplementedError

    def draw(self, c, x, y, fs):  # pragma: no cover - interfaz
        raise NotImplementedError


class Glyph(_Box):
    """Un tramo de texto en una fuente (variable en itálica, resto en redonda)."""

    def __init__(self, texto: str, fuente: str = ROMAN):
        self.texto = texto
        self.fuente = fuente

    def measure(self, fs):
        return (_sw(self.texto, self.fuente, fs), ASC * fs, DESC * fs)

    def draw(self, c, x, y, fs):
        c.setFont(self.fuente, fs)
        c.drawString(x, y, self.texto)


class Space(_Box):
    def __init__(self, em: float):
        self.em = em

    def measure(self, fs):
        return (self.em * fs, 0.0, 0.0)

    def draw(self, c, x, y, fs):
        pass


class HList(_Box):
    def __init__(self, items):
        self.items = [it for it in items if it is not None]

    def measure(self, fs):
        w = 0.0
        h = 0.0
        d = 0.0
        for it in self.items:
            iw, ih, idp = it.measure(fs)
            w += iw
            h = max(h, ih)
            d = max(d, idp)
        return (w, h, d)

    def draw(self, c, x, y, fs):
        cursor = x
        for it in self.items:
            iw, _, _ = it.measure(fs)
            it.draw(c, cursor, y, fs)
            cursor += iw


class Frac(_Box):
    def __init__(self, num: _Box, den: _Box):
        self.num = num
        self.den = den

    def measure(self, fs):
        nw, nh, nd = self.num.measure(fs)
        dw, dh, dd = self.den.measure(fs)
        gap = FRAC_GAP * fs
        pad = FRAC_PAD * fs
        axis = AXIS * fs
        w = max(nw, dw) + 2 * pad
        alto = axis + gap + nd + nh
        prof = gap + dh + dd - axis
        return (w, alto, prof)

    def draw(self, c, x, y, fs):
        nw, nh, nd = self.num.measure(fs)
        dw, dh, dd = self.den.measure(fs)
        gap = FRAC_GAP * fs
        w, _, _ = self.measure(fs)
        axis = AXIS * fs
        bar_y = y + axis
        c.setLineWidth(RULE * fs)
        c.line(x + 0.04 * fs, bar_y, x + w - 0.04 * fs, bar_y)
        self.num.draw(c, x + (w - nw) / 2.0, bar_y + gap + nd, fs)
        self.den.draw(c, x + (w - dw) / 2.0, bar_y - gap - dh, fs)


class Sqrt(_Box):
    def __init__(self, inner: _Box):
        self.inner = inner

    def measure(self, fs):
        iw, ih, idp = self.inner.measure(fs)
        hook = SQRT_HOOK * fs
        gap = SQRT_GAP * fs
        rt = RULE * fs
        return (hook + iw + 0.10 * fs, ih + gap + rt, idp)

    def draw(self, c, x, y, fs):
        iw, ih, idp = self.inner.measure(fs)
        hook = SQRT_HOOK * fs
        gap = SQRT_GAP * fs
        rt = RULE * fs
        w, _, _ = self.measure(fs)
        top = y + ih + gap
        bot = y - idp
        p = c.beginPath()
        p.moveTo(x + 0.06 * fs, y + 0.32 * ih)
        p.lineTo(x + 0.24 * fs, bot)
        p.lineTo(x + 0.44 * fs, top)
        p.lineTo(x + w - 0.02 * fs, top)
        c.setLineWidth(rt)
        c.setLineJoin(1)
        c.drawPath(p)
        self.inner.draw(c, x + hook, y, fs)


class Scripts(_Box):
    def __init__(self, base: _Box, sup: _Box | None = None, sub: _Box | None = None):
        self.base = base
        self.sup = sup
        self.sub = sub

    def measure(self, fs):
        bw, bh, bd = self.base.measure(fs)
        ss = fs * SS
        supw = suph = subw = subd = 0.0
        alto, prof = bh, bd
        if self.sup is not None:
            supw, sh, _ = self.sup.measure(ss)
            alto = max(alto, SUP_SHIFT * fs + sh)
        if self.sub is not None:
            subw, _, sd = self.sub.measure(ss)
            prof = max(prof, SUB_SHIFT * fs + sd)
        return (bw + max(supw, subw) + 0.02 * fs, alto, prof)

    def draw(self, c, x, y, fs):
        bw, _, _ = self.base.measure(fs)
        ss = fs * SS
        self.base.draw(c, x, y, fs)
        if self.sup is not None:
            self.sup.draw(c, x + bw + 0.02 * fs, y + SUP_SHIFT * fs, ss)
        if self.sub is not None:
            self.sub.draw(c, x + bw + 0.02 * fs, y - SUB_SHIFT * fs, ss)


class Delim(_Box):
    """Delimitadores ( ) [ ] { } | que crecen con la altura del contenido."""

    def __init__(self, abre: str, inner: _Box, cierra: str):
        self.abre = abre
        self.inner = inner
        self.cierra = cierra

    def _dfs(self, fs):
        _, ih, idp = self.inner.measure(fs)
        axis = AXIS * fs
        half = max(ih - axis, idp + axis) + 0.05 * fs
        return min(2.4 * fs, max(fs, 2 * half / 1.20))

    def measure(self, fs):
        iw, ih, idp = self.inner.measure(fs)
        dfs = self._dfs(fs)
        ow = _sw(self.abre, ROMAN, dfs) if self.abre not in (".", "") else 0.0
        cw = _sw(self.cierra, ROMAN, dfs) if self.cierra not in (".", "") else 0.0
        axis = AXIS * fs
        half = (dfs / 2.0) * 0.60
        return (ow + iw + cw, max(ih, half + axis), max(idp, half - axis))

    def draw(self, c, x, y, fs):
        iw, _, _ = self.inner.measure(fs)
        dfs = self._dfs(fs)
        gy = y + AXIS * fs - 0.30 * dfs
        ow = 0.0
        if self.abre not in (".", ""):
            c.setFont(ROMAN, dfs)
            c.drawString(x, gy, self.abre)
            ow = _sw(self.abre, ROMAN, dfs)
        self.inner.draw(c, x + ow, y, fs)
        if self.cierra not in (".", ""):
            c.setFont(ROMAN, dfs)
            c.drawString(x + ow + iw, gy, self.cierra)


class BigSym(_Box):
    def __init__(self, ch: str, escala: float = 1.42):
        self.ch = ch
        self.escala = escala

    def measure(self, fs):
        bfs = self.escala * fs
        return (_sw(self.ch, ROMAN, bfs) + 0.06 * fs, 0.52 * bfs + AXIS * fs,
                0.52 * bfs - AXIS * fs)

    def draw(self, c, x, y, fs):
        bfs = self.escala * fs
        c.setFont(ROMAN, bfs)
        c.drawString(x + 0.03 * fs, y + AXIS * fs - 0.32 * bfs, self.ch)


# ===========================================================================
# Símbolos y comandos
# ===========================================================================
_GRIEGAS = {
    "alpha": ("α", True), "beta": ("β", True), "gamma": ("γ", True),
    "delta": ("δ", True), "Delta": ("Δ", False), "epsilon": ("ε", True),
    "varepsilon": ("ε", True), "phi": ("φ", True), "varphi": ("φ", True),
    "lambda": ("λ", True), "mu": ("μ", True), "nu": ("ν", True),
    "theta": ("θ", True), "vartheta": ("θ", True), "rho": ("ρ", True),
    "sigma": ("σ", True), "Sigma": ("Σ", False), "psi": ("ψ", True),
    "Psi": ("Ψ", False), "chi": ("χ", True), "tau": ("τ", True),
    "pi": ("π", True), "Pi": ("Π", False), "omega": ("ω", True),
    "Omega": ("Ω", False), "eta": ("η", True), "kappa": ("κ", True),
    "zeta": ("ζ", True), "xi": ("ξ", True), "Xi": ("Ξ", False),
    "Gamma": ("Γ", False), "Lambda": ("Λ", False), "Phi": ("Φ", False),
    "Theta": ("Θ", False), "iota": ("ι", True), "upsilon": ("υ", True),
}

_SIMBOLOS = {
    "leq": "≤", "le": "≤", "geq": "≥", "ge": "≥", "neq": "≠", "ne": "≠",
    "approx": "≈", "sim": "∼", "cong": "≅", "equiv": "≡", "propto": "∝",
    "times": "×", "pm": "±", "mp": "∓", "cdot": "·", "ast": "∗",
    "to": "→", "rightarrow": "→", "Rightarrow": "⇒", "leftarrow": "←",
    "ldots": "…", "dots": "…", "cdots": "⋯", "infty": "∞", "partial": "∂",
    "nabla": "∇", "circ": "°", "prime": "′", "ll": "≪", "gg": "≫",
    "in": "∈", "notin": "∉", "subset": "⊂", "cup": "∪", "cap": "∩",
    "forall": "∀", "exists": "∃", "angle": "∠", "perp": "⊥", "parallel": "∥",
}

# Espaciado explícito (backslash-espacio, \, \; \: \! \quad …), en em.
_ESPACIOS = {",": 0.17, ";": 0.28, ":": 0.22, " ": 0.25, "!": -0.17,
             "quad": 1.0, "qquad": 2.0}

_FUNCIONES = {"min", "max", "log", "ln", "sin", "cos", "tan", "exp", "lim",
              "sup", "inf", "det", "dim", "arg", "sec", "csc", "cot", "sinh",
              "cosh", "tanh"}

_BIGOPS = {"sum": "Σ", "prod": "Π", "int": "∫", "oint": "∮"}

_DELIM_APERTURA = {"(": ")", "[": "]", "{": "}", "|": "|", ".": "."}

# Operadores literales con su espaciado (izq/der en em). Los relacionales
# llevan más aire que los binarios; coma/punto y coma solo aire a la derecha.
_OP_REL = {"=", "≤", "≥", "≈", "≠", "≡", "<", ">", "→", "←", "⇒", "∼", "≅"}
_OP_BIN = {"+", "−", "±", "×", "∓", "∗"}


# ===========================================================================
# Tokenizador y parser
# ===========================================================================
def _tokenizar(s: str) -> list[tuple[str, str]]:
    """Lista de tokens: ('cmd', nombre), ('sp', em), ('ch', c), ('lit', c)
    (llave/barra literal de `\\{`), ('{',''), ('}',''), ('_',''), ('^','')."""
    toks: list[tuple[str, str]] = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == "\\":
            if i + 1 < n and s[i + 1].isalpha():
                j = i + 1
                while j < n and s[j].isalpha():
                    j += 1
                toks.append(("cmd", s[i + 1:j]))
                i = j
                continue
            nxt = s[i + 1] if i + 1 < n else ""
            if nxt in _ESPACIOS:
                toks.append(("sp", str(_ESPACIOS[nxt])))
            elif nxt in "{}|":
                toks.append(("lit", nxt))
            else:
                toks.append(("ch", nxt))
            i += 2
            continue
        if c == "{":
            toks.append(("{", ""))
        elif c == "}":
            toks.append(("}", ""))
        elif c == "_":
            toks.append(("_", ""))
        elif c == "^":
            toks.append(("^", ""))
        elif c == "~":
            toks.append(("sp", "0.25"))
        elif c.isspace():
            # En modo matemático el espacio se ignora (como en TeX); solo se
            # conserva como separador dentro de \mathrm{}/\text{} (ver
            # `_texto_literal`), por eso se emite un token propio.
            toks.append(("ws", ""))
        else:
            toks.append(("ch", c))
        i += 1
    return toks


class _Parser:
    def __init__(self, toks):
        self.toks = toks
        self.i = 0

    def eof(self):
        return self.i >= len(self.toks)

    def peek(self):
        return self.toks[self.i] if self.i < len(self.toks) else ("eof", "")

    def next(self):
        t = self.toks[self.i]
        self.i += 1
        return t

    # --- secuencia horizontal, con manejo de scripts ---
    def sequence(self, until) -> HList:
        items: list = []
        while not self.eof():
            t = self.peek()
            if until(t):
                break
            if t[0] == "ws":
                self.next()
                continue
            if t[0] == "_" or t[0] == "^":
                self.next()
                script = self.atom()
                base = items.pop() if items else Glyph("")
                if not isinstance(base, Scripts):
                    base = Scripts(base)
                if t[0] == "_":
                    base.sub = script
                else:
                    base.sup = script
                items.append(base)
                continue
            box = self.atom_o_operador(items)
            if box is not None:
                items.append(box)
        return HList(items)

    def atom_o_operador(self, items) -> _Box | None:
        """Un átomo, agregando espaciado si es un operador relacional/binario."""
        t = self.peek()
        if t[0] == "ch" and t[1] in _OP_REL:
            self.next()
            if items:
                items.append(Space(0.20))
            items.append(Glyph(_norm_op(t[1])))
            return Space(0.20)
        if t[0] == "ch" and t[1] in ("+", "-", "±"):
            self.next()
            if items:
                items.append(Space(0.16))
            items.append(Glyph(_norm_op(t[1])))
            return Space(0.16)
        if t[0] == "ch" and t[1] in (",", ";"):
            self.next()
            items.append(Glyph(t[1]))
            return Space(0.16)
        return self.atom()

    # --- un único átomo (sin absorber scripts que le sigan) ---
    def atom(self) -> _Box | None:
        while self.peek()[0] == "ws":
            self.next()
        if self.eof():
            return None
        t = self.next()
        tipo, val = t
        if tipo == "{":
            inner = self.sequence(lambda x: x[0] == "}")
            if self.peek()[0] == "}":
                self.next()
            return inner
        if tipo == "sp":
            return Space(float(val))
        if tipo == "lit":
            return Glyph(val)
        if tipo == "ch":
            return _glyph_char(val)
        if tipo == "cmd":
            return self.comando(val)
        return None

    def _leer_grupo(self) -> _Box:
        if self.peek()[0] == "{":
            return self.atom()
        return self.atom() or Glyph("")

    def comando(self, nombre: str) -> _Box | None:
        if nombre in ("quad", "qquad"):
            return Space(_ESPACIOS[nombre])
        if nombre in ("frac", "dfrac", "tfrac"):
            num = self._leer_grupo()
            den = self._leer_grupo()
            return Frac(num, den)
        if nombre == "sqrt":
            # ignorar índice opcional \sqrt[n]{...}
            if self.peek() == ("ch", "["):
                while not self.eof() and self.next() != ("ch", "]"):
                    pass
            return Sqrt(self._leer_grupo())
        if nombre in ("mathrm", "text", "mathsf", "operatorname", "mathbf",
                      "mathit", "mathrmup", "textrm"):
            fuente = BOLD if nombre == "mathbf" else (
                ITALIC if nombre == "mathit" else ROMAN)
            return self._texto_literal(fuente)
        if nombre == "left":
            abre = self._delim_char()
            inner = self.sequence(lambda x: x == ("cmd", "right"))
            if self.peek() == ("cmd", "right"):
                self.next()
                cierra = self._delim_char()
            else:
                cierra = "."
            return Delim(abre, inner, cierra)
        if nombre == "right":
            self._delim_char()  # tolerar \right suelto
            return None
        if nombre in _BIGOPS:
            return BigSym(_BIGOPS[nombre])
        if nombre in _FUNCIONES:
            return Glyph(nombre, ROMAN)
        if nombre in _GRIEGAS:
            ch, ital = _GRIEGAS[nombre]
            return Glyph(ch, ITALIC if ital else ROMAN)
        if nombre in _SIMBOLOS:
            ch = _SIMBOLOS[nombre]
            if ch in _OP_REL or ch in _OP_BIN or ch == "·":
                em = 0.10 if ch == "·" else (0.20 if ch in _OP_REL else 0.16)
                return HList([Space(em), Glyph(ch, ROMAN), Space(em)])
            return Glyph(ch, ROMAN)
        # comando desconocido: mostrar el nombre en redonda (no romper)
        return Glyph(nombre, ROMAN)

    def _delim_char(self) -> str:
        t = self.peek()
        if t[0] in ("ch", "lit") and t[1] in "()[]{}|.":
            self.next()
            return t[1]
        if t[0] == "cmd" and t[1] in ("lbrace", "rbrace"):
            self.next()
            return "{" if t[1] == "lbrace" else "}"
        if t[0] == "cmd" and t[1] in ("vert", "Vert", "|"):
            self.next()
            return "|"
        return "."

    def _texto_literal(self, fuente: str) -> _Box:
        """Contenido de \\mathrm{...}/\\text{...} como texto redondo, con `\\ `
        como espacio."""
        if self.peek()[0] != "{":
            return self.atom() or Glyph("")
        self.next()  # consume "{"
        buf = ""
        while not self.eof():
            t = self.next()
            if t[0] == "}":
                break
            if t[0] in ("sp", "ws"):
                buf += " "
            elif t[0] in ("ch", "lit"):
                buf += t[1]
            elif t[0] == "cmd":
                buf += _SIMBOLOS.get(t[1], _GRIEGAS.get(t[1], (t[1],))[0])
        return Glyph(buf, fuente)


def _norm_op(ch: str) -> str:
    return "−" if ch == "-" else ch


def _glyph_char(ch: str) -> _Box:
    if ch == "'":
        return Glyph("′", ROMAN)
    if ch == "-":
        return Glyph("−", ROMAN)
    if ch in _OP_REL:
        return Glyph(ch, ROMAN)
    if ch.isalpha() and ch.isascii():
        return Glyph(ch, ITALIC)     # variable → itálica
    return Glyph(ch, ROMAN)          # dígitos, paréntesis, signos → redonda


@lru_cache(maxsize=512)
def _parse(tex: str) -> _Box:
    parser = _Parser(_tokenizar(tex))
    return parser.sequence(lambda x: False)


# ===========================================================================
# Flowable — la clase se define dentro de una fábrica para no importar
# reportlab a nivel de módulo (memoria.py lo importa perezosamente).
# ===========================================================================
def _crear_clase():
    from reportlab.lib.colors import HexColor
    from reportlab.platypus import Flowable

    class _MathFlowable(Flowable):
        """Ecuación compuesta como texto nativo, alineada a la izquierda.

        tex: una línea de mathtext (la misma notación de `Run.tex`).
        fontsize: cuerpo de la fórmula [pt].
        color: color del texto/trazos (hex).
        max_width: ancho máximo; si la fórmula excede, se reduce el cuerpo.
        """

        def __init__(self, tex, fontsize=10.0, color="#13315c", max_width=None):
            super().__init__()
            _registrar_fuentes()
            self.box = _parse(tex)
            self.fs0 = fontsize
            self.color = HexColor(color) if isinstance(color, str) else color
            self.max_width = max_width
            self._fs = fontsize
            self._w = self._alto = self._prof = 0.0

        def wrap(self, avail_w, avail_h):
            fs = self.fs0
            w, alto, prof = self.box.measure(fs)
            techo = self.max_width if self.max_width else avail_w
            if techo and w > techo:
                fs = max(6.0, fs * techo / w)
                w, alto, prof = self.box.measure(fs)
            self._fs, self._w, self._alto, self._prof = fs, w, alto, prof
            self.width = w
            self.height = alto + prof + 0.10 * fs
            return (avail_w, self.height)

        def draw(self):
            c = self.canv
            c.saveState()
            c.setFillColor(self.color)
            c.setStrokeColor(self.color)
            self.box.draw(c, 0, self._prof + 0.05 * self._fs, self._fs)
            c.restoreState()

    return _MathFlowable


_CLASE = None


def crear_formula(tex, fontsize=10.0, color="#13315c", max_width=None):
    """Fábrica de la ecuación como flowable de texto nativo."""
    global _CLASE
    if _CLASE is None:
        _CLASE = _crear_clase()
    return _CLASE(tex, fontsize=fontsize, color=color, max_width=max_width)
