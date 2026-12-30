"""Puente de Ingrowind para la versión web (Pyodide, en el navegador).

Reutiliza tal cual los ejecutores de `gui/ejecutar_*.py` (cálculo y memoria de texto) y la vista guiada de la memoria
(`ui/widgets/memoria_html.a_html`, módulo puro). Acá solo vive lo que en el escritorio hace la interfaz Qt:

* la **especificación de los formularios** (secciones, campos, opciones, defectos y cuándo se ve cada campo), que la
  web dibuja de forma genérica;
* la **lectura de los datos** (`armar_*`), copia de los `armar_args()` de `ui/pages/*_page.py` sobre un diccionario
  de textos en lugar de widgets;
* las **tarjetas de resultado**, copia de los `tarjetas_de()` de cada página.

Todo entra y sale como JSON (texto), así el puente con JavaScript no depende de conversiones de objetos.
"""

from __future__ import annotations

import argparse
import json
import re
from collections.abc import Callable

from gui.ejecutar_cartel import calcular_resultados_cartel, generar_reporte_cartel
from gui.ejecutar_cartel_2005 import (
    TIPOS_2005,
    calcular_resultados_cartel_2005,
    generar_reporte_cartel_2005,
    generar_reporte_comparacion_cartel,
)
from gui.ejecutar_cubierta_aislada import FORMAS as FORMAS_CA
from gui.ejecutar_cubierta_aislada import calcular_resultados_ca, generar_reporte_ca
from gui.ejecutar_cubierta_aislada_2005 import (
    calcular_resultados_ca_2005,
    generar_reporte_ca_2005,
    generar_reporte_comparacion_ca,
)
from gui.ejecutar_cubiertas_curvas import MODOS as MODOS_CURVAS
from gui.ejecutar_cubiertas_curvas import calcular_resultados_curvas, generar_reporte_curvas
from gui.ejecutar_edificio_cr import (
    FORMAS_CUBIERTA,
    H_MAXIMA_PARTE_1_M,
    calcular_resultados_cr,
    generar_reporte_cr,
)
from gui.ejecutar_edificio_cr_2005 import (
    calcular_resultados_cr_2005,
    generar_reporte_comparacion_cr,
    generar_reporte_cr_2005,
)
from gui.ejecutar_edificio_sprfv import (
    _NOMBRES_CLASIFICACION,
    METODOS_G,
    ErrorEntrada,
    calcular_resultados,
    generar_reporte,
)
from gui.ejecutar_edificio_sprfv_2005 import (
    calcular_resultados_2005,
    generar_reporte_2005,
    generar_reporte_comparacion,
)
from gui.ejecutar_otras_estructuras import MODOS as MODOS_OE
from gui.ejecutar_otras_estructuras import calcular_resultados_oe, generar_reporte_oe
from gui.ejecutar_paneles_solares import MODOS as MODOS_PANELES
from gui.ejecutar_paneles_solares import calcular_resultados_paneles, generar_reporte_paneles
from gui.ejecutar_silos import CASOS_AGRUPADO, calcular_resultados_silo, generar_reporte_silo
from gui.numeros import a_numero
from reportes import escena_3d as e3d
from reportes import escenas_tipologias as et
from reportes import unidades as un
from reportes import visual_edificio
from reportes.esquemas import dibujar_cartel, dibujar_curvas
from reportes.mapa_zonas_cr import CASOS_CR, dibujar_mapa_zonas_cr
from reportes.mapa_zonas_cr import disponible as mapa_cr_disponible
from ui.widgets.memoria_html import a_html
from viento102.edificio_cr.area_efectiva import TIPO_TRAMO, TIPO_TRIBUTARIA, area_efectiva_viento
from viento102.edificio_sprfv import alturas_cubierta
from viento102.edificio_sprfv.ciudades_viento import ciudades_disponibles, v_por_ciudad
from viento102.edificio_sprfv.tipos import CategoriaRiesgo, DireccionViento
from viento102.edificio_sprfv_2005.constantes import VELOCIDADES_CIUDADES_2005

PERSONALIZADO = "(Personalizado)"
CLASIFICACIONES_CON_ABERTURA = {"parcialmente_abierto", "parcialmente_cerrado"}
ETIQUETAS_CLASIFICACION = {
    "cerrado": "Cerrado", "parcialmente_cerrado": "Parcialmente cerrado",
    "parcialmente_abierto": "Parcialmente abierto", "abierto": "Abierto",
}
NORMAS = {"2025": "CIRSOC 102-25", "2005": "CIRSOC 102-2005"}
EXPOSICION_A = "La exposición A no existe en CIRSOC 102-25 (Art. 1.7.3: solo B, C y D)."
SUGERENCIA_A = "Elegí B, C o D, o calculá con la norma CIRSOC 102-2005."

# ============================================================================ especificación de formularios


def _num(k: str, etiqueta: str, **kw) -> dict:
    return {"k": k, "tipo": "num", "etiqueta": etiqueta, **kw}


def _combo(k: str, etiqueta: str, opciones: dict[str, str] | list[str], **kw) -> dict:
    pares = list(opciones.items()) if isinstance(opciones, dict) else [(o, o) for o in opciones]
    return {"k": k, "tipo": "combo", "etiqueta": etiqueta, "opciones": [list(p) for p in pares], **kw}


def _check(k: str, etiqueta: str, **kw) -> dict:
    return {"k": k, "tipo": "check", "etiqueta": etiqueta, **kw}


def _nota(texto: str, **kw) -> dict:
    return {"tipo": "nota", "etiqueta": texto, **kw}


def _seccion(titulo: str, campos: list[dict], abierta: bool = True, **kw) -> dict:
    return {"titulo": titulo, "abierta": abierta, "campos": campos, **kw}


DEFECTOS_VIENTO = {
    "v": "45", "exposicion": "C", "clasificacion": "cerrado", "kzt": "1.0", "altitud": "0",
    "altura_abertura": "", "ciudad": PERSONALIZADO, "categoria_riesgo": "II",
}


def _sitio(con_norma: bool, nota_norma: str = "", extra: list[dict] | None = None) -> dict:
    """«Viento y terreno»: norma (si la tipología tiene la 2005), V, ciudad, categoría, exposición, Kzt y altitud."""
    campos: list[dict] = []
    if con_norma:
        campos += [_combo("norma", "Norma de cálculo", NORMAS), _nota(nota_norma)]
    campos += [
        _num("v", "Velocidad básica del viento V [m/s]"),
        {"k": "ciudad", "tipo": "ciudad", "etiqueta": "Ciudad (Fig. 1.5-1D, opcional)"},
        _combo("categoria_riesgo", "Categoría de Riesgo (Art. 1.14)", ["I", "II", "III", "IV"]),
    ]
    if con_norma:
        campos.append(_num("v_2005", "V según la 2005 [m/s] (vacío = igual a V)",
                           si={"norma": ["2005"], "ciudad": [PERSONALIZADO]}))
    campos += [
        _combo("exposicion", "Categoría de exposición", ["B", "C", "D", "A"] if con_norma else ["B", "C", "D"]),
        _num("kzt", "Factor topográfico Kzt (1,0 = sin efectos)"),
        _num("altitud", "Altitud del terreno s.n.m. [m]"),
    ]
    return _seccion("Viento y terreno", campos + (extra or []))


def _cerramiento(con_abertura: bool = True, extra: list[dict] | None = None, titulo: str = "Cerramiento") -> dict:
    orden = [k for k in ETIQUETAS_CLASIFICACION if k in _NOMBRES_CLASIFICACION]
    campos = [_combo("clasificacion", "Clasificación de cerramiento", {k: ETIQUETAS_CLASIFICACION[k] for k in orden})]
    if con_abertura:
        campos += [
            _num("altura_abertura", "Altura de la abertura más alta [m]",
                 si={"clasificacion": sorted(CLASIFICACIONES_CON_ABERTURA)}),
            _nota("Obligatorio para clasificación parcialmente abierta o parcialmente cerrada (Art. 2.4.1)."),
        ]
    return _seccion(titulo, campos + (extra or []))


def _rafaga(nota: str = "Estructura rígida: G = 0,85 (Art. 2.9.1).") -> dict:
    return _seccion("Factor de ráfaga", [_num("g", "Forzar G (vacío = 0,85)"), _nota(nota)], abierta=False)


def _sin(claves: tuple[str, ...]) -> dict[str, str]:
    return {k: v for k, v in DEFECTOS_VIENTO.items() if k not in claves}


NOTA_NORMA = ("«CIRSOC 102-2005» calcula con la edición anterior; la sección «Comparación 2005 / 2025» muestra las dos "
              "juntas. La exposición A y el factor de importancia I (categoría) son de la 2005; Ke y la altitud, de la 2025.")

# --- Edificio SPRFV
MODOS_ALTURAS = {
    "media": ("Altura media h y pendiente θ", ("altura", "theta")),
    "columna_theta": ("Altura de columna y pendiente θ", ("altura_columna", "theta")),
    "columna_cumbrera": ("Altura de columna y de cumbrera", ("altura_columna", "altura_cumbrera")),
}
CAMPOS_ALTURAS = ("altura_columna", "altura_cumbrera", "altura", "theta")
SISTEMAS_N1 = {
    "": "Dato: n1 ingresada",
    "portico_acero": "Estimar: pórtico de acero (Ec. 1.9-2)",
    "portico_hormigon": "Estimar: pórtico de hormigón (Ec. 1.9-3)",
    "otros": "Estimar: otros sistemas (Ec. 1.9-4)",
}


def _calculado(clave: str) -> dict:
    """Modos de altura en los que el campo se calcula (no se escribe)."""
    return {"modo_alturas": [m for m, (_, editables) in MODOS_ALTURAS.items() if clave not in editables]}


