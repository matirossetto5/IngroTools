"""
Controlador de la interfaz: convierte los datos de los campos (texto) en objetos
del dominio, ejecuta el cálculo y devuelve el resultado.

Está SEPARADO de los widgets para poder testearlo sin display. La vista
(`fundar/ui_pyside/` y `web_api.py`) solo lee/escribe strings y delega acá.

Unidades canónicas del motor: longitudes m, fuerzas kN, momentos kN·m,
presiones/tensiones kPa, resistencias MPa, ángulos en grados.

La UI, en cambio, pide los datos en el sistema técnico habitual de obra
(tonf): cargas en Ton y Ton·m, resistencias f'c/fy/Es en kg/cm², presiones
de suelo (q_adm, cohesión) en t/m² y peso específico en t/m³. Este módulo
es la frontera: convierte esas unidades a las canónicas antes de construir
los objetos del dominio (ver `fundar.core.unidades`).
"""

from __future__ import annotations

import importlib.util
import math
import subprocess
import sys

from .core.geometria import Base, Columna, Tronco, columna_excentrica
from .core.materiales import Hormigon, Acero
from .core.suelo import Suelo
from .core.solicitaciones import Combinacion
from .core.acciones import (
    TipoAccion, Solicitacion, HipotesisCarga, OpcionesCombinacion,
)
from .core.unidades import a_canonico
from .calculo.combinaciones import generar_todas, generar_todas_columnas
from .calculo.pipeline import calcular_zapata, ResultadoZapata
from .calculo.combinada import (
    calcular_base_combinada, ResultadoBaseCombinada, MIN_COLUMNAS, MAX_COLUMNAS,
)


# `python-docx` es opcional (solo hace falta para exportar a Word): si falta, la
# interfaz ofrece instalarlo en el momento de exportar.
def comando_instalar_docx() -> str:
    """Comando exacto para instalar python-docx en el intérprete que está
    corriendo la app (así se instala en el Python correcto, no en otro que el
    usuario tenga en el sistema)."""
    return f'"{sys.executable}" -m pip install python-docx'


def mensaje_falta_docx() -> str:
    """Mensaje de dependencia faltante, con la ruta real del intérprete.

    La causa más común de que `pip install python-docx` "no arregle" el error
    es haberlo instalado en un Python distinto del que ejecuta la aplicación
    (típico al abrir con doble clic en Windows). Por eso el mensaje muestra el
    `sys.executable` en uso y el comando que instala en ESE intérprete.
    """
    return (
        "Falta instalar la dependencia 'python-docx', necesaria para exportar "
        "a Word (.docx).\n\n"
        "Se tiene que instalar en el Python que está corriendo esta "
        "aplicación:\n"
        f"    {sys.executable}\n\n"
        "Comando (terminal, dentro de la carpeta del proyecto):\n"
        f"    {comando_instalar_docx()}\n\n"
        "(o pip install -r requirements.txt) y volvé a intentar la exportación."
    )


def docx_disponible() -> bool:
    """True si `python-docx` (módulo `docx`) puede importarse en este Python."""
    return importlib.util.find_spec("docx") is not None


def instalar_docx(*, timeout: float = 300.0) -> tuple[bool, str]:
    """Instala `python-docx` en el intérprete actual (`sys.executable`).

    Devuelve `(ok, salida)`: `ok` es True solo si pip terminó bien y el módulo
    quedó importable. No lanza excepciones: cualquier problema se reporta en el
    texto de salida para mostrárselo al usuario.
    """
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "pip", "install", "python-docx"],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except Exception as exc:  # pip ausente, timeout, permisos, etc.
        return False, f"No se pudo ejecutar pip: {exc}"

    salida = ((proc.stdout or "") + (proc.stderr or "")).strip()
    if proc.returncode != 0:
        return False, salida or f"pip terminó con código {proc.returncode}."

    # El proceso ya estaba corriendo cuando docx no existía; hay que invalidar
    # las cachés de importación para que Python vea el paquete recién instalado.
    importlib.invalidate_caches()
    if not docx_disponible():
        return False, (
            "pip informó éxito pero 'docx' sigue sin poder importarse.\n\n"
            + salida
        )
    return True, salida

