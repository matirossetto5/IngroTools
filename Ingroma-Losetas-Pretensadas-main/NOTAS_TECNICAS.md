# Notas técnicas del cálculo (Losetas Pretensadas)

Qué hace `utils/calculations.ts`, los supuestos que adopta y los puntos que **necesitan revisión de un ingeniero** antes de
confiar en los resultados para un proyecto. No se cambió ningún valor: esto es lo que se encontró al escribir los tests
(`utils/calculations.test.ts`, 44 casos con valores calculados a mano).

## Qué verifica

| Verificación | Cómo |
|---|---|
| Flexión | Mu = wu·L²/8 con wu = 1,2·(pp + capa + muerta) + 1,6·viva, contra Mn de la loseta (con la capa, si hay). |
| Corte vertical | Diagrama de media luz (41 puntos): φVn = 0,75·mín(Vcw; Vci) con Vcw = (0,29√f'c + 0,3·fpc)·bw·dp y Vci = 0,05√f'c·bw·dp + Vd + Vi·Mcre/Mmax (mínimo 0,14√f'c·bw·dp); se compara en h/2 del apoyo. |
| Corte horizontal | φ·ν·bv·d con ν = 0,55 MPa (superficie rugosa) o 0,20 MPa (lisa), φ = 0,75. |
| Etapa constructiva | Momento de obra (1,2·pp + 1,6·capa + 1,6·100 kg/m²) contra la capacidad de la loseta sola: avisa si hacen falta puntales. |
| Flecha activa | Viva + λ·(sostenida − contraflecha), λ = 2, contra L/480. |
| Malla de retracción | 0,0018·b·t, con sugerencia de malla Q131 a Q524. |

Luz de cálculo: SHAP usa luz libre + 0,10 m; VIBROCOM usa la luz libre.

## Puntos a revisar

1. **No se reduce la resistencia a flexión (φ = 1,0).** El código lo documenta como pedido del usuario. El CIRSOC 201 usa
   φ < 1 en flexión (0,9 para secciones controladas por tracción), así que el resultado de flexión es **menos conservador**
   que el reglamento. Decidir si se mantiene.
2. **Las propiedades de la sección no son datos del fabricante, son estimaciones** (`constants.ts`, `enhanceEntry`): factor de
   vacíos 0,65 sobre 100 cm de ancho (área e inercia), ancho de almas bw = 22 cm, excentricidad = h/2 − 3 cm y fuerza de
   pretensado efectiva Pe = 15 000 + 6 000·serie + 500·h [kg]. Sobre ellas se apoyan el corte vertical, la contraflecha y las
   flechas. **Reemplazar por los valores de las fichas técnicas SHAP y VIBROCOM** antes de usar esos resultados.
3. **Mn de la loseta = 1,6·Madm.** El momento nominal se estima a partir del momento admisible del catálogo con un factor fijo,
   no desde el área y la tensión de las armaduras. Con capa, el brazo interno se corrige con un bloque de compresión
   aproximado. Es una simplificación a validar.
4. **f'c de la loseta = 30 MPa** fijo (el de la capa es una entrada). Confirmar con los fabricantes.
5. **Carga de obra**: solo 100 kg/m² de personal, sin otras cargas de montaje.
6. **El diagrama de corte en el apoyo no tiene sentido físico para Vci**: donde el momento es casi cero el código usa un valor
   de reemplazo de 10 MN. No afecta el resultado (gobierna Vcw) pero explica el valor enorme que aparece en el primer punto del
   diagrama de Vci.
7. **Datos del catálogo**: los momentos admisibles son los transcriptos de los catálogos; los tests solo comprueban que crecen
   con la serie dentro de cada tipo. No hay verificación contra los catálogos originales.

## Cómo está cubierto

- `npm test`: 44 casos de `calculateSlab` (cargas y combinación, esfuerzos con la luz de cálculo de cada fabricante,
  capacidad con y sin capa, sección transformada, flechas, corte vertical y horizontal, etapa constructiva, malla, diagramas,
  monotonía y que ningún catálogo produzca valores no finitos). Se comprobó con mutaciones (cambiar 1,6 por 1,5 en la carga
  viva, φ de corte, inercia de la viva) que los tests fallan cuando el cálculo se rompe.
- No se verificó el cálculo contra un ejemplo resuelto de un fabricante ni contra el reglamento: los valores esperados salen de
  las mismas fórmulas aplicadas a mano.