SPEC_SPRFV = [
    _seccion("Geometría de la nave", [
        _num("cumbrera", "L — paralela a la cumbrera [m]"),
        _num("normal_cumbrera", "B — normal a la cumbrera [m]"),
        _combo("modo_alturas", "Datos de altura", {k: e for k, (e, _) in MODOS_ALTURAS.items()}),
        _num("altura_columna", "Altura de columna (alero) [m]", calculado=_calculado("altura_columna")),
        _num("altura_cumbrera", "Altura de cumbrera [m]", calculado=_calculado("altura_cumbrera")),
        _num("altura", "h — altura media de cubierta [m]", calculado=_calculado("altura")),
        _num("theta", "θ — pendiente de cubierta [°]", calculado=_calculado("theta")),
        _num("rumbo_cumbrera", "Rumbo de la cumbrera [° desde el N] (opcional)"),
        _nota("Nave rectangular a dos aguas. Para θ ≤ 10° h es la altura de alero; con θ > 10° es el promedio de alero "
              "y cumbrera (Art. 1.3). Los campos en gris se calculan."),
    ]),
    _sitio(True, NOTA_NORMA, extra=[
        _nota("Kzt variable (opcional): vacío = igual al Kzt de arriba (que rige a la altura h, viento normal a la "
              "cumbrera)."),
        _num("kzt_paralela", "Kzt viento paralelo a la cumbrera, a h"),
        _num("kzt_abertura", "Kzt a la altura de la abertura (normal)"),
        _num("kzt_abertura_paralela", "Kzt a la abertura (paralelo)"),
    ]),
    _cerramiento(titulo="Cerramiento (Art. 1.10)"),
    _seccion("Factor de ráfaga (Art. 1.9)", [
        _combo("metodo_g", "Método", METODOS_G),
        _combo("origen_n1", "Frecuencia natural n1", SISTEMAS_N1, si={"metodo_g": ["flexible"]}),
        _num("n1", "n1 [Hz]", si={"metodo_g": ["flexible"], "origen_n1": [""]}),
        _num("beta", "Amortiguamiento β [%]", si={"metodo_g": ["flexible"]}),
        _nota("Gf usa n1 y β; con «Estimar» n1 sale de la frecuencia aproximada del Art. 1.9.3 (h < 90 m y h < 4·L). "
              "β orientativo (Coment. C 1.9): acero 1 %, hormigón 1,5–2 %."),
        _num("g", "Forzar G (vacío = según el método)"),
    ], abierta=False),
]
DEFECTOS_SPRFV = {
    "modo_alturas": "media", "altura_columna": "", "altura_cumbrera": "",
    "cumbrera": "40", "normal_cumbrera": "20", "altura": "8", "theta": "15", "g": "", "rumbo_cumbrera": "",
    "kzt_paralela": "", "kzt_abertura": "", "kzt_abertura_paralela": "",
    "metodo_g": "fijo_085", "origen_n1": "", "n1": "", "beta": "1",
    **DEFECTOS_VIENTO, "norma": "2025", "v_2005": "",
}

# --- Edificio C&R
ETIQUETA_FORMA_CR = {
    "dos_aguas": "A dos aguas (o plana)", "cuatro_aguas": "A cuatro aguas", "escalonada": "Escalonada (Fig. 5.3-3)",
    "dos_aguas_multiple": "A dos aguas múltiple (Fig. 5.3-4)", "vertiente_unica": "De vertiente única (Fig. 5.3-5)",
    "diente_sierra": "En diente de sierra (Fig. 5.3-6)", "cupula": "Cúpula (Fig. 5.3-7)",
    "abovedada": "Abovedada (Fig. 5.3-8)",
}
ETIQUETA_TIPO_COMP = {
    TIPO_TRAMO: "Tramo entre apoyos (correa, montante, panel)",
    TIPO_TRIBUTARIA: "Área tributaria directa (vidrio, sujetador)",
}
ETIQUETA_SIERRA = {"A": "Módulo A (a barlovento)", "BCD": "Módulos B, C, D"}
CON_VOLADIZO = ["dos_aguas", "cuatro_aguas", "escalonada"]
SPEC_CR = [
    _seccion("Geometría", [
        _num("cumbrera", "Dimensión paralela a la cumbrera [m]"),
        _num("normal_cumbrera", "Dimensión normal a la cumbrera [m]"),
        _num("altura", "Altura media h [m]"),
        _num("theta", "Ángulo de cubierta θ [°]"),
        _combo("forma", "Forma de cubierta", {f: ETIQUETA_FORMA_CR[f] for f in FORMAS_CUBIERTA}),
        _check("voladizo", "Con voladizo (θ ≤ 7°, Nota 7 Fig. 5.3-2A)", si={"forma": CON_VOLADIZO}),
        _check("zona_1_prima", "Incluir zona 1' (edificios grandes, θ ≤ 7°)", si={"forma": CON_VOLADIZO}),
        _nota("h > 20 m pasa a la Parte 2 (Art. 5.4)."),
    ]),
    _seccion("Elemento", [
        _num("area", "Área tributaria efectiva [m²]"),
        _nota("Define el GCp de cada zona por las curvas de área de las Figs. 5.3-x. ¿No sabés el área efectiva? "
              "Calculala con la luz y el ancho tributario del componente (Cap. 1: ancho efectivo ≥ luz/3 en tramos):"),
        _combo("tipo_comp", "Tipo de componente", ETIQUETA_TIPO_COMP),
        _num("luz_comp", "Luz entre apoyos [m]"),
        _num("ancho_comp", "Ancho tributario [m]"),
        {"k": "area_comp", "tipo": "derivado", "etiqueta": "Área efectiva calculada",
         "boton": {"etiqueta": "Usar como área efectiva", "destino": "area"}},
    ]),
    _seccion("Datos de la forma de cubierta", [
        _combo("modulo_sierra", "Módulo de la sierra (zona 3)", ETIQUETA_SIERRA, si={"forma": ["diente_sierra"]}),
        _num("modulo_menor_dim", "Menor dimensión de un módulo [m]", si={"forma": ["diente_sierra", "dos_aguas_multiple"]}),
        _num("r_flecha", "r = flecha / luz (0 < r ≤ 0,5)", si={"forma": ["abovedada"]}),
        _num("escalon_h1", "h1, altura del escalón [m] (solo 2005, Fig. 5C)", si={"forma": ["escalonada"]}),
        _num("z_domo", "hD+f, altura total del domo [m]", si={"forma": ["cupula"]}),
        _nota("Módulo vacío = la menor dimensión del edificio. hD+f se usa para q (Nota 1, Fig. 5.3-7)."),
    ], si={"forma": ["diente_sierra", "dos_aguas_multiple", "abovedada", "cupula", "escalonada"]}),
    _seccion("Edificio elevado (Fig. 5.3-1A)", [
        _check("elevado", "Agregar la superficie horizontal inferior"),
        _num("hb", "hB, superficie inferior [m] (≥ 0,60)", si={"elevado": ["1"]}),
        _num("ancho_pared", "Ancho de la pared adyacente [m]", si={"elevado": ["1"]}),
    ], abierta=False, si_altura={"max": H_MAXIMA_PARTE_1_M}),
    _seccion("Edificio alto, h > 20 m (Art. 5.4)", [
        _num("z_punto", "z del punto a barlovento [m] (vacío = h)"),
        _num("altura_abertura", "Altura de la abertura más alta [m]"),
        _check("proc_alternativo", "Solo 2005, 20 < h < 30 m y h/B ≤ 1: Figs. 5 a 7 con la Ec. 18 (Art. 5.12.4.3)"),
        _num("parapeto", "Altura del parapeto [m]"),
        _nota("Parapeto ≥ 1 m con θ ≤ 10°: la zona 3 pasa a zona 2. La abertura solo para parcialmente cerrado o abierto."),
    ], si_altura={"min": H_MAXIMA_PARTE_1_M}),
    _sitio(True, NOTA_NORMA),
    _cerramiento(con_abertura=False),
]
DEFECTOS_CR = {
    "cumbrera": "40", "normal_cumbrera": "20", "altura": "8", "theta": "15", "forma": "dos_aguas",
    "area": "2", "voladizo": "", "zona_1_prima": "",
    "modulo_sierra": "A", "modulo_menor_dim": "", "r_flecha": "0.3", "z_domo": "",
    "elevado": "", "hb": "1.5", "ancho_pared": "10",
    "z_punto": "", "altura_abertura": "", "parapeto": "", "norma": "2025", "v_2005": "", "escalon_h1": "",
    "proc_alternativo": "", "luz_comp": "", "ancho_comp": "", "tipo_comp": TIPO_TRAMO,
    **_sin(("altura_abertura",)),
}

# --- Cartel
SPEC_CARTEL = [
    _seccion("Cartel", [
        _num("ancho", "Ancho B [m]"),
        _num("alto", "Dimensión vertical s [m]"),
        _num("altura", "Altura h del borde superior [m]"),
        _num("solidez", "Solidez ε (vacío = lleno)"),
        _num("espesor", "Espesor t, 2 caras (vacío = no)"),
        _num("retorno", "Esquina de retorno Lr [m] (vacío = no)", si={"norma": ["2025"]}),
        _combo("tipo", "Tipo de estructura (solo 2005)", TIPOS_2005, si={"norma": ["2005"]}),
        _combo("elementos", "Elementos (abiertos / torres, 2005)", {"planos": "Caras planas", "circulares": "Circulares"},
               si={"norma": ["2005"]}),
        _num("diametro", "Diámetro D de los elementos [m] (2005)", si={"norma": ["2005"]}),
        _check("diagonal", "Viento en la diagonal (torre cuadrada, 2005)", si={"norma": ["2005"]}),
        _nota("2005, abiertos y torres: la solidez ε es obligatoria (Tabla 12: 0 a 0,70) y B × s es el área de una cara; "
              "en carteles llenos (Tabla 11) solo se usa si hay aberturas < 30 %.", si={"norma": ["2005"]}),
        _nota("Solidez entre 0,70 y 1,00 (Nota 1 de la Fig. 4.4-1); el espesor solo para carteles de dos caras "
              "cerradas (Nota 2). Lr es el largo del tramo que dobla en el borde: reduce la franja 0-s del Caso C (B/s ≥ 5)."),
    ]),
    _sitio(True, "«CIRSOC 102-2005» usa la Tabla 11 y qz al baricentro (Art. 5.13, Ec. 20); la sección «Comparación "
                 "2005 / 2025» muestra las dos. La categoría de riesgo fija I (2005)."),
    _rafaga(),
]
DEFECTOS_CARTEL = {
    "ancho": "12", "alto": "3", "altura": "8", "solidez": "", "espesor": "", "retorno": "", "g": "", "norma": "2025", "v_2005": "",
    "tipo": "lleno", "elementos": "planos", "diametro": "", "diagonal": "",
    **_sin(("altura_abertura", "clasificacion")),
}

