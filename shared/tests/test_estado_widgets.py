"""Guardar/abrir los datos de entrada de las pantallas (`ingro_brand.estado_widgets`)."""

import json

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import (  # noqa: E402
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QSpinBox,
    QTableWidget,
    QTextBrowser,
    QWidget,
)

from ingro_brand.archivo_datos import GestorDatos  # noqa: E402
from ingro_brand.estado_widgets import (  # noqa: E402
    ArchivoDatosInvalido,
    aplicar_estado,
    capturar_estado,
    guardar_archivo,
    leer_archivo,
)


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    yield a


class Pagina(QWidget):
    def __init__(self):
        super().__init__()
        self.base = QDoubleSpinBox()
        self.base.setRange(0.0, 10.0)
        self.base.setDecimals(3)
        self.base.setValue(0.48)
        self.n = QSpinBox()
        self.n.setRange(1, 9)
        self.material = QComboBox()
        self.material.addItems(["Concreto", "PVC", "Acero"])
        self.libre = QComboBox()
        self.libre.setEditable(True)
        self.libre.addItems(["a", "b"])
        self.activo = QCheckBox()
        self.nombre = QLineEdit()
        self.notas = QPlainTextEdit()
        self.tabla = QTableWidget(0, 2)
        self.tabla_resultado = QTableWidget(0, 2)
        self.tabla_resultado.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.memoria = QTextBrowser()
        self.etiqueta = QLabel("no se guarda")
        self._interno = QDoubleSpinBox()


def _llenar(p: Pagina):
    p.base.setValue(1.234)
    p.n.setValue(5)
    p.material.setCurrentText("Acero")
    p.libre.setEditText("otro valor")
    p.activo.setChecked(True)
    p.nombre.setText("Nave 2")
    p.notas.setPlainText("línea 1\nlínea 2")
    p.tabla.setRowCount(2)
    from PySide6.QtWidgets import QTableWidgetItem
    p.tabla.setItem(0, 0, QTableWidgetItem("Tramo A"))
    p.tabla.setItem(0, 1, QTableWidgetItem("12,5"))
    p.tabla.setItem(1, 0, QTableWidgetItem("Tramo B"))        # (1,1) queda vacío
    p.memoria.setPlainText("salida")


def test_captura_solo_widgets_de_entrada(app):
    p = Pagina()
    _llenar(p)
    e = capturar_estado(p)
    assert set(e) == {"base", "n", "material", "libre", "activo", "nombre", "notas", "tabla"}
    assert e["tabla"] == [["Tramo A", "12,5"], ["Tramo B", ""]]
    json.dumps(e)                                              # serializable


def test_ida_y_vuelta_restaura_todo(app):
    origen, destino = Pagina(), Pagina()
    _llenar(origen)
    avisos = aplicar_estado(destino, capturar_estado(origen))
    assert avisos == []
    assert destino.base.value() == pytest.approx(1.234)
    assert destino.n.value() == 5
    assert destino.material.currentText() == "Acero"
    assert destino.libre.currentText() == "otro valor"
    assert destino.activo.isChecked() and destino.nombre.text() == "Nave 2"
    assert destino.notas.toPlainText() == "línea 1\nlínea 2"
    assert destino.tabla.rowCount() == 2 and destino.tabla.item(0, 1).text() == "12,5"
    assert destino.tabla_resultado.rowCount() == 0             # las tablas de salida no se tocan


def test_avisos_de_lo_que_no_se_puede_restaurar(app):
    p = Pagina()
    avisos = aplicar_estado(p, {
        "material": "Hierro",            # ya no está en la lista
        "n": 99,                         # fuera de rango (1..9)
        "viejo": 3,                      # el campo ya no existe
        "etiqueta": "x",                 # no es un widget de entrada
    })
    texto = "\n".join(avisos)
    assert "Hierro" in texto and "fuera del rango" in texto and "«viejo»" in texto and "«etiqueta»" in texto
    assert p.material.currentText() == "Concreto"              # queda el valor por defecto
    assert p.n.value() == 9                                    # se ajusta al límite


def test_archivo_ida_y_vuelta_y_escritura_atomica(app, tmp_path):
    ruta = tmp_path / "datos.json"
    guardar_archivo(ruta, "Ingrohydra", {"Canales": {"base": 1.5}}, {"Obra": "X"})
    datos = leer_archivo(ruta, "Ingrohydra")
    assert datos["paginas"]["Canales"]["base"] == 1.5 and datos["identificacion"] == {"Obra": "X"}
    assert [f.name for f in tmp_path.iterdir()] == ["datos.json"]   # sin temporales sobrantes


def test_archivo_invalido_da_mensajes_claros(app, tmp_path):
    ruta = tmp_path / "x.json"
    ruta.write_text("no es json", encoding="utf-8")
    with pytest.raises(ArchivoDatosInvalido, match="JSON"):
        leer_archivo(ruta, "Ingrohydra")
    ruta.write_text(json.dumps({"hola": 1}), encoding="utf-8")
    with pytest.raises(ArchivoDatosInvalido, match="archivo de datos de Ingro"):
        leer_archivo(ruta, "Ingrohydra")
    guardar_archivo(ruta, "Ingrowind", {})
    with pytest.raises(ArchivoDatosInvalido, match="Ingrowind"):
        leer_archivo(ruta, "Ingrohydra")
    contenido = json.loads(ruta.read_text(encoding="utf-8"))
    contenido.update(herramienta="Ingrohydra", version=99)
    ruta.write_text(json.dumps(contenido), encoding="utf-8")
    with pytest.raises(ArchivoDatosInvalido, match="más nueva"):
        leer_archivo(ruta, "Ingrohydra")
    with pytest.raises(ArchivoDatosInvalido, match="No se pudo leer"):
        leer_archivo(tmp_path / "no_existe.json", "Ingrohydra")


class _Ident:
    def __init__(self):
        self.valor = {"Obra": "", "Comitente": "", "Profesional": ""}

    def datos(self):
        return dict(self.valor)

    def establecer(self, d):
        self.valor = dict(d)


def test_gestor_guarda_y_abre_varias_pantallas_con_identificacion(app, tmp_path):
    a, b = Pagina(), Pagina()
    _llenar(a)
    ident = _Ident()
    ident.valor["Obra"] = "Nave 7"
    g = GestorDatos("Ingrohydra", lambda: {"Uno": a, "Dos": b}, ident)
    ruta = str(tmp_path / "d.json")
    g.guardar_en(ruta)

    a2, b2, ident2 = Pagina(), Pagina(), _Ident()
    g2 = GestorDatos("Ingrohydra", lambda: {"Uno": a2, "Dos": b2}, ident2)
    assert g2.abrir_desde(ruta) == []
    assert a2.nombre.text() == "Nave 2" and ident2.valor["Obra"] == "Nave 7"

    # una pantalla que ya no existe se avisa pero lo demás se restaura
    g3 = GestorDatos("Ingrohydra", lambda: {"Uno": Pagina()}, _Ident())
    avisos = g3.abrir_desde(ruta)
    assert any("Dos" in x for x in avisos)
