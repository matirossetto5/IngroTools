"""
Del «caso» —un dict plano, serializable a JSON: lo que guarda un proyecto, lo que arma la
interfaz y lo que manda la web— a los datos del motor, y su cálculo (`calcular_caso`).

La interfaz, la memoria, el cómputo de materiales, la propuesta de catálogo, el estudio
paramétrico y la web pasan todos por acá, así que un caso da lo mismo en cualquiera.
"""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass, replace

from .catalogo import buscar_c, buscar_z
from .dominio import (
    Acero,
    ConfiguracionArmado,
    GeometriaPortico,
    HipotesisDeCarga,
    OpcionesCombinacion,
    PerfilCZ,
    Solape,
    TipoAccion,
    TipoArmado,
)
from .main import (
    ConfigApoyo,
    ConfigLTBGravedad,
    ConfigLTBSuccion,
    ConfiguracionCorrea,
    ReporteCorrea,
    calcular_tramos,
    validar_tramos,
)
from .materiales import acero as acero_por_nombre
from .proyecto import CORREA_LATERAL_POR_TIPO, TIPO_ELEMENTO_FLECHA_POR_TIPO

# ===========================================================================
#  Criterios FIJOS de la empresa, iguales para toda correa
# ===========================================================================
# Gravedad (ala superior comprimida): abulonada a la chapa (C.3.1.4), un tornillo cada 30 cm.
SEPARACION_TORNILLOS_CM = 30.0
# Succión (ala inferior comprimida): método general (C.3.1.2.1) con la separación entre
# tillas. Cb = 1,0, conservador; opcional, calculado por segmento entre tillas.
CB_FIJO = 1.0
# Correas Z: siempre continuas, con un empalme en cada apoyo interno del 10 % de la luz a
# cada lado (`Solape.longitud` es el total, 20 %).
FRACCION_EMPALME_Z_POR_LADO = 0.10
# Factor de W en las combinaciones últimas, según el nivel con que se cargó: viento de
# servicio (CIRSOC 102-2005), 1,6 o 1,5; viento último (CIRSOC 102-2025), 1,0.
FACTORES_VIENTO_ADMITIDOS = (1.6, 1.5, 1.0)


def longitud_empalme_z(separacion_porticos_m: float) -> float:
    """Longitud TOTAL del empalme en cada apoyo de una correa Z [m]."""
    return 2.0 * FRACCION_EMPALME_Z_POR_LADO * separacion_porticos_m


# ===========================================================================
#  Lectura de números
# ===========================================================================
def numero(valor, que: str) -> float:
    """`valor` (número o texto, con coma o punto decimal) a float. `ValueError` con el
    nombre del dato (`que`) si no es un número finito."""
    try:
        x = float(valor.strip().replace(",", ".") if isinstance(valor, str) else valor)
    except (TypeError, ValueError):
        raise ValueError(f"{que}: {valor!r} no es un número.") from None
    if not math.isfinite(x):
        raise ValueError(f"{que}: {valor!r} no es un número válido.")
    return x


def numero_opcional(valor, que: str) -> float | None:
    """`numero`, o `None` si está vacío."""
    vacio = valor is None or (isinstance(valor, str) and not valor.strip())
    return None if vacio else numero(valor, que)


def entero(valor, que: str) -> int:
    x = numero(valor, que)
    if x != int(x):
        raise ValueError(f"{que}: tiene que ser un número entero (se leyó {x:g}).")
    return int(x)


# ===========================================================================
#  Perfil
# ===========================================================================
def tipo_perfil_de_caso(p: dict) -> str:
    """'C'/'Z' de `caso["perfil"]` (en el catálogo, la inicial del nombre)."""
    if p["modo"] == "catalogo":
        return p["nombre_catalogo"].strip()[:1].upper()
    return str(p["tipo"]).strip().upper()


def acero_de_caso(p: dict) -> Acero:
    if p["acero_modo"] == "catalogo":
        return acero_por_nombre(p["acero_nombre"])
    return Acero(Fy=numero(p["Fy"], "Fy"), Fu=numero(p["Fu"], "Fu"))


