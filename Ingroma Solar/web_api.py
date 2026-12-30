"""Puente de Ingroma Solar para la versión web (Pyodide, en el navegador): cotización rápida.

Reutiliza tal cual el motor de escritorio (`engine.quick.build_quick_quote` y la propuesta HTML para el cliente):
acá solo vive lo que en la aplicación de escritorio hace la interfaz Qt:

* la **especificación del formulario** (ciudad, consumo, precio del kWh, techo, supuestos y datos de la propuesta);
* el **clima**: el año típico (TMY) de PVGIS de cada ciudad viene ya descargado con la app (`web/public/clima/`, lo arma
  `web/scripts/bajar_clima.py`); el navegador lo pasa a Python como JSON y este módulo lo convierte en la misma serie
  horaria que usa el escritorio. Sin PVGIS (sin conexión) se usa la estimación de cielo despejado, igual que
  el escritorio, y la propuesta lo avisa;
* el resultado en JSON: tres ofertas, producción mensual, flujo de fondos y la propuesta HTML de cada oferta.

Todo entra y sale como JSON (texto).
"""

from __future__ import annotations

import datetime as dt
import json
import re
import unicodedata

import pandas as pd
from pvlib.location import Location

from engine.climate import hourly_matrix, monthly_climate
from engine.climate.weather import WeatherSeries
from engine.diagrams.charts import (
    bar_chart_svg,
    cashflow_chart_svg,
    heatmap_svg,
    line_chart_svg,
)
from engine.diagrams.sun_path import sun_path_svg
from engine.formatting import num_trim, read_number
from engine.models import CountryCode, Site
from engine.months import MONTH_LABELS, MONTH_NAMES
from engine.quick import (
    ARGENTINE_CITIES,
    QuickAssumptions,
    build_quick_quote,
    find_city,
)
from engine.reports.company import CompanyProfile
from engine.reports.quick_proposal import (
    QuickProposalData,
    generate_quick_proposal_html,
)

ANIO_TMY = 2023  # año sin bisiestos al que se llevan los doce meses del TMY (cada mes viene de un año distinto)

SUPUESTOS = QuickAssumptions()
COORDENADAS = "coordenadas"  # valor del combo de ciudad para una ubicación propia


def _f(valor: float) -> str:
    return f"{valor:g}"


