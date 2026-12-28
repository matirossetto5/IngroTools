"""Selector de ubicación en un mapa interactivo (Leaflet + OpenStreetMap
embebido vía QWebEngineView). El usuario fija la ubicación con un clic o
arrastrando la chincheta, o buscando una dirección; ambos casos emiten
``location_changed`` con las coordenadas resultantes.

Requiere conexión a internet para los tiles del mapa y para la búsqueda de
direcciones (Nominatim), igual que la descarga de clima de PVGIS."""

from __future__ import annotations

import json

from PySide6.QtCore import QObject, QUrl, Signal, Slot
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

DEFAULT_LATITUDE = -34.6037
DEFAULT_LONGITUDE = -58.3816
DEFAULT_ZOOM = 5
SEARCH_ZOOM = 14

_MAP_HTML = """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
  integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=" crossorigin="" />
<style>
  html, body, #map { height: 100%; margin: 0; padding: 0; }
</style>
</head>
<body>
<div id="map"></div>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
  integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=" crossorigin=""></script>
<script src="qrc:///qtwebchannel/qwebchannel.js"></script>
<script>
  var bridge = null;
  new QWebChannel(qt.webChannelTransport, function(channel) {
      bridge = channel.objects.bridge;
  });

  var map = L.map('map').setView([__DEFAULT_LAT__, __DEFAULT_LNG__], __DEFAULT_ZOOM__);
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '&copy; colaboradores de OpenStreetMap'
  }).addTo(map);

  var marker = null;

  function placeMarker(lat, lng, notify) {
      if (marker === null) {
          marker = L.marker([lat, lng], {draggable: true}).addTo(map);
          marker.on('dragend', function() {
              var pos = marker.getLatLng();
              if (bridge) bridge.set_coordinates(pos.lat, pos.lng);
          });
      } else {
          marker.setLatLng([lat, lng]);
      }
      if (notify && bridge) bridge.set_coordinates(lat, lng);
  }

  map.on('click', function(e) {
      placeMarker(e.latlng.lat, e.latlng.lng, true);
  });

  window.ingromaSetMarker = function(lat, lng, zoom) {
      placeMarker(lat, lng, false);
      map.setView([lat, lng], zoom || map.getZoom());
  };

  window.ingromaSearch = function(query) {
      fetch('https://nominatim.openstreetmap.org/search?format=json&limit=1&q=' + encodeURIComponent(query))
          .then(function(r) { return r.json(); })
          .then(function(results) {
              if (!results.length) {
                  if (bridge) bridge.report_error('Sin resultados para «' + query + '».');
                  return;
              }
              var lat = parseFloat(results[0].lat);
              var lng = parseFloat(results[0].lon);
              placeMarker(lat, lng, true);
              map.setView([lat, lng], __SEARCH_ZOOM__);
          })
          .catch(function() {
              if (bridge) bridge.report_error('No se pudo buscar esa dirección (revisá tu conexión).');
          });
  };
</script>
</body>
</html>
"""

_MAP_HTML = (
    _MAP_HTML.replace("__DEFAULT_LAT__", str(DEFAULT_LATITUDE))
    .replace("__DEFAULT_LNG__", str(DEFAULT_LONGITUDE))
    .replace("__DEFAULT_ZOOM__", str(DEFAULT_ZOOM))
    .replace("__SEARCH_ZOOM__", str(SEARCH_ZOOM))
)


class _Bridge(QObject):
    coordinates_changed = Signal(float, float)
    error = Signal(str)

    @Slot(float, float)
    def set_coordinates(self, lat: float, lng: float) -> None:
        self.coordinates_changed.emit(lat, lng)

    @Slot(str)
    def report_error(self, message: str) -> None:
        self.error.emit(message)


class MapPicker(QWidget):
    """Mapa interactivo con buscador de dirección y chincheta arrastrable
    para elegir la ubicación de un proyecto."""

    location_changed = Signal(float, float)

    def __init__(self, parent=None):
        super().__init__(parent)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Buscar dirección o lugar…")
        self.search_edit.returnPressed.connect(self._search_address)
        search_button = QPushButton("Buscar")
        search_button.setObjectName("mapSearchButton")
        search_button.clicked.connect(self._search_address)

        search_row = QHBoxLayout()
        search_row.addWidget(self.search_edit)
        search_row.addWidget(search_button)

        self.view = QWebEngineView()
        self.view.setMinimumHeight(320)
        self.view.setHtml(_MAP_HTML, QUrl("https://local.ingromasolar/"))

        self.coords_label = QLabel("Hacé clic en el mapa o arrastrá la chincheta para fijar la ubicación.")
        self.coords_label.setObjectName("mapCoordsLabel")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(search_row)
        layout.addWidget(self.view)
        layout.addWidget(self.coords_label)

        self._channel = QWebChannel(self.view.page())
        self._bridge = _Bridge()
        self._bridge.coordinates_changed.connect(self._on_js_coordinates)
        self._bridge.error.connect(self._on_js_error)
        self._channel.registerObject("bridge", self._bridge)
        self.view.page().setWebChannel(self._channel)

    def set_coordinates(self, lat: float, lng: float, *, zoom: int | None = None) -> None:
        """Mueve la chincheta desde Python (por ej. cuando el usuario tipea
        la latitud/longitud a mano). No vuelve a emitir ``location_changed``."""
        zoom_js = f", {zoom}" if zoom is not None else ""
        self.view.page().runJavaScript(f"window.ingromaSetMarker({lat}, {lng}{zoom_js});")
        self._update_label(lat, lng)

    def _on_js_coordinates(self, lat: float, lng: float) -> None:
        self._update_label(lat, lng)
        self.location_changed.emit(lat, lng)

    def _on_js_error(self, message: str) -> None:
        self.coords_label.setText(message)

    def _update_label(self, lat: float, lng: float) -> None:
        self.coords_label.setText(f"Ubicación seleccionada: {lat:.5f}, {lng:.5f}")

    def _search_address(self) -> None:
        query = self.search_edit.text().strip()
        if not query:
            return
        self.coords_label.setText(f"Buscando «{query}»…")
        self.view.page().runJavaScript(f"window.ingromaSearch({json.dumps(query)});")
