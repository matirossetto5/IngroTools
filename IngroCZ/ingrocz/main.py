"""
Orquestador del flujo completo — IngroCZ (roadmap punto 6, primera entrega:
`calcular_correa()`. Falta `io_excel.py`, ver `ingrocz-roadmap.md`).

Conecta TODOS los bloques ya cerrados del proyecto en una sola función,
`calcular_correa()`: hipótesis de carga -> combinaciones CIRSOC 101 -> viga
continua (envolvente separando SERVICIO/ÚLTIMA, y M+ /M- por SIGNO) ->
todas las verificaciones de resistencia y servicio -> un `ReporteCorrea`
con trazabilidad completa (qué combinación gobierna cada solicitación, qué
lado está comprimido, qué método se usó).

Es el mismo flujo que ya recorre `demo.py`, pero:
  (a) reutilizable como función (no un script con datos hardcodeados);
  (b) conecta además `verif_aplastamiento.py` y `verif_interacciones.py`
      (C.3.4.1, C.3.3, C.3.5), que `demo.py` todavía no conectaba;
  (c) expone como CONFIGURACIÓN explícita (no una elección "por defecto"
      del código) las decisiones de detalle constructivo que el reglamento
      deja en manos del proyectista: qué artículo de LTB usar en cada
      sentido de flexión (C.3.1.4 abulonado vs. C.3.1.2.1 general;
      C.3.1.3 factor R vs. general), y el detalle del apoyo para
      aplastamiento (C.3.4.1) — mismo principio que ya documentan
      `verif_ltb.py`/`verif_aplastamiento.py` en sus encabezados.

Incluye AMBOS planos de flexión: el FUERTE (resistencia + LTB + servicio,
igual que antes) y el DÉBIL (`q_debil` — interacción biaxial C.5.2.1-1 con
Pu=0, ver `verif_interacciones.verificar_interaccion_biaxial`; sin carga
axial, decisión explícita del usuario: el modelo de cargas del proyecto no
transporta un componente axial). Corte y flecha de servicio del eje débil
también quedan conectados (reusan `verif_corte.py`/`verif_flecha.py`, el
usuario confirmó que hacen falta).
"""

from __future__ import annotations
import math
from dataclasses import dataclass, field, replace

import numpy as np

from .dominio import (
    PerfilCZ, GeometriaPortico, HipotesisDeCarga, OpcionesCombinacion,
    Combinacion, TipoCombinacion, PropiedadesBrutas, ResultadoVerificacion,
    perfil_con_espesor_doble, ConfiguracionArmado, TipoArmado,
)
from .geometria_seccion import (
    propiedades_brutas, propiedades_brutas_espalda_espalda, propiedades_brutas_tubo,
    verificar_limites_capitulo_b, LimitesCapituloB,
)
from .torsion_seccion import (
    PropiedadesTorsion, propiedades_torsion, propiedades_torsion_espalda_espalda,
    propiedades_torsion_tubo,
)
from .cargas import generar_todas
from .analisis_correa import EnvolventeCorrea, ResultadoCombinacionCorrea, envolvente_correa
from .seccion_efectiva import (
    propiedades_efectivas_flexion, ResultadoSeccionEfectiva,
    propiedades_efectivas_flexion_espalda_espalda, propiedades_efectivas_flexion_tubo,
)
from .seccion_efectiva_debil import (
    propiedades_efectivas_flexion_debil, ResultadoSeccionEfectivaDebil,
    propiedades_efectivas_flexion_debil_espalda_espalda, propiedades_efectivas_flexion_debil_tubo,
)
from .verif_flexion import resistencia_nominal_flexion_arriostrada, PHI_B_ALA_RIGIDIZADA
from .verif_corte import verificar_corte, verificar_corte_debil, resistencia_nominal_corte, PHI_V
from .verif_ltb import (
    verificar_ltb, verificar_ltb_ala_comprimida_abulonada, verificar_ltb_armada, verificar_ltb_tubo,
    verificar_flexion_ala_traccionada_R, verificar_limites_R, LimitesR,
)
from .verif_aplastamiento import (
    verificar_aplastamiento, resistencia_nominal_aplastamiento,
    verificar_limites_aplastamiento, LimitesAplastamiento, _fila_tabla,
)
from .verif_interacciones import (
    verificar_interaccion_flexion_corte, verificar_interaccion_flexion_aplastamiento,
    verificar_interaccion_biaxial,
)
from .verif_flecha import verificar_flecha


# ===========================================================================
#  CONFIGURACIÓN — decisiones de detalle constructivo (responsabilidad del
#  usuario/proyectista, no derivables de la geometría de la sección).
# ===========================================================================
@dataclass(frozen=True)
class ConfigLTBGravedad:
    """
    Cómo verificar el pandeo lateral-torsional en GRAVEDAD (ala SUPERIOR
    comprimida). Ver encabezado de `verif_ltb.py`.

    metodo: 'abulonada' (C.3.1.4, ala comprimida atornillada a cubierta —
            el caso normal, requiere `separacion_tornillos_cm`) o 'general'
            (C.3.1.2.1, ala comprimida SIN arriostrar; usa `Ly_cm`/`Lt_cm`
            si se indican, si no toma `geo.longitud_no_arriostrada` — la
            separación de tillas — para ambas).
    """
    metodo: str = "abulonada"
    separacion_tornillos_cm: float | None = None
    Ly_cm: float | None = None
    Lt_cm: float | None = None
    ky: float = 1.0
    kt: float = 1.0
    Cb: float = 1.0
    Cb_calculado: bool = False   # solo 'general': ver `_ltb_con_Cb_por_segmento`


@dataclass(frozen=True)
class ConfigLTBSuccion:
    """
    Cómo verificar el pandeo lateral-torsional en SUCCIÓN (ala INFERIOR
    comprimida, libre). Ver encabezado de `verif_ltb.py`.

    metodo: 'factor_R' (C.3.1.3, ala traccionada superior fija a cubierta —
            el caso normal de succión de viento) o 'general' (C.3.1.2.1,
            ninguna ala arriostrada; usa `Ly_cm`/`Lt_cm` si se indican, si
            no toma `geo.longitud_no_arriostrada`).
    """
    metodo: str = "factor_R"
    continua: bool = False
    factor_r_aislacion: float = 1.0
    Ly_cm: float | None = None
    Lt_cm: float | None = None
    ky: float = 1.0
    kt: float = 1.0
    Cb: float = 1.0
    Cb_calculado: bool = False   # solo 'general': ver `_ltb_con_Cb_por_segmento`


@dataclass(frozen=True)
class ConfigApoyo:
    """
    Detalle constructivo del apoyo, para aplastamiento del alma (C.3.4.1) e
    interacción flexión-aplastamiento (C.3.5). Ver `verif_aplastamiento.py`.
    Si no se pasa ninguna a `ConfiguracionCorrea`, esas dos verificaciones
    se omiten del reporte (quedan en `None`).
    """
    N_cm: float
    union_apoyo: str
    caso_carga: str
    posicion: str
    theta_grados: float = 90.0


@dataclass(frozen=True)
class ConfiguracionCorrea:
    ltb_gravedad: ConfigLTBGravedad = field(default_factory=ConfigLTBGravedad)
    ltb_succion: ConfigLTBSuccion = field(default_factory=ConfigLTBSuccion)
    tipo_elemento_flecha: str = "cubierta"
    apoyo: ConfigApoyo | None = None
    EI_solape: float | None = None  # None -> autocalculado (perfil con t doble) si hay solapes, si no = EI_normal
    EI_debil_solape: float | None = None  # ídem, para el eje débil


