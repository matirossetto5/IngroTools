"""
Controlador de la interfaz: convierte los datos de los campos (texto) en objetos
del dominio, ejecuta el cálculo y devuelve el resultado.

Está SEPARADO de los widgets para poder testearlo sin display. La vista
(`fundar/ui_pyside/`) solo lee/escribe strings y delega acá. (Vivía en `fundar/ui/`
junto a la interfaz Tkinter, ya retirada.)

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
import subprocess
import sys

from .core.geometria import Base, Columna, Tronco, columna_excentrica
from .core.materiales import Hormigon, Acero
from .core.suelo import Suelo
from .core.solicitaciones import Combinacion, TipoCombinacion
from .core.acciones import (
    TipoAccion, Solicitacion, HipotesisCarga, OpcionesCombinacion,
)
from .core.unidades import a_canonico, desde_canonico
from .calculo.combinaciones import generar_todas
from .calculo.pipeline import calcular_zapata, ResultadoZapata
from .calculo.combinada import (
    calcular_base_combinada, ResultadoBaseCombinada, MIN_COLUMNAS, MAX_COLUMNAS,
)


# Mensaje mostrado cuando falta instalar `python-docx` (exportación a Word):
# a diferencia de numpy/matplotlib/reportlab (chequeadas al arrancar en
# `run_ui.py`), es una dependencia opcional que solo hace falta al exportar,
# así que el error recién aparece en ese momento — con este mensaje en vez
# del `ModuleNotFoundError` crudo.
MSG_FALTA_DOCX = (
    "Falta instalar la dependencia 'python-docx', necesaria para exportar "
    "a Word (.docx).\n\nInstalala ejecutando en una terminal (cmd o "
    "PowerShell), dentro de la carpeta del proyecto:\n\n"
    "    pip install python-docx\n\n"
    "(o pip install -r requirements.txt) y volvé a intentar la exportación."
)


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
        raise EntradaInvalida(f"«{campo}»: '{valor}' no es un número válido.")
    if minimo is not None and x < minimo:
        raise EntradaInvalida(f"«{campo}» debe ser ≥ {minimo:g} (valor: {x:g}).")
    return x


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


def construir_combinacion(fila: dict, indice: int) -> Combinacion:
    nombre = (fila.get("nombre") or f"Comb {indice+1}").strip()
    tipo_txt = (fila.get("tipo") or "").strip().lower()
    if tipo_txt.startswith("serv"):
        tipo = TipoCombinacion.SERVICIO
    elif tipo_txt.startswith("últ") or tipo_txt.startswith("ult"):
        tipo = TipoCombinacion.ULTIMA
    else:
        raise EntradaInvalida(
            f"Combinación «{nombre}»: tipo '{fila.get('tipo')}' inválido "
            "(usar 'servicio' o 'última')."
        )
    return Combinacion(
        nombre=nombre,
        tipo=tipo,
        N=_num(fila.get("N", ""), f"N ({nombre})"),
        Vx=_num(fila.get("Vx", ""), f"Vx ({nombre})", permitir_vacio=True) or 0.0,
        Vy=_num(fila.get("Vy", ""), f"Vy ({nombre})", permitir_vacio=True) or 0.0,
        Mx=_num(fila.get("Mx", ""), f"Mx ({nombre})", permitir_vacio=True) or 0.0,
        My=_num(fila.get("My", ""), f"My ({nombre})", permitir_vacio=True) or 0.0,
    )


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
    campos: dict, recub_base: float = 0.0, base: Base | None = None,
) -> Tronco | None:
    """Construye el `Tronco` (altura + armadura long./transversal) desde los
    campos de la UI, si se cargó una altura. El tronco corre el Bloque C
    (cálculo estructural propio: cuantía/pedestal simple, estribos, empalme
    espera-tronco, flexocompresión y esbeltez) además de aportar su peso
    propio a la verificación de levantamiento (B.9); si se tilda
    `tronco_gancho`, los hierros de espera se consideran con gancho estándar
    a 90° en el anclaje en tracción (aumenta su capacidad).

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
    Devuelve None si no se cargó altura de tronco (feature opcional)."""
    h_sobre_ntn = _num(campos.get("tronco_h", ""), "h tronco",
                        permitir_vacio=True)
    if h_sobre_ntn is None:
        return None
    enterrado = base.suelo_sobre_base if base is not None else 0.0
    altura = h_sobre_ntn + enterrado
    n_esquina = _num(campos.get("tronco_n_esquina", ""), "n barras esquina tronco",
                     minimo=0, permitir_vacio=True) or 0
    n_cara_x = _num(campos.get("tronco_n_cara_x", ""), "n barras cara X tronco",
                    minimo=0, permitir_vacio=True) or 0
    n_cara_y = _num(campos.get("tronco_n_cara_y", ""), "n barras cara Y tronco",
                    minimo=0, permitir_vacio=True) or 0
    n_barras_legacy = _num(campos.get("tronco_nx", ""), "n barras long. tronco",
                           minimo=0, permitir_vacio=True) or 0
    dl_mm = _num(campos.get("tronco_dl", ""), "d_b long. tronco",
                minimo=0, permitir_vacio=True) or 0.0
    d_esq_mm = _num(campos.get("tronco_de_esq", ""), "d_b esquina tronco",
                    minimo=0, permitir_vacio=True) or 0.0
    d_cx_mm = _num(campos.get("tronco_de_cx", ""), "d_b cara X tronco",
                   minimo=0, permitir_vacio=True) or 0.0
    d_cy_mm = _num(campos.get("tronco_de_cy", ""), "d_b cara Y tronco",
                   minimo=0, permitir_vacio=True) or 0.0
    de_mm = _num(campos.get("tronco_de", ""), "d_b estribos tronco",
                minimo=0, permitir_vacio=True) or 0.0
    sep_cm = _num(campos.get("tronco_se", ""), "separación estribos tronco",
                  minimo=0, permitir_vacio=True) or 0.0
    recub = _num(campos.get("tronco_recub", ""), "recubrimiento tronco",
                minimo=0, permitir_vacio=True)
    recub = recub if recub is not None else recub_base
    patilla_cm = _num(campos.get("tronco_patilla", ""), "longitud patilla tronco",
                      minimo=0, permitir_vacio=True) or 0.0
    return Tronco(
        altura=altura, n_barras_long=int(n_barras_legacy),
        n_esquina=int(n_esquina), n_cara_x=int(n_cara_x), n_cara_y=int(n_cara_y),
        d_barras_long=a_canonico(dl_mm, "mm", "longitud") if dl_mm else 0.0,
        d_esquina=a_canonico(d_esq_mm, "mm", "longitud") if d_esq_mm else 0.0,
        d_cara_x=a_canonico(d_cx_mm, "mm", "longitud") if d_cx_mm else 0.0,
        d_cara_y=a_canonico(d_cy_mm, "mm", "longitud") if d_cy_mm else 0.0,
        d_estribos=a_canonico(de_mm, "mm", "longitud") if de_mm else 0.0,
        sep_estribos=a_canonico(sep_cm, "cm", "longitud") if sep_cm else 0.0,
        recubrimiento=recub,
        gancho_espera=bool(campos.get("tronco_gancho", False)),
        patilla_long=a_canonico(patilla_cm, "cm", "longitud") if patilla_cm else 0.0,
        direccion_patilla="",
    )


def _patillas_base(campos: dict) -> tuple[float | None, float | None]:
    """Longitud de patilla de la armadura inferior y superior de la base,
    leídas en cm de los campos `patilla_inf`/`patilla_sup` y convertidas a m.
    Devuelve None para cada una si el campo está vacío (usar el valor por
    defecto: 12·db en la inferior; barra recta sin gancho en la superior)."""
    inf_cm = _num(campos.get("patilla_inf", ""), "patilla armadura inferior",
                  minimo=0, permitir_vacio=True)
    sup_cm = _num(campos.get("patilla_sup", ""), "patilla armadura superior",
                  minimo=0, permitir_vacio=True)
    inf = a_canonico(inf_cm, "cm", "longitud") if inf_cm is not None else None
    sup = a_canonico(sup_cm, "cm", "longitud") if sup_cm is not None else None
    return inf, sup


def _construir_geometria(campos: dict):
    """Construye base, columna, materiales, suelo y opciones desde los campos.

    Devuelve (base, columna, hormigon, acero, suelo, db, db_top, d_agg).
    """
    base = Base(
        L=_num(campos.get("L", ""), "L base", minimo=0.001),
        B=_num(campos.get("B", ""), "B base", minimo=0.001),
        h=_num(campos.get("h", ""), "h base", minimo=0.001),
        Df=_num(campos.get("Df", ""), "Df (profundidad)", minimo=0.001),
        recubrimiento=_num(campos.get("recub", ""), "recubrimiento", minimo=0),
    )
    columna = construir_columna(campos, base)
    # f'c y fy se ingresan en kg/cm² (uso habitual de obra) y se convierten a
    # MPa, la unidad canónica de resistencias del motor.
    fc_kgcm2 = _num(campos.get("fc", ""), "f'c", minimo=0.001)
    fy_kgcm2 = _num(campos.get("fy", ""), "fy", minimo=0.001)
    hormigon = Hormigon(fc=a_canonico(fc_kgcm2, "kg/cm2", "tension"))
    acero = Acero(fy=a_canonico(fy_kgcm2, "kg/cm2", "tension"))
    suelo = construir_suelo(campos)
    db = _num(campos.get("db", ""), "db (diámetro de barra)", minimo=0.001)
    db_top = _num(campos.get("db_top", ""), "db superior (levantamiento, B.9)",
                  minimo=0.001, permitir_vacio=True)
    d_agg = _num(campos.get("d_agg", ""), "tamaño máx. de agregado",
                 minimo=0.001, permitir_vacio=True) or 0.020
    return base, columna, hormigon, acero, suelo, db, db_top, d_agg


def calcular_desde_campos(campos: dict, filas_combos: list[dict]) -> ResultadoZapata:
    """Camino con combinaciones cargadas a mano (uso interno / tests)."""
    base, columna, hormigon, acero, suelo, db, db_top, d_agg = _construir_geometria(campos)
    if not filas_combos:
        raise EntradaInvalida("Cargá al menos una combinación de carga.")
    combos = [construir_combinacion(f, i) for i, f in enumerate(filas_combos)]
    if not any(c.es_ultima for c in combos):
        raise EntradaInvalida(
            "Falta al menos una combinación ÚLTIMA (para la verificación estructural)."
        )
    patilla_inf, patilla_sup = _patillas_base(campos)
    return calcular_zapata(
        base, columna, suelo, hormigon, acero, combos,
        db=db, db_top=db_top, d_agg=d_agg,
        tipo_columna=campos.get("tipo_columna", "interior"),
        superficie_junta=campos.get("superficie_junta", "no_rugoso"),
        tronco=construir_tronco(campos, base.recubrimiento, base=base),
        verificar_tronco=bool(campos.get("tronco_verificar", True)),
        patilla_inferior=patilla_inf, patilla_superior=patilla_sup,
        incluir_armadura_superior=bool(campos.get("incluir_sup", True)),
    )


# ---------------------------------------------------------------------------
# Camino por HIPÓTESIS DE CARGA (convención de la UI: Ton, Rz(−)=compresión).
# ---------------------------------------------------------------------------
def convertir_hipotesis(fila: dict, indice: int) -> HipotesisCarga:
    """Convierte una fila de hipótesis (Ton, Rz(−)=compresión) a HipotesisCarga
    en unidades canónicas (kN, N con compresión positiva).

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
    tipo = _TIPO_ACCION[tipo_txt]

    def _ton_fuerza(clave):
        v = _num(fila.get(clave, ""), f"{clave} ({nombre})", permitir_vacio=True) or 0.0
        return a_canonico(v, "tonf", "fuerza")   # Ton -> kN

    def _ton_momento(clave):
        v = _num(fila.get(clave, ""), f"{clave} ({nombre})", permitir_vacio=True) or 0.0
        return a_canonico(v, "tonf.m", "momento")  # Ton·m -> kN·m

    N = -_ton_fuerza("Rz")            # Rz(−)=compresión -> N(+)=compresión
    solic = Solicitacion(
        N=N, Vx=_ton_fuerza("Rx"), Vy=_ton_fuerza("Ry"),
        Mx=_ton_momento("Mx"), My=_ton_momento("My"),
    )
    return HipotesisCarga(nombre=nombre, tipo=tipo, solic=solic)


