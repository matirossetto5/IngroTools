[← Índice](../../ESTADO_PROYECTO.md)

# 9. Plan de lo que falta

Mapa completo de capítulos del reglamento y qué cubre cada uno, para dejar
de improvisar el roadmap bloque a bloque:

| Cap. | Contenido | Estado |
|---|---|---|
| 1 | Requisitos generales (V, Kd, exposición, Kzt, G/Gf, GCpi, Ke, qz/qh) | ✅ Completo (Bloques 1a-1d) |
| 2 | Edificio, SPRFV, Procedimiento Direccional | ✅ Completo para edificio cerrado (Bloques 1e-1f, + Arts. 2.4.4/2.4.5 "voladizos"/"parapetos" — nótese: son ARTÍCULOS, con punto, distintos de las FIGURAS 2.4-4/5/6 con guion, ver abajo). **Pendiente**: Figs. 2.4-2 (cúpulas), 2.4-3 (abovedadas/arcos) y Figs. 2.4-4/2.4-5/2.4-6 (cubierta aislada, ítem 4 del plan más abajo) |
| 3 | Procedimiento envolvente (SPRFV, alternativa al Cap. 2) | ❌ No implementado — **el propio INTI-CIRSOC lo sacó de la parte prescriptiva** (Art. 3.1: "no está contemplado en el presente Reglamento", se movió al Apéndice C, no adjunto). Prioridad mínima, no forma parte del reglamento activo. |
| 4 | Accesorios de edificios y OTRAS ESTRUCTURAS, SPRFV, Proc. Direccional: Carteles (4.4), equipos sobre techo/silos/paneles solares (4.5), parapetos (4.6), voladizos (4.7), cargas mínimas (4.8) | Art. 4.4 ✅, 4.5.1 ✅, 4.5.2 ✅ (caso aislado + agrupado SPRFV), 4.5.3 ✅ (Bloque PS-1), 4.5.4 ✅ (Bloque PS-2), 4.5.5 🟡 (Bloque PS-2, parte ESTÁTICA completa; parte dinámica Fig. 4.5-11 ❌), 4.6-4.8 ✅ |
| 5 | C&R | Parte 1 (h<=20m) ✅, Parte 2 (h>20m) ✅, Parte 3 (edificios abiertos, Art. 5.5) ✅ (Bloque CA-1), Parte 4 (parapetos/voladizos/equipos/aleros, Arts. 5.6-5.9) ✅, Parte 5 (Art. 5.10 silos ✅ completo — Bloque ST-1; Art. 5.11 paneles solares ✅ Bloque PS-1, dispatch a 4.5.3; Art. 5.12 solados ✅ Bloque PS-2, dispatch a Figs. 5.3-2A/5.4-1), Parte 6 (procedimiento simplificado, Art. 5.13) ❌ |
| 6 | Procedimiento de túnel de viento | N/A permanente — son requisitos de ensayo físico en laboratorio (cuándo es obligatorio, cómo validar resultados), no hay fórmulas que programar. Como mucho, a futuro, una función que avise "esta geometría requiere túnel de viento según Art. X.1.3" (validación de entrada, no cálculo). |

**Orden de trabajo propuesto** (por dependencias y valor, no es el único
orden válido — confirmar con el usuario antes de cada bloque):

1. ✅ **Cap. 4, Art. 4.4 — Cartel, SPRFV** (paredes/carteles libres llenos
   4.4.1, carteles llenos adosados 4.4.2) — Bloque Cartel-1, terminado.
2. ✅ **Cap. 4, Art. 4.5.1 — Estructuras y equipamientos sobre techo, SPRFV**
   (fuerzas Fh/Fv) — Bloque OE-1, terminado.
3. ✅ **Cap. 4, Arts. 4.6/4.7/4.8 — Parapetos, voladizos y cargas mínimas
   SPRFV** — Bloque OE-2, terminado (de paso completó Arts. 2.4.4/2.4.5
   de Cap. 2, Edificio, que habían quedado sin implementar). Cierra el
   Cap. 4 salvo silos (4.5.2) y paneles solares (4.5.3-4.5.5).
4. ✅ **Cap. 2, Figs. 2.4-4/5/6/7 — SPRFV de Cubierta Aislada** — Bloque
   CA-2, terminado. Tipología "Cubierta Aislada" completa (SPRFV + C&R).