# ===========================================================================
#  REPORTE
# ===========================================================================
@dataclass
class ReporteCorrea:
    """Resultado completo de `calcular_correa()`, con trazabilidad de qué
    combinación gobierna cada solicitación y qué método se usó en cada
    verificación."""
    # Entrada (se conserva para que el reporte sea autocontenido)
    perfil: PerfilCZ
    geo: GeometriaPortico
    combinaciones: list[Combinacion]
    config: ConfiguracionCorrea
    hipotesis: list[HipotesisDeCarga]  # PASO 1 del análisis de cargas (entrada de generar_todas)

    # Propiedades de sección
    bruta: PropiedadesBrutas
    torsion: PropiedadesTorsion

    # Envolvente de solicitaciones (plano FUERTE, ver alcance en el encabezado)
    envolvente: EnvolventeCorrea
    M_pos_max: float                      # kN·m, ala SUP comprimida (típicamente gravedad en el vano)
    c_M_pos: Combinacion | None
    M_neg_min: float                      # kN·m (negativo), ala INF comprimida: succión en el vano
                                           # o gravedad sobre un apoyo interior de una continua.
                                           # Si hay solapes (`geo.solapes`), buscado FUERA de
                                           # esas zonas (ver `_rangos_x_fuera_solapes`): dentro
                                           # del solape la sección es doble y no se modela acá.
    c_M_neg: Combinacion | None
    V_max_abs: float                      # kN
    c_V: Combinacion | None
    flecha_max: float                     # m
    c_flecha: Combinacion | None
    reaccion_max_abs: float               # kN — máxima reacción de apoyo entre combinaciones ÚLTIMA
    c_reaccion: Combinacion | None
    x_apoyo_reaccion: float | None        # m — posición del apoyo con la reacción gobernante
    Mu_en_apoyo: float                    # kN·m — momento en esa MISMA sección y combinación (para C.3.5)

    # Envolvente de solicitaciones del plano DÉBIL (q_debil) — informativa,
    # el momento que realmente entra a C.5.2 es el CONCURRENTE con el del
    # plano fuerte en cada punto candidato, ver `v_biaxial`.
    envolvente_debil: EnvolventeCorrea
    My_pos_max: float                     # kN·m, máximo global (informativo)
    c_My_pos: Combinacion | None
    My_neg_min: float                     # kN·m (negativo), máximo global (informativo)
    c_My_neg: Combinacion | None
    V_debil_max_abs: float                # kN
    c_V_debil: Combinacion | None
    flecha_debil_max: float               # m
    c_flecha_debil: Combinacion | None

    # Referencia (informativo): flexión con ala arriostrada en forma continua
    mn_arriostrada_sup: float             # kN·m
    mn_arriostrada_inf: float             # kN·m

    # Verificaciones NORMATIVAS (CIRSOC 303, vinculantes)
    v_gravedad: ResultadoVerificacion     # LTB gravedad (C.3.1.4 o C.3.1.2.1)
    v_succion: ResultadoVerificacion      # LTB succión (C.3.1.3 o C.3.1.2.1)
    v_corte: ResultadoVerificacion        # C.3.2.1
    v_interaccion_grav: ResultadoVerificacion   # C.3.3, M+ y V concurrentes (misma sección)
    v_interaccion_succ: ResultadoVerificacion   # C.3.3, M− y V concurrentes (misma sección)
    v_flecha: ResultadoVerificacion       # servicio
    v_corte_debil: ResultadoVerificacion        # C.3.2.1, eje débil (Vy)
    v_flecha_debil: ResultadoVerificacion       # servicio, eje débil
    v_biaxial: ResultadoVerificacion            # C.5.2.1-1 (Pu=0), gobernante entre puntos candidatos
    v_aplastamiento: ResultadoVerificacion | None            # C.3.4.1 (None si no hay ConfigApoyo)
    v_interaccion_aplastamiento: ResultadoVerificacion | None  # C.3.5 (ídem)
    limites_R: LimitesR | None            # solo si ltb_succion.metodo=='factor_R'
    limites_aplastamiento: LimitesAplastamiento | None
    limites_capitulo_b: LimitesCapituloB  # límites de aplicabilidad del ancho efectivo (B.1.1/B.1.2)

    armado: ConfiguracionArmado = field(default_factory=ConfiguracionArmado)  # SIMPLE por defecto

    # Posición [m], sobre la correa COMPLETA, donde ocurre cada solicitación
    # de cálculo de arriba (M_pos_max/M_neg_min/V_max_abs) — usado para
    # señalar el punto verificado en los gráficos de M(x)/V(x)
    # (`ui_dibujos.dibujar_diagrama_momento`/`dibujar_diagrama_corte`), en
    # vez de que el gráfico muestre el máximo de la curva sin indicar cuál
    # es el punto realmente exigido (que puede estar restringido a un
    # subtramo — vano extremo/intermedio o zona de empalme, ver `rangos_x`
    # en `_construir_reporte`). `None` si no hubo combinación ÚLTIMA con
    # demanda en el rango buscado.
    x_M_pos: float | None = None
    x_M_neg: float | None = None
    x_V: float | None = None
    # Rangos [x_ini,x_fin] de la correa efectivamente cubiertos por este
    # reporte (el `rangos_x` recibido por `_construir_reporte`) — `None` =
    # toda la correa (caso de `calcular_correa`, una sola sección). Usado
    # para sombrear en los gráficos la parte de la correa fuera de este
    # reporte (ver `ui_dibujos.dibujar_diagrama_momento`).
    rangos_x: list | None = None

    @property
    def verificaciones_normativas(self) -> list[ResultadoVerificacion]:
        """Todas las verificaciones NORMATIVAS con resultado (excluye
        aplastamiento/C.3.5 si no se configuró `ConfigApoyo`)."""
        vs = [self.v_gravedad, self.v_succion, self.v_corte,
              self.v_interaccion_grav, self.v_interaccion_succ, self.v_flecha,
              self.v_corte_debil, self.v_flecha_debil, self.v_biaxial]
        if self.v_aplastamiento is not None:
            vs.append(self.v_aplastamiento)
        if self.v_interaccion_aplastamiento is not None:
            vs.append(self.v_interaccion_aplastamiento)
        return vs

    @property
    def gobernante(self) -> ResultadoVerificacion:
        """La verificación NORMATIVA con mayor ratio demanda/capacidad."""
        return max(self.verificaciones_normativas, key=lambda v: v.ratio)

    @property
    def ratio_max_global(self) -> float:
        return self.gobernante.ratio

    @property
    def verifica_global(self) -> bool:
        return all(v.verifica for v in self.verificaciones_normativas)

    @property
    def advertencias_limites(self) -> list[str]:
        """Advertencias de límites de APLICABILIDAD (no bloquean el
        cálculo, pero indican que algún método está siendo usado fuera del
        rango que el reglamento validó explícitamente) que hoy se calculan
        pero antes quedaban descartadas fuera de las `notas` de cada
        `ResultadoVerificacion` — acá se juntan para mostrarlas siempre,
        en UI y PDF, sin depender de qué verificación puntual se esté
        mirando."""
        avisos: list[str] = []
        if not self.limites_capitulo_b.todas_ok:
            L = self.limites_capitulo_b
            avisos.append(
                "Límites de aplicabilidad del Capítulo B (ancho efectivo) fuera de rango: "
                f"ala/t<=60: {L.esbeltez_ala_ok}, ala2/t<=60: {L.ala2_ok}, "
                f"alma/t<=500 (B.1.1): {L.esbeltez_alma_b11_ok}, "
                f"alma/t<=200 (B.1.2): {L.esbeltez_alma_b12_ok}."
            )
        if self.limites_R is not None and not self.limites_R.todas_ok:
            avisos.append(
                "Condiciones geométricas del factor R (Tabla C.3-1, art. C.3.1.3) "
                "fuera de rango — ver notas de la verificación del ala inferior (M−)."
            )
        if self.limites_aplastamiento is not None and not self.limites_aplastamiento.todas_ok:
            avisos.append(
                "Límites de validez de aplastamiento del alma (C.3.4.1) fuera de rango "
                "— ver notas de la verificación de aplastamiento."
            )
        return avisos


# ===========================================================================
#  ORQUESTADOR
# ===========================================================================
def _mascara_rango(x: np.ndarray, rangos_x: list[tuple[float, float]] | None) -> np.ndarray:
    """Máscara booleana de los puntos de `x` que caen dentro de alguno de
    los `rangos_x` [x_ini,x_fin] (inclusive). `None` = sin filtro (toda la
    correa), usado por `calcular_correa` (una sola sección)."""
    if rangos_x is None:
        return np.ones_like(x, dtype=bool)
    m = np.zeros_like(x, dtype=bool)
    for x_ini, x_fin in rangos_x:
        m |= (x >= x_ini - 1e-9) & (x <= x_fin + 1e-9)
    return m


def _rangos_x_vano(geo: GeometriaPortico, tipo: str) -> list[tuple[float, float]]:
    """
    Rangos [x_ini,x_fin] de los tramos "extremo" (el primero y el último —
    siempre los más solicitados de una correa continua, ver `dominio.py`)
    o "intermedio" (el resto). Con `n_luces<=2` no hay vanos intermedios
    (los dos únicos tramos son ambos extremos).
    """
    L = geo.separacion_porticos
    n = geo.n_luces
    if tipo == "extremo":
        if n <= 2:
            return [(0.0, n * L)]
        return [(0.0, L), ((n - 1) * L, n * L)]
    if tipo == "intermedio":
        if n <= 2:
            return []
        return [(L, (n - 1) * L)]
    raise ValueError(f"tipo de vano inválido: {tipo!r} (usar 'extremo'/'intermedio')")


def _apoyos_de_vano(geo: GeometriaPortico, tipo: str) -> list[int]:
    """Índices de apoyo (0..n_luces) que delimitan los tramos de `tipo`
    (ver `_rangos_x_vano`) — usado para restringir la reacción gobernante
    (aplastamiento) a los apoyos de ese grupo de vanos."""
    n = geo.n_luces
    if tipo == "extremo":
        if n <= 2:
            return list(range(n + 1))
        return sorted({0, 1, n - 1, n})
    if tipo == "intermedio":
        if n <= 2:
            return []
        return list(range(1, n))
    raise ValueError(f"tipo de vano inválido: {tipo!r} (usar 'extremo'/'intermedio')")


