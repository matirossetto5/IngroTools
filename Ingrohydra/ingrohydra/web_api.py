"""Puerta de entrada para la versión web de Ingrohydra.

La web corre ESTE mismo código de cálculo dentro del navegador (Pyodide), así los números son los de la
aplicación de escritorio. El intercambio es por JSON (texto), porque es lo único que cruza limpio entre
JavaScript y Python:

    catalogos()                    -> tablas de referencia para armar los formularios
    calcular(pestana, datos_json)  -> resultados, memoria (HTML y texto) y segmentos
    memoria(datos_json)            -> varias memorias juntas (memoria completa) en HTML y texto

Pestañas: "canales", "bajantes", "conductales", "presion". Cada resultado trae sus `esquemas` (los mismos dibujos
del escritorio, como SVG: `reporte/esquemas_svg.py`).
Sin dependencias externas: el motor de memorias común necesita matplotlib solo para PDF, que acá no se usa;
si no está instalado se reemplaza por un sustituto vacío (`_sin_matplotlib`).
"""

from __future__ import annotations

import json
import math
import sys
import types
from typing import Any

from .core import bajante as _bajante
from .core import cubierta as _cubierta
from .core.lluvia import aporte as _aporte
from .core.presion import REGIMENES
from .datos import bajantes as _d_bajantes
from .datos import conductales as _d_conductales
from .datos import intensidad_lluvia as _d_lluvia
from .datos import manning as _d_manning
from .datos import presion as _d_presion
from .datos import rugosidad as _d_rugosidad
from .datos import viscosidad as _d_viscosidad
from .procedimientos import bajantes as _p_bajantes
from .procedimientos import canales as _p_canales
from .procedimientos import conductales as _p_conductales
from .procedimientos import presion as _p_presion

PERSONALIZADO = "Personalizado"


# ------------------------------------------------------------------ entorno (sin matplotlib)
def _sin_matplotlib() -> None:
    """El motor común de memorias importa matplotlib al cargar (solo lo usa para PDF). Si falta, se registran
    módulos vacíos para que el HTML y el texto funcionen igual."""
    try:
        import matplotlib  # noqa: F401
        return
    except ImportError:
        pass

    class _Vacio:
        def __init__(self, *a, **k):
            raise RuntimeError("PDF no disponible en la versión web: se usa «Imprimir / guardar como PDF».")

    nombres = ("matplotlib", "matplotlib.backends", "matplotlib.backends.backend_agg",
               "matplotlib.backends.backend_pdf", "matplotlib.figure")
    for nombre in nombres:
        sys.modules.setdefault(nombre, types.ModuleType(nombre))
    sys.modules["matplotlib.backends.backend_agg"].FigureCanvasAgg = _Vacio
    sys.modules["matplotlib.backends.backend_pdf"].PdfPages = _Vacio
    sys.modules["matplotlib.figure"].Figure = _Vacio


_sin_matplotlib()

from .reporte import comun as _comun  # noqa: E402
from .reporte import esquemas_svg as _esq  # noqa: E402
from .reporte import memoria as _m_canal  # noqa: E402
from .reporte import memoria_bajantes as _m_bajantes  # noqa: E402
from .reporte import memoria_conductales as _m_conductales  # noqa: E402
from .reporte import memoria_presion as _m_presion  # noqa: E402
from ingro_brand import memoria as _motor  # noqa: E402


