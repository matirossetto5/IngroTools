"""Nombres en pantalla de las opciones de un caso: {valor guardado: texto}. Los usan la
interfaz de escritorio, la web y la memoria, para llamar igual a cada cosa."""

from __future__ import annotations

ARMADOS = {
    "simple": "Simple (un perfil)",
    "espalda_espalda": "Dos perfiles espalda con espalda",
    "tubo": "Tubo (dos C enfrentadas por las alas)",
}
CONDICIONES_APOYO = {"simple": "Simplemente apoyada", "continua": "Continua sobre varios pórticos"}
# Nivel con que se cargó la acción de viento W: es su factor en las combinaciones últimas.
NIVELES_VIENTO = {
    "1.6": "1,6 — W de servicio (CIRSOC 102-2005)",
    "1.5": "1,5 — W de servicio",
    "1.0": "1,0 — W último (CIRSOC 102-2025 / Ingrowind)",
}
ELEMENTOS_FLECHA = {"cubierta": "Cubierta (L/150)", "lateral": "Lateral (L/150)", "entrepiso": "Entrepiso (L/300)"}
UNIONES_APOYO = {"unida": "Unida (ala atornillada al apoyo)", "sin_unir": "Sin unir (solo apoyada)"}
CASOS_CARGA_APOYO = {"un_ala": "Una sola ala cargada", "dos_alas": "Las dos alas cargadas"}
POSICIONES_APOYO = {
    "automatica": "Automática (según el apoyo)",
    "extrema": "Extrema en todos los apoyos",
    "interior": "Interior en todos los apoyos",
}
# Tramos de `entrada.calcular_caso`, cuando la correa tiene más de uno.
TRAMOS = {
    "extremo": "Vanos extremos",
    "intermedio": "Vanos intermedios",
    "con_empalme": "Tramo con empalme",
    "sin_empalme": "Tramo sin empalme",
}

AYUDA_CASO_CARGA = ("Una sola ala: la carga o reacción opuesta más cercana está a más de 1,5·h del borde del apoyo "
                    "(caso normal). Las dos: está a 1,5·h o menos.")
AYUDA_POSICION = ("Automática: «extrema» en el primero y el último apoyo de la correa e «interior» en los demás. Forzar "
                  "«interior» solo corresponde si la correa sigue al menos 1,5·h más allá de los apoyos de los extremos.")


def clave_viento(factor: float) -> str:
    """Clave de `NIVELES_VIENTO` para ese factor."""
    return f"{factor:.1f}"