def _spec() -> list[dict]:
    meses = [{"tipo": "num", "k": f"mes_{i + 1}", "etiqueta": MONTH_LABELS[i], "unidad": "kWh"} for i in range(12)]
    return [
        {
            "titulo": "Ubicación y consumo", "abierta": True, "campos": [
                {"tipo": "combo", "k": "ciudad", "etiqueta": "Ciudad", "opciones": [[c.label, c.label] for c in ARGENTINE_CITIES]
                 + [[COORDENADAS, "Otra ubicación (coordenadas)…"]]},
                {"tipo": "num", "k": "lat", "etiqueta": "Latitud", "unidad": "°", "si": {"ciudad": [COORDENADAS]},
                 "ayuda": "Negativa al sur del ecuador (Argentina: entre -22 y -55). Se puede copiar de Google Maps."},
                {"tipo": "num", "k": "lon", "etiqueta": "Longitud", "unidad": "°", "si": {"ciudad": [COORDENADAS]},
                 "ayuda": "Negativa al oeste de Greenwich (Argentina: entre -53 y -74)."},
                {"tipo": "num", "k": "alt", "etiqueta": "Altitud", "unidad": "m", "si": {"ciudad": [COORDENADAS]}},
                {"tipo": "nota", "si": {"ciudad": [COORDENADAS]},
                 "etiqueta": "El clima de una ubicación propia se pide a PVGIS en el momento (hace falta internet la primera vez)."},
                {"tipo": "num", "k": "consumo_anual", "etiqueta": "Consumo anual", "unidad": "kWh/año",
                 "ayuda": "Sumá los kWh de las facturas de 12 meses. Si cargás los meses de abajo, se usa esa suma."},
                {"tipo": "num", "k": "precio_kwh", "etiqueta": "Precio del kWh", "unidad": "$/kWh",
                 "ayuda": "Precio medio con impuestos: total de la factura dividido los kWh."},
                {"tipo": "num", "k": "area_techo", "etiqueta": "Techo disponible", "unidad": "m²",
                 "ayuda": "Opcional. Limita la cantidad de paneles a lo que entra (70 % utilizable)."},
            ],
        },
        {
            "titulo": "Consumo mes a mes (opcional)", "abierta": False, "campos": [
                {"tipo": "nota", "etiqueta": "Con los 12 meses el ahorro se calcula mes por mes y se dibuja el gráfico de consumo "
                                             "contra generación. Si queda vacío, el consumo anual se reparte parejo."},
                *meses,
            ],
        },
        {
            "titulo": "Supuestos económicos", "abierta": False, "campos": [
                {"tipo": "num", "k": "costo_wp", "etiqueta": "Costo llave en mano", "unidad": "USD/Wp"},
                {"tipo": "num", "k": "dolar", "etiqueta": "Dólar", "unidad": "$/USD"},
                {"tipo": "num", "k": "autoconsumo", "etiqueta": "Consumo durante el día", "unidad": "%",
                 "ayuda": "Parte del consumo que ocurre mientras hay sol (sin baterías)."},
                {"tipo": "num", "k": "precio_inyeccion", "etiqueta": "Precio de la energía inyectada", "unidad": "% del de compra"},
                {"tipo": "num", "k": "aumento_tarifa", "etiqueta": "Aumento anual de tarifa", "unidad": "%/año",
                 "ayuda": "Por encima de la inflación. 0 = valores de hoy."},
                {"tipo": "num", "k": "degradacion", "etiqueta": "Degradación de los paneles", "unidad": "%/año"},
                {"tipo": "num", "k": "anios", "etiqueta": "Vida útil considerada", "unidad": "años"},
                {"tipo": "num", "k": "mantenimiento", "etiqueta": "Mantenimiento anual", "unidad": "% de la inversión"},
                {"tipo": "num", "k": "panel_wp", "etiqueta": "Potencia de cada panel", "unidad": "Wp"},
                {"tipo": "num", "k": "panel_m2", "etiqueta": "Superficie de cada panel", "unidad": "m²"},
            ],
        },
        {
            "titulo": "Datos de la propuesta", "abierta": False, "campos": [
                {"tipo": "texto", "k": "cliente", "etiqueta": "Cliente"},
                {"tipo": "texto", "k": "lugar", "etiqueta": "Lugar de la obra"},
                {"tipo": "texto", "k": "empresa", "etiqueta": "Empresa"},
                {"tipo": "texto", "k": "telefono", "etiqueta": "Teléfono"},
                {"tipo": "texto", "k": "mail", "etiqueta": "Correo"},
                {"tipo": "texto", "k": "profesional", "etiqueta": "Profesional responsable"},
            ],
        },
    ]


def _defectos() -> dict[str, str]:
    a = SUPUESTOS
    d = {
        "ciudad": (find_city("Córdoba") or ARGENTINE_CITIES[0]).label,
        "consumo_anual": "4800", "precio_kwh": "90", "area_techo": "",
        "costo_wp": _f(a.cost_per_wp_usd), "dolar": _f(a.usd_rate), "autoconsumo": _f(a.self_consumption_ratio * 100),
        "precio_inyeccion": _f(a.export_price_fraction * 100), "aumento_tarifa": _f(a.tariff_escalation * 100),
        "degradacion": _f(a.degradation * 100), "anios": _f(a.years), "mantenimiento": _f(a.om_fraction_of_capex * 100),
        "panel_wp": _f(a.panel_wp), "panel_m2": _f(a.panel_area_m2),
        "lat": "", "lon": "", "alt": "0",
        "cliente": "", "lugar": "", "empresa": "", "telefono": "", "mail": "", "profesional": "",
    }
    d.update({f"mes_{i + 1}": "" for i in range(12)})
    return d