# ------------------------------------------------------------------ catálogos
def catalogos() -> str:
    """Tablas de referencia (JSON) para los selectores y valores por defecto de los formularios."""
    rugosidades = []
    for nombre, valor in _d_rugosidad.RUGOSIDAD_ABSOLUTA.items():
        if isinstance(valor, tuple):
            texto = f"{valor[0]:g}–{valor[1]:g} mm (se usa {valor[1]:g} mm, el extremo que da más pérdida)"
        else:
            texto = f"{valor:g} mm"
        rugosidades.append({"nombre": nombre, "texto": texto})
    datos = {
        "manning": [{"nombre": m, "n": _d_manning.coeficiente(m)} for m in _d_manning.materiales()],
        "localidades": [{"nombre": loc, "provincia": _d_lluvia.datos(loc).provincia,
                         "intensidad": _d_lluvia.valor_diseno(loc), "estimada": _d_lluvia.es_estimada(loc)}
                        for loc in _d_lluvia.localidades()],
        "rugosidades": rugosidades,
        "fluidos": list(_d_viscosidad.VISCOSIDAD_CINEMATICA),
        "bajantes": {"comerciales": [[n, i] for n, i in _d_bajantes.diametros_comerciales()],
                     "factorDefecto": _bajante.FACTOR_LLENADO_DEFECTO,
                     "rugosidadDefecto": _bajante.RUGOSIDAD_DEFECTO_MM,
                     "recomendados": [[f, t] for f, t in _bajante.FACTORES_RECOMENDADOS]},
        "conductales": {"diametros": _d_conductales.diametros_comerciales(),
                        "maximoTramos": MAX_TRAMOS},
        "presion": {"velocidadMaxDefecto": _p_presion.VELOCIDAD_MAX_DEFECTO,
                    "diametros": _d_presion.DIAMETROS_MM,
                    "fluidoDefecto": _p_presion.FLUIDO_DEFECTO},
        "anchoChapa": _p_canales.ANCHO_CHAPA_COMERCIAL,
    }
    return json.dumps(datos, ensure_ascii=False)


# ------------------------------------------------------------------ utilidades
# Nombre de cada dato como lo ve el usuario en el formulario, para los mensajes de error.
ETIQUETAS = {
    "pendiente": "Pendiente", "n": "Coef. de Manning n", "base": "Base b", "altura": "Altura",
    "alturaIzq": "Altura pared izquierda", "alturaDer": "Altura pared derecha", "pestanaIzq": "Pestaña izquierda",
    "pestanaDer": "Pestaña derecha", "factorPct": "Factor de capacidad", "anchoSuperior": "Ancho superior T",
    "diametro": "Diámetro", "llenado": "Grado de llenado y/D", "nTramos": "Cantidad de tramos (bajadas)",
    "largo": "Largo", "ancho": "Ancho", "area": "Área A", "intensidad": "Intensidad I",
    "coef": "Coef. de escurrimiento C", "aporteLs": "Aporte", "factor": "Factor de llenado f",
    "rugosidad": "Rugosidad de pared k", "longitud": "Longitud", "cantidad": "Cantidad en paralelo",
    "cotaProyecto": "Cota de proyecto Cp", "cotaInicial": "Cota inicial del caño Ci", "caudalLs": "Caudal Q",
    "cargaDisponible": "Carga disponible",
    "sumaK": "Σ K (accesorios)", "velocidadMax": "Velocidad máxima", "perdidaMax": "Pérdida máxima",
}
MAX_TRAMOS = 200  # más bajadas o tramos que esto es un error de tipeo (y armar el esquema no terminaría nunca)


def _num(d: dict, clave: str, defecto: float | None = None) -> float:
    valor, etiqueta = d.get(clave, defecto), ETIQUETAS.get(clave, clave)
    if valor is None or str(valor).strip() == "":
        raise ValueError(f"Falta el dato «{etiqueta}».")
    try:
        numero = float(str(valor).replace(",", "."))
    except ValueError as exc:
        raise ValueError(f"«{etiqueta}» no es un número válido.") from exc
    if not math.isfinite(numero):
        raise ValueError(f"«{etiqueta}» no es un número válido.")
    return numero


def _entero(d: dict, clave: str, defecto: int, maximo: int = MAX_TRAMOS) -> int:
    numero = _num(d, clave, defecto)
    if numero != int(numero) or not 1 <= numero <= maximo:
        raise ValueError(f"«{ETIQUETAS.get(clave, clave)}» tiene que ser un número entero entre 1 y {maximo}.")
    return int(numero)


