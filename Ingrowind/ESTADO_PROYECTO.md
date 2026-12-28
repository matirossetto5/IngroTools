# Estado del proyecto — Núcleo de cálculo SPRFV Edificio (CIRSOC 102-25)

> Qué está hecho, qué no y con qué criterios: leer este archivo antes de tocar el cálculo, y después el archivo de
> `estado/` del bloque que corresponda.

## 1. Qué es esto

Herramienta propia de cálculo de cargas de viento según el **Reglamento Argentino
de Acción del Viento sobre las Construcciones CIRSOC 102, edición julio 2025**,
para uso interno de INGROMA / Solana SRL. Inspirada en el alcance funcional de
Zonda/ZondaPro (que resuelve lo mismo para CIRSOC 102-2005) pero desarrollada
desde cero.

El proyecto cubre, con arquitectura por capas (núcleo de cálculo → runners sin UI
→ GUI PySide6 → reportes), las tipologías **Edificio (SPRFV + C&R)**, **Cartel**,
**Cubierta Aislada**, **Silos y tanques**, **Paneles solares** y **Otras estructuras**
(equipos sobre techo, parapetos, voladizos y aleros): una pestaña de `ui/` por cada
una, en el escritorio (`ui/`) y en la web (`web/`, sobre `web_api.py`). El estado de
cada bloque está en la sección 5 y en `estado/`. Los dibujos y vistas 3D son
ilustrativos: la zona de cada elemento la elige quien calcula.

## 2. Archivos clave

| Archivo | Qué es |
|---|---|
| `PROMPT_edificio_SPRFV_CIRSOC102-2025.md` | Especificación original de este bloque (pipeline, requisitos no negociables, orden de validación por bloques). Sigue vigente como contrato de trabajo. |
| `Reglamento-CIRSOC-102-25.pdf` | **Fuente de verdad normativa única.** Nunca asumir un valor de memoria ni tomarlo de un resumen sin verificarlo contra este PDF. |
| `Reglamento-CIRSOC-102-05.pdf` | Edición julio 2005. Fuente normativa del paquete `viento102/edificio_sprfv_2005/` y del comparador 2005/2025 (solo Edificio SPRFV por ahora); ver `estado/14-norma-2005-y-comparador.md`. **No** es fuente del cálculo 2025. |
| `ESTADO_PROYECTO.md` | Este archivo. |
| `viento102/` | Paquete Python del núcleo de cálculo. |
| `viento102/edificio_sprfv/` | Módulos del SPRFV de Edificio (Bloques 1a-1f). |
| `viento102/tests/test_bloque_1a.py` … `test_bloque_1f.py` | Tests, uno por bloque, cada uno citando el artículo/tabla del reglamento contra el que se verificó. |
| `main.py` | Punto de entrada: `python main.py` abre la interfaz PySide6. `Calcular_Edificio.bat` hace lo mismo con doble clic en Windows. |
| `ui/` | Interfaz PySide6: una pestaña por tipología. |
| `web_api.py`, `web/` | Puente JSON que usa la versión web (Pyodide) y su interfaz en React. |
| `gui/ejecutar_*.py` | Runners sin interfaz (CLI): arman el pipeline sobre `viento102` y redactan la memoria; los usan el escritorio y la web. |
| `gui/interactivo.py` | Edificio SPRFV por consola, pregunta por pregunta (`python -m gui.interactivo`). |
| `reportes/` | Dibujos (matplotlib), escenas 3D y exportación a PDF, sin dependencia de ninguna biblioteca de interfaz. |

## 3. Regla de trabajo (no negociable, viene del prompt original)

1. **Trazabilidad normativa**: cada función/constante cita en su docstring el
   artículo, tabla o figura exacta del CIRSOC 102-25 de la que proviene.
2. **Arquitectura antes que código**: el árbol de módulos se presentó y se validó
   antes de escribir la primera línea de cada bloque.
