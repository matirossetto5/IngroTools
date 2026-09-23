"""
Geometría: columna y base (zapata aislada).

Unidades canónicas: m. Convención de ejes en `convencion.py`
(L a lo largo de x, B a lo largo de y).

v1: columna rectangular únicamente.

Bases excéntricas (medianera/lindero): la columna puede no estar centrada
en la planta de la base (`Columna.pos_x`, `Columna.pos_y`). Ver
`columna_excentrica` para construir una columna corrida hacia un lado o
una esquina indicando la distancia libre al borde, y
`validar_columna_en_base` para chequear que la columna cae dentro de la
planta de la base.
"""

from __future__ import annotations

from dataclasses import dataclass

# Lados válidos para excentricidad, en la convención de ejes de `convencion.py`
# (mismos signos que `ESQUINAS`).
_LADOS_VALIDOS = {"+x", "-x", "+y", "-y"}


@dataclass(frozen=True)
class Columna:
    """Columna rectangular que arranca en la base.

    bx: lado de la columna en dirección x [m].
    by: lado de la columna en dirección y [m].
    pos_x, pos_y: corrimiento del centro de la columna respecto del centro
        de la base [m] (convención de ejes de `convencion.py`). 0.0 (por
        defecto) = columna centrada. Usar `columna_excentrica` para
        construir una columna corrida hacia un lado o una esquina de la
        base (caso de medianera/línea municipal).
    """

    bx: float
    by: float
    pos_x: float = 0.0
    pos_y: float = 0.0

    def __post_init__(self) -> None:
        if self.bx <= 0 or self.by <= 0:
            raise ValueError("Las dimensiones de columna deben ser > 0")

    @property
    def area(self) -> float:
        """Área de contacto columna-base [m²] (A1 para aplastamiento)."""
        return self.bx * self.by

    @property
    def cara_x_pos(self) -> float:
        """Coordenada x de la cara +x de la columna [m]."""
        return self.pos_x + self.bx / 2.0

    @property
    def cara_x_neg(self) -> float:
        """Coordenada x de la cara -x de la columna [m]."""
        return self.pos_x - self.bx / 2.0

    @property
    def cara_y_pos(self) -> float:
        """Coordenada y de la cara +y de la columna [m]."""
        return self.pos_y + self.by / 2.0

    @property
    def cara_y_neg(self) -> float:
        """Coordenada y de la cara -y de la columna [m]."""
        return self.pos_y - self.by / 2.0

    @property
    def excentrica(self) -> bool:
        """True si la columna no está centrada en la base."""
        return self.pos_x != 0.0 or self.pos_y != 0.0


