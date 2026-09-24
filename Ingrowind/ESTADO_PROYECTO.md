# Estado del proyecto — Núcleo de cálculo SPRFV Edificio (CIRSOC 102-25)

> Este documento existe para que un chat nuevo (sin memoria de las conversaciones
> anteriores) pueda retomar el trabajo sin perder contexto. Cada bloque se trabaja
> en un chat separado; **al arrancar un chat nuevo, leer primero este archivo
> completo**, y después el archivo/módulo del bloque puntual que toque.

## 1. Qué es esto

Herramienta propia de cálculo de cargas de viento según el **Reglamento Argentino
de Acción del Viento sobre las Construcciones CIRSOC 102, edición julio 2025**,
para uso interno de INGROMA / Solana SRL. Inspirada en el alcance funcional de
Zonda/ZondaPro (que resuelve lo mismo para CIRSOC 102-2005) pero desarrollada
desde cero.

El proyecto completo cubre tres tipologías — **Edificio (SPRFV + C&R)**, **Cartel**
y **Cubierta Aislada** — con arquitectura por capas (núcleo de cálculo → directores
geométricos → escena 3D → GUI PySide6 → reportes). **Lo único implementado hasta
ahora es el núcleo de cálculo del SPRFV de Edificios**, Bloques 1a-1f (ver abajo).
El resto (C&R, Cartel, Cubierta Aislada, GUI, 3D, reportes) todavía no se empezó.

## 2. Archivos clave

| Archivo | Qué es |
|---|---|
| `PROMPT_edificio_SPRFV_CIRSOC102-2025.md` | Especificación original de este bloque (pipeline, requisitos no negociables, orden de validación por bloques). Sigue vigente como contrato de trabajo. |
| `Reglamento-CIRSOC-102-25.pdf` | **Fuente de verdad normativa única.** Nunca asumir un valor de memoria ni tomarlo de un resumen sin verificarlo contra este PDF. |
| `CIRSOC INPRES 102 - Acción del Viento sobre Construcciones.pdf` | Edición anterior (2005/INPRES), no usar como fuente — solo por si hace falta comparar. |
| `ESTADO_PROYECTO.md` | Este archivo. |
| `viento102/` | Paquete Python del núcleo de cálculo. |
| `viento102/edificio_sprfv/` | Módulos del SPRFV de Edificio (Bloques 1a-1f). |
| `viento102/tests/test_bloque_1a.py` … `test_bloque_1f.py` | Tests, uno por bloque, cada uno citando el artículo/tabla del reglamento contra el que se verificó. |
| `main.py` | Punto de entrada: `python main.py` abre la GUI (`gui/gui_edificio.py`). |
| `gui/gui_edificio.py` | Ventana gráfica (tkinter) del runner de SPRFV de Edificio. Reemplaza a `gui/interactivo.py` como forma normal de uso -- ver nota al final de la sección 9. |
| `gui/interactivo.py` | Modo interactivo por consola (pregunta-respuesta). Se mantiene para uso desde terminal / scripting, pero `Calcular_Edificio.bat` ahora abre la GUI en vez de esto. |
| `gui/ejecutar_edificio_sprfv.py` | Runner/CLI que arma el pipeline sobre `viento102` (`python -m gui.ejecutar_edificio_sprfv`); lo usan tanto `gui_edificio.py` como `interactivo.py`. |
| `reportes/memoria_pdf.py`, `reportes/visual_edificio.py` | Exportación a PDF y dibujos (matplotlib) de la memoria de cálculo, sin dependencia de tkinter. |

**Reorganización en carpetas (2026-09-24)**: separado en `viento102/` (núcleo
puro), `gui/` (entry points + runner CLI, tkinter) y `reportes/` (PDF +
dibujos), siguiendo el mismo patrón que Ingrohydra. No hubo cambios de
comportamiento, solo de ubicación/imports -- ver el `README.md` del monorepo,
sección "Próximos pasos".

El `Comparativo_CIRSOC102_2005_2025.docx` que menciona el prompt original **no
está presente como archivo local** — no se usó; toda la verificación se hizo
contra el PDF completo directamente.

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
import fitz  # pip install pymupdf
doc = fitz.open('Reglamento-CIRSOC-102-25.pdf')
for i in range(N, M):  # 0-indexed
    pix = doc[i].get_pixmap(dpi=200)
    pix.save(f'pagina_{i+1}.png')
```

Para búsquedas de texto rápidas (ubicar en qué página está un artículo/tabla,
antes de decidir si hace falta la imagen), extraer el PDF completo a un .txt una
vez por sesión:

```python
import fitz
doc = fitz.open('Reglamento-CIRSOC-102-25.pdf')
with open('cirsoc102.txt', 'w', encoding='utf-8') as f:
    for i, p in enumerate(doc):
        f.write(f'\n===PAGE {i+1}===\n')
        f.write(p.get_text())
