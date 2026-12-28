"""Guardar y abrir los DATOS DE ENTRADA de una pantalla de cálculo (sin tocar su código).

Las herramientas de la plataforma que no tienen "proyecto" propio (Ingrohydra, Ingrowind)
solo exportaban la memoria: para retomar un cálculo había que volver a tipear todo. Este
módulo recorre los atributos de una página (`self.base = spin_float(...)`, `self.tipo = combo(...)`,
una tabla de tramos editable...) y guarda/restaura sus valores en un JSON, así cada pantalla
gana "Guardar/Abrir datos" sin escribir un serializador por campo.

Qué se guarda (por nombre de atributo, ignorando los que empiezan con `_`):
  - QSpinBox / QDoubleSpinBox  -> valor
  - QComboBox                  -> texto actual (al abrir se busca por texto; si ya no existe
                                  en la lista se avisa y se deja el valor por defecto)
  - QCheckBox / QRadioButton   -> marcado
  - QLineEdit                  -> texto
  - QPlainTextEdit / QTextEdit editables (no QTextBrowser) -> texto
  - QTableWidget EDITABLE (las tablas de resultados, con NoEditTriggers, no) -> texto de cada celda

Si la página registra sus campos en un diccionario `_campos` {clave: widget} (como
`FormularioBase` de Ingrowind), se guardan también, con el nombre `_campos.<clave>`.

Al restaurar, primero se aplican los combos y casillas (cuyos manejadores pueden completar otros
campos, p. ej. elegir una ciudad carga su velocidad de viento) y después el resto, así lo que
el usuario escribió a mano gana sobre lo que completan esos manejadores.

Los widgets de salida (etiquetas, navegadores de texto, tablas de resultados, dibujos) no se
guardan: se recalculan con el botón "Calcular".
"""

from __future__ import annotations

import json
import os
import tempfile
import unicodedata
from pathlib import Path
from typing import Any

from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QLineEdit,
    QPlainTextEdit,
    QRadioButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QTextEdit,
    QWidget,
)

TIPO_ARCHIVO = "ingro-datos"
VERSION_FORMATO = 1


class ArchivoDatosInvalido(ValueError):
    """El archivo no es un archivo de datos válido para esta herramienta."""


def _es_tabla_de_entrada(w: QWidget) -> bool:
    return isinstance(w, QTableWidget) and w.editTriggers() != QAbstractItemView.NoEditTriggers


def _valor_de(w: QWidget) -> tuple[bool, Any]:
    """(¿es un widget de entrada?, valor serializable)."""
    if isinstance(w, (QSpinBox, QDoubleSpinBox)):
        return True, w.value()
    if isinstance(w, QComboBox):
        return True, w.currentText()
    if isinstance(w, (QCheckBox, QRadioButton)):
        return True, w.isChecked()
    if isinstance(w, QLineEdit):
        return True, w.text()
    if isinstance(w, QTextBrowser):
        return False, None
    if isinstance(w, QPlainTextEdit):
        return (not w.isReadOnly()), w.toPlainText()
    if isinstance(w, QTextEdit):
        return (not w.isReadOnly()), w.toPlainText()
    if _es_tabla_de_entrada(w):
        filas = []
        for r in range(w.rowCount()):
            filas.append([(w.item(r, c).text() if w.item(r, c) is not None else "")
                          for c in range(w.columnCount())])
        return True, filas
    return False, None


def _widgets_de_entrada(raiz: QWidget):
    """(nombre, widget) de los atributos públicos y de los registrados en `_campos`."""
    for nombre, w in vars(raiz).items():
        if not nombre.startswith("_") and isinstance(w, QWidget):
            yield nombre, w
    campos = vars(raiz).get("_campos")
    if isinstance(campos, dict):
        for clave, w in campos.items():
            if isinstance(w, QWidget):
                yield f"_campos.{clave}", w


def capturar_estado(raiz: QWidget) -> dict[str, Any]:
    """Valores de entrada de `raiz`: {nombre_de_atributo: valor}."""
    estado: dict[str, Any] = {}
    for nombre, w in _widgets_de_entrada(raiz):
        es_entrada, valor = _valor_de(w)
        if es_entrada:
            estado[nombre] = valor
    return estado


def sin_tildes(texto: str) -> str:
    """Para comparar nombres: «Córdoba» y «cordoba» son el mismo."""
    partes = unicodedata.normalize("NFD", texto.casefold())
    return "".join(c for c in partes if unicodedata.category(c) != "Mn")


def _prioridad(w: QWidget) -> int:
    return 0 if isinstance(w, (QComboBox, QCheckBox, QRadioButton)) else 1


