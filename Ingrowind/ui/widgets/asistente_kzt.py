"""Asistente del factor topográfico Kzt (CIRSOC 102-25, Art. 1.8 y Fig. 1.8-1): a partir de la forma del relieve,
H, Lh, la posición del edificio (x, lado de la cresta) y la altura z, calcula K1, K2, K3 y Kzt = (1 + K1·K2·K3)²
con `viento102.edificio_sprfv.topografia`, y deja el valor en el campo «Factor topográfico Kzt» del formulario."""

from __future__ import annotations

import html

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from viento102.edificio_sprfv.tipos import CategoriaExposicion
from viento102.edificio_sprfv.topografia import (
    DatosTopograficos,
    EvaluacionKzt,
    FormaTopografica,
    PosicionCresta,
    evaluar_kzt,
)

FORMAS = {
    FormaTopografica.LOMA_BIDIMENSIONAL: "Loma bidimensional (cordón)",
    FormaTopografica.ESCARPA_BIDIMENSIONAL: "Escarpa bidimensional",
    FormaTopografica.COLINA_TRIDIMENSIONAL_AXIALSIMETRICA: "Colina tridimensional axisimétrica",
}
POSICIONES = {PosicionCresta.BARLOVENTO: "A barlovento de la cresta", PosicionCresta.SOTAVENTO: "A sotavento de la cresta"}
DEFECTOS = {"H": "", "Lh": "", "x": "0", "z": "0"}


def _a_float(texto: str) -> float | None:
    try:
        return float(texto.strip().replace(",", "."))
    except ValueError:
        return None


