"""Visor 3D propio con QPainter para las escenas de ``reportes/escena_3d.py``.

Proyección ortográfica, caras traseras ocultas y orden de pintado por profundidad (la nave es convexa: alcanza para
que se vea bien), sombreado plano con una luz que acompaña a la cámara, sombra en el piso, flechas con punta
rellena, rótulos con fondo, leyenda de colores, ejes de referencia y vistas predefinidas.

Mouse: botón izquierdo rota, derecho (o Mayús + izquierdo) desplaza, rueda hace zoom, doble clic restablece.
Al pasar sobre una cara se resalta y un cartel muestra su zona, Cp y p."""

from __future__ import annotations

import math

from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetricsF,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QToolTip, QWidget

from reportes import unidades as un
from reportes.escena_3d import Camara, Escena, Proyector, encuadre, paleta_leyenda

from .flujo_viento import FlujoViento

# (texto, giro, inclinación)
VISTAS = (
    ("3D", -58.0, 24.0),
    ("Planta", -90.0, 90.0),
    ("Frente", -90.0, 0.0),
    ("Lateral", 0.0, 0.0),
)
_LUZ = (-0.35, 0.55, 0.76)  # dirección de la luz en coordenadas de cámara (derecha, arriba, hacia la cámara)
_FONDO_ARRIBA = QColor("#f7f9fc")
_FONDO_ABAJO = QColor("#e8edf3")
_TEXTO = QColor("#1f2937")
_TEXTO_SUAVE = QColor("#6b7280")


def _qcolor(rgb, alfa: int = 255) -> QColor:
    return QColor(rgb[0], rgb[1], rgb[2], alfa)


def _sombrear(rgb, intensidad: float) -> QColor:
    return QColor(*(max(0, min(255, round(c * intensidad))) for c in rgb))