def aplicar_estado(raiz: QWidget, estado: dict[str, Any]) -> list[str]:
    """Restaura los valores en `raiz`. Devuelve los avisos de lo que no se pudo aplicar
    (campo que ya no existe, opción que ya no está en una lista, valor fuera de rango)."""
    avisos: list[str] = []
    disponibles = dict(_widgets_de_entrada(raiz))
    # los widgets que ya no están (o ya no son de entrada) se avisan; el resto, combos primero
    pendientes = []
    for nombre, valor in estado.items():
        w = disponibles.get(nombre)
        if w is None:
            avisos.append(f"«{nombre}»: el campo ya no existe en esta versión.")
            continue
        pendientes.append((_prioridad(w), nombre, w, valor))
    for _prio, nombre, w, valor in sorted(pendientes, key=lambda t: t[0]):
        try:
            _aplicar(w, nombre, valor, avisos)
        except (TypeError, ValueError) as exc:
            avisos.append(f"«{nombre}»: no se pudo restaurar ({exc}).")
    return avisos


def _aplicar(w: QWidget, nombre: str, valor: Any, avisos: list[str]) -> None:
    if isinstance(w, (QSpinBox, QDoubleSpinBox)):
        minimo, maximo = w.minimum(), w.maximum()
        if not minimo <= valor <= maximo:
            avisos.append(f"«{nombre}»: {valor} está fuera del rango actual ({minimo:g} a {maximo:g}); "
                          "se ajusta al límite.")
        w.setValue(valor)
    elif isinstance(w, QComboBox):
        i = w.findText(str(valor))
        if i < 0:  # archivos de antes de que las listas llevaran tildes («Tierra comun», «Cordoba (Cordoba)»)
            buscado = sin_tildes(str(valor))
            i = next((k for k in range(w.count()) if sin_tildes(w.itemText(k)) == buscado), -1)
        if i >= 0:
            w.setCurrentIndex(i)
        elif w.isEditable():
            w.setEditText(str(valor))
        else:
            avisos.append(f"«{nombre}»: la opción «{valor}» ya no está disponible; se deja «{w.currentText()}».")
    elif isinstance(w, (QCheckBox, QRadioButton)):
        w.setChecked(bool(valor))
    elif isinstance(w, QLineEdit):
        w.setText(str(valor))
    elif isinstance(w, (QPlainTextEdit, QTextEdit)):
        w.setPlainText(str(valor))
    elif isinstance(w, QTableWidget):
        w.setRowCount(len(valor))
        for r, fila in enumerate(valor):
            for c in range(min(len(fila), w.columnCount())):
                w.setItem(r, c, QTableWidgetItem(str(fila[c])))
    else:
        raise TypeError("ya no es un campo de entrada")


# ---------------------------------------------------------------------------
# Archivo
# ---------------------------------------------------------------------------
def guardar_archivo(
    ruta: str | os.PathLike, herramienta: str, paginas: dict[str, dict[str, Any]],
    identificacion: dict[str, str] | None = None,
) -> None:
    """Escritura atómica (archivo temporal + `os.replace`): si se corta a mitad, el
    archivo anterior queda intacto."""
    contenido = {
        "tipo": TIPO_ARCHIVO, "version": VERSION_FORMATO, "herramienta": herramienta,
        "identificacion": identificacion or {}, "paginas": paginas,
    }
    destino = Path(ruta)
    fd, tmp = tempfile.mkstemp(dir=str(destino.parent) or ".", prefix=".tmp_", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(contenido, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, destino)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def leer_archivo(ruta: str | os.PathLike, herramienta: str) -> dict[str, Any]:
    """Lee y valida un archivo de datos de `herramienta`. Lanza `ArchivoDatosInvalido`
    con un mensaje para el usuario si no es un archivo de esta herramienta."""
    try:
        with open(ruta, encoding="utf-8") as fh:
            datos = json.load(fh)
    except (OSError, UnicodeDecodeError) as exc:
        raise ArchivoDatosInvalido(f"No se pudo leer el archivo: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ArchivoDatosInvalido(f"El archivo no es un JSON válido ({exc}).") from exc
    if not isinstance(datos, dict) or datos.get("tipo") != TIPO_ARCHIVO:
        raise ArchivoDatosInvalido("No es un archivo de datos de Ingro (guardado con «Guardar datos»).")
    if datos.get("herramienta") != herramienta:
        raise ArchivoDatosInvalido(
            f"El archivo es de {datos.get('herramienta')!r}, no de {herramienta}.")
    if int(datos.get("version", 0)) > VERSION_FORMATO:
        raise ArchivoDatosInvalido(
            "El archivo se guardó con una versión más nueva del programa: actualizalo para abrirlo.")
    if not isinstance(datos.get("paginas"), dict):
        raise ArchivoDatosInvalido("El archivo no tiene datos de pantallas.")
    return datos
