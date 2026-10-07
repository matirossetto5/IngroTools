"""Estado compartido entre las pestañas de la interfaz PySide6.

Decisión de arquitectura (ver ESTADO_MIGRACION_PYSIDE6.md): un único objeto
`EstadoFundacion` guarda los datos de entrada —los mismos `campos: dict` de
texto y la lista de `hipotesis` que ya consume `fundar.ui.controlador`— y las
pestañas lo leen y lo modifican. Cada cambio agenda un recálculo con retardo
(debounce, como la Tkinter original), así que no hace falta un botón «Calcular»
por pestaña: cualquier edición, en la pestaña que sea, actualiza el resultado
que ven todas.

El motor no se toca: `calcular_desde_hipotesis` sigue recibiendo y devolviendo
lo de siempre."""

from __future__ import annotations

from PySide6.QtCore import QObject, QTimer, Signal

from ..ui import controlador as ctrl

RETARDO_RECALCULO_MS = 300

# Niveles del estado de cálculo (para colorear en la interfaz).
OK, FALLA, PENDIENTE, ERROR = "ok", "falla", "pendiente", "error"


class EstadoFundacion(QObject):
    # Cambió algún dato de entrada (campo o hipótesis).
    datos_cambiaron = Signal()
    # Se reemplazaron todos los datos (p. ej. al abrir un proyecto): las
    # pestañas deben repoblar sus widgets.
    datos_reemplazados = Signal()
    # Terminó un recálculo (con o sin éxito): leer `resultado`, `combos`, `texto_estado`.
    resultado_cambiado = Signal()

    def __init__(self, campos: dict | None = None, hipotesis: list[dict] | None = None,
                 retardo_ms: int = RETARDO_RECALCULO_MS, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.campos: dict = dict(campos if campos is not None else ctrl.campos_por_defecto())
        self.hipotesis: list[dict] = [
            dict(h) for h in (hipotesis if hipotesis is not None else ctrl.hipotesis_por_defecto())]
        self.resultado = None
        self.combos: list = []
        self.texto_estado = ""
        self.nivel_estado = PENDIENTE
        self.mensaje = ""          # detalle del último error / dato incompleto
        # Datos de portada de los informes (proyecto/cliente/obra/ingeniero/logo) y nombre
        # de la fundación: los completa la gestión de proyectos (pendiente de migrar).
        self.meta_proyecto: dict = {}
        self.nombre_fundacion: str = ""

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(retardo_ms)
        self._timer.timeout.connect(self.recalcular)

    # ------------------------------------------------------------- escritura
    def set_campo(self, clave: str, valor) -> None:
        if self.campos.get(clave) == valor:
            return
        self.campos[clave] = valor
        self._cambio()

    def set_campos(self, **valores) -> None:
        cambiados = {k: v for k, v in valores.items() if self.campos.get(k) != v}
        if not cambiados:
            return
        self.campos.update(cambiados)
        self._cambio()

    def set_hipotesis(self, filas: list[dict]) -> None:
        nuevas = [dict(f) for f in filas]
        if nuevas == self.hipotesis:
            return
        self.hipotesis = nuevas
        self._cambio()

    def reemplazar(self, campos: dict, hipotesis: list[dict]) -> None:
        """Carga otro conjunto de datos completo (abrir proyecto, nueva fundación)."""
        self.campos = dict(campos)
        self.hipotesis = [dict(h) for h in hipotesis]
        self.datos_reemplazados.emit()
        self.datos_cambiaron.emit()
        self.recalcular()

    def _cambio(self) -> None:
        self.datos_cambiaron.emit()
        self.programar_recalculo()

    # --------------------------------------------------------------- cálculo
    def programar_recalculo(self) -> None:
        """Agenda un recálculo; si llegan varios cambios seguidos solo corre el último."""
        self._timer.start()

    def recalcular(self) -> bool:
        """Recalcula ahora (sin diálogos). Devuelve True si hay un resultado válido."""
        self._timer.stop()
        try:
            resultado, combos = ctrl.calcular_desde_hipotesis(self.campos, self.hipotesis)
        except ctrl.EntradaInvalida as exc:
            self._fijar(None, [], "✎  datos incompletos", PENDIENTE, str(exc))
            return False
        except Exception as exc:  # noqa: BLE001 -- se informa en el estado, sin popup
            self._fijar(None, [], "⚠  revisar datos", ERROR, f"Error de cálculo: {exc}")
            return False
        if resultado.verifica:
            self._fijar(resultado, combos, "✔  VERIFICA", OK, "")
        else:
            self._fijar(resultado, combos, "✘  NO VERIFICA", FALLA, "")
        return True

    def _fijar(self, resultado, combos, texto: str, nivel: str, mensaje: str) -> None:
        self.resultado, self.combos = resultado, combos
        self.texto_estado, self.nivel_estado, self.mensaje = texto, nivel, mensaje
        self.resultado_cambiado.emit()