3. **Validación por bloques, en orden, sin avanzar sin confirmación**: 1a → 1b →
   1c → 1d → 1e → 1f (ver estado de cada uno más abajo). El plan original pedía
   trabajar así; ahora además cada bloque se trabaja en un **chat separado**.
4. **Tests con valores de referencia**: cada bloque tiene al menos un caso
   resuelto a mano o verificado contra un ejemplo del propio reglamento.
5. Sin UI ni dependencias gráficas — Python puro, dataclasses, pytest.
6. Si un valor no se pudo verificar contra el PDF, se marca explícitamente como
   pendiente — nunca se da como definitivo sin verificar.

## 4. Cómo verificar contra el PDF (importante para sesiones nuevas)

El texto plano extraído del PDF **desordena las tablas y figuras** porque el
reglamento usa un layout a dos columnas (REGLAMENTO | COMENTARIO). Varias veces
esto llevó a interpretar mal una tabla hasta que se renderizó la página como
imagen. **Regla práctica: para cualquier tabla o figura con estructura (columnas,
celdas de dos valores, fórmulas con exponentes/subíndices), renderizar la página
como imagen y leerla visualmente antes de transcribir valores** — no confiar en
la extracción de texto plano para eso.

Comando para renderizar páginas del PDF como imagen (ajustar el rango de páginas
y la carpeta de salida al `scratchpad` de la sesión activa):

```python
import pymupdf  # pip install pymupdf
doc = pymupdf.open('Reglamento-CIRSOC-102-25.pdf')
for i in range(N, M):  # 0-indexed
    pix = doc[i].get_pixmap(dpi=200)
    pix.save(f'pagina_{i+1}.png')
```

Para búsquedas de texto rápidas (ubicar en qué página está un artículo/tabla,
antes de decidir si hace falta la imagen), extraer el PDF completo a un .txt una
vez por sesión:

```python
import pymupdf
doc = pymupdf.open('Reglamento-CIRSOC-102-25.pdf')
with open('cirsoc102.txt', 'w', encoding='utf-8') as f:
    for i, p in enumerate(doc):
        f.write(f'\n===PAGE {i+1}===\n')
        f.write(p.get_text())
```


## 5. Estado por bloque

| Bloque | Contenido (Art./Fig.) | Módulo(s) | Tests | Estado |
|---|---|---|---|---|
| 1a | Velocidad básica + mapa de riesgo + direccionalidad + exposición (Arts. 1.5-1.7) | `tipos.py`, `constantes_terreno.py`, `velocidad_basica.py`, `direccionalidad.py` | `test_bloque_1a.py` (11) | ✅ Confirmado |
| 1b | Factor topográfico Kzt (Art. 1.8) | `topografia.py` | `test_bloque_1b.py` (25) | ✅ Confirmado |
| 1c | Factor de ráfaga G/Gf (Art. 1.9) | `factor_rafaga.py` | `test_bloque_1c.py` (17) | ✅ Confirmado |
| 1d | Presión dinámica qz/qh, Tabla 1.13-1 (Art. 1.13) + Ke (Art. 1.12, sin bloque propio) | `presion_dinamica.py`, `altitud.py` | `test_bloque_1d.py` (22) | ✅ Confirmado |
| 1e | Coeficientes Cp de paredes y cubierta (Fig. 2.4-1) | `coeficientes_presion.py` | `test_bloque_1e.py` (36) | ✅ Confirmado |
| 1f | Ensamblado final por zona/dirección (Art. 2.4.1) + GCpi (Art. 1.11, sin bloque propio) + carga mínima (Art. 2.1.5) | `presion_interna.py`, `ensamblado.py`, `carga_minima.py` | `test_bloque_1f.py` (19) | ✅ Confirmado |

Los tests de PySide6 necesitan `libEGL` en Linux (`QT_QPA_PLATFORM=offscreen`). Correr con:

```bash
python -m pytest            # todo
python -m pytest viento102/ # solo el núcleo
```