# --- Cubierta aislada
SPEC_CA = [
    _seccion("Geometría", [
        _combo("forma", "Forma de cubierta", FORMAS_CA),
        _num("theta", "Ángulo θ [°] (0 a 45)"),
        _num("largo", "L, en dirección del viento [m]"),
        _num("ancho", "B, normal al viento [m]"),
        _num("altura", "h, altura media [m]"),
        _check("bloqueo", "Con bloqueo del flujo bajo la cubierta"),
        _nota("Rango de aplicación 0,25 ≤ h/L ≤ 1 (Figs. 2.4-4 a 2.4-7)."),
        _num("zeta", "ζ, relación de bloqueo 0 a 1 (solo 2005)", si={"norma": ["2005"]}),
        _check("alero_alto", "ζ > 0: bloqueo hacia el alero más alto (2005, Tabla I.1)", si={"norma": ["2005"]}),
        _num("cenefa", "Altura de cenefa / tímpano [m] (solo 2005)", si={"norma": ["2005"]}),
        _nota("En la 2005, θ de «Dos aguas con diedro negativo» se toma negativo (Tabla I.2: |θ| de 5° a 20°); W = L "
              "del formulario (sentido de la pendiente) y L = B.", si={"norma": ["2005"]}),
    ]),
    _sitio(True, "«CIRSOC 102-2005» calcula con el Anexo I (Tablas I.1 y I.2, Cpn global y por zona); la sección "
                 "«Comparación 2005 / 2025» muestra las envolventes de las dos. La categoría de riesgo fija I (2005)."),
    _seccion("Componentes y revestimientos", [
        _num("area", "Área efectiva del elemento [m²]"),
        _nota("Selecciona una de las tres bandas de área de las Figs. 5.5-1/2/3 (no se interpola)."),
    ]),
    _rafaga(),
]
DEFECTOS_CA = {
    "forma": "vertiente_unica", "theta": "10", "largo": "10", "ancho": "8", "altura": "4",
    "bloqueo": "", "area": "3", "g": "", "norma": "2025", "v_2005": "", "zeta": "0", "alero_alto": "", "cenefa": "",
    **_sin(("altura_abertura", "clasificacion")),
}

# --- Cubiertas curvas
SPEC_CURVAS = [
    _seccion("Geometría", [
        _combo("modo", "Tipo de cubierta", MODOS_CURVAS),
        _num("luz", "Luz B [m] (bóveda) / diámetro D [m] (cúpula)"),
        _num("flecha", "Flecha f [m]"),
        _num("altura_base", "Altura de arranque [m]"),
        _num("longitud", "Longitud a lo largo de la cumbrera [m]", si={"modo": ["abovedada"]}),
    ]),
    _sitio(False),
    _cerramiento(),
    _rafaga("Estructura rígida: G = 0,85 (Art. 1.9.1)."),
]
DEFECTOS_CURVAS = {"modo": "abovedada", "luz": "20", "flecha": "4", "altura_base": "6", "longitud": "", "g": "",
                   **DEFECTOS_VIENTO}

# --- Silos
SPEC_SILOS = [
    _seccion("Geometría", [
        _num("diametro", "Diámetro D [m]"),
        _num("altura", "Altura de pared H [m]"),
        _num("theta", "Ángulo del techo θ [°]"),
        _num("separacion_fondo", "Separación fondo–suelo C [m]"),
        _nota("D y H ≤ 40 m, 0,25 ≤ H/D ≤ 4, θ entre 0 y 30° (Art. 5.10). C vacío = apoyado en el suelo."),
    ]),
    _seccion("Agrupamiento", [
        _num("s_d", "Espaciamiento s/D"),
        _combo("caso_agrupado", "Caso agrupado (Fig. 5.10-4)", CASOS_AGRUPADO),
        _nota("Vacío o ≥ 2 = aislado; ≤ 1,25 = agrupado; entre ambos se interpola."),
    ]),
    _sitio(False),
    _seccion("Presión interna y C&R", [
        _check("abierto_arriba", "Abierto en la parte superior (Ec. 5.10-5)"),
        _num("gcpi", "GCpi si es cerrado (vacío = 0)"),
        _num("area", "Área efectiva C&R [m²]"),
    ]),
    _rafaga(),
]
DEFECTOS_SILOS = {
    "diametro": "10", "altura": "15", "theta": "5", "s_d": "", "caso_agrupado": "A",
    "abierto_arriba": "", "gcpi": "", "area": "20", "separacion_fondo": "", "g": "",
    **_sin(("altura_abertura", "clasificacion")),
}

# --- Paneles solares
FORMAS_TECHO = {"dos_aguas": "A dos aguas (o plana)", "cuatro_aguas": "A cuatro aguas"}
SOBRE_TECHO = ["techo_inclinado", "techo_paralelo"]
SPEC_PANELES = [
    _seccion("Instalación", [
        _combo("modo", "Instalación", MODOS_PANELES),
        _num("area", "Área efectiva del elemento [m²]"),
    ]),
    _seccion("Panel sobre techo", [
        _num("altura", "h, altura media del edificio [m]"),
        _num("omega", "ω, ángulo panel–techo [°]"),
        _num("theta_techo", "θ del techo [°]"),
        _num("h2", "h2, borde superior del panel [m]"),
        _num("d0", "d0, distancia al borde del techo [m]"),
        _num("d1", "d1 [m] (vacío = fila simple)"),
        _num("d2", "d2 [m] (vacío = sin definir)"),
        _nota("ω de 0 a 35° y θ ≤ 7° en el Art. 4.5.3; ω ≤ 2° para paneles paralelos (Art. 4.5.4)."),
    ], si={"modo": SOBRE_TECHO}),
    _seccion("Bajo perfil sobre techo (Art. 4.5.3)", [
        _num("cuerda", "Lp, cuerda del panel [m]"),
        _num("h1", "h1 [m] (vacío = no verificar)"),
        _num("parapeto", "hpt, altura del parapeto [m]"),
        _num("wl", "WL, mayor dimensión del edificio [m]"),
        _num("ws", "WS, menor dimensión del edificio [m]"),
        _check("cerca_del_borde", "A ≤ 1,5·Lp del borde expuesto de su fila (γE = 1,5)"),
        _nota("Lp ≤ 2,10 m y h1 ≤ 0,65 m."),
    ], si={"modo": ["techo_inclinado"]}),
    _seccion("Paralelo al techo (Art. 4.5.4)", [
        _combo("forma", "Forma de cubierta", FORMAS_TECHO),
        _check("voladizo", "Con voladizo (solo θ ≤ 7°)"),
        _check("zona_1_prima", "Incluir zona 1' (θ ≤ 7°)"),
        _nota("Usa los (GCp) del Cap. 5 para la zona de techo donde está el panel."),
    ], si={"modo": ["techo_paralelo"]}),
    _seccion("Sobre el terreno (Art. 4.5.5)", [
        _num("lc", "Lc, cuerda del panel [m]"),
        _num("wg", "Wg, ancho del conjunto [m]"),
        _num("omega_t", "ω, ángulo panel–terreno [°]"),
        _num("h_conjunto", "h, altura de referencia [m]"),
        _num("s_filas", "S, separación entre filas [m]"),
        _num("sp", "Sp, huelgo entre paneles [m]"),
        _num("s_l", "SL, separación longitudinal [m]"),
        _num("s_t", "ST, separación transversal [m]"),
        _num("numero_filas", "Cantidad de filas"),
        _num("frecuencia", "n, frecuencia natural [Hz]"),
        _nota("Fig. 4.5-9: Lc 1,8 a 4,4 m; Wg/Lc ≥ 7; ω 0 a 60°; 0,5 ≤ h/Lc ≤ 0,8 (qh se evalúa en h); "
              "0,2 ≤ Lc/S ≤ 0,6; Sp ≤ 0,014·Lc; SL ≤ 0,25·Lc; ST ≤ 2·S; ≥ 3 filas. n es opcional (para Ns)."),
    ], si={"modo": ["terreno"]}),
    _sitio(False),
]
DEFECTOS_PANELES = {
    "modo": "techo_inclinado", "area": "2",
    "altura": "10", "omega": "10", "theta_techo": "3", "h2": "0.8", "d0": "6", "d1": "", "d2": "",
    "cuerda": "2.0", "h1": "", "parapeto": "0.5", "wl": "40", "ws": "20", "cerca_del_borde": "1",
    "forma": "dos_aguas", "voladizo": "", "zona_1_prima": "",
    "lc": "2.5", "wg": "30", "omega_t": "25", "h_conjunto": "1.5", "s_filas": "6", "sp": "0.02", "s_l": "0.3",
    "s_t": "6", "numero_filas": "5", "frecuencia": "",
    **_sin(("altura_abertura", "clasificacion")),
}

# --- Otras estructuras
CON_CUBIERTA = ["parapeto", "voladizo", "alero"]
SPEC_OE = [
    _seccion("Elemento", [_combo("modo", "Elemento", MODOS_OE)]),
    _seccion("Edificio de apoyo", [
        _num("altura", "h, altura media de cubierta [m]"),
        _num("theta", "θ de la cubierta [°]", si={"modo": ["parapeto", "voladizo"]}),
    ]),
    _seccion("Cubierta y zonas (Cap. 5, h ≤ 20 m)", [
        _combo("forma", "Forma de cubierta", FORMAS_TECHO, si={"modo": ["parapeto", "voladizo"]}),
        _num("normal_cumbrera", "Dimensión paralela al viento [m]", si={"modo": ["parapeto", "voladizo"]}),
        _num("area", "Área efectiva de viento [m²]"),
        _combo("zona_pared", "Zona de pared del elemento", ["4", "5"], si={"modo": ["parapeto", "voladizo"]}),
        _combo("zona_cubierta", "Zona de cubierta del elemento", ["1", "2", "3"], si={"modo": ["parapeto", "voladizo"]}),
    ], si={"modo": CON_CUBIERTA}),
    _seccion("Equipo sobre techo (Art. 4.5.1)", [
        _num("b", "B del edificio, normal al viento [m]"),
        _num("l", "L del edificio, paralela al viento [m]"),
        _num("af", "Af, área proyectada vertical [m²]"),
        _num("ar", "Ar, área proyectada horizontal [m²]"),
        _num("area_pared_equipo", "Área de cada pared del equipo [m²]"),
        _nota("El área de cada pared del equipo se usa para su C&R (Art. 5.8)."),
    ], si={"modo": ["equipo"]}),
    _seccion("Parapeto", [_num("altura_parapeto", "Altura del parapeto [m]")], si={"modo": ["parapeto"]}),
    _seccion("Alero adosado (Art. 5.9)", [
        _num("hc_he", "hc/he"),
        _nota("hc = altura en el borde exterior, he = altura en el borde adosado."),
    ], si={"modo": ["alero"]}),
    _sitio(False),
    _cerramiento(con_abertura=False),
    _rafaga(),
]
DEFECTOS_OE = {
    "modo": "equipo", "altura": "10", "theta": "3", "forma": "dos_aguas", "normal_cumbrera": "20",
    "area": "2", "zona_pared": "4", "zona_cubierta": "2",
    "b": "20", "l": "40", "af": "6", "ar": "8", "area_pared_equipo": "6",
    "altura_parapeto": "1.0", "hc_he": "0.7", "g": "",
    **DEFECTOS_VIENTO,
}