def opciones_combinacion(campos: dict) -> OpcionesCombinacion:
    """Lee los factores f1, f2, viento e industrial desde los campos."""
    return OpcionesCombinacion(
        f1=_num(campos.get("f1", ""), "f1", minimo=0, permitir_vacio=True) or 0.5,
        f2=_num(campos.get("f2", ""), "f2", minimo=0, permitir_vacio=True) or 0.2,
        factor_viento=_num(campos.get("factor_viento", ""), "factor de viento",
                           minimo=0, permitir_vacio=True) or 1.6,
        incluir_industrial=bool(campos.get("incluir_industrial", False)),
    )


def calcular_desde_hipotesis(
    campos: dict, filas_hipotesis: list[dict],
) -> tuple[ResultadoZapata, list]:
    """Camino principal de la UI: hipótesis por tipo de acción -> combinaciones
    automáticas (A.4.3 últimas + servicio) -> cálculo de la zapata.

    Devuelve (resultado, combinaciones_generadas) para poder mostrar ambas.
    """
    base, columna, hormigon, acero, suelo, db, db_top, d_agg = _construir_geometria(campos)

    if not filas_hipotesis:
        raise EntradaInvalida("Cargá al menos una hipótesis de carga.")
    hipotesis = [convertir_hipotesis(f, i) for i, f in enumerate(filas_hipotesis)]

    from .core.acciones import TipoAccion as _TA
    if not any(h.tipo is _TA.D for h in hipotesis):
        raise EntradaInvalida(
            "Falta al menos una hipótesis de carga permanente (D)."
        )

    combos = generar_todas(hipotesis, opciones_combinacion(campos))
    if not any(c.es_ultima for c in combos):
        raise EntradaInvalida(
            "No se generaron combinaciones últimas: revisá las hipótesis cargadas."
        )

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
        "bx": "0.4", "by": "0.4",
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
        "tronco_n_esquina": "", "tronco_n_cara_x": "", "tronco_n_cara_y": "",
        "tronco_dl": "", "tronco_de_esq": "", "tronco_de_cx": "", "tronco_de_cy": "",
        "tronco_de": "",
        "tronco_se": "15", "tronco_recub": "", "tronco_gancho": False,
        "tronco_patilla": "",
        "tronco_verificar": True,
    }