def perfil_de_caso(p: dict) -> PerfilCZ:
    """El `PerfilCZ` de `caso["perfil"]`, del catálogo o con sus medidas en mm."""
    acero = acero_de_caso(p)
    if p["modo"] == "catalogo":
        nombre = p["nombre_catalogo"].strip()
        buscar = {"C": buscar_c, "Z": buscar_z}.get(nombre[:1].upper())
        if buscar is None:
            raise ValueError(f"El perfil {nombre!r} no es del catálogo: su nombre no empieza con C ni con Z.")
        return buscar(nombre).a_perfil_cz(acero)
    B2 = numero_opcional(p["B2_mm"], "B2")
    return PerfilCZ(
        tipo=tipo_perfil_de_caso(p), H=numero(p["H_mm"], "H") / 10.0, B=numero(p["B_mm"], "B") / 10.0,
        B2=None if B2 is None else B2 / 10.0, D=numero(p["D_mm"], "D") / 10.0,
        t=numero(p["t_mm"], "t") / 10.0, R=numero(p["R_mm"], "R") / 10.0, acero=acero)


def armado_de_caso(p: dict) -> ConfiguracionArmado:
    """Simple si el caso no lo trae (guardado antes de existir la sección armada)."""
    tipo = TipoArmado(p.get("armado_tipo", "simple"))
    if tipo is not TipoArmado.ESPALDA_ESPALDA:
        return ConfiguracionArmado(tipo)
    separacion = numero_opcional(p.get("armado_separacion_almas_mm"), "Separación entre almas") or 0.0
    return ConfiguracionArmado(tipo, separacion_almas=separacion / 10.0)


# ===========================================================================
#  Geometría
# ===========================================================================
def geometria_efectiva(caso: dict) -> dict:
    """
    `caso["geometria"]` con las reglas fijas aplicadas, traiga lo que traiga el caso:

    - correa Z: continua (dos luces por lo menos), con el empalme de
      `longitud_empalme_z` y sin otro espesor en los vanos intermedios;
    - correa simplemente apoyada: una luz, sin empalme ni otro espesor;
    - correa de entrepiso: horizontal, con toda la carga vertical en el eje fuerte;
    - correa lateral: la pendiente no interviene.
    """
    g = dict(caso["geometria"])
    if tipo_perfil_de_caso(caso["perfil"]) == "Z":
        g["condicion_apoyo"] = "continua"
        g["n_luces"] = max(2, entero(g.get("n_luces", 1), "Cantidad de luces"))
        g["longitud_solape_m"] = longitud_empalme_z(numero(g["separacion_porticos_m"], "Luz entre pórticos"))
        g["usar_t_intermedio"] = False
    elif g["condicion_apoyo"] == "simple":
        g["n_luces"], g["longitud_solape_m"], g["usar_t_intermedio"] = 1, 0.0, False
    if caso["configuracion"].get("tipo_elemento_flecha") == "entrepiso":
        g["correa_lateral"] = False
        g["pendiente_grados"] = 0.0
    elif g.get("correa_lateral"):
        g["pendiente_grados"] = 0.0
    return g


def longitud_solape_de_geometria(g: dict) -> float:
    """Longitud del empalme [m]. Los casos guardados con la tabla vieja `solapes` toman la
    del primero."""
    if "longitud_solape_m" in g:
        return numero_opcional(g["longitud_solape_m"], "Longitud de empalme") or 0.0
    viejos = g.get("solapes") or []
    return numero(viejos[0]["longitud_m"], "Longitud de empalme") if viejos else 0.0


def solapes_automaticos(n_luces: int, longitud_m: float) -> list[Solape]:
    """Un empalme igual en cada apoyo INTERNO (ninguno si `longitud_m` es 0)."""
    if longitud_m == 0:
        return []
    return [Solape(apoyo_id=i, longitud=longitud_m) for i in range(1, n_luces)]


def geometria_de_caso(caso: dict) -> GeometriaPortico:
    g = geometria_efectiva(caso)
    n_luces = entero(g["n_luces"], "Cantidad de luces")
    return GeometriaPortico(
        separacion_porticos=numero(g["separacion_porticos_m"], "Luz entre pórticos"),
        separacion_correas=numero(g["separacion_correas_m"], "Separación entre correas"),
        n_tillas=entero(g["n_tillas"], "Cantidad de tillas"),
        condicion_apoyo=g["condicion_apoyo"], n_luces=n_luces,
        pendiente_grados=numero(g["pendiente_grados"], "Pendiente"),
        solapes=solapes_automaticos(n_luces, longitud_solape_de_geometria(g)),
        correa_lateral=bool(g.get("correa_lateral", False)))