5. ✅ **Cap. 4 Art. 4.5.2 + Cap. 5 Art. 5.10 — Silos/tanques** — Bloque
   ST-1, terminado: SPRFV y C&R completos (aislado + agrupado +
   espaciamiento intermedio).
6. ✅ **Cap. 4 Arts. 4.5.3-4.5.5 + Cap. 5 Arts. 5.11/5.12 — Paneles
   solares (SPRFV+C&R) y solados de cubierta (C&R)** — Bloques PS-1 y
   PS-2, terminados: Art. 4.5.3 (bajo perfil sobre techo), Art. 4.5.4
   (paralelos al techo), Art. 4.5.5 (montados en terreno, parte
   ESTÁTICA — parte dinámica Fig. 4.5-11 pendiente, requiere
   frecuencia natural del sistema, fuera de alcance de este proyecto
   hasta que se derive esa propiedad en algún bloque futuro), Art.
   5.11 y Art. 5.12 (dispatch de C&R).
7. **Cap. 5, Art. 5.13 (Parte 6) — Procedimiento simplificado** para
   edificios de baja altura: atajo opcional que combina SPRFV+C&R con
   tablas directas. No agrega capacidad de cálculo nueva (todo lo que
   cubre ya se puede calcular con el procedimiento direccional
   implementado) — prioridad baja, hacerlo solo si el usuario lo pide
   específicamente como conveniencia de uso rápido.
8. **Cap. 3 / Apéndice C** — descartado salvo pedido explícito (ver
   tabla arriba, no es parte activa del reglamento).

Una vez el núcleo de cálculo esté completo (o se decida que es
"suficiente" para uso interno):

9. Directores geométricos (deriva zonas de presión 3D desde la geometría
   de entrada).
10. Escena 3D interactiva.
11. GUI (PySide6) — formulario de entrada.
12. Motor de reportes (memoria de cálculo con cita normativa por zona).

Al arrancar cualquiera de estos en un chat nuevo: leer este archivo,
confirmar con el usuario el bloque puntual (el orden de arriba es una
sugerencia, no una obligación), y repetir el mismo patrón que los
bloques anteriores: verificar contra el PDF (renderizando páginas como
imagen si hay tablas/figuras), proponer arquitectura, validar,
implementar con tests citando la fuente exacta.

**Nota sobre el ítem 11 (GUI), adelantado parcialmente fuera de
orden**: a pedido explícito del usuario (molestaba que `Calcular_
Edificio.bat` abriera una ventana de consola en vez de una ventana
gráfica), se armó una GUI mínima **solo para el runner de Edificio
SPRFV** que ya existía (`ejecutar_edificio_sprfv.py` / `interactivo.py`)
-- no es la GUI completa del roadmap (que asume directores geométricos
y escena 3D, ítems 9-10, todavía sin empezar), sino un reemplazo
directo del flujo pregunta-respuesta por consola de `interactivo.py`.

- Nuevo archivo `gui_edificio.py`, con **tkinter** (no PySide6):
  decisión tomada con el usuario para evitar la dependencia extra de
  PySide6 (~300 MB de instalación) — tkinter viene incluido en
  Python. Si en algún momento se arma la GUI completa del roadmap
  (con escena 3D), ahí sí probablemente haga falta PySide6 u otra
  librería con soporte 3D real, y esta ventana quedaría reemplazada.
- Se refactorizó `ejecutar_edificio_sprfv.py`: la construcción del
  reporte se separó a una función nueva, `generar_reporte(args) ->
  str`, que ya no imprime nada (antes `ejecutar()` mezclaba cálculo e
  impresión). `ejecutar()` (usada por la CLI e `interactivo.py`) ahora
  llama a `generar_reporte` y imprime el resultado — mismo
  comportamiento de antes, verificado con los 561 tests y una corrida
  manual con los valores por defecto. Nueva excepción `ErrorEntrada`
  (subclase de `ValueError`, con un atributo opcional `sugerencia`)
  para que la GUI pueda mostrar el mismo mensaje/sugerencia que antes
  solo iba a stderr, en un cuadro de diálogo.
- `Calcular_Edificio.bat` ahora abre `gui_edificio.py` con `pythonw`
  (sin consola visible); si `pythonw` no está disponible en el PATH,
  cae a `python gui_edificio.py` (consola de por medio, pero la
  ventana gráfica igual se abre encima).
