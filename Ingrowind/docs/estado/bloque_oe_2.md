[← Índice](../../ESTADO_PROYECTO.md) · Estado del proyecto Ingrowind, sección 5

# Bloque OE-2: Parapetos/voladizos SPRFV (Arts. 2.4.4/2.4.5) + carga mínima de otras estructuras (Art. 4.8) — terminado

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