# ===========================================================================
#  Combinaciones y configuración
# ===========================================================================
def opciones_de_caso(caso: dict) -> OpcionesCombinacion:
    """Del caso sale solo el factor de viento; los demás son fijos."""
    defecto = OpcionesCombinacion()
    fw = numero_opcional((caso.get("opciones") or {}).get("factor_viento"), "Factor de viento")
    if fw is None:
        return defecto
    if not any(abs(fw - ok) < 1e-9 for ok in FACTORES_VIENTO_ADMITIDOS):
        raise ValueError(f"Factor de viento {fw:g} no admitido: usar 1,6 o 1,5 (W de servicio) ó 1,0 (W último).")
    return replace(defecto, factor_viento=fw)


def opciones_combinacion_dict(factor_viento: float | None = None) -> dict:
    d = OpcionesCombinacion()
    return {"f1": d.f1, "f2": d.f2, "factor_viento": d.factor_viento if factor_viento is None else float(factor_viento),
            "incluir_industrial": d.incluir_industrial, "sobrecarga_alternada": d.sobrecarga_alternada}


def configuracion_de_caso(c: dict) -> ConfiguracionCorrea:
    apoyo = None
    if c["apoyo_incluir"]:
        apoyo = ConfigApoyo(
            N_cm=numero(c["apoyo_N_cm"], "Longitud de apoyo N"), union_apoyo=c["apoyo_union_apoyo"],
            caso_carga=c["apoyo_caso_carga"], posicion=c["apoyo_posicion"],
            theta_grados=numero(c["apoyo_theta_grados"], "Ángulo θ del apoyo"))
    return ConfiguracionCorrea(
        ltb_gravedad=ConfigLTBGravedad(metodo="abulonada", separacion_tornillos_cm=SEPARACION_TORNILLOS_CM, Cb=CB_FIJO),
        ltb_succion=ConfigLTBSuccion(metodo="general", Cb=CB_FIJO, Cb_calculado=bool(c.get("ltb_Cb_calculado", False))),
        tipo_elemento_flecha=c["tipo_elemento_flecha"],
        denominador_flecha=numero_opcional(c.get("denominador_flecha"), "Límite de flecha L/"),
        apoyo=apoyo,
        EI_solape=numero_opcional(c["EI_solape_kNm2"], "EI en el solape"),
        EI_debil_solape=numero_opcional(c["EI_debil_solape_kNm2"], "EI débil en el solape"))


def hipotesis_de_caso(caso: dict) -> list[HipotesisDeCarga]:
    return [HipotesisDeCarga.desde_ton(
        nombre=h["nombre"], tipo=TipoAccion(h["tipo"]),
        valor_ton=numero(h["valor_ton"], f"Hipótesis «{h['nombre'] or h['tipo']}»"),
        es_valor_lineal=bool(h["es_valor_lineal"])) for h in caso["hipotesis"]]


# ===========================================================================
#  Entrada completa y cálculo
# ===========================================================================
@dataclass(frozen=True)
class EntradaCorrea:
    """Un caso traducido a los datos del motor."""
    perfil: PerfilCZ
    geo: GeometriaPortico
    hipotesis: list[HipotesisDeCarga]
    opciones: OpcionesCombinacion
    config: ConfiguracionCorrea
    armado: ConfiguracionArmado = ConfiguracionArmado()
    perfil_intermedio: PerfilCZ | None = None     # vanos intermedios con otro espesor

    def validar(self) -> None:
        if not self.hipotesis:
            raise ValueError("La correa no tiene hipótesis de carga.")
        validar_tramos(self.geo, self.armado, self.perfil_intermedio)

    def calcular(self) -> dict[str, ReporteCorrea]:
        """Reportes por tramo (ver `main.calcular_tramos`)."""
        self.validar()
        return calcular_tramos(self.perfil, self.geo, self.hipotesis, self.opciones, self.config,
                               self.armado, self.perfil_intermedio)


def construir_entrada(caso: dict) -> EntradaCorrea:
    """Los datos del motor para `caso`. `ValueError` si algún dato no es válido."""
    p, g = caso["perfil"], geometria_efectiva(caso)
    perfil = perfil_de_caso(p)
    intermedio = None
    if g.get("usar_t_intermedio", False):
        intermedio = replace(perfil, t=numero(g["t_intermedio_mm"], "Espesor de vanos intermedios") / 10.0)
    return EntradaCorrea(
        perfil=perfil, geo=geometria_de_caso(caso), hipotesis=hipotesis_de_caso(caso),
        opciones=opciones_de_caso(caso), config=configuracion_de_caso(caso["configuracion"]),
        armado=armado_de_caso(p), perfil_intermedio=intermedio)