def _pct(d: dict, defecto: float) -> float:
    """Factor de capacidad como fracción."""
    factor = _num(d, "factorPct", defecto) / 100.0
    if not 0 < factor <= 1:
        raise ValueError("El factor de capacidad debe estar entre 0 y 100 % (sin incluir el 0).")
    return factor


def _num_opc(d: dict, clave: str) -> float | None:
    valor = d.get(clave)
    return None if valor is None or not str(valor).strip() else _num(d, clave)


def _ident(d: dict) -> dict[str, str]:
    return {k: str(v).strip() for k, v in (d.get("identificacion") or {}).items() if str(v).strip()}


def _memoria_de(nombre: str, segmentos, identificacion: dict[str, str]):
    return _comun.memoria_de(nombre, segmentos, identificacion)


def _salida_memoria(nombre: str, segmentos, identificacion: dict[str, str]) -> dict[str, Any]:
    m = _memoria_de(nombre, segmentos, identificacion)
    return {"segmentos": [list(s) for s in segmentos],
            "memoria_html": _motor.a_html(m), "memoria_txt": _motor.a_texto(m)}


def _fila(etiqueta: str, valor: str, unidad: str = "—") -> list[str]:
    return [etiqueta, valor, unidad]


# ------------------------------------------------------------------ canales
def _resolver_canal(d: dict):
    tipo = d.get("tipo", "rectangular")
    pendiente, n = _num(d, "pendiente"), _num(d, "n")
    if tipo == "rectangular":
        r = d.get("rectangular", {})
        if r.get("mismaAltura", True):
            altura_izq = altura_der = _num(r, "altura")
        else:
            altura_izq, altura_der = _num(r, "alturaIzq"), _num(r, "alturaDer")
        factor = _pct(r, 50)
        tirante = factor * min(altura_izq, altura_der)
        res = _p_canales.rectangular(
            _num(r, "base"), tirante, pendiente, n, factor=1.0, altura_izq=altura_izq, altura_der=altura_der,
            pestana_izq=_num(r, "pestanaIzq", 0), pestana_der=_num(r, "pestanaDer", 0))
        res.detalle["factor_capacidad"] = factor
        return res
    if tipo == "trapezoidal":
        t = d.get("trapezoidal", {})
        base, ancho_sup, altura = _num(t, "base"), _num(t, "anchoSuperior"), _num(t, "altura")
        if altura <= 0:
            raise ValueError("La altura del canal debe ser mayor que cero.")
        factor = _pct(t, 50)
        tirante = factor * altura
        talud = ((ancho_sup - base) / 2) / altura
        res = _p_canales.trapezoidal(base, tirante, talud, pendiente, n, factor=1.0)
        res.detalle.update({"ancho_superior": ancho_sup, "altura": altura, "factor_capacidad": factor,
                            "ancho_a_agua": base + 2 * talud * tirante})
        return res
    if tipo == "circular":
        c = d.get("circular", {})
        return _p_canales.circular(_num(c, "diametro"), _num(c, "llenado"), pendiente, n,
                                   factor=_pct(c, 100))
    raise ValueError(f"Tipo de canal desconocido: {tipo}")


def _derivados(d: dict) -> str:
    """Valores que salen de la geometría ingresada (talud, tirante de diseño y revancha)."""
    tipo = d.get("tipo", "rectangular")
    if tipo == "trapezoidal":
        t = d.get("trapezoidal", {})
        altura = _num(t, "altura")
        factor = _pct(t, 50)
        talud = ((_num(t, "anchoSuperior") - _num(t, "base")) / 2) / altura
        tirante = factor * altura
        texto = (f"Talud Z = {talud:.3f} (H:1V) · tirante de diseño y = {tirante:.3f} m = {factor * 100:.0f}% de "
                 f"{altura:.3f} m (revancha {altura - tirante:.3f} m)")
        return texto + (" → el ancho superior debe ser ≥ la base" if talud < 0 else "")
    if tipo == "rectangular":
        r = d.get("rectangular", {})
        factor = _pct(r, 50)
        h_min = _num(r, "altura") if r.get("mismaAltura", True) else min(_num(r, "alturaIzq"), _num(r, "alturaDer"))
        return (f"Tirante de diseño y = {factor * h_min:.3f} m = {factor * 100:.0f}% de {h_min:.3f} m "
                f"(revancha {h_min - factor * h_min:.3f} m)")
    return ""