def combos_por_defecto() -> list[dict]:
    return [
        {"nombre": "D+L (serv)", "tipo": "servicio", "N": "900",
         "Vx": "20", "Vy": "15", "Mx": "60", "My": "40"},
        {"nombre": "1.2D+1.6L", "tipo": "última", "N": "1350",
         "Vx": "30", "Vy": "22", "Mx": "90", "My": "60"},
    ]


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


def construir_columnas_combinada(campos: dict, base: Base, n_columnas: int) -> list[Columna]:
    columnas = []
    for i in range(1, n_columnas + 1):
        bx = _num(campos.get(f"bx_{i}", ""), f"bx columna {i}", minimo=0.001)
        by = _num(campos.get(f"by_{i}", ""), f"by columna {i}", minimo=0.001)
        pos_x = _num(campos.get(f"pos_x_{i}", ""), f"pos_x columna {i}") or 0.0
        pos_y = _num(campos.get(f"pos_y_{i}", ""), f"pos_y columna {i}",
                     permitir_vacio=True) or 0.0
        columnas.append(Columna(bx=bx, by=by, pos_x=pos_x, pos_y=pos_y))
    return columnas


def construir_tronco_combinada(
    campos: dict, indice: int, recub_base: float = 0.0, base: Base | None = None,
) -> Tronco | None:
    """Como `construir_tronco`, para la columna `indice` (1 o 2) de una base
    combinada (campos con sufijo `_{indice}`). `campos[f"tronco_h_{indice}"]`
    es la altura sobre NTN; se le suma `base.suelo_sobre_base` (Df − h) para
    obtener la altura total del tronco, igual que en `construir_tronco`."""
    h_sobre_ntn = _num(campos.get(f"tronco_h_{indice}", ""), f"h tronco {indice}",
                       permitir_vacio=True)
    if h_sobre_ntn is None:
        return None
    enterrado = base.suelo_sobre_base if base is not None else 0.0
    altura = h_sobre_ntn + enterrado
    n_esquina = _num(campos.get(f"tronco_n_esquina_{indice}", ""),
                     f"n barras esquina tronco {indice}", minimo=0, permitir_vacio=True) or 0
    n_cara_x = _num(campos.get(f"tronco_n_cara_x_{indice}", ""),
                    f"n barras cara X tronco {indice}", minimo=0, permitir_vacio=True) or 0
    n_cara_y = _num(campos.get(f"tronco_n_cara_y_{indice}", ""),
                    f"n barras cara Y tronco {indice}", minimo=0, permitir_vacio=True) or 0
    n_barras_legacy = _num(campos.get(f"tronco_nx_{indice}", ""),
                           f"n barras long. tronco {indice}", minimo=0, permitir_vacio=True) or 0
    dl_mm = _num(campos.get(f"tronco_dl_{indice}", ""), f"d_b long. tronco {indice}",
                minimo=0, permitir_vacio=True) or 0.0
    d_esq_mm = _num(campos.get(f"tronco_de_esq_{indice}", ""),
                    f"d_b esquina tronco {indice}", minimo=0, permitir_vacio=True) or 0.0
    d_cx_mm = _num(campos.get(f"tronco_de_cx_{indice}", ""),
                   f"d_b cara X tronco {indice}", minimo=0, permitir_vacio=True) or 0.0
    d_cy_mm = _num(campos.get(f"tronco_de_cy_{indice}", ""),
                   f"d_b cara Y tronco {indice}", minimo=0, permitir_vacio=True) or 0.0
    de_mm = _num(campos.get(f"tronco_de_{indice}", ""), f"d_b estribos tronco {indice}",
                minimo=0, permitir_vacio=True) or 0.0
    sep_cm = _num(campos.get(f"tronco_se_{indice}", ""), f"separación estribos tronco {indice}",
                  minimo=0, permitir_vacio=True) or 0.0
    recub = _num(campos.get(f"tronco_recub_{indice}", ""), f"recubrimiento tronco {indice}",
                minimo=0, permitir_vacio=True)
    recub = recub if recub is not None else recub_base
    patilla_cm = _num(campos.get(f"tronco_patilla_{indice}", ""),
                      f"longitud patilla tronco {indice}", minimo=0, permitir_vacio=True) or 0.0
    return Tronco(
        altura=altura, n_barras_long=int(n_barras_legacy),
        n_esquina=int(n_esquina), n_cara_x=int(n_cara_x), n_cara_y=int(n_cara_y),
        d_barras_long=a_canonico(dl_mm, "mm", "longitud") if dl_mm else 0.0,
        d_esquina=a_canonico(d_esq_mm, "mm", "longitud") if d_esq_mm else 0.0,
        d_cara_x=a_canonico(d_cx_mm, "mm", "longitud") if d_cx_mm else 0.0,
        d_cara_y=a_canonico(d_cy_mm, "mm", "longitud") if d_cy_mm else 0.0,
        d_estribos=a_canonico(de_mm, "mm", "longitud") if de_mm else 0.0,
        sep_estribos=a_canonico(sep_cm, "cm", "longitud") if sep_cm else 0.0,
        recubrimiento=recub,
        gancho_espera=bool(campos.get(f"tronco_gancho_{indice}", False)),
        patilla_long=a_canonico(patilla_cm, "cm", "longitud") if patilla_cm else 0.0,
        direccion_patilla="",
    )


