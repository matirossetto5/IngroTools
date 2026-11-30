"""Formularios compactos: en una ventana ancha, un número no necesita 1.400
píxeles. Los campos numéricos y las listas desplegables quedan de un ancho
cómodo de leer; los textos libres siguen ocupando el ancho disponible."""

from __future__ import annotations

from PySide6.QtWidgets import QAbstractSpinBox, QComboBox, QFormLayout, QWidget

SPIN_WIDTH = (150, 220)
COMBO_WIDTH = (220, 460)


def compact_forms(root: QWidget) -> None:
    for form in root.findChildren(QFormLayout):
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
    for spin in root.findChildren(QAbstractSpinBox):
        spin.setMinimumWidth(SPIN_WIDTH[0])
        spin.setMaximumWidth(SPIN_WIDTH[1])
    for combo in root.findChildren(QComboBox):
        if isinstance(combo.parentWidget(), QWidget) and combo.parentWidget().layout() is not None \
                and isinstance(combo.parentWidget().layout(), QFormLayout):
            combo.setMinimumWidth(COMBO_WIDTH[0])
            combo.setMaximumWidth(COMBO_WIDTH[1])
