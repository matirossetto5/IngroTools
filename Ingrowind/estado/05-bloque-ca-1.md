# Bloque CA-1: Cubierta Aislada, C&R — Art. 5.5 (Cap. 5, Parte 3) — terminado

> Parte de [`ESTADO_PROYECTO.md`](../ESTADO_PROYECTO.md) (sección 5).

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

> Interfaz y runner: ver `09-bloque-ca-2.md` (cubierta aislada, SPRFV y C&R juntos).