- `interactivo.py` (consola) se mantiene sin cambios de comportamiento
  -- sigue disponible para quien prefiera terminal o para scripting.
- Fuera de esta nota: ninguna otra tipología (Cartel, Cubierta
  Aislada, C&R, etc.) tiene todavía un runner de CLI propio como el de
  Edificio SPRFV, así que tampoco tienen GUI — si se necesita, es
  trabajo aparte (armar antes su `ejecutar_*.py` con la misma
  separación cálculo/impresión, y después una pestaña o ventana nueva
  en `gui_edificio.py`, o un launcher separado).

**Continuación (misma sesión): vista geométrica en vivo (2D + 3D) y
memoria de cálculo con demostración por zona.**

- Nuevo archivo `visual_edificio.py`: dibuja la nave (planta a dos
  aguas simétrica) en 3 vistas -- planta, gablete (corte 2D) y 3D --
  con matplotlib (`mplot3d`), embebido en la pestaña "Vista de la
  nave" de `gui_edificio.py` vía `FigureCanvasTkAgg`. **No es un
  director geométrico** (ítem 9 del roadmap, sin empezar): es
  puramente ilustrativo, no deriva zonas de presión ni alimenta el
  cálculo. La vista se redibuja sola (debounce de 150 ms con
  `after`/`after_cancel`) cada vez que cambia cumbrera, normal a
  cumbrera, altura o theta en el formulario -- mientras el campo está
  incompleto o inválido, se deja el último dibujo válido o un aviso,
  nunca se rompe.
- **Simplificación documentada en el docstring del módulo**: la altura
  `h` que pide el formulario es, por definición del Art. 1.3, "altura
  media de cubierta" -- el núcleo de cálculo la usa tal cual, sin
  derivar si es altura de alero o altura media geométrica real (mismo
  hueco de "directores geométricos" ya anotado en la sección 8). Para
  poder dibujar algo concreto, el módulo de visualización interpreta
  `h` como altura de alero y calcula la altura de cumbrera como
  `h + (normal_cumbrera/2)*tan(theta)`. Es razonable para un esquema
  de referencia, pero no es la definición normativa exacta -- si en
  algún momento se implementan los directores geométricos reales, este
  módulo se reemplaza.
- matplotlib y numpy ya estaban instalados en el entorno (no se
  agregó dependencia nueva); si hace falta en otra máquina, instalar
  con `pip install matplotlib numpy`.
- Memoria de cálculo: `ejecutar_edificio_sprfv.generar_reporte` ahora
  imprime, antes de la tabla resumen, la demostración paso a paso de
  Kh (Tabla 1.13-1), qh (Ec. 1.13-1) y G (Art. 1.9.1) con sustitución
  numérica; y, debajo de cada tabla de zona, la sustitución completa
  de la Ec. 2.4-1 (`p = q·G·Cp − qi·GCpi`) zona por zona, citando el
  artículo/figura de cada una (ya lo traía `ZonaPresion.articulo_ref`,
  Bloque 1f). Se agregó el campo `qi_utilizado` a `ZonaPresion`
  (`viento102/edificio_sprfv/ensamblado.py`) porque `qi` no siempre
  coincide con `q_utilizado` (pared a barlovento en parcialmente
  cerrados/abiertos, ver docstring del módulo) y antes no se guardaba
  por separado — los 561 tests se corrieron de nuevo después del
  cambio, sin romper nada (el campo se pasa por keyword en los dos
  puntos donde se construye `ZonaPresion`).
- Verificado a mano: para los valores por defecto (V=45, Exp. C,
  h=8m), Kh=0,9541, qh=0,613×0,9541×1×0,85×1×45²=1006,6 N/m2 (coincide
  con el qh que ya mostraba el resumen antes de este cambio), y la
  sustitución de cada zona reproduce el `p_neta` ya verificado en los
  tests del Bloque 1f.

**Continuación (misma sesión): esquema de presiones por dirección
(pestaña nueva) y reformateo de la memoria de cálculo en secciones
numeradas.**

