"""Categoría de exposición del terreno.

Fuente normativa: CIRSOC 102-25, Art. 1.7.3 "Categorías de exposición"
(Cap. 1, pág. 29-30).

En este bloque la categoría de exposición (B/C/D) es un dato de entrada
directo del usuario (así lo define el prompt de arranque). La derivación
automática a partir de distancias de fetch / rugosidad de terreno que
describe el Art. 1.7.3 (450 m, 800 m ó 20h para B; 1500 m ó 20h para D;
C en cualquier otro caso) queda fuera de alcance de este bloque y debe
verificarse contra el PDF si se decide implementarla más adelante.

Nota verificada: esta edición 2025 no define Categoría de exposición A
(remplazada; ver comentario C 1.7.3). Por eso ``CategoriaExposicion`` solo
admite B, C y D (tipos.py).
"""

from __future__ import annotations

from .constantes_terreno import ConstantesExposicion, obtener_constantes_exposicion
from .tipos import CategoriaExposicion


def clasificar_exposicion(categoria: CategoriaExposicion) -> ConstantesExposicion:
    """Devuelve las constantes de terreno (Tabla 1.9-1) de una exposición.

    Fuente: CIRSOC 102-25, Art. 1.7.3 (categoría) + Tabla 1.9-1 (constantes).
    """

    return obtener_constantes_exposicion(categoria)
