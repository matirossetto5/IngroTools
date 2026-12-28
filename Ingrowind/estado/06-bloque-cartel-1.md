# Bloque Cartel-1: Cartel, SPRFV — Art. 4.4 (Cap. 4) — terminado

> Parte de [`ESTADO_PROYECTO.md`](../ESTADO_PROYECTO.md) (sección 5).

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
  (Nota 1, carteles con aberturas <30%), `factor_esquina_de_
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

## Interfaz y runner (2026-10-08)

- Runner sin UI: `gui/ejecutar_cartel.py` (`calcular_resultados_cartel`, `generar_reporte_cartel`),
  tests en `gui/test_ejecutar_cartel.py` (14). Calcula F = qh·G·Cf·As para los Casos A/B (con
  excentricidad 0,2·B o la alternativa de dos caras cerradas), las franjas del Caso C (B/s ≥ 2;
  deriva el ancho de cada franja desde B y s) y aplica las Notas 1 (porosidad, opcional), 2 (dos
  caras cerradas, opcional) y 3 (obligatoria si 0,8 < s/h ≤ 1). Exige s ≤ h.
- Pestaña «Cartel» en `ui/pages/cartel_page.py`: fuerza, excentricidad, franjas del Caso C, esquema
  (elevación + planta de franjas) y reporte de texto.
- **Supuesto a confirmar con el reglamento**: h = altura del borde superior del cartel sobre el
  terreno (consistente con s/h ≤ 1); el docstring del núcleo solo dice «altura h del cartel».
- Desde el 2026-12-28: esquina de retorno Lr (celdas «*» del Caso C, opcional), resultante a 0,05·h sobre el centro cuando
  s/h = 1 (Nota 2) y momentos de vuelco y torsor.
- Sin cubrir: 10 < B/s < 13 en el Caso C (la figura no lo define) y
  carteles adosados a pared (Art. 4.4.2, se resuelven con las paredes de C&R con GCpi = 0).