- Nueva pestaña "Esquema de presiones" en `gui_edificio.py`, con 3
  selectores (Dirección de viento, caso GCpi+/-, caso de cubierta
  succión/presión) y un dibujo en planta que colorea cada zona (rojo =
  presión, azul = succión, colormap `RdBu_r` normalizado al máximo
  |p| del conjunto mostrado) con su Cp y p rotulados. Se actualiza
  sola con cualquier cambio del formulario (no solo los 4 campos
  geométricos -- acá también importan V, exposición, clasificación,
  Kzt, altitud, altura de abertura y G), con el mismo debounce de 150
  ms que la pestaña de vista geométrica.
- Nueva función `visual_edificio.dibujar_esquema_presiones`, que NO
  recalcula nada -- toma los `ZonaPresion` que ya devolvió
  `ensamblar_edificio` (vía `ejecutar_edificio_sprfv.
  calcular_resultados`, función nueva, extraída de `generar_reporte`
  para que la GUI no tenga que releer el texto del reporte) y elige
  cuál mostrar buscando por nombre (sufijo `"(GCpi+)"`/`"(GCpi-)"` y,
  para cubierta, la palabra `"succión"`/`"presión"` en el nombre).
- **Simplificación de zonificación documentada en el docstring del
  módulo**: quiso mostrarse "esquema de presiones, al estilo de lo que
  extrae Zonda" -- pero el ancho real de cada zona de cubierta de baja
  pendiente depende de `a` (Fig. 2.4-1), que este proyecto no deriva
  geométricamente (ver sección 8, "derivación automática de zonas").
  Para poder dibujar algo concreto, las 4 franjas de la tabla de baja
  pendiente (0-h/2, h/2-h, h-2h, >2h) se dibujan literalmente en esos
  quiebres (recortados al ancho real del edificio si es chico), igual
  que ya se documentaba para la altura de cumbrera del esquema
  geométrico -- no es el ancho de zona exacto que exigiría un cálculo
  de `a` real.
- Modo de cubierta barlovento/sotavento por ángulo (theta>=10,
  dirección normal a cumbrera) se dibuja partiendo el rectángulo de
  planta al medio (en la cumbrera); el modo de franjas por distancia
  se usa en el resto de los casos -- mismo criterio exacto que
  `ensamblar_cubierta` (Bloque 1e/1f), sin duplicar esa lógica de
  selección.
- Reformateo de `generar_reporte`: ahora arma la memoria de cálculo en
  secciones numeradas (1. Datos de entrada, 2. Coeficientes generales
  con subsecciones 2.1-2.6, 3./4. Presiones por dirección con resumen
  + demostración, 5. Carga mínima), con separadores Unicode (═/─) en
  vez del `"="*78` plano de antes. En la pestaña de reporte de la GUI,
  `_set_resultado` ahora resalta con tags de tkinter (negrita/color)
  los títulos de sección, subsecciones, nombres de zona y las citas
  `[Art. ...]`/`[Fig. ...]`, para que se lea como una memoria de
  cálculo jerárquica y no como un volcado de texto plano. La salida
  de la CLI (`ejecutar_edificio_sprfv.py` / `interactivo.py`) usa el
  mismo texto reformateado, sin los tags (la consola no los soporta).
- Se agregó `ResultadoCalculo` (dataclass) y `calcular_resultados`
  en `ejecutar_edificio_sprfv.py`: separa "correr el pipeline" de
  "convertir a texto", para que la GUI pueda usar los resultados
  intermedios (Kh, qh, y los `ZonaPresion` por dirección) sin tener
  que parsear el reporte. `generar_reporte` ahora es un formateador
  delgado sobre `calcular_resultados`.
- 561 tests siguen pasando sin cambios (el refactor no tocó ningún
  módulo de `viento102/`, solo `ejecutar_edificio_sprfv.py`,
  `gui_edificio.py` y `visual_edificio.py`).

**Continuación (misma sesión): diagrama 3D de presiones, memoria en
PDF (portada+diagramas+consideraciones), y hallazgo importante — la
Figura 1.5-1D (velocidades por ciudad) SÍ existe en el reglamento.**