def archivo_clima(etiqueta: str) -> str:
    """Archivo (relativo a la app) con el TMY de PVGIS ya descargado de una ciudad: `clima/cordoba-cordoba.json`.
    Lo genera `web/scripts/bajar_clima.py` (PVGIS no se puede consultar directo desde el navegador)."""
    ascii_ = unicodedata.normalize("NFKD", etiqueta).encode("ascii", "ignore").decode().lower()
    return "clima/" + re.sub(r"[^a-z0-9]+", "-", ascii_).strip("-") + ".json"


def catalogos() -> str:
    """Formularios, valores iniciales y ciudades (con coordenadas, para que el navegador pida el clima)."""
    return json.dumps({
        "tipologias": [{"id": "rapida", "titulo": "Cotización rápida", "secciones": _spec(), "defectos": _defectos(), "hipotesis": []}],
        "tipos_accion": [],
        "ciudades": [{"etiqueta": c.label, "lat": c.latitude, "lon": c.longitude, "alt": c.altitude_m, "clima": archivo_clima(c.label)}
                     for c in ARGENTINE_CITIES],
    }, ensure_ascii=False)


# ---------------------------------------------------------------------------------------------------------- clima

def clima_pvgis(sitio, tmy: dict) -> WeatherSeries:
    """Convierte la respuesta JSON de PVGIS (`/tmy?outputformat=json`) en la serie horaria del motor."""
    filas = tmy["outputs"]["tmy_hourly"]
    if len(filas) < 8000:
        raise ValueError("El clima de PVGIS vino incompleto")
    tiempos = pd.to_datetime([f["time(UTC)"] for f in filas], format="%Y%m%d:%H%M", utc=True)
    df = pd.DataFrame({
        "ghi": [float(f["G(h)"]) for f in filas], "dni": [float(f["Gb(n)"]) for f in filas],
        "dhi": [float(f["Gd(h)"]) for f in filas], "temp_air": [float(f["T2m"]) for f in filas],
        "wind_speed": [float(f["WS10m"]) for f in filas],
    }, index=tiempos)
    df = df[~((df.index.month == 2) & (df.index.day == 29))]
    df.index = df.index.map(lambda t: t.replace(year=ANIO_TMY))
    df = df.sort_index()
    df.index.name = None
    meta = {}
    try:
        ent = tmy.get("inputs", {}).get("location", {})
        meta = {"latitude": ent.get("latitude"), "longitude": ent.get("longitude"), "elevation": ent.get("elevation")}
    except AttributeError:
        pass
    return WeatherSeries(data=df, source="pvgis_tmy", site=sitio, metadata=meta)


def clima_despejado(sitio) -> WeatherSeries:
    """Estimación de cielo despejado (como el escritorio sin PVGIS): sobrestima la producción, no hay nubes."""
    indice = pd.date_range(f"{ANIO_TMY}-01-01", f"{ANIO_TMY + 1}-01-01", freq="1h", tz="UTC", inclusive="left")
    cielo = Location(sitio.latitude, sitio.longitude, altitude=sitio.altitude_m).get_clearsky(indice)
    df = cielo[["ghi", "dni", "dhi"]].copy()
    df["temp_air"] = 20.0
    df["wind_speed"] = 2.0
    return WeatherSeries(data=df, source="clearsky_fallback", site=sitio, metadata={})


# -------------------------------------------------------------------------------------------------------- calcular

_MILES = {"consumo_anual", "precio_kwh", "area_techo", "dolar", *(f"mes_{i + 1}" for i in range(12))}
"""Campos con valores grandes: «4.800» son cuatro mil ochocientos. En el resto, un punto solo es decimal (-31.420)."""


_RANGOS: dict[str, tuple[str, float, float]] = {
    "area_techo": ("Techo disponible", 0, 100_000), "alt": ("Altitud", -500, 7000),
    "costo_wp": ("Costo llave en mano", 0.1, 10), "dolar": ("Dólar", 1, 1_000_000),
    "autoconsumo": ("Consumo durante el día", 10, 100), "precio_inyeccion": ("Precio de la energía inyectada", 0, 100),
    "aumento_tarifa": ("Aumento anual de tarifa", -10, 50), "degradacion": ("Degradación de los paneles", 0, 5),
    "anios": ("Vida útil considerada", 1, 40), "mantenimiento": ("Mantenimiento anual", 0, 20),
    "panel_wp": ("Potencia de cada panel", 50, 1000), "panel_m2": ("Superficie de cada panel", 0.2, 5),
}
"""Límites de cada dato (los del asistente rápido del escritorio): fuera de ellos el resultado no tiene sentido."""