def _esquema(titulo: str, dibujar) -> dict[str, str] | None:
    """Un esquema como SVG; si la geometría no se puede dibujar (datos a medio cargar), se omite sin tirar abajo el
    cálculo."""
    try:
        return {"titulo": titulo, "svg": dibujar()}
    except (ValueError, ZeroDivisionError, KeyError, TypeError, OverflowError):
        return None


def _geometria_dibujo(d: dict) -> tuple[str, dict]:
    """(tipo, parámetros en m) para `svg_canal`, con las mismas claves que `canales_page._geometria_dibujo`."""
    tipo = d.get("tipo", "rectangular")
    if tipo == "rectangular":
        r = d.get("rectangular", {})
        if r.get("mismaAltura", True):
            altura_izq = altura_der = _num(r, "altura")
        else:
            altura_izq, altura_der = _num(r, "alturaIzq"), _num(r, "alturaDer")
        factor = _pct(r, 50)
        return "Canal rectangular", {
            "base": _num(r, "base"), "tirante": factor * min(altura_izq, altura_der), "altura_izq": altura_izq,
            "altura_der": altura_der, "pestana_izq": _num(r, "pestanaIzq", 0), "pestana_der": _num(r, "pestanaDer", 0)}
    if tipo == "trapezoidal":
        t = d.get("trapezoidal", {})
        base, altura, ancho_sup = _num(t, "base"), _num(t, "altura"), _num(t, "anchoSuperior")
        factor = _pct(t, 50)
        return "Canal trapezoidal", {"base": base, "altura": altura, "tirante": factor * altura,
                                     "talud": ((ancho_sup - base) / 2) / altura if altura else 0.0}
    c = d.get("circular", {})
    return "Canal circular", {"diametro": _num(c, "diametro"), "grado": _num(c, "llenado")}