def _zonas_solape(geo: GeometriaPortico) -> list[tuple[float, float]]:
    """
    Rangos [x_ini,x_fin] de cada zona de solape (sección doblada, dos
    perfiles superpuestos — ver `Solape`/`construir_malla_correa`),
    fusionando solapes que se toquen o superpongan. Lista vacía si no hay
    solapes. Base compartida de `_rangos_x_fuera_solapes`/
    `_rangos_x_dentro_solapes`.
    """
    if not geo.solapes:
        return []
    L_tramo = geo.separacion_porticos
    zonas = []
    for s in geo.solapes:
        x_apoyo = s.apoyo_id * L_tramo
        if s.apoyo_id == 0:
            zonas.append((x_apoyo, x_apoyo + s.longitud))
        elif s.apoyo_id == geo.n_luces:
            zonas.append((x_apoyo - s.longitud, x_apoyo))
        else:
            zonas.append((x_apoyo - s.longitud / 2.0, x_apoyo + s.longitud / 2.0))
    zonas.sort()
    fusionadas: list[tuple[float, float]] = []
    for x_ini, x_fin in zonas:
        if fusionadas and x_ini <= fusionadas[-1][1] + 1e-9:
            fusionadas[-1] = (fusionadas[-1][0], max(fusionadas[-1][1], x_fin))
        else:
            fusionadas.append((x_ini, x_fin))
    return fusionadas


def _rangos_x_fuera_solapes(geo: GeometriaPortico) -> list[tuple[float, float]] | None:
    """
    Rangos [x_ini,x_fin] de toda la correa EXCLUYENDO las zonas de solape
    (sección doblada, dos perfiles superpuestos — ver `Solape`/
    `construir_malla_correa`). `None` si no hay solapes (sin filtro, toda
    la correa: comportamiento original).

    Usado para el M gobernante de succión (`verificar_flexion_ala_traccionada_R`/
    `verificar_ltb`, ala INF): esas verificaciones evalúan la capacidad de
    UN SOLO perfil (`perfil`, sin doblar). Dentro del solape la rigidez
    (EI_solape, doble espesor) SÍ está modelada y por eso atrae más momento
    hacia esa zona (efecto cartela) — pero la resistencia real ahí es la
    del perfil doblado, no la simple, así que ese punto no debe exigirle a
    la sección simple un momento que en la realidad no ve. El punto
    gobernante para esta verificación se busca FUERA del solape.

    El momento DENTRO del solape se verifica aparte, contra el perfil
    doblado, en `calcular_correa_verificacion_empalmes` (ver
    `_rangos_x_dentro_solapes`).
    """
    zonas = _zonas_solape(geo)
    if not zonas:
        return None
    L_tramo = geo.separacion_porticos
    x_total = geo.n_luces * L_tramo
    rangos: list[tuple[float, float]] = []
    cursor = 0.0
    for x_ini, x_fin in zonas:
        if x_ini > cursor:
            rangos.append((cursor, x_ini))
        cursor = max(cursor, x_fin)
    if cursor < x_total:
        rangos.append((cursor, x_total))
    return rangos


def _rangos_x_dentro_solapes(geo: GeometriaPortico) -> list[tuple[float, float]] | None:
    """
    Rangos [x_ini,x_fin] de las zonas de solape (sección doblada) —
    complemento de `_rangos_x_fuera_solapes`. `None` si no hay solapes.
    Usado por `calcular_correa_verificacion_empalmes` para restringir el
    reporte del "tramo con empalme" a las solicitaciones que realmente
    ocurren dentro de esa zona.
    """
    zonas = _zonas_solape(geo)
    return zonas if zonas else None


def _apoyos_de_solape(geo: GeometriaPortico, con_solape: bool) -> list[int]:
    """
    Índices de apoyo (0..n_luces) que tienen (`con_solape=True`) o no
    tienen (`False`) un `Solape` definido en `geo.solapes` — usado por
    `calcular_correa_verificacion_empalmes` para restringir la reacción
    gobernante (aplastamiento) a los apoyos del grupo correspondiente,
    mismo patrón que `_apoyos_de_vano`.
    """
    apoyos_con = {s.apoyo_id for s in geo.solapes}
    return [a for a in range(geo.n_apoyos) if (a in apoyos_con) == con_solape]


def _combinar_rangos(
    a: list[tuple[float, float]] | None, b: list[tuple[float, float]] | None,
) -> list[tuple[float, float]] | None:
    """Intersección de dos restricciones de rango (`None` = sin restricción,
    toda la correa). Usado para combinar `rangos_x` (vano extremo/intermedio,
    `calcular_correa_dos_secciones`) con `_rangos_x_fuera_solapes`."""
    if a is None:
        return b
    if b is None:
        return a
    rangos: list[tuple[float, float]] = []
    for a_ini, a_fin in a:
        for b_ini, b_fin in b:
            ini, fin = max(a_ini, b_ini), min(a_fin, b_fin)
            if ini < fin:
                rangos.append((ini, fin))
    return rangos


def _extremos_momento_ultima(envolvente: EnvolventeCorrea,
                              rangos_x: list[tuple[float, float]] | None = None):
    """M+ máx. y M- mín. (por SIGNO, no |M|) entre combinaciones ÚLTIMA,
    con la `Combinacion` que gobierna cada uno y la posición `x` [m] donde
    ocurre (para poder señalar el punto de cálculo en los gráficos, ver
    `ui_dibujos.dibujar_diagrama_momento`/`dibujar_diagrama_corte`).
    Réplica de la lógica de `demo.py` (el signo de M define qué ala está
    comprimida). `rangos_x` (opcional) restringe la búsqueda a esos tramos
    de la correa (caso de dos secciones, ver `calcular_correa_dos_secciones`,
    o de zona de empalme, ver `calcular_correa_verificacion_empalmes`) —
    la posición devuelta siempre es la real de la correa completa, aunque
    la búsqueda esté restringida a un subtramo."""
    M_pos_max, c_M_pos, x_M_pos = 0.0, None, None
    M_neg_min, c_M_neg, x_M_neg = 0.0, None, None
    V_max_abs, c_V, x_V = 0.0, None, None
    for r in envolvente._de_tipo(TipoCombinacion.ULTIMA):
        mask = _mascara_rango(r.resultado.x, rangos_x)
        x_sub = r.resultado.x[mask]
        M_sub, V_sub = r.resultado.M[mask], r.resultado.V[mask]
        if M_sub.size == 0:
            continue
        i_max, i_min = int(np.argmax(M_sub)), int(np.argmin(M_sub))
        m_max, m_min = float(M_sub[i_max]), float(M_sub[i_min])
        if m_max > M_pos_max:
            M_pos_max, c_M_pos, x_M_pos = m_max, r.combinacion, float(x_sub[i_max])
        if m_min < M_neg_min:
            M_neg_min, c_M_neg, x_M_neg = m_min, r.combinacion, float(x_sub[i_min])
        i_v = int(np.argmax(np.abs(V_sub)))
        v_abs = float(np.abs(V_sub[i_v]))
        if v_abs > V_max_abs:
            V_max_abs, c_V, x_V = v_abs, r.combinacion, float(x_sub[i_v])
    return M_pos_max, c_M_pos, x_M_pos, M_neg_min, c_M_neg, x_M_neg, V_max_abs, c_V, x_V


def _flecha_max_en_rango(envolvente: EnvolventeCorrea,
                          rangos_x: list[tuple[float, float]] | None):
    """Máxima |flecha| entre combinaciones de SERVICIO, restringida a
    `rangos_x` (equivalente filtrado de `EnvolventeCorrea.gobernante_flecha`,
    que siempre mira toda la correa)."""
    mejor, c = 0.0, None
    for r in envolvente._de_tipo(TipoCombinacion.SERVICIO):
        mask = _mascara_rango(r.resultado.x, rangos_x)
        v_sub = r.resultado.v_diag[mask]
        if v_sub.size == 0:
            continue
        f = float(np.max(np.abs(v_sub)))
        if f > mejor:
            mejor, c = f, r.combinacion
    return mejor, c