class Visor3D(QWidget):
    """Muestra una ``Escena``; conserva la cámara al cambiar de escena (el usuario no pierde el ángulo)."""

    caraSeleccionada = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.escena = Escena()
        self.camara = Camara()
        self._arrastre: tuple[QPointF, Qt.MouseButton, bool] | None = None
        self._sobre: int | None = None  # índice de la cara bajo el mouse
        self._poligonos: list[tuple[int, QPolygonF]] = []  # caras visibles proyectadas, de adelante hacia atrás
        self._flujo: FlujoViento | None = None
        self._animando = False
        self._reloj = QElapsedTimer()
        self._temporizador = QTimer(self)
        self._temporizador.setInterval(33)
        self._temporizador.timeout.connect(self._paso_animacion)
        self._fondo: QPixmap | None = None  # escena sin partículas, para no redibujarla en cada cuadro
        self._clave_fondo: tuple | None = None
        self.setMouseTracking(True)
        self.setMinimumSize(320, 260)
        self.setFocusPolicy(Qt.StrongFocus)

        self._botones = QWidget(self)
        fila = QHBoxLayout(self._botones)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(4)
        estilo = ("QPushButton { background: rgba(255,255,255,0.92); border: 1px solid #d5dce5; border-radius: 6px;"
                  " padding: 3px 10px; color: #334155; font-size: 12px; }"
                  " QPushButton:hover { background: #ffffff; border-color: #9fb3c8; }")
        for texto, giro, incl in VISTAS:
            b = QPushButton(texto)
            b.setStyleSheet(estilo)
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(f"Vista {texto.lower()}")
            if texto == "3D":
                b.clicked.connect(self.restablecer)
            else:
                b.clicked.connect(lambda _=False, g=giro, i=incl: self.ir_a_vista(g, i))
            fila.addWidget(b)
        self._boton_viento = QPushButton("▶ Viento")
        self._boton_viento.setCheckable(True)
        self._boton_viento.setStyleSheet(estilo + " QPushButton:checked { background: #1d5fa8; color: white;"
                                                  " border-color: #1d5fa8; }")
        self._boton_viento.setToolTip("Animación esquemática del viento sobre la estructura (líneas de corriente "
                                      "cualitativas, no un cálculo de fluidos)")
        self._boton_viento.clicked.connect(self.animar_viento)
        fila.insertWidget(0, self._boton_viento)
        b = QPushButton("⟲")
        b.setStyleSheet(estilo)
        b.setToolTip("Restablecer la vista (también: doble clic)")
        b.clicked.connect(self.restablecer)
        fila.addWidget(b)

    # ------------------------------------------------------------------ API
    def sizeHint(self) -> QSize:  # noqa: N802 -- API de Qt
        return QSize(900, 600)

    def mostrar(self, escena: Escena) -> None:
        # Al cambiar de tipo de vista (otra orientación inicial) se encuadra de nuevo; si no, se respeta la cámara.
        cambia = escena.vista != self.escena.vista and escena.caras
        self.escena = escena
        self._sobre = None
        self._flujo = FlujoViento(escena)
        self._boton_viento.setVisible(self._flujo.valido)
        self._botones.adjustSize()
        self.resizeEvent(None)
        if self._animando and not self._flujo.valido:
            self.animar_viento(False)
        if cambia:
            self.restablecer()
        self.update()

    def animar_viento(self, activar: bool | None = None) -> None:
        """Enciende o apaga la animación del viento (solo si la escena tiene una dirección de viento)."""
        activar = self._boton_viento.isChecked() if activar is None else activar
        self._animando = bool(activar) and self._flujo is not None and self._flujo.valido
        self._boton_viento.setChecked(self._animando)
        self._boton_viento.setText("■ Viento" if self._animando else "▶ Viento")
        if self._animando:
            self._reloj.start()
            self._temporizador.start()
        else:
            self._temporizador.stop()
        self.update()

    def _paso_animacion(self) -> None:
        dt = self._reloj.restart() / 1000.0
        if self._flujo is not None:
            self._flujo.avanzar(dt)
        self.update()

    def ir_a_vista(self, giro: float, inclinacion: float) -> None:
        self.camara.giro, self.camara.inclinacion = giro, inclinacion
        self.camara.zoom, self.camara.desplazamiento = 1.0, (0.0, 0.0)
        self.update()

    def restablecer(self) -> None:
        self.ir_a_vista(*(self.escena.vista or VISTAS[0][1:]))

    def imagen(self, ancho: int = 1400, alto: int = 900, escala: float = 1.0) -> QImage:
        """Render a imagen (para exportar o probar sin ventana); ``escala`` > 1 da más resolución con el mismo
        aspecto (texto y trazos escalan juntos)."""
        img = QImage(round(ancho * escala), round(alto * escala), QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.white)
        p = QPainter(img)
        p.scale(escala, escala)
        self._pintar(p, ancho, alto)
        p.end()
        return img

    # ------------------------------------------------------------------ eventos
    def resizeEvent(self, event) -> None:  # noqa: N802
        self._botones.adjustSize()
        self._botones.move(self.width() - self._botones.width() - 12, 12)
        if event is not None:
            super().resizeEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        pan = event.button() in (Qt.RightButton, Qt.MiddleButton) or bool(event.modifiers() & Qt.ShiftModifier)
        self._arrastre = (event.position(), event.button(), pan)
        self.setCursor(Qt.ClosedHandCursor if not pan else Qt.SizeAllCursor)
        QToolTip.hideText()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        pos = event.position()
        if self._arrastre is None:
            self._actualizar_sobre(pos, event.globalPosition().toPoint())
            return
        previo, _boton, pan = self._arrastre
        dx, dy = pos.x() - previo.x(), pos.y() - previo.y()
        if pan:
            ox, oy = self.camara.desplazamiento
            self.camara.desplazamiento = (ox + dx, oy + dy)
        else:
            self.camara.giro -= dx * 0.45
            self.camara.inclinacion += dy * 0.35
            self.camara.limitar()
        self._arrastre = (pos, _boton, pan)
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._arrastre = None
        self.unsetCursor()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        self.restablecer()

    def wheelEvent(self, event) -> None:  # noqa: N802
        factor = 1.12 if event.angleDelta().y() > 0 else 1 / 1.12
        self.camara.zoom *= factor
        self.camara.limitar()
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        if self._sobre is not None:
            self._sobre = None
            self.update()

    def _actualizar_sobre(self, pos: QPointF, global_pos) -> None:
        nuevo = next((i for i, pol in self._poligonos if pol.containsPoint(pos, Qt.OddEvenFill)), None)
        if nuevo != self._sobre:
            self._sobre = nuevo
            self.update()
            if nuevo is None:
                QToolTip.hideText()
            else:
                cara = self.escena.caras[nuevo]
                if cara.titulo or cara.detalle:
                    QToolTip.showText(global_pos, f"<b>{cara.titulo}</b><br>{cara.detalle.replace(chr(10), '<br>')}",
                                      self)
                self.caraSeleccionada.emit(cara.titulo)

    # ------------------------------------------------------------------ pintado
    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        if not (self._animando and self._flujo is not None):
            self._pintar(p, self.width(), self.height())
            p.end()
            return
        # Con la animación, la escena se pinta una vez en un fondo y cada cuadro solo dibuja las partículas encima.
        ancho, alto = self.width(), self.height()
        ratio = self.devicePixelRatioF()
        c = self.camara
        clave = (ancho, alto, ratio, c.giro, c.inclinacion, c.zoom, c.desplazamiento, id(self.escena), self._sobre)
        if self._fondo is None or clave != self._clave_fondo:
            self._fondo = QPixmap(round(ancho * ratio), round(alto * ratio))
            self._fondo.setDevicePixelRatio(ratio)
            pf = QPainter(self._fondo)
            self._pintar(pf, ancho, alto)
            pf.end()
            self._clave_fondo = clave
        p.drawPixmap(0, 0, self._fondo)
        p.setRenderHint(QPainter.Antialiasing)
        self._pintar_flujo(p, ancho, alto)
        p.end()

    def _pintar_flujo(self, p: QPainter, ancho: int, alto: int) -> None:
        """Estelas del viento con la cámara actual; las partículas tapadas por una cara de la estructura se atenúan."""
        esc = self.escena
        reserva_abajo = 70 if esc.leyenda else 20
        proy = encuadre(esc, self.camara, ancho, alto - reserva_abajo - 50)
        proy.oy += 50
        hacia = proy.hacia
        caras = [(esc.caras[i], pol) for i, pol in self._poligonos]
        for estela, vida in zip(self._flujo.estelas(), self._flujo.intensidades(), strict=True):
            if len(estela) < 2 or vida <= 0.01:
                continue
            cabeza = estela[-1]
            sx, sy = proy(cabeza)
            tapada = False
            for cara, pol in caras:
                if not pol.containsPoint(QPointF(sx, sy), Qt.OddEvenFill):
                    continue
                n, q = cara.normal, cara.poligono[0]
                den = sum(n[k] * hacia[k] for k in range(3))
                if den > 1e-6 and sum(n[k] * (q[k] - cabeza[k]) for k in range(3)) / den > 0:
                    tapada = True  # la cara pasa entre la cámara y la partícula
                    break
            n_pts = len(estela)
            pts = [QPointF(*proy(q)) for q in estela]
            for k in range(1, n_pts):
                alfa = (k / n_pts) ** 1.6 * (60 if tapada else 215) * vida
                p.setPen(QPen(QColor(24, 96, 168, int(alfa)), 0.6 + 1.5 * k / n_pts, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(pts[k - 1], pts[k])
            if not tapada:  # cabeza brillante: se lee mejor hacia dónde va cada línea
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(120, 190, 255, int(230 * vida)))
                p.drawEllipse(pts[-1], 1.8, 1.8)

    def _pintar(self, p: QPainter, ancho: int, alto: int) -> None:
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        fondo = QLinearGradient(0, 0, 0, alto)
        fondo.setColorAt(0, _FONDO_ARRIBA)
        fondo.setColorAt(1, _FONDO_ABAJO)
        p.fillRect(QRectF(0, 0, ancho, alto), fondo)

        esc = self.escena
        if not esc.caras:
            p.setPen(_TEXTO_SUAVE)
            p.setFont(QFont(p.font().family(), 11))
            p.drawText(QRectF(0, 0, ancho, alto), Qt.AlignCenter, esc.aviso or "Sin datos para dibujar.")
            self._poligonos = []
            return

        reserva_abajo = 70 if esc.leyenda else 20
        proy = encuadre(esc, self.camara, ancho, alto - reserva_abajo - 50)
        proy.oy += 50  # lugar para el título
        derecha, arriba, hacia = proy.derecha, proy.arriba, proy.hacia
        luz = tuple(_LUZ[0] * derecha[k] + _LUZ[1] * arriba[k] + _LUZ[2] * hacia[k] for k in range(3))

        self._pintar_piso(p, proy)

        visibles, traseras = [], []
        for i, cara in enumerate(esc.caras):
            (visibles if self.camara.ve(cara.normal) else traseras).append(i)

        # Flechas de las caras ocultas: tenues, detrás de la nave (así se lee también la cara de atrás).
        for f in esc.flechas:
            if f.normal_cara is not None and not self.camara.ve(f.normal_cara):
                self._flecha(p, proy, f, alfa=70, rotular=False)

        def prof(cara) -> float:
            return sum(proy.profundidad(q) for q in cara.poligono) / len(cara.poligono)

        # Orden del pintor por capa, luego por cuerpo (sólidos enteros) y luego por cara.
        prof_cuerpo: dict[int, list[float]] = {}
        for cara in esc.caras:
            if cara.cuerpo is not None:
                prof_cuerpo.setdefault(cara.cuerpo, []).append(prof(cara))

        def clave(i: int) -> tuple[int, float, float]:
            cara = esc.caras[i]
            propia = prof(cara)
            cuerpo = (sum(prof_cuerpo[cara.cuerpo]) / len(prof_cuerpo[cara.cuerpo])
                      if cara.cuerpo is not None else propia)
            return cara.capa, cuerpo, propia

        orden = sorted(visibles, key=clave)
        self._poligonos = []
        for i in orden:
            cara = esc.caras[i]
            pol = QPolygonF([QPointF(*proy(q)) for q in cara.poligono])
            n = cara.normal
            intensidad = 0.78 + 0.26 * max(0.0, n[0] * luz[0] + n[1] * luz[1] + n[2] * luz[2])
            p.setBrush(_sombrear(cara.color, intensidad))
            if cara.borde:
                p.setPen(QPen(QColor(51, 71, 91, 200), 1.1, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            else:  # sin arista: se repite el relleno para tapar la junta entre caras vecinas
                p.setPen(QPen(_sombrear(cara.color, intensidad), 0.8))
            p.drawPolygon(pol)
            self._poligonos.insert(0, (i, pol))
        if self._sobre is not None:
            pol = next((pol for i, pol in self._poligonos if i == self._sobre), None)
            if pol is not None:
                p.setBrush(QColor(255, 255, 255, 50))
                p.setPen(QPen(QColor("#0f172a"), 2.4))
                p.drawPolygon(pol)

        for linea in esc.lineas:
            p.setPen(QPen(_qcolor(linea.color), linea.grosor, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(*proy(linea.a)), QPointF(*proy(linea.b)))

        for cota in esc.cotas:
            self._cota(p, proy, cota)
        rotulados: set[int] = set()
        self._rotulos_dibujados: list[QRectF] = []  # para que un rótulo no tape a otro
        self._rotulos_pendientes: list[tuple] = []  # se dibujan al final: ninguna flecha los cruza por encima
        for f in esc.flechas:
            if f.normal_cara is None or self.camara.ve(f.normal_cara):
                grupo = f.grupo if f.grupo is not None else id(f)
                rotular = bool(f.rotulo) and grupo not in rotulados
                if rotular:
                    rotulados.add(grupo)
                self._flecha(p, proy, f, rotular=rotular)
        if esc.viento is not None:
            self._flecha(p, proy, esc.viento, punta=20.0)
        for args, kwargs in self._rotulos_pendientes:
            self._rotulo(p, *args, **kwargs)
        self._rotulos_pendientes = []

        self._titulo(p, esc)
        if esc.leyenda is not None:
            self._leyenda(p, ancho, alto)
        self._ejes(p, proy, alto)

    def _pintar_piso(self, p: QPainter, proy: Proyector) -> None:
        if not self.escena.huella:
            return
        xs = [q[0] for q in self.escena.huella]
        ys = [q[1] for q in self.escena.huella]
        extra = 0.25 * max(max(xs) - min(xs), max(ys) - min(ys))
        x0, x1, y0, y1 = min(xs) - extra, max(xs) + extra, min(ys) - extra, max(ys) + extra
        if self.camara.inclinacion > 3:
            piso = QPolygonF([QPointF(*proy(q)) for q in ((x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0))])
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 120))
            p.drawPolygon(piso)
            # Grilla suave del piso.
            p.setPen(QPen(QColor(148, 163, 184, 60), 1))
            paso = _paso_grilla(max(x1 - x0, y1 - y0))
            x = math.ceil(x0 / paso) * paso
            while x <= x1:
                p.drawLine(QPointF(*proy((x, y0, 0))), QPointF(*proy((x, y1, 0))))
                x += paso
            y = math.ceil(y0 / paso) * paso
            while y <= y1:
                p.drawLine(QPointF(*proy((x0, y, 0))), QPointF(*proy((x1, y, 0))))
                y += paso
        # Sombra: la huella corrida hacia atrás, en capas cada vez más tenues.
        cx = sum(xs) / len(xs)
        cy = sum(ys) / len(ys)
        for k, alfa in ((1.06, 18), (1.03, 22), (1.0, 28)):
            sombra = QPolygonF([QPointF(*proy((cx + (q[0] - cx) * k, cy + (q[1] - cy) * k, 0)))
                                for q in self.escena.huella])
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(15, 23, 42, alfa))
            p.drawPolygon(sombra)

    def _flecha(self, p: QPainter, proy: Proyector, f, alfa: int = 255, rotular: bool = True,
                punta: float = 10.0) -> None:
        a = QPointF(*proy(f.desde))
        b = QPointF(*proy(f.hasta))
        dx, dy = b.x() - a.x(), b.y() - a.y()
        largo = math.hypot(dx, dy)
        color = _qcolor(f.color, alfa)
        if largo < 2:  # flecha vista de punta: un punto
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawEllipse(b, 3.5, 3.5)
        else:
            ux, uy = dx / largo, dy / largo
            punta = min(punta, largo * 0.5)
            ancho_punta = punta * 0.5
            base = QPointF(b.x() - ux * punta, b.y() - uy * punta)
            if alfa == 255:  # halo claro: la flecha se lee también sobre caras del mismo color
                p.setPen(QPen(QColor(255, 255, 255, 170), f.grosor + 2.4, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(a, base)
            p.setPen(QPen(color, f.grosor, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(a, base)
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawPolygon(QPolygonF([b, QPointF(base.x() - uy * ancho_punta, base.y() + ux * ancho_punta),
                                     QPointF(base.x() + uy * ancho_punta, base.y() - ux * ancho_punta)]))
        if rotular and f.rotulo:
            # Rótulo en el extremo exterior: cola en presión (la flecha llega), punta en succión (la flecha sale);
            # corrido en la dirección de la flecha para no taparla.
            extremo = a if f.normal_cara is None or f.rotulo.startswith("+") else b
            if largo >= 2:
                s = -1 if extremo is a else 1
                extremo = QPointF(extremo.x() + s * dx / largo * 16, extremo.y() + s * dy / largo * 12 + 10)
            pendientes = getattr(self, "_rotulos_pendientes", None)
            args = (extremo, f.rotulo, color if f.normal_cara is not None else _TEXTO)
            kwargs = {"negrita": True, "grande": f.normal_cara is None}
            if pendientes is not None:
                pendientes.append((args, kwargs))
            else:
                self._rotulo(p, *args, **kwargs)

    def _rotulo(self, p: QPainter, punto: QPointF, texto: str, color: QColor, negrita: bool = False,
                grande: bool = False, fondo: bool = True) -> None:
        fuente = QFont(p.font().family(), 11 if grande else 9)
        fuente.setBold(negrita)
        p.setFont(fuente)
        fm = QFontMetricsF(fuente)
        w, h = fm.horizontalAdvance(texto) + 12, fm.height() + 4
        r = QRectF(punto.x() - w / 2, punto.y() - h - 4, w, h)
        ocupados = getattr(self, "_rotulos_dibujados", None)
        if ocupados is not None:
            for k in range(1, 9):  # corre el rótulo hacia arriba y abajo hasta que no pise a otro
                if not any(r.adjusted(-2, -1, 2, 1).intersects(o) for o in ocupados):
                    break
                r = QRectF(r.x(), punto.y() - h - 4 + ((-1) ** k) * ((k + 1) // 2) * (h + 2), w, h)
            ocupados.append(r)
        if fondo:
            p.setPen(QPen(QColor(color.red(), color.green(), color.blue(), 90), 1))
            p.setBrush(QColor(255, 255, 255, 235))
            p.drawRoundedRect(r, h / 2, h / 2)
        p.setPen(color)
        p.drawText(r, Qt.AlignCenter, texto)

    def _cota(self, p: QPainter, proy: Proyector, cota) -> None:
        off = cota.desplazamiento
        a3 = (cota.a[0] + off[0], cota.a[1] + off[1], cota.a[2] + off[2])
        b3 = (cota.b[0] + off[0], cota.b[1] + off[1], cota.b[2] + off[2])
        a, b = QPointF(*proy(a3)), QPointF(*proy(b3))
        color = QColor(71, 85, 105)
        p.setPen(QPen(QColor(71, 85, 105, 110), 1, Qt.DashLine))
        p.drawLine(QPointF(*proy(cota.a)), a)
        p.drawLine(QPointF(*proy(cota.b)), b)
        p.setPen(QPen(color, 1.3))
        p.drawLine(a, b)
        dx, dy = b.x() - a.x(), b.y() - a.y()
        largo = math.hypot(dx, dy)
        if largo > 1:
            ux, uy = dx / largo, dy / largo
            for q, s in ((a, 1), (b, -1)):  # remates oblicuos, estilo plano
                p.drawLine(QPointF(q.x() - 5 * (ux - uy) * s, q.y() - 5 * (uy + ux) * s),
                           QPointF(q.x() + 5 * (ux - uy) * s, q.y() + 5 * (uy + ux) * s))
        medio = QPointF((a.x() + b.x()) / 2, (a.y() + b.y()) / 2 + 10)
        self._rotulo(p, medio, cota.texto, color)

    def _titulo(self, p: QPainter, esc: Escena) -> None:
        f = QFont(p.font().family(), 12)
        f.setBold(True)
        p.setFont(f)
        p.setPen(_TEXTO)
        p.drawText(QPointF(16, 26), esc.titulo)
        p.setFont(QFont(p.font().family(), 9))
        p.setPen(_TEXTO_SUAVE)
        p.drawText(QPointF(16, 45), esc.subtitulo)

    def _leyenda(self, p: QPainter, ancho: int, alto: int) -> None:
        ley = self.escena.leyenda
        w = min(460.0, ancho * 0.6)
        x0, y0, h = (ancho - w) / 2, alto - 46, 10.0
        grad = QLinearGradient(x0, 0, x0 + w, 0)
        for t, rgb in paleta_leyenda():
            grad.setColorAt((t + 1) / 2, _qcolor(rgb))
        camino = QPainterPath()
        camino.addRoundedRect(QRectF(x0, y0, w, h), 5, 5)
        p.setPen(QPen(QColor(148, 163, 184), 0.8))
        p.setBrush(QBrush(grad))
        p.drawPath(camino)
        p.setFont(QFont(p.font().family(), 8))
        for k in range(5):
            t = -1 + k / 2
            x = x0 + w * (t + 1) / 2
            p.setPen(QPen(QColor(100, 116, 139), 1))
            p.drawLine(QPointF(x, y0 + h), QPointF(x, y0 + h + 3))
            p.setPen(_TEXTO_SUAVE)
            p.drawText(QRectF(x - 30, y0 + h + 3, 60, 14), Qt.AlignCenter, _marca(t * ley.p_max_kn))
        f = QFont(p.font().family(), 8)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(40, 90, 155))
        p.drawText(QRectF(x0 - 130, y0 - 3, 122, 16), Qt.AlignRight | Qt.AlignVCenter, "← succión")
        p.setPen(QColor(163, 58, 41))
        p.drawText(QRectF(x0 + w + 8, y0 - 3, 130, 16), Qt.AlignLeft | Qt.AlignVCenter, "presión →")
        p.setPen(_TEXTO_SUAVE)
        p.setFont(QFont(p.font().family(), 8))
        p.drawText(QRectF(x0, y0 - 18, w, 14), Qt.AlignCenter, ley.titulo)

    def _ejes(self, p: QPainter, proy: Proyector, alto: int) -> None:
        """Ejes de referencia x, y, z abajo a la izquierda."""
        o = QPointF(48, alto - 44)
        p.setFont(QFont(p.font().family(), 8))
        for eje, texto, color in (((1, 0, 0), "x", QColor("#b45309")), ((0, 1, 0), "y", QColor("#047857")),
                                  ((0, 0, 1), "z", QColor("#1d4ed8"))):
            dx = 24 * sum(eje[k] * proy.derecha[k] for k in range(3))
            dy = -24 * sum(eje[k] * proy.arriba[k] for k in range(3))
            fin = QPointF(o.x() + dx, o.y() + dy)
            p.setPen(QPen(color, 2, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(o, fin)
            if math.hypot(dx, dy) > 6:
                m = math.hypot(dx, dy)
                p.drawText(QRectF(fin.x() + dx / m * 8 - 6, fin.y() + dy / m * 8 - 7, 12, 14), Qt.AlignCenter, texto)


def _marca(v: float) -> str:
    """Marca de la barra de colores en la unidad elegida; el cero va sin signo ni decimales."""
    texto = un.fmt_valor(v, 2, True)
    return "0" if float(texto) == 0 else texto


def _paso_grilla(extension: float) -> float:
    crudo = extension / 12
    pot = 10 ** math.floor(math.log10(max(crudo, 1e-9)))
    for m in (1, 2, 5, 10):
        if crudo <= m * pot:
            return m * pot
    return 10 * pot


def imagen_escena(escena: Escena, ancho: int = 1000, alto: int = 620, escala: float = 1.5) -> QImage:
    """Escena -> QImage (para incrustar el modelo 3D en la memoria en pantalla)."""
    visor = Visor3D()
    visor.mostrar(escena)
    return visor.imagen(ancho, alto, escala)


def renderizar(escena: Escena, camara: Camara | None = None, ancho: int = 1150, alto: int = 720,
               escala: float = 2.5):
    """Escena -> arreglo numpy RGBA (alto x ancho x 4) para insertar en el PDF con matplotlib."""
    import numpy as np

    visor = Visor3D()
    if camara is not None:
        visor.camara = camara
    visor.mostrar(escena)
    img = visor.imagen(ancho, alto, escala).convertToFormat(QImage.Format_RGBA8888)
    visor.deleteLater()
    ptr = img.constBits()
    arr = np.frombuffer(ptr, dtype=np.uint8, count=img.sizeInBytes()).reshape(img.height(), img.bytesPerLine())
    return arr[:, : img.width() * 4].reshape(img.height(), img.width(), 4).copy()