# ============================================================================ lectura de datos


class Formulario:
    """Lo mismo que `FormularioBase` del escritorio, pero sobre un diccionario de textos."""

    def __init__(self, datos: dict) -> None:
        self.datos = datos

    def valor(self, clave: str) -> str:
        v = self.datos.get(clave, "")
        if isinstance(v, bool):
            return "1" if v else ""
        return "" if v is None else str(v)

    def marcado(self, clave: str) -> bool:
        return self.valor(clave) in ("1", "true", "True")

    def _leer_float(self, clave: str, etiqueta: str) -> float:
        numero = a_numero(self.valor(clave))
        if numero is None:
            raise ErrorEntrada(f"«{etiqueta}» no es un número válido: {self.valor(clave).strip()!r}")
        return numero

    def _leer_float_opcional(self, clave: str, etiqueta: str) -> float | None:
        if not self.valor(clave).strip():
            return None
        return self._leer_float(clave, etiqueta)

    def norma(self) -> str:
        return "2005" if self.valor("norma") == "2005" else "2025"

    def velocidades(self) -> tuple[float, float | None]:
        """(V de la 2025, V de la 2005 o None): copia de `FormularioBase.velocidades`."""
        ciudad = self.valor("ciudad") or PERSONALIZADO
        v = self._leer_float("v", "Velocidad básica del viento")
        if self.norma() == "2005" and ciudad != PERSONALIZADO and ciudad in VELOCIDADES_CIUDADES_2005:
            return v_por_ciudad(ciudad, CategoriaRiesgo[self.valor("categoria_riesgo")]), v
        return v, self._leer_float_opcional("v_2005", "V según la edición 2005")

    def altura_abertura(self) -> float | None:
        if self.valor("clasificacion") not in CLASIFICACIONES_CON_ABERTURA:
            return None
        altura = self._leer_float_opcional("altura_abertura", "Altura de la abertura más alta")
        if altura is None:
            raise ErrorEntrada("Esta clasificación necesita la altura de la abertura más alta (Art. 2.4.1).")
        return altura

    def viento(self, *claves: str) -> dict:
        """Campos de viento comunes que pide cada ejecutor."""
        leer = {
            "v": lambda: self._leer_float("v", "Velocidad básica del viento"),
            "exposicion": lambda: self.valor("exposicion"),
            "clasificacion": lambda: self.valor("clasificacion"),
            "kzt": lambda: self._leer_float("kzt", "Factor topográfico Kzt"),
            "altitud": lambda: self._leer_float("altitud", "Altitud"),
            "categoria_riesgo": lambda: self.valor("categoria_riesgo"),
        }
        return {c: leer[c]() for c in claves}


def _sin_a(f: Formulario) -> None:
    if f.valor("exposicion") == "A":
        raise ErrorEntrada(EXPOSICION_A, SUGERENCIA_A)


def _comparar(generar: Callable[[argparse.Namespace], str], args: argparse.Namespace) -> str:
    try:
        return generar(args)
    except ErrorEntrada as exc:
        return f"No se puede comparar: {_mensaje(exc)}"


def _mensaje(exc: Exception) -> str:
    sugerencia = getattr(exc, "sugerencia", None)
    return str(exc) + (f" {sugerencia}" if sugerencia else "")


_RE_CITAS = re.compile(r"Las citas <span[^>]*><u>Art\. / Fig\. / Tabla</u></span>\s*abren la página del reglamento\. ")
_RE_ORIGINAL = re.compile(r"Con «Ver texto original» ves la (memoria|comparación) sin formato(?: \(la misma que\s*se exporta\))?\.")


def _html(texto: str) -> str:
    """Memoria guiada sin enlaces al reglamento; la ayuda inicial nombra los botones de la web, no los del escritorio."""
    html, _ = a_html(texto, citas_activas=False)
    html = _RE_CITAS.sub("", html)
    return _RE_ORIGINAL.sub(lambda m: f"«Descargar texto» baja la {m.group(1)} sin formato.", html)


def _p(valor: float, dec: int = 3, signo: bool = True) -> str:
    return f"{un.fmt(valor, dec, signo=signo)} {un.actual()}"


# ---------------------------------------------------------------------------- edificio SPRFV


def _alturas_sprfv(f: Formulario) -> dict[str, str]:
    """Completa los campos de altura que se calculan según el modo (como `_sincronizar_alturas`)."""
    modo = f.valor("modo_alturas") if f.valor("modo_alturas") in MODOS_ALTURAS else "media"
    editables = MODOS_ALTURAS[modo][1]
    for clave in editables:
        f._leer_float(clave, {"altura_columna": "Altura de columna", "altura_cumbrera": "Altura de cumbrera",
                              "altura": "Altura media de cubierta", "theta": "Pendiente de cubierta"}[clave])
    entradas = [f._leer_float(c, c) for c in editables]
    b = f._leer_float("normal_cumbrera", "Dimensión normal a la cumbrera")
    try:
        if modo == "media":
            r = alturas_cubierta.desde_h_y_theta(entradas[0], entradas[1], b)
        elif modo == "columna_theta":
            r = alturas_cubierta.desde_columna_y_theta(entradas[0], entradas[1], b)
        else:
            r = alturas_cubierta.desde_columna_y_cumbrera(entradas[0], entradas[1], b)
    except ValueError as exc:
        raise ErrorEntrada(str(exc)) from None
    valores = {"altura_columna": r.alero, "altura_cumbrera": r.cumbrera, "altura": r.h, "theta": r.theta}
    calculados = {c: f"{v:.4f}".rstrip("0").rstrip(".") for c, v in valores.items() if c not in editables}
    f.datos.update(calculados)
    return calculados


def armar_sprfv(f: Formulario) -> argparse.Namespace:
    v25, v05 = f.velocidades()
    metodo = f.valor("metodo_g") if f.valor("metodo_g") in METODOS_G else "fijo_085"
    if metodo != "flexible":
        g_args = {"metodo_g": metodo, "n1": None, "sistema_n1": None, "beta": None}
    else:
        sistema = f.valor("origen_n1") or None
        beta = f._leer_float("beta", "Amortiguamiento β")
        g_args = {"metodo_g": metodo, "n1": None if sistema else f._leer_float("n1", "Frecuencia natural n1"),
                  "sistema_n1": sistema, "beta": beta / 100.0}
    return argparse.Namespace(
        cumbrera=f._leer_float("cumbrera", "Dimensión paralela a la cumbrera"),
        normal_cumbrera=f._leer_float("normal_cumbrera", "Dimensión normal a la cumbrera"),
        altura=f._leer_float("altura", "Altura media de cubierta"),
        theta=f._leer_float("theta", "Ángulo de cubierta"),
        v=v25, exposicion=f.valor("exposicion"), categoria_riesgo=f.valor("categoria_riesgo"), v_2005=v05,
        clasificacion=f.valor("clasificacion"),
        kzt=f._leer_float("kzt", "Factor topográfico Kzt"),
        altitud=f._leer_float("altitud", "Altitud"),
        rumbo_cumbrera=f._leer_float_opcional("rumbo_cumbrera", "Rumbo de la cumbrera"),
        kzt_paralela=f._leer_float_opcional("kzt_paralela", "Kzt (viento paralelo)"),
        kzt_abertura=f._leer_float_opcional("kzt_abertura", "Kzt a la altura de la abertura"),
        kzt_abertura_paralela=f._leer_float_opcional("kzt_abertura_paralela", "Kzt a la abertura (paralelo)"),
        altura_abertura=f.altura_abertura(),
        g=f._leer_float_opcional("g", "Factor de ráfaga G"),
        **g_args,
    )


def calcular_sprfv(f: Formulario) -> dict:
    derivados = _alturas_sprfv(f)
    args = armar_sprfv(f)
    if f.norma() == "2005":
        r, reporte = calcular_resultados_2005(args), generar_reporte_2005(args)
    else:
        _sin_a(f)
        r, reporte = calcular_resultados(args), generar_reporte(args)
    todas = [z for zs in r.resultados.values() for z in zs]
    gcpi = max((abs(z.gcpi_utilizado) for z in todas), default=0.0)
    pmax = max((z.p_neta for z in todas), default=0.0)
    pmin = min((z.p_neta for z in todas), default=0.0)
    sub = (f"Kh = {r.kh:.2f} · Kd = {r.kd:.2f} · I = {r.importancia:.2f}" if r.norma == "2005"
           else f"Kh = {r.kh:.2f} · Kd = {r.kd:.2f} · Ke = {r.ke:.2f}")
    if r.kzt_variable:
        sub = f"normal · paralelo: {_p(r.qh_por_direccion[DireccionViento.PARALELA_A_CUMBRERA], signo=False)} (Kzt variable)"
    tarjetas = [
        ("Presión dinámica qh", _p(r.qh, signo=False), sub),
        ("Factor de ráfaga", f"{r.g:.3f}", METODOS_G.get(f.valor("metodo_g"), "").split(" (")[0]),
        ("Presión interna GCpi", f"± {gcpi:.2f}", ETIQUETAS_CLASIFICACION.get(f.valor("clasificacion"), "")),
        ("Presión máx.", _p(pmax, 2), "presión (empuja)"),
        ("Succión máx.", _p(pmin, 2), "succión (tira)"),
    ]
    return {"r": r, "reporte": reporte, "tarjetas": tarjetas, "derivados": derivados,
            "comparacion": _comparar(generar_reporte_comparacion, args)}