# Mapa de texto de la UI -> tipo de acción.
_TIPO_ACCION = {
    "D": TipoAccion.D, "L": TipoAccion.L, "Lr": TipoAccion.Lr,
    "W": TipoAccion.W, "E": TipoAccion.E, "S": TipoAccion.S, "R": TipoAccion.R,
    "H": TipoAccion.H, "F": TipoAccion.F, "T": TipoAccion.T,
}


class EntradaInvalida(ValueError):
    """Error de validación de datos de entrada, con mensaje para el usuario."""


def _num(valor: str, campo: str, *, minimo: float | None = None,
         permitir_vacio: bool = False) -> float | None:
    valor = (valor or "").strip().replace(",", ".")
    if valor == "":
        if permitir_vacio:
            return None
        raise EntradaInvalida(f"El campo «{campo}» está vacío.")
    try:
        x = float(valor)
    except ValueError:
        x = math.nan
    if not math.isfinite(x):        # float() también acepta "nan" e "inf"
        raise EntradaInvalida(f"«{campo}»: '{valor}' no es un número válido.")
    if minimo is not None and x < minimo:
        raise EntradaInvalida(f"«{campo}» debe ser ≥ {minimo:g} (valor: {x:g}).")
    return x


def _opcional(valor: str, campo: str, por_defecto: float, *, minimo: float | None = 0.0) -> float:
    """Número opcional: el campo vacío toma el valor por defecto (un 0 escrito se respeta)."""
    x = _num(valor, campo, minimo=minimo, permitir_vacio=True)
    return por_defecto if x is None else x


def _entero(valor: str, campo: str) -> int:
    """Cantidad entera ≥ 0 (vacío = 0). No se trunca un valor con decimales."""
    x = _opcional(valor, campo, 0.0)
    if x != int(x):
        raise EntradaInvalida(f"«{campo}» debe ser un número entero (valor: {x:g}).")
    return int(x)


def construir_suelo(campos: dict) -> Suelo:
    """Construye el Suelo desde q_adm (modo directo) o c/φ (modo cálculo).

    Unidades de entrada de la UI (sistema tonf, igual que las cargas):
    γ suelo en t/m³, q_adm y cohesión en t/m², Es en kg/cm². Se convierten
    acá a las unidades canónicas del motor (kN/m³, kPa, MPa).

    Los parámetros de asentamiento (A.5: Es, ν, Cc, e0, H_compresible) son
    opcionales: si se dejan vacíos, ese componente del asentamiento
    simplemente no se evalúa.
    """
    gamma_tm3 = _num(campos.get("gamma_suelo", ""), "γ suelo", minimo=0.001)
    gamma = a_canonico(gamma_tm3, "t/m3", "peso_especifico")
    delta = _num(campos.get("delta", ""), "δ (fricción base-suelo)",
                 minimo=0, permitir_vacio=True)

    # A.5 — parámetros de asentamiento (todos opcionales).
    Es_kgcm2 = _num(campos.get("Es", ""), "Es (módulo elástico suelo)", minimo=0.001,
                    permitir_vacio=True)
    Es = a_canonico(Es_kgcm2, "kg/cm2", "tension") if Es_kgcm2 is not None else None
    nu = _num(campos.get("nu", ""), "ν (Poisson suelo)", minimo=0, permitir_vacio=True)
    Cc = _num(campos.get("Cc", ""), "Cc (índice de compresión)", minimo=0,
              permitir_vacio=True)
    e0 = _num(campos.get("e0", ""), "e0 (relación de vacíos)", minimo=0,
              permitir_vacio=True)
    H_compresible = _num(campos.get("H_compresible", ""), "H estrato compresible",
                         minimo=0.001, permitir_vacio=True)
    extra_asentamiento = dict(Es=Es, Cc=Cc, e0=e0, H_compresible=H_compresible)
    if nu is not None:
        extra_asentamiento["nu"] = nu

    q_adm_tm2 = _num(campos.get("q_adm", ""), "q_adm", minimo=0.001, permitir_vacio=True)
    if q_adm_tm2 is not None:
        q_adm = a_canonico(q_adm_tm2, "t/m2", "presion")
        return Suelo(peso_especifico=gamma, q_adm=q_adm, delta=delta, **extra_asentamiento)
    # Modo cálculo
    c_tm2 = _num(campos.get("cohesion", ""), "cohesión c", minimo=0, permitir_vacio=True)
    c = a_canonico(c_tm2, "t/m2", "presion") if c_tm2 is not None else None
    phi = _num(campos.get("phi", ""), "φ (ángulo de fricción)",
               minimo=0, permitir_vacio=True)
    if c is None and phi is None:
        raise EntradaInvalida(
            "Definí la capacidad del suelo: q_adm (modo directo) o c y φ (cálculo)."
        )
    return Suelo(peso_especifico=gamma, cohesion=c or 0.0, phi=phi or 0.0, delta=delta,
                 **extra_asentamiento)


