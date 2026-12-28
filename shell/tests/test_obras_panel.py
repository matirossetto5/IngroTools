import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from ingro_brand import obras
from ingro_shell import main_window as mw
from ingro_shell import obras_panel
from ingro_shell.obras_panel import DialogoObra, PanelObras


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_sin_obras_queda_sin_obra(qapp):
    panel = PanelObras()
    assert panel.obra() is None
    assert panel.combo.count() == 1
    assert not panel.boton_carpeta.isEnabled() and panel.archivos.isHidden()


def test_nueva_obra_la_crea_y_la_elige(qapp, monkeypatch):
    def exec_(self):
        self.campos["Obra"].setText("Edificio Las Lomas")
        self.campos["Comitente"].setText("Lomas SRL")
        return QDialog.Accepted
    monkeypatch.setattr(DialogoObra, "exec", exec_)
    panel = PanelObras()
    elegidas = []
    panel.obra_cambiada.connect(elegidas.append)
    obra = panel.nueva_obra()
    assert obra.carpeta.parent == obras.carpeta_raiz() and (obra.carpeta / "obra.json").exists()
    assert panel.obra().datos["Comitente"] == "Lomas SRL" and panel.obra().datos["Revisión"] == "0"
    assert elegidas[-1].carpeta == obra.carpeta
    assert panel.boton_carpeta.isEnabled()
    # la elección se recuerda al volver a abrir el tablero
    assert PanelObras().obra().carpeta == obra.carpeta


def test_dialogo_no_acepta_una_obra_sin_nombre(qapp, monkeypatch):
    avisos = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a: avisos.append(a)))
    dialogo = DialogoObra(None, "Nueva obra")
    dialogo._aceptar()
    assert avisos and dialogo.result() != QDialog.Accepted


def test_lista_los_archivos_por_herramienta_y_los_abre(qapp, monkeypatch):
    obra = obras.crear({"Obra": "Galpón"})
    (obra.carpeta_de("Ingrohydra") / "desagues.ihy").write_text("x")
    (obra.carpeta_de("Ingrowind") / "memoria.pdf").write_text("x")
    obra.carpeta_de("Entrepisos")  # carpeta vacía: no se lista
    panel = PanelObras()
    panel.recargar(seleccionar=str(obra.carpeta))
    grupos = [panel.archivos.topLevelItem(i) for i in range(panel.archivos.topLevelItemCount())]
    assert [g.text(0) for g in grupos] == ["Ingrohydra (1)", "Ingrowind (1)"]
    abiertos = []
    monkeypatch.setattr(obras_panel, "_abrir", abiertos.append)
    panel._abrir_item(grupos[1].child(0))
    assert abiertos == [obra.carpeta / "Ingrowind" / "memoria.pdf"]


def test_editar_los_datos_de_la_obra(qapp, monkeypatch):
    obra = obras.crear({"Obra": "Casa"})
    def exec_(self):
        self.campos["Ubicación"].setText("Rosario")
        return QDialog.Accepted
    monkeypatch.setattr(DialogoObra, "exec", exec_)
    panel = PanelObras()
    panel.recargar(seleccionar=str(obra.carpeta))
    panel.editar_obra()
    assert obras.leer(obra.carpeta).datos["Ubicación"] == "Rosario"


def test_el_tablero_abre_las_herramientas_dentro_de_la_obra_elegida(qapp, monkeypatch):
    obra = obras.crear({"Obra": "Nave"})
    lanzados = []

    class Proceso:
        log_path = None
        def poll(self):
            return None

    def launch(module, obra=None, archivo=None):
        lanzados.append((module.id, obra.carpeta if obra else None))
        return Proceso()
    monkeypatch.setattr(mw, "launch", launch)
    monkeypatch.setattr(mw.QTimer, "singleShot", staticmethod(lambda *a: None))
    ventana = mw.MainWindow()
    try:
        ventana.obras.recargar(seleccionar=str(obra.carpeta))
        ventana._open_module(mw.MODULES[0])
        ventana.obras.recargar(seleccionar="")
        ventana._open_module(mw.MODULES[1])
    finally:
        ventana._poll_timer.stop()
        ventana.close()
    assert lanzados == [(mw.MODULES[0].id, obra.carpeta), (mw.MODULES[1].id, None)]


def test_doble_clic_en_un_archivo_de_datos_lo_abre_en_su_herramienta(qapp, monkeypatch):
    obra = obras.crear({"Obra": "Depósito"})
    caso = obra.carpeta_de("Ingrohydra") / "caso.json"
    caso.write_text("{}")
    lanzados = []

    class Proceso:
        def poll(self):
            return None
    monkeypatch.setattr(mw, "launch", lambda module, obra=None, archivo=None: lanzados.append((module.id, archivo)) or Proceso())
    monkeypatch.setattr(mw.QTimer, "singleShot", staticmethod(lambda *a: None))
    ventana = mw.MainWindow()
    try:
        ventana.obras.recargar(seleccionar=str(obra.carpeta))
        ventana.obras._abrir_item(ventana.obras.archivos.topLevelItem(0).child(0))
        ventana._abrir_archivo("carpeta ajena", caso)
    finally:
        ventana._poll_timer.stop()
        ventana.close()
    assert lanzados == [("ingrohydra", caso)]