**Kzt variable (SPRFV).** Además del `Kzt` único (a la altura h, viento normal a la cumbrera), el runner acepta
`kzt_paralela`, `kzt_abertura` y `kzt_abertura_paralela` (CLI: `--kzt-paralela`, `--kzt-abertura`,
`--kzt-abertura-paralela`); lo que no se da vale el Kzt de h de esa dirección, de modo que sin esos campos el
resultado es idéntico al anterior. `ensamblar_edificio` acepta `kzt` y `qz_abertura` como escalar o mapa por dirección
(Art. 1.8: K3 decrece con z y el relieve puede afectar distinto a cada sentido). `ResultadoCalculo` suma
`kzt_por_direccion`, `qh_por_direccion` y `qz_abertura_por_direccion` (`qh`/`qz_abertura` siguen siendo los del viento
normal). La pestaña SPRFV tiene los tres campos con su botón «Asistente…» (el asistente recibe la altura z y la
dirección). La memoria detalla Kzt y q por dirección cuando varían. **No** se estratifica la pared a barlovento con
Kzt(z) (sigue usando qz a z = h, ver sección 8) y las otras tipologías conservan un único Kzt.

**Orientación con brújula (SPRFV).** Campo opcional «Rumbo de la cumbrera [° desde el N]» en la Geometría: rotula con
puntos cardinales los ejes de viento normal y paralelo (`viento102/orientacion.py`; cada dirección se evalúa en ambos
sentidos, por eso se rotulan ejes: «ESE–ONO»), dibuja la flecha del Norte en la planta de zonas (y en la memoria PDF)
y agrega una línea «Orientación» a la memoria de texto. Solo presentación: no cambia ningún cálculo.

**Mapa de zonas de C&R y área efectiva.** La pestaña «Edificio — C&R» tiene un sub-panel «Mapa de zonas» (2D, `reportes/mapa_zonas_cr.py`):
planta de la cubierta y elevaciones de la pared larga y del hastial, cada zona con su p de diseño (succión o presión) y un
cuadrado a escala del área efectiva elegida. Solo para cubiertas a dos aguas o planas (las demás formas, Figs. 5.3-3 a
5.3-8, tienen otra zonificación y muestran un aviso). Es esquemático: franjas de ancho `a`. Junto al campo de área hay un
asistente (`viento102/edificio_cr/area_efectiva.py`): área efectiva = luz × ancho efectivo, con ancho ≥ luz/3 en tramos entre
apoyos (Cap. 1, definición y Comentario); solo sirve para elegir (GCp), la carga va sobre el área tributaria real.

**Empaquetado y CI.** `pyproject.toml` es la fuente de las dependencias (`requirements.txt` las replica) y de la
configuración de pytest (`testpaths = viento102, gui`; ya no existe `pytest.ini`). `ingro_brand` no se empaqueta: vive en
`../shared` y `ui/app.py` lo agrega al `sys.path`. El job `wind` de `.github/workflows/tests.yml` valida que
`pyproject.toml` y `requirements.txt` coincidan, hace un humo (`--help` de los 8 runners + ventana con 8 pestañas) y
corre `python -m pytest -q`.

### Detalle por bloque

- [Enlaces a las páginas del reglamento](estado/00-enlaces-al-reglamento.md) (clic en cada cita de la interfaz)

El detalle de cada bloque vive en `estado/` (un archivo por bloque):