def _biaxial_gobernante(
    envolvente_fuerte: EnvolventeCorrea, envolvente_debil: EnvolventeCorrea,
    perfil: PerfilCZ,
    ef_sup: ResultadoSeccionEfectiva, ef_inf: ResultadoSeccionEfectiva,
    ef_izq: ResultadoSeccionEfectivaDebil, ef_der: ResultadoSeccionEfectivaDebil,
    geo: GeometriaPortico,
    rangos_x: list[tuple[float, float]] | None = None,
    filtrar_fuera_solapes: bool = True,
    v_ltb_sup: ResultadoVerificacion | None = None,
    v_ltb_inf: ResultadoVerificacion | None = None,
) -> ResultadoVerificacion:
    """
    Interacción biaxial C.5.2.1-1 (Pu=0) gobernante entre combinaciones
    ÚLTIMA, evaluando Mux/Muy CONCURRENTES (misma combinación, misma
    sección x) — no los máximos globales de cada plano por separado, que
    podrían no coexistir nunca (art. C.5.2: "considerando el momento
    flector requerido en la otra dirección actuante en la misma sección").

    Por combinación, se evalúan dos puntos candidatos: donde |Mx| es
    máximo (con el My concurrente ahí) y donde |My| es máximo (con el Mx
    concurrente ahí) — cubre el caso típico en que cada plano tiene su
    propio pico en un punto distinto de la correa. `envolvente_fuerte` y
    `envolvente_debil` comparten la MISMA malla (mismo `geo`), así que sus
    arrays `resultado.x`/`resultado.M` están indexados 1 a 1.

    Por defecto (`filtrar_fuera_solapes=True`), ambos picos se buscan FUERA
    de las zonas de solape (mismo criterio que `_rangos_x_fuera_solapes`,
    usado también para `M_neg_min`): `ef_sup`/`ef_inf`/`ef_izq`/`ef_der`
    son propiedades de UN SOLO perfil, y dentro del solape la sección real
    está doblada — un pico ahí (atraído por la mayor EI del solape) no
    debe exigirle a la sección simple un momento que en la realidad no ve.
    Los picos de flexión positiva (sagging) no caen nunca exactamente en
    un apoyo por mecánica de vigas continuas, así que esta restricción no
    les afecta. `calcular_correa_verificacion_empalmes` pasa
    `filtrar_fuera_solapes=False` (con `rangos_x` ya restringido a DENTRO
    del solape) para el reporte del tramo con empalme, donde `perfil` es
    el perfil doblado y sí corresponde evaluar los picos ahí. `rangos_x`
    (opcional) restringe además la búsqueda a esos tramos (caso de dos
    secciones/empalmes).

    El lado comprimido del eje fuerte (superior/inferior) se toma del
    SIGNO de Mx, con la convención ya establecida en el proyecto
    (M>0 -> ala superior). La correspondencia física entre el signo de
    q_debil y el lado "izquierda"/"derecha" del eje débil NO está
    derivada de forma independiente (a diferencia de sup/inf, que sí lo
    está) — por eso, del lado conservador, se evalúan AMBOS
    `ef_izq`/`ef_der` en cada punto candidato y se toma el peor (mayor
    ratio), en vez de asumir una correspondencia de signo que podría
    estar invertida.

    `v_ltb_sup`/`v_ltb_inf`: verificaciones de pandeo lateral-torsional del
    ala superior (M>0) e inferior (M<0) — su `capacidad` (φ·Mn) entra como
    `Mdx_ltb` de C.5.2.1, que exige la resistencia de C.3.1 completa (ver
    encabezado de `verif_interacciones.py`).
    """
    rangos_fs = _combinar_rangos(rangos_x, _rangos_x_fuera_solapes(geo)) if filtrar_fuera_solapes else rangos_x
    peor: ResultadoVerificacion | None = None
    fuertes_por_combo = {id(r.combinacion): r for r in envolvente_fuerte._de_tipo(TipoCombinacion.ULTIMA)}
    for r_debil in envolvente_debil._de_tipo(TipoCombinacion.ULTIMA):
        r_fuerte = fuertes_por_combo.get(id(r_debil.combinacion))
        if r_fuerte is None:
            continue
        Mx_arr, My_arr = r_fuerte.resultado.M, r_debil.resultado.M
        mascara_fs = _mascara_rango(r_fuerte.resultado.x, rangos_fs)
        idx_x = int(np.argmax(np.where(mascara_fs, np.abs(Mx_arr), -np.inf)))
        idx_y = int(np.argmax(np.where(mascara_fs, np.abs(My_arr), -np.inf)))
        for idx in (idx_x, idx_y):
            Mx, My = float(Mx_arr[idx]), float(My_arr[idx])
            ef_x = ef_sup if Mx >= 0 else ef_inf
            v_ltb = v_ltb_sup if Mx >= 0 else v_ltb_inf
            for ef_y in (ef_izq, ef_der):
                v = verificar_interaccion_biaxial(
                    perfil, ef_x, ef_y, Mux=Mx, Muy=My,
                    Mdx_ltb=v_ltb.capacidad if v_ltb is not None else None,
                    articulo_ltb=v_ltb.articulo if v_ltb is not None else "")
                if peor is None or v.ratio > peor.ratio:
                    peor = v
    if peor is None:
        # Sin combinaciones ÚLTIMA (caso degenerado, no debería ocurrir en
        # uso normal): reporta Mux=Muy=0 con la sección efectiva por defecto.
        peor = verificar_interaccion_biaxial(perfil, ef_sup, ef_izq, Mux=0.0, Muy=0.0)
    return peor


def _flexion_corte_gobernante(
    envolvente: EnvolventeCorrea, perfil: PerfilCZ, ef: ResultadoSeccionEfectiva,
    signo: int, rangos_x: list[tuple[float, float]] | None, nombre: str,
) -> ResultadoVerificacion:
    """
    Interacción flexión-corte C.3.3-1 con Mu y Vu CONCURRENTES (misma
    combinación ÚLTIMA, misma sección x — el artículo combina las
    solicitaciones de una sección, no los máximos de toda la correa). Se
    recorren los puntos con M del `signo` pedido (+1: M>=0, ala superior
    comprimida, `ef`=sección efectiva de ese lado; -1: M<=0, ala inferior)
    dentro de `rangos_x`, y se toma el de mayor (Mu/φMnxo)²+(Vu/φVn)².
    """
    Md = PHI_B_ALA_RIGIDIZADA * resistencia_nominal_flexion_arriostrada(perfil, ef)
    Vd = PHI_V * resistencia_nominal_corte(perfil)
    mejor = (-1.0, 0.0, 0.0, None, None)   # (valor, Mu, Vu, combinación, x)
    for r in envolvente._de_tipo(TipoCombinacion.ULTIMA):
        x, M, V = r.resultado.x, r.resultado.M, r.resultado.V
        mascara = _mascara_rango(x, rangos_x) & (signo * M >= 0)
        if not mascara.any():
            continue
        valor = np.where(mascara, (M / Md) ** 2 + (V / Vd) ** 2, -np.inf)
        i = int(np.argmax(valor))
        if valor[i] > mejor[0]:
            mejor = (float(valor[i]), float(M[i]), float(V[i]), r.combinacion, float(x[i]))
    _, Mu, Vu, c, x_gob = mejor
    v = verificar_interaccion_flexion_corte(perfil, ef, Mu=Mu, Vu=Vu, nombre=nombre)
    if c is not None:
        v = replace(v, notas=v.notas + f"; sección x={x_gob:.3f} m, combinación {c.nombre} "
                                       f"(Mu={abs(Mu):.3f} kN·m y Vu={abs(Vu):.3f} kN concurrentes)")
    return v


def _reaccion_gobernante(envolvente: EnvolventeCorrea, geo: GeometriaPortico,
                          apoyos_permitidos: list[int] | None = None):
    """
    Máxima reacción de APOYO (compresión sobre el ala, la que produce
    aplastamiento del alma) entre combinaciones ÚLTIMA, y el momento en la MISMA
    combinación y sección (posición del apoyo) — dato que exige C.3.5
    (interacción flexión-aplastamiento, art. C.3.5 texto: "en la misma
    sección"). Las posiciones de apoyo son `i * geo.separacion_porticos`
    (ver `viga_continua.construir_malla_correa`). `apoyos_permitidos`
    (opcional) restringe la búsqueda a esos índices de apoyo (caso de dos
    secciones, ver `_apoyos_de_vano`/`calcular_correa_dos_secciones`).

    Devuelve `(Pu_max, c_Pu, x_gob, M_en_apoyo, M_en_apoyo_con_signo)`:
    `M_en_apoyo` es el valor absoluto (demanda de C.3.5-1, siempre en
    valor absoluto), `M_en_apoyo_con_signo` conserva el signo REAL de esa
    misma sección (misma convención que en toda la correa: M>0 -> ala
    superior comprimida) — lo usa el llamador para elegir el ala efectiva
    de C.3.5 en vez de comparar máximos globales (ver `calcular_correa`,
    Fase C del plan de auditoría).
    """
    x_apoyos = [i * geo.separacion_porticos for i in range(geo.n_apoyos)]
    indices = range(geo.n_apoyos) if apoyos_permitidos is None else apoyos_permitidos
    Pu_max, c_Pu, x_gob, M_en_apoyo, M_en_apoyo_con_signo = 0.0, None, None, 0.0, 0.0
    for r in envolvente._de_tipo(TipoCombinacion.ULTIMA):
        reacciones = r.resultado.reacciones
        for ai in indices:
            x_apoyo = x_apoyos[ai]
            # Reacción > 0 = mismo sentido que q>0 (hacia la cubierta): el
            # apoyo empuja el ala. Una reacción negativa (levantamiento) tira
            # de la unión y no aplasta el alma — no entra en C.3.4.1.
            Pu = max(float(reacciones[ai]), 0.0)
            if Pu > Pu_max:
                idx = int(np.argmin(np.abs(r.resultado.x - x_apoyo)))
                Pu_max = Pu
                c_Pu = r.combinacion
                x_gob = x_apoyo
                M_en_apoyo_con_signo = float(r.resultado.M[idx])
                M_en_apoyo = abs(M_en_apoyo_con_signo)
    return Pu_max, c_Pu, x_gob, M_en_apoyo, M_en_apoyo_con_signo


