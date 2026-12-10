#!/usr/bin/env python3
"""Runner de línea de comandos para el SPRFV de Edificio (Bloques
1a-1f, CIRSOC 102-25).

Este script NO es parte del núcleo de cálculo (que se mantiene Python
puro, sin UI, ver ESTADO_PROYECTO.md secc. 7) -- es un ejemplo de uso
para probar el pipeline con datos reales desde la terminal, sin tener
que escribir un script nuevo cada vez ni leer los tests.

Se ejecuta como módulo, desde la raíz del proyecto (para que
``import viento102`` resuelva) -- no como script suelto.

Uso rápido (con valores por defecto de ejemplo):

    python -m gui.ejecutar_edificio_sprfv

Uso con datos propios:

    python -m gui.ejecutar_edificio_sprfv \\
        --cumbrera 40 --normal-cumbrera 20 --altura 8 --theta 15 \\
        --v 45 --exposicion C --clasificacion cerrado

Ver todas las opciones con:

    python -m gui.ejecutar_edificio_sprfv --help

Limitaciones (heredadas del núcleo, ver ESTADO_PROYECTO.md secc. 8):
- Sin estratificación de la pared a barlovento por altura (usa una
  única qz en z=h).
- Kzt se asume 1,0 salvo que se indique --kzt explícitamente (este
  script no deriva Kzt de una geometría de colina/escarpa -- usar
  ``topografia.calcular_kzt`` directamente para ese caso).
- G se asume 0,85 (edificio rígido, Art. 1.9.1) salvo que se indique
  --g explícitamente -- no se verifica acá si el edificio califica
  como rígido (frecuencia natural >= 1 Hz).
- La carga mínima (Art. 2.1.5) se calcula por dirección (áreas proyectadas
  de paredes y cubierta) y se compara con la fuerza horizontal de paredes;
  la de cubierta no se integra (``calcular_carga_minima``).
"""

from __future__ import annotations

import argparse
import math
import sys
import warnings
from dataclasses import dataclass, field

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except AttributeError:
    pass  # stdout/stderr sin reconfigure() (p. ej. redirigido a un objeto que no lo soporta)

from viento102.edificio_sprfv.constantes_terreno import obtener_constantes_exposicion
from viento102.edificio_sprfv.carga_minima import (
    PRESION_MINIMA_EDIFICIO_ABIERTO_KN_M2,
    PRESION_MINIMA_CUBIERTA_KN_M2,
    PRESION_MINIMA_PARED_KN_M2,
)
from viento102.edificio_sprfv.direccionalidad import obtener_kd_edificio
from viento102.edificio_sprfv.altitud import calcular_ke
from viento102.edificio_sprfv.ensamblado import ZonaPresion, ensamblar_edificio
from viento102.edificio_sprfv.factor_rafaga import (
    DatosDinamicos,
    SistemaEstructuralAproximado,
    altura_equivalente,
    calcular_g_rigido,
    calcular_g_rigido_completo,
    calcular_gf_flexible,
    estimar_frecuencia_natural_aproximada,
    intensidad_turbulencia,
    longitud_escala_turbulencia,
    respuesta_base,
)
from viento102.edificio_sprfv.presion_dinamica import aviso_altura_gradiente, calcular_kz, calcular_qz
from viento102.edificio_sprfv.tipos import (
    CategoriaExposicion,
    ClasificacionCerramiento,
    DireccionViento,
    CategoriaRiesgo,
    PlantaEdificio,
    geometria_para_direccion,
)
from viento102.edificio_sprfv.velocidad_basica import validar_velocidad_basica
from viento102.orientacion import eje_viento

KZT_MAXIMO = 5.0
ALTITUD_MIN, ALTITUD_MAX = -500.0, 6000.0
G_FORZADO_MAX = 3.0

_NOMBRES_CLASIFICACION = {
    "abierto": ClasificacionCerramiento.ABIERTO,
    "parcialmente_abierto": ClasificacionCerramiento.PARCIALMENTE_ABIERTO,
    "parcialmente_cerrado": ClasificacionCerramiento.PARCIALMENTE_CERRADO,
    "cerrado": ClasificacionCerramiento.CERRADO,
}

_NOMBRES_DIRECCION = {
    DireccionViento.NORMAL_A_CUMBRERA: "Viento NORMAL a la cumbrera",
    DireccionViento.PARALELA_A_CUMBRERA: "Viento PARALELO a la cumbrera",
}