- [Bloque 2: Componentes y Revestimientos (C&R) de Edificio — en curso](estado/01-bloque-2.md)
- [Bloque 2b: Parte 2 del Cap. 5 (edificios h > 20 m) — terminado](estado/02-bloque-2b.md)
- [Bloque 2c: Parte 4 del Cap. 5 (accesorios sobre techo) — parcial](estado/03-bloque-2c.md)
- [Bloque 2c (cont.): Art. 5.9, aleros adosados a paredes — terminado](estado/04-bloque-2c-cont.md)
- [Bloque CA-1: Cubierta Aislada, C&R — Art. 5.5 (Cap. 5, Parte 3) — terminado](estado/05-bloque-ca-1.md)
- [Bloque Cartel-1: Cartel, SPRFV — Art. 4.4 (Cap. 4) — terminado](estado/06-bloque-cartel-1.md)
- [Bloque OE-1: Otras Estructuras, SPRFV — Art. 4.5.1 (Cap. 4) — terminado](estado/07-bloque-oe-1.md)
- [Bloque OE-2: Parapetos/voladizos SPRFV (Arts. 2.4.4/2.4.5) + carga mínima de otras estructuras (Art. 4.8) — terminado](estado/08-bloque-oe-2.md)
- [Bloque CA-2: SPRFV de Cubierta Aislada — Art. 2.4.3 (Cap. 2) — terminado](estado/09-bloque-ca-2.md)
- [Bloque ST-1: Silos y Tanques, SPRFV + C&R — Arts. 4.5.2 y 5.10 — terminado](estado/10-bloque-st-1.md)
- [Bloque PS-1: Paneles solares de bajo perfil sobre techos — Art. 4.5.3 (Cap. 4) + Art. 5.11 (Cap. 5) — terminado](estado/11-bloque-ps-1.md)
- [Bloque PS-2: cierre de "Paneles solares" — Art. 4.5.4 (Cap. 4) + Art. 4.5.5 (Cap. 4, sin parte dinámica) + Art. 5.12 (Cap. 5) — terminado](estado/12-bloque-ps-2.md)
- [Contraste con la calculadora web «CIRSOC Viento» (2026-12-09): 4 correcciones, clasificación de cerramiento por aberturas y G/Gf elegible en la interfaz](estado/13-contraste-cirsoc-viento-web.md)

### Cubiertas curvas del SPRFV (2026-12-09)

Pestaña «Cubiertas curvas» (`ui/pages/cubiertas_curvas_page.py`, runner `gui/ejecutar_cubiertas_curvas.py`, núcleo
`viento102/edificio_sprfv/cubiertas_curvas.py`, tests `test_cubiertas_curvas.py` y `test_ejecutar_cubiertas_curvas.py`).
- **Abovedadas (Fig. 2.4-3, pág. 107 del PDF):** tablas literales, verificadas contra el PDF y contra la web. q = qh con
  h = arranque + f/2 (criterio del Art. 1.2 para θ > 10°; **a confirmar con el revisor**). Zonas del viento paralelo
  medidas desde barlovento: 0–B/10, B/10–B/2, > B/2.
- **Cúpulas (Fig. 2.4-2, pág. 106):** gráfico de rectas, vértices **leídos midiendo píxeles** (±0,03 en Cp); curvas A
  (hD/D = 0; 0,25; ≥ 1), B y C (hD/D = 0; ≥ 0,5). Casos de carga A y B de la nota 1; q(hD + f); f/D ∈ [0,05; 0,5]
  (menos: Fig. 2.4-1, no incluida). **Pendiente de revisión técnica:** la lectura del gráfico, y que en la vista 3D el
  ángulo θ se toma lineal con la posición a lo largo de la dirección del viento (esquemático).
- Fuera de alcance: C&R de estas cubiertas (ya están en Edificio — C&R, Figs. 5.3-7 y 5.3-8).

### Asistente de Kzt (2026-12-09)

Botón «Asistente de Kzt…» bajo el campo Kzt de las 8 pestañas (`ui/widgets/asistente_kzt.py`, núcleo
`topografia.evaluar_kzt`). Pide forma del relieve (loma, escarpa, colina), H, Lh, lado de la cresta, x, z y la
condición 1 del Art. 1.8.1 (la confirma la persona: no se deriva); muestra K1, K2, K3 y Kzt = (1 + K1·K2·K3)², las
condiciones que fallan (entonces Kzt = 1,0) y las notas aplicadas (Nota 2 de la Fig. 1.8-1, fuera de influencia).
Usa la exposición del formulario y sugiere z = h cuando la pestaña tiene h. **Limitación:** el Kzt cargado es único
para toda la estructura (el núcleo ya evalúa un Kzt por z, pero los runners aplican uno solo); z = 0 es conservador.
Kzt variable con z y por dirección de viento queda como mejora.