def _calcular_canales(d: dict) -> dict[str, Any]:
    ident = _ident(d)
    res = _resolver_canal(d)
    a = d.get("aporte", {})
    n_tramos = _entero(a, "nTramos", 1)
    faldon = None
    if a.get("modo", "directa") == "faldon":
        faldon = _cubierta.cubierta(_num(a, "largo"), _num(a, "ancho"), n_tramos)
        area = faldon.area_faldon
    else:
        area = _num(a, "area")
    aporte = _aporte(_num(a, "intensidad"), area, _num(a, "coef", 1.0))
    q_evacuar = aporte.caudal_m3s / n_tramos if n_tramos > 1 else aporte.caudal_m3s
    verifica = _p_canales.verificar(res.caudal, q_evacuar)
    localidad = a.get("localidad") if a.get("localidad") in _d_lluvia.localidades() else None

    det = res.detalle
    filas = [
        _fila("Área hidráulica A", f"{res.area:.5f}", "m²"),
        _fila("Perímetro mojado P", f"{res.perimetro:.4f}", "m"),
        _fila("Radio hidráulico R", f"{res.radio_hidraulico:.5f}", "m"),
        _fila("Velocidad V", f"{res.velocidad:.3f}", "m/s"),
        _fila("Caudal del canal Q", f"{res.caudal:.5f}", "m³/s"),
        _fila("Caudal a evacuar (por tramo)", f"{q_evacuar:.5f}", "m³/s"),
        _fila("Eficiencia Q canal / Q a evacuar",
              _m_canal.texto_eficiencia(res.caudal / q_evacuar if q_evacuar > 0 else float("inf"))),
    ]
    if "tirante" in det:
        filas.insert(0, _fila("Tirante de diseño y", f"{det['tirante']:.4f}", "m"))
    if res.desarrollo is not None:
        filas.append(_fila("Desarrollo de chapa a plegar", f"{res.desarrollo:.3f}", "m"))
        ok, ideal, piezas = _p_canales.aprovecha_chapa(res.desarrollo)
        if not ok:
            filas.append(_fila("Aviso de chapa", f"No modula con la chapa de 1,22 m; ideal {ideal:.3f} m "
                               f"({piezas} piezas por chapa)"))
    segmentos = _m_canal.memoria_segmentos(res, aporte, n_tramos, faldon, localidad)
    esquemas = [
        _esquema("Sección del canal", lambda: _esq.svg_canal(*_geometria_dibujo(d), verifica=verifica)),
        _esquema("Captación: techo → canaleta", lambda: _esq.svg_captacion(
            aporte.area_m2, aporte.intensidad_mmh, n_tramos, aporte.caudal_lmin / 60.0, q_evacuar * 1000.0,
            verifica=verifica, subtitulo=f"{n_tramos} tramo(s)" if n_tramos > 1 else None)),
    ]
    return {
        "esquemas": [e for e in esquemas if e],
        "resumen": {"verifica": verifica,
                    "texto": f"Q canal = {res.caudal:.4f} m³/s · Q a evacuar = {q_evacuar:.4f} m³/s"},
        "derivados": _derivados(d), "filas": filas, "avisos": [],
        "porBajada": {"cantidad": n_tramos, "ls": round(q_evacuar * 1000.0, 3)},
        **_salida_memoria("Canal", segmentos, ident),
    }


# ------------------------------------------------------------------ bajantes
def _calcular_bajantes(d: dict) -> dict[str, Any]:
    ident = _ident(d)
    aportes = []
    for i, t in enumerate(d.get("tramos", [])):
        nombre = str(t.get("nombre", "")).strip() or f"Bajada {i + 1}"
        ls = _num(t, "aporteLs", 0)
        if ls < 0:
            raise ValueError(f"El aporte de «{nombre}» no puede ser negativo.")
        aportes.append((nombre, ls / 1000.0))
    if not aportes:
        raise ValueError("Agregá al menos un tramo.")
    factor, rugosidad = _num(d, "factor"), _num(d, "rugosidad")
    resultados = _p_bajantes.dimensionar_tramos(aportes, factor, rugosidad)
    segmentos = _m_bajantes.memoria_bajantes_segmentos(resultados, factor, rugosidad)
    todos = all(r.verifica for r in resultados)
    return {
        "esquemas": [e for e in [_esquema("Bajantes y sección crítica (flujo anular)",
                                          lambda: _esq.svg_bajantes(resultados, factor))] if e],
        "resumen": {"verifica": todos,
                    "texto": f"{sum(r.verifica for r in resultados)} de {len(resultados)} tramos verifican"},
        "tabla": {"columnas": ["Tramo", "Nominal", "Ø interno [mm]", "Capacidad [l/s]", "Eficiencia", "Verifica"],
                  "filas": [[r.tramo, str(r.nominal), f"{r.diametro_mm:.1f}", f"{r.detalle['capacidad_ls']:.2f}",
                             _m_canal.texto_eficiencia(r.eficiencia), "OK" if r.verifica else "NO"] for r in resultados],
                  "columnaVerifica": 5},
        "avisos": [f"{r.tramo}: ningún diámetro comercial alcanza; desdoblar el tramo o subir el factor de llenado."
                   for r in resultados if not r.verifica],
        **_salida_memoria("Bajantes", segmentos, ident),
    }