def _parsear_argumentos() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Calcula las presiones de viento de diseño del SPRFV de un edificio (CIRSOC 102-25, Bloques 1a-1f).",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--cumbrera", type=float, default=40.0, help="Dimensión de planta paralela a la cumbrera, en m.")
    parser.add_argument(
        "--normal-cumbrera", type=float, default=20.0, dest="normal_cumbrera", help="Dimensión de planta normal a la cumbrera, en m."
    )
    parser.add_argument("--altura", type=float, default=8.0, help="Altura media de cubierta h, en m.")
    parser.add_argument("--theta", type=float, default=15.0, help="Ángulo de la cubierta desde la horizontal, en grados.")
    parser.add_argument("--v", type=float, default=45.0, help="Velocidad básica del viento V, en m/s.")
    parser.add_argument(
        "--exposicion", choices=["B", "C", "D"], default="C", help="Categoría de exposición del terreno (Art. 1.7.3)."
    )
    parser.add_argument(
        "--clasificacion",
        choices=sorted(_NOMBRES_CLASIFICACION),
        default="cerrado",
        help="Clasificación de cerramiento del edificio (Tabla 1.11-1).",
    )
    parser.add_argument("--kzt", type=float, default=1.0, help="Factor topográfico Kzt (Art. 1.8). 1,0 = sin efectos topográficos.")
    parser.add_argument("--kzt-paralela", type=float, default=None, dest="kzt_paralela",
                        help="Kzt a la altura h para viento PARALELO a la cumbrera (vacío = igual a --kzt, que rige para "
                        "el viento normal).")
    parser.add_argument("--kzt-abertura", type=float, default=None, dest="kzt_abertura",
                        help="Kzt a la altura de la abertura (K3 decrece con z; vacío = igual al de h), viento normal.")
    parser.add_argument("--kzt-abertura-paralela", type=float, default=None, dest="kzt_abertura_paralela",
                        help="Kzt a la altura de la abertura para viento paralelo (vacío = el de h para ese viento).")
    parser.add_argument("--altitud", type=float, default=0.0, help="Altitud del terreno sobre el nivel del mar, en m (Art. 1.12).")
    parser.add_argument(
        "--altura-abertura",
        type=float,
        default=None,
        dest="altura_abertura",
        help="Altura de la abertura más alta que pueda afectar la presión interna, en m "
        "(obligatorio si --clasificacion es parcialmente_abierto o parcialmente_cerrado).",
    )
    parser.add_argument(
        "--g",
        type=float,
        default=None,
        help="Factor de ráfaga G, si se quiere forzar un valor (por defecto: 0,85, edificio rígido, Art. 1.9.1).",
    )
    parser.add_argument(
        "--metodo-g",
        choices=sorted(METODOS_G),
        default="fijo_085",
        dest="metodo_g",
        help="Cómo obtener G si no se fuerza con --g: fijo_085 (Art. 1.9.1), rigido_calculado (Ec. 1.9-6) "
        "o flexible (Gf, Ec. 1.9-10, requiere --n1 o --sistema-n1, y --beta).",
    )
    parser.add_argument("--n1", type=float, default=None, help="Frecuencia natural fundamental n1, en Hz (Art. 1.9.2).")
    parser.add_argument(
        "--sistema-n1",
        choices=sorted(SISTEMAS_N1),
        default=None,
        dest="sistema_n1",
        help="Si no se da --n1: estimarla con la frecuencia aproximada na del Art. 1.9.3 (Ecs. 1.9-2 a 1.9-4).",
    )
    parser.add_argument("--beta", type=float, default=0.01, help="Relación de amortiguamiento β (0,01 = 1 %%).")
    return parser.parse_args()


METODOS_G = {
    "fijo_085": "G = 0,85 (edificio rígido, Art. 1.9.1)",
    "rigido_calculado": "G calculado, edificio rígido (Art. 1.9.4, Ec. 1.9-6)",
    "flexible": "Gf, edificio flexible (Art. 1.9.5, Ec. 1.9-10)",
}
SISTEMAS_N1 = {
    "portico_acero": SistemaEstructuralAproximado.PORTICO_ACERO_MOMENTO,
    "portico_hormigon": SistemaEstructuralAproximado.PORTICO_HORMIGON_MOMENTO,
    "otros": SistemaEstructuralAproximado.OTROS_SISTEMAS_RESISTENTES,
}
_ECUACION_N1 = {
    "portico_acero": "Ec. 1.9-2, na = 8,58 / h^0,8 (pórticos de acero resistentes a momento)",
    "portico_hormigon": "Ec. 1.9-3, na = 14,93 / h^0,9 (pórticos de hormigón resistentes a momento)",
    "otros": "Ec. 1.9-4, na = 22,86 / h (otros sistemas resistentes)",
}


class ErrorEntrada(ValueError):
    """Error de datos de entrada, con una sugerencia opcional para el
    usuario (mostrada tanto en la CLI como en la GUI)."""

    def __init__(self, mensaje: str, sugerencia: str | None = None):
        super().__init__(mensaje)
        self.sugerencia = sugerencia


def avisos_rigidez(h: float, menor_dimension: float) -> list[str]:
    """G = 0,85 vale solo para edificios rígidos (n1 >= 1 Hz, Art. 1.9.1). Sin datos dinámicos no se
    puede decidir; se avisa en los casos donde es probable que el edificio sea flexible (criterio
    orientativo, no del reglamento)."""
    if h > 60.0 or h > 4.0 * menor_dimension:
        return [
            f"G = 0,85 supone edificio rígido (n1 ≥ 1 Hz, Art. 1.9.1); con h = {h:.1f} m y menor dimensión "
            f"{menor_dimension:.1f} m el edificio podría ser flexible. Verificar n1 y calcular G con Art. 1.9.2."
        ]
    return []