def _construir_geometria_combinada(campos: dict):
    """Análogo de `_construir_geometria` para la base combinada: devuelve
    (base, columnas, hormigon, acero, suelo, db, d_agg, tipos_columna, troncos)."""
    base = Base(
        L=_num(campos.get("L", ""), "L base", minimo=0.001),
        B=_num(campos.get("B", ""), "B base", minimo=0.001),
        h=_num(campos.get("h", ""), "h base", minimo=0.001),
        Df=_num(campos.get("Df", ""), "Df (profundidad)", minimo=0.001),
        recubrimiento=_num(campos.get("recub", ""), "recubrimiento", minimo=0),
    )
    n_columnas = n_columnas_combinada(campos)
    columnas = construir_columnas_combinada(campos, base, n_columnas)
    fc_kgcm2 = _num(campos.get("fc", ""), "f'c", minimo=0.001)
    fy_kgcm2 = _num(campos.get("fy", ""), "fy", minimo=0.001)
    hormigon = Hormigon(fc=a_canonico(fc_kgcm2, "kg/cm2", "tension"))
    acero = Acero(fy=a_canonico(fy_kgcm2, "kg/cm2", "tension"))
    suelo = construir_suelo(campos)
    db = _num(campos.get("db", ""), "db (diámetro de barra)", minimo=0.001)
    d_agg = _num(campos.get("d_agg", ""), "tamaño máx. de agregado",
                 minimo=0.001, permitir_vacio=True) or 0.020
    tipos_columna = [
        campos.get(f"tipo_columna_{i}", "interior") for i in range(1, n_columnas + 1)
    ]
    troncos = [construir_tronco_combinada(campos, i, base.recubrimiento, base=base)
               for i in range(1, n_columnas + 1)]
    return base, columnas, hormigon, acero, suelo, db, d_agg, tipos_columna, troncos


