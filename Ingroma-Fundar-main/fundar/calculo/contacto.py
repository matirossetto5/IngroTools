"""
Campo de presiones de contacto con integrales EXACTAS.

El suelo no toma tracción, así que la presión bajo una base rígida es un plano
truncado: σ(x, y) = máx(0; a + b·x + c·y). La zona en contacto es el rectángulo
de la base recortado por la recta σ = 0 (un polígono de hasta 5 lados), y todas
las integrales que hacen falta (reacción, corte, momento, reacción dentro del
perímetro de punzonado) son de polinomios de grado ≤ 2 sobre ese polígono: se
resuelven en forma cerrada, sin grilla.

`resolver_plano` halla el plano que equilibra (N, e_x, e_y) para cualquier
posición de la resultante dentro de la base: dentro del núcleo central es la
fórmula de flexión compuesta; fuera, Newton con jacobiano exacto (los momentos
de segundo orden de la zona en contacto), que es el método general de Bowles.

Convención: presión POSITIVA hacia arriba (compresión del suelo).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

_Poligono = list[tuple[float, float]]


def _recortar(poli: _Poligono, a: float, b: float, c: float) -> _Poligono:
    """Parte del polígono donde a + b·x + c·y ≥ 0 (Sutherland–Hodgman)."""
    salida: _Poligono = []
    n = len(poli)
    for i in range(n):
        (x1, y1), (x2, y2) = poli[i], poli[(i + 1) % n]
        s1, s2 = a + b * x1 + c * y1, a + b * x2 + c * y2
        if s1 >= 0.0:
            salida.append((x1, y1))
        if (s1 > 0.0 > s2) or (s1 < 0.0 < s2):
            t = s1 / (s1 - s2)
            salida.append((x1 + t * (x2 - x1), y1 + t * (y2 - y1)))
    return salida


def _momentos(poli: _Poligono) -> tuple[float, float, float, float, float, float]:
    """(∫1, ∫x, ∫y, ∫x², ∫xy, ∫y²) sobre un polígono convexo.

    Triangulación en abanico + regla de los puntos medios de los lados, que es
    exacta para polinomios de grado 2."""
    A = Sx = Sy = Ixx = Ixy = Iyy = 0.0
    if len(poli) < 3:
        return A, Sx, Sy, Ixx, Ixy, Iyy
    x0, y0 = poli[0]
    for (x1, y1), (x2, y2) in zip(poli[1:-1], poli[2:]):
        area = 0.5 * abs((x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0))
        if area == 0.0:
            continue
        A += area
        t = area / 3.0
        for mx, my in (((x0 + x1) / 2, (y0 + y1) / 2), ((x1 + x2) / 2, (y1 + y2) / 2),
                       ((x2 + x0) / 2, (y2 + y0) / 2)):
            Sx += t * mx
            Sy += t * my
            Ixx += t * mx * mx
            Ixy += t * mx * my
            Iyy += t * my * my
    return A, Sx, Sy, Ixx, Ixy, Iyy


@dataclass(frozen=True)
class CampoPresion:
    """Presión neta q(x, y) = máx(0; a + b·x + c·y) − w sobre una base L×B.

    w [kPa]: carga uniforme descendente que se descuenta (peso propio de la base
    y del relleno, que se equilibra sin flexionar la base). Con w = 0 es la
    presión de contacto.
    """

    a: float
    b: float
    c: float
    L: float
    B: float
    w: float = 0.0

    def __call__(self, x, y):
        s = self.a + self.b * np.asarray(x, dtype=float) + self.c * np.asarray(y, dtype=float)
        return np.where(s > 0.0, s, 0.0) - self.w

    def _rectangulo(self, x0, x1, y0, y1) -> _Poligono:
        x0, x1 = max(x0, -self.L / 2), min(x1, self.L / 2)
        y0, y1 = max(y0, -self.B / 2), min(y1, self.B / 2)
        if x1 <= x0 or y1 <= y0:
            return []
        return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]

    def integrar(self, x0: float, x1: float, y0: float, y1: float) -> tuple[float, float, float]:
        """(∫q, ∫q·x, ∫q·y) sobre el rectángulo [x0, x1] × [y0, y1], recortado
        por el contorno de la base."""
        rect = self._rectangulo(x0, x1, y0, y1)
        if not rect:
            return 0.0, 0.0, 0.0
        a, b, c = self.a, self.b, self.c
        A, Sx, Sy, Ixx, Ixy, Iyy = _momentos(_recortar(rect, a, b, c))
        F = a * A + b * Sx + c * Sy
        X = a * Sx + b * Ixx + c * Ixy
        Y = a * Sy + b * Ixy + c * Iyy
        if self.w:
            A, Sx, Sy, *_ = _momentos(rect)
            F, X, Y = F - self.w * A, X - self.w * Sx, Y - self.w * Sy
        return F, X, Y

    @property
    def area_contacto(self) -> float:
        rect = self._rectangulo(-self.L, self.L, -self.B, self.B)
        return _momentos(_recortar(rect, self.a, self.b, self.c))[0]

    @property
    def hay_despegue(self) -> bool:
        return self.a - abs(self.b) * self.L / 2 - abs(self.c) * self.B / 2 < -1e-9 * max(self.a, 1.0)

    @property
    def sigma_max(self) -> float:
        """Máxima presión de contacto [kPa] (en una esquina, sin descontar w)."""
        return max(0.0, self.a + abs(self.b) * self.L / 2 + abs(self.c) * self.B / 2)


def resolver_plano(N: float, e_x: float, e_y: float, L: float, B: float) -> tuple[float, float, float]:
    """Plano (a, b, c) de la presión de contacto que equilibra una carga vertical
    N > 0 con excentricidades e_x, e_y respecto del centro de la base L×B.

    Lanza ValueError si la resultante cae fuera de la planta (la base vuelca: no
    hay distribución de presiones de equilibrio)."""
    if N <= 0.0:
        raise ValueError("Se necesita una carga vertical de compresión para que haya presión de contacto.")
    ex, ey = e_x / L, e_y / B           # adimensional: base de lado 1 y N = 1
    if abs(ex) >= 0.5 - 1e-9 or abs(ey) >= 0.5 - 1e-9:
        raise ValueError(
            f"Resultante fuera de la planta de la base (e_x={e_x:.3f} m, e_y={e_y:.3f} m; "
            f"L/2={L / 2.0:.3f} m, B/2={B / 2.0:.3f} m): la base vuelca, no existe distribución "
            "de presión de contacto de equilibrio.")
    k = N / (L * B)
    if 6.0 * (abs(ex) + abs(ey)) <= 1.0 + 1e-12:
        p = np.array([1.0, 12.0 * ex, 12.0 * ey])            # toda la base en contacto
    else:
        p = _con_despegue(abs(ex), abs(ey)) * np.array([1.0, _signo(ex), _signo(ey)])
    return float(k * p[0]), float(k * p[1] / L), float(k * p[2] / B)


def _signo(v: float) -> float:
    return -1.0 if v < 0.0 else 1.0


_CUADRADO: _Poligono = [(-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)]


def _con_despegue(ex: float, ey: float):
    """Plano adimensional (base de lado 1, N = 1) con despegue parcial, para
    ex, ey ≥ 0.

    Dos casos tienen solución cerrada: la cuña (excentricidad en un solo eje) y
    la pirámide sobre una esquina (contacto triangular, con la resultante a un
    cuarto de cada cateto). En el resto se resuelve con Newton, que minimiza la
    energía complementaria ½∫σ² − p·(1, ex, ey), una función convexa."""
    gx, gy = 0.5 - ex, 0.5 - ey                 # distancia de la resultante a cada borde
    if gx <= 0.25 and gy <= 0.25:
        smax = 6.0 / (16.0 * gx * gy)           # catetos 4·gx y 4·gy
        b, c = smax / (4.0 * gx), smax / (4.0 * gy)
        return np.array([smax - 0.5 * (b + c), b, c])
    # Cuña en el eje de mayor excentricidad: solución exacta si la otra es nula
    # y punto de partida de Newton si no lo es.
    g, eje = (gx, 1) if ex >= ey else (gy, 2)
    largo = min(3.0 * g, 1.0)
    smax = 2.0 / largo
    p = np.zeros(3)
    p[eje] = smax / largo
    p[0] = smax - 0.5 * p[eje]
    if min(ex, ey) == 0.0:
        return p

    objetivo = np.array([1.0, ex, ey])

    def evaluar(q):
        A, Sx, Sy, Ixx, Ixy, Iyy = _momentos(_recortar(_CUADRADO, *q))
        J = np.array([[A, Sx, Sy], [Sx, Ixx, Ixy], [Sy, Ixy, Iyy]])
        Jq = J @ q
        return Jq - objetivo, J, 0.5 * float(q @ Jq) - float(q @ objetivo)

    R, J, E = evaluar(p)
    for _ in range(60):
        if np.abs(R).max() < 1e-11:
            break
        delta = np.linalg.solve(J, -R)
        paso, pendiente = 1.0, float(R @ delta)
        while paso > 1e-6:
            nuevo = evaluar(p + paso * delta)
            if nuevo[2] <= E + 1e-4 * paso * pendiente or np.abs(nuevo[0]).max() < 0.5 * np.abs(R).max():
                break
            paso *= 0.5
        else:
            break
        p, (R, J, E) = p + paso * delta, nuevo
    if np.abs(R).max() > 1e-6:
        raise ValueError(
            "No se alcanzó el equilibrio de la presión de contacto: la resultante está en el "
            "límite de la planta de la base (posible vuelco).")
    return p


def campo_neto(N: float, Mx: float, My: float, L: float, B: float, W: float) -> CampoPresion | None:
    """Reacción del suelo que flexiona y punzona la base, o None si no hay
    distribución de presiones de equilibrio (la base se levanta o vuelca).

    N [kN], Mx, My [kN·m]: cargas de las columnas referidas al centro de la base,
    en el plano de fundación. W [kN]: peso de la base y del relleno (con el factor
    de la carga permanente de la combinación), uniforme sobre la planta.

    El contacto se resuelve con la carga total N + W y después se descuenta W/A,
    que el suelo devuelve sin flexionar la base (C 13.2.6.3). Con toda la base en
    contacto coincide con repartir solo las cargas de columna; con despegue parcial
    no: el peso propio amplía la zona en contacto y, donde la base se separa del
    suelo, queda colgando (q = −W/A).
    """
    N_total = N + W
    if N_total <= 0.0:
        return None
    try:
        plano = resolver_plano(N_total, My / N_total, Mx / N_total, L, B)
    except ValueError:
        return None
    return CampoPresion(*plano, L, B, W / (L * B))
