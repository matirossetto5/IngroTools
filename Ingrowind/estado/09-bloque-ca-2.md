# Bloque CA-2: SPRFV de Cubierta Aislada — Art. 2.4.3 (Cap. 2) — terminado

> Parte de [`ESTADO_PROYECTO.md`](../ESTADO_PROYECTO.md) (sección 5).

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

## Interfaz y runner (2026-10-08)

- Runner sin UI: `gui/ejecutar_cubierta_aislada.py` (`calcular_resultados_ca`, `generar_reporte_ca`),
  tests en `gui/test_ejecutar_cubierta_aislada.py` (29). Para vertiente única, dos aguas y dos aguas
  con diedro negativo: SPRFV con viento normal (CNW/CNL, casos A y B, γ = 0°/180° en vertiente
  única), SPRFV con viento paralelo (Fig. 2.4-7, franjas en metros de h) y C&R por zona 1/2/3 con
  la banda de área seleccionada más las tres bandas. Exige 0,25 ≤ h/L ≤ 1 y θ ≤ 45° (Art. 5.5.1).
- Pestaña «Cubierta aislada» en `ui/pages/cubierta_aislada_page.py`: tablas por tipo de cálculo y reporte.
- **Supuestos a confirmar con el reglamento**: «bloqueo» = flujo obstruido bajo la cubierta (el núcleo
  no define el término); L = dimensión horizontal en la dirección del viento (para h/L); la presión
  mínima del Art. 5.2.2 no se aplica a C&R de cubierta aislada (el núcleo tampoco).
- Sin cubrir: Art. 2.4.3.1 (cenefas/parapetos, θ ≤ 5°) y fuerza de fricción (Tabla 2.4-1); dibujo de zonas.
