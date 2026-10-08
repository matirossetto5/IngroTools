[← Índice](../../ESTADO_PROYECTO.md) · Estado del proyecto Ingrowind, sección 5

# Bloque 2c (cont.): Art. 5.9, aleros adosados a paredes — terminado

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
