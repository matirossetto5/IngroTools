# Notas técnicas de Entrepisos

Criterios de cálculo vigentes, de dónde sale cada dato y qué falta confirmar. **Leer «Lo que hay que confirmar» antes de usar
los resultados en un proyecto.** Los tests fijan estos criterios con valores hechos a mano.

Normas: CIRSOC 101-2025 y CIRSOC 201-25, en la versión oficial de la Resolución 11/2026 (argentina.gob.ar). Los artículos
citados se contrastaron con ese texto.

## Lo que hay que confirmar

| Dato o criterio | Qué se usa hoy | Con quién |
|---|---|---|
| Cordones, pretensado efectivo, inercia y ancho de almas de cada serie SHAP | Estimados a partir del peso y del Madm (ver abajo) | SHAP |
| f'c de la loseta | 30 MPa | SHAP |
| Resistencia nominal de la loseta | Mn = 1,6·Madm | SHAP |
| Corte horizontal losa-capa con superficie lisa | 0,20 MPa. El 16.4.4.2 solo da resistencia sin conectores con superficie intencionalmente rugosa | SHAP |
| Voladizo de LH10 y LH12 serie 3 | La ficha no lo da: no verifica | SHAP |
| Tabla N° 2 de Alcor, calibre 20, luces de 2,00 a 2,40 m | Como figura en el manual. El valor de 2,20 m queda ≈ 12 % arriba de la curva de los vecinos: puede ser una errata | Alcor |
| P0 de pasarelas en la guía AISC DG11 | 0,29 kN, el de caminata en interiores | Guía DG11 |

El corte vertical, las flechas y el servicio con capa de SHAP 60/120 dependen de los datos estimados: la pantalla y la memoria los
marcan. Sirven para predimensionar.

## Cargas y combinaciones

CIRSOC 101-2025, 2.3.2, con cargas permanentes y sobrecarga de uso: la mayor entre 1,4·D y 1,2·D + 1,6·L
(`utils/combinaciones.ts`, la misma para losas, steel deck y voladizos). Peso del hormigón: 2400 kg/m³.

## Losas huecas SHAP (`utils/calculations.ts`)

Todo por metro de ancho. Luz de cálculo L = luz libre + 0,10 m, la que reproduce la tabla de luces de la ficha.

### Datos de la ficha y propiedades estimadas (`constants.ts`)

Peso, Madm, mortero en juntas, Madm con capa y largos estándar de SHAP 30 están transcriptos de la «Ficha técnica SHAP 30/60/120
LHP rev. 0.7» y tienen test (`utils/catalogo_fabricantes.test.ts`, que además reproduce su tabla de luces). La ficha no trae lo
demás:

- **Área**: peso / 2400.
- **Inercia**: rectángulo macizo menos los vacíos, tomados como alvéolos de 0,75·h de alto centrados en la altura.
- **Fuerza de los cordones en rotura, T**: la que da por equilibrio T·(d − a/2) = 1,6·Madm, con d = h − 3 cm.
- **Pretensado efectivo**: Pe = 0,65·T, la relación habitual entre la tensión efectiva y la de rotura. Contraste: la tracción
  inferior bajo el Madm de la ficha da ≈ 0,5·√f'c en casi toda la tabla, que es el límite usual con el que se fija un Madm.
- **Ancho de almas**: 22 cm por metro. **Excentricidad**: h/2 − 3 cm.

Dos detalles de la ficha: la tabla dice 4,04 m para LH16 serie 2 con 900 kg/m² y por su propia fórmula da 4,64 m (errata); y SHAP 30
figura con 9,5 cm en el texto y 10 cm en la tabla (se usa 9,5).

### Verificaciones