def _verificador_ltb_general(perfil: PerfilCZ, lado: str, cfg, Lu_cm_default: float,
                             armado: ConfiguracionArmado, bruta: PropiedadesBrutas,
                             torsion: PropiedadesTorsion):
    """`verificar(Mu, Cb) -> ResultadoVerificacion` del método general
    (C.3.1.2.1) para el ala `lado`, con la variante de sección que
    corresponda (simple, armada espalda-con-espalda o tubo)."""
    Ly, Lt = cfg.Ly_cm or Lu_cm_default, cfg.Lt_cm or Lu_cm_default
    if armado.tipo == TipoArmado.SIMPLE:
        return lambda Mu, Cb: verificar_ltb(perfil, lado, Mu=Mu, ky=cfg.ky, Ly=Ly, kt=cfg.kt, Lt=Lt,
                                            Cb=Cb, bruta=bruta, torsion=torsion)
    if armado.tipo == TipoArmado.TUBO:
        return lambda Mu, Cb: verificar_ltb_tubo(perfil, lado, Mu=Mu, ky=cfg.ky, Ly=Ly, kt=cfg.kt, Lt=Lt, Cb=Cb)
    return lambda Mu, Cb: verificar_ltb_armada(perfil, lado, Mu=Mu, ky=cfg.ky, Ly=Ly, kt=cfg.kt, Lt=Lt,
                                               armado=armado, Cb=Cb)


def coeficiente_Cb(M_segmento: np.ndarray, x_segmento: np.ndarray) -> float:
    """Cb = 12,5·Mmáx / (2,5·Mmáx + 3·MA + 4·MB + 3·MC) (CIRSOC 303
    C.3.1.2.1 / AISI S100), con |M| a lo largo del segmento no arriostrado:
    Mmáx el máximo, MA/MB/MC en los cuartos. 1,0 si el segmento no tiene
    momento."""
    Mabs = np.abs(M_segmento)
    Mmax = float(Mabs.max()) if Mabs.size else 0.0
    if Mmax <= 1e-12:
        return 1.0
    a, b = float(x_segmento[0]), float(x_segmento[-1])
    MA, MB, MC = (float(np.interp(a + f * (b - a), x_segmento, Mabs)) for f in (0.25, 0.5, 0.75))
    return 12.5 * Mmax / (2.5 * Mmax + 3.0 * MA + 4.0 * MB + 3.0 * MC)


def _segmentos_no_arriostrados(geo: GeometriaPortico) -> list[tuple[float, float]]:
    """Tramos [x_ini, x_fin] entre apoyos y tillas (longitud Lu cada uno)."""
    L, n = geo.separacion_porticos, geo.n_tillas + 1
    return [(luz * L + k * L / n, luz * L + (k + 1) * L / n)
            for luz in range(geo.n_luces) for k in range(n)]


def _ltb_con_Cb_por_segmento(envolvente: EnvolventeCorrea, geo: GeometriaPortico,
                              rangos_x: list[tuple[float, float]] | None, signo: int,
                              verificar) -> ResultadoVerificacion | None:
    """
    Pandeo lateral-torsional con Cb CALCULADO (opcional, `Cb_calculado`):
    para cada combinación ÚLTIMA y cada segmento no arriostrado (entre
    apoyos y tillas), Mu = mayor momento del `signo` pedido (+1: ala
    superior comprimida, -1: inferior) dentro de `rangos_x`, y Cb del
    diagrama de ese segmento (`coeficiente_Cb`). Devuelve la verificación
    del segmento más exigido, o `None` si en ningún segmento el ala
    pedida queda comprimida. Cb se redondea hacia abajo a 0,01 (y así se
    reutiliza Mn entre segmentos).
    """
    capacidad_por_Cb: dict[float, float] = {}
    peor = None   # (ratio, Mu, Cb, combinación, segmento)
    for r in envolvente._de_tipo(TipoCombinacion.ULTIMA):
        x, M = r.resultado.x, r.resultado.M
        en_rango = _mascara_rango(x, rangos_x)
        for a, b in _segmentos_no_arriostrados(geo):
            seg = (x >= a - 1e-9) & (x <= b + 1e-9)
            demanda = seg & en_rango & (signo * M > 0)
            if not demanda.any():
                continue
            Mu = float(np.max(signo * M[demanda]))
            Cb = math.floor(coeficiente_Cb(M[seg], x[seg]) * 100.0) / 100.0
            if Cb not in capacidad_por_Cb:
                capacidad_por_Cb[Cb] = verificar(1.0, Cb).capacidad
            ratio = Mu / capacidad_por_Cb[Cb] if capacidad_por_Cb[Cb] > 0 else float("inf")
            if peor is None or ratio > peor[0]:
                peor = (ratio, Mu, Cb, r.combinacion, (a, b))
    if peor is None:
        return None
    _, Mu, Cb, c, (a, b) = peor
    v = verificar(Mu, Cb)
    return replace(v, notas=v.notas + f"; Cb calculado del diagrama de momentos en el segmento "
                                      f"no arriostrado x=[{a:.2f}, {b:.2f}] m, combinación {c.nombre}")


def _EI_normal_y_solape(perfil: PerfilCZ, bruta: PropiedadesBrutas, geo: GeometriaPortico,
                         EI_solape_cfg: float | None, EI_debil_solape_cfg: float | None):
    """
    EI [kN·m²] fuerte/débil del perfil, más su EI de solape (fuerte/débil).
    Si `EI_*_solape_cfg` viene explícito, se respeta (config del usuario).
    Si no, y la correa tiene `geo.solapes`, se AUTOCALCULA con el perfil a
    doble espesor (`dominio.perfil_con_espesor_doble` — suma de espesores
    de los perfiles que se solapan, aproximación estándar). Sin solapes, el
    solape es simplemente igual al normal (no tiene efecto en la malla).
    """
    EI_normal = perfil.acero.E * bruta.Ix * 1e-4   # kN/cm²·cm4·1e-4 -> kN·m²
    EI_debil = perfil.acero.E * bruta.Iy * 1e-4

    if EI_solape_cfg is not None:
        EI_solape = EI_solape_cfg
    elif geo.solapes:
        bruta_doble = propiedades_brutas(perfil_con_espesor_doble(perfil))
        EI_solape = perfil.acero.E * bruta_doble.Ix * 1e-4
    else:
        EI_solape = EI_normal

    if EI_debil_solape_cfg is not None:
        EI_debil_solape = EI_debil_solape_cfg
    elif geo.solapes:
        bruta_doble = propiedades_brutas(perfil_con_espesor_doble(perfil))
        EI_debil_solape = perfil.acero.E * bruta_doble.Iy * 1e-4
    else:
        EI_debil_solape = EI_debil

    return EI_normal, EI_solape, EI_debil, EI_debil_solape