def _num(datos: dict, k: str, defecto: float | None = None) -> float | None:
    t = str(datos.get(k, "")).strip()
    if not t:
        return defecto
    valor = read_number(t, lone_separator_is_decimal=k not in _MILES)
    if valor is None:
        raise ValueError(f"«{t}» no es un número")
    nombre, minimo, maximo = _RANGOS.get(k, ("", valor, valor))
    if not minimo <= valor <= maximo:
        raise ValueError(f"{nombre}: tiene que estar entre {num_trim(minimo, 2)} y {num_trim(maximo, 2)}")
    return valor


def _sitio(datos: dict) -> Site:
    if str(datos.get("ciudad", "")) == COORDENADAS:
        lat, lon = _num(datos, "lat"), _num(datos, "lon")
        if lat is None or lon is None:
            raise ValueError("Ingresá la latitud y la longitud del lugar")
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("La latitud va de -90 a 90 y la longitud de -180 a 180")
        return Site(name=f"{lat:.4f}, {lon:.4f}", latitude=lat, longitude=lon, altitude_m=_num(datos, "alt", 0.0) or 0.0,
                    country=CountryCode.ARGENTINA)
    ciudad = find_city(str(datos.get("ciudad", "")))
    if ciudad is None:
        raise ValueError("Elegí una ciudad de la lista")
    return ciudad.to_site()


def _supuestos(datos: dict) -> QuickAssumptions:
    a = SUPUESTOS

    def pct(k, base):
        v = _num(datos, k)
        return base if v is None else v / 100

    def val(k, base):
        v = _num(datos, k)
        return base if v is None else v

    return QuickAssumptions(
        cost_per_wp_usd=val("costo_wp", a.cost_per_wp_usd), usd_rate=val("dolar", a.usd_rate),
        self_consumption_ratio=pct("autoconsumo", a.self_consumption_ratio),
        export_price_fraction=pct("precio_inyeccion", a.export_price_fraction),
        tariff_escalation=pct("aumento_tarifa", a.tariff_escalation), degradation=pct("degradacion", a.degradation),
        years=int(val("anios", a.years)), om_fraction_of_capex=pct("mantenimiento", a.om_fraction_of_capex),
        discount_rate=a.discount_rate, panel_wp=val("panel_wp", a.panel_wp), panel_area_m2=val("panel_m2", a.panel_area_m2),
    )


def _oferta(o) -> dict:
    return {
        "nombre": o.name, "recomendada": bool(o.recommended), "paneles": o.n_panels, "kwp": o.array_kwp,
        "produccion_anual": o.annual_production_kwh, "cobertura": o.coverage, "area": o.area_m2,
        "inversion_ars": o.capex_ars, "inversion_usd": o.capex_usd, "ahorro_anual": o.annual_saving_ars,
        "ahorro_mensual": o.monthly_saving_ars, "recupero_anios": o.payback_years, "ahorro_total": o.saving_over_life_ars,
        "limitada_por_techo": bool(o.limited_by_roof), "flujo": list(o.cash_flows),
        "produccion_mensual": list(o.monthly_production_kwh or []),
    }


# ---------------------------------------------------------------------------------------------- gráficos
# Los mismos SVG que dibuja el escritorio (`engine.diagrams`): consumo y generación por mes (cotización rápida), flujo
# de fondos de cada oferta y las vistas de la pantalla «Clima» (irradiación, temperatura, viento, día típico, mapas de
# calor y recorrido solar).
HORAS = [f"{h} h" for h in range(24)]
MESES_DIA_TIPICO = (0, 3, 6, 9)  # enero, abril, julio, octubre: un mes por estación