| Verificación | Criterio |
|---|---|
| Flexión | Mu ≤ 0,9·Mn. Con capa, la misma T con el brazo de la sección compuesta; el bloque comprimido entra primero en la capa y, si no alcanza, en la loseta. |
| Servicio | (peso + cargas)·L²/8 ≤ Madm, como la ficha. Con capa, SHAP 30 usa el Madm con capa de la ficha. En SHAP 60/120 la ficha no lo da: se limita la tracción inferior a la que la loseta tiene bajo su Madm, M1 + M2·S1/Sb ≤ Madm, con M1 sobre la loseta sola y M2 sobre la compuesta. |
| Corte vertical | φVn = 0,75·mín(Vci; Vcw), 22.5.6.3, desde h/2 de la cara del apoyo (7.4.3.2) hasta el centro. Pretensado reducido en la longitud de transferencia, 50 diámetros (22.5.7.1) con cordón de 9,5 mm. |
| Corte horizontal | Vu ≤ 0,75·v·b·d en la sección crítica, con v = 0,55 MPa (superficie rugosa, 16.4.4.2) o 0,20 MPa (lisa, a confirmar). |
| Etapa constructiva | La loseta sola con su peso, la capa fresca y 100 kg/m² de operarios, en estado último (1,2 y 1,6) y en servicio (Madm). Con una línea de puntales al centro, la capa y los operarios cargan dos tramos continuos de L/2. |
| Flecha activa | Diferida (ξ = 2, Tabla 24.2.4.1.3) de las permanentes menos la contraflecha, más la sobrecarga, contra L/480. Se verifica en los dos sentidos: una contraflecha diferida grande también daña pisos y tabiques. |
| Flecha por sobrecarga | L/360 (Tabla 24.2.2). |
| Longitud estándar | Solo SHAP 30: pieza = luz libre + 0,20 m, la hipótesis que reproduce los topes de la tabla de la ficha. |

El peso propio (y la capa, si no se apuntala) actúa sobre la loseta sola; lo demás, sobre la sección compuesta. Malla de la capa:
0,0018·b·t (24.4.3.2).

**Cómo da contra SHAP 30 con capa**, la única serie con Madm compuesto en la ficha (903, 1691 y 1757 a 2098 kgm/m): el criterio de
servicio de SHAP 60/120 aplicado a SHAP 30 con 5 cm de capa y 4,30 m da 697, 1777 y 2450. Conservador en la serie A, 5 % arriba en la B
y 17 % arriba en la C: otro motivo para pedirle a SHAP el Madm con capa.

## Voladizos (`utils/cantilever.ts`, los dos sistemas)

- Momento y corte en la cara del apoyo, con la carga de borde como permanente.
- Armadura superior ADN 420 con φ = 0,9, mínimo 0,0018·b·h, barras de Ø6 a Ø12 cada 10 a 25 cm, eje a 3 cm de la cara superior.
- Corte sin estribos: Tabla 22.5.5.1, ecuación (c), con la cuantía propuesta y el efecto de tamaño λs.
- Espesor mínimo Lv/10 (Tabla 7.3.1.1): no se calcula la flecha.
- SHAP: exige capa y el largo máximo de la ficha. Compresión en el ala inferior y corte en las almas, sin contar el pretensado.
- Steel deck: la placa es encofrado perdido. Compresión y corte en los nervios, con su ancho medio.
- El efecto del voladizo sobre el tramo no se considera (del lado seguro para el tramo).

## Steel deck Alcor 75 (`utils/steelDeck.ts`, datos en `steelDeck/alcor75.ts`)

Fuente: «Manual técnico Placa Colaborante Alcor 75», edición 2025 rev. 00, transcripto sin estimar nada.

**Decide la tabla del fabricante**: sobrecarga admisible sin conectores (Tabla N° 2) o con un conector de 3/4" por valle (Tabla N° 3),
en losa simplemente apoyada de H21, contra la muerta adicional más el uso. Interpolación lineal cada 0,20 m; por debajo de 1,80 m se
toma el valor de 1,80 m y por encima de 5,00 m no hay dato. Con cargas puntuales la carga se amplifica 30 % (manual). La adherencia
sale de ensayos que el manual no publica, así que la tabla no se puede recalcular.