def _construir_reporte(
    perfil: PerfilCZ, geo: GeometriaPortico, combinaciones: list[Combinacion],
    config: ConfiguracionCorrea, bruta: PropiedadesBrutas, torsion: PropiedadesTorsion,
    envolvente: EnvolventeCorrea, envolvente_debil: EnvolventeCorrea,
    hipotesis: list[HipotesisDeCarga],
    rangos_x: list[tuple[float, float]] | None = None,
    apoyos_permitidos: list[int] | None = None,
    filtrar_succion_fuera_solapes: bool = True,
    armado: ConfiguracionArmado = ConfiguracionArmado(),
    perfil_aplastamiento: PerfilCZ | None = None,
) -> ReporteCorrea:
    """
    Arma el `ReporteCorrea` completo (todas las verificaciones normativas)
    para `perfil`, usando las envolventes YA resueltas (`envolvente`/
    `envolvente_debil` — pueden venir de una malla con EI distinta por
    vano). `rangos_x`/`apoyos_permitidos` (opcionales) restringen dónde se
    buscan los máximos de M/V/flecha/reacción — usado por
    `calcular_correa_dos_secciones` para que cada sección se verifique
    solo contra las solicitaciones de SUS propios vanos. `None` en ambos
    (caso de `calcular_correa`, una sola sección) = toda la correa, sin
    restricción (comportamiento original).

    `filtrar_succion_fuera_solapes` (default `True`, comportamiento
    original): además intersecta la búsqueda de M- (succión) y de los
    picos biaxiales con `_rangos_x_fuera_solapes` (ver esa función — el
    perfil `perfil` es de un solo espesor, no corresponde exigirle el
    momento de la zona doblada). `calcular_correa_verificacion_empalmes`
    pasa `False` para el reporte del TRAMO CON EMPALME (donde `perfil` YA
    es el perfil doblado y `rangos_x` ya está restringido a DENTRO del
    solape — intersectar con "fuera de solapes" ahí anularía la búsqueda).
    """
    M_pos_max, c_M_pos, x_M_pos, _, _, _, V_max_abs, c_V, x_V = _extremos_momento_ultima(
        envolvente, rangos_x)
    if filtrar_succion_fuera_solapes:
        rangos_x_succ = _combinar_rangos(rangos_x, _rangos_x_fuera_solapes(geo))
    else:
        rangos_x_succ = rangos_x
    _, _, _, M_neg_min, c_M_neg, x_M_neg, _, _, _ = _extremos_momento_ultima(envolvente, rangos_x_succ)
    (My_pos_max, c_My_pos, x_My_pos, My_neg_min, c_My_neg, x_My_neg,
     V_debil_max_abs, c_V_debil, x_V_debil) = _extremos_momento_ultima(
        envolvente_debil, rangos_x)

    if rangos_x is None:
        r_flecha = envolvente.gobernante_flecha
        flecha_max = r_flecha.flecha_max if r_flecha is not None else 0.0
        c_flecha = r_flecha.combinacion if r_flecha is not None else None
        r_flecha_debil = envolvente_debil.gobernante_flecha
        flecha_debil_max = r_flecha_debil.flecha_max if r_flecha_debil is not None else 0.0
        c_flecha_debil = r_flecha_debil.combinacion if r_flecha_debil is not None else None
    else:
        flecha_max, c_flecha = _flecha_max_en_rango(envolvente, rangos_x)
        flecha_debil_max, c_flecha_debil = _flecha_max_en_rango(envolvente_debil, rangos_x)

    Pu_max, c_Pu, x_apoyo_gob, Mu_en_apoyo, Mu_en_apoyo_con_signo = \
        _reaccion_gobernante(envolvente, geo, apoyos_permitidos)

    # -- Referencia informativa: flexión con ala arriostrada continua (C.3.1.1) --
    # Sección EFECTIVA: SIMPLE usa el perfil aislado tal cual (comportamiento
    # original, sin cambios); ESPALDA_ESPALDA usa las variantes combinadas
    # (ver `seccion_efectiva.propiedades_efectivas_flexion_espalda_espalda` /
    # `seccion_efectiva_debil.propiedades_efectivas_flexion_debil_espalda_espalda`).
    es_armada = armado.tipo != TipoArmado.SIMPLE
    es_tubo = armado.tipo == TipoArmado.TUBO
    if armado.tipo == TipoArmado.SIMPLE:
        ef_sup = propiedades_efectivas_flexion(perfil, "superior")
        ef_inf = propiedades_efectivas_flexion(perfil, "inferior")
    elif es_tubo:
        ef_sup = propiedades_efectivas_flexion_tubo(perfil, "superior")
        ef_inf = propiedades_efectivas_flexion_tubo(perfil, "inferior")
    else:
        ef_sup = propiedades_efectivas_flexion_espalda_espalda(perfil, "superior", armado.separacion_almas)
        ef_inf = propiedades_efectivas_flexion_espalda_espalda(perfil, "inferior", armado.separacion_almas)
    mn_arriostrada_sup = resistencia_nominal_flexion_arriostrada(perfil, ef_sup)
    mn_arriostrada_inf = resistencia_nominal_flexion_arriostrada(perfil, ef_inf)

    # -- Sección efectiva del eje débil (para Mny, C.5.2) --
    if armado.tipo == TipoArmado.SIMPLE:
        ef_izq = propiedades_efectivas_flexion_debil(perfil, "izquierda")
        ef_der = propiedades_efectivas_flexion_debil(perfil, "derecha")
    elif es_tubo:
        ef_izq = propiedades_efectivas_flexion_debil_tubo(perfil, "izquierda")
        ef_der = propiedades_efectivas_flexion_debil_tubo(perfil, "derecha")
    else:
        ef_izq = propiedades_efectivas_flexion_debil_espalda_espalda(perfil, "izquierda", armado.separacion_almas)
        ef_der = propiedades_efectivas_flexion_debil_espalda_espalda(perfil, "derecha", armado.separacion_almas)

    # -- LTB gravedad (ala superior comprimida) --
    cfg_g = config.ltb_gravedad
    Lu_cm_default = geo.longitud_no_arriostrada * 100.0
    if cfg_g.metodo == "abulonada":
        if cfg_g.separacion_tornillos_cm is None:
            raise ValueError("ConfigLTBGravedad.metodo='abulonada' requiere separacion_tornillos_cm")
        if not es_armada:
            v_gravedad = verificar_ltb_ala_comprimida_abulonada(
                perfil, "superior", Mu=M_pos_max, separacion_tornillos=cfg_g.separacion_tornillos_cm,
                ky=cfg_g.ky, kt=cfg_g.kt, Cb=cfg_g.Cb, bruta=bruta, torsion=torsion,
            )
        elif es_tubo:
            L_abulonada = 2.0 * cfg_g.separacion_tornillos_cm
            v_gravedad = verificar_ltb_tubo(
                perfil, "superior", Mu=M_pos_max,
                ky=cfg_g.ky, Ly=L_abulonada, kt=cfg_g.kt, Lt=L_abulonada, Cb=cfg_g.Cb,
                articulo="CIRSOC 303 C.3.1.4 (aprox. built-up cerrado — ver advertencia)",
            )
        else:
            L_abulonada = 2.0 * cfg_g.separacion_tornillos_cm
            v_gravedad = verificar_ltb_armada(
                perfil, "superior", Mu=M_pos_max,
                ky=cfg_g.ky, Ly=L_abulonada, kt=cfg_g.kt, Lt=L_abulonada,
                armado=armado, Cb=cfg_g.Cb,
                articulo="CIRSOC 303 C.3.1.4 (aprox. built-up — ver advertencia)",
            )
    elif cfg_g.metodo == "general":
        ltb_g = _verificador_ltb_general(perfil, "superior", cfg_g, Lu_cm_default, armado, bruta, torsion)
        v_gravedad = ltb_g(M_pos_max, cfg_g.Cb)
        if cfg_g.Cb_calculado:
            v_gravedad = _ltb_con_Cb_por_segmento(envolvente, geo, rangos_x, +1, ltb_g) or v_gravedad
    else:
        raise ValueError(f"ConfigLTBGravedad.metodo inválido: {cfg_g.metodo!r} (usar 'abulonada'/'general')")

    # -- LTB succión (ala inferior comprimida) --
    cfg_s = config.ltb_succion
    limites_R = None
    if cfg_s.metodo == "factor_R":
        if es_armada:
            raise ValueError(
                "ConfigLTBSuccion.metodo='factor_R' (Tabla C.3-1) no está soportado para "
                "secciones ARMADAS en esta fase: la tabla está definida para un perfil "
                "C/Z simple, no para una sección compuesta. Usar metodo='general'."
            )
        limites_R = verificar_limites_R(perfil, luz_m=geo.separacion_porticos, geo=geo)
        v_succion = verificar_flexion_ala_traccionada_R(
            perfil, "inferior", Mu=M_neg_min,
            continua=cfg_s.continua, factor_r_aislacion=cfg_s.factor_r_aislacion,
            luz_m=geo.separacion_porticos, geo=geo,
        )
    elif cfg_s.metodo == "general":
        ltb_s = _verificador_ltb_general(perfil, "inferior", cfg_s, Lu_cm_default, armado, bruta, torsion)
        v_succion = ltb_s(M_neg_min, cfg_s.Cb)
        if cfg_s.Cb_calculado:
            v_succion = _ltb_con_Cb_por_segmento(envolvente, geo, rangos_x_succ, -1, ltb_s) or v_succion
    else:
        raise ValueError(f"ConfigLTBSuccion.metodo inválido: {cfg_s.metodo!r} (usar 'factor_R'/'general')")

    # -- Corte e interacción flexión-corte (C.3.2.1 + C.3.3) --
    v_corte = verificar_corte(perfil, Vu=V_max_abs)
    v_interaccion_grav = _flexion_corte_gobernante(
        envolvente, perfil, ef_sup, +1, rangos_x,
        nombre="Interacción flexión-corte (M+, ala SUP comprimida)",
    )
    v_interaccion_succ = _flexion_corte_gobernante(
        envolvente, perfil, ef_inf, -1, rangos_x_succ,
        nombre="Interacción flexión-corte (M−, ala INF comprimida)",
    )

    # -- Aplastamiento del alma + interacción flexión-aplastamiento (opcional) --
    # En el apoyo siempre hay solape constructivo (dos perfiles superpuestos),
    # cada uno con su espesor NOMINAL, resistiendo en paralelo. Pn no es
    # lineal en `t` (términos en t² y raíces de R/t, N/t, h/t), así que la
    # resistencia combinada se obtiene con `factor_capas=2.0` sobre el
    # perfil nominal — NUNCA duplicando `t` (eso subestima/sobrestima Pn del
    # lado no conservador; ver nota en `verif_aplastamiento.py`). El perfil
    # a doble espesor (`dominio.perfil_con_espesor_doble`) sigue siendo el
    # criterio correcto para rigidez (EI/J), no para esta resistencia.
    v_aplastamiento = None
    v_interaccion_aplastamiento = None
    limites_aplastamiento = None
    if config.apoyo is not None:
        ap = config.apoyo
        FACTOR_CAPAS_SOLAPE = 2.0
        perfil_ap = perfil_aplastamiento if perfil_aplastamiento is not None else perfil
        v_aplastamiento = verificar_aplastamiento(
            perfil_ap, Pu=Pu_max, N=ap.N_cm, union_apoyo=ap.union_apoyo,
            caso_carga=ap.caso_carga, posicion=ap.posicion, theta_grados=ap.theta_grados,
            factor_capas=FACTOR_CAPAS_SOLAPE,
        )
        limites_aplastamiento = verificar_limites_aplastamiento(
            perfil_ap, N=ap.N_cm, union_apoyo=ap.union_apoyo, caso_carga=ap.caso_carga,
            posicion=ap.posicion, theta_grados=ap.theta_grados,
        )
        Pn = resistencia_nominal_aplastamiento(
            perfil_ap, ap.N_cm, ap.union_apoyo, ap.caso_carga, ap.posicion, ap.theta_grados,
            factor_capas=FACTOR_CAPAS_SOLAPE,
        )
        phi_w = _fila_tabla(perfil_ap, ap.union_apoyo, ap.caso_carga, ap.posicion).phi_w
        # El ala comprimida en la sección del apoyo depende del signo REAL del
        # momento en ESA sección (Mu_en_apoyo_con_signo, misma convención que
        # toda la correa: M>0 -> ala superior comprimida) — no de comparar los
        # máximos GLOBALES de toda la correa (M_pos_max/M_neg_min), que pueden
        # ocurrir en otra combinación/sección distinta de la que gobierna la
        # reacción de apoyo (Fase C del plan de auditoría, corregido 2026-09-25).
        # Si Mu_en_apoyo_con_signo=0, cualquiera de las dos da el mismo Mnxo
        # solo si el perfil es simétrico; se toma 'superior' por defecto.
        ef_apoyo = ef_sup if Mu_en_apoyo_con_signo >= 0 else ef_inf
        v_interaccion_aplastamiento = verificar_interaccion_flexion_aplastamiento(
            perfil, ef_apoyo, Mu=Mu_en_apoyo, Pu=Pu_max, Pn=Pn, phi_w=phi_w,
        )

    # -- Servicio: flecha --
    v_flecha = verificar_flecha(L=geo.separacion_porticos, flecha_max=flecha_max,
                                 tipo_elemento=config.tipo_elemento_flecha)

    # -- Plano DÉBIL: corte (C.3.2.1 aplicado a las alas), flecha de servicio (reusada)
    # e interacción biaxial C.5.2.1-1 con Pu=0 (ver `_biaxial_gobernante`) --
    v_corte_debil = verificar_corte_debil(perfil, Vu=V_debil_max_abs)
    # En el plano débil las tillas son apoyo (ver `construir_malla_correa`,
    # `apoyos_en_tillas`): la luz entre apoyos de ese plano es Lu, no la
    # separación entre pórticos.
    v_flecha_debil = verificar_flecha(
        L=geo.longitud_no_arriostrada, flecha_max=flecha_debil_max,
        tipo_elemento=config.tipo_elemento_flecha, nombre="Flecha admisible — eje débil",
    )
    v_biaxial = _biaxial_gobernante(
        envolvente, envolvente_debil, perfil, ef_sup, ef_inf, ef_izq, ef_der, geo,
        rangos_x=rangos_x, filtrar_fuera_solapes=filtrar_succion_fuera_solapes,
        v_ltb_sup=v_gravedad, v_ltb_inf=v_succion)

    return ReporteCorrea(
        perfil=perfil, geo=geo, combinaciones=combinaciones, config=config,
        hipotesis=hipotesis,
        bruta=bruta, torsion=torsion,
        envolvente=envolvente,
        M_pos_max=M_pos_max, c_M_pos=c_M_pos,
        M_neg_min=M_neg_min, c_M_neg=c_M_neg,
        V_max_abs=V_max_abs, c_V=c_V,
        flecha_max=flecha_max, c_flecha=c_flecha,
        reaccion_max_abs=Pu_max, c_reaccion=c_Pu,
        x_apoyo_reaccion=x_apoyo_gob, Mu_en_apoyo=Mu_en_apoyo,
        envolvente_debil=envolvente_debil,
        My_pos_max=My_pos_max, c_My_pos=c_My_pos,
        My_neg_min=My_neg_min, c_My_neg=c_My_neg,
        V_debil_max_abs=V_debil_max_abs, c_V_debil=c_V_debil,
        flecha_debil_max=flecha_debil_max, c_flecha_debil=c_flecha_debil,
        mn_arriostrada_sup=mn_arriostrada_sup, mn_arriostrada_inf=mn_arriostrada_inf,
        v_gravedad=v_gravedad, v_succion=v_succion, v_corte=v_corte,
        v_interaccion_grav=v_interaccion_grav, v_interaccion_succ=v_interaccion_succ,
        v_flecha=v_flecha,
        v_corte_debil=v_corte_debil, v_flecha_debil=v_flecha_debil, v_biaxial=v_biaxial,
        v_aplastamiento=v_aplastamiento, v_interaccion_aplastamiento=v_interaccion_aplastamiento,
        limites_R=limites_R, limites_aplastamiento=limites_aplastamiento,
        limites_capitulo_b=verificar_limites_capitulo_b(perfil),
        armado=armado,
        x_M_pos=x_M_pos, x_M_neg=x_M_neg, x_V=x_V,
        rangos_x=rangos_x,
    )