def _grafico(titulo: str, fabrica) -> dict | None:
    try:
        return {"titulo": titulo, "svg": fabrica()}
    except Exception:  # noqa: BLE001 -- un gráfico que no se puede armar no tiene que tirar abajo la cotización
        return None


def _graficos_oferta(cot, o) -> list[dict]:
    flujos = [float(v) for v in o.cash_flows]
    acumulado, acc = [], 0.0
    for v in flujos:
        acc += v
        acumulado.append(acc)
    g = [
        _grafico("Consumo y generación por mes", lambda: line_chart_svg(
            MONTH_LABELS, [("Tu consumo", list(cot.monthly_consumption_kwh)),
                           (f"Generación: {o.name}", list(o.monthly_production_kwh))],
            title="Tu consumo y lo que generan los paneles, mes a mes", unit="kWh")) if o.monthly_production_kwh else None,
        _grafico("Flujo de fondos", lambda: cashflow_chart_svg(
            list(range(len(flujos))), flujos, acumulado, title="Flujo de fondos anual y acumulado (recupero)",
            currency="$")) if flujos else None,
    ]
    return [x for x in g if x]


def _graficos_clima(clima: WeatherSeries) -> list[dict]:
    m = monthly_climate(clima)
    ghi = hourly_matrix(clima, "ghi")
    g = [
        _grafico("Irradiación mensual", lambda: bar_chart_svg(
            MONTH_LABELS, [("GHI", m.ghi_kwh_m2), ("DNI", m.dni_kwh_m2), ("DHI", m.dhi_kwh_m2)],
            title="Irradiación mensual", unit="kWh/m²", height=280)),
        _grafico("Temperatura", lambda: line_chart_svg(
            MONTH_LABELS, [("Máxima", m.temp_max_c), ("Media", m.temp_avg_c), ("Mínima", m.temp_min_c)],
            title="Temperatura del aire", unit="°C", height=260)),
        _grafico("Viento", lambda: bar_chart_svg(
            MONTH_LABELS, [("Viento medio", m.wind_avg_ms)], title="Viento medio mensual", unit="m/s", height=220)),
        _grafico("Día típico", lambda: line_chart_svg(
            HORAS, [(MONTH_NAMES[i], ghi[i]) for i in MESES_DIA_TIPICO], title="Día típico de GHI", unit="W/m²",
            label_every=3, height=260)),
        _grafico("GHI por mes y hora", lambda: heatmap_svg(
            ghi, MONTH_LABELS, HORAS, title="GHI por mes y hora", unit="W/m²", height=300)),
        _grafico("Temperatura por mes y hora", lambda: heatmap_svg(
            hourly_matrix(clima, "temp_air"), MONTH_LABELS, HORAS, title="Temperatura por mes y hora", unit="°C",
            height=300)),
        _grafico("Recorrido solar", lambda: sun_path_svg(clima.site, [])),
    ]
    return [x for x in g if x]


def calcular(tipo: str, entrada_json: str) -> str:
    """`entrada_json` = {datos: {...}, clima: <respuesta de PVGIS o null>}. Devuelve el resultado como JSON."""
    try:
        return json.dumps(_calcular(json.loads(entrada_json)), ensure_ascii=False)
    except Exception as e:  # el error llega a la pantalla como mensaje, no como excepción de Python
        return json.dumps({"ok": False, "error": str(e) or e.__class__.__name__}, ensure_ascii=False)


def _cotizar(entrada: dict):
    """Cotización, clima, sitio, empresa y avisos de carga para {datos, clima}. Guarda la última: al descargar la
    propuesta se pide de nuevo con los mismos datos."""
    clave = (entrada.get("datos", {}), entrada.get("clima"))
    if _ultima.get("clave") != clave:
        _ultima.update(clave=clave, valor=_cotizar_de_cero(entrada))
    return _ultima["valor"]


_ultima: dict = {}


