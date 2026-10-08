# Bloque 2: Componentes y Revestimientos (C&R) de Edificio — en curso

> Parte de [`ESTADO_PROYECTO.md`](../ESTADO_PROYECTO.md) (sección 5).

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

## Interfaz y runner (2026-10-08)

- Runner sin UI: `gui/ejecutar_edificio_cr.py` (`calcular_resultados_cr`, `generar_reporte_cr`, `zonas_y_gcp_cubierta`), tests en
  `gui/test_ejecutar_edificio_cr.py` (34). **Parte 1 (h ≤ 20 m)**: paredes (Fig. 5.3-1) y todas las formas de cubierta con
  núcleo: plana / 2 aguas / 4 aguas (5.3-2A a G), escalonada (5.3-3), 2 aguas múltiple (5.3-4), vertiente única (5.3-5A/B),
  diente de sierra (5.3-6, módulo A o B/C/D), cúpula (5.3-7, q a hD+f) y abovedada (5.3-8, r = flecha/luz); más la superficie
  inferior de edificios elevados (5.3-1A: zonas 1'/1/2/3 con h = hB y zona 4+, aB). Ec. 5.3-1 con el piso del Art. 5.2.2.
  **Parte 2 (h > 20 m, Art. 5.4)**: Fig. 5.4-1 para θ ≤ 7° (con la regla del parapeto de ≥ 1 m) y las figuras de 5.3-2 para
  2 y 4 aguas con θ > 7°; Ec. 5.4-1 con q = qz (GCp positivo en pared a barlovento, a la altura z indicada) o qh, y qi = qh o
  qz de la abertura más alta para GCpi positivo (parcialmente cerrado/abierto; sin abertura se usa qh y se avisa).
- Pestaña «Edificio — C&R» (`ui/pages/edificio_cr_page.py`): selector de forma, grupos de datos que aparecen según la forma y la
  altura, presiones por zona, sensibilidad al área, reporte.
- **Hallazgo en el núcleo (no tocado)**: `parte2_h_mayor_20m.calcular_presion_h_mayor_20` empareja GCp(+) con GCpi(+) y GCp(−)
  con GCpi(−), que son las combinaciones que ALIVIAN (por ejemplo, edificio cerrado: p(−) = q·GCp(−) + 0,18·qh). La envolvente
  es GCp(+) con GCpi(−) y GCp(−) con GCpi(+), como en la Parte 1. El runner usa la envolvente y no esa función; su test
  (`test_bloque_2b.py`) fija el emparejamiento actual. Pendiente de decidir si se corrige el núcleo.
- Sin cubrir: formas distintas de 2 y 4 aguas con h > 20 m (el Art. 5.4.2 remite a las figuras de la Parte 1), la presión mínima
  del Art. 5.2.2 en la Parte 2 (el núcleo no la define allí), y el dibujo de zonas sobre la planta.
