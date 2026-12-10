"""Animación cualitativa del viento sobre la estructura de una ``Escena``.

Son líneas de corriente esquemáticas (no un cálculo CFD): partículas que entran por barlovento con la dirección de
``escena.viento``, suben para pasar por encima de lo que encuentran y vuelven a su altura después. El obstáculo se
arma de las propias caras de la escena: las que miran hacia arriba dan el techo de cada celda de una grilla en
planta y las que miran hacia abajo, el piso (así el viento pasa por debajo de un cartel o una marquesina).

No depende de Qt: ``FlujoViento.avanzar(dt)`` mueve las partículas y ``estelas()`` devuelve, para cada una, su
recorrido reciente en coordenadas del mundo."""

from __future__ import annotations

import math
import random
from collections import deque

import numpy as np
from matplotlib.path import Path

from reportes.escena_3d import Escena

CELDAS = 56  # lado de la grilla de obstáculos
PARTICULAS = 150
LARGO_ESTELA = 11  # puntos guardados por partícula
PASO_ESTELA = 0.035  # s entre puntos de la estela
_MARGEN = 0.12  # separación mínima sobre el obstáculo, relativa a la altura de la escena


class FlujoViento:
    def __init__(self, escena: Escena, semilla: int | None = 1) -> None:
        self.valido = False
        if escena.viento is None or not escena.caras:
            return
        d = (escena.viento.hasta[0] - escena.viento.desde[0], escena.viento.hasta[1] - escena.viento.desde[1])
        norma = math.hypot(*d)
        if norma < 1e-9:
            return
        self.dir = (d[0] / norma, d[1] / norma)
        self.lateral = (-self.dir[1], self.dir[0])
        self._rng = random.Random(semilla)

        puntos = np.array([p for c in escena.caras for p in c.poligono], dtype=float)
        minimos, maximos = puntos.min(axis=0), puntos.max(axis=0)
        self._x0, self._y0 = float(minimos[0]), float(minimos[1])
        x1, y1, zmax = (float(v) for v in maximos)
        self._zmax = max(float(zmax), 1e-6)
        ancho = max(x1 - self._x0, y1 - self._y0, 1e-6)
        pad = 0.08 * ancho
        self._x0 -= pad
        self._y0 -= pad
        self._lado = (ancho + 2 * pad) / CELDAS
        self._techo = np.zeros((CELDAS, CELDAS))
        self._piso = np.full((CELDAS, CELDAS), np.inf)
        self._rasterizar(escena)

        # Extensión del dominio a lo largo del viento (u) y a lo ancho (s), según la caja de la escena.
        esquinas = [(x, y) for x in (self._x0, self._x0 + CELDAS * self._lado)
                    for y in (self._y0, self._y0 + CELDAS * self._lado)]
        us = [x * self.dir[0] + y * self.dir[1] for x, y in esquinas]
        ss = [x * self.lateral[0] + y * self.lateral[1] for x, y in esquinas]
        self._u0, self._u1 = min(us), max(us)
        self._s0, self._s1 = min(ss), max(ss)
        self._rapidez = 0.30 * (self._u1 - self._u0)  # recorre el dominio en ~3 s
        self._largo_vista = 0.14 * (self._u1 - self._u0)
        self._reloj = 0.0
        self._particulas = [self._nueva(inicial=True) for _ in range(PARTICULAS)]
        self.valido = True

    # ------------------------------------------------------------------ obstáculos
    def _rasterizar(self, escena: Escena) -> None:
        cx = self._x0 + (np.arange(CELDAS) + 0.5) * self._lado
        cy = self._y0 + (np.arange(CELDAS) + 0.5) * self._lado
        gx, gy = np.meshgrid(cx, cy, indexing="ij")
        centros = np.column_stack([gx.ravel(), gy.ravel()])
        for cara in escena.caras:
            nx, ny, nz = cara.normal
            if abs(nz) < 0.2 or len(cara.poligono) < 3:
                continue
            poligono = np.array(cara.poligono, dtype=float)
            dentro = Path(poligono[:, :2]).contains_points(centros).reshape(CELDAS, CELDAS)
            if not dentro.any():
                continue
            px, py, pz = poligono[0]
            z = pz - (nx * (gx - px) + ny * (gy - py)) / nz  # plano de la cara
            if nz > 0:
                self._techo = np.where(dentro, np.maximum(self._techo, z), self._techo)
            else:
                self._piso = np.where(dentro, np.minimum(self._piso, z), self._piso)
        # Una cara que mira hacia arriba sin una que mire hacia abajo es un cuerpo apoyado en el piso.
        self._piso = np.where(np.isfinite(self._piso) | (self._techo <= 0), self._piso, 0.0)

    def _celda(self, x: float, y: float) -> tuple[int, int] | None:
        i, j = int((x - self._x0) / self._lado), int((y - self._y0) / self._lado)
        return (i, j) if 0 <= i < CELDAS and 0 <= j < CELDAS else None

    def _altura_libre(self, x: float, y: float, z: float) -> float:
        """Altura mínima que debe tener una partícula a esa altura base en (x, y); ``z`` si pasa libre."""
        celda = self._celda(x, y)
        if celda is None:
            return z
        techo, piso = self._techo[celda], self._piso[celda]
        if techo <= 0 or z < piso - _MARGEN * self._zmax:
            return z  # no hay nada, o pasa por debajo
        return max(z, techo + _MARGEN * self._zmax)

    # ------------------------------------------------------------------ partículas
    def _nueva(self, inicial: bool = False) -> dict:
        u = self._rng.uniform(self._u0, self._u1) if inicial else self._u0
        s = self._rng.uniform(self._s0, self._s1)
        base = self._rng.uniform(0.04, 1.35) * self._zmax
        x = u * self.dir[0] + s * self.lateral[0]
        y = u * self.dir[1] + s * self.lateral[1]
        return {"x": x, "y": y, "z": base, "base": base, "u": u, "v": self._rng.uniform(0.8, 1.25),
                "fase": self._rng.uniform(0, 2 * math.pi),
                "estela": deque([(x, y, base)], maxlen=LARGO_ESTELA), "t": self._rng.random() * PASO_ESTELA}

    def _techo_en(self, x: float, y: float) -> float:
        celda = self._celda(x, y)
        return float(self._techo[celda]) if celda is not None else 0.0

    def _en_estela(self, q: dict) -> bool:
        """La partícula ya pasó por encima de algo (hay techo detrás y ella va más alta) y ahora no hay nada debajo."""
        atras = self._techo_en(q["x"] - self.dir[0] * 0.6 * self._largo_vista, q["y"] - self.dir[1] * 0.6 * self._largo_vista)
        return atras > 0 and q["z"] >= atras and self._techo_en(q["x"], q["y"]) <= 0

    def _factor_velocidad(self, q: dict) -> float:
        adelante = self._techo_en(q["x"] + self.dir[0] * 0.8 * self._largo_vista, q["y"] + self.dir[1] * 0.8 * self._largo_vista)
        if self._en_estela(q):
            return 0.6
        if self._techo_en(q["x"], q["y"]) > 0 and q["z"] >= self._techo_en(q["x"], q["y"]):
            return 1.3  # por encima del cuerpo el flujo se acelera
        if adelante > 0 and q["z"] < adelante:
            return 0.7  # frente a la cara de barlovento
        return 1.0

    def intensidades(self) -> list[float]:
        """Opacidad 0..1 de cada partícula: aparece y se desvanece suavemente en los bordes del dominio."""
        borde = 0.10 * (self._u1 - self._u0)
        return [max(0.0, min(1.0, (q["u"] - self._u0) / borde, (self._u1 - q["u"]) / borde)) for q in self._particulas]

    def avanzar(self, dt: float) -> None:
        if not self.valido:
            return
        dt = min(dt, 0.1)
        for i, q in enumerate(self._particulas):
            # Velocidad local: frena al llegar al obstáculo, acelera al pasar por encima y se frena en la estela.
            paso = q["v"] * self._rapidez * dt * self._factor_velocidad(q)
            q["x"] += self.dir[0] * paso
            q["y"] += self.dir[1] * paso
            q["u"] += paso
            # Mira un poco hacia adelante: sube antes del obstáculo y baja después, no en escalón.
            objetivo = q["base"]
            for k in (0.0, 0.5, 1.0):
                objetivo = max(objetivo, self._altura_libre(q["x"] + self.dir[0] * self._largo_vista * k,
                                                            q["y"] + self.dir[1] * self._largo_vista * k, q["base"]))
            q["fase"] += dt * 9.0
            if self._en_estela(q):  # remolino suave detrás del obstáculo (solo hacia arriba: nunca entra en el cuerpo)
                objetivo += 0.07 * self._zmax * (0.5 + 0.5 * math.sin(q["fase"]))
            q["z"] += (objetivo - q["z"]) * min(1.0, 7.0 * dt)
            # Piso duro: el suavizado no deja que la partícula entre en el cuerpo en el borde de entrada.
            libre = self._altura_libre(q["x"], q["y"], q["base"])
            if libre > q["base"]:
                q["z"] = max(q["z"], libre - 0.5 * _MARGEN * self._zmax)
            q["t"] += dt
            if q["t"] >= PASO_ESTELA:
                q["t"] = 0.0
                q["estela"].append((q["x"], q["y"], q["z"]))
            if q["u"] > self._u1:
                self._particulas[i] = self._nueva()

    def estelas(self) -> list[list[tuple[float, float, float]]]:
        """Recorrido reciente de cada partícula (la cabeza es el último punto), con la posición actual al final."""
        return [list(q["estela"]) + [(q["x"], q["y"], q["z"])] for q in self._particulas]
