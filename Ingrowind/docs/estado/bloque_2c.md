[← Índice](../../ESTADO_PROYECTO.md) · Estado del proyecto Ingrowind, sección 5

# Bloque 2c: Parte 4 del Cap. 5 (accesorios sobre techo) — parcial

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
