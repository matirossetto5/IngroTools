# Notas técnicas del cálculo (Entrepisos: losas huecas SHAP y steel deck Alcor 75)

> **2026-10-21:** la herramienta se renombró **Entrepisos**. Losas huecas: queda **solo SHAP** (VIBROCOM se retiró del
> catálogo y del código; las menciones a VIBROCOM más abajo quedan como registro de la revisión anterior). Se agregó el
> sistema **steel deck Alcor 75**: ver «Steel deck Alcor 75» al final.

> **2026-10-21 (segunda tanda):** φ = 0,9 en flexión, voladizos, vibraciones del steel deck, buscador y comparación,
> datos del proyecto y casos guardados, coma decimal en las memorias y asistente de IA también en steel deck.
> Ver «Funciones agregadas el 2026-10-21» al final.

## Losas huecas pretensadas SHAP


Qué hace `utils/calculations.ts`, los supuestos que adopta y los puntos que **necesitan revisión de un ingeniero** antes de
confiar en los resultados para un proyecto. No se cambió ningún valor: esto es lo que se encontró al escribir los tests
(`utils/calculations.test.ts`, 44 casos con valores calculados a mano).

## Qué verifica

| Verificación | Cómo |
|---|---|
| Servicio (Madm del catálogo) | (peso + carga muerta + viva)·L²/8 ≤ Madm de la ficha del fabricante, sin mayorar. Solo sin capa (con capa figura N/A: el catálogo no trae el Madm compuesto). Es el chequeo con el que los fabricantes arman sus tablas de luces. |
| Flexión | Mu = wu·L²/8 con wu = 1,2·(pp + capa + muerta) + 1,6·viva, contra Mn de la loseta (con la capa, si hay). |
| Corte vertical | Diagrama de media luz (41 puntos): φVn = 0,75·mín(Vcw; Vci) con Vcw = (0,29√f'c + 0,3·fpc)·bw·dp y Vci = 0,05√f'c·bw·dp + Vd + Vi·Mcre/Mmax (mínimo 0,14√f'c·bw·dp); se compara en h/2 del apoyo. |
| Corte horizontal | φ·ν·bv·d con ν = 0,55 MPa (superficie rugosa) o 0,20 MPa (lisa), φ = 0,75. |
| Etapa constructiva | Momento de obra (1,2·pp + 1,6·capa + 1,6·100 kg/m²) contra la capacidad de la loseta sola: avisa si hacen falta puntales. |
| Flecha activa | Viva + λ·(sostenida − contraflecha), λ = 2, contra L/480. |
| Malla de retracción | 0,0018·b·t, con sugerencia de malla Q131 a Q524. |

Luz de cálculo: luz libre + 0,10 m (así arma SHAP su tabla de luces).

## Puntos a revisar

1. ~~**No se reduce la resistencia a flexión (φ = 1,0).**~~ **Resuelto el 2026-10-21: φ = 0,9.** El código lo documenta como pedido del usuario. El CIRSOC 201 usa
   φ < 1 en flexión (0,9 para secciones controladas por tracción), así que el resultado de flexión es **menos conservador**
   que el reglamento. Decidir si se mantiene.
2. **Las propiedades de la sección no son datos del fabricante, son estimaciones** (`constants.ts`, `enhanceEntry`): área = peso propio de la ficha / 2400 kg/m³ (factor de
   vacíos equivalente de 0,51 a 0,71) e inercia escalada con ese mismo factor, ancho de almas bw = 22 cm, excentricidad = h/2 − 3 cm y fuerza de
   pretensado efectiva Pe = 15 000 + 6 000·serie + 500·h [kg]. Sobre ellas se apoyan el corte vertical, la contraflecha y las
   flechas. **Reemplazar por los valores de la ficha técnica SHAP** antes de usar esos resultados.
   Desde 2026-10-28 la pantalla (etiqueta «estimada» en la fila y aviso sobre los gráficos) y la memoria (secciones 5 y 6) marcan el
   corte vertical y la flecha como **valores estimados, no para decidir** (`VerificationCheck.estimated`, `ESTIMATED_CHECKS_NOTE` en `constants.ts`).
3. **Mn de la loseta = 1,6·Madm.** El momento nominal se estima a partir del momento admisible del catálogo con un factor fijo,
   no desde el área y la tensión de las armaduras. Con capa, el brazo interno se corrige con un bloque de compresión
   aproximado. Es una simplificación a validar.
4. **f'c de la loseta = 30 MPa** fijo (el de la capa es una entrada). Confirmar con los fabricantes.
5. **Carga de obra**: solo 100 kg/m² de personal, sin otras cargas de montaje.
6. **El diagrama de corte en el apoyo no tiene sentido físico para Vci**: donde el momento es casi cero el código usa un valor
   de reemplazo de 10 MN. No afecta el resultado (gobierna Vcw) pero explica el valor enorme que aparece en el primer punto del
   diagrama de Vci.
7. **Datos del catálogo**: verificados contra las fichas de SHAP y VIBROCOM (ver «Contraste con las fichas de los fabricantes»).

## Revisión de los supuestos (2026-10-09)

Revisión del código contra las fórmulas que cita (CIRSOC 201 / ACI 318 para hormigón pretensado). **No se cambió ningún valor**;
quedan como hallazgos para que decida un ingeniero. Lo que depende de datos del fabricante no se pudo cerrar sin esas fichas.

### Lo más importante: la fuerza de pretensado estimada no es coherente con el catálogo

`Pe = 15 000 + 6 000·serie + 500·h` kg crece con la serie y el espesor, pero el momento admisible del catálogo crece mucho más
rápido con el espesor. Si se deduce la fuerza que haría falta para el Mn estimado (Mn = 1,6·Madm, brazo 0,9·d, fps ≈ 1,3·fpe) y se
la compara con la estimada:

| Tipo | Pe estimada / Pe implícita en el catálogo |
|---|---|
| LH10, LP 10 (esp. 10 cm) | 2,1 a 3,6 (sobrestima) |
| LH12, LP 12 | 1,4 a 1,9 (sobrestima) |
| LH16 a LH24 | 0,7 a 1,2 (SHAP; VIBROCOM ≈ 0,9 a 1,2) |
| LH26, LH30, LP 26, LP 30 | 0,5 (subestima a la mitad) |

Consecuencias, según el espesor:
- **Losetas finas (10 y 12 cm): la contraflecha y la compresión por pretensado quedan sobrestimadas.** La contraflecha reduce la
  flecha activa y la compresión aumenta Vcw, así que la flecha y el corte salen del lado **inseguro**. Se ve en el caso por defecto:
  con LH12 serie 2 la «flecha activa» da negativa (contraflecha neta) hasta unos 5 m de luz, algo poco creíble para una loseta con
  capa y 350 kg/m² de carga.
- **Losetas gruesas (26 y 30 cm): ocurre al revés** (subestima, del lado seguro, pero también poco realista).
- Corte vertical y flecha son, por lo tanto, los resultados menos confiables. **Con las fichas de los fabricantes (cantidad y
  diámetro de cordones, Pe efectiva, excentricidad, áreas e inercias reales) se resuelve de raíz**; sin ellas, no conviene
  usar esas dos verificaciones para decidir.

### Otros hallazgos

- **φ = 1,0 en flexión** (punto 1): con φ = 0,9 la relación Mu/φMn de una LH12 serie 2 con capa sube un 11 %, y la luz máxima baja
  alrededor de un 5 % (de unos 5,8 m a unos 5,5 m con la carga por defecto). Es el único supuesto de la lista que solo se resuelve con
  una decisión de criterio, no con datos.
- **Mn con capa**: el bloque de compresión `a` se calcula con el f'c de la capa en 1 m de ancho. Con capa de 5 cm, `a` supera el
  espesor de la capa (el bloque entra en la loseta, con otro f'c y con vacíos) en LH30/LP 30 y queda al límite en LH26/LP 26
  (45 a 53 mm). En esos casos el brazo interno es algo optimista. Para las losetas de hasta 24 cm no pasa.
- **Altura útil de corte**: dp = h − 3 cm. El reglamento exige dp ≥ 0,8·h; en una loseta de 10 cm sin capa (dp = 7 cm < 8 cm) el
  corte queda un 12 % optimista. Con capa de 5 cm no hay diferencia (dp = 12 cm = 0,8·15).
- **Longitud de transferencia**: Vcw usa el pretensado completo (fpc) en la sección crítica a h/2 del apoyo, donde los cordones aún
  no desarrollaron toda la fuerza (el reglamento pide reducirlo con la longitud de transferencia, unos 50 diámetros). Optimista
  cerca de los apoyos; no cambia el resultado actual porque gobierna con mucho margen (relación Vu/φVn ≈ 0,2 a 0,4 en los casos probados),
  pero deja de ser cierto si se corrige la Pe (punto anterior).
- **Mcre en sección compuesta**: la tensión de pretensado (Pe·e/Sb) y la de peso propio se dividen por el Sb de la sección
  compuesta; la forma del reglamento usa la sección sola para el pretensado y el peso propio, y la compuesta solo para las cargas
  posteriores. Mezcla efectos de signo opuesto; no se pudo cuantificar sin datos reales.
- **Sección crítica de corte**: el bucle elige el primer punto del diagrama a menos de un paso de h/2, que puede ser hasta un paso
  después (≈ 3 cm); el efecto en Vu es de ≈ 1 %, despreciable. Para SHAP no se descuenta el apoyo (L + 0,10) al ubicar la cara del apoyo.
- **Vi/Mmax en Vci**: se usan Vu y Mu totales. Para carga uniforme la relación coincide con la de las cargas externas solas,
  así que no es un error.
- **Etapa constructiva**: compara contra 1,6·Madm sin φ; el chequeo no incluye otras cargas de montaje (punto 5).
- **Coherentes sin observaciones**: conversión de unidades (kg ↔ N, cm ↔ m), combinación 1,2D + 1,6L, flechas de elástica (5wL⁴/384EI y
  P·e·L²/8EI con cordón recto), sección transformada con n = Ec capa/Ec loseta, rasante con bv = 1 m, malla de retracción 0,0018·b·t.

### Qué hace falta para cerrarlo

1. Fichas técnicas de SHAP y VIBROCOM con, por cada tipo y serie: cordones (n.º y diámetro), Pe efectiva, excentricidad, área, inercia,
   ancho total de almas y f'c de la loseta. Con eso se reemplaza `enhanceEntry` por datos reales.
2. Un ejemplo resuelto por cada fabricante (carga admisible para una luz dada) para comparar con el resultado de la aplicación.
3. Decisión sobre φ en flexión (0,9 o mantener 1,0 y dejarlo indicado en el informe).

## Contraste con las fichas de los fabricantes (2026-10-09)

Fichas recibidas: SHAP «FICHA TÉCNICA LHP rev. 0.7» y VIBROCOM «Folleto Losa Hueca Pretensada 2022». Test: `utils/catalogo_fabricantes.test.ts`.

**Confirmado**
- Los **pesos propios y momentos admisibles** de los dos catálogos de `constants.ts` coinciden con las fichas, entrada por entrada
  (21 de SHAP y 24 de VIBROCOM). El punto 7 de «Puntos a revisar» queda cerrado.
- **SHAP**: las tablas de luces máximas salen de (peso + sobrecarga)·L²/8 = Madm con L = luz libre + 0,10 m. Es exactamente la luz de
  cálculo de la app (comprobado en las 20 filas y 3 sobrecargas).
- **Corrección menor de la ficha**: en SHAP LH16 serie 2, sobrecarga 900, la tabla dice 4,04 m; por la fórmula y por las columnas vecinas
  debería ser ≈ 4,64 m (probable error de tipeo del fabricante).

**Diferencias que conviene decidir**
- **VIBROCOM**: el folleto equivale a una luz de cálculo = luz libre **− 0,10 m** (la tabla da luz = √(8·Madm/(peso+sobrecarga)) + 0,10).
  La app usa la luz libre, así que sale un 1 a 6 % más exigente que el folleto (más conservador). Confirmar con VIBROCOM qué luz
  representa su tabla (¿entre ejes de apoyo?) antes de cambiar nada.
- **El Madm de las fichas es un límite de servicio** (ya resuelto con la verificación «Servicio», ver arriba): sus tablas comprueban (peso + sobrecarga)·L²/8 ≤ Madm, sin mayorar. La app no
  hace esa comprobación: compara 1,2D + 1,6L contra 1,6·Madm sin φ, que equivale a (0,75·peso + sobrecarga) ≤ 8·Madm/L². Con el
  peso propio de la loseta (160 a 430 kg/m²) la app admite **más carga que la propia tabla del fabricante** (por ejemplo, LH12 con 200 kg/m² de
  sobrecarga: +45 kg/m², unos 6 % más de luz). Con el factor 1,6 solo coincidiría si la sobrecarga fuera mucho mayor que el peso propio.
  Se agregó la comprobación «M de servicio ≤ Madm» (sin capa) como verificación adicional; la flexión mayorada no se tocó.
- **Las fichas no traen** cordones, Pe, excentricidad, inercias ni ancho de almas: los puntos 2 y la Pe de la sección anterior siguen sin cerrar.
  Sí permiten una referencia: del peso propio (a 2400 kg/m³) sale el área real por metro de ancho, que da un factor de vacíos de 0,51 a
  0,71 según el tipo (SHAP LH20/LH24: 0,53; VIBROCOM LP10: 0,71), contra el 0,65 fijo del código. **Aplicado**: el área ahora sale del peso propio
  de la ficha (antes se sobrestimaba hasta un 23 % en SHAP LH20 y LH24) y la inercia se escala con el mismo factor de vacíos. Es una
  aproximación de la inercia (la forma real de los alvéolos no está en las fichas). Efecto en el caso por defecto (SHAP LH12-2): área 780 → 750 cm²,
  contraflecha 1,066 → 1,108 cm, φVcw 6673 → 6791 kg.
- **SHAP 30** (espesor 9,5 cm, series A, B y C; 155 kg/m²; Madm 680, 1175 y 1483 kgm/m) **se agregó al catálogo** (tipo `SHAP30`, series A, B y C guardadas como 1, 2, 3). Sus propiedades de sección y la Pe son estimadas como las demás. La ficha da además Madm con capa de compresión (0,903, 1,691 y 1,757 tm/m; la C, 2,098 tm/m hasta 4,60 m de luz libre) que la app no usa. Las luces máximas de la ficha para 200 y 300 kg/m² están topadas por la longitud estándar de cada serie (3,30, 4,30 y 5,30 m). SHAP 60 y SHAP 120 comparten la misma tabla (ancho 0,60 y 1,20 m).
- La ficha de SHAP recomienda capa de compresión de 4 a 6 cm en H20 o superior, juntas llenadas 72 h antes y voladizos solo con capa
  de 4 a 6 cm (hasta 1,40 m en series 1 y 2 de 10 a 24 cm). ~~La app admite capas de otros espesores y no avisa por estos límites.~~
  Resuelto el 2026-10-21 (ver abajo).

## Revisión con la ficha SHAP LHP rev. 0.7 (2026-10-21)

Se repasó la ficha completa (tipos y series, transporte, acopio, izado, apoyos, juntas, capa de compresión, pases, voladizos,
cielorrasos y tabla de luces). Los pesos y Madm siguen coincidiendo. Se incorporó lo que la ficha trae y la app no usaba:

- **Líneas y series**: SHAP 60 (10/12 cm series 1-4, 16/20/24 cm series 1-3, 26/30 cm series 1-2), SHAP 120 (12 cm series 1-4,
  16/20/24 cm series 1-3) y SHAP 30 (series A, B, C). El formulario elige línea → espesor → serie y la memoria usa la designación
  de la ficha («SHAP 60 LH-24-3»). El cálculo es por metro de ancho, igual para SHAP 60 y 120.
- **Consumo de mortero** por metro de junta (4,4 a 18,0 l/m), en el formulario y en la memoria.
- **SHAP 30 con capa**: la verificación de servicio usa el Madm compuesto de la ficha (A 903, B 1691, C 2098 hasta 4,60 m de luz
  libre y 1757 hasta 5,30 m) contra el momento de servicio total (loseta + capa + cargas)·(L + 0,10)²/8. Para SHAP 60/120 con capa
  sigue N/A: la ficha no trae su Madm compuesto. Entre 4,60 y 5,30 m se toma 1757 (el valor menor), sin interpolar.
- **SHAP 30, longitudes estándar** (A 1,00-3,50, B 3,60-4,40, C 4,60-5,50 m): verificación «pieza = luz libre + 0,20 m ≤ máximo
  de la serie» (es la hipótesis que reproduce los topes 3,30, 4,30 y 5,30 m de la tabla) y aviso si la pieza es más corta que la serie.
- **Avisos de la ficha**: capa fuera de 4-6 cm, capa de más de 6 cm (llenar por capas de 5 cm o apuntalar), hormigón de capa menor
  que H20 (el selector ahora ofrece H20, H25, H30 y H35) y luz/espesor > 40 sin capa (junta de contracción con pisos rígidos).
- **Memoria**: recomendaciones de montaje reemplazadas por las de la ficha (transporte, acopio, izado, apoyos ≥ 7 cm, juntas,
  capa, voladizos por serie, pases ≤ 35 % del ancho, cielorrasos) y tabla resumen con todas las verificaciones.
- **Discrepancia de la ficha**: el texto dice SHAP 30 de 9,5 cm y la tabla lo lista como LH10 de 10 cm. Se mantiene 9,5 cm (del
  lado seguro para la altura útil). Sigue la errata de LH16 serie 2 con 900 kg/m² (4,04 m; debería ser ≈ 4,64 m).
- Sigue sin cerrar: la ficha no trae cordones, Pe, inercias ni ancho de almas (corte vertical y flecha usan estimaciones).

## Steel deck Alcor 75 (2026-10-21)

Fuente: «Manual Técnico Placa Colaborante Alcor 75», edición 2025 rev. 00. Datos en `steelDeck/alcor75.ts` (transcriptos, nada
estimado); cálculo en `utils/steelDeck.ts`; tests en `utils/steelDeck.test.ts`.

**Verificación que decide (la del fabricante).** Sobrecarga admisible de las Tablas N° 2 (sin conectores) y N° 3 (con un conector
Ø 3/4" por valle), losa simplemente apoyada con H21, contra la carga superpuesta (muerta adicional + uso; el peso propio ya está
descontado en las tablas). Interpolación lineal en la luz entre puntos de 0,20 m; por debajo de 1,80 m se toma el valor de 1,80
(del lado seguro); por encima de 5,00 m no se puede verificar. Con cargas puntuales, carga equivalente +30 % (manual) y aviso de
punzonamiento. Las tablas salen del SDI C-2011 como mínimo de flexión, corte, adherencia (shear bond) y flecha L/360; la adherencia
depende de ensayos (constantes m-k) que el manual no publica, así que no se puede recalcular.

**Etapa constructiva.** Tabla N° 1 (longitud sin apuntalar por calibre, espesor y tramos continuos). 60 mm no está tabulado: se
interpola entre 55 y 80 mm. Si no alcanza, se calculan las líneas de puntales por tramo, con la placa continua sobre los puntales.

**Justificación teórica para la memoria** (verificaciones complementarias, con los datos publicados de la placa):
- Flexión: Mn = As·Fy·(d − a/2), a = As·Fy/(0,85·f'c·b), d = h − Ix/Sx- (baricentro de la chapa), φ = 0,9; se comprueba que la
  chapa fluye entera (ε en la cresta ≥ εy, SDI C-2017). Combinación 1,2·(pp + D) + 1,6·L.
- Corte vertical: φVc = 0,75·0,17·√f'c·Ac con Ac = volumen de hormigón por m² (manual) por 1 m; sin aporte de las almas.
- Flecha: Id = (Iu + Ic)/2 del SDI con n = Es/Ec; el hormigón de los nervios con ancho medio Wr/Cs = 0,507, deducido del volumen
  del manual (da lo mismo en los seis espesores, lo que confirma la transcripción). Carga superpuesta completa contra L/360.
- Resultado: en **todos** los puntos de las Tablas N° 2 y 3, cargando la sobrecarga tabulada, las tres verifican (relaciones de uso
  máximas 0,95 en flexión, 0,82 en corte y 0,92 en flecha): la tabla queda limitada por la adherencia, como corresponde al SDI.
  Está cubierto por un test. Con inercia fisurada sola (sin promedio) la flecha daba hasta 1,40 veces el límite: por eso se usa Id.

**Supuestos y límites.**
- Las tablas son para H21; con H25/H30 se usan igual (del lado seguro) y solo las complementarias usan el f'c elegido.
- Reacciones sobre vigas con tramos simples (hipótesis de las tablas); con placa continua la viga interior recibe más (avisado).
- No se calcula la armadura negativa sobre apoyos ni voladizos (el manual los deja al cálculo de hormigón armado): se avisa.
- La etapa constructiva no se recalcula: el criterio del manual (1560 kg/cm², L/180 o 19 mm, 100 kg/m² o 200 kg) no se pudo
  reproducir con las propiedades publicadas, así que se usa la Tabla N° 1 tal cual.

## Cómo está cubierto

- `npm test`: 110 casos en total (los de las funciones nuevas en `utils/nuevas.test.ts`). Steel deck: datos (pesos contra la tabla de totales del manual, monotonía de las tablas, Wr/Cs),
  interpolación, puntales, fórmulas complementarias a mano y la justificación sobre todos los puntos de las tablas. Ficha SHAP:
  `utils/catalogo_fabricantes.test.ts`. Losas: 44 casos de `calculateSlab` (cargas y combinación, esfuerzos con la luz de cálculo de cada fabricante,
  capacidad con y sin capa, sección transformada, flechas, corte vertical y horizontal, etapa constructiva, malla, diagramas,
  monotonía y que ningún catálogo produzca valores no finitos). Se comprobó con mutaciones (cambiar 1,6 por 1,5 en la carga
  viva, φ de corte, inercia de la viva) que los tests fallan cuando el cálculo se rompe.
- No se verificó el cálculo contra un ejemplo resuelto de un fabricante ni contra el reglamento: los valores esperados salen de
  las mismas fórmulas aplicadas a mano.

## Funciones agregadas el 2026-10-21

- **φ = 0,9 en flexión** (CIRSOC 201, sección controlada por tracción) en la verificación de flexión y en la etapa constructiva
  de las losas SHAP. El panel y la memoria muestran φMn. La verificación de servicio contra el Madm de la ficha no cambia.
- **Voladizos** (`utils/cantilever.ts`): Mu = qu·Lv²/2 + 1,2·P·Lv, armadura superior ADN 420 por la ecuación cuadrática
  (φ = 0,9), mínimo 0,0018·b·h, barras de Ø6 a Ø12 cada 10 a 25 cm, y corte φVc = 0,75·0,17·√f'c·área.
  - SHAP: exige capa (ficha), largo máximo de la ficha (SHAP 30 1,20 m; series 1-2 de 10 a 24 cm 1,40 m; serie 3 de 16 a 24 cm
    y espesores 26/30 1,00 m; serie 4 0,40 m; LH10/LH12 serie 3: la ficha no lo da, consultar). Compresión en el ala inferior
    (H30, 1 m); corte solo con las almas (bw = 22 cm), sin pretensado.
  - Steel deck: la placa es encofrado perdido; compresión en los nervios con su ancho medio (Wr/Cs), corte con Ac del manual.
  - No se verifica la flecha del voladizo ni el efecto del voladizo sobre el tramo (del lado seguro para el tramo).
- **Vibraciones por caminata del steel deck** (AISC Design Guide 11, 2.ª ed.): ap/g = P0·e^(−0,35·fn)/(β·W) contra 0,5 % (oficinas,
  viviendas), 1,5 % (comercios) o 5 % (pasarelas exteriores), y fn ≥ 3 Hz. Paño de losa con E = 1,35·Ec e inercia no fisurada;
  paño de viga opcional con su inercia (la carga el proyectista) y modo combinado con W ponderado por las flechas.
  Sin la viga se verifica solo la losa (aviso). No incluye el peso propio de la viga ni el criterio de rigidez para fn > 9 Hz.
- **Buscar y comparar** (`utils/optimizer.ts`): prueba las 74 opciones SHAP (37 losas, con y sin capa) y las 33 de steel deck
  con los mismos cálculos de cada pestaña; ordena las que verifican por peso propio y, a igual peso, por la que tiene mayor
  relación de uso (menos acero). Steel deck se verifica entre ejes = luz libre + ancho de la viga.
- **Proyecto y casos**: obra, comitente, ubicación, profesional y matrícula en el encabezado de las memorias, con espacio para firma.
  «Guardar caso» descarga un `.entrepiso.json` con las tres pestañas; «Abrir caso» lo carga (campos faltantes o inválidos
  vuelven al valor por defecto). En la app de escritorio la descarga pregunta dónde guardar (`run_local.py`).
- **Memorias** con coma decimal y fecha en formato argentino (`utils/format.ts`).
- **Asistente de IA** también en la pestaña de steel deck, con los datos y resultados de la placa.
- **Cómputo de materiales por m²** (`utils/takeoff.ts`), en el panel, la memoria y la comparación del buscador. Cantidades netas,
  sin desperdicios ni solapes:
  - SHAP: losa (m²), mortero 1:3 en juntas = consumo de la ficha por metro de junta / ancho de la losa (0,60 o 1,20 m), hormigón
    de capa = espesor, malla sugerida (peso = 2·As·0,785 kg/m²; Q131 = 2,06 como el manual Alcor), adherente y, si hace falta,
    la línea de puntales.
  - Steel deck: placa (m² y kg/m²), hormigón (volumen del manual), malla Q131, fijaciones (3 por metro de viga: una por valle,
    una viga cada L), tornillos de costura (uno cada 35 cm en cada unión cada 0,85 m), conectores (3 por metro de viga) y metros
    de línea de puntales.
  - Voladizo, por metro de borde: barras de largo 2·Lv + 40·Ø (Ø6 0,222; Ø8 0,395; Ø10 0,617; Ø12 0,888 kg/m).
  - **Superficie y desperdicio** (se guardan con el caso): el desperdicio (%) se aplica a hormigón, mortero, mallas, adherente,
    fijaciones, tornillos, conectores y barras; no a las losas SHAP ni a la placa (se fabrican a medida) ni a los puntales.
    Con la superficie se calcula el total de obra de cada material, y con los metros de borde, el de la armadura del voladizo.
  - No incluye: armadura negativa sobre apoyos, encadenados, vigas, molduras de borde del steel deck ni la armadura propia del
    premoldeado SHAP (la ficha no la da).
- **Análisis económico** (`utils/costs.ts`): costo/m² = Σ cantidad·(1 + desperdicio)·precio de cada ítem del cómputo con clave de
  precio, más la mano de obra por m² del sistema. No hay precios de referencia: los carga el usuario. Las losas SHAP tienen un
  precio por designación (por línea, tipo y serie) y la placa uno por calibre; hormigón por clase; malla y barras por kg; mortero
  por m³ (el cómputo está en litros); fijaciones, tornillos y conectores por unidad; puntales por metro de línea. El «acero de
  la placa» es informativo y no se cotiza aparte (va en el m² de placa). Los ítems sin precio no suman y se avisan. En el
  buscador una opción sin precio de la losa o la placa no muestra costo; las que verifican con todos los precios van primero,
  de la más barata a la más cara. Precios en `localStorage` del equipo y en el caso guardado (al abrir un caso sin precios se
  conserva la lista cargada). No incluye vigas, encadenados ni la diferencia de reacciones entre sistemas.
- **Esquemas** (`components/Schemes.tsx`): corte de la losa SHAP a escala, con un alvéolo cada ~12 cm (5 en la SHAP 60, como dibuja
  la ficha) de forma de estadio, cuya área total iguala el vacío que sale del peso de la ficha (área de hormigón = peso/2400);
  la forma es ilustrativa. Corte del steel deck de una placa (850 mm) con la geometría del detalle 1 de los «Detalles constructivos
  Alcor 75» rev. 22: nervio de 75 mm, tres crestas a 139 mm de cada borde y a 286 mm entre sí; el ancho medio del nervio es
  Wr/Cs·286 (volumen de hormigón del manual) y las almas abren 33 mm de cada lado, medido en ese dibujo.
  Esquemas longitudinales con espesor ampliado: luz, apoyos (≥ 7 cm SHAP; pisada ≥ 5 cm placa), puntales y voladizo.
- **Detalles de la ficha SHAP** (`assets/ficha-shap/`): figuras recortadas sin modificar del PDF del fabricante (LHP rev. 0.7, págs.
  3 a 7). **Detalles Alcor 75** (`assets/alcor75/`): detalles 1, 2, 4, 5, 6, 14, 15, 16, 23, 25 y 26 de los «Detalles
  constructivos Placa Colaborante Alcor 75» rev. 22 (sin el rótulo del plano) y las 6 figuras de la «Guía rápida de instalación»
  (2022 rev. 01); conectores, apuntalamiento y voladizo se muestran solo si el caso los tiene. La guía indica desapuntalar a los
  17 días y el manual a los 10 días con el 80 % de la resistencia: la memoria cita los dos. Al cambiar la revisión de un
  catálogo, volver a recortar sus figuras.