```

(Esto se hizo en el scratchpad de cada sesión anterior — no persiste entre
chats, hay que regenerarlo si se necesita.)

## 5. Estado por bloque

| Bloque | Contenido (Art./Fig.) | Módulo(s) | Tests | Estado |
|---|---|---|---|---|
| 1a | Velocidad básica + mapa de riesgo + direccionalidad + exposición (Arts. 1.5-1.7) | `tipos.py`, `constantes_terreno.py`, `velocidad_basica.py`, `direccionalidad.py`, `exposicion.py` | `test_bloque_1a.py` (11) | ✅ Confirmado |
| 1b | Factor topográfico Kzt (Art. 1.8) | `topografia.py` | `test_bloque_1b.py` (25) | ✅ Confirmado |
| 1c | Factor de ráfaga G/Gf (Art. 1.9) | `factor_rafaga.py` | `test_bloque_1c.py` (17) | ✅ Confirmado |
| 1d | Presión dinámica qz/qh, Tabla 1.13-1 (Art. 1.13) + Ke (Art. 1.12, sin bloque propio) | `presion_dinamica.py`, `altitud.py` | `test_bloque_1d.py` (22) | ✅ Confirmado |
| 1e | Coeficientes Cp de paredes y cubierta (Fig. 2.4-1) | `coeficientes_presion.py` | `test_bloque_1e.py` (36) | ✅ Confirmado |
| 1f | Ensamblado final por zona/dirección (Art. 2.4.1) + GCpi (Art. 1.11, sin bloque propio) + carga mínima (Art. 2.1.5) | `presion_interna.py`, `ensamblado.py`, `carga_minima.py` | `test_bloque_1f.py` (19) | ✅ Confirmado |

**Total: 130 tests, todos pasando.** Correr con:

```bash
cd viento102/..   # raíz del proyecto (donde está este archivo)
python -m pytest viento102/ -v
```

El pipeline completo (Bloques 1a-1f) está funcionalmente terminado. Lo que sigue
NO es parte de este pipeline: es el siguiente tramo del roadmap (ver sección 8).

### Bloque 2: Componentes y Revestimientos (C&R) de Edificio — en curso

Fuente: CIRSOC 102-25, Capítulo 5 (verificado desde cero, no estaba explorado
al momento de escribir la sección 8 original). El capítulo tiene 6 Partes;
"Edificio" corresponde a la Parte 1 (h<=20 m o baja altura) y Parte 2 (h>20 m).
La Parte 3 (edificios abiertos) es en realidad la tipología "Cubierta Aislada"
del roadmap, no "Edificio". Ver también Fig. 5.3-2A, Fig. 5.3-1A, Tablas
C 5.3-1 a C 5.3-8 (renderizadas como imagen, págs. 184-199 del PDF).

Bloque 2a = Parte 1 completa (h<=20 m), dividido en fases:

| Fase | Contenido (Fig./Tabla) | Módulo(s) | Tests | Estado |
|---|---|---|---|---|
| 2a-1 | Paredes (Fig. 5.3-1) + cubierta plana/2 aguas/4 aguas (Fig. 5.3-2A-G) | `zonificacion.py`, `coeficientes_presion_cr.py`, `ensamblado_cr.py` | `test_bloque_2a.py` (76) | ✅ Confirmado |
| 2a-2 | Cubierta escalonada (Fig. 5.3-3) + 2 aguas múltiple (Fig. 5.3-4) | `coeficientes_presion_cr.py` (+`gcp_cubierta_escalonada`, `gcp_cubierta_dos_aguas_multiple`), `zonificacion.py` (+`calcular_a_dos_aguas_multiple`) | `test_bloque_2a2.py` (27) | ✅ Confirmado |
| 2a-3 | Vertiente única (Fig. 5.3-5A/5.3-5B) | `coeficientes_presion_cr.py` (+`gcp_cubierta_vertiente_unica`, enum `ZonaCubiertaVertienteUnica`) | `test_bloque_2a2.py` (incluido) | ✅ Confirmado |
| 2a-3b | Diente de sierra (Fig. 5.3-6) | `coeficientes_presion_cr.py` (+`gcp_cubierta_diente_sierra`, enum `ModuloDienteSierra`), `zonificacion.py` (+`calcular_a_diente_sierra`) | `test_bloque_2a3b.py` (22) | ✅ Confirmado |
| 2a-4 | Cúpula (Fig. 5.3-7) + abovedada (Fig. 5.3-8) + superficie inferior de edificios elevados (Fig. 5.3-1A) | `coeficientes_presion_cr.py` (+`gcp_cubierta_cupula`, `gcp_cubierta_abovedada`, `gcp_superficie_inferior_elevado`, `gcp_superficie_inferior_elevado_zona_4_mas`), `zonificacion.py` (+`calcular_a_b`) | `test_bloque_2a4.py` (28) | ✅ Confirmado |

**Total del proyecto: 303 tests, todos pasando** (`python -m pytest viento102/ -v`).

**Bloque 2a (C&R de Edificio, Parte 1, h<=20 m) queda funcionalmente
COMPLETO**: las 8 formas de cubierta de la Parte 1 (paredes, plana, 2
aguas, 4 aguas, escalonada, 2 aguas múltiple, vertiente única, diente de
sierra, cúpula, abovedada, superficie inferior de elevados) están
implementadas con tests citando la fuente.

Nota sobre cómo se cerró Fig. 5.3-6 (diente de sierra), para cuando haga
falta el mismo método en otra figura sin tabla de ecuaciones: se renderizó
la página a 600dpi, se detectaron las líneas de grilla por color (no por
posición fija) y se ajustó una regresión lineal píxel->valor usando el
supuesto de espaciado uniforme entre grillas (confirmado con desviación
<2px), y cada curva se siguió por continuidad de posición entre columnas
consecutivas (no por su orden de arriba hacia abajo, que se rompe si dos
curvas se cruzan -- acá Zona 2 y Zona 3-módulos B/C/D se cruzan entre A=4 y
A=5 m2). Los valores finales se redondearon al 0,05 más cercano tras
confirmar que el error de medición (~0,01-0,03) era mucho menor que la
distancia a la grilla de 0,05 en casi todos los puntos. El script de
análisis no se guardó en el repo (vivió en el scratchpad de la sesión);
si hace falta repetir el método, está descripto en detalle en el
historial de la conversación donde se cerró este bloque.

Notas de la Fase 2a-4:
- Fig. 5.3-7 (cúpula) y Fig. 5.3-8 (abovedada) son las únicas figuras del
  capítulo SIN dependencia de área tributaria (tabla fija por ángulo/r).
- Fig. 5.3-7: **usa `q(hD+f)`, NO `qh`** (Nota 1 de la figura) -- a
  diferencia de toda otra figura de este capítulo. Queda a cargo del
  ensamblado evaluar la presión dinámica a esa altura específica en vez de
  a la altura media de cubierta.
- Fig. 5.3-8 (abovedada): Zona 1 se interpola linealmente en `r` (no en
  área) entre los puntos tabulados (0,2/0,3/0,5); Zona 2 delega en
  `gcp_cubierta_dos_aguas_inclinada` con `theta=arctan(2r)`; `r<=0,1`
  delega enteramente en `gcp_cubierta_baja_pendiente` (Fig. 5.3-2A). FLAG
  de modelado: el reglamento no define qué hacer entre r=0,1 (frontera de
  delegación, no un número) y r=0,2 (primer punto numérico de la tabla) --
  se satura al valor de r=0,2 en ese tramo, documentado en el docstring.
- Fig. 5.3-1A (superficie inferior de edificios elevados) no tiene tabla de
  GCp propia: el Art. 5.3.2.1 remite literalmente a la Fig. 5.3-2A (zonas
  1'/1/2/3, con h=hB) y a la Nota 8 de esa misma figura para la zona "4+"
  (curva positiva de Zona 4 de paredes, Fig. 5.3-1). `calcular_a_b`
  implementa la distancia aB = min(0,4·hB, ancho de pared) del Art.
  5.3.2.1 inciso 2 (sin piso mínimo, a diferencia de `calcular_a`).

**Nota sobre Fig. 5.3-6 (diente de sierra), por qué quedó pendiente**: a
diferencia de TODAS las demás figuras de este capítulo (que tienen curvas de
GCp de exactamente 2 tramos: plano-log lineal-plano, con 2 puntos de
quiebre), la Fig. 5.3-6 tiene al menos una curva (Zona 3, módulo A, la de
mayor succión) con 3 tramos -- un quiebre intermedio adicional cuya posición
en x no se pudo leer con confianza por pixel-conteo sobre la imagen
renderizada (a diferencia de las demás figuras sin tabla de ecuaciones,
como la 5.3-4 y 5.3-5, donde todos los quiebres caían exactamente sobre
o a mitad de camino entre líneas de grilla, acá el segundo quiebre no
coincide limpiamente con ninguna grilla vertical visible). Además, la nota
de la propia figura aclara que los coeficientes de las zonas de esquina
(Zona 3) difieren entre el primer módulo ("A", a barlovento) y los módulos
siguientes ("B, C, D"), y el gráfico muestra dos curvas de Zona 3 distintas
que hay que poder distinguir con certeza antes de transcribirlas. Se
prefirió NO transcribir un valor sin confianza alta (regla de trabajo,
sección 3, punto 6) y dejarlo pendiente para una sesión dedicada a
recalibrar la lectura de píxeles de esta figura específica (ver imágenes ya
renderizadas en el scratchpad de esta sesión, `fig_5_3_6_*.png` -- no
persisten entre chats, hay que re-renderizar la pág. 197 del PDF).

Notas de la Fase 2a-2:
- Fig. 5.3-3 (escalonada) NO define tabla de GCp propia: su propia nota
  remite literalmente a los valores de la Fig. 5.3-2A. `gcp_cubierta_escalonada`
  es una función separada (no solo un alias documentado) que delega en
  `gcp_cubierta_baja_pendiente`, para que el código que arme el pipeline por
  figura no tenga que recordar la equivalencia. La geometría de zonas cerca
  de cada escalón (que usa 0,6·h2, la altura local del escalón, en vez de
  0,6·h) queda fuera de alcance, igual que el resto de la derivación
  automática de geometría en este proyecto.
- Fig. 5.3-4 (2 aguas múltiples) NO tiene tabla de ecuaciones en el texto del
  reglamento (a diferencia de casi todas las demás figuras de este capítulo):
  los coeficientes se transcribieron leyendo los quiebres de grilla de la
  imagen de la Fig. 5.3-4 en alta resolución (400 dpi), confirmando
  pixel a pixel que cada quiebre cae exactamente sobre o a mitad de camino
  entre líneas de grilla.
- `calcular_a_dos_aguas_multiple` reutiliza la misma fórmula base que
  `calcular_a`, pero sin la excepción de edificios grandes de baja pendiente
  (esa excepción es específica de la Fig. 5.3-1, no está en la Notación de la
  Fig. 5.3-4) y con 'menor dimensión' referida a un módulo de un solo vano,
  no al edificio completo.

`viento102/edificio_cr/` reutiliza tipos de `edificio_sprfv/` (`PlantaEdificio`,
`ClasificacionCerramiento`, `obtener_gcpi`, `calcular_qh`) — no duplica Capítulo 1.

Decisiones de modelado documentadas como FLAG en el código (revisar si se
necesita precisión mayor):
- `zonificacion.calcular_a`: interpretación de la excepción de la Fig. 5.3-1
  para edificios con dimensión mínima >90 m y theta<=7° (el reglamento no
  aclara si 0,8h reemplaza a 0,4h en la fórmula base o actúa aparte; se
  adoptó la lectura que hace que la excepción tenga efecto real).
- `coeficientes_presion_cr.gcp_cubierta_cuatro_aguas_inclinada`: para
  27°<theta<45° (rango sin tabla propia, Fig. 5.3-2G es solo para 45°
  exacto), se interpola linealmente en theta entre los valores de la Fig.
  5.3-2F (en 27°) y la Fig. 5.3-2G (45°), siguiendo la instrucción textual
  del comentario C 5.3 ("se pueden calcular los coeficientes... por
  interpolación"), que no da fórmula explícita.

Todas las fases del Bloque 2a (Parte 1 del Cap. 5, edificios h<=20 m) están
terminadas: 2a-1, 2a-2, 2a-3, 2a-3b y 2a-4.

### Bloque 2b: Parte 2 del Cap. 5 (edificios h > 20 m) — terminado

Fuente: Art. 5.4.1/5.4.2, Ec. (5.4-1), Tabla 5.4-1, Fig. 5.4-1. Nuevo módulo
`viento102/edificio_cr/parte2_h_mayor_20m.py`, con tests en
`test_bloque_2b.py` (22).

- `gcp_cubierta_pared_h_mayor_20` / `gcp_pared_h_mayor_20`: Fig. 5.4-1
  (paredes y cubiertas, theta<=7°). Sin tabla de ecuaciones en el texto:
  valores leídos de la imagen (pág. 200 del PDF, 600dpi) con el mismo
  método píxel-a-píxel de la Fig. 5.3-6. A diferencia de esa figura, acá
  las 5 curvas negativas son cada una un ÚNICO tramo log-lineal de A=1 a
  A=50 m2 (sin quiebre intermedio). La curva positiva es una sola,
  compartida por Zona 4 y Zona 5, con quiebre atípico en A=2 m2 (no A=1
  como el resto del capítulo). Las cubiertas (zonas 1/2/3) NO tienen caso
  positivo en esta figura (se devuelve 0,0, documentado explícitamente).
- Para theta>7°, el Art. 5.4.2 remite a figuras YA implementadas
  (5.3-2A-G, 5.3-5A/B, 5.3-7, 5.3-8) -- no se duplicó esa lógica, solo se
  documentó el dispatch (Tabla 5.4-1, Paso 6) para quien arme el pipeline.
- `calcular_presion_h_mayor_20`: Ec. (5.4-1), p=q·(GCp)−qi·(GCpi). A
  diferencia de la Parte 1 (qh único), acá `q` puede ser qz (pared a
  barlovento) o qh (resto), y `qi` distingue caso positivo/negativo -- se
  modeló con el dataclass `PresionesDinamicasH20` para que quien ensambla
  el cálculo arme el q/qi correcto por superficie antes de llamar a la
  función (esta función no deriva z ni decide qué superficie es cuál).
- `zona_techo_con_parapeto`: Nota 7 de la Fig. 5.4-1 (parapeto>=1m con
  theta<=10° trata Zona 3 como Zona 2).
- `calcular_a_h_mayor_20`: fórmula de 'a' más simple que la de Parte 1
  (sin término 0,4h, sin piso del 4%, solo piso de 1m).

Nota de refactor: `gcp_multitramo_log` (antes `_gcp_multitramo_log`) se
volvió pública en `coeficientes_presion_cr.py` para que este nuevo módulo
la reuse sin importar un símbolo privado entre archivos.

### Bloque 2c: Parte 4 del Cap. 5 (accesorios sobre techo) — parcial

Fuente: Arts. 5.6 (parapetos), 5.7 (voladizos de cubierta), 5.8
(equipamientos sobre techo). Nuevo módulo
`viento102/edificio_cr/parte4_accesorios.py`, tests en `test_bloque_2c.py`
(11).

A diferencia de las Partes 1-3, esta Parte NO trae coeficientes de presión
propios (sin figuras nuevas con tablas de GCp): reutiliza enteramente las
figuras de pared/cubierta ya implementadas (5.3-1, 5.3-2A-G, 5.3-3 a
5.3-8, 5.4-1), combinándolas con una lógica de ensamblado distinta por
artículo.

- `calcular_presion_parapeto` (Ec. 5.6-1): p=qp·[(GCp)−(GCpi)], aplicada
  por separado a la cara de barlovento y sotavento del parapeto (dos
  casos de carga, Fig. 5.6-1, sin coeficientes propios). Devuelve un
  dataclass con ambas presiones más una "neta" (documentada como uso
  para el diseño del parapeto como conjunto, no para revestimientos
  individuales).
- `calcular_gcp_voladizo` / `calcular_presion_voladizo` (Ec. 5.7-1):
  **corrección de signo importante**, verificada contra el ejemplo
  numérico resuelto del comentario C 5.3 (ya citado en el Bloque 2a): el
  texto del Art. 5.7 dice "GCp = suma de las contribuciones" de la
  superficie superior e inferior, pero el ejemplo resuelto (GCp
  techo=-2,0, GCp pared=+1,0 → GCp total=-3,0) deja claro que la
  aritmética real es una RESTA del (GCp) positivo de pared, no una suma
  literal de los valores tabulados. Documentado en detalle en el
  docstring de ``calcular_gcp_voladizo`` para que no se reintroduzca el
  error de signo en una sesión futura.
- `calcular_presion_pared_equipo_sobre_techo` /
  `calcular_presion_cubierta_equipo_sobre_techo` (Art. 5.8): división de
  fuerza por área, tal como pide el artículo. **Dependencia fuera de
  alcance**: la fuerza (Ff/Fv) sale del Art. 4.5.1 (Capítulo 4, "Otras
  estructuras"), que este proyecto NO implementó (el núcleo actual solo
  cubre Cap. 1 y partes del Cap. 5, ver sección 8). Estas funciones
  reciben la fuerza ya calculada como parámetro.

### Bloque 2c (cont.): Art. 5.9, aleros adosados a paredes — terminado

Fuente: Art. 5.9, Ec. (5.9-1), Tabla 5.9-1 (pasos), Tablas C 5.9-1 a C 5.9-4
(pág. Cap.5-156 a 158 del PDF). Nuevo módulo
`viento102/edificio_cr/parte4_aleros.py`, tests en
`test_bloque_2c_aleros.py` (31).

A diferencia de casi toda figura del Cap. 5, estas 4 tablas SÍ traen
fórmulas explícitas en el texto (no hubo que leer gráficos). Cubre:
- `gcp_alero_adosado_por_superficie_h20` / `_h_mayor_20` (Figs. 5.9-1A /
  5.9-2A): GCp por superficie (superior/inferior) por separado, para
  dimensionar fijaciones individuales.
- `gcp_alero_adosado_neto_h20` / `_h_mayor_20` (Figs. 5.9-1B / 5.9-2B):
  GCpn neto combinado según la relación hc/he (altura del alero en el
  borde exterior vs. en el borde adosado a la pared), para dimensionar
  la estructura del alero. Las bandas de hc/he NO son las mismas entre
  ambas tablas (h<=20m: 3 bandas, quiebres en 0,5 y 0,9; h>20m: solo 2
  bandas, quiebre en 0,1 y 0,9 -- la tabla de h>20m no define valor
  para hc/he<=0,1, se lanza ValueError en ese caso en vez de asumir).
- `gcp_alero_adosado_por_superficie_interpolado` /
  `_neto_interpolado`: Excepciones 1 y 2 del Art. 5.9 (alternativa
  opcional de interpolación lineal en h para 20 m<h<30 m, entre el
  valor a h=20m y h=30m).
- `calcular_presion_alero_adosado` (Ec. 5.9-1): p=qh·(GCp), SIN término
  de GCpi (a diferencia del resto del capítulo: el GCp de estas tablas
  ya es una presión neta que incluye ambas caras del alero).

Con esto, el Art. 5.9 queda completo. Dentro de la misma Parte 4 quedan
pendientes (no pedidos en esta sesión): Art. 5.11 (paneles solares, remite
al Art. 4.5.3 del Cap. 4, no implementado) y Art. 5.12 (solados no
adheridos).

Al retomar: leer este archivo, y decidir con el usuario el siguiente tramo
del roadmap -- candidatos razonables: Art. 5.11/5.12 (resto de la Parte 4),
Parte 5 (silos/tanques) o Parte 6 (método simplificado), o saltar a otro
punto de la sección 9 (Cartel, GUI, etc.).

### Bloque CA-1: Cubierta Aislada, C&R — Art. 5.5 (Cap. 5, Parte 3) — terminado

Fuente: Cap. 5, Parte 3 "Edificios abiertos", Art. 5.5 (Condiciones y
Presiones de viento de diseño), Ec. (5.5-1), Figuras 5.5-1 (vertiente
única), 5.5-2 (dos aguas) y 5.5-3 (dos aguas con diedro negativo).
Paquete nuevo `viento102/cubierta_aislada/` (tipología propia, no
`edificio_cr`, porque es "Cubierta Aislada" del roadmap, no C&R de
Edificio cerrado). Tests en `test_bloque_ca1.py` (32).

- Alcance acotado explícitamente a pedido del usuario a la Parte 3 del
  Cap. 5 (no se comprometió a implementar toda la tipología "Cubierta
  Aislada" del roadmap en esta sesión -- por ejemplo el SPRFV de
  cubiertas aisladas, Figs. 2.4-4 a 2.4-6 del Cap. 2, queda fuera de
  este bloque).
- A diferencia de TODO el resto del Cap. 5, esta Parte es mucho más
  simple: fórmula única `p = qh·G·CN` (sin GCpi -- CN ya es neto,
  incluye ambas superficies de la cubierta, Nota 1 de las 3 figuras),
  y las 3 figuras traen tabla explícita completa (no hubo que leer
  curvas por píxeles).
- Condiciones de aplicabilidad del Art. 5.5.1 (`es_aplicable`):
  0,25 <= h/L <= 1,0 y theta <= 45°.
- `a` (distancia de borde, `zonificacion_ca.calcular_a_cubierta_aislada`):
  misma fórmula base que `edificio_cr.zonificacion.calcular_a`, pero
  **sin** la excepción de edificios grandes de baja pendiente (esa
  excepción es específica de la Fig. 5.3-1, no aparece en la Notación
  de las Figs. 5.5-1/2/3).
- El **área efectiva de viento NO se interpola** (a diferencia del
  resto del Cap. 5, que usa interpolación log-lineal en área): la
  Nota 3 de cada figura solo permite interpolar en theta; el área
  solo selecciona una de 3 bandas fijas y tabuladas (<=a², a²-4a²,
  >4a²), transcriptas literalmente celda por celda.
- Interpolación lineal en theta (Nota 3) entre los 5 puntos tabulados
  (0°, 7,5°, 15°, 30°, 45°) -- a diferencia de la interpolación
  log-lineal en área usada en el resto del capítulo.
- Cada celda trae CN positivo y negativo (`CasosCN`, mismo patrón que
  `CasosCpCR` de `edificio_cr`): ambos casos de carga se devuelven
  siempre, nunca se descarta uno (Nota 4: signos +/- = presión hacia/
  alejándose de la superficie superior).
- Reutiliza `edificio_sprfv.presion_dinamica.calcular_qh` y
  `edificio_sprfv.factor_rafaga.calcular_g_rigido`/
  `calcular_g_rigido_completo` (Cap. 1, ya validado) para qh y G --
  no se duplicó esa lógica.

Con esto, el Art. 5.5 (Parte 3 completa) queda terminado. Dentro de la
tipología "Cubierta Aislada" del roadmap general quedan pendientes (no
pedidos en esta sesión): el SPRFV de cubiertas aisladas (Figs. 2.4-4 a
2.4-6, Cap. 2) y cualquier otro artículo de Cap. 5 fuera de la Parte 3
que aplique a edificios abiertos.

**Total del proyecto: 391 tests, todos pasando** (`python -m pytest viento102/ -v`).

### Bloque Cartel-1: Cartel, SPRFV — Art. 4.4 (Cap. 4) — terminado

Fuente: Cap. 4 "Cargas de viento sobre accesorios de edificios y otras
estructuras (SPRFV) - Procedimiento Direccional", Art. 4.4 (Cargas de
viento de diseño - paredes libres llenas y carteles llenos), Ec.
(4.4-1), Figura 4.4-1 (verificada renderizando págs. Cap.4-121/122 a
250 dpi: trae tabla explícita completa, Casos A/B y C, no hubo que leer
curvas por píxeles). Paquete nuevo `viento102/cartel/` (primer bloque
de la tipología "Cartel" del roadmap general — hasta ahora no existía
nada de esta tipología). Tests en `test_bloque_cartel1.py` (46).

- Fórmula única: `F = qh·G·Cf·As` (Ec. 4.4-1) — reutiliza `calcular_qh`
  y `calcular_g_rigido`/`calcular_g_rigido_completo` de
  `edificio_sprfv` (Cap. 1, ya validado), no se duplicó esa lógica.
- `cf_caso_ab`: tabla 2D completa (7 filas de s/h × 12 columnas de
  B/s), interpolación **bilineal** (primera vez en el proyecto que se
  interpola en 2 dimensiones a la vez — Nota 4 de la figura lo permite
  explícitamente para s/h y B/s).
- Caso C (obligatorio junto con A/B cuando B/s>=2, `requiere_caso_c`):
  fuerzas regionales por franja de ancho `s` desde el borde de
  barlovento. **FLAG de modelado** (documentado en el docstring del
  módulo): la tabla trae dos sub-tablas con estructura de bandas
  DISTINTA a cada lado de un hueco sin datos — B/s en [2,10] usa
  bandas {0-s, s-2s, 2s-3s, 3s-10s}, B/s en {13, >=45} usa bandas más
  finas {0-s, s-2s, 2s-3s, 3s-4s, 4s-5s, 5s-10s, >10s}. Se exponen dos
  funciones separadas (`cf_caso_c_banda_baja` / `cf_caso_c_banda_alta`)
  y se levanta `ValueError` explícito para el tramo 10<B/s<13 en vez
  de inventar una interpolación entre tablas con bandas distintas.
  Las celdas sombreadas de la tabla (banda que no existe para ese B/s,
  p. ej. '2s-3s' con B/s=2) también levantan `ValueError`, no se
  asume 0 ni se extrapola.
- 4 reducciones/correcciones opcionales de la Fig. 4.4-1, expuestas
  como funciones independientes y NO aplicadas automáticamente dentro
  de `cf_caso_ab`/`cf_caso_c_*` (mismo criterio que
  `factor_reduccion_area` del Bloque 1e — queda a cargo del ensamblado
  decidir cuándo corresponde cada una): `factor_reduccion_porosidad`
  (Nota 1, carteles con aberturas <30%), `factor_reduccion_esquina_
  retorno` (marca `*`, tabla Lr/s), `factor_reduccion_caras_cerradas`
  (Nota 2, carteles de 2 caras todo cerrado), `excentricidad_caso_b_
  dos_caras_cerradas` (excentricidad alternativa, misma condición) y
  `factor_reduccion_caso_c_s_h_mayor_08` (Nota 3).
- **Art. 4.4.2 (carteles llenos adosados a pared) no tiene código
  nuevo**: el propio reglamento remite 100% a las paredes del Cap. 5
  con GCpi=0 — se documentó el dispatch a
  `edificio_cr.coeficientes_presion_cr.gcp_pared` en el docstring de
  `ensamblado_cartel.py`, sin duplicar esa lógica.
- Fuera de alcance de este bloque (como el resto del proyecto): la
  derivación geométrica automática de las franjas del Caso C (cuántas
  franjas de ancho `s` caben en `B`, dónde cae el "Resto") — cada
  función de `Cf` recibe la banda/región ya identificada por quien
  arme el cálculo, no deriva la geometría del cartel.

**Total del proyecto: 428 tests, todos pasando** (`python -m pytest viento102/ -v`).

### Bloque OE-1: Otras Estructuras, SPRFV — Art. 4.5.1 (Cap. 4) — terminado

Fuente: Cap. 4, Art. 4.5.1 "Estructuras y equipamientos ubicados sobre
techos de edificios", Ecs. (4.5-2) Fh y (4.5-3) Fv (pág. Cap.4-104/105
del PDF). Paquete nuevo `viento102/otras_estructuras/` (primer artículo
de "otras estructuras" del Art. 4.5 — resto de 4.5.2 a 4.5.5 pendiente).
Tests en `test_bloque_oe1.py` (12).

- A diferencia de casi todo el Cap. 4/5, este artículo **no trae tabla
  ni figura propia**: son dos expresiones cerradas con reducción
  lineal de (GCr) — 1,9→1,0 (lateral, Fh) y 1,5→1,0 (vertical, Fv) — a
  medida que el área del equipamiento (Af/Ar) crece de `0,1·B·h`
  (o `0,1·B·L`) hasta el área total del edificio (`B·h` o `B·L`).
- **Resuelve la dependencia pendiente marcada en
  `edificio_cr/parte4_accesorios.py`** (Art. 5.8 de C&R: las funciones
  `calcular_presion_pared_equipo_sobre_techo` /
  `calcular_presion_cubierta_equipo_sobre_techo` reciben Ff/Fv como
  parámetro porque este Art. 4.5.1 no estaba implementado). Se
  actualizaron los docstrings de esas dos funciones para apuntar a
  `otras_estructuras.equipos_techo.calcular_fuerza_lateral` /
  `calcular_fuerza_vertical` en vez de marcarlo como "fuera de
  alcance".
- Fuera de este bloque: el punto de aplicación de Fh (altura sobre el
  techo >= centroide de Af, mencionado en el artículo) no se deriva
  automáticamente — es responsabilidad de quien ensambla el cálculo,
  mismo criterio que el resto del proyecto para geometría derivada.

### Bloque OE-2: Parapetos/voladizos SPRFV (Arts. 2.4.4/2.4.5) + carga mínima de otras estructuras (Art. 4.8) — terminado

Fuente: Cap. 2, Arts. 2.4.4 "Voladizos de cubierta" y 2.4.5
"Parapetos" (pág. Cap.2-92); Cap. 4, Arts. 4.6/4.7 (remiten
literalmente a esos dos artículos de Cap. 2, sin coeficientes propios)
y Art. 4.8 "Cargas de viento de diseño mínimas" (pág. Cap.4-120).
Tests en `test_bloque_oe2.py` (10).

- **Hallazgo relevante**: los Bloques 1e/1f (Edificio SPRFV, dados por
  "✅ Confirmado") en realidad NO cubrían Arts. 2.4.4/2.4.5 -- el
  núcleo de Cap. 2 solo tenía paredes y cubierta de la Fig. 2.4-1. Se
  completó ese hueco acá: `edificio_sprfv/parapetos_voladizos.py`
  (nuevo módulo, mismo paquete que Bloques 1e/1f, no un paquete
  aparte, porque son artículos de Cap. 2 -- Edificio SPRFV -- no de
  Cap. 4).
- Art. 2.4.5 (parapetos SPRFV): `pp = qp*(GCpn)` (Ec. 2.4-4), **sin
  factor G explícito** -- (GCpn) ya es un coeficiente combinado que
  incluye el efecto de ráfaga (igual que (GCp)/(GCpi) en el resto del
  reglamento). Dos constantes fijas, sin tabla: `GCPN_PARAPETO_
  BARLOVENTO=1,5`, `GCPN_PARAPETO_SOTAVENTO=-1,0`.
- Art. 2.4.4 (voladizos SPRFV): Cp inferior fijo `+0,8`, combinado con
  el Cp superior de la Fig. 2.4-1 (ya implementada, Bloque 1e).
  **FLAG de modelado**: el artículo no da fórmula explícita de
  combinación (a diferencia de su análogo de C&R, Art. 5.7, que sí
  tiene un ejemplo numérico resuelto). Se adoptó por analogía directa
  la misma convención de RESTA verificada en
  `edificio_cr.parte4_accesorios.calcular_gcp_voladizo` (succión
  arriba + presión positiva abajo, mismo sentido de sustentación) —
  documentado explícitamente como extrapolación, no como valor
  confirmado por un ejemplo propio de este artículo.
- Art. 4.6/4.7 (Cap. 4, "otras estructuras" — Cartel, chimeneas, etc.):
  **no tienen código propio**, remiten 100% a los dos artículos de
  arriba — documentado como dispatch en el docstring del módulo, sin
  duplicar lógica (mismo criterio que Art. 4.4.2).
- Art. 4.8 (carga mínima de otras estructuras): `otras_estructuras/
  carga_minima_oe.py`, un único umbral (0,8 kN/m2 * Af, sin distinción
  pared/cubierta ni abierto/cerrado, a diferencia del Art. 2.1.5 de
  Edificio) — mismo patrón de advertencia (no recorta resultados) que
  `edificio_sprfv.carga_minima`.

Con esto, el Cap. 4 completo queda: Art. 4.4 ✅, 4.5.1 ✅, 4.6/4.7 ✅
(dispatch), 4.8 ✅. Pendiente del Cap. 4: Art. 4.5.2 (silos/tanques),
4.5.3-4.5.5 (paneles solares) y las Figs. 4.5-1/4.5-2/4.5-3
(chimeneas/tanques, carteles abiertos/entramados, torres reticuladas
— formas de "otras estructuras" fuera de Cartel y equipos de techo).

**Total del proyecto: 449 tests, todos pasando** (`python -m pytest viento102/ -v`).

### Bloque CA-2: SPRFV de Cubierta Aislada — Art. 2.4.3 (Cap. 2) — terminado

Fuente: Cap. 2, Art. 2.4.3 "Edificios abiertos o cubiertas aisladas, de
vertiente única o a dos aguas con diedro positivo o negativo", Ec.
(2.4-3): p = qh·G·CN. Figuras 2.4-4 (vertiente única), 2.4-5 (dos
aguas), 2.4-6 (dos aguas diedro negativo) y 2.4-7 (viento paralelo a
la generatriz/cumbrera, común a las 3 formas) — verificadas
renderizando págs. Cap.2-90 a 93 del PDF (250 dpi): las 4 traen tabla
explícita completa. Nuevo módulo
`cubierta_aislada/coeficientes_presion_sprfv_ca.py` (mismo paquete que
el C&R de cubierta aislada, Bloque CA-1 — completa esa tipología).
Tests en `test_bloque_ca2.py` (17).

- Con esto, la tipología **"Cubierta Aislada" del roadmap general
  queda completa** (SPRFV + C&R), salvo Art. 2.4.3.1 (ver abajo).
- 4 figuras en vez de las 3 del C&R análogo (Bloque CA-1, Art. 5.5):
  el SPRFV necesita además el caso de viento PARALELO a la cumbrera
  (Fig. 2.4-7), y las figuras de viento normal dan CN separado para
  las mitades de barlovento/sotavento de la cubierta (CNW/CNL) en vez
  de por zona 1/2/3.
- **Regla de interpolación en θ distinta del Bloque CA-1**: acá la
  Nota 3 de las Figs. 2.4-4/5/6 es "interpolación lineal entre 7,5° y
  45°; para θ<7,5° usar los coeficientes de 0°" — un plateau
  (constante) por debajo de 7,5°, NO una interpolación 0°→7,5° como
  en el Art. 5.5. Implementado en `_interpolar_theta` con ese
  comportamiento explícito, distinto del helper de CA-1.
- Las Figs. 2.4-5 y 2.4-6 no tienen fila propia de 0° (empiezan en
  7,5°): su Nota 3 remite, para θ<7,5°, a la fila de 0° de la Fig.
  2.4-4 (vertiente única) — se verificó que esa fila es **idéntica
  para γ=0° y γ=180°** (el plano horizontal es simétrico), así que la
  delegación no tiene ambigüedad de qué columna de γ usar.
- Fig. 2.4-7 (viento paralelo): un único CN por franja de distancia
  (x<=h, h<x<=2h, x>2h) desde el borde de barlovento, sin distinguir
  CNW/CNL ni forma de cubierta — banda seleccionada, no interpolada
  (mismo criterio que el área efectiva del Bloque CA-1).
- Fuera de este bloque, documentado explícitamente en el módulo: Art.
  2.4.3.1 (carga horizontal adicional de cenefas/parapetos para
  θ<=5°, que reusaría `edificio_sprfv.parapetos_voladizos` ya
  implementado con qp=qh) y la fuerza de fricción de la Tabla 2.4-1
  (no implementada en ningún bloque del proyecto todavía — también
  la necesitaría el Art. 2.4.2 de edificios cerrados largos, fuera de
  alcance de este bloque puntual).

**Total del proyecto: 465 tests, todos pasando** (`python -m pytest viento102/ -v`).

### Bloque ST-1: Silos y Tanques, SPRFV + C&R — Arts. 4.5.2 y 5.10 — terminado

Fuente: Cap. 4, Art. 4.5.2 (SPRFV, págs. Cap.4-106 a 108) y Cap. 5,
Parte 5, Art. 5.10 (C&R, págs. Cap.5-159 a 162). Nuevo paquete
`viento102/silos_tanques/` (`sprfv_silos.py`, `cr_silos.py`). Tests en
`test_bloque_st1.py` (28).

**Cubre el caso AISLADO completo** (espaciamiento entre unidades >2D):
- SPRFV: `CF_PARED_AISLADO=0,63` (Ec. 4.5-1, Art. 4.5.2.1); techo
  (`CP_TECHO_AISLADO` Zona1/2, Art. 4.5.2.2, Ec. 4.5-4 sin G explícito
  pese a listarse como variable); fondo (`cp_fondo_aislado`,
  interpolación lineal C/h para C<=h/3, Art. 4.5.2.3).
- C&R: presión interna Ec. (5.10-5) para abiertos arriba; fondo
  (Zona 3 = 1,2/-0,9, Zonas 1-2 = 0,8/0,6, Art. 5.10.5); fuerza total
  de empuje Ec. (5.10-7) = 0,63·qh·D·H (Art. 5.10.7); ensamblado Ec.
  (5.10-1).

**También cubre AGRUPADO del SPRFV** (Art. 4.5.2.4, Fig. 4.5-6 —
tabla explícita, no gráfico): `cf_pared_agrupado` (Cf por H/D) y
`cp_techo_agrupado` (Cp por banda de theta y zona).

**Hallazgo importante — FLAG documentado en `cr_silos.py`**: el Art.
5.10.2 da una fórmula cerrada para el Cp(alpha) de paredes (Ecs.
5.10-2/3/4) que en teoría reproduce la Fig. 5.10-1. Se verificó
numéricamente y **NO coinciden** (p. ej. alpha=0°: fórmula da 0,85,
tabla da 0,7 en todas las columnas de H/D; alpha=90°, H/D=1: fórmula
-1,4, tabla -1,2 — diferencias de hasta 0,2, no explicables por
redondeo). Se implementaron **ambas** (`cp_pared_aislada_formula` y
`cp_pared_aislada`), y se adoptó la TABLA como fuente principal
recomendada (`cp_pared_aislada`, con interpolación bilineal en alpha y
H/D, más simetría alpha<->360-alpha) por ser la figura de uso directo
del reglamento; la fórmula queda disponible por trazabilidad. No se
pudo determinar cuál de las dos fuentes tiene el error en esta edición
del PDF — recomendado revisar contra otra edición o AS/NZS 1170.2:2011
antes de usar en un proyecto real.

**Continuación (misma sesión que cerró el bloque): C&R de cubiertas
aisladas (Art. 5.10.4, Fig. 5.10-2) y C&R agrupado completo (Art.
5.10.6, Figs. 5.10-3 cubiertas / 5.10-4 paredes)** — las 3 figuras
pendientes eran gráficos log-x sin tabla de valores (mismo tipo que la
Fig. 5.3-6 o la Fig. 5.4-1 de otros bloques). Se renderizaron a 600
dpi (Cap.5-194 a 198 del PDF) y se leyeron por pixel-conteo con
regresión lineal sobre las líneas de grilla (residuo <0,02 en los 3
casos) en vez de por inspección visual, a diferencia del método usado
en Fig. 5.3-6 (ahí se necesitó regresión por espaciado de grilla
porque los quiebres no caían sobre grilla; acá los 3 gráficos tienen
un único tramo log-lineal de 10 a 100 m2, sin quiebre intermedio, así
que alcanzó con medir 2 columnas por curva). Nuevas funciones en
`silos_tanques/cr_silos.py`: `gcp_cubierta_aislada` (Fig. 5.10-2,
zonas 1/2/3/4 + positivo por Línea A/B según theta),
`gcp_cubierta_agrupada` (Fig. 5.10-3, zonas 1/2/3a/3b/4 — 3b y 4
comparten la misma curva impresa), `gcp_pared_agrupada` (Fig. 5.10-4,
zonas 5a/5b/8/9, un solo signo por zona a diferencia de las cubiertas)
y `zonas_pared_agrupada` (Caso A: 5 zonas con hueco 0<S<0,25D; Caso B:
solo 5a/5b, silos intermedios con S<=0). `dimension_b_zona1_techo_aislado`
reutiliza `sprfv_silos.dimension_b_zona1_techo` (misma tabla H/D->b en
ambas figuras, Fig. 4.5-5 y Fig. 5.10-2). Nuevo módulo
`silos_tanques/espaciamiento.py` con
`interpolar_espaciamiento_intermedio` (interpolación lineal genérica
en el espaciamiento de centro a centro, 1,25D<s<2D, aplicable tanto a
Cf de SPRFV como a (GCp) de C&R — cierra el punto pendiente de
espaciamiento intermedio para todo el Art. 5.10 y el Art. 4.5.2).
Tests agregados a `test_bloque_st1.py` (15 nuevos).

Con esto, el **Bloque ST-1 queda funcionalmente completo**: SPRFV
(aislado + agrupado + intermedio) y C&R (aislado + agrupado +
intermedio, paredes/techos/fondos) de silos, tanques y recipientes
cilíndricos verticales con h<=40 m. Fuera de alcance (no pedido):
derivación automática de geometría en planta de un grupo real de
silos (más de 2 unidades, posiciones no alineadas).

**Total del proyecto: 508 tests, todos pasando** (`python -m pytest viento102/ -v`).

### Bloque PS-1: Paneles solares de bajo perfil sobre techos — Art. 4.5.3 (Cap. 4) + Art. 5.11 (Cap. 5) — terminado

Fuente: Cap. 4, Art. 4.5.3, Ecs. (4.5-5)/(4.5-6), Fig. 4.5-7 (págs.
Cap.4-108 a 111 y Cap.4-129/130 del PDF); Cap. 5, Art. 5.11 (dispatch
puro al Art. 4.5.3, sin coeficientes propios — igual patrón que el
Art. 4.4.2 del Bloque Cartel-1). Nuevo paquete
`viento102/paneles_solares/` (`techo_bajo_perfil.py`), primer bloque
de la tipología "Paneles solares" del roadmap. Tests en
`test_bloque_ps1.py` (23).

- Fig. 4.5-7 trae 2 gráficos log-x de (GCrn)nom (banda de inclinación
  omega: 0°-5° "baja" y 15°-35° "alta", interpolación lineal entre
  ambas para 5°<omega<15°, Nota 2), cada uno con 3 curvas (zonas
  1/2/3 del techo). A diferencia de las figuras log-x de otros
  bloques (Figs. 5.10-2/3/4 del Bloque ST-1), acá NO hizo falta
  pixel-conteo: el reglamento IMPRIME como texto los valores exactos
  en los 2 quiebres de cada curva (recuadros punteados junto a cada
  curva, ej. "0,50/0,45/0,35" en An=500 y "0,15/0,10" en An=5000); se
  verificó con zoom que el quiebre cae exacto sobre la grilla vertical
  de An=500 en las 6 curvas, y que el punto inicial (An<=1) cae exacto
  sobre una línea de grilla horizontal en los 6 casos. Se reutilizó
  `edificio_cr.coeficientes_presion_cr.gcp_multitramo_log` para la
  interpolación log-lineal de 3 puntos por curva (mismo patrón que
  Silos, Bloque ST-1).
- `gcrn_nom` devuelve una MAGNITUD (no un par positivo/negativo como
  las figuras de C&R de edificios): la Nota 1 de la Fig. 4.5-7 dice
  que el mismo valor se aplica hacia (+) y alejándose (-) del panel.
- `calcular_gcrn` (Ec. 4.5-6) SÍ devuelve `CasosCpCR` (positivo/
  negativo) porque, aunque (GCrn)nom es simétrico, el factor de borde
  del conjunto gamma_E rompe la simetría: vale 1,5 solo para
  levantamiento en paneles expuestos (`panel_expuesto`, condición
  d0/d1/d2 del artículo) y 1,0 en cualquier otro caso (carga hacia
  abajo, o paneles no expuestos) — documentado explícitamente para no
  asumir +/- del mismo número.
- `factor_longitud_cuerda` (gamma_c): implementada tal cual la
  fórmula impresa (máx(0,6+0,06Lp; 0,8)), con un FLAG documentado: en
  todo el campo de aplicación del artículo (Lp<=2,10 m) el resultado
  es siempre 0,8, porque 0,6+0,06*2,10=0,726 nunca supera 0,8. No se
  "corrigió" a mín() por suponer una errata — se transcribió literal.
- `area_viento_normalizada` (Nota 3): Lb=mín(0,4*sqrt(h*WL), h, WS)
  con piso de 4,5 m antes de usarse en el denominador.
- Fuera de este bloque (documentado en `paneles_solares/__init__.py`
  y en el roadmap): Art. 4.5.4 (Fig. 4.5-8, paneles paralelos al
  techo, factor de ecualización "a") y Art. 4.5.5 (Figs. 4.5-9/4.5-10,
  paneles montados en el terreno — geometría de zonas por filas y
  coeficientes de presión/momento estáticos).

**Total del proyecto: 531 tests, todos pasando** (`python -m pytest viento102/ -v`).

### Bloque PS-2: cierre de "Paneles solares" — Art. 4.5.4 (Cap. 4) + Art. 4.5.5 (Cap. 4, sin parte dinámica) + Art. 5.12 (Cap. 5) — terminado

Continuación del Bloque PS-1 en la misma sesión. Nuevos módulos
`viento102/paneles_solares/techo_paralelo.py` (Art. 4.5.4),
`viento102/paneles_solares/terreno_inclinacion_fija.py` (Art. 4.5.5) y
paquete nuevo `viento102/solados_cubierta/solados.py` (Art. 5.12, no
es parte de "Paneles solares" pero se resolvió de paso por ser trivial
y estar en el mismo tramo del roadmap). Tests en `test_bloque_ps2.py`
(30).

- **Art. 4.5.4** (paneles paralelos al techo, Fig. 4.5-8): a
  diferencia del Art. 4.5.3, NO trae coeficientes de presión propios
  -- (GCp) se toma directamente de las figuras de C&R del Cap. 5 ya
  implementadas (no se duplicó esa lógica). Solo aporta el factor de
  ecualización `gamma_a` (Fig. 4.5-8, gráfico log-x de un solo
  quiebre, leído directo sin pixel-conteo: plateau 0,8 hasta A=1 m2,
  log-lineal a 0,4 en A=10 m2, plateau después) y el factor de borde
  `E` (misma definición que el Art. 4.5.3 pero con umbral fijo de
  1,25 m en vez de máx(4h2;1,25m), y aplicado directamente sobre el
  signo de (GCp) en vez de sobre un booleano de "carga hacia abajo").
- **Art. 4.5.5** (paneles montados en el terreno, Figs. 4.5-9/4.5-10):
  se leyeron los 4 gráficos de la Fig. 4.5-10 ((GCgn)/(GCgm)
  estáticos, x2 bandas de inclinación 0°-5°/15°-60°, x2 zonas) sin
  pixel-conteo -- los 2 puntos de cada curva (plateau hasta A=1 m2,
  log-lineal hasta A=1000 m2) están impresos como texto o caen exactos
  sobre grilla, verificado con zoom. Se implementó `es_aplicable`
  (las 9 condiciones geométricas verificables del Art. 4.5.5.1, sin
  las 2 que dependen de la instalación real: cuerda uniforme entre
  filas y área bloqueada por soportes), `dimension_dp` (Fig. 4.5-9,
  notación), `requiere_zona_2_en_todo_el_conjunto` (Lc/S en
  [0,20;0,25) o Kzt>1) y `calcular_frecuencia_reducida` (Ec. 4.5-12).
  **FLAG importante**: `calcular_fuerza_diseno`/`calcular_momento_diseno`
  (Ecs. 4.5-8/4.5-9) implementan Fn/Mc usando SOLO el término estático
  de las Ecs. (4.5-10)/(4.5-11) -- la Fig. 4.5-11 (coeficientes
  DINÁMICOS, dependientes de la frecuencia natural real del sistema y
  del amortiguamiento estructural) queda explícitamente fuera de
  alcance, documentado en el docstring del módulo y en
  `paneles_solares/__init__.py` como una subestimación conocida, no
  como el cálculo completo del artículo.
- **Art. 5.12** (solados no adheridos de cubierta): artículo trivial,
  una sola ecuación (p=qh*CLnet) que remite 100% a coeficientes ya
  implementados (Fig. 5.3-2A / Fig. 5.4-1 de C&R, según altura del
  edificio) o a ensayos/literatura (fuera de alcance) -- mismo patrón
  de dispatch puro que el Art. 4.4.2 y el Art. 5.11.

Con esto, la tipología **"Paneles solares" del roadmap general queda
completa salvo la parte dinámica del Art. 4.5.5** (Fig. 4.5-11), y el
**Art. 5.12 (solados) también queda cerrado**, adelantando ese punto
del roadmap.

**Total del proyecto: 561 tests, todos pasando** (`python -m pytest viento102/ -v`).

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
- Fig. 2.4-2 (cúpulas) y Fig. 2.4-3 (cubiertas abovedadas/arcos).
- Derivación automática de categoría de exposición desde distancias de fetch /
  rugosidad de terreno (Art. 1.7.3) — la exposición es input directo del
  usuario.
- Mapa de velocidad básica digitalizado — V es input directo del usuario (no hay
  anexo de localidades en el reglamento, se verificó que no existe).
- Regiones especiales de viento (Art. 1.5.2) y estimación de V desde datos
  climáticos regionales (Art. 1.5.3).
- Componentes y Revestimientos (C&R) del Edificio.
- Cartel, Cubierta Aislada (tipologías completas, aparte).
- GUI, escena 3D, motor de reportes.

## 9. Plan de lo que falta (verificado contra el índice completo del PDF)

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