# ------------------------------------------------------------------ conductales
def _calcular_conductales(d: dict) -> dict[str, Any]:
    ident = _ident(d)
    tramos = []
    for i, t in enumerate(d.get("tramos", [])):
        nombre = str(t.get("nombre", "")).strip() or f"Tramo {i + 1}"
        try:
            tramos.append(_p_conductales.TramoConductal(
                nombre=nombre, longitud=_num(t, "longitud"), ancho_influencia=_num(t, "ancho"),
                largo_influencia=_num(t, "largo"), diametro_mm=_num_opc(t, "diametro"),
                pendiente=_num(t, "pendiente"), n=_num(t, "n"), cantidad=_entero(t, "cantidad", 1),
                cota_proyecto=_num(t, "cotaProyecto", 0), cota_inicial=_num_opc(t, "cotaInicial")))
        except ValueError as exc:
            raise ValueError(f"Tramo «{nombre}»: {exc}") from exc
    if not tramos:
        raise ValueError("Agregá al menos un tramo.")
    intensidad = _num(d, "intensidad")
    resultados = _p_conductales.calcular_red(tramos, intensidad)
    precios = {float(k): _num({f"Precio del caño Ø{k}": v}, f"Precio del caño Ø{k}")
               for k, v in (d.get("precios") or {}).items() if str(v).strip()}
    segmentos = _m_conductales.memoria_conductales_segmentos(resultados, intensidad, precios)
    todos = all(r.verifica for r in resultados)
    t0 = tramos[0]
    perfil = _esquema("Perfil longitudinal de la red", lambda: _esq.svg_conductales(
        resultados, {"I": intensidad, "S": t0.pendiente, "n": t0.n, "cantidad": t0.cantidad}))
    return {
        "esquemas": [perfil] if perfil else [],
        "resumen": {"verifica": todos, "texto": _p_conductales.texto_costos(resultados, precios)},
        "tabla": {"columnas": ["Tramo", "Sta [m²]", "Ø [mm]", "V [m/s]", "Q evacuar [m³/s]", "Q cap. [m³/s]",
                               "Ef", "Verifica", "Cota final [m]", "Tapada [m]"],
                  "filas": [[r.nombre, f"{r.superficie_acumulada:.1f}", f"{r.diametro_mm:.0f}",
                             f"{r.velocidad:.2f}", f"{r.caudal_evacuar:.4f}", f"{r.capacidad:.4f}",
                             _m_canal.texto_eficiencia(r.eficiencia), "OK" if r.verifica else "NO",
                             f"{r.cota_final:.2f}", f"{r.tapada:.2f}"] for r in resultados],
                  "columnaVerifica": 7},
        "avisos": [f"{r.nombre}: {a}" for r in resultados for a in r.avisos],
        **_salida_memoria("Conductales", segmentos, ident),
    }