def validar_datos_viento(args: argparse.Namespace) -> list[str]:
    """Valida V y Kzt, comunes a todas las tipologías. Levanta ``ErrorEntrada`` si no tienen sentido
    físico (V <= 0; Kzt < 1, imposible con Kzt = (1 + K1·K2·K3)² de la Ec. 1.8-1) y devuelve como avisos
    las advertencias no bloqueantes de ``validar_velocidad_basica`` (V fuera del rango habitual del mapa,
    típicamente km/h cargados como m/s)."""

    for nombre, etiqueta in (("v", "V"), ("kzt", "Kzt"), ("altitud", "La altitud"), ("g", "G"), ("altura_abertura", "La altura de la abertura"),
                             ("rumbo_cumbrera", "El rumbo de la cumbrera"),
                             ("kzt_paralela", "Kzt (viento paralelo)"), ("kzt_abertura", "Kzt a la altura de la abertura"),
                             ("kzt_abertura_paralela", "Kzt a la abertura (viento paralelo)")):
        valor = getattr(args, nombre, None)
        if valor is not None and not math.isfinite(valor):
            raise ErrorEntrada(f"{etiqueta} no es un número finito ({valor}).", "Revisá que el campo tenga un número válido.")
    for nombre, etiqueta in (("kzt", "Kzt"), ("kzt_paralela", "Kzt (viento paralelo)"),
                             ("kzt_abertura", "Kzt a la altura de la abertura"),
                             ("kzt_abertura_paralela", "Kzt a la abertura (viento paralelo)")):
        valor = getattr(args, nombre, None)
        if valor is None:
            continue
        if valor < 1.0:
            raise ErrorEntrada(
                f"{etiqueta} = {valor:g} es menor que 1: la Ec. 1.8-1, Kzt = (1 + K1·K2·K3)², no puede dar menos de 1.",
                "Sin efectos topográficos corresponde Kzt = 1,0 (Art. 1.8.2).",
            )
        if valor > KZT_MAXIMO:
            raise ErrorEntrada(
                f"{etiqueta} = {valor:g} supera {KZT_MAXIMO:g}: no es un valor físicamente razonable (Ec. 1.8-1).",
                "Verificá K1, K2 y K3 (Art. 1.8); Kzt suele estar entre 1,0 y 2,5.",
            )
    altitud = getattr(args, "altitud", None)
    if altitud is not None and not (ALTITUD_MIN <= altitud <= ALTITUD_MAX):
        raise ErrorEntrada(
            f"Altitud = {altitud:g} m fuera del rango admitido [{ALTITUD_MIN:g}, {ALTITUD_MAX:g}] m (Art. 1.12).",
            "La altitud es sobre el nivel del mar, en metros.",
        )
    g_forzado = getattr(args, "g", None)
    if g_forzado is not None and not (0.0 < g_forzado <= G_FORZADO_MAX):
        raise ErrorEntrada(
            f"G = {g_forzado:g} fuera del rango admitido (0, {G_FORZADO_MAX:g}].",
            "El factor de ráfaga del Art. 1.9 es del orden de 0,8 a 1,2.",
        )
    nombre_riesgo = getattr(args, "categoria_riesgo", None) or "II"
    try:
        categoria = CategoriaRiesgo[nombre_riesgo]
    except KeyError as exc:
        raise ErrorEntrada(
            f"Categoría de riesgo inválida: {nombre_riesgo!r}.", "Debe ser I, II, III o IV (Tabla 1.14-1)."
        ) from exc
    h_abertura = getattr(args, "altura_abertura", None)
    h_edificio = getattr(args, "altura", None)
    avisos_extra: list[str] = []
    if h_abertura is not None and h_edificio is not None and h_abertura > h_edificio:
        avisos_extra.append(
            f"La altura de la abertura ({h_abertura:g} m) es mayor que la altura media de cubierta h "
            f"({h_edificio:g} m): verificar el dato (Art. 2.4.1, qz a la altura de la abertura más alta)."
        )
    with warnings.catch_warnings(record=True) as capturadas:
        warnings.simplefilter("always")
        try:
            validar_velocidad_basica(args.v, categoria)
        except ValueError as exc:
            raise ErrorEntrada(str(exc)) from exc
    return avisos_extra + [str(w.message) for w in capturadas]