# Opciones del selector de lado/esquina de la UI (excentricidad de columna).
LADOS_EXCENTRICIDAD = [
    "centrada", "+x", "-x", "+y", "-y", "+x/+y", "+x/-y", "-x/+y", "-x/-y",
]


def parse_lados_excentricidad(texto: str) -> set[str] | None:
    """Traduce el valor del selector de lado/esquina a un set de lados.

    Devuelve None para "centrada" (columna centrada); si no, un set como
    {"+x", "+y"} a partir de un texto "+x/+y".
    """
    texto = (texto or "centrada").strip().lower()
    if texto in ("", "centrada"):
        return None
    return set(texto.split("/"))


def construir_columna(campos: dict, base: Base) -> Columna:
    """Construye la `Columna` (centrada o excéntrica según `ecc_lado`)."""
    bx = _num(campos.get("bx", ""), "bx columna", minimo=0.001)
    by = _num(campos.get("by", ""), "by columna", minimo=0.001)
    lados = parse_lados_excentricidad(campos.get("ecc_lado", ""))
    if lados is None:
        return Columna(bx=bx, by=by)
    dist_borde = _num(
        campos.get("ecc_dist", ""), "distancia al borde (excentricidad)", minimo=0,
    )
    return columna_excentrica(bx, by, base, lados, distancia_borde=dist_borde)


def construir_tronco(
    campos: dict, recub_base: float = 0.0, base: Base | None = None, columna: int | None = None,
) -> Tronco | None:
    """Construye el `Tronco` (altura + armadura long./transversal) desde los
    campos de la UI, si se cargó una altura; si no, devuelve None (es opcional).

    `campos["tronco_h"]` es la altura del tronco que sobresale del NTN
    (nivel de terreno natural), no la altura total. La altura TOTAL del
    tronco (la que usa el motor de cálculo, medida desde el arranque de
    columna/tope de la base) suma el tramo enterrado entre el tope de la
    base y el NTN: altura_tronco = h_tronco + Df − h (`base.suelo_sobre_base`).

    recub_base: recubrimiento de la base, usado como valor por defecto del
        recubrimiento del tronco si no se cargó `tronco_recub` explícito.
    base: geometría de la base ya construida, para sumar Df − h a la altura
        sobre NTN cargada. Si no se pasa, se toma la altura sobre NTN tal
        cual (sin sumar el tramo enterrado).
    columna: número de columna (1..N) en una base combinada; sus campos llevan
        ese sufijo ("tronco_h_1").
    """
    def leer(clave: str) -> str:
        return campos.get(clave if columna is None else f"{clave}_{columna}", "")

    de = "tronco" if columna is None else f"tronco {columna}"
    h_sobre_ntn = _num(leer("tronco_h"), f"h {de}", permitir_vacio=True)
    if h_sobre_ntn is None:
        return None
    altura = h_sobre_ntn + (base.suelo_sobre_base if base is not None else 0.0)
    if altura <= 0:
        raise EntradaInvalida(
            f"«h {de}»: el tronco queda con altura total {altura:g} m (altura sobre el terreno + Df − h). "
            "Tiene que ser mayor que 0; dejá el campo vacío si no hay tronco.")

    def longitud(clave: str, etiqueta: str, unidad: str) -> float:
        return a_canonico(_opcional(leer(clave), f"{etiqueta} {de}", 0.0), unidad, "longitud")

    return Tronco(
        altura=altura,
        n_barras_long=_entero(leer("tronco_nx"), f"n barras long. {de}"),
        n_esquina=_entero(leer("tronco_n_esquina"), f"n barras esquina {de}"),
        n_cara_x=_entero(leer("tronco_n_cara_x"), f"n barras cara X {de}"),
        n_cara_y=_entero(leer("tronco_n_cara_y"), f"n barras cara Y {de}"),
        d_barras_long=longitud("tronco_dl", "d_b long.", "mm"),
        d_esquina=longitud("tronco_de_esq", "d_b esquina", "mm"),
        d_cara_x=longitud("tronco_de_cx", "d_b cara X", "mm"),
        d_cara_y=longitud("tronco_de_cy", "d_b cara Y", "mm"),
        d_estribos=longitud("tronco_de", "d_b estribos", "mm"),
        sep_estribos=longitud("tronco_se", "separación estribos", "cm"),
        recubrimiento=_opcional(leer("tronco_recub"), f"recubrimiento {de}", recub_base),
        gancho_espera=bool(leer("tronco_gancho")),
        patilla_long=longitud("tronco_patilla", "longitud patilla", "cm"),
    )