# ------------------------------------------------------------------ presión
def _calcular_presion(d: dict) -> dict[str, Any]:
    ident = _ident(d)
    fluido, material = d.get("fluido", _p_presion.FLUIDO_DEFECTO), d.get("material", "PVC")
    longitud, suma_k = _num(d, "longitud"), _num(d, "sumaK", 0)
    carga = _num(d, "cargaDisponible") if d.get("modo") == "caudal" else None
    v_max = _num(d, "velocidadMax", _p_presion.VELOCIDAD_MAX_DEFECTO)
    p_max = _num_opc(d, "perdidaMax") or None
    texto_d = str(d.get("diametro", "") or "").strip()
    automatico = texto_d in ("", "auto")
    caudal = 0.0 if carga is not None else _num(d, "caudalLs")
    if carga is not None:
        if automatico:
            raise ValueError("Para calcular el caudal hay que indicar el diámetro interno.")
        res = _p_presion.caudal_disponible(carga, _num(d, "diametro"), longitud, material, fluido, suma_k)
    elif automatico:
        res = _p_presion.seleccionar_diametro(caudal, longitud, material, fluido, suma_k, v_max, p_max)
        if res is None:
            raise ValueError("Ningún diámetro de la lista cumple la velocidad y la pérdida máximas.")
    else:
        res = _p_presion.calcular_tramo(caudal, _num(d, "diametro"), longitud, material, fluido, suma_k)
    cumple_v = res.velocidad <= v_max
    cumple_h = p_max is None or res.perdida_total <= p_max
    filas = [
        _fila("Caudal Q", f"{res.caudal * 1000:.3f}", "l/s"),
        _fila("Diámetro interno", f"{res.diametro * 1000:g}", "mm"),
        _fila("Velocidad V", f"{res.velocidad:.3f}", "m/s"),
        _fila("Reynolds Re", f"{res.reynolds:,.0f}"),
        _fila("Régimen", REGIMENES[res.regimen]),
        _fila("Rugosidad relativa e/D", f"{res.rugosidad_relativa:.6f}"),
        _fila("Factor de fricción f (Colebrook)", f"{res.factor_friccion:.5f}"),
        _fila("Pérdida por fricción hf", f"{res.perdida_friccion:.3f}", "m"),
        _fila("Pérdida localizada hm", f"{res.perdida_localizada:.3f}", "m"),
        _fila("Pérdida total H", f"{res.perdida_total:.3f}", "m"),
        _fila("Gradiente J = hf/L", f"{res.gradiente:.5f}", "m/m"),
        _fila("Caída de presión", f"{res.presion_perdida_kpa(_d_viscosidad.densidad(fluido)):.2f}", "kPa"),
    ]
    segmentos = _m_presion.memoria_presion_segmentos(
        res, fluido, material, _p_presion.rugosidad_mm(material), _d_viscosidad.viscosidad(fluido),
        suma_k, v_max, p_max, automatico, carga)
    energia = _esquema("Líneas de energía y piezométrica", lambda: _esq.svg_presion(res, cumple_v and cumple_h))
    return {
        "esquemas": [energia] if energia else [],
        "resumen": {"verifica": cumple_v and cumple_h,
                    "texto": f"Q = {res.caudal * 1000:.2f} l/s · Ø {res.diametro * 1000:g} mm · V = {res.velocidad:.2f} m/s · "
                             f"pérdida total = {res.perdida_total:.2f} m"},
        "filas": filas,
        "avisos": ["Régimen de transición: resultado orientativo."] if res.regimen == "transicion" else [],
        **_salida_memoria("Presión", segmentos, ident),
    }


_CALCULOS = {"canales": _calcular_canales, "bajantes": _calcular_bajantes,
             "conductales": _calcular_conductales, "presion": _calcular_presion}


def calcular(pestana: str, datos_json: str) -> str:
    """Calcula una pestaña. Devuelve JSON: ``{"ok": true, ...resultados}`` o ``{"ok": false, "error": "..."}``."""
    try:
        if pestana not in _CALCULOS:
            raise ValueError(f"Pestaña desconocida: {pestana}")
        return json.dumps({"ok": True, **_CALCULOS[pestana](json.loads(datos_json))}, ensure_ascii=False)
    except (ValueError, KeyError, ZeroDivisionError, OverflowError) as exc:
        mensaje = f"Material o dato no reconocido: {exc}" if isinstance(exc, KeyError) else str(exc)
        return json.dumps({"ok": False, "error": mensaje or "Datos inválidos."}, ensure_ascii=False)


def memoria(datos_json: str) -> str:
    """Memoria completa: ``{"identificacion": {...}, "memorias": [["Canal", [[tag, texto], ...]], ...]}``
    -> JSON con ``memoria_html`` y ``memoria_txt`` (varias pestañas en un solo documento)."""
    try:
        d = json.loads(datos_json)
        memorias = [(nombre, [tuple(s) for s in segmentos]) for nombre, segmentos in d.get("memorias", [])]
        if not memorias:
            raise ValueError("Primero ejecutá un cálculo.")
        m = _comun.memoria_completa(memorias, _ident(d))
        return json.dumps({"ok": True, "memoria_html": _motor.a_html(m), "memoria_txt": _motor.a_texto(m)},
                          ensure_ascii=False)
    except (ValueError, KeyError) as exc:
        return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)