def _cotizar_de_cero(entrada: dict):
    datos = entrada.get("datos", {})
    sitio = _sitio(datos)
    avisos_carga: list[str] = []

    mensual = [_num(datos, f"mes_{i + 1}") for i in range(12)]
    if all(m is not None for m in mensual):
        if any(m < 0 for m in mensual):
            raise ValueError("Los consumos mensuales no pueden ser negativos")
        consumo_mensual, anual = [float(m) for m in mensual], float(sum(mensual))
    else:
        consumo_mensual, anual = None, _num(datos, "consumo_anual")
        cargados = sum(m is not None for m in mensual)
        if cargados:
            avisos_carga.append(f"Cargaste {cargados} de los 12 meses de consumo: para usar el consumo mes a mes hacen "
                                "falta los 12. Se calculó con el consumo anual.")
    if not anual or anual <= 0:
        raise ValueError("Ingresá el consumo anual en kWh")
    precio = _num(datos, "precio_kwh")
    if not precio or precio <= 0:
        raise ValueError("Ingresá el precio del kWh")
    techo = _num(datos, "area_techo")
    if techo is not None and techo <= 0:
        techo = None

    tmy = entrada.get("clima")
    clima = None
    if tmy:
        try:
            clima = clima_pvgis(sitio, tmy)
        except Exception as e:
            avisos_carga.append(f"No se pudo leer el clima de PVGIS ({e}).")
    if clima is None:
        clima = clima_despejado(sitio)

    cot = build_quick_quote(clima, anual, precio, roof_area_m2=techo, assumptions=_supuestos(datos),
                            monthly_consumption_kwh=consumo_mensual)
    empresa = CompanyProfile(name=str(datos.get("empresa", "")).strip() or "Ingroma Solar",
                             phone=str(datos.get("telefono", "")).strip(), email=str(datos.get("mail", "")).strip(),
                             professional=str(datos.get("profesional", "")).strip())
    return cot, clima, sitio, empresa, avisos_carga


def _propuesta(entrada: dict, o) -> QuickProposalData:
    datos = entrada.get("datos", {})
    cot, _, sitio, empresa, _ = _cotizar(entrada)
    return QuickProposalData(company=empresa, quote=cot, offer=o, client_name=str(datos.get("cliente", "")).strip(),
                             site_name=str(datos.get("lugar", "")).strip() or sitio.name, issue_date=dt.date.today())


def exportar(formato: str, pedido_json: str) -> str:
    """La propuesta de una opción en PDF o Word. Pedido: {datos, clima, oferta, figuras: [[título, PNG en base64]]}
    (los gráficos los dibuja el navegador)."""
    from engine.reports.quick_common import propuesta  # matplotlib y python-docx: solo al exportar
    from ingro_brand.memoria import web
    p = json.loads(pedido_json)

    def armar():
        oferta = next((o for o in _cotizar(p)[0].offers if o.name == p["oferta"]), None)
        if oferta is None:
            raise ValueError("Esa opción ya no está en la cotización")
        return propuesta(_propuesta(p, oferta), [(t, web.imagen(png)) for t, png in p.get("figuras", [])])

    return web.exportar(armar, formato)


def _calcular(entrada: dict) -> dict:
    cot, clima, sitio, _, avisos_carga = _cotizar(entrada)
    ofertas = []
    for o in cot.offers:
        d = _oferta(o)
        d["graficos"] = _graficos_oferta(cot, o)
        d["propuesta_html"] = generate_quick_proposal_html(_propuesta(entrada, o))
        ofertas.append(d)
    return {
        "ok": True, "ciudad": sitio.name, "consumo_anual": cot.annual_consumption_kwh, "precio_kwh": cot.price_per_kwh,
        "inclinacion": cot.tilt_deg, "azimut": cot.azimuth_deg, "rendimiento": cot.specific_yield_kwh_per_kwp,
        "consumo_mensual": list(cot.monthly_consumption_kwh), "estacional": bool(cot.seasonal),
        "clima": {"fuente": clima.source, "etiqueta": clima.source_label, "respaldo": bool(clima.is_fallback)},
        "graficos_clima": _graficos_clima(clima),
        "advertencias": avisos_carga + list(cot.warnings) + list(cot.internal_warnings),  # los internos no van en la propuesta
        "ofertas": ofertas,
    }