def calcular_correa(
    perfil: PerfilCZ,
    geo: GeometriaPortico,
    hipotesis: list[HipotesisDeCarga],
    opciones: OpcionesCombinacion = OpcionesCombinacion(),
    config: ConfiguracionCorrea = ConfiguracionCorrea(),
    armado: ConfiguracionArmado = ConfiguracionArmado(),
) -> ReporteCorrea:
    """
    Corre el flujo completo (ver encabezado del módulo) y devuelve un
    `ReporteCorrea`. Mismo flujo que `demo.py`, reutilizable. UNA sola
    sección (`perfil`) en toda la correa — para el caso de dos secciones
    (vanos extremos más robustos que los intermedios), ver
    `calcular_correa_dos_secciones`.

    `armado`: `ConfiguracionArmado.SIMPLE` (default) = comportamiento
    original, un solo perfil. `ESPALDA_ESPALDA` = sección armada de dos
    perfiles idénticos a `perfil`, unidos alma con alma (ver
    `dominio.ConfiguracionArmado`, `geometria_seccion.tramos_espalda_espalda`)
    — las propiedades de sección (bruta, torsión, efectiva) y el LTB usan
    las variantes combinadas; corte y aplastamiento siguen evaluándose
    sobre `perfil` aislado (un canal), del lado conservador (subestima la
    capacidad real de dos almas).

    Nota sobre `EI_solape`: si `config.EI_solape` es `None` y la correa
    tiene `geo.solapes`, se AUTOCALCULA con el perfil a doble espesor
    (`dominio.perfil_con_espesor_doble`, suma de espesores del solape) —
    pasar `config.EI_solape` explícito solo si se necesita otro criterio.
    """
    if armado.tipo == TipoArmado.SIMPLE:
        bruta = propiedades_brutas(perfil)
        torsion = propiedades_torsion(perfil)
    elif armado.tipo == TipoArmado.TUBO:
        bruta = propiedades_brutas_tubo(perfil)
        torsion = propiedades_torsion_tubo(perfil)
    else:
        bruta = propiedades_brutas_espalda_espalda(perfil, armado.separacion_almas)
        torsion = propiedades_torsion_espalda_espalda(perfil, armado.separacion_almas)

    combinaciones = generar_todas(hipotesis, geo, opciones)

    EI_normal, EI_solape, EI_debil, EI_debil_solape = _EI_normal_y_solape(
        perfil, bruta, geo, config.EI_solape, config.EI_debil_solape)

    envolvente = envolvente_correa(combinaciones, geo, EI_normal, EI_solape, plano="fuerte")
    envolvente_debil = envolvente_correa(combinaciones, geo, EI_debil, EI_debil_solape, plano="debil")

    return _construir_reporte(perfil, geo, combinaciones, config, bruta, torsion,
                               envolvente, envolvente_debil, hipotesis, armado=armado)


@dataclass
class ReporteCorreaDosSecciones:
    """
    Resultado de `calcular_correa_dos_secciones`: un `ReporteCorrea`
    COMPLETO por cada tipo de vano, cada uno verificado únicamente contra
    las solicitaciones (M/V/flecha/reacción) que ocurren en SUS propios
    tramos — ver `_rangos_x_vano`/`_apoyos_de_vano`. Ambos comparten la
    MISMA malla resuelta (la rigidez de cada vano ya se distinguió al
    armarla), así que las solicitaciones de un vano tienen en cuenta el
    efecto de la sección del vano vecino sobre el diagrama de momentos.
    """
    extremo: ReporteCorrea
    intermedio: ReporteCorrea | None   # None si geo.n_luces <= 2 (no hay vano intermedio)

    @property
    def verifica_global(self) -> bool:
        return self.extremo.verifica_global and (
            self.intermedio is None or self.intermedio.verifica_global)