# ---------------------------------------------------------------------------- edificio C&R


def _area_comp(f: Formulario) -> dict[str, str]:
    luz, ancho = f._leer_float_opcional("luz_comp", "Luz"), f._leer_float_opcional("ancho_comp", "Ancho")
    if luz is None or ancho is None:
        return {"area_comp": ""}
    tipo = f.valor("tipo_comp") if f.valor("tipo_comp") in ETIQUETA_TIPO_COMP else TIPO_TRAMO
    try:
        res = area_efectiva_viento(luz, ancho, tipo)
    except ValueError as exc:
        return {"area_comp": str(exc)}
    extra = (f" (ancho ampliado a {res.ancho_efectivo_m:.2f} m = luz/3; tributaria real {res.area_tributaria_m2:g} m²)"
             if res.ajustada else "")
    return {"area_comp": f"Área efectiva = {res.area_m2:.3g} m²{extra}", "area_comp_valor": f"{res.area_m2:.3g}"}


def armar_cr(f: Formulario) -> argparse.Namespace:
    v25, v05 = f.velocidades()
    forma = f.valor("forma") if f.valor("forma") in ETIQUETA_FORMA_CR else "dos_aguas"
    modulo = f.valor("modulo_sierra") if f.valor("modulo_sierra") in ETIQUETA_SIERRA else "A"
    h = f._leer_float_opcional("altura", "Altura media de cubierta")
    elevado = f.marcado("elevado") and h is not None and h <= H_MAXIMA_PARTE_1_M
    return argparse.Namespace(
        cumbrera=f._leer_float("cumbrera", "Dimensión paralela a la cumbrera"),
        normal_cumbrera=f._leer_float("normal_cumbrera", "Dimensión normal a la cumbrera"),
        altura=f._leer_float("altura", "Altura media de cubierta"),
        theta=f._leer_float("theta", "Ángulo de cubierta"),
        forma=forma,
        area=f._leer_float("area", "Área tributaria efectiva"),
        voladizo=f.marcado("voladizo"),
        zona_1_prima=f.marcado("zona_1_prima"),
        modulo_sierra=modulo,
        modulo_menor_dim=f._leer_float_opcional("modulo_menor_dim", "Menor dimensión del módulo"),
        r_flecha=f._leer_float("r_flecha", "r") if forma == "abovedada" else 0.0,
        z_domo=f._leer_float_opcional("z_domo", "Altura del domo hD+f") if forma == "cupula" else None,
        hb=f._leer_float("hb", "hB") if elevado else None,
        ancho_pared=f._leer_float("ancho_pared", "Ancho de la pared") if elevado else None,
        z_punto=f._leer_float_opcional("z_punto", "Altura del punto z"),
        altura_abertura=f._leer_float_opcional("altura_abertura", "Altura de la abertura"),
        parapeto=f._leer_float_opcional("parapeto", "Altura del parapeto"),
        v=v25,
        **f.viento("exposicion", "clasificacion", "kzt", "altitud", "categoria_riesgo"),
        proc_alternativo=f.marcado("proc_alternativo") and f.norma() == "2005",
        escalon_h1=f._leer_float_opcional("escalon_h1", "Altura del escalón h1"),
        v_2005=v05,
    )


def calcular_cr(f: Formulario) -> dict:
    derivados = _area_comp(f)
    args = armar_cr(f)
    if f.norma() == "2005":
        r, reporte = calcular_resultados_cr_2005(args), generar_reporte_cr_2005(args)
    else:
        _sin_a(f)
        r, reporte = calcular_resultados_cr(args), generar_reporte_cr(args)
    filas = r.filas + r.inferior
    neg = min(filas, key=lambda x: x.p_negativa_dis, default=None)
    pos = max(filas, key=lambda x: x.p_positiva_dis, default=None)
    tarjetas = [
        ("p (−) máx.", _p(neg.p_negativa_dis), f"{neg.elemento} · {neg.zona}") if neg else ("p (−) máx.", "—", ""),
        ("p (+) máx.", _p(pos.p_positiva_dis), f"{pos.elemento} · {pos.zona}") if pos else ("p (+) máx.", "—", ""),
        ("qh", _p(r.qh, signo=False),
         f"Parte {r.parte} · GCpi = ±{r.gcpi.positivo:g}" + (f" · I = {r.importancia:.2f}" if r.norma == "2005" else "")),
        ("Distancia de borde a", f"{r.a:.2f} m", r.figura_cubierta),
    ]
    return {"r": r, "reporte": reporte, "tarjetas": tarjetas, "derivados": derivados,
            "comparacion": _comparar(generar_reporte_comparacion_cr, args)}


# ---------------------------------------------------------------------------- cartel


def armar_cartel(f: Formulario) -> argparse.Namespace:
    v25, v05 = f.velocidades()
    return argparse.Namespace(
        ancho=f._leer_float("ancho", "Ancho del cartel B"),
        alto=f._leer_float("alto", "Dimensión vertical s"),
        altura=f._leer_float("altura", "Altura h"),
        solidez=f._leer_float_opcional("solidez", "Solidez ε"),
        espesor=f._leer_float_opcional("espesor", "Espesor t"),
        retorno=f._leer_float_opcional("retorno", "Esquina de retorno Lr"),
        tipo=f.valor("tipo") if f.valor("tipo") in TIPOS_2005 else "lleno",
        elementos="circulares" if f.valor("elementos") == "circulares" else "planos",
        diametro=f._leer_float_opcional("diametro", "Diámetro D"),
        diagonal=f.marcado("diagonal"),
        g=f._leer_float_opcional("g", "Factor de ráfaga G"),
        v=v25,
        **f.viento("exposicion", "kzt", "altitud", "categoria_riesgo"),
        v_2005=v05,
    )


def calcular_cartel(f: Formulario) -> dict:
    args = armar_cartel(f)
    if f.norma() == "2005":
        r, reporte = calcular_resultados_cartel_2005(args), generar_reporte_cartel_2005(args)
    else:
        _sin_a(f)
        r, reporte = calcular_resultados_cartel(args), generar_reporte_cartel(args)
    c = ("no aplica", f"B/s = {r.b_s:.1f} < 2")
    if r.caso_c:
        mayor = max(r.caso_c, key=lambda x: x.fuerza_n)
        c = (f"{mayor.fuerza_n / 1000:.2f} kN", f"franja {mayor.region} · B/s = {r.b_s:.1f}")
    elif r.caso_c_nota:
        c = ("ver memoria", "no definido para este B/s")
    casos = "F Casos I y II" if getattr(r, "norma", "2025") == "2005" else "F Casos A y B"
    tarjetas = [
        (casos, f"{r.fuerza_ab_n / 1000:.2f} kN", f"Caso B: e = {r.excentricidad_m:.2f} m"),
        ("Cf de diseño", f"{r.cf_diseno:.2f}", "Fig. 4.4-1"),
        ("qh", _p(r.qh, signo=False), f"{r.qh:.0f} N/m²"),
        ("Caso C", *c),
    ]
    return {"r": r, "reporte": reporte, "tarjetas": tarjetas,
            "comparacion": _comparar(generar_reporte_comparacion_cartel, args)}


# ---------------------------------------------------------------------------- cubierta aislada


def armar_ca(f: Formulario) -> argparse.Namespace:
    v25, v05 = f.velocidades()
    return argparse.Namespace(
        forma=f.valor("forma") if f.valor("forma") in FORMAS_CA else "vertiente_unica",
        theta=f._leer_float("theta", "Ángulo de cubierta"),
        largo=f._leer_float("largo", "L"),
        ancho=f._leer_float("ancho", "B"),
        altura=f._leer_float("altura", "h"),
        bloqueo=f.marcado("bloqueo"),
        area=f._leer_float("area", "Área efectiva"),
        g=f._leer_float_opcional("g", "Factor de ráfaga G"),
        v=v25,
        **f.viento("exposicion", "kzt", "altitud", "categoria_riesgo"),
        v_2005=v05,
        zeta=f._leer_float_opcional("zeta", "ζ") or 0.0,
        alero_alto=f.marcado("alero_alto"),
        cenefa=f._leer_float_opcional("cenefa", "Altura de cenefa"),
    )


def args_2005_ca(a: argparse.Namespace) -> argparse.Namespace:
    """Convención de la 2005 (copia de `CubiertaAisladaPage._args_2005`)."""
    b = argparse.Namespace(**vars(a))
    b.ancho_w, b.largo_l = a.largo, a.ancho
    if a.forma == "dos_aguas_diedro_negativo":
        b.forma, b.theta = "dos_aguas", -abs(a.theta)
    return b


def calcular_ca(f: Formulario) -> dict:
    args = armar_ca(f)
    if f.norma() == "2005":
        a5 = args_2005_ca(args)
        r, reporte = calcular_resultados_ca_2005(a5), generar_reporte_ca_2005(a5)
        comparacion = generar_reporte_comparacion_ca(a5)
        loc_min = min(r.locales, key=lambda x: x.p_min)
        tarjetas = [
            ("p neta máx. SPRFV", _p(r.global_.p_min), f"global · Cpn mín {r.global_.cpn_min:+.2f} · {r.fuente}"),
            ("qh", _p(r.qh, signo=False), f"G = {r.g:g} · I = {r.importancia:g}"),
            ("Distancia de borde a", "W/10, L/10", "Fig. I.1"),
            ("C&R p (−) máx.", _p(loc_min.p_min), f"{loc_min.zona} · Cpn {loc_min.cpn_min:+.2f}"),
        ]
        return {"r": r, "reporte": reporte, "tarjetas": tarjetas, "comparacion": comparacion}
    _sin_a(f)
    comparacion = _comparar(generar_reporte_comparacion_ca, args_2005_ca(args))
    r, reporte = calcular_resultados_ca(args), generar_reporte_ca(args)
    fila = max(r.normal, key=lambda x: max(abs(x.pw), abs(x.pl)), default=None)
    pmax = ("—", "")
    if fila is not None:
        p = fila.pw if abs(fila.pw) >= abs(fila.pl) else fila.pl
        pmax = (_p(p), f"{fila.direccion} · {fila.caso}")
    cr = ("—", "")
    if r.cr:
        x = min(r.cr, key=lambda x: x.p_negativa)
        cr = (_p(x.p_negativa), f"{x.zona} · {x.area_m2_ref} m²")
    tarjetas = [
        ("p neta máx. SPRFV", *pmax),
        ("qh", _p(r.qh, signo=False), f"G = {r.g:g} · h/L = {r.h_l:.2f}"),
        ("Distancia de borde a", f"{r.a:.2f} m", "Art. 5.5"),
        ("C&R p (−) máx.", *cr),
    ]
    return {"r": r, "reporte": reporte, "tarjetas": tarjetas, "comparacion": comparacion}


