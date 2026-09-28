"""
Traducción del "caso" (dict plano, serializable a JSON — el equivalente a
las 5 hojas del Excel) a las dataclasses que espera el motor de cálculo
(`main.calcular_correa` y variantes).

Vivía dentro de `app.py` (la GUI de Tkinter), pero es lógica pura sin
ninguna dependencia de interfaz: `informe_pdf.py` la necesita para rearmar
la entrada de un caso guardado y generar el PDF, y forzaba a importar toda
la GUI (Tkinter + matplotlib TkAgg) solo para eso. Vive acá para que
cualquier consumidor (GUI, generador de PDF, un futuro CLI/batch) la use
sin arrastrar Tkinter.
"""

from __future__ import annotations

from .dominio import (
    Acero, PerfilCZ, GeometriaPortico, Solape, HipotesisDeCarga, TipoAccion,
    OpcionesCombinacion, perfil_con_espesor, ConfiguracionArmado, TipoArmado,
)
from .catalogo import buscar_c, buscar_z
from .materiales import acero as acero_por_nombre
from .main import ConfigLTBGravedad, ConfigLTBSuccion, ConfigApoyo, ConfiguracionCorrea


# ===========================================================================
#  Caso de entrada — el equivalente a "las 5 hojas del Excel", en un dict
#  plano fácil de serializar a JSON y de volcar/leer de los widgets.
# ===========================================================================
def caso_por_defecto() -> dict:
    """Mismo caso de ejemplo que ya usaban `demo.py`/`io_excel.crear_plantilla`."""
    return {
        "perfil": {
            "modo": "catalogo", "nombre_catalogo": "C 180x100x30x2.5",
            "tipo": "C", "H_mm": 180.0, "B_mm": 100.0, "B2_mm": "", "D_mm": 30.0,
            "t_mm": 2.5, "R_mm": 2.5,
            "acero_modo": "catalogo", "acero_nombre": "F-24", "Fy": 23.5, "Fu": 41.0,
            "armado_tipo": "simple", "armado_separacion_almas_mm": 0.0,
        },
        "geometria": {
            "separacion_porticos_m": 6.0, "separacion_correas_m": 1.5,
            "n_tillas": 1, "condicion_apoyo": "simple", "n_luces": 1,
            "pendiente_grados": 10.0, "longitud_solape_m": 0.0,
            "usar_t_intermedio": False, "t_intermedio_mm": 2.5,
            "correa_lateral": False,
        },
        "hipotesis": [
            {"tipo": "D", "nombre": "Peso propio + cubierta", "valor_ton": 0.0150, "es_valor_lineal": False},
            {"tipo": "Lr", "nombre": "Sobrecarga de cubierta", "valor_ton": 0.0400, "es_valor_lineal": False},
            {"tipo": "W", "nombre": "Viento succión", "valor_ton": -0.0900, "es_valor_lineal": False},
        ],
        "opciones": {"f1": 0.5, "f2": 0.2, "factor_viento": 1.6, "incluir_industrial": False},
        "configuracion": {
            "ltb_gravedad_metodo": "abulonada", "ltb_gravedad_separacion_tornillos_cm": 30.0,
            "ltb_gravedad_Ly_cm": "", "ltb_gravedad_Lt_cm": "", "ltb_gravedad_Cb": 1.0,
            "ltb_succion_metodo": "factor_R", "ltb_succion_continua": False,
            "ltb_succion_factor_r_aislacion": 1.0, "ltb_succion_Ly_cm": "", "ltb_succion_Lt_cm": "",
            "ltb_succion_Cb": 1.0,
            "tipo_elemento_flecha": "cubierta",
            "apoyo_incluir": False, "apoyo_N_cm": 10.0, "apoyo_union_apoyo": "sin_unir",
            "apoyo_caso_carga": "un_ala", "apoyo_posicion": "interior", "apoyo_theta_grados": 90.0,
            "EI_solape_kNm2": "", "EI_debil_solape_kNm2": "",
        },
    }


