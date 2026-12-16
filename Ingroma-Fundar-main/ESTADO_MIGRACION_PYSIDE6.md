# Migración de Ingroma Fundar a PySide6 — estado

> **Migración terminada (2026-10-08).** La interfaz Tkinter (`fundar/ui/`) se retiró; sigue en el historial de
> git. La interfaz es `fundar/ui_pyside/` (`python run_ui_qt.py`, alias `python run_ui.py`). Este documento queda
> como registro de cómo se hizo y de las decisiones; **las menciones a «la Tkinter» o a `fundar/ui/` de abajo son
> históricas** (describen lo que había antes). El controlador pasó de `fundar/ui/controlador.py` a `fundar/controlador.py`
> y los logos de `fundar/ui/assets/` a `fundar/assets/` (los usa el informe PDF).

## 1. Qué es esto

Ingroma Fundar tiene su UI completa en Tkinter (`fundar/ui/`, `python
run_ui.py`). Este documento trackea la migración incremental a **PySide6**
(mismo look de plataforma que Ingroma Solar e Ingrohydra), paso 2 del
roadmap del monorepo (ver `README.md` de `IngroTools/`, sección "Próximos
pasos").

**La interfaz Tkinter sigue siendo la forma normal de uso** hasta que la
migración esté completa — no se tocó `fundar/ui/` ni `run_ui.py`.

## 2. Por qué esta migración es más grande que la de Ingrohydra

`fundar/ui/app.py` es una única clase (`FundarApp`, ~2300 líneas) con 5
pestañas (Cargas, Geometría y datos, Vista 3D, Cómputos, Informe), más
`app_combinada.py` (bases combinadas), `controlador.py` (glue, sin
dependencia de Tkinter) y `proyectos.py` (gestión de proyectos + plano de
replanteo con zoom/pan). En total ~4600 líneas de UI. Por eso se migra
**pestaña por pestaña**, no de una vez.

El núcleo (`fundar/core`, `fundar/calculo`, `fundar/reporte`) ya está 100%
separado de la UI — `fundar/ui/controlador.py` no importa `tkinter` en
ningún lado, solo recibe/devuelve `dict`s de strings. Por eso la migración
es "solo" de widgets: la UI nueva reusa `fundar.ui.controlador` tal cual.

## 3. Convención de carpetas

- `fundar/ui/` — Tkinter, **sin tocar**, sigue siendo la app completa.
- `fundar/ui_pyside/` — PySide6, nueva, incompleta. Estructura (mismo
  patrón que `Ingrohydra/ui/`):
  - `app.py` — entry point (`python -m fundar.ui_pyside.app`, o
    `python run_ui_qt.py` desde la raíz).
  - `estado.py` — `EstadoFundacion`: estado compartido entre pestañas (sección 4b).
  - `descripciones.py` — tooltips de cada variable (copia de la Tkinter).
  - `main_window.py` — ventana principal, barra de marca + `QTabWidget` + barra de estado.
  - `pages/` — una página por pestaña de la app original.
    - `cargas_page.py` — **migrada** (ver sección 4).
    - `datos_page.py` — **migrada**: pestaña «Geometría y datos» (sección 4b).
    - `vista3d_page.py`, `computos_page.py` — **migradas** (sección 4c).
    - `informe_page.py` — **migrada**: Informe + exportar PDF/Word (sección 4d).
  - `informe_html.py` — informe -> HTML (sin Qt); `esquema_cargas.py` — esquema de cargas;
    `dialogos.py` — flujo de `python-docx` faltante (versión Qt de `ui/dialogos.py`).
  - `esquemas.py` — visor de planta/cortes (figuras del PDF), usado por `datos_page.py`.
  - `modelo.py` — lectura tolerante de campos y excentricidad para los dibujos en vivo.
    - `combinada_page.py` — **migrada**: base combinada de N columnas (sección 4e).
    - (`placeholder_page.py` — borrada: ya no quedan páginas provisorias)
- `run_ui_qt.py` (raíz) — lanzador con chequeo de dependencia (`PySide6`),
  mismo patrón que `run_ui.py`.
- `requirements.txt` — `PySide6>=6.7` agregado al final, con nota de que es
  solo para la UI nueva (la Tkinter no la necesita).

No se llamó a la carpeta nueva `ui/` (como en Ingrohydra) porque ese nombre
ya lo usa la Tkinter acá — para no forzar un rename de `fundar/ui/` que
rompería los 6 archivos `tests/test_ui_*.py` que la importan.

## 4. Pestaña migrada: "Cargas"

`fundar/ui_pyside/pages/cargas_page.py`. Mismo alcance funcional que
`FundarApp._build_cargas` (Tkinter):

- Coeficientes de combinación (f1, f2, factor viento, industrial),
  bloqueados por defecto con botón "Editar coeficientes" / "Restaurar
  según CIRSOC".
- Tabla de hipótesis de carga editable (`QTableWidget`, combo de tipo por
  fila), con "+ Agregar hipótesis" / "Quitar seleccionada". Precargada con
  `ctrl.hipotesis_por_defecto()` (3 filas: peso propio, sobrecarga, viento).
- Tabla de combinaciones generadas (solo lectura), poblada al calcular.
- Botón "Calcular" + estado (VERIFICA / NO VERIFICA / error), llamando a
  `fundar.ui.controlador.calcular_desde_hipotesis`.

**Ya no usa datos por defecto** (desde la migración de «Geometría y datos»): calcula con los datos reales del estado compartido.

**No migrado en esta pestaña** (quedó en la versión Tkinter, portar si
hace falta): el esquema visual de cargas aplicadas (dibujo sobre la base,
`_dibujar_cargas` en `app.py`) y la edición de una hipótesis por clic en la
tabla (acá se edita destilando y volviendo a agregar).

## 4b. Estado compartido y «Geometría y datos» (migradas)

**Decisión de arquitectura (cerrada):** un único `EstadoFundacion` (`estado.py`, un `QObject`)
guarda `campos` (el mismo `dict` de textos que consume `fundar.ui.controlador`) e `hipotesis`.
Las pestañas lo leen y escriben; cada cambio emite `datos_cambiaron` y agenda un recálculo con
retardo de 300 ms (igual que la Tkinter: `_programar_recalculo`); al terminar emite
`resultado_cambiado` con `resultado`, `combos`, `texto_estado`, `nivel_estado` y `mensaje`.
`reemplazar(campos, hipotesis)` carga otro conjunto completo (abrir proyecto) y las pestañas
se repueblan por `datos_reemplazados`. Resultado: no hay botón «Calcular» por pestaña (el de
Cargas solo fuerza el recálculo y avisa con un diálogo si faltan datos), y editar en una
pestaña actualiza lo que muestran todas. El motor no se tocó.

`datos_page.py` (`DatosPage`) migra `_build_datos`: Base, Excentricidad, Tronco, Materiales,
Suelo, Asentamientos y Opciones de armado, con los tooltips de la Tkinter, más el resumen de
verificaciones (agrupado por chequeo, las que fallan primero). Detalles que replican la
Tkinter: `db` se elige en mm y viaja al motor en m; los combos de diámetro del tronco muestran
(y guardan) un diámetro aunque el dato esté vacío; con la columna «centrada» la distancia al
borde se vacía; sin «armadura superior» se deshabilitan `db_top` y la patilla superior.

**Nota:** con los datos de ejemplo (`campos_por_defecto`) el resultado es «NO VERIFICA» por
`C.2 Compresión del pedestal de hormigón simple (tronco)`; es el comportamiento del motor
(igual en la Tkinter), no de la interfaz.

## 4c. Esquemas, Vista 3D y Cómputos (migrados)

- **Esquemas** (`esquemas.py`, dentro de «Geometría y datos»): planta, corte X-X y corte Y-Y.
  En vez de portar los ~400 líneas de Canvas de la Tkinter (`_dibujar_planta`, `_dibujar_corte`,
  armaduras, zoom/pan a mano), **incrusta las figuras matplotlib del PDF**
  (`fundar/reporte/esquemas.py::fig_planta/fig_corte`) con la barra de herramientas de
  matplotlib (zoom, desplazamiento, guardar): pantalla e informe usan el mismo dibujo.
  Diferencia con la Tkinter: se dibuja desde el ÚLTIMO RESULTADO válido, no desde los campos a
  medio escribir; con datos incompletos muestra el motivo en vez de un dibujo. Si el tronco tiene
  armadura longitudinal aparecen además «Tronco: sección» y los cortes X-X / Y-Y del tronco
  (las mismas figuras del PDF). El visor genérico es `VisorFiguras` (lista de `Vista`).
- **Vista 3D** (`vista3d_page.py`): `dibujar_zapata_3d` (compartido con el PDF) sobre un eje 3D
  creado DESPUÉS del canvas Qt (si no, el mouse no rota). Sí dibuja desde los campos actuales
  (funciona aunque no verifique), conserva la cámara entre redibujos, 5 vistas predefinidas,
  zoom con rueda y barra de matplotlib.
- **Cómputos** (`computos_page.py`): árbol por rubro con subtotales resaltados, de
  `calculo.computos.computar_materiales`.

## 4d. Informe, exportación y esquema de cargas (migrados)

- **Informe** (`informe_page.py` + `informe_html.py`): los mismos segmentos que el PDF y la
  Tkinter (`reporte.informe.segmentos`) traducidos a HTML en un `QTextBrowser`: estilos de
  párrafo y fragmento, sub/superíndices, `<hr>` antes de cada verificación y las ecuaciones
  como imágenes con el mismo motor `matexpr` del PDF (registradas como recursos del
  documento). El esquema de cargas pésimas se inserta tras «Combinaciones críticas», como
  en la Tkinter. **Se arma solo con la pestaña visible**: la primera vez cuesta ~2 s
  (render de ~60 fórmulas) y luego ~0,3 s con cachés, así que si el resultado cambia estando
  en otra pestaña solo se marca «sucio» y se arma al volver.
- **Exportar PDF / Word**: botones al pie del informe, habilitados solo con un resultado
  válido. El nombre sugerido usa `estado.nombre_fundacion`; la portada usa
  `estado.meta_proyecto` (los completará la gestión de proyectos, pendiente). Si falta
  `python-docx`, `dialogos.exportar_docx_con_autoinstall` ofrece instalarlo en el intérprete
  actual y reintenta una vez (mismo flujo que la Tkinter, con diálogos Qt).
- **Esquema de cargas** (`esquema_cargas.py`): panel a la derecha de «Cargas» con
  `esquemas.fig_cargas` (el mismo del PDF), rasterizado una vez por resultado y escalado al
  ancho disponible con scroll vertical.
- La ventana ya no tiene pestañas provisorias (`placeholder_page.py` quedó sin uso).

## 4e. Base combinada (migrada)

`pages/combinada_page.py` (`CombinadaPage`) migra `ui/app_combinada.py`: sub-pestañas
Geometría y datos (base, N columnas 2–8, bloque por columna con tronco), Cargas (grilla
con las cargas de cada columna por fila) y Resultado (calcular, texto, exportar texto/PDF/Word).
Además tiene sub-pestañas **Esquemas** (planta, cortes X-X/Y-Y, diagramas V/M de la acción de
viga y, si hay troncos armados, sus secciones y cortes; `VisorFiguras` con `VISTAS_COMBINADA`) y
**Vista 3D** (`Visor3D`, el mismo lienzo interactivo de la zapata, con `dibujar_base_combinada_3d`),
que se dibujan con el último cálculo. Es autocontenida (no usa `EstadoFundacion`, calcula con «Calcular», como la Tkinter) y expone
`obtener_datos` / `cargar_datos` / `set_meta_proyecto`, la interfaz que usará la gestión de
proyectos. Diferencias: conserva los campos sin widget (`superficie_junta`, etc.) al ir y venir
de un proyecto, y al achicar N descarta de verdad los datos de las columnas que sobran. Test:
`tests/test_ui_pyside_combinada.py`.

## 4f. Gestión de proyectos (migrada)

- `inicio.py` (`PantallaInicio`): lista/crea/abre proyectos; es lo que abre `run_ui_qt.py`.
- `ventana_proyecto.py` (`VentanaProyecto`): barra lateral de fundaciones (agregar con selector
  de tipo, duplicar, renombrar —actualiza el plano—, eliminar), guardar / guardar como, datos
  del proyecto, exportar informe del proyecto en PDF/Word y «Volver a proyectos». Un panel por
  tipo, creado bajo demanda en un `QStackedWidget`; todos exponen `obtener_datos` /
  `cargar_datos` / `set_meta_proyecto` / `set_nombre_fundacion`. Al cambiar de fundación se
  vuelcan los datos del panel al `Fundacion` y se cargan los de la elegida (`EstadoFundacion.reemplazar`).
  La portada de los informes usa `meta_proyecto`/`nombre_fundacion` del estado.
- `pages/grilla_page.py` (`GrillaPage`): plano de replanteo con `reporte.grilla.dibujar_grilla`
  en un canvas matplotlib Qt; zoom con rueda/botones, paneo arrastrando, menú para asignar
  fundación a cada nudo y cómputo.
- `proyecto_dialogos.py`, `zapata_widget.py` (las 5 pestañas + barra de estado, extraídas de
  `MainWindow`, que queda como ventana de una sola zapata), `marca.py` (barra de marca).
- Tests: `tests/test_ui_pyside_proyectos.py`.

## 5. Retiro de la Tkinter (hecho, 2026-10-08)

- Borrado: `fundar/ui/` (`app.py`, `app_combinada.py`, `proyectos.py`, `dialogos.py`), `tests/test_ui_app*.py`,
  `tests/test_ui_grilla.py` y `fundar/ui_pyside/pages/placeholder_page.py` (sin uso). `run_ui.py` quedó como alias de
  `run_ui_qt.py`.
- Movido: `controlador.py` → `fundar/controlador.py` (los tests `test_ui_controlador*.py` y `test_ui_docx_dependencia.py`
  pasaron a `test_controlador*.py` y `test_docx_dependencia.py`); `assets/` → `fundar/assets/`.
- **Cuidado que casi se pierde**: `fundar/reporte/memoria.py` toma los logos por defecto del PDF de `fundar/assets/` y, si faltan,
  genera el informe sin logo y sin avisar. `tests/test_retiro_tkinter.py` lo cubre (junto con un arranque completo de la interfaz con
  `tkinter` bloqueado).

### Nota de arquitectura

Resuelta: ver sección 4b (estado compartido con señales + recálculo automático con retardo).

## 6. Cómo probar

```powershell
python run_ui_qt.py                          # pantalla de proyectos (o: python run_ui.py)
python -m pytest -q                          # todos los tests (Qt en modo offscreen)
```

`tests/test_ui_pyside_cargas.py` se salta solo (`pytest.importorskip`) si
`PySide6` no está instalado.