- `visual_edificio.dibujar_esquema_presiones` ahora dibuja 2 vistas
  lado a lado (planta + 3D) en vez de solo planta. Nuevas funciones
  `_dibujar_presiones_3d` / `_dibujar_techo_bandas_3d`: colorea las 4
  paredes y la cubierta (2 planos completos en modo ángulo, o
  subdividida en franjas siguiendo la pendiente real -- partiendo cada
  franja en la cumbrera si la cruza -- en modo bandas) con el mismo
  colormap `RdBu_r` que la vista en planta. Refactor: se extrajo
  `_recolectar_datos_presion` / `_DatosPresion` para que planta y 3D
  compartan la misma selección de zonas (antes duplicada). Probado en
  64 combinaciones (2 direcciones × 2 GCpi × 2 casos de techo × 4
  geometrías, incluida una angosta que fuerza el cruce de cumbrera
  dentro de una franja) sin excepciones.
- Nuevo módulo `memoria_pdf.py`: exporta la memoria completa a PDF
  multi-página con `matplotlib.backends.backend_pdf.PdfPages` (sin
  dependencia nueva, matplotlib ya estaba). Portada (datos del
  proyecto, fecha, aviso de responsabilidad profesional) + página de
  diagramas geométricos (reusa `visual_edificio.dibujar`, sin
  duplicar) + 2 páginas de esquema de presiones (una por dirección,
  con el caso GCpi/techo que esté seleccionado en la GUI al exportar)
  + el mismo texto de `generar_reporte` paginado con resaltado de
  secciones + página fija "Alcance y limitaciones" (redactada a partir
  de las limitaciones ya documentadas en este archivo, sección 8 y en
  los docstrings de los módulos -- no son afirmaciones nuevas). Botón
  "Exportar memoria de cálculo (PDF)..." en `gui_edificio.py`, con
  diálogo de guardado (`tkinter.filedialog`).
- **Hallazgo importante, corrige una nota del Bloque 1a**:
  `velocidad_basica.py` afirmaba "el reglamento no incluye una tabla
  de localidades con V asociada (se verificó que no existe tal
  anexo)". Eso era incorrecto -- se había pasado por alto la **Figura
  1.5-1D "Velocidades básicas del viento en ciudades"** (pág. 41 del
  PDF, Cap.1-23), que trae exactamente esa tabla: 29 ciudades
  (capitales de provincia + Comodoro Rivadavia, Mar del Plata, Rawson,
  Ushuaia, Viedma) × 3 columnas (Categoría de Riesgo I / II / III y
  IV). Se transcribió y verificó renderizando la página a 300 dpi
  (mismo método que el resto del proyecto) en el nuevo módulo
  `viento102/edificio_sprfv/ciudades_viento.py`
  (`v_por_ciudad(ciudad, categoria_riesgo)`), con tests dedicados en
  `test_ciudades_viento.py` (7 tests, incluye casos extremos:
  Comodoro Rivadavia como máximo de la tabla, San Salvador de Jujuy
  como mínimo). El docstring de `velocidad_basica.py` se corrigió para
  no repetir la afirmación errónea. **Total del proyecto: 568 tests,
  todos pasando.**
- GUI: nuevo selector "Ciudad (Fig. 1.5-1D, opcional)" + "Categoría de
  Riesgo (Art. 1.14)" que autocompleta el campo V cuando se elige una
  ciudad de la tabla (el usuario puede seguir editando V a mano
  después -- no se bloquea el campo). Para cualquier localidad que no
  esté en esa tabla, se agregó un botón "Ver mapa de viento (PDF del
  reglamento)" que abre `Reglamento-CIRSOC-102-25.pdf` con el visor
  por defecto del sistema, saltando a la página del mapa que
  corresponda según la Categoría de Riesgo elegida (Fig. 1.5-1A/B/C) o
  a la tabla de ciudades si hay una ciudad seleccionada -- páginas
  verificadas una por una renderizándolas e inspeccionando el pie de
  figura, no adivinadas por búsqueda de texto (el texto plano del PDF
  no es confiable para esto, ver sección 4). El salto de página usa el
  fragmento `#page=N` de la URL `file://`; no todos los lectores de
  PDF lo respetan, en cuyo caso el PDF igual se abre (en la página 1).
- **Decisión explícita, a pedido del usuario**: no se agregó ninguna
  tabla de velocidades por ciudad que no viniera del PDF del
  reglamento (se había planteado la posibilidad de pedirle a INGROMA
  una tabla propia; no hizo falta porque la Figura 1.5-1D ya cubre el
  caso de uso).
