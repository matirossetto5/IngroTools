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
  - `main_window.py` — ventana principal, barra de marca + `QTabWidget`.
  - `pages/` — una página por pestaña de la app original.
    - `cargas_page.py` — **migrada** (ver sección 4).
    - `placeholder_page.py` — página gris "todavía no migrada", usada por
      las 4 pestañas restantes.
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

**Simplificación deliberada respecto de la Tkinter**: como la pestaña
"Geometría y datos" todavía no existe acá, el cálculo usa
`ctrl.campos_por_defecto()` para el resto de los datos (geometría,
materiales, suelo, tronco) en vez de un formulario propio — así esta
pestaña ya calcula de verdad (motor real, no una maqueta) mientras se
migran las demás. Cuando se migre "Geometría y datos", reemplazar ese
`campos_por_defecto()` por los campos reales del formulario (mismo patrón
que ya usa `controlador.calcular_desde_hipotesis(campos, filas_hipotesis)`).

**No migrado en esta pestaña** (quedó en la versión Tkinter, portar si
hace falta): el esquema visual de cargas aplicadas (dibujo sobre la base,
`_dibujar_cargas` en `app.py`) y la edición de una hipótesis por clic en la
tabla (acá se edita destilando y volviendo a agregar).

## 5. Pendiente (orden sugerido)

1. **Geometría y datos**: el formulario más grande (Base, Materiales,
   Suelo, Asentamientos, Excentricidad, Tronco, Opciones — `_grupo*` en
   `app.py`) + el esquema en planta/cortes (hoy Canvas de Tkinter,
   portar a `QPainter` o matplotlib+`FigureCanvasQTAgg`, mismo criterio que
   el punto 3 del roadmap general para Ingrohydra). Una vez migrada, dejar
   de usar `campos_por_defecto()` en `cargas_page.py` y compartir el estado
   real entre pestañas (ver nota de arquitectura abajo).
2. **Vista 3D**: ya usa matplotlib (`fundar/reporte/dibujo3d.py`,
   compartido con el PDF) — portar el embebido de `FigureCanvasTkAgg` a
   `FigureCanvasQTAgg` es mecánico.
3. **Cómputos**: planilla de materiales por rubro, tabla simple.
4. **Informe**: memoria de cálculo con fórmulas (hoy Canvas de Tkinter +
   `matexpr`/`mathtext_flow` propios) — la pieza más particular, evaluar si
   conviene un widget de texto enriquecido (`QTextEdit` con HTML/MathML) en
   vez de portar el renderer de Canvas tal cual.
5. **`app_combinada.py`** (bases combinadas) y **`proyectos.py`** (gestión
   de proyectos + plano de replanteo con zoom/pan) quedan para el final,
   una vez que `FundarApp` (zapata aislada) esté completa en PySide6 — son
   variantes/contenedores de la misma pieza.

### Nota de arquitectura para cuando haya 2+ pestañas reales

La Tkinter usa un único diccionario `self._entradas` (o equivalentes)
compartido entre pestañas y recalcula automáticamente al tipear
(`_programar_recalculo`/`_recalcular_auto`, con `after()` debounced). Para
la versión PySide6, evaluar si conviene:
(a) un objeto de estado compartido (`campos: dict`) en `MainWindow`,
inyectado a cada página, con señales Qt (`Signal`) para recalcular, o
(b) mantener el recálculo explícito por botón "Calcular" (como quedó en
`cargas_page.py` por ahora) en vez de recalculo automático.
No se decidió todavía — juzgar con las primeras 2 pestañas reales.

## 6. Cómo probar

```powershell
python run_ui_qt.py                          # abre la ventana (pestaña Cargas real)
python -m pytest tests/test_ui_pyside_cargas.py -v   # smoke test, offscreen
```

`tests/test_ui_pyside_cargas.py` se salta solo (`pytest.importorskip`) si
`PySide6` no está instalado.