def _patillas_base(campos: dict) -> tuple[float | None, float | None]:
    """Longitud de patilla de la armadura inferior y superior de la base,
    leídas en cm de los campos `patilla_inf`/`patilla_sup` y convertidas a m.
    Devuelve None para cada una si el campo está vacío (usar el valor por
    defecto: 12·db en la inferior; barra recta sin gancho en la superior)."""
    def leer(clave: str, etiqueta: str) -> float | None:
        cm = _num(campos.get(clave, ""), etiqueta, minimo=0, permitir_vacio=True)
        return None if cm is None else a_canonico(cm, "cm", "longitud")

    return (leer("patilla_inf", "patilla armadura inferior"),
            leer("patilla_sup", "patilla armadura superior"))


def _construir_base(campos: dict) -> Base:
    return Base(
        L=_num(campos.get("L", ""), "L base", minimo=0.001),
        B=_num(campos.get("B", ""), "B base", minimo=0.001),
        h=_num(campos.get("h", ""), "h base", minimo=0.001),
        Df=_num(campos.get("Df", ""), "Df (profundidad)", minimo=0.001),
        recubrimiento=_num(campos.get("recub", ""), "recubrimiento", minimo=0),
    )


def _construir_materiales(campos: dict) -> tuple[Hormigon, Acero, Suelo, float, float]:
    """(hormigon, acero, suelo, db, d_agg), comunes a los dos tipos de fundación.

    f'c y fy se ingresan en kg/cm² (uso habitual de obra) y se convierten a MPa,
    la unidad canónica de resistencias del motor."""
    fc = a_canonico(_num(campos.get("fc", ""), "f'c", minimo=0.001), "kg/cm2", "tension")
    fy = a_canonico(_num(campos.get("fy", ""), "fy", minimo=0.001), "kg/cm2", "tension")
    db = _num(campos.get("db", ""), "db (diámetro de barra)", minimo=0.001)
    d_agg = _opcional(campos.get("d_agg", ""), "tamaño máx. de agregado", 0.020, minimo=0.001)
    return Hormigon(fc=fc), Acero(fy=fy), construir_suelo(campos), db, d_agg


# ---------------------------------------------------------------------------
# Camino por HIPÓTESIS DE CARGA (convención de la UI: Ton, Rz(−)=compresión).
# ---------------------------------------------------------------------------
def _convertir_hipotesis(fila: dict, indice: int, sufijos: list[str]) -> list[HipotesisCarga]:
    """Una fila de hipótesis de la UI -> una `HipotesisCarga` por sufijo ("" en la
    zapata aislada; "_1".."_N" en la base combinada), en unidades canónicas.

    Convención de la UI (como el software estructural externo):
      Rz(−) = compresión  ->  N(+) = compresión ==>  N = −Rz
      Rx, Ry (horizontales, Ton) -> Vx, Vy (kN)
      Mx, My (Ton·m) -> Mx, My (kN·m).  Mz (torsión) se ignora en la base.
    """
    nombre = (fila.get("nombre") or f"H{indice+1}").strip()
    tipo_txt = (fila.get("tipo") or "").strip()
    if tipo_txt not in _TIPO_ACCION:
        raise EntradaInvalida(
            f"Hipótesis «{nombre}»: tipo de acción '{tipo_txt}' inválido "
            f"(usar uno de {', '.join(_TIPO_ACCION)})."
        )

    def leer(clave: str, sufijo: str, unidad: str, magnitud: str) -> float:
        columna = f", col. {sufijo[1:]}" if sufijo else ""
        v = _opcional(fila.get(clave + sufijo, ""), f"{clave} ({nombre}{columna})", 0.0, minimo=None)
        return a_canonico(v, unidad, magnitud)

    return [
        HipotesisCarga(nombre=nombre, tipo=_TIPO_ACCION[tipo_txt], solic=Solicitacion(
            N=-leer("Rz", s, "tonf", "fuerza"),
            Vx=leer("Rx", s, "tonf", "fuerza"), Vy=leer("Ry", s, "tonf", "fuerza"),
            Mx=leer("Mx", s, "tonf.m", "momento"), My=leer("My", s, "tonf.m", "momento"),
        )) for s in sufijos]