class AsistenteKzt(QDialog):
    """Diálogo modal. ``exec()`` aceptado → ``kzt`` tiene el valor a usar; ``datos`` guarda lo ingresado para
    recordarlo en la próxima apertura."""

    def __init__(self, exposicion: CategoriaExposicion, z_sugerida: float | None = None,
                 previos: dict[str, str] | None = None, parent: QWidget | None = None, contexto: str = "") -> None:
        super().__init__(parent)
        self.setWindowTitle("Asistente de Kzt — Art. 1.8" + (f" — {contexto}" if contexto else ""))
        self.setMinimumWidth(680)
        self.exposicion = exposicion
        self.kzt: float | None = None
        self.evaluacion: EvaluacionKzt | None = None
        previos = {**DEFECTOS, **(previos or {})}
        if z_sugerida is not None and not previos.get("z_tocado"):
            previos["z"] = f"{z_sugerida:g}"

        self.forma = QComboBox()
        for forma, etiqueta in FORMAS.items():
            self.forma.addItem(etiqueta, forma)
        self.posicion = QComboBox()
        for pos, etiqueta in POSICIONES.items():
            self.posicion.addItem(etiqueta, pos)
        self.zona_valida = QCheckBox("Edificio en la mitad superior de la loma/colina o cerca de la cresta de la "
                                     "escarpa (cond. 1)")
        for combo in (self.forma, self.posicion):
            combo.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.zona_valida.setChecked(previos.get("zona_valida", "1") == "1")
        self.campos = {clave: QLineEdit(previos.get(clave, "")) for clave in ("H", "Lh", "x", "z")}
        if "forma" in previos and (i := self.forma.findText(previos["forma"])) >= 0:
            self.forma.setCurrentIndex(i)
        if "posicion" in previos and (i := self.posicion.findText(previos["posicion"])) >= 0:
            self.posicion.setCurrentIndex(i)

        form = QFormLayout()
        form.addRow("Forma del relieve", self.forma)
        form.addRow("H — altura del relieve respecto del terreno a barlovento [m]", self.campos["H"])
        form.addRow("Lh — distancia a barlovento de la cresta al punto de altura H/2 [m]", self.campos["Lh"])
        form.addRow("Posición del edificio", self.posicion)
        form.addRow("x — distancia horizontal desde la cresta hasta el edificio [m]", self.campos["x"])
        form.addRow("z — altura sobre el terreno local [m]", self.campos["z"])
        form.addRow(self.zona_valida)

        intro = QLabel(f"Exposición del formulario: <b>{html.escape(exposicion.value)}</b>. Kzt = (1 + K1·K2·K3)² "
                       "(Ec. 1.8-1). " + (
                           f"Se calcula para: <b>{html.escape(contexto)}</b>. " if contexto else
                           "El Kzt resultante se carga en el formulario y vale para toda la estructura: ")
                       + "K3 baja con la altura, así que z = 0 es conservador y z = h da el valor a la altura media.")
        intro.setWordWrap(True)
        intro.setStyleSheet("color: #64738a;")
        self.resultado = QLabel("")
        self.resultado.setWordWrap(True)
        self.resultado.setTextFormat(Qt.RichText)
        self.botones = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.botones.button(QDialogButtonBox.Ok).setText("Usar este Kzt")
        self.botones.button(QDialogButtonBox.Cancel).setText("Cancelar")
        self.botones.accepted.connect(self.accept)
        self.botones.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(intro)
        lay.addLayout(form)
        lay.addWidget(self.resultado)
        lay.addWidget(self.botones)

        for w in self.campos.values():
            w.textChanged.connect(self._recalcular)
        self.forma.currentIndexChanged.connect(self._recalcular)
        self.posicion.currentIndexChanged.connect(self._recalcular)
        self.zona_valida.toggled.connect(self._recalcular)
        self._recalcular()

    # ------------------------------------------------------------------------------------------------
    def datos(self) -> dict[str, str]:
        """Lo ingresado, para recordarlo (no incluye resultados)."""
        return {"forma": self.forma.currentText(), "posicion": self.posicion.currentText(),
                "zona_valida": "1" if self.zona_valida.isChecked() else "0", "z_tocado": "1",
                **{clave: w.text() for clave, w in self.campos.items()}}

    def _recalcular(self) -> None:
        self.evaluacion = None
        self.kzt = None
        valores = {clave: _a_float(w.text()) for clave, w in self.campos.items()}
        ok = self.botones.button(QDialogButtonBox.Ok)
        if any(v is None for v in valores.values()):
            self._mostrar("Completá H, Lh, x y z con números.", error=True)
            ok.setEnabled(False)
            return
        try:
            datos = DatosTopograficos(self.forma.currentData(), self.zona_valida.isChecked(), valores["H"],
                                      valores["Lh"], valores["x"], self.posicion.currentData(), valores["z"])
        except ValueError as exc:
            self._mostrar(str(exc), error=True)
            ok.setEnabled(False)
            return
        ev = evaluar_kzt(datos, self.exposicion)
        self.evaluacion, self.kzt = ev, ev.kzt
        ok.setEnabled(True)
        lineas = [f"K1 = {ev.k1:.3f} &nbsp; K2 = {ev.k2:.3f} &nbsp; K3 = {ev.k3:.3f}",
                  f"<b>Kzt = (1 + {ev.k1:.3f}·{ev.k2:.3f}·{ev.k3:.3f})² = {ev.kzt:.3f}</b>" if ev.aplica else
                  "<b>Kzt = 1,000</b> (no se cumplen las condiciones del Art. 1.8.1)"]
        lineas += [f"<span style='color:#b45309'>{html.escape(m)}</span>" for m in ev.motivos]
        lineas += [f"<span style='color:#64738a'>{html.escape(n)}</span>" for n in ev.notas]
        self.resultado.setText("<br>".join(lineas))

    def _mostrar(self, texto: str, error: bool = False) -> None:
        color = "#b42318" if error else "#64738a"
        self.resultado.setText(f"<span style='color:{color}'>{html.escape(texto)}</span>")


def pedir_kzt(exposicion: CategoriaExposicion, z_sugerida: float | None, previos: dict[str, str] | None,
              parent: QWidget | None = None, contexto: str = "") -> tuple[float, dict[str, str]] | None:
    """Abre el asistente; devuelve (Kzt, datos ingresados) o None si se cancela."""
    dialogo = AsistenteKzt(exposicion, z_sugerida, previos, parent, contexto)
    if dialogo.exec() == QDialog.Accepted and dialogo.kzt is not None:
        return dialogo.kzt, dialogo.datos()
    return None