def convertir_hipotesis_combinada(fila: dict, indice: int, n_columnas: int) -> list[HipotesisCarga]:
    """Convierte una fila de hipótesis de una base combinada (cargas de cada
    columna con sufijo `_1`.."_{n_columnas}") en una `HipotesisCarga` por
    columna, misma convención de unidades que `convertir_hipotesis`."""
    nombre = (fila.get("nombre") or f"H{indice+1}").strip()
    tipo_txt = (fila.get("tipo") or "").strip()
    if tipo_txt not in _TIPO_ACCION:
        raise EntradaInvalida(
            f"Hipótesis «{nombre}»: tipo de acción '{tipo_txt}' inválido "
            f"(usar uno de {', '.join(_TIPO_ACCION)})."
        )
    tipo = _TIPO_ACCION[tipo_txt]

    hipotesis = []
    for i in range(1, n_columnas + 1):
        def _ton_fuerza(clave):
            v = _num(fila.get(f"{clave}_{i}", ""), f"{clave} ({nombre}, col. {i})",
                     permitir_vacio=True) or 0.0
            return a_canonico(v, "tonf", "fuerza")

        def _ton_momento(clave):
            v = _num(fila.get(f"{clave}_{i}", ""), f"{clave} ({nombre}, col. {i})",
                     permitir_vacio=True) or 0.0
            return a_canonico(v, "tonf.m", "momento")

        N = -_ton_fuerza("Rz")
        solic = Solicitacion(
            N=N, Vx=_ton_fuerza("Rx"), Vy=_ton_fuerza("Ry"),
            Mx=_ton_momento("Mx"), My=_ton_momento("My"),
        )
        hipotesis.append(HipotesisCarga(nombre=nombre, tipo=tipo, solic=solic))
    return hipotesis


