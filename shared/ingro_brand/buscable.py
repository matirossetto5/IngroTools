"""Listas desplegables en las que se escribe para filtrar: busca en cualquier parte del nombre, sin distinguir mayúsculas
ni tildes («cordoba» encuentra «Córdoba»)."""

from __future__ import annotations

from PySide6.QtCore import QSortFilterProxyModel, Qt
from PySide6.QtWidgets import QComboBox, QCompleter

from ingro_brand.estado_widgets import sin_tildes


class _FiltroSinTildes(QSortFilterProxyModel):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._buscado = ""

    def fijar_texto(self, texto: str) -> None:
        self._buscado = sin_tildes(texto.strip())
        self.invalidateFilter()

    def filterAcceptsRow(self, fila, padre) -> bool:
        item = self.sourceModel().index(fila, 0, padre).data(Qt.DisplayRole) or ""
        return self._buscado in sin_tildes(item)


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
