"""Presión de viento sobre paneles FV según CIRSOC 102-25, usando el núcleo
de cálculo de Ingrowind (`Ingrowind/viento102`) como ÚNICA fuente normativa.

No reimplementa ninguna fórmula ni coeficiente: este módulo solo adapta las
unidades y los nombres del motor de Solar a las funciones de `viento102`, que
ya están verificadas artículo por artículo contra el reglamento.

Cubre:
- Paneles inclinados sobre techos planos o de baja pendiente (techo <= 7°):
  Art. 4.5.3, Ecs. (4.5-5)/(4.5-6), Fig. 4.5-7.
- Paneles de inclinación fija montados sobre el terreno: Art. 4.5.5, Ecs.
  (4.5-8)/(4.5-9), Fig. 4.5-10 (SOLO el término estático; ver advertencias).

NO cubre (devuelve el aviso correspondiente o no está implementado): paneles
paralelos al techo (Art. 4.5.4, requiere el GCp del Cap. 5 según la forma de la
cubierta), seguidores y la parte dinámica del Art. 4.5.5 (Fig. 4.5-11).

`viento102` vive en la carpeta hermana `Ingrowind/`; si no está disponible, las
funciones de este módulo levantan un ImportError que lo explica. Es una
estimación para diseño: el cálculo estructural definitivo debe validarlo un
ingeniero matriculado."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

try:
    import viento102  # noqa: F401
except ImportError:
    _INGROWIND_DIR = Path(__file__).resolve().parents[3] / "Ingrowind"
    if not getattr(sys, "frozen", False) and _INGROWIND_DIR.is_dir():
        # Al FINAL del path: nunca tapa un módulo propio de Solar.
        sys.path.append(str(_INGROWIND_DIR))
    try:
        import viento102  # noqa: F401
    except ImportError:  # pragma: no cover - depende de cómo se instaló
        viento102 = None

_MISSING_MESSAGE = (
    "No se encontró el núcleo de viento CIRSOC 102-25 (`viento102`, carpeta "
    "`Ingrowind/` del repositorio de la plataforma INGROMA). Ingroma Solar lo "
    "necesita para calcular la presión de viento sobre los paneles."
)


def _require_viento102() -> None:
    if viento102 is None:
        raise ImportError(_MISSING_MESSAGE)


def is_available() -> bool:
    """True si el núcleo `viento102` se pudo importar."""
    return viento102 is not None


@dataclass(frozen=True)
class PanelWindPressure:
    """Presión de diseño sobre un panel/elemento, en magnitudes POSITIVAS.

    `uplift_pa`: presión que aleja el panel de su soporte (succión, gobierna
    anclajes y lastre). `downward_pa`: presión hacia el soporte. Los
    coeficientes son los netos del reglamento, con los factores del artículo
    ya aplicados."""

    qh_pa: float
    uplift_pa: float
    downward_pa: float
    uplift_coefficient: float
    downward_coefficient: float
    reference: str
    warnings: list[str] = field(default_factory=list)


def _exposure(category: str):
    _require_viento102()
    from viento102.edificio_sprfv.tipos import CategoriaExposicion

    try:
        return CategoriaExposicion[category.upper()]
    except KeyError:
        raise ValueError("exposure_category debe ser 'B', 'C' o 'D' (CIRSOC 102-25 no define 'A')") from None


def compute_velocity_pressure_cirsoc102_pa(
    basic_wind_speed_ms: float,
    height_m: float,
    exposure_category: str = "C",
    topographic_factor: float = 1.0,
    directionality_factor: float = 0.85,
    altitude_m: float = 0.0,
) -> float:
    """Presión dinámica q a la altura dada [Pa], Art. 1.13.2, Ec. (1.13-1):
    q = 0,613·Kz·Kzt·Kd·Ke·V². Kz por la fórmula del Art. 1.13.1 y Ke del Art.
    1.12 según la altitud del terreno."""
    if basic_wind_speed_ms <= 0:
        raise ValueError("basic_wind_speed_ms debe ser positivo")
    category = _exposure(exposure_category)
    from viento102.edificio_sprfv.altitud import calcular_ke
    from viento102.edificio_sprfv.presion_dinamica import calcular_qz

    return calcular_qz(
        height_m, basic_wind_speed_ms, topographic_factor, directionality_factor,
        calcular_ke(altitude_m), category,
    )


def compute_roof_panel_wind_pressure(
    qh_pa: float,
    roof_zone: int,
    effective_area_m2: float,
    panel_tilt_deg: float,
    roof_height_m: float,
    roof_length_m: float,
    roof_width_m: float,
    chord_length_m: float,
    parapet_height_m: float = 0.0,
    is_exposed: bool = True,
) -> PanelWindPressure:
    """Panel inclinado sobre techo plano o de baja pendiente (Art. 4.5.3).

    `qh_pa` es la presión dinámica a la altura media de cubierta
    (`compute_velocity_pressure_cirsoc102_pa(…, height_m=roof_height_m)`).
    `roof_zone` es la zona del techo (1 = interior, 2 = perímetro de ancho 2h,
    3 = esquinas de 2h × 2h, Fig. 4.5-7): la deriva el usuario. `panel_tilt_deg`
    es el ángulo ω entre el panel y el techo (0°–35°). `roof_length_m` /
    `roof_width_m` son las dimensiones mayor y menor del techo (WL y WS).
    `chord_length_m` es la longitud de cuerda del panel (Lp, <= 2,10 m).

    `is_exposed=True` (por defecto, del lado seguro) aplica el factor de borde
    γE = 1,5 al levantamiento. El artículo exige además que el panel esté a
    <= 1,5·Lp del borde de su fila; eso no se deduce acá."""
    _require_viento102()
    from viento102.paneles_solares import techo_bajo_perfil as tb

    zone = {1: tb.ZonaPanelTecho.ZONA_1, 2: tb.ZonaPanelTecho.ZONA_2,
            3: tb.ZonaPanelTecho.ZONA_3}.get(roof_zone)
    if zone is None:
        raise ValueError("roof_zone debe ser 1, 2 o 3")
    if not 0.0 <= panel_tilt_deg <= 35.0:
        raise ValueError("panel_tilt_deg debe estar en [0, 35] (Art. 4.5.3)")

    an = tb.area_viento_normalizada(effective_area_m2, roof_height_m, roof_length_m, roof_width_m)
    cases = tb.calcular_gcrn(zone, an, panel_tilt_deg, parapet_height_m, roof_height_m,
                             chord_length_m, is_exposed)
    uplift_coefficient = abs(cases.negativo)
    downward_coefficient = abs(cases.positivo)

    warnings = []
    if chord_length_m > 2.10:
        warnings.append("Lp > 2,10 m: fuera del campo de aplicación del Art. 4.5.3.")
    if is_exposed:
        warnings.append(
            "γE = 1,5 asumido (panel expuesto). Si el panel está a más de 1,5·Lp del "
            "borde de su fila, corresponde is_exposed=False (menor succión).")
    return PanelWindPressure(
        qh_pa=qh_pa,
        uplift_pa=qh_pa * uplift_coefficient,
        downward_pa=qh_pa * downward_coefficient,
        uplift_coefficient=uplift_coefficient,
        downward_coefficient=downward_coefficient,
        reference="CIRSOC 102-25, Art. 4.5.3, Ecs. (4.5-5) y (4.5-6), Fig. 4.5-7",
        warnings=warnings,
    )


@dataclass(frozen=True)
class GroundPanelWindLoad(PanelWindPressure):
    """Como `PanelWindPressure`, más la fuerza normal y el momento de diseño
    (valores absolutos): Fn [N] y Mc [N·m] respecto del centro del panel."""

    normal_force_n: float = 0.0
    moment_nm: float = 0.0


def compute_ground_panel_wind_load(
    qh_pa: float,
    zone: int,
    area_m2: float,
    panel_tilt_deg: float,
    chord_length_m: float,
) -> GroundPanelWindLoad:
    """Panel de inclinación fija montado sobre el terreno (Art. 4.5.5),
    Ecs. (4.5-8) y (4.5-9) con los coeficientes ESTÁTICOS de la Fig. 4.5-10.

    `qh_pa` es la presión dinámica a la altura h del conjunto (Fig. 4.5-9).
    `zone`: 1 = interior protegido, 2 = perimetral (primeras hileras y borde de
    cada fila). `panel_tilt_deg` es el ángulo ω con el terreno (0°–60°);
    `chord_length_m` es la cuerda Lc del panel.

    SUBESTIMA el valor completo del artículo: falta el término dinámico
    (Fig. 4.5-11), que depende de la frecuencia natural de la estructura."""
    _require_viento102()
    from viento102.paneles_solares import terreno_inclinacion_fija as tf

    zones = {1: tf.ZonaPanelTerreno.ZONA_1, 2: tf.ZonaPanelTerreno.ZONA_2}
    if zone not in zones:
        raise ValueError("zone debe ser 1 o 2")
    gcgn = tf.gcgn_estatico(zones[zone], area_m2, panel_tilt_deg)
    gcgm = tf.gcgm_estatico(zones[zone], area_m2, panel_tilt_deg)
    force = tf.calcular_fuerza_diseno(qh_pa, gcgn, area_m2)
    moment = tf.calcular_momento_diseno(qh_pa, gcgm, area_m2, chord_length_m)
    pressure = qh_pa * gcgn
    return GroundPanelWindLoad(
        qh_pa=qh_pa,
        uplift_pa=pressure,
        downward_pa=pressure,
        uplift_coefficient=gcgn,
        downward_coefficient=gcgn,
        reference="CIRSOC 102-25, Art. 4.5.5, Ecs. (4.5-8) y (4.5-9), Fig. 4.5-10",
        warnings=[
            "Solo término ESTÁTICO: falta la parte dinámica (Fig. 4.5-11, requiere la "
            "frecuencia natural); la fuerza real puede ser mayor.",
            "Verificar los límites geométricos del Art. 4.5.5.1 con "
            "`check_ground_array_applicability`.",
        ],
        normal_force_n=force,
        moment_nm=moment,
    )


def check_ground_array_applicability(
    chord_length_m: float, array_width_m: float, tilt_deg: float, height_m: float,
    row_spacing_m: float, support_gap_m: float, longitudinal_gap_m: float,
    transverse_gap_m: float, number_of_rows: int,
) -> bool:
    """Condiciones geométricas del Art. 4.5.5.1 para usar los coeficientes de
    la Fig. 4.5-10 (Lc entre 1,8 y 4,4 m, al menos 3 filas, etc.)."""
    _require_viento102()
    from viento102.paneles_solares import terreno_inclinacion_fija as tf

    return tf.es_aplicable(tf.LimitesAplicabilidadPanelTerreno(
        lc=chord_length_m, wg=array_width_m, omega=tilt_deg, h=height_m, s=row_spacing_m,
        sp=support_gap_m, s_l=longitudinal_gap_m, s_t=transverse_gap_m, numero_filas=number_of_rows))