def resolver_g(args: argparse.Namespace, planta: PlantaEdificio, exposicion: CategoriaExposicion) -> tuple[float, list[str], list[str]]:
    """Factor de ráfaga según ``args.metodo_g`` (o el forzado con ``args.g``). Devuelve (G, líneas de la
    memoria, avisos).

    G y Gf dependen de B y L (Ecs. 1.9-8 y 1.9-15), que se intercambian entre las dos direcciones del
    SPRFV (Art. 2.4.6). El ensamblado usa un único G para ambas, así que se adopta la ENVOLVENTE (el mayor
    de los dos) y la memoria muestra los dos. Opciones incorporadas tras contrastar con la calculadora web
    «CIRSOC Viento» (ver estado/13-contraste-cirsoc-viento-web.md); las funciones del núcleo ya estaban
    verificadas contra la Tabla C 1.9-1 (test_bloque_1c.py).
    """

    if args.g is not None:
        return args.g, ["      Forzado manualmente por el usuario (no calculado por Art. 1.9).", f"      G = {args.g:.3f}"], []
    metodo = getattr(args, "metodo_g", None) or "fijo_085"
    if metodo not in METODOS_G:
        raise ErrorEntrada(f"Método de factor de ráfaga inválido: {metodo!r}")
    if metodo == "fijo_085":
        g = calcular_g_rigido()
        return g, [
            "      Fuente: Art. 1.9.1 (edificio rígido, valor fijo — no se verificó acá si",
            "      el edificio califica como rígido, frecuencia natural ≥ 1 Hz).",
            f"      G = {g:.3f}",
        ], avisos_rigidez(args.altura, min(args.cumbrera, args.normal_cumbrera))

    lineas: list[str] = []
    avisos: list[str] = []
    datos = None
    if metodo == "flexible":
        beta = getattr(args, "beta", None)
        if beta is None or not (0 < beta < 1):
            raise ErrorEntrada("Gf necesita la relación de amortiguamiento β entre 0 y 1 (p. ej. 0,01 = 1 %).",
                               "Comentario C 1.9: orientativo 1 % acero, 1,5–2 % hormigón (nivel de servicio).")
        n1 = getattr(args, "n1", None)
        sistema = getattr(args, "sistema_n1", None)
        if n1 is None:
            if sistema is None:
                raise ErrorEntrada("Gf necesita la frecuencia natural n1, o el sistema resistente para estimarla "
                                   "con la frecuencia aproximada (Art. 1.9.3).")
            try:
                n1 = min(
                    estimar_frecuencia_natural_aproximada(SISTEMAS_N1[sistema], geometria_para_direccion(planta, d))
                    for d in DireccionViento
                )
            except ValueError as exc:
                raise ErrorEntrada(str(exc)) from exc
            lineas.append(f"      n1 estimada con la frecuencia aproximada, {_ECUACION_N1[sistema]}:")
            lineas.append(f"      na = {n1:.3f} Hz  (límite inferior; Art. 1.9.2.1: h < 90 m y h < 4·Lef)")
            if n1 < 1.0:
                avisos.append(
                    f"na = {n1:.3f} Hz < 1 Hz: la frecuencia aproximada no demuestra rigidez ni confirma "
                    "flexibilidad; conviene verificar n1 con un análisis estructural."
                )
        elif n1 <= 0:
            raise ErrorEntrada("La frecuencia natural n1 debe ser positiva.")
        else:
            lineas.append(f"      n1 = {n1:.3f} Hz (dato del usuario)")
        if n1 >= 1.0:
            avisos.append(f"n1 = {n1:.3f} Hz ≥ 1 Hz: el edificio es rígido; Gf es admisible (C 1.9) pero no obligatorio.")
        datos = DatosDinamicos(frecuencia_natural=n1, relacion_amortiguamiento=beta)
        lineas.append(f"      β = {beta:.4f} ({beta * 100:.2f} %)")

    valores = {}
    for direccion in DireccionViento:
        geo = geometria_para_direccion(planta, direccion)
        z_barra = altura_equivalente(geo, exposicion)
        iz = intensidad_turbulencia(z_barra, exposicion)
        lz = longitud_escala_turbulencia(z_barra, exposicion)
        q = respuesta_base(geo, lz)
        if datos is None:
            valor = calcular_g_rigido_completo(geo, args.v, exposicion)
        else:
            valor = calcular_gf_flexible(geo, args.v, exposicion, datos)
        valores[direccion] = valor
        lineas.append(
            f"      {_NOMBRES_DIRECCION[direccion]}: B = {geo.B:.2f} m, L = {geo.L:.2f} m, z̄ = {z_barra:.2f} m, "
            f"Iz̄ = {iz:.4f}, Lz̄ = {lz:.1f} m, Q = {q:.4f} → {'G' if datos is None else 'Gf'} = {valor:.3f}"
        )
    g = max(valores.values())
    if datos is None:
        lineas.insert(0, "      Fuente: Art. 1.9.4, Ec. 1.9-6: G = 0,925·(1 + 1,7·gQ·Iz̄·Q)/(1 + 1,7·gv·Iz̄), gQ = gv = 3,4.")
        avisos += avisos_rigidez(args.altura, min(args.cumbrera, args.normal_cumbrera))
    else:
        lineas.insert(0, "      Fuente: Art. 1.9.5, Ec. 1.9-10: Gf = 0,925·(1 + 1,7·Iz̄·√(gQ²Q² + gR²R²))/(1 + 1,7·gv·Iz̄).")
    lineas.append(f"      Se adopta la envolvente de ambas direcciones: {'G' if datos is None else 'Gf'} = {g:.3f}")
    return g, lineas, avisos


@dataclass
class ResultadoCalculo:
    """Resultado completo del pipeline, antes de convertirlo a texto.

    Se separó de ``generar_reporte`` para que la GUI pueda reusar los
    mismos ``ZonaPresion`` (con su Cp/q/qi/GCpi/p_neta ya resueltos)
    para dibujar el esquema de presiones, sin tener que releer el
    reporte de texto ni duplicar el pipeline."""

    args: argparse.Namespace
    planta: PlantaEdificio
    exposicion: CategoriaExposicion
    clasificacion: ClasificacionCerramiento
    kd: float
    ke: float
    kh: float
    qh: float
    g: float
    qz_abertura: float | None
    resultados: dict[DireccionViento, list[ZonaPresion]]
    avisos: list[str] = field(default_factory=list)
    detalle_g: list[str] = field(default_factory=list)
    # Kzt, qh y qz de la abertura por dirección (iguales en ambas salvo que se hayan dado Kzt distintos).
    kzt_por_direccion: dict[DireccionViento, float] = field(default_factory=dict)
    qh_por_direccion: dict[DireccionViento, float] = field(default_factory=dict)
    qz_abertura_por_direccion: dict[DireccionViento, float | None] = field(default_factory=dict)
    # Edición del reglamento con la que se calculó. En «2005» ``ke`` no aplica (vale 1) y rige ``importancia`` (Tabla 1).
    norma: str = "2025"
    importancia: float | None = None

    @property
    def kzt_variable(self) -> bool:
        """True si el Kzt a la altura h difiere entre direcciones o el de la abertura difiere del de h."""
        return len(set(self.kzt_por_direccion.values())) > 1 or any(
            getattr(self.args, n, None) is not None for n in ("kzt_abertura", "kzt_abertura_paralela"))


