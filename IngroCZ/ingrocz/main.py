"""
Cálculo completo de una correa: `calcular_correa()` y sus dos variantes.

    hipótesis → combinaciones (`cargas.py`) → viga continua en los dos planos
    (`analisis_correa.py`) → verificaciones de resistencia y servicio (`verif_*.py`) →
    `ReporteCorrea`, que conserva qué combinación y qué punto gobiernan cada valor.

Las tres entradas arman el mismo reporte sobre distintas zonas de la correa:
  - `calcular_correa`: una sección en toda la correa (simple, espalda con espalda o tubo);
  - `calcular_correa_dos_secciones`: C continua con los vanos extremos más robustos;
  - `calcular_correa_verificacion_empalmes`: continua con solapes; un reporte para la zona
    de empalme (dos perfiles superpuestos) y otro para el resto.

Las decisiones de detalle constructivo que el reglamento deja en manos del proyectista
(qué artículo de pandeo lateral-torsional vale en cada sentido de flexión, cómo es el
apoyo) son datos: `ConfiguracionCorrea`.

Alcance: flexión en los dos planos, sin esfuerzo axial.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np

from .analisis_correa import EnvolventeCorrea, envolvente_correa
from .cargas import generar_todas
from .dominio import (
    Combinacion,
    ConfiguracionArmado,
    GeometriaPortico,
    HipotesisDeCarga,
    OpcionesCombinacion,
    PerfilCZ,
    PropiedadesBrutas,
    ResultadoVerificacion,
)
from .geometria_seccion import LimitesCapituloB, verificar_limites_capitulo_b
from .seccion_calculo import SeccionCalculo
from .torsion_seccion import PropiedadesTorsion
from .verif_aplastamiento import (
    THETA_APOYO_GRADOS,
    LimitesAplastamiento,
    phi_w,
    resistencia_nominal_aplastamiento,
    verificar_aplastamiento,
    verificar_limites_aplastamiento,
)
from .verif_corte import PHI_V, resistencia_nominal_corte, verificar_corte, verificar_corte_debil
from .verif_flecha import verificar_flecha
from .verif_flexion import (
    PHI_B_ALA_RIGIDIZADA,
    resistencia_nominal_flexion,
    resistencia_nominal_flexion_debil,
)
from .verif_interacciones import (
    lado_debil_critico,
    verificar_interaccion_biaxial,
    verificar_interaccion_flexion_aplastamiento,
    verificar_interaccion_flexion_corte,
)
from .verif_ltb import (
    LimitesR,
    verificar_flexion_ala_traccionada_R,
    verificar_limites_R,
    verificar_ltb,
    verificar_ltb_ala_comprimida_abulonada,
)
from .zonas import (
    Rangos,
    apoyos_con_solape,
    apoyos_de_vano,
    en_rangos,
    interseccion,
    rangos_de_vano,
    rangos_fuera_de_solapes,
    segmentos_no_arriostrados,
    zonas_de_solape,
)


# ===========================================================================
#  CONFIGURACIÓN — decisiones de detalle constructivo
# ===========================================================================
@dataclass(frozen=True)
class _ConfigLTB:
    """Datos del método 'general' (C.3.1.2.1). `Ly_cm`/`Lt_cm`: longitudes no
    arriostradas; `None` = la separación entre tillas. `Cb_calculado`: Cb del diagrama de
    momentos de cada segmento entre arriostramientos, en vez del valor fijo `Cb`."""
    Ly_cm: float | None = None
    Lt_cm: float | None = None
    ky: float = 1.0
    kt: float = 1.0
    Cb: float = 1.0
    Cb_calculado: bool = False


@dataclass(frozen=True)
class ConfigLTBGravedad(_ConfigLTB):
    """
    Pandeo lateral-torsional con el ala SUPERIOR comprimida (ver `verif_ltb.py`).

    metodo: 'abulonada' (C.3.1.4: ala atornillada a la cubierta, el caso normal; requiere
    `separacion_tornillos_cm`) o 'general' (C.3.1.2.1: ala libre entre tillas).
    """
    metodo: str = "abulonada"
    separacion_tornillos_cm: float | None = None

    def __post_init__(self):
        if self.metodo not in ("abulonada", "general"):
            raise ValueError(f"ConfigLTBGravedad.metodo inválido: {self.metodo!r} (usar 'abulonada'/'general')")
        if self.metodo == "abulonada" and not self.separacion_tornillos_cm:
            raise ValueError("ConfigLTBGravedad.metodo='abulonada' requiere separacion_tornillos_cm")


@dataclass(frozen=True)
class ConfigLTBSuccion(_ConfigLTB):
    """
    Pandeo lateral-torsional con el ala INFERIOR (libre) comprimida.

    metodo: 'factor_R' (C.3.1.3: ala superior traccionada fija a la cubierta; `continua`
    elige el R de correa continua) o 'general' (C.3.1.2.1).
    """
    metodo: str = "factor_R"
    continua: bool = False

    def __post_init__(self):
        if self.metodo not in ("factor_R", "general"):
            raise ValueError(f"ConfigLTBSuccion.metodo inválido: {self.metodo!r} (usar 'factor_R'/'general')")


@dataclass(frozen=True)
class ConfigApoyo:
    """
    Detalle del apoyo, para aplastamiento del alma (C.3.4.1) y su interacción con flexión
    (C.3.5). Ver `verif_aplastamiento.py`.

    posicion: 'automatica' (los apoyos de los extremos de la correa son «extrema» y los
    demás «interior»), o 'extrema'/'interior' para todos. Corresponde forzar 'interior'
    cuando la correa sigue más allá del último apoyo al menos 1,5·h.
    """
    N_cm: float
    union_apoyo: str
    caso_carga: str
    posicion: str = "automatica"
    theta_grados: float = THETA_APOYO_GRADOS

    def __post_init__(self):
        if self.posicion not in ("automatica", "extrema", "interior"):
            raise ValueError(f"posicion inválida: {self.posicion!r} (usar 'automatica'/'extrema'/'interior')")

    def posicion_en(self, apoyo: int, n_luces: int) -> str:
        if self.posicion != "automatica":
            return self.posicion
        return "extrema" if apoyo in (0, n_luces) else "interior"

    def datos(self, apoyo: int, n_luces: int) -> dict:
        """Argumentos de las funciones de `verif_aplastamiento` para ese apoyo."""
        return dict(N=self.N_cm, union_apoyo=self.union_apoyo, caso_carga=self.caso_carga,
                    posicion=self.posicion_en(apoyo, n_luces), theta_grados=self.theta_grados)


_GRAVEDAD_GENERAL = ConfigLTBGravedad(metodo="general")


@dataclass(frozen=True)
class ConfiguracionCorrea:
    """
    tipo_elemento_flecha : "cubierta", "lateral" o "entrepiso": fija el límite de flecha.
    denominador_flecha   : límite propio L/n (`None` = según el tipo).
    apoyo                : `None` = no se verifica el aplastamiento.
    EI_solape, EI_debil_solape : rigidez de la zona de empalme [kN·m²] (`None` = la de los
                           dos perfiles superpuestos).
    """
    ltb_gravedad: ConfigLTBGravedad = _GRAVEDAD_GENERAL
    ltb_succion: ConfigLTBSuccion = field(default_factory=ConfigLTBSuccion)
    tipo_elemento_flecha: str = "cubierta"
    denominador_flecha: float | None = None
    apoyo: ConfigApoyo | None = None
    EI_solape: float | None = None
    EI_debil_solape: float | None = None


# ===========================================================================
#  REPORTE
# ===========================================================================
@dataclass
class ReporteCorrea:
    """
    Resultado de una sección en su zona de la correa. Cada solicitación guarda la
    combinación (`c_…`) y la posición (`x_…`, sobre la correa completa) donde ocurre;
    `None` si en esa zona no hay solicitación de ese tipo.
    """
    # Entrada
    seccion: SeccionCalculo
    geo: GeometriaPortico
    hipotesis: list[HipotesisDeCarga]
    combinaciones: list[Combinacion]
    config: ConfiguracionCorrea
    rangos_x: Rangos | None              # zona que cubre este reporte (`None` = toda la correa)

    # Plano fuerte. M en kN·m, V y reacciones en kN, flecha en m
    envolvente: EnvolventeCorrea
    M_pos_max: float                     # comprime el ala superior
    c_M_pos: Combinacion | None
    x_M_pos: float | None
    M_neg_min: float                     # negativo: comprime el ala inferior
    c_M_neg: Combinacion | None
    x_M_neg: float | None
    V_max_abs: float
    c_V: Combinacion | None
    x_V: float | None
    flecha_max: float
    c_flecha: Combinacion | None
    reaccion_max_abs: float              # la mayor reacción que comprime el ala contra el apoyo
    c_reaccion: Combinacion | None
    x_apoyo_reaccion: float | None
    Mu_en_apoyo: float                   # |M| en ese apoyo y esa combinación

    # Plano débil (máximos por separado; los concurrentes con el plano fuerte, en `v_biaxial`)
    envolvente_debil: EnvolventeCorrea
    My_pos_max: float
    c_My_pos: Combinacion | None
    My_neg_min: float
    c_My_neg: Combinacion | None
    V_debil_max_abs: float
    c_V_debil: Combinacion | None
    flecha_debil_max: float
    c_flecha_debil: Combinacion | None

    # Referencia: flexión con el ala arriostrada en forma continua (C.3.1.1) [kN·m]
    mn_arriostrada_sup: float
    mn_arriostrada_inf: float

    # Verificaciones
    v_gravedad: ResultadoVerificacion    # C.3.1.4 o C.3.1.2.1, ala superior
    v_succion: ResultadoVerificacion     # C.3.1.3 o C.3.1.2.1, ala inferior
    v_corte: ResultadoVerificacion       # C.3.2.1
    v_interaccion_grav: ResultadoVerificacion   # C.3.3
    v_interaccion_succ: ResultadoVerificacion   # C.3.3
    v_flecha: ResultadoVerificacion
    v_corte_debil: ResultadoVerificacion
    v_flecha_debil: ResultadoVerificacion
    v_biaxial: ResultadoVerificacion            # C.5.2.1-1 con Pu = 0
    v_aplastamiento: ResultadoVerificacion | None              # C.3.4.1 (`None` sin `ConfigApoyo`)
    v_interaccion_aplastamiento: ResultadoVerificacion | None  # C.3.5 (ídem)

    # Límites de aplicabilidad de los métodos: advierten, no bloquean
    limites_capitulo_b: LimitesCapituloB
    limites_R: LimitesR | None                  # solo con el método 'factor_R'
    limites_aplastamiento: LimitesAplastamiento | None
    avisos: list[str] = field(default_factory=list)

    @property
    def perfil(self) -> PerfilCZ:
        return self.seccion.perfil

    @property
    def armado(self) -> ConfiguracionArmado:
        return self.seccion.armado

    @property
    def bruta(self) -> PropiedadesBrutas:
        """De UNA sección (en el empalme hay `seccion.capas` superpuestas)."""
        return self.seccion.bruta

    @property
    def torsion(self) -> PropiedadesTorsion:
        return self.seccion.torsion

    @property
    def verificaciones_normativas(self) -> list[ResultadoVerificacion]:
        vs = [self.v_gravedad, self.v_succion, self.v_corte, self.v_interaccion_grav,
              self.v_interaccion_succ, self.v_flecha, self.v_corte_debil, self.v_flecha_debil,
              self.v_biaxial, self.v_aplastamiento, self.v_interaccion_aplastamiento]
        return [v for v in vs if v is not None]

    @property
    def gobernante(self) -> ResultadoVerificacion:
        """La verificación con mayor aprovechamiento."""
        return max(self.verificaciones_normativas, key=lambda v: v.ratio)

    @property
    def ratio_max_global(self) -> float:
        return self.gobernante.ratio

    @property
    def verifica_global(self) -> bool:
        return all(v.verifica for v in self.verificaciones_normativas)

    @property
    def advertencias_limites(self) -> list[str]:
        """Límites de aplicabilidad que no se cumplen y avisos del cálculo. Se muestran
        siempre, en pantalla y en la memoria."""
        avisos: list[str] = []
        L = self.limites_capitulo_b
        fuera = [texto for texto, ok in (
            ("ala/t ≤ 60", L.esbeltez_ala_ok), ("ala inferior/t ≤ 60", L.ala2_ok),
            ("alma/t ≤ 500 (B.1.1)", L.esbeltez_alma_b11_ok), ("alma/t ≤ 200 (B.1.2)", L.esbeltez_alma_b12_ok),
        ) if not ok]
        if fuera:
            avisos.append("El perfil está fuera de los límites de esbeltez del Capítulo B (ancho efectivo): "
                          f"no cumple {', '.join(fuera)}.")
        if self.limites_R is not None and not self.limites_R.todas_ok:
            avisos.append("No se cumplen todas las condiciones geométricas del factor R (C.3.1.3): "
                          "ver las notas de la verificación del ala inferior (M−).")
        if self.limites_aplastamiento is not None and not self.limites_aplastamiento.todas_ok:
            avisos.append("El apoyo está fuera de los límites de validez de aplastamiento del alma (C.3.4.1): "
                          "ver las notas de esa verificación.")
        return avisos + self.avisos


# ===========================================================================
#  SOLICITACIONES ÚLTIMAS EN LA ZONA DE UN REPORTE
# ===========================================================================
class _Ultimas:
    """Combinaciones últimas en matrices [combinación, punto]. Los dos planos comparten
    la malla y las combinaciones, así que se pueden combinar elemento a elemento."""

    def __init__(self, fuerte: EnvolventeCorrea, debil: EnvolventeCorrea, rangos: Rangos | None):
        f, d = fuerte.ultimas, debil.ultimas
        self.combinaciones = [r.combinacion for r in f]
        self.x = f[0].resultado.x
        self.en_zona = en_rangos(self.x, rangos)
        self.M, self.V = np.array([r.resultado.M for r in f]), np.array([r.resultado.V for r in f])
        self.My, self.Vy = np.array([r.resultado.M for r in d]), np.array([r.resultado.V for r in d])
        self.reacciones = np.array([r.resultado.reacciones for r in f])

    def peor(self, valores: np.ndarray) -> tuple[int, int] | None:
        """(combinación, punto) del mayor `valores` > 0 dentro de la zona."""
        v = np.where(self.en_zona, valores, 0.0)
        i, j = np.unravel_index(int(np.argmax(v)), v.shape)
        return (int(i), int(j)) if v[i, j] > 0 else None

    def maximo(self, valores: np.ndarray) -> tuple[float, Combinacion | None, float | None]:
        donde = self.peor(valores)
        if donde is None:
            return 0.0, None, None
        return float(valores[donde]), self.combinaciones[donde[0]], float(self.x[donde[1]])

    def ubicar(self, v: ResultadoVerificacion, donde: tuple[int, int], detalle: str = "") -> ResultadoVerificacion:
        """Agrega a las notas la sección y la combinación verificadas."""
        return replace(v, notas=f"{v.notas.rstrip('.')}; sección x={self.x[donde[1]]:.3f} m, combinación "
                                f"{self.combinaciones[donde[0]].nombre}{detalle}")


def _flecha_maxima(envolvente: EnvolventeCorrea, rangos: Rangos | None) -> tuple[float, Combinacion | None]:
    """Mayor |flecha| entre las combinaciones de SERVICIO, dentro de `rangos`."""
    mejor, c = 0.0, None
    for r in envolvente.servicio:
        flecha = float(np.max(np.abs(r.resultado.v_diag[en_rangos(r.resultado.x, rangos)]), initial=0.0))
        if flecha > mejor:
            mejor, c = flecha, r.combinacion
    return mejor, c


# ===========================================================================
#  PANDEO LATERAL-TORSIONAL
# ===========================================================================
def coeficiente_Cb(M: np.ndarray, x: np.ndarray) -> np.ndarray:
    """
    Cb = 12,5·Mmáx / (2,5·Mmáx + 3·MA + 4·MB + 3·MC) (CIRSOC 303 C.3.1.2.1), con |M| a lo
    largo de un segmento no arriostrado: Mmáx el máximo y MA, MB, MC en los cuartos.
    `M`: un diagrama en los puntos `x`, o uno por fila. Vale 1,0 si no hay momento.
    """
    Mabs = np.abs(M)
    Mmax = Mabs.max(axis=-1)

    def en(fraccion: float) -> np.ndarray:
        xq = x[0] + fraccion * (x[-1] - x[0])
        j = int(np.searchsorted(x, xq, side="right"))
        w = (xq - x[j - 1]) / (x[j] - x[j - 1])
        return (1.0 - w) * Mabs[..., j - 1] + w * Mabs[..., j]

    denominador = 2.5 * Mmax + 3.0 * en(0.25) + 4.0 * en(0.5) + 3.0 * en(0.75)
    hay_momento = Mmax > 1e-12
    return np.where(hay_momento, 12.5 * Mmax / np.where(hay_momento, denominador, 1.0), 1.0)


class _PandeoLateral:
    """
    Resistencia de diseño φb·Mn del ala `lado` comprimida, en cada punto de cada
    combinación (`capacidad`, igual forma que `u.M`).

    Solo depende del punto con `Cb_calculado`: ahí cada segmento entre arriostramientos
    tiene el Cb de su propio diagrama, redondeado hacia abajo a 0,01; en el punto común a
    dos segmentos vale el menor.
    """

    def __init__(self, seccion: SeccionCalculo, lado: str, cfg: ConfigLTBGravedad | ConfigLTBSuccion,
                 geo: GeometriaPortico, u: _Ultimas):
        self._seccion, self._lado, self._cfg, self._geo, self._u = seccion, lado, cfg, geo, u
        self._por_Cb: dict[float, float] = {}
        self._segmento: np.ndarray | None = None
        self._segmentos = segmentos_no_arriostrados(geo)
        self.Cb = np.full(u.M.shape, cfg.Cb)
        self.capacidad = np.full(u.M.shape, self._capacidad(cfg.Cb))
        if cfg.metodo == "general" and cfg.Cb_calculado:
            self._calcular_Cb()

    def verificar(self, Mu: float, Cb: float) -> ResultadoVerificacion:
        s, lado, cfg, geo = self._seccion, self._lado, self._cfg, self._geo
        if cfg.metodo == "abulonada":
            return verificar_ltb_ala_comprimida_abulonada(
                s, lado, Mu, separacion_tornillos=cfg.separacion_tornillos_cm, ky=cfg.ky, kt=cfg.kt, Cb=Cb)
        if cfg.metodo == "factor_R":
            return verificar_flexion_ala_traccionada_R(
                s, lado, Mu, continua=cfg.continua, luz_m=geo.separacion_porticos, geo=geo)
        Lu = geo.longitud_no_arriostrada * 100.0
        return verificar_ltb(s, lado, Mu, ky=cfg.ky, Ly=cfg.Ly_cm or Lu, kt=cfg.kt, Lt=cfg.Lt_cm or Lu, Cb=Cb)

    def _capacidad(self, Cb: float) -> float:
        if Cb not in self._por_Cb:
            self._por_Cb[Cb] = self.verificar(0.0, Cb).capacidad
        return self._por_Cb[Cb]

    def _calcular_Cb(self) -> None:
        x, M = self._u.x, self._u.M
        self.capacidad[:] = np.inf
        self._segmento = np.zeros(M.shape, dtype=int)
        for k, segmento in enumerate(self._segmentos):
            j = np.flatnonzero(en_rangos(x, [segmento]))
            Cb = np.floor(coeficiente_Cb(M[:, j], x[j]) * 100.0 + 1e-6) / 100.0
            capacidad = np.array([self._capacidad(float(c)) for c in Cb])
            menor = capacidad[:, None] < self.capacidad[:, j]
            for matriz, valor in ((self.capacidad, capacidad[:, None]), (self.Cb, Cb[:, None]), (self._segmento, k)):
                matriz[:, j] = np.where(menor, valor, matriz[:, j])

    def gobernante(self) -> ResultadoVerificacion:
        """La verificación en el punto de mayor M/(φb·Mn) de la zona del reporte."""
        u, signo = self._u, 1.0 if self._lado == "superior" else -1.0
        donde = u.peor(signo * u.M / np.maximum(self.capacidad, 1e-12))
        if donde is None:
            return self.verificar(0.0, self._cfg.Cb)
        v = self.verificar(float(u.M[donde]), float(self.Cb[donde]))
        if self._segmento is None:
            return v
        a, b = self._segmentos[self._segmento[donde]]
        return replace(v, notas=f"{v.notas}; Cb calculado del diagrama de momentos en el segmento no arriostrado "
                                f"x=[{a:.2f}, {b:.2f}] m, combinación {u.combinaciones[donde[0]].nombre}")


# ===========================================================================
#  INTERACCIONES Y APOYOS
# ===========================================================================
def _flexion_corte_gobernante(seccion: SeccionCalculo, u: _Ultimas, lado: str, nombre: str) -> ResultadoVerificacion:
    """C.3.3 con Mu y Vu CONCURRENTES (misma combinación y misma sección), en el punto más
    exigido de los que comprimen el ala `lado`."""
    signo = 1.0 if lado == "superior" else -1.0
    Md = PHI_B_ALA_RIGIDIZADA * resistencia_nominal_flexion(seccion, lado)
    Vd = PHI_V * resistencia_nominal_corte(seccion)
    donde = u.peor(np.where(signo * u.M >= 0, (u.M / Md) ** 2 + (u.V / Vd) ** 2, 0.0))
    if donde is None:
        return verificar_interaccion_flexion_corte(seccion, lado, Mu=0.0, Vu=0.0, nombre=nombre)
    Mu, Vu = float(u.M[donde]), float(u.V[donde])
    return u.ubicar(verificar_interaccion_flexion_corte(seccion, lado, Mu=Mu, Vu=Vu, nombre=nombre), donde,
                    f" (Mu={abs(Mu):.3f} kN·m y Vu={abs(Vu):.3f} kN concurrentes)")


def _biaxial_gobernante(seccion: SeccionCalculo, u: _Ultimas, sup: _PandeoLateral, inf: _PandeoLateral,
                        v_sup: ResultadoVerificacion, v_inf: ResultadoVerificacion) -> ResultadoVerificacion:
    """C.5.2.1-1 (Pu = 0) con Mux y Muy CONCURRENTES, en el punto más exigido. En cada uno
    la resistencia del eje fuerte es la menor entre C.3.1.1 y el pandeo lateral-torsional
    de ESE punto."""
    phi = PHI_B_ALA_RIGIDIZADA
    Mdx_sup = np.minimum(sup.capacidad, phi * resistencia_nominal_flexion(seccion, "superior"))
    Mdx_inf = np.minimum(inf.capacidad, phi * resistencia_nominal_flexion(seccion, "inferior"))
    Mdx = np.maximum(np.where(u.M >= 0, Mdx_sup, Mdx_inf), 1e-12)
    Mdy = phi * resistencia_nominal_flexion_debil(seccion, lado_debil_critico(seccion))
    donde = u.peor(np.abs(u.M) / Mdx + np.abs(u.My) / Mdy)
    if donde is None:
        return verificar_interaccion_biaxial(seccion, "superior", Mux=0.0, Muy=0.0)
    Mux, Muy = float(u.M[donde]), float(u.My[donde])
    lado, pandeo, v = ("superior", sup, v_sup) if Mux >= 0 else ("inferior", inf, v_inf)
    return u.ubicar(verificar_interaccion_biaxial(
        seccion, lado, Mux=Mux, Muy=Muy, Mdx_ltb=float(pandeo.capacidad[donde]), articulo_ltb=v.articulo), donde)


@dataclass
class _EnApoyos:
    """Resultado de `_verificar_apoyos`."""
    aplastamiento: ResultadoVerificacion
    interaccion: ResultadoVerificacion
    limites: LimitesAplastamiento


def _verificar_apoyos(seccion: SeccionCalculo, geo: GeometriaPortico, u: _Ultimas, apoyo: ConfigApoyo,
                      apoyos: list[int]) -> _EnApoyos:
    """
    Aplastamiento del alma (C.3.4.1) e interacción con flexión (C.3.5) en TODOS los
    `apoyos` y combinaciones; se informa el peor de cada una, que puede no ser el de mayor
    reacción: un apoyo extremo resiste bastante menos que uno interior.

    Solo aplasta el alma la reacción que comprime el ala contra el apoyo: la de
    levantamiento tira de la unión. Donde hay solape resisten dos secciones superpuestas.
    """
    n, con_solape = geo.n_luces, apoyos_con_solape(geo)
    secciones = {a: seccion.superpuesta(2 if a in con_solape else 1) for a in apoyos}
    P = u.reacciones[:, apoyos]
    P = np.where(P > 1e-9, P, 0.0)                     # sin el ruido numérico de una reacción nula
    nodo = [int(np.argmin(np.abs(u.x - a * geo.separacion_porticos))) for a in apoyos]
    M = u.M[:, nodo]
    Pd = np.array([phi_w(seccion.perfil, apoyo.union_apoyo, apoyo.caso_carga, apoyo.posicion_en(a, n))
                   * resistencia_nominal_aplastamiento(secciones[a], **apoyo.datos(a, n)) for a in apoyos])
    Md = {lado: PHI_B_ALA_RIGIDIZADA * np.array([resistencia_nominal_flexion(secciones[a], lado) for a in apoyos])
          for lado in ("superior", "inferior")}
    ratio_P = P / np.maximum(Pd, 1e-12)
    ratio_M = np.abs(M) / np.where(M >= 0, Md["superior"], Md["inferior"])

    def peor(valores: np.ndarray) -> tuple[int, int, str]:
        i, k = (int(v) for v in np.unravel_index(int(np.argmax(valores)), valores.shape))
        return i, k, f"; apoyo {apoyos[k] + 1} (x={apoyos[k] * geo.separacion_porticos:.3f} m), combinación " \
                     f"{u.combinaciones[i].nombre}"

    i, k, donde = peor(ratio_P)
    v = verificar_aplastamiento(secciones[apoyos[k]], Pu=float(P[i, k]), **apoyo.datos(apoyos[k], n))
    limites = verificar_limites_aplastamiento(seccion.perfil, **apoyo.datos(apoyos[k], n))
    i2, k2, donde2 = peor(np.where(P > 0, 1.07 * ratio_P + ratio_M, 0.0))
    Pu, Mu = float(P[i2, k2]), float(M[i2, k2]) if P[i2, k2] > 0 else 0.0
    v2 = verificar_interaccion_flexion_aplastamiento(
        secciones[apoyos[k2]], "superior" if Mu >= 0 else "inferior", Mu=Mu, Pu=Pu, Pd=float(Pd[k2]))
    detalle = f" (Pu={Pu:.3f} kN y Mu={abs(Mu):.3f} kN·m concurrentes)"
    return _EnApoyos(replace(v, notas=v.notas + donde), replace(v2, notas=v2.notas + donde2 + detalle), limites)


# ===========================================================================
#  ARMADO DEL REPORTE
# ===========================================================================
def _avisos(seccion: SeccionCalculo, geo: GeometriaPortico, config: ConfiguracionCorrea,
            hipotesis: list[HipotesisDeCarga], apoyos: list[int]) -> list[str]:
    avisos = []
    if geo.correa_lateral and any(h.tipo.es_gravitatoria and h.valor for h in hipotesis):
        avisos.append("Correa lateral: las cargas verticales (peso del revestimiento) se toman íntegras en el eje "
                      "DÉBIL, apoyado en los pórticos y en las tillas.")
    if config.apoyo is not None and config.apoyo.posicion == "interior" and {0, geo.n_luces} & set(apoyos):
        avisos.append("Aplastamiento del alma: se indicó posición «interior» también para los apoyos de los extremos "
                      "de la correa. Solo vale si la correa sigue al menos 1,5·h más allá de esos apoyos; si no, la "
                      "resistencia es bastante menor (posición «extrema»).")
    return avisos


def _construir_reporte(seccion: SeccionCalculo, geo: GeometriaPortico, combinaciones: list[Combinacion],
                       config: ConfiguracionCorrea, hipotesis: list[HipotesisDeCarga],
                       envolvente: EnvolventeCorrea, envolvente_debil: EnvolventeCorrea,
                       rangos_x: Rangos | None, apoyos: list[int]) -> ReporteCorrea:
    """Verifica `seccion` contra las solicitaciones de su zona (`rangos_x`) y de sus
    `apoyos`, con la viga ya resuelta."""
    u = _Ultimas(envolvente, envolvente_debil, rangos_x)
    M_pos_max, c_M_pos, x_M_pos = u.maximo(u.M)
    M_neg, c_M_neg, x_M_neg = u.maximo(-u.M)
    V_max, c_V, x_V = u.maximo(np.abs(u.V))
    My_pos_max, c_My_pos, _ = u.maximo(u.My)
    My_neg, c_My_neg, _ = u.maximo(-u.My)
    Vy_max, c_Vy, _ = u.maximo(np.abs(u.Vy))
    flecha_max, c_flecha = _flecha_maxima(envolvente, rangos_x)
    flecha_debil_max, c_flecha_debil = _flecha_maxima(envolvente_debil, rangos_x)

    reacciones = u.reacciones[:, apoyos]
    i, k = np.unravel_index(int(np.argmax(reacciones)), reacciones.shape)
    reaccion, c_reaccion, x_apoyo, Mu_en_apoyo = 0.0, None, None, 0.0
    if reacciones[i, k] > 0:
        reaccion, c_reaccion = float(reacciones[i, k]), u.combinaciones[i]
        x_apoyo = apoyos[k] * geo.separacion_porticos
        Mu_en_apoyo = abs(float(u.M[i, int(np.argmin(np.abs(u.x - x_apoyo)))]))

    sup = _PandeoLateral(seccion, "superior", config.ltb_gravedad, geo, u)
    inf = _PandeoLateral(seccion, "inferior", config.ltb_succion, geo, u)
    v_gravedad, v_succion = sup.gobernante(), inf.gobernante()
    en_apoyos = _verificar_apoyos(seccion, geo, u, config.apoyo, apoyos) if config.apoyo is not None else None
    # En el plano débil las tillas son apoyo: su luz es la separación entre tillas.
    tipo, denominador = config.tipo_elemento_flecha, config.denominador_flecha

    return ReporteCorrea(
        seccion=seccion, geo=geo, hipotesis=hipotesis, combinaciones=combinaciones, config=config, rangos_x=rangos_x,
        envolvente=envolvente,
        M_pos_max=M_pos_max, c_M_pos=c_M_pos, x_M_pos=x_M_pos,
        M_neg_min=0.0 - M_neg, c_M_neg=c_M_neg, x_M_neg=x_M_neg,
        V_max_abs=V_max, c_V=c_V, x_V=x_V,
        flecha_max=flecha_max, c_flecha=c_flecha,
        reaccion_max_abs=reaccion, c_reaccion=c_reaccion, x_apoyo_reaccion=x_apoyo, Mu_en_apoyo=Mu_en_apoyo,
        envolvente_debil=envolvente_debil,
        My_pos_max=My_pos_max, c_My_pos=c_My_pos, My_neg_min=0.0 - My_neg, c_My_neg=c_My_neg,
        V_debil_max_abs=Vy_max, c_V_debil=c_Vy,
        flecha_debil_max=flecha_debil_max, c_flecha_debil=c_flecha_debil,
        mn_arriostrada_sup=resistencia_nominal_flexion(seccion, "superior"),
        mn_arriostrada_inf=resistencia_nominal_flexion(seccion, "inferior"),
        v_gravedad=v_gravedad, v_succion=v_succion,
        v_corte=verificar_corte(seccion, Vu=V_max),
        v_interaccion_grav=_flexion_corte_gobernante(
            seccion, u, "superior", "Interacción flexión-corte (M+, ala SUP comprimida)"),
        v_interaccion_succ=_flexion_corte_gobernante(
            seccion, u, "inferior", "Interacción flexión-corte (M−, ala INF comprimida)"),
        v_flecha=verificar_flecha(geo.separacion_porticos, flecha_max, tipo, denominador=denominador),
        v_corte_debil=verificar_corte_debil(seccion, Vu=Vy_max),
        v_flecha_debil=verificar_flecha(geo.longitud_no_arriostrada, flecha_debil_max, tipo,
                                        nombre="Flecha admisible — eje débil", denominador=denominador),
        v_biaxial=_biaxial_gobernante(seccion, u, sup, inf, v_gravedad, v_succion),
        v_aplastamiento=en_apoyos and en_apoyos.aplastamiento,
        v_interaccion_aplastamiento=en_apoyos and en_apoyos.interaccion,
        limites_capitulo_b=verificar_limites_capitulo_b(seccion.perfil),
        limites_R=(verificar_limites_R(seccion.perfil, luz_m=geo.separacion_porticos, geo=geo)
                   if config.ltb_succion.metodo == "factor_R" else None),
        limites_aplastamiento=en_apoyos and en_apoyos.limites,
        avisos=_avisos(seccion, geo, config, hipotesis, apoyos),
    )


def _resolver(seccion: SeccionCalculo, geo: GeometriaPortico, combinaciones: list[Combinacion],
              config: ConfiguracionCorrea,
              intermedia: SeccionCalculo | None = None) -> tuple[EnvolventeCorrea, EnvolventeCorrea]:
    """Envolventes del plano fuerte y del débil. En los solapes la rigidez es la de las dos
    secciones superpuestas, 2·EI, salvo que `config` indique otra."""
    def EI(s: SeccionCalculo, inercia: str) -> float:
        return s.perfil.acero.E * getattr(s.bruta, inercia) * 1e-4      # kN/cm²·cm⁴ → kN·m²

    envolventes = []
    for plano, inercia, EI_solape in (("fuerte", "Ix", config.EI_solape), ("debil", "Iy", config.EI_debil_solape)):
        envolventes.append(envolvente_correa(
            combinaciones, geo, EI(seccion, inercia),
            EI_solape if EI_solape is not None else 2.0 * EI(seccion, inercia), plano,
            EI_intermedio=EI(intermedia, inercia) if intermedia is not None else None))
    return envolventes[0], envolventes[1]


# ===========================================================================
#  ENTRADAS
# ===========================================================================
def calcular_correa(
    perfil: PerfilCZ,
    geo: GeometriaPortico,
    hipotesis: list[HipotesisDeCarga],
    opciones: OpcionesCombinacion = OpcionesCombinacion(),
    config: ConfiguracionCorrea = ConfiguracionCorrea(),
    armado: ConfiguracionArmado = ConfiguracionArmado(),
) -> ReporteCorrea:
    """
    Una sola sección en toda la correa, simple o `armado` (dos perfiles iguales).

    Si `geo` tiene solapes, el reporte cubre solo la correa FUERA de ellos (y los apoyos):
    la zona de empalme la verifica `calcular_correa_verificacion_empalmes`.
    """
    seccion = SeccionCalculo(perfil, armado)
    combinaciones = generar_todas(hipotesis, geo, opciones)
    envolventes = _resolver(seccion, geo, combinaciones, config)
    reporte = _construir_reporte(seccion, geo, combinaciones, config, hipotesis, *envolventes,
                                 rangos_x=rangos_fuera_de_solapes(geo), apoyos=list(range(geo.n_apoyos)))
    if reporte.rangos_x is not None:
        reporte.avisos.append("Este reporte no incluye la zona de solape: se verifica aparte.")
    return reporte


@dataclass
class ReporteCorreaDosSecciones:
    """Un reporte por tipo de vano, cada uno con las solicitaciones de SUS vanos y apoyos.
    La viga es una sola: la rigidez de cada vano influye en los momentos del vecino."""
    extremo: ReporteCorrea
    intermedio: ReporteCorrea | None     # `None` con dos luces o menos

    @property
    def verifica_global(self) -> bool:
        return self.extremo.verifica_global and (self.intermedio is None or self.intermedio.verifica_global)


def calcular_correa_dos_secciones(
    perfil_extremo: PerfilCZ,
    perfil_intermedio: PerfilCZ,
    geo: GeometriaPortico,
    hipotesis: list[HipotesisDeCarga],
    opciones: OpcionesCombinacion = OpcionesCombinacion(),
    config: ConfiguracionCorrea = ConfiguracionCorrea(),
) -> ReporteCorreaDosSecciones:
    """Correa continua con `perfil_extremo` en el primer y el último vano (los más
    exigidos) y `perfil_intermedio` en los demás. Con dos luces o menos no hay vanos
    intermedios y vale lo mismo que `calcular_correa(perfil_extremo, …)`."""
    extremo, intermedio = SeccionCalculo(perfil_extremo), SeccionCalculo(perfil_intermedio)
    combinaciones = generar_todas(hipotesis, geo, opciones)
    envolventes = _resolver(extremo, geo, combinaciones, config, intermedio)

    def reporte(seccion: SeccionCalculo, tipo: str) -> ReporteCorrea:
        return _construir_reporte(seccion, geo, combinaciones, config, hipotesis, *envolventes,
                                  rangos_x=interseccion(rangos_de_vano(geo, tipo), rangos_fuera_de_solapes(geo)),
                                  apoyos=apoyos_de_vano(geo, tipo))

    return ReporteCorreaDosSecciones(
        extremo=reporte(extremo, "extremo"),
        intermedio=reporte(intermedio, "intermedio") if geo.n_luces > 2 else None)


@dataclass
class ReporteCorreaVerificacionEmpalmes:
    """Dos reportes sobre la misma correa: la zona de solape, donde trabajan dos perfiles
    superpuestos y que por ser más rígida atrae más momento, y el resto."""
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
    """Correa continua con solapes en los apoyos (`geo.solapes` no vacío): verifica por
    separado la zona de solape y el resto."""
    zonas = zonas_de_solape(geo)
    if not zonas:
        raise ValueError("calcular_correa_verificacion_empalmes requiere geo.solapes no vacío")
    seccion = SeccionCalculo(perfil)
    combinaciones = generar_todas(hipotesis, geo, opciones)
    envolventes = _resolver(seccion, geo, combinaciones, config)
    con_solape = apoyos_con_solape(geo)

    def reporte(capas: int, rangos: Rangos | None, apoyos: list[int]) -> ReporteCorrea:
        return _construir_reporte(seccion.superpuesta(capas), geo, combinaciones, config, hipotesis, *envolventes,
                                  rangos_x=rangos, apoyos=apoyos)

    return ReporteCorreaVerificacionEmpalmes(
        con_empalme=reporte(2, zonas, sorted(con_solape)),
        sin_empalme=reporte(1, rangos_fuera_de_solapes(geo),
                            [a for a in range(geo.n_apoyos) if a not in con_solape]))


def validar_tramos(geo: GeometriaPortico, armado: ConfiguracionArmado, perfil_intermedio: PerfilCZ | None) -> None:
    """`ValueError` en las combinaciones de datos que el motor no resuelve."""
    if armado.es_armada and (geo.solapes or perfil_intermedio is not None):
        raise ValueError(
            "La sección armada (espalda con espalda o tubo) no se puede combinar con el empalme en los apoyos ni con "
            "otro espesor en los vanos intermedios. Elegí perfil simple, o una C sin empalme ni vanos intermedios.")
    if geo.solapes and perfil_intermedio is not None:
        raise ValueError("El empalme en los apoyos no se puede combinar con otro espesor en los vanos intermedios.")


def calcular_tramos(
    perfil: PerfilCZ,
    geo: GeometriaPortico,
    hipotesis: list[HipotesisDeCarga],
    opciones: OpcionesCombinacion = OpcionesCombinacion(),
    config: ConfiguracionCorrea = ConfiguracionCorrea(),
    armado: ConfiguracionArmado = ConfiguracionArmado(),
    perfil_intermedio: PerfilCZ | None = None,
) -> dict[str, ReporteCorrea]:
    """
    Elige el cálculo que corresponde a los datos y devuelve sus reportes por tramo:
    {"con_empalme", "sin_empalme"} si hay solapes; {"extremo", "intermedio"} con otro
    perfil en los vanos intermedios (sin "intermedio" si no los hay); {"extremo"} con una
    sola sección. `ValueError` si `validar_tramos` no admite los datos.
    """
    validar_tramos(geo, armado, perfil_intermedio)
    if geo.solapes:
        emp = calcular_correa_verificacion_empalmes(perfil, geo, hipotesis, opciones, config)
        return {"con_empalme": emp.con_empalme, "sin_empalme": emp.sin_empalme}
    if perfil_intermedio is None:
        return {"extremo": calcular_correa(perfil, geo, hipotesis, opciones, config, armado)}
    dos = calcular_correa_dos_secciones(perfil, perfil_intermedio, geo, hipotesis, opciones, config)
    return {"extremo": dos.extremo} | ({"intermedio": dos.intermedio} if dos.intermedio is not None else {})
