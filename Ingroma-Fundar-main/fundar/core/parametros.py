"""
Parámetros normativos centralizados (CIRSOC 201-2025 / CIRSOC 101-2025).

REGLA DE DISEÑO (§7 de la spec): ningún valor de norma debe estar disperso
por el código. Todo factor φ, límite, FS o constante vive acá, con su
referencia. Así se auditan en un solo lugar contra el PDF oficial.

Unidades canónicas internas: kN, m, MPa, kN·m.

# TODO: verificar números de artículo exactos contra el PDF oficial de
#       CIRSOC 201-2025. Donde no hay certeza se cita el capítulo.
"""

from __future__ import annotations

from dataclasses import dataclass


# ---------------------------------------------------------------------------
# Factores de reducción de resistencia φ  (CIRSOC 201-2025, Cap. 21 mapa ACI 318-19)
# ---------------------------------------------------------------------------
PHI_FLEXION_TRACCION = 0.90   # sección controlada por tracción (εt ≥ 0.005)
PHI_CORTE = 0.75              # corte y torsión
PHI_APLASTAMIENTO = 0.65      # aplastamiento del hormigón
PHI_COMPRESION_CONTROLADA_ESTRIBOS = 0.65  # flexocompresión, columnas con estribos (Tabla 21.2.2)
PHI_PEDESTAL_SIMPLE = 0.60    # hormigón estructural simple (Cap. 14 / art. 21.2.1)

# Deformación del acero que define "controlada por tracción"
EPS_CONTROL_TRACCION = 0.005  # CIRSOC 201-2025 (Cap. 21 mapa ACI 318-19)

# ---------------------------------------------------------------------------
# Esbeltez de columnas (art. 6.2.5): límite de "columna corta" (no requiere
# amplificación de momentos por efectos de segundo orden). Se adopta el
# límite más exigente (curvatura simple / no arriostrada), del lado de la
# seguridad, dado que el modelo no distingue M1/M2 en los extremos del tronco.
# ---------------------------------------------------------------------------
ESBELTEZ_LIMITE_TRONCO = 22.0   # kLu/r

# Cuantía de armadura longitudinal en columnas (art. 10.6.1.1).
CUANTIA_MIN_COLUMNA = 0.01
CUANTIA_MAX_COLUMNA = 0.08
N_BARRAS_MIN_COLUMNA_ESTRIBOS = 4  # art. 10.7.3.1 (columnas con estribos rectangulares)


# ---------------------------------------------------------------------------
# Detallado y durabilidad — recubrimientos especificados (Tabla 20.5.1.3.1)
# ---------------------------------------------------------------------------
# (a) Hormigón de fundaciones colado sobre capa de limpieza (caso típico de
#     bases aisladas en Argentina).
REC_FUNDACION_CON_LIMPIEZA_CONTROL = 0.055  # m, bajo control de ejecución
REC_FUNDACION_CON_LIMPIEZA_OTROS = 0.060    # m, resto de los casos

# (b) Hormigón en contacto vertical directo con el suelo (sin capa de
#     limpieza), expuesto al aire libre.
REC_SUELO_DB_MAYOR16_CONTROL = 0.040
REC_SUELO_DB_MAYOR16_OTROS = 0.045
REC_SUELO_DB_MENOR_IGUAL16_CONTROL = 0.035
REC_SUELO_DB_MENOR_IGUAL16_OTROS = 0.040


# ---------------------------------------------------------------------------
# Factores de seguridad geotécnicos (bibliografía; configurables por proyecto)
# CIRSOC 201 Cap. 13 remite a bibliografía específica (Bowles, Das, Terzaghi).
# ---------------------------------------------------------------------------
FS_VUELCO_DEFAULT = 1.5
FS_DESLIZAMIENTO_DEFAULT = 1.5
FS_CAPACIDAD_PORTANTE_DEFAULT = 3.0  # q_ult / FS cuando se calcula desde c, φ, γ
FS_LEVANTAMIENTO_DEFAULT = 1.5  # peso resistente / tracción, arranque de columna (Bloque B)

# Asentamiento admisible (A.5): NO es un valor normativo fijo — depende del
# tipo de estructura, su sensibilidad y el criterio del proyectista. El valor
# por defecto (25 mm) es una referencia habitual en bibliografía (en el
# entorno de los límites discutidos por Skempton & MacDonald, 1956, y Sowers,
# para bases aisladas) y DEBE ajustarse según el proyecto real.
ASENTAMIENTO_ADMISIBLE_DEFAULT = 0.025  # m


@dataclass(frozen=True)
class FactoresProyecto:
    """Factores de seguridad y criterios configurables por proyecto.

    Permite que cada proyecto ajuste los FS sin tocar el motor.
    """

    fs_vuelco: float = FS_VUELCO_DEFAULT
    fs_deslizamiento: float = FS_DESLIZAMIENTO_DEFAULT
    fs_capacidad_portante: float = FS_CAPACIDAD_PORTANTE_DEFAULT
    asentamiento_admisible: float = ASENTAMIENTO_ADMISIBLE_DEFAULT
    fs_levantamiento: float = FS_LEVANTAMIENTO_DEFAULT

    def __post_init__(self) -> None:
        for nombre, val in (
            ("fs_vuelco", self.fs_vuelco),
            ("fs_deslizamiento", self.fs_deslizamiento),
            ("fs_capacidad_portante", self.fs_capacidad_portante),
            ("asentamiento_admisible", self.asentamiento_admisible),
            ("fs_levantamiento", self.fs_levantamiento),
        ):
            if val <= 0:
                raise ValueError(f"{nombre} debe ser > 0")


# ---------------------------------------------------------------------------
# λ (hormigón de peso normal). El efecto tamaño λs se calcula por elemento
# en el módulo estructural (depende de d), no es constante global.
# ---------------------------------------------------------------------------
LAMBDA_PESO_NORMAL = 1.0