def kzt_por_direccion(args: argparse.Namespace) -> dict[DireccionViento, float]:
    """Kzt a la altura h por dirección: ``kzt`` rige el viento normal a la cumbrera y, salvo que se dé
    ``kzt_paralela``, también el paralelo."""
    paralela = getattr(args, "kzt_paralela", None)
    return {DireccionViento.NORMAL_A_CUMBRERA: args.kzt,
            DireccionViento.PARALELA_A_CUMBRERA: args.kzt if paralela is None else paralela}


def kzt_abertura_por_direccion(args: argparse.Namespace) -> dict[DireccionViento, float]:
    """Kzt a la altura de la abertura por dirección (K3 decrece con z, Fig. 1.8-1): si no se da, vale el de h de esa
    dirección (sin variación con la altura)."""
    base = kzt_por_direccion(args)
    normal = getattr(args, "kzt_abertura", None)
    paralela = getattr(args, "kzt_abertura_paralela", None)
    return {DireccionViento.NORMAL_A_CUMBRERA: base[DireccionViento.NORMAL_A_CUMBRERA] if normal is None else normal,
            DireccionViento.PARALELA_A_CUMBRERA:
                base[DireccionViento.PARALELA_A_CUMBRERA] if paralela is None else paralela}


def calcular_resultados(args: argparse.Namespace) -> ResultadoCalculo:
    """Corre el pipeline completo (Bloques 1a-1f) y devuelve todos los
    resultados intermedios y finales, sin formatearlos. Ante datos
    inválidos levanta ``ErrorEntrada`` con el mensaje y, si
    corresponde, una sugerencia para el usuario."""

    try:
        planta = PlantaEdificio(
            dimension_cumbrera=args.cumbrera,
            dimension_normal_cumbrera=args.normal_cumbrera,
            h=args.altura,
            theta=args.theta,
        )
    except ValueError as exc:
        raise ErrorEntrada(f"Error en la geometría de planta: {exc}") from exc

    try:
        exposicion = CategoriaExposicion(args.exposicion)
    except ValueError as exc:
        raise ErrorEntrada(f"Categoría de exposición inválida: {args.exposicion!r}") from exc

    try:
        clasificacion = _NOMBRES_CLASIFICACION[args.clasificacion]
    except KeyError as exc:
        raise ErrorEntrada(f"Clasificación de cerramiento inválida: {args.clasificacion!r}") from exc

    avisos = validar_datos_viento(args)
    kd = obtener_kd_edificio()
    ke = calcular_ke(args.altitud)
    g, detalle_g, avisos_g = resolver_g(args, planta, exposicion)
    avisos += avisos_g
    aviso_zg = aviso_altura_gradiente(args.altura, exposicion)
    if aviso_zg:
        avisos.append(aviso_zg)

    # De acá en más, cualquier ValueError (incluido el que levanta
    # calcular_kz/calcular_qz si z queda fuera de [0, 1000] m, Art.
    # 1.13.1) se envuelve en ErrorEntrada -- antes se escapaba crudo
    # y rompía tanto la CLI como el redibujado en vivo de la GUI.
    try:
        kh = calcular_kz(args.altura, exposicion)

        kzt_dir = kzt_por_direccion(args)
        qz_abertura_dir: dict[DireccionViento, float | None] = {d: None for d in DireccionViento}
        if args.altura_abertura is not None:
            kzt_ab = kzt_abertura_por_direccion(args)
            qz_abertura_dir = {d: calcular_qz(args.altura_abertura, args.v, kzt_ab[d], kd, ke, exposicion)
                               for d in DireccionViento}
        qz_abertura = qz_abertura_dir[DireccionViento.NORMAL_A_CUMBRERA]

        resultados = ensamblar_edificio(
            planta, args.v, kzt_dir, kd, ke, exposicion, clasificacion, g, qz_abertura=qz_abertura_dir
        )

        qh_dir = {d: calcular_qz(args.altura, args.v, kzt_dir[d], kd, ke, exposicion) for d in DireccionViento}
        qh = qh_dir[DireccionViento.NORMAL_A_CUMBRERA]
    except ValueError as exc:
        sugerencia = None
        if "qz_abertura" in str(exc) or clasificacion in (
            ClasificacionCerramiento.PARCIALMENTE_ABIERTO,
            ClasificacionCerramiento.PARCIALMENTE_CERRADO,
        ):
            sugerencia = (
                "Sugerencia: indicá la altura de la abertura más alta que pueda "
                "afectar la presión interna (Art. 2.4.1)."
            )
        raise ErrorEntrada(f"Error: {exc}", sugerencia) from exc

    return ResultadoCalculo(
        args=args,
        planta=planta,
        exposicion=exposicion,
        clasificacion=clasificacion,
        kd=kd,
        ke=ke,
        kh=kh,
        qh=qh,
        g=g,
        qz_abertura=qz_abertura,
        resultados=resultados,
        avisos=avisos,
        detalle_g=detalle_g,
        kzt_por_direccion=kzt_dir,
        qh_por_direccion=qh_dir,
        qz_abertura_por_direccion=qz_abertura_dir,
    )