### Validación de entradas (2026-12-09)

`validar_datos_viento` (`gui/ejecutar_edificio_sprfv.py`, común a todos los runners) rechaza con `ErrorEntrada`:
V, Kzt, altitud, G o altura de abertura no finitos; Kzt < 1 o > 5; altitud fuera de [-500, 6000] m; G forzado
fuera de (0, 3]; categoría de riesgo inexistente (antes caía en silencio a la II). Avisa, sin bloquear, si la
abertura está más alta que h. Los topes (5, ±, 3) son criterio de ingeniería, no del reglamento; son constantes
`KZT_MAXIMO`, `ALTITUD_MIN/MAX` y `G_FORZADO_MAX`. En la pestaña SPRFV el motivo se ve en rojo sobre las tarjetas.

## 6. Correcciones encontradas contra el prompt original (verificadas contra el PDF)

Estas son diferencias reales entre lo que decía el resumen del prompt de arranque
y lo que dice el reglamento. Quedan documentadas acá porque son fáciles de volver
a asumir mal si se repite el resumen de memoria en vez de volver a verificar:

1. **GCpi no está en el Art. 1.10** (clasificación cualitativa de cerramiento),
   sino en el **Art. 1.11 / Tabla 1.11-1** (valores numéricos). Son artículos
   distintos.
2. **La Categoría de Riesgo se define en el Art. 1.14** (Tabla 1.14-1), no en el
   1.5 (el 1.5 solo *consume* esa categoría para elegir el mapa de velocidad).
3. **Mapeo de mapas de velocidad** (esto sí coincidía con el prompt, confirmado
   literal): Categoría II → Fig. 1.5-1A; III y IV → Fig. 1.5-1B; I → Fig. 1.5-1C.
4. **La fórmula de ensamblado final NO es `p = q·G·Cp − qh·(±GCpi)`** como decía
   el resumen del prompt, sino `p = q·G·Cp − qi·(GCpi)` (Art. 2.4.1), donde `qi`
   es `qh` para edificios cerrados y para presión interna negativa en
   parcialmente cerrados/abiertos, pero es **`qz` evaluada a la altura de la
   abertura más alta** para la presión interna **positiva** en edificios
   parcialmente cerrados/abiertos (cambio explícito de la edición 2025 respecto
   de 2005, explicado en el comentario C 2.4.1: usar qh ahí daba hasta 59% de
   sobreconservadurismo en su propio ejemplo).
5. **Kz tope 2,41** (no 2,01 de 2005) — esto coincidía con el prompt, confirmado.
6. **El quiebre de tabla de Cp de cubierta (Fig. 2.4-1) está en θ=10°, no en 7°**
   como decía el prompt. El "7°" corresponde al campo de validez del Método
   Simplificado (Art. 2.5.2, Parte 2 del Cap. 2 — un procedimiento distinto, no
   implementado). "27°" no aparece en ninguna tabla de SPRFV verificada.
7. **Tabla 1.11-1 tiene 4 clasificaciones de cerramiento** (abierto,
   parcialmente abierto, parcialmente cerrado, cerrado), no 3 como decía la
   lista de entradas del prompt ("cerrado / parcialmente cerrado / abierto").
8. **B y L (Art. 1.3) no son medidas fijas del edificio**: B="dimensión normal
   al viento", L="dimensión paralela al viento", y como el SPRFV se calcula para
   las 2 direcciones normales (Art. 2.4.6), B y L se intercambian entre
   direcciones. Esto afecta a todo lo que use B/L: G/Gf (Bloque 1c) y Cp de
   pared (Bloque 1e). Se resolvió con `PlantaEdificio` (dimensiones físicas
   fijas) + `geometria_para_direccion()` en `tipos.py`, usado en el ensamblado
   (Bloque 1f).