def calcular_correa_dos_secciones(
    perfil_extremo: PerfilCZ,
    perfil_intermedio: PerfilCZ,
    geo: GeometriaPortico,
    hipotesis: list[HipotesisDeCarga],
    opciones: OpcionesCombinacion = OpcionesCombinacion(),
    config: ConfiguracionCorrea = ConfiguracionCorrea(),
) -> ReporteCorreaDosSecciones:
    """
    Correa continua con DOS secciones: `perfil_extremo` en los dos vanos
    extremos (el primero y el último — siempre los más solicitados) y
    `perfil_intermedio` en el resto. Con `geo.n_luces<=2` no hay vanos
    intermedios (ambos tramos son extremos): `perfil_intermedio` se ignora
    y el resultado equivale a `calcular_correa(perfil_extremo, ...)`.

    Se resuelve UNA sola malla (una sola `EnvolventeCorrea` por plano, con
    la EI de cada vano ya distinguida) y sobre ella se arma un
    `ReporteCorrea` completo por sección, cada uno mirando solo sus
    propios tramos (`_rangos_x_vano`/`_apoyos_de_vano`) — así el reporte
    de cada sección no se contamina con las solicitaciones (mayores) del
    otro tramo.

    Nota sobre `EI_solape` (mismo criterio en las dos secciones, ver
    respuesta del usuario en la conversación de diseño): la rigidez del
    solape SIEMPRE se calcula a partir de `perfil_extremo` (la sección más
    solicitada) a doble espesor — es la aproximación adoptada, no un
    promedio ni la suma real de dos perfiles distintos.
    """
    bruta_extremo = propiedades_brutas(perfil_extremo)
    torsion_extremo = propiedades_torsion(perfil_extremo)

    hay_intermedio = geo.n_luces > 2
    perfil_intermedio_ef = perfil_intermedio if hay_intermedio else perfil_extremo
    bruta_intermedio = propiedades_brutas(perfil_intermedio_ef)
    torsion_intermedio = propiedades_torsion(perfil_intermedio_ef)

    combinaciones = generar_todas(hipotesis, geo, opciones)

    EI_extremo, EI_solape, EI_debil_extremo, EI_debil_solape = _EI_normal_y_solape(
        perfil_extremo, bruta_extremo, geo, config.EI_solape, config.EI_debil_solape)
    EI_intermedio = perfil_intermedio_ef.acero.E * bruta_intermedio.Ix * 1e-4
    EI_debil_intermedio = perfil_intermedio_ef.acero.E * bruta_intermedio.Iy * 1e-4

    envolvente = envolvente_correa(combinaciones, geo, EI_extremo, EI_solape, plano="fuerte",
                                    EI_intermedio=EI_intermedio)
    envolvente_debil = envolvente_correa(combinaciones, geo, EI_debil_extremo, EI_debil_solape,
                                          plano="debil", EI_intermedio=EI_debil_intermedio)

    reporte_extremo = _construir_reporte(
        perfil_extremo, geo, combinaciones, config, bruta_extremo, torsion_extremo,
        envolvente, envolvente_debil, hipotesis,
        rangos_x=_rangos_x_vano(geo, "extremo"), apoyos_permitidos=_apoyos_de_vano(geo, "extremo"))

    reporte_intermedio = None
    if hay_intermedio:
        reporte_intermedio = _construir_reporte(
            perfil_intermedio, geo, combinaciones, config, bruta_intermedio, torsion_intermedio,
            envolvente, envolvente_debil, hipotesis,
            rangos_x=_rangos_x_vano(geo, "intermedio"), apoyos_permitidos=_apoyos_de_vano(geo, "intermedio"))

    return ReporteCorreaDosSecciones(extremo=reporte_extremo, intermedio=reporte_intermedio)


@dataclass
class ReporteCorreaVerificacionEmpalmes:
    """
    Resultado de `calcular_correa_verificacion_empalmes`: DOS `ReporteCorrea`
    COMPLETOS sobre la MISMA correa física (misma malla, mismo `EI_solape`)
    — uno para el TRAMO CON EMPALME (zona de solape junto a los apoyos con
    `Solape` en `geo.solapes`, verificado con el perfil a DOBLE espesor
    contra las solicitaciones que ocurren DENTRO de esa zona) y otro para
    el TRAMO SIN EMPALME (el resto de la correa, perfil simple).

    Motivo: el motor ya modela la mayor rigidez EI del solape (atrae más
    momento hacia esa zona, "efecto cartela", ver nota en
    `viga_continua.py`), y hasta ahora esa zona se EXCLUÍA de la
    verificación de resistencia del perfil simple (`_rangos_x_fuera_solapes`)
    sin que nada comprobara si el perfil doblado realmente soporta el
    momento mayor que sí ve — este reporte cierra ese hueco.
    """
    con_empalme: ReporteCorrea
    sin_empalme: ReporteCorrea

    @property
    def verifica_global(self) -> bool:
        return self.con_empalme.verifica_global and self.sin_empalme.verifica_global


def calcular_correa_verificacion_empalmes(
    perfil: PerfilCZ,
    geo: GeometriaPortico,
    hipotesis: list[HipotesisDeCarga],
    opciones: OpcionesCombinacion = OpcionesCombinacion(),
    config: ConfiguracionCorrea = ConfiguracionCorrea(),
) -> ReporteCorreaVerificacionEmpalmes:
    """
    Correa Z continua con empalmes: verifica POR SEPARADO el tramo CON
    empalme (zona de solape, con el perfil a DOBLE espesor —
    `perfil_con_espesor_doble`, mismo criterio ya usado para `EI_solape`)
    y el tramo SIN empalme (el resto de la correa, `perfil` simple).
    Requiere `geo.solapes` no vacío (`ValueError` si no hay).

    Se resuelve UNA sola malla (una sola `EnvolventeCorrea` por plano, con
    la EI de la zona de solape ya distinguida) y sobre ella se arman los
    dos `ReporteCorrea`, cada uno restringido a su propia zona
    (`_rangos_x_dentro_solapes`/`_rangos_x_fuera_solapes`,
    `_apoyos_de_solape`) — mismo patrón que `calcular_correa_dos_secciones`
    (extremo/intermedio), pero separando por zona de empalme en vez de por
    vano. El reporte del tramo con empalme pasa
    `filtrar_succion_fuera_solapes=False` a `_construir_reporte` (ver esa
    función): ahí el perfil YA es el doblado y `rangos_x` ya está
    restringido a DENTRO del solape, así que la búsqueda de M- y de los
    picos biaxiales debe mirar justo esa zona, no excluirla. Para
    aplastamiento se pasa además `perfil_aplastamiento=perfil` (el perfil
    NOMINAL, no el doblado): Pn no es lineal en `t`, así que la resistencia
    de las dos chapas superpuestas del solape se combina escalando
    Pn(t_nominal) por `factor_capas=2.0` dentro de `_construir_reporte`, no
    duplicando `t` (ver nota en `verif_aplastamiento.py`).
    """
    if not geo.solapes:
        raise ValueError("calcular_correa_verificacion_empalmes requiere geo.solapes no vacío")

    bruta = propiedades_brutas(perfil)
    torsion = propiedades_torsion(perfil)

    perfil_doble = perfil_con_espesor_doble(perfil)
    # J de las dos chapas superpuestas = 2·J(t) (chapas independientes, no una
    # sección monolítica): con t duplicado, J=(1/3)ΣL·t³ crecería ×8 y
    # sobrestimaría σt (C.3.1.2.1-9) del lado no conservador. A/Ix/Iy sí
    # escalan ~linealmente con t y quedan como están.
    bruta_doble = replace(propiedades_brutas(perfil_doble), J=2.0 * bruta.J)
    torsion_doble = propiedades_torsion(perfil_doble)

    combinaciones = generar_todas(hipotesis, geo, opciones)

    EI_normal, EI_solape, EI_debil, EI_debil_solape = _EI_normal_y_solape(
        perfil, bruta, geo, config.EI_solape, config.EI_debil_solape)

    envolvente = envolvente_correa(combinaciones, geo, EI_normal, EI_solape, plano="fuerte")
    envolvente_debil = envolvente_correa(combinaciones, geo, EI_debil, EI_debil_solape, plano="debil")

    reporte_con_empalme = _construir_reporte(
        perfil_doble, geo, combinaciones, config, bruta_doble, torsion_doble,
        envolvente, envolvente_debil, hipotesis,
        rangos_x=_rangos_x_dentro_solapes(geo), apoyos_permitidos=_apoyos_de_solape(geo, con_solape=True),
        filtrar_succion_fuera_solapes=False, perfil_aplastamiento=perfil)

    reporte_sin_empalme = _construir_reporte(
        perfil, geo, combinaciones, config, bruta, torsion,
        envolvente, envolvente_debil, hipotesis,
        rangos_x=_rangos_x_fuera_solapes(geo), apoyos_permitidos=_apoyos_de_solape(geo, con_solape=False),
        filtrar_succion_fuera_solapes=True)

    return ReporteCorreaVerificacionEmpalmes(con_empalme=reporte_con_empalme, sin_empalme=reporte_sin_empalme)