- Pendiente, no resuelto en esta sesión (quedó explícitamente después
  en la cola de pedidos del usuario): citas individuales clickeables
  dentro del texto del reporte que abran el PDF en la página exacta
  de cada `[Art. ...]`/`[Fig. ...]` citado línea por línea (más lento
  de verificar con seguridad uno por uno que los ~5 destinos fijos
  que ya tiene el botón de mapa de viento); y una vista de
  comparación con la edición CIRSOC 102-2005 (hay un PDF de esa
  edición en la carpeta, `CIRSOC INPRES 102 - Acción del Viento sobre
  Construcciones.pdf`, pero no se armó ningún comparador todavía --
  lo único que existe hoy es la lista de 9 diferencias puntuales de
  la sección 6 de este archivo, encontradas contra el *resumen del
  prompt* de arranque, no un diff sistemático 2005 vs 2025).

**Continuación (misma sesión): navegación 3D, magnitudes en el
esquema 3D, y separación mapa-de-viento vs. reglamento completo.**

- Vistas 3D (geometría y esquema de presiones): ahora conservan el
  ángulo de cámara (`elev`/`azim`) entre redibujados. Antes, cada vez
  que se tipeaba algo en el formulario, la vista 3D volvía a su
  ángulo por defecto aunque el usuario la hubiera rotado con el
  mouse -- `visual_edificio._vista_3d_previa(fig)` lee el ángulo
  actual del eje 3D de la figura *antes* de `fig.clear()` y se lo
  pasa de vuelta a `_dibujar_3d`/`_dibujar_presiones_3d`. La rotación
  con arrastre del mouse y el reseteo con el botón "Home" de la
  barra de herramientas ya los maneja matplotlib solo (`Axes3D` los
  conecta automáticamente al crear el eje).
- Nuevo `gui_edificio._agregar_canvas_navegable`: agrega la barra de
  herramientas estándar de matplotlib (`NavigationToolbar2Tk`: pan,
  zoom por rectángulo, "home", guardar imagen) debajo de cada canvas
  (pestañas "Vista de la nave" y "Esquema de presiones"), más zoom
  con la rueda del mouse (`scroll_event`, funciona igual en ejes 2D y
  3D) -- antes no había forma de acercar/alejar ninguna de las 2
  vistas.
- **Esquema de presiones 3D ahora muestra las magnitudes** (Cp y p),
  no solo el color: nueva función `visual_edificio._etiqueta_3d`
  (mismo contenido que la etiqueta de la vista en planta), aplicada a
  las 4 paredes, a los 2 planos de cubierta en modo ángulo, y a cada
  cuadrilátero de cubierta en modo bandas (incluidas las franjas
  partidas en la cumbrera). Probado en las mismas combinaciones que
  el resto del esquema de presiones, sin excepciones.
- **"Ver mapa de viento" ahora muestra solo esa página**, no el PDF
  completo de 292 páginas: se extrae la página como imagen PNG (300
  dpi, vía PyMuPDF) a un archivo temporal y se abre esa imagen con el
  visor de imágenes por defecto del sistema (`os.startfile` en
  Windows, `open`/`xdg-open` como respaldo en macOS/Linux) -- ya no
  se usa `webbrowser.open` con `file://...#page=N` porque varios
  lectores de PDF no respetan ese fragmento y terminaban mostrando el
  documento entero desde la página 1. Se agregó un botón separado
  **"Ver reglamento completo"** para quien sí quiera navegar el PDF
  entero (por ejemplo, para verificar el artículo citado en el
  reporte a mano, mientras no exista el enlace directo por cita
  pendiente en la sección anterior).
- **Respuesta a una pregunta del usuario, no un cambio de código**:
  la Categoría de Exposición A efectivamente no existe más en el
  CIRSOC 102-25 -- ya estaba documentado en el docstring de
  `CategoriaExposicion` (`tipos.py`): "La edición 2025 no define
  Categoría A (se removió respecto de ediciones anteriores; ver
  comentario C 1.7.3: para centros urbanos densos se recomienda el
  método del Capítulo 6 o, en su defecto, adoptar Exposición B)". Por
  eso el formulario solo ofrece B/C/D.
- 568 tests siguen pasando (esta continuación no tocó el núcleo de
  cálculo, solo `visual_edificio.py` y `gui_edificio.py`).

**Continuación (misma sesión): `Calcular_Edificio.bat` no abría nada
al doble clic en la máquina de desarrollo -- diagnosticado y
corregido.**

