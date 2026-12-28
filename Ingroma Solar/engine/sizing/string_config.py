"""Compatibilidad eléctrica panel-inversor: cuántos paneles por string y
cuántos strings por MPPT son admisibles, según límites de tensión y
corriente del inversor. El cálculo detallado de caída de tensión,
protecciones y cortocircuito está en `engine.electrical`; acá solo se resuelve
la configuración serie/paralelo para el dimensionamiento."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from engine.catalog.inverter import Inverter
from engine.catalog.panel import PVModule
from engine.formatting import num

DEFAULT_MIN_CELL_TEMP_C = -10.0
DEFAULT_MAX_CELL_TEMP_C = 70.0
"""Temperaturas de celda de diseño cuando no hay clima del sitio. Con clima,
`design_cell_temperatures` nunca las hace menos exigentes, solo más."""

TMY_MIN_TEMP_MARGIN_C = 5.0
"""El año meteorológico típico (TMY) no trae la mínima récord: la mínima de
diseño se toma esta cantidad de grados por debajo de la mínima del TMY."""

CELL_ABOVE_AIR_AT_MAX_C = 30.0
"""Calentamiento de la celda sobre el aire a pleno sol (≈ 1000 W/m², montaje
sobre techo o estructura abierta): orden de magnitud habitual de NOCT."""


def design_cell_temperatures(weather) -> tuple[float, float]:
    """Temperaturas de celda mínima y máxima de diseño del sitio [°C].

    - mínima: la Voc más alta se da al amanecer de los días más fríos, con la
      celda a la temperatura del aire: mínima del TMY menos un margen, y nunca
      más templada que `DEFAULT_MIN_CELL_TEMP_C`. Antes se usaba -10 °C fijo
      en todo el país: en Patagonia, la Puna o la cordillera la Voc real del
      string podía superar la tensión máxima del inversor.
    - máxima: máxima del aire más el calentamiento a pleno sol, nunca menos
      que `DEFAULT_MAX_CELL_TEMP_C`.
    """
    data = getattr(weather, "data", None)
    if data is None or "temp_air" not in data or data["temp_air"].dropna().empty:
        return DEFAULT_MIN_CELL_TEMP_C, DEFAULT_MAX_CELL_TEMP_C
    temp = data["temp_air"].dropna()
    t_min = min(DEFAULT_MIN_CELL_TEMP_C, float(math.floor(temp.min() - TMY_MIN_TEMP_MARGIN_C)))
    t_max = max(DEFAULT_MAX_CELL_TEMP_C, float(math.ceil(temp.max() + CELL_ABOVE_AIR_AT_MAX_C)))
    return t_min, t_max


class PanelInverterMismatchError(ValueError):
    """El panel y el inversor no admiten ningún largo de string: ninguna
    cantidad de paneles en serie entra a la vez en el rango MPPT en caliente
    y bajo los techos de tensión en frío. Lleva los datos del caso para que
    quien lo atrape pueda recomendar alternativas (ver
    `engine.sizing.compatibility`)."""

    def __init__(
        self, message: str, panel: PVModule, inverter: Inverter, min_panels: int, max_panels: int,
        min_cell_temp_c: float, max_cell_temp_c: float,
    ):
        super().__init__(message)
        self.panel = panel
        self.inverter = inverter
        self.min_panels = min_panels
        self.max_panels = max_panels
        self.min_cell_temp_c = min_cell_temp_c
        self.max_cell_temp_c = max_cell_temp_c


def string_length_window(voc_cold, vmp_hot, vmp_cold, vdc_max_v, mppt_low_v, mppt_high_v, module_max_v=None):
    """Mínimo y máximo de paneles por string (escalares o arrays numpy).

    - mínimo: la Vmp en caliente del string debe alcanzar el piso MPPT;
    - máximo: la Voc en frío no debe superar la tensión DC máxima del inversor
      ni la tensión máxima del sistema del panel (`module_max_v`, si se pasa),
      ni la Vmp en frío el techo MPPT.
    Vectorizado para poder evaluar miles de equipos del catálogo de una vez."""
    voltage_limit = np.asarray(vdc_max_v, dtype=float)
    if module_max_v is not None:
        voltage_limit = np.minimum(voltage_limit, np.asarray(module_max_v, dtype=float))
    min_panels = np.maximum(1, np.ceil(np.asarray(mppt_low_v) / vmp_hot))
    max_panels = np.minimum(np.floor(voltage_limit / voc_cold), np.floor(np.asarray(mppt_high_v) / vmp_cold))
    return min_panels, max_panels


def string_voltage_limit(panel: PVModule, inverter: Inverter) -> tuple[float, str]:
    """Tensión DC máxima que no puede superar la Voc en frío del string y quién
    la impone: la menor entre la del inversor y la del panel (ficha o 1000 V
    supuestos). El texto sirve para los mensajes al usuario."""
    module_v = panel.design_max_system_voltage_v
    if module_v < inverter.vdc_max_v:
        origin = "supuesta, sin dato en la ficha" if panel.max_system_voltage_assumed else "de la ficha"
        return module_v, f"tensión máxima del sistema del panel ({num(module_v)} V, {origin})"
    return inverter.vdc_max_v, f"tensión máxima del inversor ({num(inverter.vdc_max_v)} V)"


@dataclass
class StringLimits:
    min_panels_per_string: int
    max_panels_per_string: int
    max_strings_per_mppt: int
    """Strings en paralelo que admite UNA entrada MPPT (por su corriente)."""
    n_mppt: int = 1
    """Entradas MPPT del inversor."""

    @property
    def max_strings_per_inverter(self) -> int:
        return self.max_strings_per_mppt * self.n_mppt


@dataclass
class StringConfiguration:
    """Strings iguales de un inversor, repartidos lo más parejo posible entre
    `mppt_inputs` entradas MPPT."""

    panels_per_string: int
    strings_per_inverter: int
    n_panels: int
    mppt_inputs: int = 1
    """Entradas MPPT que se usan (≤ las del inversor y ≤ la cantidad de strings)."""

    def __post_init__(self) -> None:
        if self.mppt_inputs < 1 or self.mppt_inputs > max(1, self.strings_per_inverter):
            raise ValueError("mppt_inputs debe estar entre 1 y la cantidad de strings")

    @property
    def strings_by_mppt(self) -> list[int]:
        """Strings en cada entrada MPPT usada (las primeras llevan uno más si no reparte justo)."""
        base, extra = divmod(self.strings_per_inverter, self.mppt_inputs)
        return [base + 1] * extra + [base] * (self.mppt_inputs - extra)

    @property
    def max_strings_per_mppt(self) -> int:
        """Strings en paralelo en la entrada MPPT más cargada: define el fusible
        de string y la corriente que tiene que soportar esa entrada."""
        return -(-self.strings_per_inverter // self.mppt_inputs)

    @property
    def mppt_label(self) -> str:
        """P. ej. «3 strings en 2 MPPT (2 + 1)» o «2 strings en 1 MPPT»."""
        n = self.strings_per_inverter
        text = f"{n} {'string' if n == 1 else 'strings'} en {self.mppt_inputs} MPPT"
        if self.mppt_inputs > 1:
            text += " (" + " + ".join(str(k) for k in self.strings_by_mppt) + ")"
        return text


def compute_string_limits(
    panel: PVModule,
    inverter: Inverter,
    min_cell_temp_c: float = DEFAULT_MIN_CELL_TEMP_C,
    max_cell_temp_c: float = DEFAULT_MAX_CELL_TEMP_C,
) -> StringLimits:
    """Límites de configuración serie/paralelo entre un panel y un inversor.

    - `max_panels_per_string`: la Voc a la temperatura mínima de diseño no
      debe superar la tensión máxima DC del inversor ni la tensión máxima del
      sistema del panel (1000 V si la ficha no la trae).
    - `min_panels_per_string`: la Vmp a la temperatura máxima de diseño debe
      quedar dentro del rango MPPT del inversor.
    - `max_strings_per_mppt`: la corriente de cortocircuito combinada de los
      strings de una entrada no debe superar la corriente por MPPT del
      inversor (`Inverter.mppt_current_limit_a`); el inversor admite eso por
      cada una de sus `n_mppt` entradas.

    Voc se corrige con `beta_oc`; Vmp con `panel.beta_vmp`, estimado desde γ_Pmp y
    α_Isc (más negativo que `beta_oc` en silicio): corregir Vmp con el coeficiente
    de Voc subestimaba su caída en caliente (string corto para el piso MPPT) y su
    subida en frío.
    """
    voc_at_min_temp = panel.v_oc_ref + panel.beta_oc * (min_cell_temp_c - 25.0)
    vmp_at_max_temp = panel.v_mp_ref + panel.beta_vmp * (max_cell_temp_c - 25.0)
    vmp_at_min_temp = panel.v_mp_ref + panel.beta_vmp * (min_cell_temp_c - 25.0)
    if min(voc_at_min_temp, vmp_at_max_temp, vmp_at_min_temp) <= 0:
        raise ValueError(
            f"Los coeficientes de temperatura del panel '{panel.name}' dan tensiones no positivas "
            "en las temperaturas de diseño: revisá sus datos."
        )

    min_panels, max_panels = string_length_window(
        voc_at_min_temp, vmp_at_max_temp, vmp_at_min_temp,
        inverter.vdc_max_v, inverter.mppt_low_v, inverter.mppt_high_v,
        module_max_v=panel.design_max_system_voltage_v,
    )
    _, limit_text = string_voltage_limit(panel, inverter)
    min_panels, max_panels = int(min_panels), int(max_panels)
    if max_panels < 1:
        raise PanelInverterMismatchError(
            f"El panel '{panel.name}' no es compatible con el inversor '{inverter.name}': un solo panel en frío "
            f"({num(min_cell_temp_c)} °C) da {num(voc_at_min_temp)} V de Voc / {num(vmp_at_min_temp)} V de Vmp, por "
            f"encima de la {limit_text} o del rango MPPT ({num(inverter.mppt_high_v)} V).",
            panel, inverter, min_panels, max_panels, min_cell_temp_c, max_cell_temp_c,
        )
    if min_panels > max_panels:
        raise PanelInverterMismatchError(
            f"El panel '{panel.name}' no es compatible con el inversor '{inverter.name}': para entrar al rango MPPT "
            f"en caliente ({num(max_cell_temp_c)} °C, desde {num(inverter.mppt_low_v)} V) el string necesita al menos "
            f"{min_panels} paneles, pero con más de {max_panels} superaría en frío ({num(min_cell_temp_c)} °C) la "
            f"{limit_text} o el techo MPPT ({num(inverter.mppt_high_v)} V). "
            "Elegí otro inversor o panel.",
            panel, inverter, min_panels, max_panels, min_cell_temp_c, max_cell_temp_c,
        )

    max_strings = max(1, math.floor(inverter.mppt_current_limit_a / panel.i_sc_ref))

    return StringLimits(
        min_panels_per_string=min_panels,
        max_panels_per_string=max_panels,
        max_strings_per_mppt=max_strings,
        n_mppt=inverter.n_mppt,
    )


def pick_string_configuration(n_panels: int, limits: StringLimits) -> StringConfiguration:
    """Configuración serie/paralelo para al menos `n_panels` paneles, con
    todos los strings del mismo largo (el modelo no representa strings
    cortos) y dentro de los límites de tensión y corriente.

    Entre las admisibles elige la que menos paneles agrega por encima de
    `n_panels` y, a igual cantidad, la de menos strings (strings más largos:
    más tensión, menos corriente y menos protecciones). P. ej. 13 paneles con
    strings de 4 a 6 dan 3 x 5 = 15, no 3 x 6 = 18."""
    if n_panels < limits.min_panels_per_string:
        raise ValueError(
            f"Se necesitan al menos {limits.min_panels_per_string} paneles para armar un string válido"
        )
    if limits.min_panels_per_string > limits.max_panels_per_string:
        raise ValueError("Los límites de string son incompatibles (mínimo mayor que máximo)")

    min_strings = math.ceil(n_panels / limits.max_panels_per_string)
    if min_strings > limits.max_strings_per_inverter:
        raise ValueError(
            f"Se requieren {min_strings} strings en paralelo, por encima del máximo que admite el inversor "
            f"({limits.max_strings_per_mppt} por MPPT × {limits.n_mppt} MPPT)"
        )

    best: tuple[int, int] | None = None  # (paneles por string, strings)
    for strings in range(min_strings, limits.max_strings_per_inverter + 1):
        if best is not None and strings * limits.min_panels_per_string >= best[0] * best[1]:
            break  # con más strings ya no se puede cablear menos paneles
        panels_per_string = max(limits.min_panels_per_string, math.ceil(n_panels / strings))
        if best is None or panels_per_string * strings < best[0] * best[1]:
            best = (panels_per_string, strings)
        if panels_per_string * strings == n_panels:
            break

    panels_per_string, strings = best  # type: ignore[misc]
    # Se devuelve la cantidad realmente cableada (puede superar a la pedida)
    # para que quien haga BOM, cableado y protecciones no subestime el array.
    # Los strings se reparten en todas las entradas posibles: menos strings en
    # paralelo por MPPT (menos corriente, y con ≤ 2 por entrada sin fusibles).
    return StringConfiguration(
        panels_per_string=panels_per_string,
        strings_per_inverter=strings,
        n_panels=panels_per_string * strings,
        mppt_inputs=min(limits.n_mppt, strings),
    )


DEFAULT_MAX_DC_AC_RATIO = 1.25


def max_panels_per_inverter(
    panel: PVModule, inverter: Inverter, limits: StringLimits, max_dc_ac_ratio: float = DEFAULT_MAX_DC_AC_RATIO
) -> int:
    """Paneles que admite un inversor: lo que entra en strings/MPPT y lo que
    permite la relación DC/AC máxima (potencia STC del arreglo / potencia AC
    nominal del inversor). Nunca menos que un string mínimo."""
    by_strings = limits.max_panels_per_string * limits.max_strings_per_inverter
    by_power = math.floor(inverter.pac_max_w * max_dc_ac_ratio / panel.stc_power_w)
    return max(limits.min_panels_per_string, min(by_strings, by_power))


def split_panels_across_inverters(
    n_panels: int, panel: PVModule, inverter: Inverter, max_dc_ac_ratio: float = DEFAULT_MAX_DC_AC_RATIO,
    min_cell_temp_c: float = DEFAULT_MIN_CELL_TEMP_C, max_cell_temp_c: float = DEFAULT_MAX_CELL_TEMP_C,
) -> list[StringConfiguration]:
    """Reparte `n_panels` entre la menor cantidad de inversores iguales que
    respete strings/MPPT y la relación DC/AC máxima, lo más parejo posible.
    Devuelve la configuración de strings de cada inversor (una por inversor).
    Ningún inversor queda con menos paneles que un string mínimo (si el
    reparto da menos, ese inversor completa su string mínimo)."""
    if n_panels <= 0:
        raise ValueError("La cantidad de paneles debe ser positiva")
    limits = compute_string_limits(panel, inverter, min_cell_temp_c, max_cell_temp_c)
    per_inverter_max = max_panels_per_inverter(panel, inverter, limits, max_dc_ac_ratio)
    n_inverters = max(1, math.ceil(n_panels / per_inverter_max))
    base, remainder = divmod(n_panels, n_inverters)
    targets = [base + 1] * remainder + [base] * (n_inverters - remainder)
    return [pick_string_configuration(max(target, limits.min_panels_per_string), limits) for target in targets]