@dataclass(frozen=True)
class CargaMinimaDireccion:
    """Carga de viento mínima del Art. 2.1.5 para una dirección, con las áreas proyectadas sobre el plano
    vertical normal al viento (paredes hasta el alero; cubierta entre el alero y la cumbrera)."""

    direccion: DireccionViento
    area_pared: float
    area_cubierta: float
    minimo_pared_kn: float
    minimo_cubierta_kn: float
    fuerza_paredes_kn: float | None
    gobierna_pared: bool | None


def calcular_carga_minima(r: ResultadoCalculo) -> list[CargaMinimaDireccion]:
    """Valores mínimos del Art. 2.1.5 (0,75 kN/m² en paredes y 0,40 kN/m² en cubierta, proyectados) por dirección,
    y la fuerza horizontal de paredes que da el cálculo (sin presión interna, que se anula entre barlovento y
    sotavento): (qz·G·Cp_barlovento + qh·G·|Cp_sotavento|)·área de pared. La fuerza horizontal de la cubierta no se
    integra (depende de la forma y de las zonas), así que ese mínimo se informa sin compararlo. Para edificio
    ABIERTO el mínimo es 0,75 kN/m² sobre el área frontal total (Af), no hay comparación automática."""

    planta = r.planta
    h_alero = planta.h
    elevacion = 0.0
    if planta.theta > 10.0:
        elevacion = planta.dimension_normal_cumbrera / 2.0 * math.tan(math.radians(planta.theta))
        h_alero = max(planta.h - elevacion / 2.0, 0.0)
    salida: list[CargaMinimaDireccion] = []
    for direccion in DireccionViento:
        normal = direccion == DireccionViento.NORMAL_A_CUMBRERA
        ancho = planta.dimension_cumbrera if normal else planta.dimension_normal_cumbrera
        a_pared = ancho * h_alero
        a_cub = ancho * elevacion * (1.0 if normal else 0.5)
        if r.clasificacion == ClasificacionCerramiento.ABIERTO:
            a_pared, minimo_pared, minimo_cub = a_pared + a_cub, PRESION_MINIMA_EDIFICIO_ABIERTO_KN_M2 * (a_pared + a_cub), 0.0
            a_cub = 0.0
            fuerza, gobierna = None, None
        else:
            minimo_pared = PRESION_MINIMA_PARED_KN_M2 * a_pared
            minimo_cub = PRESION_MINIMA_CUBIERTA_KN_M2 * a_cub
            zonas = r.resultados[direccion]
            bar = next(z for z in zonas if z.nombre.startswith("Pared a barlovento"))
            sot = next(z for z in zonas if z.nombre.startswith("Pared a sotavento"))
            # p externo = q·G·Cp = p_neta + qi·GCpi
            p_bar = bar.p_neta + bar.qi_utilizado * bar.gcpi_utilizado
            p_sot = sot.p_neta + sot.qi_utilizado * sot.gcpi_utilizado
            fuerza = (p_bar - p_sot) * a_pared / 1000.0
            gobierna = fuerza < minimo_pared
        salida.append(CargaMinimaDireccion(direccion, a_pared, a_cub, minimo_pared, minimo_cub, fuerza, gobierna))
    return salida


_ANCHO = 82


def _titulo(texto: str, relleno: str = "═") -> list[str]:
    return [relleno * _ANCHO, texto, relleno * _ANCHO]


def _subtitulo(texto: str) -> list[str]:
    return ["", texto, "─" * _ANCHO]


def _texto_kzt(r: ResultadoCalculo) -> str:
    if not r.kzt_variable:
        return f"{r.args.kzt:.3f}"
    normal, paralela = (r.kzt_por_direccion[d] for d in DireccionViento)
    texto = f"{normal:.3f} (viento normal a la cumbrera) / {paralela:.3f} (paralelo), a la altura h"
    ab = kzt_abertura_por_direccion(r.args)
    if r.args.altura_abertura is not None and any(
            getattr(r.args, n, None) is not None for n in ("kzt_abertura", "kzt_abertura_paralela")):
        texto += (f"; a la abertura (z = {r.args.altura_abertura:g} m): "
                  f"{ab[DireccionViento.NORMAL_A_CUMBRERA]:.3f} / {ab[DireccionViento.PARALELA_A_CUMBRERA]:.3f}")
    return texto


