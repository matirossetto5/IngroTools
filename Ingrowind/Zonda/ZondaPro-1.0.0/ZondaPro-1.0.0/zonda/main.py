import sys
from os.path import dirname
sys.path.append(dirname(dirname(__file__)))

from PyQt5 import QtWidgets, QtCore
from PyQt5.QtGui import QFontDatabase, QIcon

from zonda import __acercade__, recursos
from zonda.widgets.zonda import WidgetBienvenida


class _GuardaRueda(QtCore.QObject):
    """La rueda del mouse no cambia valores de spinboxes/combos/sliders;
    se reenvía al padre para que la página siga scrolleando."""

    def eventFilter(self, obj, event):
        if event.type() == QtCore.QEvent.Wheel and isinstance(
                obj, (QtWidgets.QAbstractSpinBox, QtWidgets.QComboBox,
                      QtWidgets.QSlider, QtWidgets.QDial)):
            padre = obj.parentWidget()
            if padre is not None:
                QtWidgets.QApplication.sendEvent(padre, event)
            else:
                event.ignore()
            return True
        return False


def main():
    app = QtWidgets.QApplication(sys.argv)
    app._guarda_rueda = _GuardaRueda(app)
    app.installEventFilter(app._guarda_rueda)
    app.setOrganizationName(__acercade__.__compania__)
    app.setOrganizationDomain(__acercade__.__web_compania__)
    app.setApplicationName(__acercade__.__nombre__)
    app.setWindowIcon(QIcon(":/iconos/zonda.ico"))
    app.setAttribute(QtCore.Qt.AA_DisableWindowContextHelpButton)
    app.setStyle("fusion")

    QFontDatabase.addApplicationFont(":/fuentes/Oswald-VariableFont_wght.ttf")

    qss = QtCore.QFile(":/qss/zonda.qss")
    if qss.open(QtCore.QFile.ReadOnly):
        app.setStyleSheet(qss.readAll().data().decode("utf-8"))

    widget = WidgetBienvenida()

    app.exec_()


if __name__ == "__main__":
    main()