9. En la Fig. 1.8-1 (Kzt) hay una **inconsistencia real dentro del propio
   reglamento**: la tabla genérica de K1 dice en su Nota 4 "usar para cualquier
   exposición", pero sus valores en realidad coinciden solo con Exposición C de
   la tabla de parámetros (que sí discrimina B/C/D). Se optó por usar siempre la
   fórmula con el cociente específico de la exposición (más preciso), documentado
   como decisión de criterio en `topografia.py`.

## 7. Convenciones adoptadas

- Todo el código y los docstrings en español, nombres de variables/funciones en
  español (`calcular_kz`, `obtener_gcpi`, etc.), salvo símbolos que son notación
  estándar del reglamento (`Kz`, `Cp`, `GCpi`, etc., usados tal cual en
  comentarios/nombres cuando no generan ambigüedad).
- Cada función pública cita artículo/tabla/figura exacta en su docstring.
- Cuando el reglamento da dos valores de Cp para un mismo punto (succión/presión,
  Nota 3 de Fig. 2.4-1), se devuelven ambos (`CasosCp`), nunca se descarta uno.
- Cuando hay una decisión de modelado que el reglamento no especifica con un
  algoritmo formal (p. ej. interpolación de tablas con signos mixtos), se
  documenta explícitamente en el docstring del módulo como "FLAG" o "supuesto",
  no se resuelve en silencio.
- Los tests, donde es posible, reproducen un ejemplo resuelto del propio
  reglamento (el caso más fuerte: Bloque 1c reproduce la Tabla C 1.9-1 completa,
  con coincidencia exacta en G=0,818 y Gf=1,162). Donde no hay ejemplo resuelto,
  se transcriben puntos tabulados exactos (sin interpolar) como caso base, y se
  agregan tests de interpolación/casos límite por separado.
- Sin dependencias gráficas ni de UI en `viento102/edificio_sprfv/`.

## 8. Fuera de alcance / pendiente (explícito, no implementado)

Del núcleo de Edificio SPRFV (Bloques 1a-1f):
- Fórmula de frecuencia natural aproximada para paredes de corte (Art. 1.9.3,
  requiere geometría Ai/Di/hi por muro que el modelo actual no tiene).
- Estratificación de la pared a barlovento por altura (usa qz en z=h fijo, no
  una franja variable con z).
- Derivación automática de categoría de exposición desde distancias de fetch /
  rugosidad de terreno (Art. 1.7.3) — la exposición es input directo del
  usuario.
- Mapa de velocidad básica digitalizado: la tabla de ciudades de la Fig. 1.5-1D sí está
  (`ciudades_viento.py`); para otro lugar V se lee del mapa y se carga a mano.
- Regiones especiales de viento (Art. 1.5.2) y estimación de V desde datos
  climáticos regionales (Art. 1.5.3).
- Directores geométricos: derivar de la planta la zona de cada elemento.
- Solados de cubierta no adheridos (Art. 5.12): p = qh·CLnet con el (GCp) de la Fig. 5.3-2A o 5.4-1; no tiene pestaña.

Pendientes de decisión (requieren al responsable técnico antes de tocar código):
- **γc de paneles solares (Ec. 4.5-6)**: el reglamento imprime máx(0,6 + 0,06·Lp; 0,8) con Lp en metros, y así nunca
  gobierna el primer término (Lp ≤ 2,10 m). En ASCE 7-16 (Sec. 29.4.3) el 0,06 va con Lp en pies, que daría hasta
  γc ≈ 1,01. Puede ser una errata de conversión: se calcula como está impreso y la memoria avisa cuánto cambiaría.
- **G sin verificar rigidez**: los runners usan G = 0,85 por defecto; desde el 2026-10-21 el reporte del
  edificio SPRFV avisa cuando h > 60 m o h > 4× la menor dimensión (criterio orientativo). Desde el
  2026-12-09 la pestaña SPRFV permite elegir G calculado (Ec. 1.9-6) o Gf (Ec. 1.9-10, con n1 dato o
  estimada y β); las demás tipologías siguen con 0,85.