def caso_por_defecto_para_tipo(tipo_correa: str) -> dict:
    """`caso_por_defecto()` con `geometria.correa_lateral` y
    `configuracion.tipo_elemento_flecha` precargados según el tipo de
    correa del proyecto (ver `proyecto.CORREA_LATERAL_POR_TIPO`/
    `TIPO_ELEMENTO_FLECHA_POR_TIPO`), para que una correa nueva arranque
    coherente con el tipo elegido en vez de heredar siempre el default de
    "cubierta". El usuario sigue pudiendo corregir ambos campos a mano en
    las pestañas Geometría/Configuración si el caso real lo requiere."""
    from .proyecto import CORREA_LATERAL_POR_TIPO, TIPO_ELEMENTO_FLECHA_POR_TIPO
    caso = caso_por_defecto()
    caso["geometria"]["correa_lateral"] = CORREA_LATERAL_POR_TIPO.get(tipo_correa, False)
    caso["configuracion"]["tipo_elemento_flecha"] = TIPO_ELEMENTO_FLECHA_POR_TIPO.get(tipo_correa, "cubierta")
    return caso


def f_opt(v):
    """Convierte '' -> None, cualquier otra cosa -> float. Para campos opcionales."""
    v = (v or "").strip() if isinstance(v, str) else v
    return None if v in (None, "") else float(v)


def solapes_automaticos(n_luces: int, longitud_solape_m: float) -> list[Solape]:
    """
    Arma la lista de `Solape` automáticamente: uno en CADA apoyo interno
    (índices 1..n_luces-1 — los apoyos extremos, 0 y n_luces, no llevan
    solape, ver `viga_continua.construir_malla_correa`), todos con la
    misma `longitud_solape_m` que indica el usuario. `longitud_solape_m<=0`
    = sin solapes (correa continua sin empalme modelado).
    """
    if longitud_solape_m <= 0:
        return []
    return [Solape(apoyo_id=i, longitud=longitud_solape_m) for i in range(1, n_luces)]


def armado_desde_perfil_dict(p: dict) -> ConfiguracionArmado:
    """`ConfiguracionArmado` desde `caso["perfil"]` — `.get(...)` con default
    'simple' por compatibilidad con casos guardados ANTES de esta mejora
    (JSON viejo sin estos campos)."""
    tipo = TipoArmado(p.get("armado_tipo", "simple"))
    sep_mm = float(p.get("armado_separacion_almas_mm", 0.0) or 0.0)
    return ConfiguracionArmado(tipo=tipo, separacion_almas=sep_mm / 10.0)


def longitud_solape_de_geometria(g: dict) -> float:
    """Lee `longitud_solape_m` del dict de geometría del caso. Compatibilidad
    con casos guardados en el formato viejo (tabla `solapes` de apoyo_id/
    longitud_m editada a mano): toma la longitud del primer solape, si hay."""
    if "longitud_solape_m" in g:
        return float(g["longitud_solape_m"])
    solapes_viejos = g.get("solapes") or []
    return float(solapes_viejos[0]["longitud_m"]) if solapes_viejos else 0.0


def entrada_comun(caso: dict):
    """(geo, hipotesis, opciones, config) desde el dict del caso — la parte
    de `construir_entrada` que NO depende de tener ya un perfil elegido.
    Reusada por la propuesta de perfil de catálogo (`seleccion_catalogo.py`,
    botón "Proponer sección de catálogo..."), que necesita justamente esto
    pero todavía NO tiene perfil (lo está buscando)."""
    g = caso["geometria"]
    n_luces = int(g["n_luces"])
    solapes = solapes_automaticos(n_luces, longitud_solape_de_geometria(g))
    geo = GeometriaPortico(
        separacion_porticos=float(g["separacion_porticos_m"]),
        separacion_correas=float(g["separacion_correas_m"]),
        n_tillas=int(g["n_tillas"]), condicion_apoyo=g["condicion_apoyo"],
        n_luces=n_luces, pendiente_grados=float(g["pendiente_grados"]),
        solapes=solapes, correa_lateral=bool(g.get("correa_lateral", False)),
    )

    hipotesis = [
        HipotesisDeCarga.desde_ton(
            nombre=h["nombre"], tipo=TipoAccion(h["tipo"]),
            valor_ton=float(h["valor_ton"]), es_valor_lineal=bool(h["es_valor_lineal"]),
        )
        for h in caso["hipotesis"]
    ]

    o = caso["opciones"]
    opciones = OpcionesCombinacion(
        f1=float(o["f1"]), f2=float(o["f2"]), factor_viento=float(o["factor_viento"]),
        incluir_industrial=bool(o["incluir_industrial"]),
    )

    c = caso["configuracion"]
    ltb_g = ConfigLTBGravedad(
        metodo=c["ltb_gravedad_metodo"],
        separacion_tornillos_cm=f_opt(c["ltb_gravedad_separacion_tornillos_cm"]),
        Ly_cm=f_opt(c["ltb_gravedad_Ly_cm"]), Lt_cm=f_opt(c["ltb_gravedad_Lt_cm"]),
        Cb=float(c["ltb_gravedad_Cb"]),
    )
    ltb_s = ConfigLTBSuccion(
        metodo=c["ltb_succion_metodo"], continua=bool(c["ltb_succion_continua"]),
        factor_r_aislacion=float(c["ltb_succion_factor_r_aislacion"]),
        Ly_cm=f_opt(c["ltb_succion_Ly_cm"]), Lt_cm=f_opt(c["ltb_succion_Lt_cm"]),
        Cb=float(c["ltb_succion_Cb"]),
    )
    apoyo = None
    if c["apoyo_incluir"]:
        apoyo = ConfigApoyo(
            N_cm=float(c["apoyo_N_cm"]), union_apoyo=c["apoyo_union_apoyo"],
            caso_carga=c["apoyo_caso_carga"], posicion=c["apoyo_posicion"],
            theta_grados=float(c["apoyo_theta_grados"]),
        )
    config = ConfiguracionCorrea(
        ltb_gravedad=ltb_g, ltb_succion=ltb_s,
        tipo_elemento_flecha=c["tipo_elemento_flecha"], apoyo=apoyo,
        EI_solape=f_opt(c["EI_solape_kNm2"]), EI_debil_solape=f_opt(c["EI_debil_solape_kNm2"]),
    )

    return geo, hipotesis, opciones, config


