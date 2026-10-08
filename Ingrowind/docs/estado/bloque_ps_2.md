[← Índice](../../ESTADO_PROYECTO.md) · Estado del proyecto Ingrowind, sección 5

# Bloque PS-2: cierre de "Paneles solares" — Art. 4.5.4 (Cap. 4) + Art. 4.5.5 (Cap. 4, sin parte dinámica) + Art. 5.12 (Cap. 5) — terminado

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
