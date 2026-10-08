[← Índice](../../ESTADO_PROYECTO.md) · Estado del proyecto Ingrowind, sección 5

# Bloque 2b: Parte 2 del Cap. 5 (edificios h > 20 m) — terminado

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