- Causa real: la máquina tiene **2 instalaciones de Python** (3.14,
  con todas las dependencias, y 3.8, sin `matplotlib` ni `PyMuPDF`).
  El `.bat` anterior resolvía `pythonw` buscando en el PATH -- si esa
  búsqueda encontraba la instalación equivocada (orden de PATH
  distinto al de una sesión interactiva normal, PATH no actualizado
  tras instalar Python 3.14, etc.), el script fallaba al importar
  `matplotlib`/`fitz` y **pythonw no muestra ninguna consola ni
  mensaje de error** -- por eso "no pasaba nada" (en realidad
  parpadeaba la consola del propio `.bat`, que se cierra sola apenas
  lanza el proceso en segundo plano, y el proceso en segundo plano
  moría en silencio).
- Corregido: el `.bat` ahora usa el **lanzador oficial `py`/`pyw`**
  (`py.exe`/`pyw.exe`, en `C:\Windows`) en vez de depender del orden
  del PATH -- resuelve la versión por defecto desde el registro de
  Windows, no ambigua. Antes de lanzar la ventana, corre una
  verificación de dependencias con una versión "de consola" (`py -3
  -c "import tkinter, matplotlib, fitz"`); si falla, muestra un
  mensaje claro con el comando de instalación exacto en vez de
  cerrarse en silencio. Se mantiene un camino de respaldo (`pythonw`/
  `python` del PATH) para máquinas sin el lanzador `py` instalado.