def _hipotesis_por_columna(filas: list[dict], sufijos: list[str]) -> list[list[HipotesisCarga]]:
    """Lista de hipótesis de cada columna, alineadas entre sí."""
    if not filas:
        raise EntradaInvalida("Cargá al menos una hipótesis de carga.")
    por_fila = [_convertir_hipotesis(f, i, sufijos) for i, f in enumerate(filas)]
    if not any(fila[0].tipo is TipoAccion.D for fila in por_fila):
        raise EntradaInvalida("Falta al menos una hipótesis de carga permanente (D).")
    return [list(columna) for columna in zip(*por_fila)]


def opciones_combinacion(campos: dict) -> OpcionesCombinacion:
    """Lee los factores f1, f2, viento e industrial desde los campos."""
    return OpcionesCombinacion(
        f1=_opcional(campos.get("f1", ""), "f1", 0.5),
        f2=_opcional(campos.get("f2", ""), "f2", 0.2),
        factor_viento=_opcional(campos.get("factor_viento", ""), "factor de viento", 1.6, minimo=1.0),
        incluir_industrial=bool(campos.get("incluir_industrial", False)),
    )


def calcular_desde_hipotesis(
    campos: dict, filas_hipotesis: list[dict],
) -> tuple[ResultadoZapata, list]:
    """Camino principal de la UI: hipótesis por tipo de acción -> combinaciones
    automáticas (últimas + servicio) -> cálculo de la zapata.

    Devuelve (resultado, combinaciones_generadas) para poder mostrar ambas.
    """
    base = _construir_base(campos)
    columna = construir_columna(campos, base)
    hormigon, acero, suelo, db, d_agg = _construir_materiales(campos)
    db_top = _num(campos.get("db_top", ""), "db superior (levantamiento, B.9)",
                  minimo=0.001, permitir_vacio=True)
    [hipotesis] = _hipotesis_por_columna(filas_hipotesis, [""])
    combos = generar_todas(hipotesis, opciones_combinacion(campos))

    patilla_inf, patilla_sup = _patillas_base(campos)
    resultado = calcular_zapata(
        base, columna, suelo, hormigon, acero, combos,
        db=db, db_top=db_top, d_agg=d_agg,
        tipo_columna=campos.get("tipo_columna", "interior"),
        superficie_junta=campos.get("superficie_junta", "no_rugoso"),
        tronco=construir_tronco(campos, base.recubrimiento, base=base),
        verificar_tronco=bool(campos.get("tronco_verificar", True)),
        patilla_inferior=patilla_inf, patilla_superior=patilla_sup,
        incluir_armadura_superior=bool(campos.get("incluir_sup", True)),
    )
    resultado.entrada["hipotesis"] = hipotesis
    return resultado, combos


def hipotesis_por_defecto() -> list[dict]:
    """Hipótesis de ejemplo (en Ton, Rz(−)=compresión), como las cargaría el usuario."""
    return [
        {"tipo": "D", "nombre": "Peso propio", "Rx": "0", "Ry": "0", "Rz": "-80",
         "Mx": "0", "My": "0", "Mz": "0"},
        {"tipo": "L", "nombre": "Sobrecarga", "Rx": "0", "Ry": "0", "Rz": "-45",
         "Mx": "3", "My": "2", "Mz": "0"},
        {"tipo": "W", "nombre": "V(180°)", "Rx": "5", "Ry": "0", "Rz": "2",
         "Mx": "0", "My": "6", "Mz": "0"},
    ]