def _seccion_coeficientes_generales(r: ResultadoCalculo) -> list[str]:
    """Sección 2 de la memoria: Kd, Ke, Kh, qh y G, paso a paso con
    sustitución numérica y cita del artículo/tabla de origen. No
    cambia por zona ni por dirección: h y la exposición son los mismos
    en ambas direcciones (Art. 1.3 -- solo B/L se intercambian entre
    direcciones), y ninguno de estos coeficientes depende de B/L."""

    constantes = obtener_constantes_exposicion(r.exposicion)
    args = r.args

    lineas = _subtitulo("2. COEFICIENTES GENERALES (Cap. 1)")
    lineas += [
        "",
        "  2.1 Kd — Factor de direccionalidad del viento",
        "      Fuente: Art. 1.6, Tabla 1.6-1 (edificios, Procedimiento Direccional).",
        f"      Kd = {r.kd:.3f}",
        "",
        "  2.2 Ke — Factor de elevación según la altitud del terreno",
        "      Fuente: Art. 1.12.",
        f"      Ke = Ke(altitud = {args.altitud:.0f} m) = {r.ke:.4f}",
        "",
        "  2.3 Kh — Coeficiente de exposición a z = h",
        "      Fuente: Tabla 1.13-1 / Art. 1.13.1.",
    ]
    z_evaluacion = max(args.altura, 5.0)
    if z_evaluacion <= constantes.zg:
        lineas += [
            f"      Kh = 2,41 · (z/zg)^(2/α),  z = h = {args.altura:.2f} m,  "
            f"α = {constantes.alpha:.1f},  zg = {constantes.zg:.0f} m  (Exposición {r.exposicion.value}, Tabla 1.9-1)",
            f"      Kh = 2,41 · ({z_evaluacion:.2f} / {constantes.zg:.0f})^(2/{constantes.alpha:.1f}) "
            f"= {r.kh:.4f}",
        ]
    else:
        lineas += [
            f"      z = h = {args.altura:.2f} m supera zg = {constantes.zg:.0f} m "
            f"(Exposición {r.exposicion.value}, Tabla 1.9-1)",
            f"      Kh = 2,41 (tope de la Tabla 1.13-1, Nota 1: para zg < z <= 1000 m, Kh = 2,41 fijo) "
            f"= {r.kh:.4f}",
        ]
    lineas += [
        "",
        "  2.4 qh — Presión dinámica a la altura media de cubierta",
        "      Fuente: Art. 1.13.2, Ec. 1.13-1.",
        "      qh = 0,613 · Kh · Kzt · Kd · Ke · V²",
        f"      qh = 0,613 · {r.kh:.4f} · {args.kzt:.3f} · {r.kd:.3f} · {r.ke:.4f} · {args.v:.1f}²"
        f" = {r.qh:.1f} N/m²",
    ]
    if r.kzt_variable:
        lineas.append("      Kzt varía con la dirección y/o la altura (K3 decrece con z, Fig. 1.8-1); qh por dirección:")
        for d in DireccionViento:
            lineas.append(f"        {_NOMBRES_DIRECCION[d]:<34}: Kzt(h) = {r.kzt_por_direccion[d]:.3f} → "
                          f"qh = {r.qh_por_direccion[d]:.1f} N/m²")
            if r.qz_abertura_por_direccion.get(d) is not None:
                lineas.append(f"        {'':<34}  qz(abertura) = {r.qz_abertura_por_direccion[d]:.1f} N/m² "
                              f"con Kzt(z abertura) = {kzt_abertura_por_direccion(args)[d]:.3f}")
    lineas += [
        "",
        "  2.5 G — Factor de ráfaga",
    ]
    lineas += r.detalle_g
    if r.qz_abertura is not None:
        lineas.append("")
        lineas.append("  2.6 qz en la abertura más alta — presión interna positiva (Art. 2.4.1)")
        lineas.append(
            f"      qz(z={args.altura_abertura:.2f} m) = {r.qz_abertura:.1f} N/m²  "
            "(edificio parcialmente cerrado/abierto)"
        )
    return lineas


def _tabla_resumen(zonas: list[ZonaPresion]) -> list[str]:
    # La columna «Zona» se ajusta al nombre más largo para que Cp, q, GCpi y p queden siempre alineados.
    ancho = max([len("Zona")] + [len(z.nombre) for z in zonas]) + 2
    lineas = [
        "",
        f"  {'Zona':<{ancho}}{'Cp':>7}{'q [N/m²]':>12}{'GCpi':>8}{'p [kN/m²]':>13}",
        "  " + "-" * (ancho + 40),
    ]
    for z in zonas:
        lineas.append(
            f"  {z.nombre:<{ancho}}{z.cp:>7.2f}{z.q_utilizado:>12.1f}{z.gcpi_utilizado:>8.2f}{z.p_neta / 1000.0:>13.3f}"
        )
    return lineas


def _demostracion_zonas(zonas: list[ZonaPresion], g: float, titulo: str) -> list[str]:
    lineas = ["", f"  Demostración — {titulo} (Ec. 2.4-1: p = q·G·Cp − qi·(GCpi)):"]
    for z in zonas:
        lineas.append(f"    · {z.nombre}  [{z.articulo_ref}]")
        lineas.append(
            f"        p = {z.q_utilizado:.1f} · {g:.3f} · ({z.cp:.2f}) − {z.qi_utilizado:.1f} · ({z.gcpi_utilizado:.2f})"
        )
        lineas.append(
            f"        p = ({z.q_utilizado * g * z.cp:.1f}) − ({z.qi_utilizado * z.gcpi_utilizado:.1f}) "
            f"= {z.p_neta:.1f} N/m² = {z.p_neta / 1000.0:.3f} kN/m²"
        )
    return lineas