def calcular_desde_hipotesis_combinada(
    campos: dict, filas_hipotesis: list[dict],
) -> tuple[ResultadoBaseCombinada, list[list[Combinacion]]]:
    """Camino principal de la UI para bases combinadas: hipótesis por tipo de
    acción (por columna) -> combinaciones automáticas por columna -> cálculo.

    Devuelve (resultado, combos_por_columna).
    """
    n_columnas = n_columnas_combinada(campos)
    (base, columnas, hormigon, acero, suelo, db, d_agg,
     tipos_columna, troncos) = _construir_geometria_combinada(campos)

    if not filas_hipotesis:
        raise EntradaInvalida("Cargá al menos una hipótesis de carga.")
    hipotesis_por_fila = [convertir_hipotesis_combinada(f, i, n_columnas)
                          for i, f in enumerate(filas_hipotesis)]
    hipotesis_por_columna = [
        [fila[i] for fila in hipotesis_por_fila] for i in range(n_columnas)
    ]

    from .core.acciones import TipoAccion as _TA
    for i, hip_col in enumerate(hipotesis_por_columna, start=1):
        if not any(h.tipo is _TA.D for h in hip_col):
            raise EntradaInvalida(
                f"Falta al menos una hipótesis de carga permanente (D) para la columna {i}."
            )

    opciones = opciones_combinacion(campos)
    combos_por_columna = [generar_todas(hip_col, opciones) for hip_col in hipotesis_por_columna]
    if not any(c.es_ultima for c in combos_por_columna[0]):
        raise EntradaInvalida(
            "No se generaron combinaciones últimas: revisá las hipótesis cargadas."
        )

    resultado = calcular_base_combinada(
        base, columnas, combos_por_columna, suelo, hormigon, acero,
        db=db, d_agg=d_agg, tipos_columna=tipos_columna,
        superficie_junta=campos.get("superficie_junta", "no_rugoso"),
        troncos=troncos,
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
        "L": f"{L:g}", "B": "2.0", "h": "0.55", "Df": "1.2", "recub": "0.075",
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
            f"tronco_n_esquina_{i}": "", f"tronco_n_cara_x_{i}": "", f"tronco_n_cara_y_{i}": "",
            f"tronco_dl_{i}": "",
            f"tronco_de_esq_{i}": "", f"tronco_de_cx_{i}": "", f"tronco_de_cy_{i}": "",
            f"tronco_de_{i}": "", f"tronco_se_{i}": "15", f"tronco_gancho_{i}": False,
            f"tronco_patilla_{i}": "",
        })
    return campos