# ---------------------------------------------------------------------------- cubiertas curvas


def armar_curvas(f: Formulario) -> argparse.Namespace:
    modo = f.valor("modo") if f.valor("modo") in MODOS_CURVAS else "abovedada"
    return argparse.Namespace(
        modo=modo,
        luz=f._leer_float("luz", "Luz / diámetro"),
        flecha=f._leer_float("flecha", "Flecha f"),
        altura_base=f._leer_float("altura_base", "Altura de arranque"),
        longitud=f._leer_float_opcional("longitud", "Longitud") if modo == "abovedada" else None,
        g=f._leer_float_opcional("g", "Factor de ráfaga G"),
        **f.viento("v", "exposicion", "clasificacion", "kzt", "altitud"),
        altura_abertura=f.altura_abertura(),
        categoria_riesgo=f.valor("categoria_riesgo"),
    )


def calcular_curvas(f: Formulario) -> dict:
    args = armar_curvas(f)
    r, reporte = calcular_resultados_curvas(args), generar_reporte_curvas(args)
    ps = [p for x in r.filas for p in (x.p_gcpi_pos, x.p_gcpi_neg)]
    tarjetas = [
        ("q de diseño", _p(r.q, signo=False), f"a {r.h_q:.2f} m · G = {r.g:g}"),
        ("Relación f/L", f"{r.relacion:.3f}", "f/B" if r.modo == "abovedada" else f"f/D · hD/D = {r.hd_d:.2f}"),
        ("Presión máx.", _p(max(ps), 2), "presión (empuja)"),
        ("Succión máx.", _p(min(ps), 2), "succión (tira)"),
    ]
    return {"r": r, "reporte": reporte, "tarjetas": tarjetas}


# ---------------------------------------------------------------------------- silos


def armar_silos(f: Formulario) -> argparse.Namespace:
    gcpi = f._leer_float_opcional("gcpi", "GCpi")
    return argparse.Namespace(
        diametro=f._leer_float("diametro", "Diámetro D"),
        altura=f._leer_float("altura", "Altura H"),
        theta=f._leer_float("theta", "Ángulo del techo"),
        s_d=f._leer_float_opcional("s_d", "Espaciamiento s/D"),
        caso_agrupado=f.valor("caso_agrupado") if f.valor("caso_agrupado") in CASOS_AGRUPADO else "A",
        abierto_arriba=f.marcado("abierto_arriba"),
        gcpi=0.0 if gcpi is None else gcpi,
        area=f._leer_float("area", "Área efectiva"),
        separacion_fondo=f._leer_float_opcional("separacion_fondo", "Separación C"),
        g=f._leer_float_opcional("g", "Factor de ráfaga G"),
        **f.viento("v", "exposicion", "kzt", "altitud"),
    )


def calcular_silos(f: Formulario) -> dict:
    args = armar_silos(f)
    r, reporte = calcular_resultados_silo(args), generar_reporte_silo(args)
    fuerza = next((x for x in r.filas if x.seccion == "Fuerza total"), None)
    arrastre = next((x for x in r.filas if x.seccion == "SPRFV" and x.unidad == "N"), None)

    def minimo(seccion: str) -> tuple[str, str]:
        filas = [x for x in r.filas if x.seccion == seccion and x.unidad.startswith("N/m")]
        if not filas:
            return ("—", "")
        x = min(filas, key=lambda x: x.valor)
        return (_p(x.valor), x.elemento)

    tarjetas = [
        ("F arrastre SPRFV", f"{arrastre.valor / 1000:.2f} kN" if arrastre else "—",
         (f"Fe C&R = {fuerza.valor / 1000:.1f} kN · " if fuerza else "") + f"H/D = {r.h_d:.2f}"),
        ("qh", _p(r.qh, signo=False), f"GCpi = {r.gcpi:+.2f}"),
        ("Pared p (−) máx.", *minimo("C&R paredes")),
        ("Techo p (−) máx.", *minimo("C&R cubierta")),
    ]
    return {"r": r, "reporte": reporte, "tarjetas": tarjetas}


# ---------------------------------------------------------------------------- paneles solares


def armar_paneles(f: Formulario) -> argparse.Namespace:
    modo = f.valor("modo") if f.valor("modo") in MODOS_PANELES else "techo_inclinado"
    comunes = dict(modo=modo, area=f._leer_float("area", "Área efectiva"), **f.viento("v", "exposicion", "kzt", "altitud"))
    if modo == "terreno":
        return argparse.Namespace(
            **comunes, altura=None,
            lc=f._leer_float("lc", "Lc"), wg=f._leer_float("wg", "Wg"),
            omega=f._leer_float("omega_t", "ω"), h_conjunto=f._leer_float("h_conjunto", "h"),
            s_filas=f._leer_float("s_filas", "S"), sp=f._leer_float("sp", "Sp"),
            s_l=f._leer_float("s_l", "SL"), s_t=f._leer_float("s_t", "ST"),
            numero_filas=int(f._leer_float("numero_filas", "Cantidad de filas")),
            frecuencia=f._leer_float_opcional("frecuencia", "Frecuencia n"))
    forma = f.valor("forma") if f.valor("forma") in FORMAS_TECHO else "dos_aguas"
    return argparse.Namespace(
        **comunes, altura=f._leer_float("altura", "h"), omega=f._leer_float("omega", "ω"),
        theta_techo=f._leer_float("theta_techo", "θ del techo"), altura_panel_h2=f._leer_float("h2", "h2"),
        d0=f._leer_float("d0", "d0"), d1=f._leer_float_opcional("d1", "d1"),
        d2=f._leer_float_opcional("d2", "d2"),
        cuerda=f._leer_float("cuerda", "Lp") if modo == "techo_inclinado" else 0.0,
        h1=f._leer_float_opcional("h1", "h1"), parapeto=f._leer_float("parapeto", "hpt"),
        wl=f._leer_float("wl", "WL"), ws=f._leer_float("ws", "WS"),
        cerca_del_borde=f.marcado("cerca_del_borde"), forma=forma, voladizo=f.marcado("voladizo"),
        zona_1_prima=f.marcado("zona_1_prima"))


def calcular_paneles(f: Formulario) -> dict:
    args = armar_paneles(f)
    r, reporte = calcular_resultados_paneles(args), generar_reporte_paneles(args)
    modo = MODOS_PANELES[args.modo].split(" (")[0]
    qh = ("qh", _p(r.qh, signo=False), " · ".join(f"{k} = {v:.2f}" for k, v in list(r.factores.items())[:2]))
    if r.filas:
        neg = min(r.filas, key=lambda x: x.p_negativa)
        pos = max(r.filas, key=lambda x: x.p_positiva)
        tarjetas = [("p (−) máx.", _p(neg.p_negativa), neg.zona), ("p (+) máx.", _p(pos.p_positiva), pos.zona), qh]
    elif r.filas_terreno:
        fn = max(r.filas_terreno, key=lambda x: x.fn_n)
        mc = max(r.filas_terreno, key=lambda x: x.mc_nm)
        tarjetas = [("Fn máx.", f"±{fn.fn_n / 1000:.2f} kN", fn.zona), ("Mc máx.", f"±{mc.mc_nm / 1000:.2f} kN·m", mc.zona), qh]
    else:
        tarjetas = [qh]
    tarjetas.append(("Instalación", modo, ""))
    return {"r": r, "reporte": reporte, "tarjetas": tarjetas}


# ---------------------------------------------------------------------------- otras estructuras


def armar_oe(f: Formulario) -> argparse.Namespace:
    return argparse.Namespace(
        modo=f.valor("modo") if f.valor("modo") in MODOS_OE else "equipo",
        forma=f.valor("forma") if f.valor("forma") in FORMAS_TECHO else "dos_aguas",
        altura=f._leer_float("altura", "h"), theta=f._leer_float("theta", "θ"),
        normal_cumbrera=f._leer_float("normal_cumbrera", "Dimensión paralela al viento"),
        area=f._leer_float("area", "Área efectiva"),
        zona_pared=f.valor("zona_pared"), zona_cubierta=f.valor("zona_cubierta"),
        b=f._leer_float("b", "B"), l=f._leer_float("l", "L"), af=f._leer_float("af", "Af"),
        ar=f._leer_float("ar", "Ar"), area_pared_equipo=f._leer_float("area_pared_equipo", "Área de pared"),
        altura_parapeto=f._leer_float("altura_parapeto", "Altura del parapeto"),
        hc_he=f._leer_float("hc_he", "hc/he"),
        g=f._leer_float_opcional("g", "Factor de ráfaga G"),
        **f.viento("v", "exposicion", "clasificacion", "kzt", "altitud"))


def calcular_oe(f: Formulario) -> dict:
    args = armar_oe(f)
    r, reporte = calcular_resultados_oe(args), generar_reporte_oe(args)

    def presion(x) -> tuple[str, str]:
        return (_p(x.valor), x.concepto.split(",")[0])

    sprfv = [x for x in r.filas if x.seccion == "SPRFV"]
    principal = ("—", "no aplica")
    fuerzas = [x for x in sprfv if x.unidad in ("N", "kN")]
    if fuerzas:
        x = max(fuerzas, key=lambda x: abs(x.valor) * (1000 if x.unidad == "kN" else 1))
        kn = x.valor / 1000 if x.unidad == "N" else x.valor
        principal = (f"{kn:.2f} kN", x.concepto.split(",")[0].split(" = ")[0])
    elif sprfv:
        principal = presion(max(sprfv, key=lambda x: abs(x.valor)))
    cr = [x for x in r.filas if x.seccion == "C&R" and x.unidad.startswith("N/m")]
    cr_max = presion(max(cr, key=lambda x: abs(x.valor))) if cr else ("—", "no aplica")
    tarjetas = [
        ("SPRFV", *principal),
        ("C&R |p| máx.", *cr_max),
        ("qh", _p(r.qh, signo=False), f"G = {r.g:g}"),
        ("Elemento", MODOS_OE[args.modo].split(" (")[0], ""),
    ]
    return {"r": r, "reporte": reporte, "tarjetas": tarjetas}