def generar_reporte(args: argparse.Namespace) -> str:
    """Corre el pipeline completo y devuelve la memoria de cálculo
    completa como texto, organizada en secciones numeradas (datos de
    entrada, coeficientes generales, presiones por dirección, carga
    mínima).

    No imprime ni escribe a stdout/stderr -- eso es responsabilidad de
    quien la llama (``ejecutar`` para la CLI, la pestaña de ``ui/`` para
    la ventana gráfica). Ante datos inválidos levanta ``ErrorEntrada``
    con el mensaje y, si corresponde, una sugerencia para el usuario.
    """

    r = calcular_resultados(args)
    args = r.args

    lineas: list[str] = []
    lineas += _titulo("MEMORIA DE CÁLCULO — SPRFV DE EDIFICIO")
    lineas.append("CIRSOC 102-25 (Acción del Viento sobre las Construcciones, ed. julio 2025)")
    lineas.append("Capítulos 1 y 2 — Bloques 1a-1f")

    lineas += _subtitulo("1. DATOS DE ENTRADA")
    lineas += [
        "",
        f"  Planta                     : {args.cumbrera:.2f} m (cumbrera) × {args.normal_cumbrera:.2f} m (normal a cumbrera)",
        f"  Altura media de cubierta h : {args.altura:.2f} m",
        f"  Ángulo de cubierta θ       : {args.theta:.1f}°",
        f"  Velocidad básica V         : {args.v:.1f} m/s",
        f"  Categoría de exposición    : {r.exposicion.value}",
        f"  Clasificación de cerramiento: {r.clasificacion.value}",
        f"  Factor topográfico Kzt     : {_texto_kzt(r)}",
        f"  Altitud                    : {args.altitud:.0f} m s.n.m.",
    ]
    rumbo = getattr(args, "rumbo_cumbrera", None)
    if rumbo is not None:
        lineas.append(f"  Orientación                : cumbrera con rumbo {rumbo % 180:g}° desde el Norte; viento normal a la "
                      f"cumbrera = eje {eje_viento(rumbo, True)}, paralelo = eje {eje_viento(rumbo, False)} (solo rótulo)")

    lineas += _seccion_coeficientes_generales(r)

    for n, direccion in enumerate(DireccionViento, start=3):
        zonas = r.resultados[direccion]
        lineas += _subtitulo(f"{n}. PRESIONES DE DISEÑO — {_NOMBRES_DIRECCION[direccion].upper()}")
        lineas.append("   Fuente: Art. 2.4.1, Ec. 2.4-1 (p = q·G·Cp − qi·(GCpi)), Fig. 2.4-1.")
        lineas.append("")
        lineas.append("   Resumen:")
        lineas += _tabla_resumen(zonas)
        lineas += _demostracion_zonas(zonas, r.g, _NOMBRES_DIRECCION[direccion])

    lineas += _subtitulo(f"{2 + len(list(DireccionViento)) + 1}. CARGA MÍNIMA DE VIENTO (Art. 2.1.5)")
    lineas += [
        "",
        "  Caso de carga separado: no recorta las presiones de arriba. Áreas proyectadas sobre el plano vertical",
        "  normal al viento (paredes hasta el alero; cubierta entre alero y cumbrera).",
    ]
    abierto = r.clasificacion == ClasificacionCerramiento.ABIERTO
    for c in calcular_carga_minima(r):
        lineas.append(f"  {_NOMBRES_DIRECCION[c.direccion]}:")
        if abierto:
            lineas.append(f"    Af = {c.area_pared:.1f} m² -> mínimo 0,75 kN/m² · Af = {c.minimo_pared_kn:.1f} kN")
            continue
        lineas.append(f"    Paredes : 0,75 kN/m² · {c.area_pared:.1f} m² = {c.minimo_pared_kn:.1f} kN "
                      f"(calculado: {c.fuerza_paredes_kn:.1f} kN -> {'GOBIERNA EL MÍNIMO' if c.gobierna_pared else 'gobierna el cálculo'})")
        lineas.append(f"    Cubierta: 0,40 kN/m² · {c.area_cubierta:.1f} m² = {c.minimo_cubierta_kn:.1f} kN "
                      "(se aplica a la vez que el de paredes; la fuerza horizontal de cubierta no se integra acá)")
        if c.gobierna_pared:
            r.avisos.append(f"{_NOMBRES_DIRECCION[c.direccion]}: la fuerza horizontal de paredes calculada "
                            f"({c.fuerza_paredes_kn:.1f} kN) es menor que el mínimo del Art. 2.1.5 ({c.minimo_pared_kn:.1f} kN): "
                            "usar el mínimo como caso de carga separado.")
    if r.avisos:
        lineas += _subtitulo(f"{2 + len(list(DireccionViento)) + 2}. ADVERTENCIAS")
        lineas += [""] + [f"  · {aviso}" for aviso in r.avisos]
    lineas.append("")
    lineas.append("═" * _ANCHO)
    return "\n".join(lineas)


def ejecutar(args: argparse.Namespace) -> int:
    """Corre el pipeline completo e imprime el reporte a stdout. Recibe
    un ``argparse.Namespace`` (o cualquier objeto con los mismos
    atributos que ``_parsear_argumentos`` produce) -- reutilizado tanto
    por la CLI de este script como por ``interactivo.py``."""

    try:
        reporte = generar_reporte(args)
    except ErrorEntrada as exc:
        print(str(exc), file=sys.stderr)
        if exc.sugerencia:
            print(exc.sugerencia, file=sys.stderr)
        return 1

    print(reporte)
    return 0


def main() -> int:
    return ejecutar(_parsear_argumentos())


if __name__ == "__main__":
    raise SystemExit(main())
