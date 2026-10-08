# Migración de Ingroma Fundar a PySide6 — estado

> Este documento existe para que una sesión nueva pueda retomar la migración
> sin releer todo el código. Leer primero esto, después el archivo puntual
> que toque.

## 1. Qué es esto

Ingroma Fundar tiene su UI completa en Tkinter (`fundar/ui/`, `python
run_ui.py`). Este documento trackea la migración incremental a **PySide6**
(mismo look de plataforma que Ingroma Solar e Ingrohydra), paso 2 del
roadmap del monorepo (ver `README.md` de `IngroTools/`, sección "Próximos
pasos").

**La migración está completa** (2026-10-08): el shell lanza la versión Qt. La Tkinter
(`fundar/ui/`, `run_ui.py`) sigue en el repo, sin tocar, hasta que se la retire (sección 5).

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
    - `placeholder_page.py` — sin uso (queda para retirar).
  - `panel_zapata.py` — `PanelZapata`: las 5 pestañas + barra de estado sobre un `EstadoFundacion`; es lo que la ventana de proyecto embebe (sección 4e).
  - `pages/combinada_page.py` — `PanelCombinada` (bases combinadas), `pages/grilla_page.py` — `PanelGrilla` (plano de fundaciones), `proyectos.py` — pantalla de inicio, ventana de proyecto y navegación (sección 4e).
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
  medio escribir; con datos incompletos muestra el motivo en vez de un dibujo.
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

## 4e. Bases combinadas, plano de fundaciones y proyectos (migrados)

- **`proyectos.py`**: `PantallaInicio` (lista/crea/abre proyectos .json), `VentanaProyecto`
  (sidebar de fundaciones: agregar / duplicar / renombrar / eliminar; un panel por tipo creado a
  demanda; guardar, guardar como, datos del proyecto, informe del proyecto PDF/Word, aviso de
  guardado al volver o cerrar) y `AplicacionFundar` (navegación inicio ⇄ proyecto). Los paneles
  cumplen la misma interfaz mínima: `obtener_datos`, `cargar_datos`, `set_nombre_fundacion`,
  `set_meta_proyecto`.
- **`PanelZapata`** (`panel_zapata.py`) = la ventana de zapata aislada de antes sin la barra de
  marca; `MainWindow` ahora es solo ese panel con marca (zapata suelta, usada por los tests).
  `cargar_datos` llama a `EstadoFundacion.reemplazar`, así que al elegir otra fundación todas las
  pestañas se repueblan y recalculan; `nombre_fundacion` y `meta_proyecto` (portada de los
  informes) ya los completa el proyecto.
- **`PanelCombinada`** (`pages/combinada_page.py`): mismas 3 pestañas que la Tkinter (datos,
  cargas, resultado) y el mismo cálculo (`calcular_desde_hipotesis_combinada`); **se calcula con
  el botón** (no hay recálculo automático). Cambiar N conserva lo cargado y no resucita datos de
  columnas ya borradas. Exporta texto, PDF y Word. Las columnas nuevas se reparten dentro de la L
  ya cargada y pueden superponerse con las existentes: el motor lo avisa y se ajusta `pos_x`.
- **`PanelGrilla`** (`pages/grilla_page.py`): figura `reporte.grilla.dibujar_grilla` en un canvas
  matplotlib Qt; zoom con rueda y botones, paneo arrastrando, clic sobre un nudo abre un menú
  para asignarle fundación.
- Diferencia con la Tkinter: el plano y los paneles viven en una sola ventana por proyecto
  (`QStackedWidget`), no hay ventana distinta por pantalla; «Volver a proyectos» reemplaza la
  ventana por la pantalla de inicio.
- El shell ya lanza `run_ui_qt.py` y marca Fundar como «Disponible».

## 5. Pendiente

1. **Retirar `fundar/ui/` (Tkinter) y `placeholder_page.py`**, después de que se pruebe la
   versión Qt en la máquina del usuario. Ojo: `fundar/ui/controlador.py` NO es Tkinter y lo usa
   la UI Qt (`from ..ui import controlador`): hay que moverlo (p. ej. a `fundar/controlador.py`)
   y actualizar los imports de `ui_pyside/` y de los tests `test_ui_controlador*.py` antes de
   borrar la carpeta; `ui/dialogos.py` y los `tests/test_ui_app*.py`, `test_ui_grilla.py`,
   `test_ui_docx_dependencia.py` se retiran con la Tkinter (o se adaptan).
2. Detalles no migrados: edición de una hipótesis por clic en la zapata aislada y el esquema
   de cargas de la base combinada (la Tkinter tampoco lo tenía).

### Nota de arquitectura

Resuelta: ver sección 4b (estado compartido con señales + recálculo automático con retardo).

## 6. Cómo probar

```powershell
python run_ui_qt.py                          # pantalla de proyectos (app completa)
python -m pytest tests/test_ui_pyside_cargas.py tests/test_ui_pyside_estado.py tests/test_ui_pyside_proyectos.py -v   # offscreen
```

`tests/test_ui_pyside_cargas.py` se salta solo (`pytest.importorskip`) si
`PySide6` no está instalado.