# ============================================================================ registro de tipologías

TIPOLOGIAS: dict[str, dict] = {
    "edificio_sprfv": {
        "titulo": "Edificio — SPRFV", "subtitulo": "Sistema principal resistente a la fuerza del viento · CIRSOC 102-25, "
        "Cap. 2 (o CIRSOC 102-2005, Cap. 5)", "spec": SPEC_SPRFV, "defectos": DEFECTOS_SPRFV, "calcular": calcular_sprfv},
    "edificio_cr": {
        "titulo": "Edificio — C&R", "subtitulo": "Componentes y revestimientos (Cap. 5): presiones de diseño por zona "
        "para el área tributaria de cada elemento.", "spec": SPEC_CR, "defectos": DEFECTOS_CR, "calcular": calcular_cr},
    "cartel": {
        "titulo": "Cartel", "subtitulo": "Carteles y paredes libres llenas: fuerza de los Casos A, B y C (Art. 4.4.1, "
        "Fig. 4.4-1).", "spec": SPEC_CARTEL, "defectos": DEFECTOS_CARTEL, "calcular": calcular_cartel},
    "cubierta_aislada": {
        "titulo": "Cubierta aislada", "subtitulo": "Edificios abiertos y marquesinas: SPRFV y C&R (Art. 2.4.3 / 5.5).",
        "spec": SPEC_CA, "defectos": DEFECTOS_CA, "calcular": calcular_ca},
    "cubiertas_curvas": {
        "titulo": "Cubiertas curvas", "subtitulo": "Bóvedas y cúpulas de planta circular: presiones de diseño por zona "
        "(Figs. 2.4-2 y 2.4-3).", "spec": SPEC_CURVAS, "defectos": DEFECTOS_CURVAS, "calcular": calcular_curvas},
    "silos": {
        "titulo": "Silos y tanques", "subtitulo": "Recipientes cilíndricos verticales: SPRFV y C&R (Art. 4.5.2 / 5.10).",
        "spec": SPEC_SILOS, "defectos": DEFECTOS_SILOS, "calcular": calcular_silos},
    "paneles_solares": {
        "titulo": "Paneles solares", "subtitulo": "Paneles sobre techo (bajo perfil o paralelos) o sobre el terreno "
        "(Arts. 4.5.3 a 4.5.5).", "spec": SPEC_PANELES, "defectos": DEFECTOS_PANELES, "calcular": calcular_paneles},
    "otras_estructuras": {
        "titulo": "Otras estructuras", "subtitulo": "Equipos sobre techo, parapetos, voladizos y aleros (Arts. 4.5.1, "
        "4.8, 2.4.4/2.4.5 y 5.6 a 5.9).", "spec": SPEC_OE, "defectos": DEFECTOS_OE, "calcular": calcular_oe},
}


def catalogos() -> str:
    """Formularios, defectos, ciudades con su V por categoría y unidades de presión."""
    ciudades = {}
    for c in ciudades_disponibles():
        ciudades[c] = {"v": {cat.name: v_por_ciudad(c, cat) for cat in CategoriaRiesgo},
                       "v2005": VELOCIDADES_CIUDADES_2005.get(c)}
    return json.dumps({
        "tipologias": [{"id": k, "titulo": t["titulo"], "subtitulo": t["subtitulo"], "secciones": t["spec"],
                        "defectos": t["defectos"]} for k, t in TIPOLOGIAS.items()],
        "ciudades": ciudades,
        "personalizado": PERSONALIZADO,
        "unidades": list(un.UNIDADES),
    }, ensure_ascii=False)


class _Ultimo:
    """Último cálculo (tipo, datos) -> resultado: el modelo 3D y los esquemas se piden después del cálculo con los
    mismos datos y así no se recalcula."""

    clave: tuple[str, str] | None = None
    res: dict | None = None


def _ejecutar(tipo: str, datos_json: str) -> tuple[Formulario, dict]:
    """Corre la tipología (deja puesta la unidad pedida); ante datos inválidos lanza la excepción del ejecutor."""
    datos = json.loads(datos_json)
    unidad = datos.pop("_unidad", "kN/m²")
    un.poner(unidad if unidad in un.UNIDADES else "kN/m²")
    f = Formulario(dict(TIPOLOGIAS[tipo]["defectos"], **datos))
    if _Ultimo.clave == (tipo, datos_json) and _Ultimo.res is not None:
        return f, _Ultimo.res
    _Ultimo.clave, _Ultimo.res = None, None
    res = TIPOLOGIAS[tipo]["calcular"](f)
    _Ultimo.clave, _Ultimo.res = (tipo, datos_json), res
    return f, res


def calcular(tipo: str, datos_json: str) -> str:
    """Calcula la tipología con los datos del formulario (diccionario de textos) y devuelve JSON con las tarjetas, la
    memoria (HTML guiado y texto), los casos del modelo 3D y de los esquemas y, si la tipología tiene la 2005, la
    comparación entre ediciones."""
    _Ultimo.clave, _Ultimo.res = None, None
    try:
        f, res = _ejecutar(tipo, datos_json)
    except (ErrorEntrada, ValueError, KeyError, ZeroDivisionError, OverflowError, TypeError) as exc:
        datos = json.loads(datos_json)
        datos.pop("_unidad", None)
        f = Formulario(dict(TIPOLOGIAS[tipo]["defectos"], **datos))
        derivados = {}
        try:  # los campos calculados se muestran aunque el resto de los datos falle
            derivados = _alturas_sprfv(f) if tipo == "edificio_sprfv" else _area_comp(f) if tipo == "edificio_cr" else {}
        except Exception:  # noqa: BLE001
            pass
        return json.dumps({"ok": False, "error": _mensaje(exc), "derivados": derivados}, ensure_ascii=False)
    citas_2025 = getattr(res["r"], "norma", "2025") == "2025"
    memoria_html = _html(res["reporte"])
    salida = {
        "ok": True,
        "tarjetas": [{"titulo": t, "valor": v, "sub": s} for t, v, s in res["tarjetas"]],
        "avisos": [str(a) for a in getattr(res["r"], "avisos", []) or []],
        "derivados": res.get("derivados", {}),
        "memoria_html": memoria_html,
        "memoria_txt": res["reporte"],
        "norma": "2025" if citas_2025 else "2005",
        "vistas": _vistas(tipo, res["r"]),
    }
    if res.get("comparacion"):
        salida["comparacion_html"] = _html(res["comparacion"])
        salida["comparacion_txt"] = res["comparacion"]
    return json.dumps(salida, ensure_ascii=False)


# ============================================================================ modelo 3D y esquemas
# Las mismas escenas (``reportes/escena_3d.py``, ``reportes/escenas_tipologias.py``) y los mismos esquemas de
# matplotlib que el escritorio. La escena se entrega como JSON y la pinta el visor del navegador; los esquemas, como
# SVG (matplotlib se carga recién cuando se pide el primero).

NAVE = "Geometría de la nave"
DIRECCIONES = {
    "Viento normal a la cumbrera": DireccionViento.NORMAL_A_CUMBRERA,
    "Viento paralelo a la cumbrera": DireccionViento.PARALELA_A_CUMBRERA,
}
OPCIONES_SPRFV = [
    {"k": "gcpi", "etiqueta": "Presión interna", "valores": ["GCpi+", "GCpi-"]},
    {"k": "techo", "etiqueta": "Cubierta", "valores": ["Succión", "Presión"]},
]


def _casos_ca(r) -> list[str]:
    if getattr(r, "norma", "2025") == "2005":
        return ["Sin modelo 3D (2005)"]
    return et.casos_cubierta_aislada(r)


def _escena_ca(r, caso: str):
    if getattr(r, "norma", "2025") == "2005":
        return et.vacia("El modelo 3D de cubierta aislada todavía está disponible solo para CIRSOC 102-25.")
    return et.escena_cubierta_aislada(r, caso)


ESCENAS: dict[str, tuple[Callable, Callable]] = {
    "edificio_cr": (et.casos_cr, et.escena_cr),
    "cartel": (et.casos_cartel, et.escena_cartel),
    "cubierta_aislada": (_casos_ca, _escena_ca),
    "cubiertas_curvas": (et.casos_curvas, et.escena_curvas),
    "silos": (et.casos_silo, et.escena_silo),
    "paneles_solares": (et.casos_paneles, et.escena_paneles),
    "otras_estructuras": (et.casos_otras, et.escena_otras),
}


def _direcciones(r) -> list[str]:
    return [n for n, d in DIRECCIONES.items() if d in r.resultados]


def _vistas(tipo: str, r) -> dict:
    """Casos que ofrecen el selector del modelo 3D y el de los esquemas (y, en la nave, las opciones comunes)."""
    if tipo == "edificio_sprfv":
        return {"casos3d": [NAVE, *_direcciones(r)], "esquemas": _direcciones(r), "opciones": OPCIONES_SPRFV}
    esquemas = {"cartel": ["Elevación y Caso C"], "cubiertas_curvas": ["Corte"]}.get(tipo, [])
    if tipo == "edificio_cr" and mapa_cr_disponible(r):
        esquemas = list(CASOS_CR)
    return {"casos3d": ESCENAS[tipo][0](r), "esquemas": esquemas, "opciones": []}


def _geo_sprfv(r):
    a = r.args
    return visual_edificio.geometria_valida(a.cumbrera, a.normal_cumbrera, a.altura, a.theta)


def _n(x: float) -> float:
    return round(float(x), 4)


def _pt(p) -> list[float]:
    return [_n(c) for c in p]


def _flecha_json(fl) -> dict:
    return {"desde": _pt(fl.desde), "hasta": _pt(fl.hasta), "color": list(fl.color),
            "normal": _pt(fl.normal_cara) if fl.normal_cara is not None else None, "grosor": fl.grosor,
            "rotulo": fl.rotulo, "grupo": fl.grupo}