**Apuntalamiento**: Tabla N° 1 por calibre, espesor y tramos; la losa de 60 mm de hormigón se interpola entre 55 y 80. El criterio del
manual para esta etapa no se pudo reproducir con las propiedades publicadas: se usa la tabla tal cual.

**Complementarias**, para la memoria: flexión de la sección compuesta (comprobando que la chapa fluye entera, SDI C-2017), corte
φVc = 0,75·0,17·√f'c·Ac sin las almas de la chapa, y flecha con la inercia del SDI (Iu + Ic)/2 contra L/360. En todos los puntos de las
dos tablas, cargados con su sobrecarga admisible, las tres verifican (hay un test que lo recorre).

**Reacciones**: de servicio, con las cargas reales (el 30 % es para verificar la losa, no llega a las vigas) y tramos simples.
Con placa continua la viga interior recibe más: se avisa.

**Vibraciones por caminata** (AISC Design Guide 11, 2.ª ed., cap. 4): ap/g = P0·e^(−0,35·fn)/(β·W) contra 0,5 % (oficinas, viviendas),
1,5 % (comercios) o 5 % (pasarelas exteriores), y fn ≥ 3 Hz. Sin la inercia de la viga se verifica solo el paño de losa. No incluye el
criterio de rigidez para fn > 9 Hz.

No se calcula la armadura negativa sobre los apoyos ni el punzonamiento: se avisa.

## Cómputo y costo (`utils/takeoff.ts`, `utils/costs.ts`)

- Cantidades netas por m², sin solapes. El desperdicio se aplica a hormigón, mortero, mallas, adherente, fijaciones, tornillos,
  conectores y barras; no a losas, placas (van a medida) ni puntales.
- Mortero en juntas: consumo de la ficha por metro de junta / ancho de la losa.
- Fijaciones y conectores «uno por valle»: 3 valles por placa de 850 mm, o sea 3,53 por metro de viga. Para la **resistencia** de los
  conectores se usan los 3 por metro que indica el manual.
- Tornillos de costura: uno cada 35 cm en cada unión de placas (manual: 30 a 40 cm).
- Barras del voladizo: largo 2·Lv + 40 diámetros.
- No incluye armadura negativa sobre apoyos, encadenados ni vigas.
- No hay precios de referencia: los carga el usuario. Los ítems sin precio no suman y se avisan. Los precios quedan en el equipo y
  en el caso guardado.

## Buscar y comparar (`utils/optimizer.ts`)

Prueba las 74 opciones SHAP (37 losas, con y sin capa) y las 33 de steel deck con los mismos cálculos de cada pestaña. Si con capa solo
falla la etapa constructiva, la ofrece con una línea de puntales. Ordena las que verifican por peso propio, después por espesor y
después en el orden del catálogo; con precios cargados, por costo. El steel deck se verifica entre ejes = luz libre + ancho de viga.

## Memoria, esquemas y detalles

- Hay una sola memoria (`utils/memoria.ts`): la pantalla, la impresión y el PDF, Word o texto del escritorio salen de los mismos bloques.
- Los cortes son a escala. Los alvéolos cumplen el área que sale del peso de la ficha; su forma es ilustrativa. El nervio del Alcor sale del
  detalle 1 de sus «Detalles constructivos» rev. 22. En el esquema longitudinal el espesor está ampliado.
- Los dibujos de `assets/ficha-shap/` y `assets/alcor75/` están recortados sin modificar de los catálogos (ficha SHAP LHP rev. 0.7;
  detalles constructivos Alcor 75 rev. 22; guía rápida de instalación 2022 rev. 01). Al cambiar la revisión de un catálogo, volver a
  recortarlos.
- La guía de Alcor indica desapuntalar a los 17 días y el manual a los 10 con el 80 % de la resistencia: la memoria cita los dos.