def construir_entrada(caso: dict):
    """Arma (perfil, geo, hipotesis, opciones, config, perfil_intermedio,
    verificar_empalme, armado) desde el dict del caso — misma lógica que
    `io_excel._leer_*`, pero desde el dict de la UI en vez de celdas de
    Excel. `perfil_intermedio` es `None` salvo que el caso tenga
    `geometria.usar_t_intermedio=True` (correa continua con espesor
    distinto en los vanos intermedios, ver `main.calcular_correa_dos_secciones`)
    — en ese caso es una copia de `perfil` con `t` = `geometria.t_intermedio_mm`.
    `verificar_empalme` (bool) pide el split tramo con empalme/sin empalme
    (`main.calcular_correa_verificacion_empalmes`) — mutuamente excluyente
    con `usar_t_intermedio` en la UI (ver `_on_usar_t_intermedio` en
    `app.py`). YA NO es una opción manual: se activa automáticamente
    siempre que hay solape configurado (`longitud_solape_m > 0`) — un
    empalme siempre debe verificarse, tanto en la zona doblada como fuera
    de ella (ver conversación de diseño)."""
    p = caso["perfil"]
    if p["acero_modo"] == "catalogo":
        ac = acero_por_nombre(p["acero_nombre"])
    else:
        ac = Acero(Fy=float(p["Fy"]), Fu=float(p["Fu"]))

    if p["modo"] == "catalogo":
        nombre = p["nombre_catalogo"].strip()
        if nombre.upper().startswith("C"):
            perfil = buscar_c(nombre).a_perfil_cz(ac)
        elif nombre.upper().startswith("Z"):
            perfil = buscar_z(nombre).a_perfil_cz(ac)
        else:
            raise ValueError(f"nombre_catalogo {nombre!r} no empieza con 'C' ni 'Z'.")
    else:
        B2_mm = f_opt(p["B2_mm"])
        perfil = PerfilCZ(
            tipo=p["tipo"], H=float(p["H_mm"]) / 10.0, B=float(p["B_mm"]) / 10.0,
            B2=(B2_mm / 10.0 if B2_mm is not None else None),
            D=float(p["D_mm"]) / 10.0, t=float(p["t_mm"]) / 10.0, R=float(p["R_mm"]) / 10.0,
            acero=ac,
        )

    geo, hipotesis, opciones, config = entrada_comun(caso)
    armado = armado_desde_perfil_dict(p)

    perfil_intermedio = None
    g = caso["geometria"]
    if g.get("usar_t_intermedio", False):
        perfil_intermedio = perfil_con_espesor(perfil, float(g["t_intermedio_mm"]) / 10.0)
    # Siempre que hay solape configurado, se verifican los dos tramos (con y
    # sin empalme) — ya no es una casilla opcional, ver docstring arriba.
    verificar_empalme = longitud_solape_de_geometria(g) > 0

    return perfil, geo, hipotesis, opciones, config, perfil_intermedio, verificar_empalme, armado