def escena_a_json(esc) -> dict:
    """Escena -> diccionario para el visor web (mismos campos que pinta ``ui/widgets/visor_3d.py``)."""
    leyenda = None
    if esc.leyenda is not None:
        marcas = []
        for k in range(5):
            t = -1 + k / 2
            texto = un.fmt_valor(t * esc.leyenda.p_max_kn, 2, True)
            marcas.append("0" if float(texto) == 0 else texto)
        leyenda = {"titulo": esc.leyenda.titulo, "marcas": marcas,
                   "paleta": [[_n((t + 1) / 2), list(c)] for t, c in e3d.paleta_leyenda(17)]}
    return {
        "caras": [{"poligono": [_pt(q) for q in c.poligono], "color": list(c.color), "normal": _pt(c.normal),
                   "titulo": c.titulo, "detalle": c.detalle, "cuerpo": c.cuerpo, "capa": c.capa, "borde": c.borde}
                  for c in esc.caras],
        "flechas": [_flecha_json(fl) for fl in esc.flechas],
        "cotas": [{"a": _pt(c.a), "b": _pt(c.b), "texto": c.texto, "desplazamiento": _pt(c.desplazamiento)}
                  for c in esc.cotas],
        "lineas": [{"a": _pt(li.a), "b": _pt(li.b), "color": list(li.color), "grosor": li.grosor} for li in esc.lineas],
        "viento": _flecha_json(esc.viento) if esc.viento is not None else None,
        "leyenda": leyenda,
        "titulo": esc.titulo,
        "subtitulo": esc.subtitulo,
        "aviso": esc.aviso,
        "huella": [_pt(q) for q in esc.huella],
        "vista": list(esc.vista) if esc.vista else None,
    }


def _opciones(opciones_json: str) -> tuple[bool, bool]:
    op = json.loads(opciones_json or "{}")
    return op.get("gcpi", "GCpi+") == "GCpi+", op.get("techo", "Succión") == "Succión"


def _resultado_o_error(tipo: str, datos_json: str):
    try:
        return _ejecutar(tipo, datos_json)[1]["r"], ""
    except Exception as exc:  # noqa: BLE001 -- el visor muestra el motivo en lugar del modelo
        return None, _mensaje(exc) if isinstance(exc, ErrorEntrada | ValueError) else "Datos incompletos o inválidos."


def escena(tipo: str, datos_json: str, caso: str, opciones_json: str = "{}") -> str:
    """JSON de la escena 3D del caso pedido, con los datos del formulario (reusa el último cálculo)."""
    r, motivo = _resultado_o_error(tipo, datos_json)
    if r is None:
        esc = et.vacia(f"Sin modelo 3D: {motivo}" if motivo else "Completá datos válidos para ver el modelo 3D.")
    elif tipo == "edificio_sprfv":
        geo = _geo_sprfv(r)
        if caso == NAVE or caso not in DIRECCIONES or DIRECCIONES[caso] not in r.resultados:
            esc = e3d.escena_nave(geo)
        else:
            gcpi_pos, succion = _opciones(opciones_json)
            d = DIRECCIONES[caso]
            esc = e3d.escena_presiones(geo, r.resultados[d], d, gcpi_pos, succion)
    else:
        casos, fabrica = ESCENAS[tipo]
        esc = fabrica(r, caso if caso in casos(r) else casos(r)[0])
    return json.dumps(escena_a_json(esc), ensure_ascii=False)


def _a_svg(dibujar, ancho: float, alto: float) -> str:
    import io

    import matplotlib
    from matplotlib.figure import Figure

    matplotlib.rcParams["svg.fonttype"] = "none"  # texto como texto: más liviano y nítido en el navegador
    matplotlib.rcParams["svg.hashsalt"] = "ingrowind"  # mismo SVG para los mismos datos
    fig = Figure(figsize=(ancho, alto))
    dibujar(fig)
    salida = io.StringIO()
    fig.savefig(salida, format="svg", bbox_inches="tight", facecolor="white", metadata={"Date": None})
    return salida.getvalue()


def _dibujo_2d(tipo: str, r, caso: str) -> tuple[Callable, float, float]:
    """(dibujar(fig), ancho, alto) del esquema 2D de las tipologías que no son la nave."""
    if tipo == "edificio_cr":
        return lambda fig: dibujar_mapa_zonas_cr(fig, r, caso if caso in CASOS_CR else CASOS_CR[0]), 10, 6.5
    if tipo == "cartel":
        return lambda fig: dibujar_cartel(fig, r), 8, 6.5
    if tipo == "cubiertas_curvas":
        return lambda fig: dibujar_curvas(fig, r), 9, 5.5
    raise KeyError(f"La tipología {tipo} no tiene esquemas 2D")


def esquema(tipo: str, datos_json: str, caso: str, opciones_json: str = "{}") -> str:
    """SVG del esquema 2D pedido (zonas en planta de la nave, mapa de zonas de C&R, cartel o corte de la cubierta
    curva). Requiere matplotlib, que el navegador carga la primera vez."""
    r, _motivo = _resultado_o_error(tipo, datos_json)
    if tipo == "edificio_sprfv":
        if r is None:
            return _a_svg(lambda fig: visual_edificio.dibujar_esquema_presiones(
                fig, None, None, DireccionViento.NORMAL_A_CUMBRERA, True, True, con_3d=False), 10, 6.5)
        d = DIRECCIONES.get(caso, DireccionViento.NORMAL_A_CUMBRERA)
        gcpi_pos, succion = _opciones(opciones_json)
        return _a_svg(lambda fig: visual_edificio.dibujar_esquema_presiones(
            fig, _geo_sprfv(r), r.resultados.get(d), d, gcpi_pos, succion, con_3d=False,
            rumbo_cumbrera=getattr(r.args, "rumbo_cumbrera", None)), 10, 6.5)
    return _a_svg(*_dibujo_2d(tipo, r, caso))


# ============================================================================ memoria en PDF y Word
# La misma memoria del escritorio (``reportes/memoria_comun.py`` y el motor común). Las vistas 3D las pinta el visor del
# navegador y llegan como PNG; los esquemas 2D los dibuja matplotlib acá.

PASO_DE_FIGURA: dict[str, Callable[[str], str]] = {
    "edificio_cr": lambda caso: "Presiones de diseño",
    "cartel": lambda caso: "Caso C" if caso.endswith("C") else "Casos A y B",
    "cubierta_aislada": lambda caso: "viento PARALELO" if caso.startswith("Paralelo") else "viento NORMAL",
    "cubiertas_curvas": lambda caso: "Presiones de diseño",
    "silos": lambda caso: "C&R paredes",
    "paneles_solares": lambda caso: "Presiones",
    "otras_estructuras": lambda caso: "SPRFV",
}
"""Paso de la memoria donde va cada vista (`paso_de_figura` de cada página del escritorio)."""


def _datos_visibles(tipo: str, f: Formulario) -> list[tuple[str, str]]:
    """(etiqueta, valor) de los campos que se ven en el formulario, para la carátula."""
    h = a_numero(f.valor("altura"))

    def visible(x: dict) -> bool:  # como `seccionVisible` y `cumple` de shared/web/tipologias.tsx
        lim = x.get("si_altura") or {}
        return (all(f.valor(k) in valores for k, valores in (x.get("si") or {}).items())
                and ("max" not in lim or h is None or h <= lim["max"]) and ("min" not in lim or (h is not None and h > lim["min"])))

    datos = []
    for campo in (c for s in TIPOLOGIAS[tipo]["spec"] if visible(s) for c in s["campos"] if "k" in c and visible(c)):
        valor = f.valor(campo["k"]).strip()
        if campo["tipo"] == "check":
            valor = "sí" if f.marcado(campo["k"]) else ""
        elif campo["tipo"] == "combo":
            valor = dict(campo["opciones"]).get(valor, valor)
        if valor and not valor.startswith("("):
            datos.append((campo["etiqueta"], valor))
    return datos


def _imagenes_memoria(tipo: str, r, vistas_3d: dict, opciones_json: str) -> tuple[list, list[str]]:
    """Figuras (leyenda, imagen) y el paso de la memoria donde va cada una."""
    if tipo == "edificio_sprfv":
        if getattr(r, "norma", "2025") == "2005" or not r.resultados:
            return [], []
        from reportes.memoria_pdf import imagenes_sprfv
        # Pide las escenas en este orden: la nave y las presiones de cada dirección.
        orden = iter([NAVE, *DIRECCIONES])
        return imagenes_sprfv(r.args, r, *_opciones(opciones_json), lambda _escena: vistas_3d.get(next(orden)))
    from ingro_brand.memoria import figura_a_array
    from matplotlib.figure import Figure
    vistas, paso = _vistas(tipo, r), PASO_DE_FIGURA[tipo]
    imagenes, destinos = [], []
    for caso in vistas["esquemas"]:
        dibujar, ancho, alto = _dibujo_2d(tipo, r, caso)
        fig = Figure(figsize=(ancho, alto))
        dibujar(fig)
        imagenes.append((caso, figura_a_array(fig, dpi=150)))
        destinos.append(paso(""))
    for caso in vistas["casos3d"]:
        if caso in vistas_3d:
            imagenes.append((caso if caso != "—" else "", vistas_3d[caso]))
            destinos.append(paso(caso))
    return imagenes, destinos


def exportar(formato: str, pedido_json: str) -> str:
    """La memoria en PDF o Word. Pedido: {tipo, datos, ident, opciones, vistas: {caso 3D: PNG en base64}}."""
    from html import unescape

    from ingro_brand.memoria import web
    from reportes import memoria_comun
    p = json.loads(pedido_json)
    tipo = p["tipo"]

    def armar():
        try:
            f, res = _ejecutar(tipo, json.dumps(p["datos"]))
        except ErrorEntrada as exc:
            raise ValueError(_mensaje(exc)) from exc
        vistas_3d = {caso: web.imagen(png) for caso, png in (p.get("vistas") or {}).items()}
        imagenes, destinos = _imagenes_memoria(tipo, res["r"], vistas_3d, json.dumps(p.get("opciones") or {}))
        return memoria_comun.memoria_de_texto(
            TIPOLOGIAS[tipo]["titulo"], res["reporte"],
            _datos_visibles(tipo, Formulario({**f.datos, **res.get("derivados", {})})),
            [(unescape(t), unescape(v)) for t, v, _ in res["tarjetas"]], web.proyecto(p.get("ident")), imagenes, destinos,
            "Vistas esquemáticas: flechas normales a cada cara, de largo proporcional a |p| (la presión llega a la cara, "
            f"la succión sale de ella). Valores en {un.actual()} salvo indicación.")

    return web.exportar(armar, formato)