def calcular_caso(caso: dict) -> dict[str, ReporteCorrea]:
    """Reportes por tramo de un caso. `ValueError` si la entrada no es válida."""
    return construir_entrada(caso).calcular()


# ===========================================================================
#  Casos nuevos
# ===========================================================================
_CASO_CUBIERTA = {
    "perfil": {
        "modo": "catalogo", "nombre_catalogo": "C 180x100x30x2.5",
        "tipo": "C", "H_mm": 180.0, "B_mm": 100.0, "B2_mm": "", "D_mm": 30.0, "t_mm": 2.5, "R_mm": 2.5,
        "acero_modo": "catalogo", "acero_nombre": "F-24", "Fy": 23.5, "Fu": 41.0,
        "armado_tipo": "simple", "armado_separacion_almas_mm": 0.0,
    },
    "geometria": {
        "separacion_porticos_m": 6.0, "separacion_correas_m": 1.5,
        "n_tillas": 1, "condicion_apoyo": "simple", "n_luces": 1,
        "pendiente_grados": 10.0, "longitud_solape_m": 0.0,
        "usar_t_intermedio": False, "t_intermedio_mm": 2.5, "correa_lateral": False,
    },
    "hipotesis": [
        {"tipo": "D", "nombre": "Peso propio + cubierta", "valor_ton": 0.0150, "es_valor_lineal": False},
        {"tipo": "Lr", "nombre": "Sobrecarga de cubierta", "valor_ton": 0.0400, "es_valor_lineal": False},
        {"tipo": "W", "nombre": "Viento succión", "valor_ton": -0.0900, "es_valor_lineal": False},
    ],
    "opciones": opciones_combinacion_dict(),
    "configuracion": {
        "tipo_elemento_flecha": "cubierta", "denominador_flecha": "", "ltb_Cb_calculado": False,
        "apoyo_incluir": False, "apoyo_N_cm": 10.0, "apoyo_union_apoyo": "sin_unir",
        "apoyo_caso_carga": "un_ala", "apoyo_posicion": "automatica", "apoyo_theta_grados": 90.0,
        "EI_solape_kNm2": "", "EI_debil_solape_kNm2": "",
    },
}

_HIPOTESIS_PARED = [
    {"tipo": "D", "nombre": "Peso propio + revestimiento", "valor_ton": 0.0100, "es_valor_lineal": False},
    {"tipo": "W", "nombre": "Viento presión", "valor_ton": 0.0700, "es_valor_lineal": False},
    {"tipo": "W", "nombre": "Viento succión", "valor_ton": -0.0600, "es_valor_lineal": False},
]
_HIPOTESIS_ENTREPISO = [
    {"tipo": "D", "nombre": "Peso propio + entrepiso", "valor_ton": 0.0800, "es_valor_lineal": False},
    {"tipo": "L", "nombre": "Sobrecarga de uso", "valor_ton": 0.2000, "es_valor_lineal": False},
]


def caso_por_defecto(tipo_correa: str = "cubierta") -> dict:
    """Caso de ejemplo con que arranca una correa nueva, coherente con su tipo
    (`proyecto.TIPOS_CORREA`): geometría, límite de flecha e hipótesis."""
    caso = copy.deepcopy(_CASO_CUBIERTA)
    caso["geometria"]["correa_lateral"] = CORREA_LATERAL_POR_TIPO[tipo_correa]
    caso["configuracion"]["tipo_elemento_flecha"] = TIPO_ELEMENTO_FLECHA_POR_TIPO[tipo_correa]
    if tipo_correa in ("lateral", "frente_posterior"):
        caso["geometria"]["pendiente_grados"] = 0.0
        caso["hipotesis"] = copy.deepcopy(_HIPOTESIS_PARED)
    elif tipo_correa == "entrepiso":
        caso["geometria"].update(pendiente_grados=0.0, separacion_porticos_m=4.0, separacion_correas_m=0.6)
        caso["hipotesis"] = copy.deepcopy(_HIPOTESIS_ENTREPISO)
    return caso
