"""Base común de las pestañas de tipología: campos de texto/combo registrados por clave, lectura
numérica con `ErrorEntrada`, y el bloque de «datos de viento» (V, ciudad, categoría de riesgo,
exposición, clasificación de cerramiento, Kzt, altitud) que comparten todas las tipologías."""

from __future__ import annotations

import unicodedata

from PySide6.QtCore import QSortFilterProxyModel, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QCompleter,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QWidget,
)

from gui.ejecutar_edificio_sprfv import _NOMBRES_CLASIFICACION, ErrorEntrada
from viento102.edificio_sprfv_2005.constantes import VELOCIDADES_CIUDADES_2005
from viento102.edificio_sprfv.ciudades_viento import ciudades_disponibles, v_por_ciudad
from viento102.edificio_sprfv.tipos import CategoriaRiesgo

from .. import reglamento
from .visor_pagina import abrir_pagina

PERSONALIZADO = "(Personalizado)"


def _sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if not unicodedata.combining(c)).casefold()


class _FiltroSinTildes(QSortFilterProxyModel):
    """Filtra por «contiene», sin distinguir mayúsculas ni tildes (Cordoba -> Córdoba)."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._buscado = ""

    def fijar_texto(self, texto: str) -> None:
        self._buscado = _sin_tildes(texto.strip())
        self.invalidateFilter()

    def filterAcceptsRow(self, fila, padre) -> bool:
        item = self.sourceModel().index(fila, 0, padre).data(Qt.DisplayRole) or ""
        return self._buscado in _sin_tildes(item)


def hacer_buscable(combo: QComboBox) -> None:
    """Deja escribir en el combo para filtrar sus opciones; un texto que no es una opción se descarta."""
    combo.setEditable(True)
    combo.setInsertPolicy(QComboBox.NoInsert)
    filtro = _FiltroSinTildes(combo)
    filtro.setSourceModel(combo.model())
    completer = QCompleter(filtro, combo)
    completer.setCompletionMode(QCompleter.UnfilteredPopupCompletion)
    completer.setCaseSensitivity(Qt.CaseInsensitive)
    combo.setCompleter(completer)
    combo.lineEdit().textEdited.connect(filtro.fijar_texto)
    completer.activated[str].connect(lambda t: combo.setCurrentIndex(max(combo.findText(t), 0)))

    def restaurar() -> None:
        i = combo.findText(combo.currentText(), Qt.MatchFixedString)
        combo.setCurrentIndex(i if i >= 0 else combo.currentIndex())
        combo.lineEdit().setText(combo.itemText(combo.currentIndex()))

    combo.lineEdit().editingFinished.connect(restaurar)
CLASIFICACIONES_CON_ABERTURA = {"parcialmente_abierto", "parcialmente_cerrado"}
DEFECTOS_VIENTO = {
    "v": "45", "exposicion": "C", "clasificacion": "cerrado", "kzt": "1.0", "altitud": "0",
    "altura_abertura": "", "ciudad": PERSONALIZADO, "categoria_riesgo": "II",
}


# Texto visible de las claves de cerramiento (el valor interno sigue siendo la clave del runner).
ETIQUETAS_CLASIFICACION = {
    "cerrado": "Cerrado",
    "parcialmente_cerrado": "Parcialmente cerrado",
    "parcialmente_abierto": "Parcialmente abierto",
    "abierto": "Abierto",
}


class ComboClaves(QComboBox):
    """Combo que muestra etiquetas legibles pero trabaja con claves: ``clave()`` devuelve la clave elegida y
    ``findText`` acepta la clave o la etiqueta (así se abren los archivos guardados con la clave)."""

    def __init__(self, etiquetas: dict[str, str]) -> None:
        super().__init__()
        self._etiquetas = etiquetas
        for clave, etiqueta in etiquetas.items():
            self.addItem(etiqueta, clave)

    def clave(self) -> str:
        return self.currentData()

    def findText(self, texto: str, *args) -> int:  # noqa: N802 -- API de Qt
        i = self.findData(texto)
        return i if i >= 0 else super().findText(texto, *args)


def a_float(texto: str) -> float | None:
    try:
        return float(texto.strip().replace(",", "."))
    except ValueError:
        return None


class FormularioBase(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._campos: dict[str, QWidget] = {}

    # ------------------------------------------------------------ campos
    def _texto(self, clave: str) -> QLineEdit:
        edit = QLineEdit()
        self._campos[clave] = edit
        return edit

    def _combo(self, clave: str, opciones: list[str]) -> QComboBox:
        combo = QComboBox()
        combo.addItems(opciones)
        self._campos[clave] = combo
        return combo

    def _combo_claves(self, clave: str, etiquetas: dict[str, str]) -> ComboClaves:
        combo = ComboClaves(etiquetas)
        self._campos[clave] = combo
        return combo

    def _check(self, clave: str, texto: str) -> QCheckBox:
        check = QCheckBox(texto)
        self._campos[clave] = check
        return check

    def marcado(self, clave: str) -> bool:
        return self._campos[clave].isChecked()

    def valor(self, clave: str) -> str:
        w = self._campos[clave]
        if isinstance(w, QCheckBox):
            return "1" if w.isChecked() else ""
        if isinstance(w, ComboClaves):
            return w.clave()
        return w.currentText() if isinstance(w, QComboBox) else w.text()

    def poner(self, clave: str, valor: str) -> None:
        w = self._campos[clave]
        if isinstance(w, QCheckBox):
            w.setChecked(valor == "1")
        elif isinstance(w, QComboBox):
            i = w.findText(valor)
            if i >= 0:
                w.setCurrentIndex(i)
        else:
            w.setText(valor)

    def conectar_cambios(self, slot) -> None:
        for w in self._campos.values():
            señal = (w.toggled if isinstance(w, QCheckBox) else
                     w.currentIndexChanged if isinstance(w, QComboBox) else w.textChanged)
            señal.connect(slot)
        if "norma" in self._campos and "ciudad" in self._campos:
            self._campos["norma"].currentIndexChanged.connect(self._on_ciudad_o_riesgo)

    def fila_v_2005(self, form: QFormLayout) -> None:
        """«V 2005» debajo de la ciudad; solo se ve cuando hace falta: norma 2005 y sin ciudad (con ciudad,
        el campo V ya es el de la 2005)."""
        fila, _ = form.getWidgetPosition(self._campos["ciudad"])
        campo = self._texto("v_2005")
        form.insertRow(fila + 1, "V según la 2005 [m/s] (vacío = igual a V)", campo)
        self._fila_v_2005 = (form, campo)
        for clave in ("norma", "ciudad"):
            self._campos[clave].currentIndexChanged.connect(self._mostrar_v_2005)
        self._mostrar_v_2005()

    def _mostrar_v_2005(self) -> None:
        form, campo = self._fila_v_2005
        visible = self._es_2005() and self.valor("ciudad") == PERSONALIZADO
        form.setRowVisible(campo, visible)

    def _es_2005(self) -> bool:
        return "norma" in self._campos and "2005" in self.valor("norma")

    def velocidades(self) -> tuple[float, float | None]:
        """(V de la 2025, V de la 2005 o None). Con la norma 2005 y una ciudad elegida, el campo V es la de la
        2005 (Fig. 1B) y la de la 2025 sale de la Fig. 1.5-1D para esa ciudad (la usa la comparación)."""
        ciudad = self.valor("ciudad") if "ciudad" in self._campos else PERSONALIZADO
        v = self._leer_float("v", "Velocidad básica del viento")
        if self._es_2005() and ciudad != PERSONALIZADO and ciudad in VELOCIDADES_CIUDADES_2005:
            return v_por_ciudad(ciudad, CategoriaRiesgo[self.valor("categoria_riesgo")]), v
        if "v_2005" in self._campos:
            return v, self._leer_float_opcional("v_2005", "V según la edición 2005")
        return v, None

    def _leer_float(self, clave: str, etiqueta: str) -> float:
        texto = self.valor(clave).strip().replace(",", ".")
        try:
            return float(texto)
        except ValueError:
            raise ErrorEntrada(f"«{etiqueta}» no es un número válido: {texto!r}") from None

    def _leer_float_opcional(self, clave: str, etiqueta: str) -> float | None:
        if not self.valor(clave).strip():
            return None
        return self._leer_float(clave, etiqueta)

    # ------------------------------------------------------------ bloque de viento
    def agregar_bloque_viento(self, form: QFormLayout, con_abertura: bool = True,
                              con_cerramiento: bool = True) -> None:
        """`con_cerramiento=False` omite la clasificación de cerramiento en las tipologías que no la usan
        (cartel, cubierta aislada —abierta por definición—, silos —con su propio GCpi— y paneles)."""
        self.agregar_campos_sitio(form, con_cerramiento=False)
        if con_cerramiento:
            self.agregar_campos_cerramiento(form, con_abertura)

    def agregar_campos_sitio(self, form: QFormLayout, con_cerramiento: bool = False) -> None:
        """V (con ciudad y categoría de riesgo), exposición, Kzt y altitud."""
        form.addRow("Velocidad básica del viento V [m/s]", self._texto("v"))
        # Ciudad + categoría de riesgo (Fig. 1.5-1D, Art. 1.5.1): completan V con la tabla del
        # propio reglamento. Para otras localidades, «Ver mapa de viento» abre el mapa real.
        form.addRow("Ciudad (Fig. 1.5-1D, opcional)",
                    self._combo("ciudad", [PERSONALIZADO] + ciudades_disponibles()))
        hacer_buscable(self._campos["ciudad"])
        form.addRow("Categoría de Riesgo (Art. 1.14)",
                    self._combo("categoria_riesgo", ["I", "II", "III", "IV"]))
        self._campos["ciudad"].currentIndexChanged.connect(self._on_ciudad_o_riesgo)
        self._campos["categoria_riesgo"].currentIndexChanged.connect(self._on_ciudad_o_riesgo)
        mapa = QPushButton("Ver mapa de viento")
        mapa.clicked.connect(self.ver_mapa_viento)
        completo = QPushButton("Ver reglamento completo")
        completo.clicked.connect(self.ver_reglamento_completo)
        fila = QHBoxLayout()
        fila.addWidget(mapa)
        fila.addWidget(completo)
        form.addRow(fila)

        form.addRow("Categoría de exposición", self._combo("exposicion", ["B", "C", "D"]))
        form.addRow("Factor topográfico Kzt (1,0 = sin efectos)", self._texto("kzt"))
        asistente = QPushButton("Asistente de Kzt…")
        asistente.setToolTip("Calcula Kzt de una loma, escarpa o colina (Art. 1.8, Fig. 1.8-1)")
        asistente.clicked.connect(self.abrir_asistente_kzt)
        form.addRow(asistente)
        form.addRow("Altitud del terreno s.n.m. [m]", self._texto("altitud"))

    def abrir_asistente_kzt(self, destino: str = "kzt", z_sugerida: float | None = None, contexto: str = "") -> None:
        """Abre el asistente de Kzt y, si se acepta, deja el valor en el campo ``destino`` del formulario.

        ``z_sugerida`` (por defecto la altura media h del formulario) es la altura a la que se evalúa K3 y ``contexto``
        rotula para qué se calcula (dirección del viento, altura de la abertura…). Cada destino recuerda sus datos;
        uno nuevo parte de los del Kzt principal (mismo relieve) con la altura propia."""
        from viento102.edificio_sprfv.tipos import CategoriaExposicion

        from .asistente_kzt import pedir_kzt

        try:
            exposicion = CategoriaExposicion(self.valor("exposicion"))
        except ValueError:
            return
        if z_sugerida is None and "altura" in self._campos:
            z_sugerida = a_float(self.valor("altura"))
        memoria = self.__dict__.setdefault("_datos_asistente_kzt_por_destino", {})
        previos = memoria.get(destino)
        if previos is None and destino != "kzt":
            base = dict(getattr(self, "_datos_asistente_kzt", None) or {})
            base.pop("z", None)
            base.pop("z_tocado", None)
            previos = base or None
        resultado = (pedir_kzt(exposicion, z_sugerida, previos, self, contexto) if contexto
                     else pedir_kzt(exposicion, z_sugerida, previos, self))
        if resultado is not None:
            kzt, datos = resultado
            memoria[destino] = datos
            if destino == "kzt":
                self._datos_asistente_kzt = datos
            self.poner(destino, f"{kzt:.3f}")

    def agregar_campos_cerramiento(self, form: QFormLayout, con_abertura: bool = True) -> None:
        """Clasificación de cerramiento (Art. 1.10) y, si corresponde, la altura de la abertura más alta."""
        form.addRow("Clasificación de cerramiento",
                    self._combo_claves("clasificacion",
                                       {k: ETIQUETAS_CLASIFICACION.get(k, k) for k in _orden_clasificacion()}))
        if con_abertura:
            self._campos["clasificacion"].currentIndexChanged.connect(self._on_clasificacion)
            form.addRow("Altura de la abertura más alta [m]", self._texto("altura_abertura"))
            nota = QLabel("Obligatorio para clasificación parcialmente abierta o parcialmente "
                          "cerrada (Art. 2.4.1).")
            nota.setWordWrap(True)
            nota.setStyleSheet("color: #6b7280;")
            form.addRow(nota)

    def restablecer_viento(self) -> None:
        for clave, valor in DEFECTOS_VIENTO.items():
            if clave in self._campos:
                self.poner(clave, valor)
        if "altura_abertura" in self._campos:
            self._on_clasificacion()

    def _on_clasificacion(self) -> None:
        requiere = self.valor("clasificacion") in CLASIFICACIONES_CON_ABERTURA
        edit = self._campos["altura_abertura"]
        edit.setEnabled(requiere)
        if not requiere:
            edit.setText("")

    def altura_abertura(self) -> float | None:
        """Altura de la abertura más alta; obligatoria si la clasificación es parcial."""
        if self.valor("clasificacion") not in CLASIFICACIONES_CON_ABERTURA:
            return None
        altura = self._leer_float_opcional("altura_abertura", "Altura de la abertura más alta")
        if altura is None:
            raise ErrorEntrada("Esta clasificación necesita la altura de la abertura más alta (Art. 2.4.1).")
        return altura

    def _on_ciudad_o_riesgo(self) -> None:
        ciudad = self.valor("ciudad")
        if ciudad == PERSONALIZADO:
            return
        if self._es_2005() and ciudad in VELOCIDADES_CIUDADES_2005:
            self.poner("v", f"{VELOCIDADES_CIUDADES_2005[ciudad]:.1f}")
            return
        categoria = CategoriaRiesgo[self.valor("categoria_riesgo")]
        self.poner("v", f"{v_por_ciudad(ciudad, categoria):.1f}")

    # ------------------------------------------------------------ reglamento
    def ver_mapa_viento(self) -> None:
        pagina = reglamento.pagina_mapa(self.valor("ciudad") == PERSONALIZADO, self.valor("categoria_riesgo"))
        abrir_pagina(self, f"CIRSOC 102-25 — página {pagina}", pagina)

    def ver_reglamento_completo(self) -> None:
        if not reglamento.RUTA_REGLAMENTO.exists():
            QMessageBox.critical(self, "No se encontró el PDF",
                                 f"No está el archivo:\n{reglamento.RUTA_REGLAMENTO}")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(reglamento.RUTA_REGLAMENTO)))

    @staticmethod
    def mensaje_error(exc: ErrorEntrada) -> str:
        return str(exc) + (f"\n\n{exc.sugerencia}" if exc.sugerencia else "")


def _orden_clasificacion() -> list[str]:
    orden = [k for k in ETIQUETAS_CLASIFICACION if k in _NOMBRES_CLASIFICACION]
    return orden + sorted(k for k in _NOMBRES_CLASIFICACION if k not in orden)