- **Bug propio encontrado y corregido en el mismo arreglo**: la
  primera versión de este fix pasaba el flag `-3` (propio del
  lanzador `py`) también al invocar `python.exe` directo en el
  camino de respaldo -- `python.exe` no entiende `-3` ("Unknown
  option: -3", exit code 2) y el chequeo de dependencias daba un
  falso "faltan dependencias" aunque estuvieran instaladas. Separado
  en 2 ramas (`py -3 ...` vs. `python ...` sin el flag), verificado
  con ambos intérpretes reales de esta máquina.
- Verificado con la ventana abriendo correctamente (`MainWindowTitle`
  = "SPRFV de Edificio -- CIRSOC 102-25") corriendo el `.bat` de punta
  a punta varias veces.

**Continuación (misma sesión): análisis completo de bugs (2 subagentes
para `viento102/` + revisión manual de la capa de aplicación) y
corrección de los 6 hallazgos.**

Metodología: 2 subagentes revisaron cada archivo de `viento102/`
(30 módulos, ~6200 líneas) contra su propia cita normativa y sus
tests, buscando errores de signo/fórmula/orden de parámetros y casos
borde no manejados; en paralelo se revisó a mano toda la capa nueva
de esta sesión (`gui_edificio.py`, `visual_edificio.py`,
`memoria_pdf.py`, `ejecutar_edificio_sprfv.py`, `ciudades_viento.py`,
`Calcular_Edificio.bat`). El núcleo de fórmulas resultó limpio (cero
bugs de signo/cálculo encontrados en ~6200 líneas); los 6 hallazgos
reales cayeron en la capa de validación/integración armada esta
sesión y en 2 puntos menores del núcleo (validación de dominio, no
fórmula). Los 6 se corrigieron:

1. **[Alto] `calcular_resultados` dejaba escapar `ValueError` crudo**
   (`ejecutar_edificio_sprfv.py`) cuando `h` o la altura de abertura
   quedaban fuera de [0,1000] m (rango de validez de Kz, Art.
   1.13.1): rompía la CLI con traceback sin formatear y la GUI en
   silencio (el redibujado en vivo, el botón "Calcular" y "Exportar
   PDF" no mostraban nada -- mismo síntoma que el bug del `.bat` de
   la iteración anterior, ahora disparado por un dato en vez de por
   el entorno). Corregido envolviendo `calcular_kz`/`calcular_qz`
   dentro del mismo `try/except -> ErrorEntrada` que ya protegía
   `ensamblar_edificio`. Tests nuevos en `test_ejecutar_edificio_sprfv.py`
   (nuevo archivo, en la raíz -- la capa de runner/CLI no tiene tests
   automatizados en `viento102/tests/` porque no es parte del núcleo,
   ver sección 7).
2. **[Alto] Sin tope superior de theta** (`tipos.py`,
   `PlantaEdificio`/`GeometriaEdificio`): solo se validaba `theta>=0`.
   Un typo como `theta=150` (en vez de `15`) pasaba sin error y
   generaba un reporte "válido" completo, con Cp de la rama de alta
   pendiente saturada (Fig. 2.4-1, Cp=0,01·theta acotado a 0,8 para
   theta>80°) y sin ningún aviso. Corregido: `theta` debe estar en
   `[0°, 90°)`, devuelve `ValueError` (envuelto en `ErrorEntrada` por
   `calcular_resultados`) fuera de ese rango -- mismo límite que ya
   asumía `visual_edificio.geometria_valida` para poder dibujar.
   Tests nuevos en `viento102/tests/test_tipos.py` (nuevo archivo;
   antes `tipos.py` no tenía tests propios, solo se ejercitaba
   indirectamente vía otros bloques).
3. **[Medio] La demostración de Kh podía mostrar una ecuación que no
   cierra** (`_seccion_coeficientes_generales`): para `h > zg` (590 m
   en Exposición D, 750 en C, 1000 en B), `calcular_kz` satura a
   Kh=2,41 fijo (Tabla 1.13-1, Nota 1), pero la memoria siempre
   imprimía la sustitución de la fórmula `2,41·(z/zg)^(2/α)` aunque
   esa NO fuera la rama realmente usada. Corregido: la sección 2.3
   ahora muestra la rama correcta (fórmula si `z<=zg`, mensaje de
   tope si `z>zg`), verificado con `h=700` en Exposición D
   (zg=590m) mostrando el mensaje de tope correctamente.
4. **[Medio] `calcular_gcrn` (paneles solares, `techo_bajo_perfil.py`)
   documentaba un criterio de exposición de 2 partes** (d0/d1/d2 Y
   distancia <=1,5·Lp al borde de la fila) **que ninguna función del
   módulo calcula completo** -- `panel_expuesto` solo cubre la
   primera parte. Efecto: conservador (sobreestima succión), no
   inseguro, pero puede sobredimensionar filas largas de paneles sin
   que el proyecto tenga forma de detectarlo. Es geometría derivada
   (posición del panel dentro de su fila) fuera de alcance de este
   proyecto, mismo patrón que otras limitaciones ya documentadas --
   se corrigió el docstring de ambas funciones (`panel_expuesto` y
   `calcular_gcrn`) y se agregó el FLAG a `paneles_solares/__init__.py`
   para que quede visible sin tener que leer el código fuente.
5. **[Bajo] Resabio del bug del `.bat` en la rama de respaldo**: si la
   máquina no tiene el lanzador `py` pero sí varios `python`/
   `pythonw`, la verificación de dependencias resolvía `python` por
   un lado y el lanzamiento resolvía `pythonw` por un `where`
   *separado* -- podían apuntar a instalaciones distintas, el mismo
   problema que motivó el fix anterior. Corregido: la rama de
   respaldo ahora deriva `pythonw.exe` de la MISMA carpeta que el
   `python.exe` ya verificado (`for %%F in ("%PYTHON_RUTA%") do set
   PYTHON_CARPETA=%%~dpF`), no de una búsqueda nueva en el PATH.
6. **[Bajo] `gcp_cubierta_cupula` (C&R, cúpulas, Fig. 5.3-7): el
   docstring describía un hueco (60°,61°) sin valor tabulado**, pero
   el código sí devuelve un valor ahí (GCp=+0,5, saturando al tramo
   alto) -- inconsistencia entre lo documentado y lo implementado, no
   un error de cálculo (la tabla imprime bandas "0°-60°"/"61°-90°" en
   grados enteros, artefacto de formato, no un hueco físico real).
   Corregido el docstring para que documente el comportamiento real
   (quiebre en 60°, sin excepción en el tramo intermedio), y se
   agregó `test_gcp_cupula_theta_intermedio_60_a_61_no_rechazado` en
   `test_bloque_2a4.py` para dejarlo explícito.

**Total: 580 tests, todos pasando** (568 de `viento102/` + 6 nuevos en
`test_tipos.py` + 6 nuevos en `test_ejecutar_edificio_sprfv.py`, este
último en la raíz del proyecto junto con los demás scripts de la capa
de aplicación -- correr con `python -m pytest viento102/
test_ejecutar_edificio_sprfv.py -v`).