- **Excepción de la distancia `a` (Fig. 5.3-1)**: corregida el 2026-10-21; ahora 0,8h es un
  tope sobre `a` (como ASCE 7), no un nuevo multiplicador. Confirmar la redacción contra el PDF.
- **Presión mínima de C&R (Art. 5.2.2)**: solo se aplica en edificios de h ≤ 20 m; no
  en la Parte 2, cubierta aislada, silos ni paneles. Confirmar si el artículo es
  general para todos los C&R.

## 9. Qué cubre de cada capítulo del reglamento

| Cap. | Contenido | Estado |
|---|---|---|
| 1 | Requisitos generales (V, Kd, exposición, Kzt, G/Gf, GCpi, Ke, qz/qh) | ✅ Completo (Bloques 1a-1d) |
| 2 | Edificio, SPRFV, Procedimiento Direccional | ✅ Completo para edificio cerrado (Bloques 1e-1f, + Arts. 2.4.4/2.4.5 "voladizos"/"parapetos" — nótese: son ARTÍCULOS, con punto, distintos de las FIGURAS 2.4-4/5/6 con guion, ver abajo). Figs. 2.4-2 (cúpulas) y 2.4-3 (abovedadas/arcos) hechas el 2026-12-09 (ver «Cubiertas curvas del SPRFV»). Figs. 2.4-4/5/6/7 (cubierta aislada) hechas (Bloque CA-2). |
| 3 | Procedimiento envolvente (SPRFV, alternativa al Cap. 2) | ❌ No implementado — **el propio INTI-CIRSOC lo sacó de la parte prescriptiva** (Art. 3.1: "no está contemplado en el presente Reglamento", se movió al Apéndice C, no adjunto). Prioridad mínima, no forma parte del reglamento activo. |
| 4 | Accesorios de edificios y OTRAS ESTRUCTURAS, SPRFV, Proc. Direccional: Carteles (4.4), equipos sobre techo/silos/paneles solares (4.5), parapetos (4.6), voladizos (4.7), cargas mínimas (4.8) | Art. 4.4 ✅, 4.5.1 ✅, 4.5.2 ✅ (caso aislado + agrupado SPRFV), 4.5.3 ✅ (Bloque PS-1), 4.5.4 ✅ (Bloque PS-2), 4.5.5 🟡 (Bloque PS-2, parte ESTÁTICA completa; parte dinámica Fig. 4.5-11 ❌), 4.6-4.8 ✅ |
| 5 | C&R | Parte 1 (h<=20m) ✅, Parte 2 (h>20m) ✅, Parte 3 (edificios abiertos, Art. 5.5) ✅ (Bloque CA-1), Parte 4 (parapetos/voladizos/equipos/aleros, Arts. 5.6-5.9) ✅, Parte 5 (Art. 5.10 silos ✅ completo — Bloque ST-1; Art. 5.11 paneles solares ✅ Bloque PS-1, dispatch a 4.5.3; Art. 5.12 solados: sin pestaña, sale de las Figs. 5.3-2A/5.4-1), Parte 6 (procedimiento simplificado, Art. 5.13) ❌ |
| 6 | Procedimiento de túnel de viento | N/A permanente — son requisitos de ensayo físico en laboratorio (cuándo es obligatorio, cómo validar resultados), no hay fórmulas que programar. Como mucho, a futuro, una función que avise "esta geometría requiere túnel de viento según Art. X.1.3" (validación de entrada, no cálculo). |

Posibles bloques nuevos, ninguno empezado:

- **Art. 4.5.5, Fig. 4.5-11**: parte dinámica de los paneles en el terreno (necesita la frecuencia natural del sistema).
- **Figs. 4.5-1 a 4.5-3**: chimeneas, tanques, carteles abiertos y torres reticuladas con la edición 2025 (con la 2005 ya
  están en «Cartel»).
- **Art. 5.13**: procedimiento simplificado para edificios bajos. No agrega capacidad: todo lo que cubre ya se calcula.