@dataclass(frozen=True)
class Tronco:
    """Tronco de columna sobre la base (pedestal). Usa la misma sección que
    `Columna` (bx, by); es el elemento verificado en el Bloque C (cálculo
    estructural del tronco: cuantía, estribos, empalme espera-tronco,
    flexocompresión y esbeltez — `calculo.estructural`, sección "Bloque C").
    También aporta el peso propio y el cómputo de materiales del tronco.

    altura: altura del tronco medida desde el arranque de columna (tope de
        la base) hasta la cara superior del tronco [m].
    n_barras_long: cantidad de barras de armadura longitudinal. 0 = pedestal
        de hormigón simple (sin armar), verificado como tal (Cap. 14).
        Si se cargan `n_esquina`/`n_cara_x`/`n_cara_y` (ver abajo), este
        valor se recalcula automáticamente como la suma de esos tres y no
        hace falta indicarlo a mano.
    n_esquina: cantidad de barras de esquina (una por vértice de la
        sección rectangular): 0 (sin esquineros) o 4. Junto con
        `n_cara_x`/`n_cara_y` permite describir la armadura del tronco
        barra a barra (esquinas + intermedias por cara) en lugar de sólo
        un total distribuido uniformemente por el perímetro.
    n_cara_x: cantidad de barras intermedias (sin contar esquinas) en CADA
        una de las dos caras normales al eje x (caras ±x, de longitud by).
    n_cara_y: cantidad de barras intermedias (sin contar esquinas) en CADA
        una de las dos caras normales al eje y (caras ±y, de longitud bx).
    d_barras_long: diámetro de las barras longitudinales [m]. Diámetro por
        defecto: si se cargan `d_esquina`/`d_cara_x`/`d_cara_y` (ver abajo)
        para el grupo correspondiente, ese diámetro de grupo prevalece sobre
        éste; `d_barras_long` sigue usándose para los grupos sin diámetro
        propio cargado y como diámetro único si no se describe la armadura
        barra a barra.
    d_esquina: diámetro de las barras de esquina [m] (0 = usar
        `d_barras_long`). Las barras de esquina de un tronco suelen llevar
        mayor diámetro que las de cara, ya que reciben la mayor tensión en
        flexocompresión biaxial.
    d_cara_x: diámetro de las barras intermedias de las caras ±x [m]
        (0 = usar `d_barras_long`).
    d_cara_y: diámetro de las barras intermedias de las caras ±y [m]
        (0 = usar `d_barras_long`).
    d_estribos: diámetro de los estribos [m] (0 si no se arman con estribos).
    sep_estribos: separación entre estribos [m].
    recubrimiento: recubrimiento libre de la armadura del tronco [m] (Tabla
        20.5.1.3.1; el tronco sobresale de la base, expuesto directamente al
        aire/suelo, a diferencia del recubrimiento de la base que suele
        colarse sobre capa de limpieza).
    k_pandeo: factor de longitud efectiva de pandeo (art. 6.2.5) para la
        verificación de esbeltez del tronco. Por defecto 1.0 (extremos
        arriostrados/fijos, hipótesis habitual cuando el tronco continúa en
        una columna vinculada a un entrepiso o viga de fundación); usar un
        valor mayor (p. ej. 2.0-2.1) si en la práctica el tronco trabaja en
        voladizo (extremo superior libre, sin arriostrar).
    gancho_espera: True si los hierros de espera (o longitudinales del
        tronco) se disponen con gancho estándar a 90° en su extremo
        anclado (art. 25.4.3), para aumentar la capacidad de anclaje en
        tracción y así la capacidad al levantamiento (B.9). Ver
        `calculo.estructural.verif_anclaje_traccion_espera`.
    patilla_long: longitud de la patilla (tramo recto del gancho a 90° de
        los hierros longitudinales del tronco/espera) [m]. 0 = automática
        (12·db, art. 25.3.1). Solo tiene efecto si `gancho_espera` es True;
        permite al usuario adoptar una patilla distinta a la mínima.
    direccion_patilla: dirección hacia la que dobla la patilla de los
        hierros longitudinales del tronco, en la convención de ejes de
        `convencion.py`: "" (automática — ver `signo_patilla`: las barras
        de la cara del corte doblan hacia afuera, apoyadas igual sobre la
        armadura inferior de la base; el resto, hacia el centro), "+x",
        "-x", "+y" o "-y". Solo tiene efecto si `gancho_espera` es True.
    """

    altura: float
    n_barras_long: int = 0
    d_barras_long: float = 0.0
    d_estribos: float = 0.0
    sep_estribos: float = 0.0
    recubrimiento: float = 0.0
    k_pandeo: float = 1.0
    gancho_espera: bool = False
    n_esquina: int = 0
    n_cara_x: int = 0
    n_cara_y: int = 0
    d_esquina: float = 0.0
    d_cara_x: float = 0.0
    d_cara_y: float = 0.0
    patilla_long: float = 0.0
    direccion_patilla: str = ""

    def __post_init__(self) -> None:
        if self.altura <= 0:
            raise ValueError("La altura del tronco debe ser > 0")
        if self.n_barras_long < 0:
            raise ValueError("n_barras_long no puede ser negativo")
        if self.k_pandeo <= 0:
            raise ValueError("k_pandeo debe ser > 0")
        for nombre, val in (("d_barras_long", self.d_barras_long),
                            ("d_estribos", self.d_estribos),
                            ("sep_estribos", self.sep_estribos),
                            ("recubrimiento", self.recubrimiento),
                            ("d_esquina", self.d_esquina),
                            ("d_cara_x", self.d_cara_x),
                            ("d_cara_y", self.d_cara_y),
                            ("patilla_long", self.patilla_long)):
            if val < 0:
                raise ValueError(f"{nombre} no puede ser negativo")
        if self.direccion_patilla not in ("", "+x", "-x", "+y", "-y"):
            raise ValueError(
                "direccion_patilla debe ser '' (automática), '+x', '-x', "
                "'+y' o '-y'")
        for nombre, val in (("n_esquina", self.n_esquina),
                            ("n_cara_x", self.n_cara_x),
                            ("n_cara_y", self.n_cara_y)):
            if val < 0:
                raise ValueError(f"{nombre} no puede ser negativo")
        if self.n_esquina not in (0, 4):
            raise ValueError("n_esquina debe ser 0 (sin esquineros) o 4 "
                              "(una barra por esquina, sección rectangular)")
        if self.n_esquina or self.n_cara_x or self.n_cara_y:
            total = self.n_esquina + 2 * self.n_cara_x + 2 * self.n_cara_y
            object.__setattr__(self, "n_barras_long", total)

    @property
    def diametro_esquina(self) -> float:
        """Diámetro efectivo de las barras de esquina [m]: `d_esquina` si se
        cargó, si no `d_barras_long`."""
        return self.d_esquina if self.d_esquina > 0 else self.d_barras_long

    @property
    def diametro_cara_x(self) -> float:
        """Diámetro efectivo de las barras intermedias de caras ±x [m]:
        `d_cara_x` si se cargó, si no `d_barras_long`."""
        return self.d_cara_x if self.d_cara_x > 0 else self.d_barras_long

    @property
    def diametro_cara_y(self) -> float:
        """Diámetro efectivo de las barras intermedias de caras ±y [m]:
        `d_cara_y` si se cargó, si no `d_barras_long`."""
        return self.d_cara_y if self.d_cara_y > 0 else self.d_barras_long

    @property
    def diametros_presentes(self) -> tuple[float, ...]:
        """Diámetros efectivamente presentes en la armadura longitudinal
        (uno por grupo cargado, sin repetir), para checks que deben tomar el
        mayor o el menor diámetro entre todos los grupos."""
        if self.n_esquina or self.n_cara_x or self.n_cara_y:
            grupos = []
            if self.n_esquina:
                grupos.append(self.diametro_esquina)
            if self.n_cara_x:
                grupos.append(self.diametro_cara_x)
            if self.n_cara_y:
                grupos.append(self.diametro_cara_y)
            return tuple(grupos) if grupos else (self.d_barras_long,)
        return (self.d_barras_long,)

    @property
    def diametro_max_long(self) -> float:
        """Mayor diámetro entre los grupos de armadura longitudinal
        presentes [m] (gobierna recubrimiento, anclaje y empalme)."""
        return max(self.diametros_presentes)

    @property
    def diametro_min_long(self) -> float:
        """Menor diámetro entre los grupos de armadura longitudinal
        presentes [m] (gobierna la separación máxima de estribos, 16·db)."""
        return min(self.diametros_presentes)

    def patilla_efectiva(self, db: float) -> float:
        """Longitud de patilla adoptada para el gancho a 90° de un hierro
        longitudinal de diámetro `db` [m]: `patilla_long` si el usuario la
        cargó, si no la mínima reglamentaria 12·db (art. 25.3.1)."""
        return self.patilla_long if self.patilla_long > 0 else 12.0 * db

    def signo_patilla(
        self, eje: str, coord: float, extremo: float | None = None,
    ) -> float | None:
        """Signo (+1/−1) del doblado de la patilla en el plano del corte
        `eje` ("x" o "y") para una barra ubicada en `coord` [m] respecto del
        centro de la sección sobre ese eje, según `direccion_patilla`:

        - "" (automática): la barra que está sobre la cara ±`eje` del
          tronco (esquineros y barras de esa cara, `coord` en el extremo)
          dobla hacia AFUERA (se aleja del centro, saliendo por esa cara,
          apoyada igual sobre la armadura inferior de la base); el resto
          (barras intermedias de la cara perpendicular, que no tienen una
          cara propia en este corte) dobla hacia ADENTRO, como antes. Para
          distinguir una de otra hace falta `extremo` (la mayor |coord|
          entre las barras del corte, es decir dónde está la cara); sin
          `extremo` (p. ej. llamadas antiguas) se mantiene el criterio
          previo, siempre hacia el centro.
        - "+x"/"-x"/"+y"/"-y": dobla en ese sentido; si el eje del corte no
          coincide con el de la dirección elegida, la patilla dobla en la
          dirección perpendicular al corte y no se ve en él → devuelve None.
        """
        if not self.direccion_patilla:
            if extremo is not None and extremo > 0 and abs(coord) >= extremo - 1e-6:
                return 1.0 if coord >= 0 else -1.0   # hacia afuera (cara del tronco)
            return -1.0 if coord >= 0 else 1.0   # hacia el centro
        signo, eje_dir = self.direccion_patilla[0], self.direccion_patilla[1]
        if eje_dir != eje:
            return None
        return 1.0 if signo == "+" else -1.0

    @property
    def longitud_barras_long(self) -> float:
        """Longitud total de armadura longitudinal [m] (sin empalmes)."""
        return self.n_barras_long * self.altura

    @property
    def n_estribos(self) -> int:
        """Cantidad de estribos a lo largo de la altura del tronco."""
        if self.d_estribos <= 0 or self.sep_estribos <= 0:
            return 0
        return int(self.altura // self.sep_estribos) + 1


@dataclass(frozen=True)
class Base:
    """Zapata aislada rectangular.

    L: dimensión en x [m].
    B: dimensión en y [m].
    h: altura (canto total) de la base [m].
    Df: profundidad de fundación (nivel de terreno a cara inferior) [m].
    recubrimiento: recubrimiento libre contra el suelo [m].
    """

    L: float
    B: float
    h: float
    Df: float
    recubrimiento: float

    def __post_init__(self) -> None:
        for nombre, val in (("L", self.L), ("B", self.B), ("h", self.h)):
            if val <= 0:
                raise ValueError(f"{nombre} de la base debe ser > 0")
        if self.Df < 0:
            raise ValueError("Df de la base debe ser >= 0")
        if self.recubrimiento < 0:
            raise ValueError("recubrimiento de la base debe ser >= 0")
        if self.Df < self.h:
            # No es un error fatal, pero conviene avisar en validación de datos.
            pass

    @property
    def area(self) -> float:
        """Área en planta B·L [m²]."""
        return self.B * self.L

    @property
    def volumen(self) -> float:
        """Volumen de hormigón de la base [m³]."""
        return self.area * self.h

    @property
    def suelo_sobre_base(self) -> float:
        """Espesor de suelo de relleno sobre la base [m] (Df - h, >= 0)."""
        return max(self.Df - self.h, 0.0)


# Signo de cada lado, en la convención de ejes de `convencion.py` (mismos
# signos que en `ESQUINAS`: (+1,+1), (-1,+1), (-1,-1), (+1,-1)).
_SIGNO_LADO: dict[str, tuple[str, int]] = {
    "+x": ("x", +1), "-x": ("x", -1),
    "+y": ("y", +1), "-y": ("y", -1),
}


def columna_excentrica(
    bx: float, by: float, base: Base, lados: set[str], distancia_borde: float,
) -> Columna:
    """Construye una `Columna` corrida hacia un lado o una esquina de `base`.

    Caso de medianera/línea municipal: la base no puede crecer parejo a
    ambos lados de la columna en el/los eje/s indicado/s, así que la
    columna se corre hasta dejar `distancia_borde` libres entre su cara y
    el borde de la base en ese lado.

    lados: subconjunto no vacío de {"+x", "-x", "+y", "-y"}.
        - 1 elemento -> excéntrica hacia un lado (columna centrada en el
          otro eje).
        - 2 elementos de ejes distintos (p. ej. {"+x", "+y"}) -> excéntrica
          hacia una esquina (combina las 4 esquinas de `ESQUINAS` en
          `convencion.py`). No se permiten dos lados del mismo eje
          (p. ej. {"+x", "-x"}).
    distancia_borde: distancia libre entre la cara de columna y el borde
        de la base en cada lado indicado [m]; debe ser >= 0.

    Levanta ValueError si `lados` es inválido o si la columna resultante no
    entra en la base (delegado a `validar_columna_en_base`).
    """
    if not lados:
        raise ValueError(
            "lados no puede estar vacío; usar Columna(bx, by) para columna centrada."
        )
    if not lados <= _LADOS_VALIDOS:
        raise ValueError(f"lados inválidos: {lados - _LADOS_VALIDOS}")
    if distancia_borde < 0:
        raise ValueError("distancia_borde debe ser >= 0")

    ejes_usados = {_SIGNO_LADO[lado][0] for lado in lados}
    if len(ejes_usados) != len(lados):
        raise ValueError(
            "lados no puede repetir eje (p. ej. '+x' y '-x' simultáneamente)."
        )

    pos_x = 0.0
    pos_y = 0.0
    for lado in lados:
        eje, signo = _SIGNO_LADO[lado]
        if eje == "x":
            pos_x = signo * (base.L / 2.0 - distancia_borde - bx / 2.0)
        else:
            pos_y = signo * (base.B / 2.0 - distancia_borde - by / 2.0)

    columna = Columna(bx=bx, by=by, pos_x=pos_x, pos_y=pos_y)
    validar_columna_en_base(base, columna)
    return columna


def validar_columna_en_base(base: Base, columna: Columna, tol: float = 1e-9) -> None:
    """Verifica que las 4 caras de `columna` caen dentro de la planta de `base`.

    Levanta ValueError si la columna sobresale de la base (con tolerancia
    numérica `tol` para no rechazar casos al límite por redondeo).
    """
    if abs(columna.pos_x) + columna.bx / 2.0 > base.L / 2.0 + tol:
        raise ValueError(
            f"La columna sobresale de la base en x: pos_x={columna.pos_x:g} m, "
            f"bx={columna.bx:g} m, L={base.L:g} m."
        )
    if abs(columna.pos_y) + columna.by / 2.0 > base.B / 2.0 + tol:
        raise ValueError(
            f"La columna sobresale de la base en y: pos_y={columna.pos_y:g} m, "
            f"by={columna.by:g} m, B={base.B:g} m."
        )