def campos_por_defecto() -> dict:
    """Valores de ejemplo para precargar la interfaz."""
    return {
        "L": "2.6", "B": "2.6", "h": "0.55", "Df": "1.2", "recub": "0.075",
        "bx": "0.45", "by": "0.45",
        "fc": "255", "fy": "4200",
        "gamma_suelo": "1.8", "q_adm": "25", "delta": "25",
        "cohesion": "", "phi": "",
        "Es": "", "nu": "", "Cc": "", "e0": "", "H_compresible": "",
        "db": "0.016", "db_top": "", "d_agg": "0.020",
        "incluir_sup": True,
        "patilla_inf": "", "patilla_sup": "",
        "tipo_columna": "interior", "superficie_junta": "no_rugoso",
        "ecc_lado": "centrada", "ecc_dist": "",
        "f1": "0.5", "f2": "0.2", "factor_viento": "1.6", "incluir_industrial": False,
        "tronco_h": "-0.15", "tronco_nx": "",
        "tronco_n_esquina": "4", "tronco_n_cara_x": "2", "tronco_n_cara_y": "2",
        "tronco_dl": "16", "tronco_de_esq": "", "tronco_de_cx": "", "tronco_de_cy": "",
        "tronco_de": "6",
        "tronco_se": "15", "tronco_recub": "", "tronco_gancho": False,
        "tronco_patilla": "",
        "tronco_verificar": True,
    }


# ===========================================================================
# BASE COMBINADA (N columnas alineadas en x) — ver `fundar.calculo.combinada`.
#
# Reusa las mismas unidades/convenciones de entrada de la UI que la zapata
# aislada (t/m³, kg/cm², Ton). El número de columnas viene del campo
# "n_columnas" (por defecto MIN_COLUMNAS=2); los campos propios de cada
# columna llevan el sufijo "_1".."_N" (p. ej. "bx_1", "pos_x_2",
# "tipo_columna_1"); las filas de hipótesis llevan las cargas de cada columna
# con el mismo sufijo en las claves de fuerza/momento ("Rz_1".."Rz_N", etc.),
# compartiendo "tipo" y "nombre" (misma hipótesis de carga, aplicada con su
# magnitud propia a cada columna).
# ===========================================================================
def n_columnas_combinada(campos: dict) -> int:
    """Cantidad de columnas de la base combinada, leída de `campos["n_columnas"]`
    (por defecto MIN_COLUMNAS). Debe ser un entero entre MIN_COLUMNAS y
    MAX_COLUMNAS; no se trunca un valor no entero (p. ej. un archivo de
    proyecto editado a mano con "2.7") — se rechaza explícitamente, para no
    construir menos columnas de las que el usuario cree haber cargado."""
    n = _num(campos.get("n_columnas", ""), "cantidad de columnas",
             minimo=MIN_COLUMNAS, permitir_vacio=True)
    if n is None:
        return MIN_COLUMNAS
    if n != int(n):
        raise EntradaInvalida(
            f"«cantidad de columnas» debe ser un número entero (valor: {n:g})."
        )
    if n > MAX_COLUMNAS:
        raise EntradaInvalida(
            f"«cantidad de columnas» debe ser ≤ {MAX_COLUMNAS} (valor: {n:g})."
        )
    return int(n)


def construir_columnas_combinada(campos: dict, n_columnas: int) -> list[Columna]:
    return [
        Columna(
            bx=_num(campos.get(f"bx_{i}", ""), f"bx columna {i}", minimo=0.001),
            by=_num(campos.get(f"by_{i}", ""), f"by columna {i}", minimo=0.001),
            pos_x=_num(campos.get(f"pos_x_{i}", ""), f"pos_x columna {i}"),
            pos_y=_opcional(campos.get(f"pos_y_{i}", ""), f"pos_y columna {i}", 0.0, minimo=None),
        ) for i in range(1, n_columnas + 1)]


def calcular_desde_hipotesis_combinada(
    campos: dict, filas_hipotesis: list[dict],
) -> tuple[ResultadoBaseCombinada, list[list[Combinacion]]]:
    """Camino principal de la UI para bases combinadas: hipótesis por tipo de
    acción (por columna) -> combinaciones automáticas por columna -> cálculo.

    Devuelve (resultado, combos_por_columna).
    """
    columnas_n = range(1, n_columnas_combinada(campos) + 1)
    base = _construir_base(campos)
    columnas = construir_columnas_combinada(campos, len(columnas_n))
    hormigon, acero, suelo, db, d_agg = _construir_materiales(campos)
    hipotesis_por_columna = _hipotesis_por_columna(filas_hipotesis, [f"_{i}" for i in columnas_n])
    combos_por_columna = generar_todas_columnas(hipotesis_por_columna, opciones_combinacion(campos))

    resultado = calcular_base_combinada(
        base, columnas, combos_por_columna, suelo, hormigon, acero,
        db=db, d_agg=d_agg,
        tipos_columna=[campos.get(f"tipo_columna_{i}", "interior") for i in columnas_n],
        superficie_junta=campos.get("superficie_junta", "no_rugoso"),
        troncos=[construir_tronco(campos, base.recubrimiento, base=base, columna=i) for i in columnas_n],
        verificar_tronco=bool(campos.get("tronco_verificar", True)),
    )
    return resultado, combos_por_columna


def hipotesis_por_defecto_combinada(n_columnas: int = MIN_COLUMNAS) -> list[dict]:
    """Hipótesis de ejemplo para una base combinada (mismas cargas de
    ejemplo en todas las columnas, para tener un punto de partida editable)."""
    filas = []
    for tipo, nombre, rz, mx, my in (
        ("D", "Peso propio", "-70", "0", "0"),
        ("L", "Sobrecarga", "-35", "2", "1"),
    ):
        fila = {"tipo": tipo, "nombre": nombre}
        for i in range(1, n_columnas + 1):
            fila.update({
                f"Rx_{i}": "0", f"Ry_{i}": "0", f"Rz_{i}": rz,
                f"Mx_{i}": mx, f"My_{i}": my, f"Mz_{i}": "0",
            })
        filas.append(fila)
    return filas


def campos_por_defecto_combinada(n_columnas: int = MIN_COLUMNAS) -> dict:
    """Valores de ejemplo para precargar la interfaz de base combinada, con
    `n_columnas` columnas equiespaciadas a lo largo de L."""
    n_columnas = max(n_columnas, MIN_COLUMNAS)
    L = 2.4 * n_columnas
    campos = {
        "n_columnas": str(n_columnas),
        "L": f"{L:g}", "B": "2.2", "h": "0.55", "Df": "1.2", "recub": "0.075",
        "fc": "255", "fy": "4200",
        "gamma_suelo": "1.8", "q_adm": "25", "delta": "25",
        "cohesion": "", "phi": "",
        "Es": "", "nu": "", "Cc": "", "e0": "", "H_compresible": "",
        "db": "0.016", "d_agg": "0.020",
        "superficie_junta": "no_rugoso",
        "f1": "0.5", "f2": "0.2", "factor_viento": "1.6", "incluir_industrial": False,
        "tronco_verificar": True,
    }
    # Columnas equiespaciadas entre sí, con un voladizo razonable en cada
    # extremo (18% de L) — más representativo del caso típico (medianera:
    # columnas cerca de los extremos de la base, no agrupadas hacia el
    # centro) que repartirlas en n_columnas+1 tramos iguales.
    borde = 0.18 * L
    paso = (L - 2.0 * borde) / (n_columnas - 1) if n_columnas > 1 else 0.0
    for i in range(1, n_columnas + 1):
        pos_x = -L / 2.0 + borde + paso * (i - 1)
        campos.update({
            f"bx_{i}": "0.4", f"by_{i}": "0.4",
            f"pos_x_{i}": f"{pos_x:g}", f"pos_y_{i}": "0",
            f"tipo_columna_{i}": "interior",
            f"tronco_h_{i}": "-0.15", f"tronco_nx_{i}": "",
            f"tronco_n_esquina_{i}": "4", f"tronco_n_cara_x_{i}": "1", f"tronco_n_cara_y_{i}": "1",
            f"tronco_dl_{i}": "16",
            f"tronco_de_esq_{i}": "", f"tronco_de_cx_{i}": "", f"tronco_de_cy_{i}": "",
            f"tronco_de_{i}": "6", f"tronco_se_{i}": "15", f"tronco_gancho_{i}": False,
            f"tronco_patilla_{i}": "",
        })
    return campos
