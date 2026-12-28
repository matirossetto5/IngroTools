# Manual de usuario — Ingroma Solar

## Instalación

1. Ejecutá `IngromaSolar-Setup-<versión>.exe`.
2. Seguí el asistente (podés elegir crear un acceso directo en el Escritorio).
3. Al finalizar, la app queda disponible en el menú Inicio como **Ingroma Solar**.

La primera vez que se abre crea la carpeta `%USERPROFILE%\.ingroma_solar`, donde
guarda los proyectos, el catálogo propio y el clima descargado (ver
[Respaldo](#respaldo)).

## Las pestañas

La app tiene cinco pestañas: **Asistente rápido** (una propuesta en minutos),
**Proyectos**, **Diseño** (el cálculo completo, en 8 pasos), **Clima** y
**Catálogo**.

En los campos numéricos la coma es decimal; el punto sirve de decimal o de
separador de miles: «6.200» kWh son seis mil doscientos.

## Asistente rápido

Arma una propuesta en menos de dos minutos, sin pasar por el diseño detallado:

1. Elegí la **ciudad** de la instalación.
2. Agregá tus **facturas en PDF** con «Agregar facturas PDF…» (o arrastralas a la ventana; podés sumar varias, cuantas más mejor: con un año completo la estimación es más precisa), o cargá a mano los datos de una sola. La tabla muestra qué se leyó de cada una; las marcadas «⚠ Revisar» conviene controlarlas contra el papel.
3. Indicá los **m² de techo** libres (o dejá «No sé»).
4. Tocá **Ver mi propuesta**: aparecen tres opciones (ahorro básico, recomendada y máxima producción) con paneles, ahorro por mes, inversión y repago.

Con facturas que cubran al menos 9 meses (un año completo es lo ideal) el asistente aprovecha **cómo varía tu consumo durante el año**: calcula el ahorro mes por mes y muestra un gráfico de consumo y generación. Si consumís más cuando los paneles generan menos (por ejemplo, calefacción eléctrica en invierno), el ahorro baja respecto de un consumo parejo; con menos meses se reparte el total en forma pareja y se avisa. La propuesta en PDF incluye el mismo gráfico.

Arriba, una barra de pasos (Dónde, Consumo, Techo, Propuesta) marca con ✓ lo que ya está completo, resalta el paso en curso y dice qué falta; tocá un paso para ir a él. Si cambiás un dato después de calcular, el paso «Propuesta» queda en ⚠ hasta que vuelvas a tocar «Ver mi propuesta». Cada campo tiene un botón «?» que explica en lenguaje común qué es, y debajo de la propuesta, «¿Qué significan estos números?» define kWp, repago y el resto.

Elegí una opción con «Elegir esta opción» y, si querés, escribí el nombre del cliente:

- **Propuesta en PDF…** genera la propuesta para el cliente con tu logo y datos (cargalos en «Datos de mi empresa…»).
- **Guardar como proyecto** crea el proyecto con esa opción, a nombre del cliente que escribiste (si ya existe, usa ese mismo); «Abrir en Diseño» sigue con el cálculo detallado. Si cerrás la app con una propuesta sin guardar, te lo recuerda.

Es una estimación con un panel genérico y costos de referencia: en «Supuestos (avanzado)» ajustá el costo por Wp y el dólar antes de mostrarla.

### Botón «Siguiente»

Debajo de la barra de pasos, el botón «Siguiente» te lleva al próximo dato que falta (ciudad, factura o precio del kWh), lo deja listo para escribir y, cuando está todo completo, calcula la propuesta. Si cambiás datos después de calcular, pasa a «Actualizar propuesta».

### Facturas en foto o PDF escaneado

El asistente y el editor de consumo también leen facturas sacadas con el celular o escaneadas (PNG/JPG o PDF sin texto) mediante reconocimiento de texto (OCR). La lectura es menos exacta que en un PDF digital: los datos que queden dudosos aparecen marcados «para revisar», así que verificá período, kWh e importe antes de seguir. Probado con los modelos de factura de las distribuidoras publicados en argentina.gob.ar/subsidios/facturas.

### Corregir lo que se leyó de cada factura

En la lista de facturas cargadas podés corregir el período, los kWh o el importe con doble clic sobre la celda; la fila pasa a «✓ Corregida» y los números se recalculan. Si escribís algo que no se entiende, se vuelve al valor anterior y se avisa. Al pasar el mouse sobre una fila se ve con cuánta seguridad se leyó cada dato y qué avisos hubo.

Al guardar la propuesta como proyecto, las facturas cargadas (con tus correcciones) quedan en el proyecto: al abrirlo en Diseño, el paso de consumo ya las muestra y usa el consumo mes a mes real.

### Avisos de datos poco creíbles

Si el consumo (menos de 60 o más de 2.000 kWh por mes) o el precio del kWh (fuera de unos US$ 0,01 a 0,50) se ven raros, la propuesta muestra un aviso con qué revisar, por ejemplo cuando una factura bimestral se cargó como mensual.

Los avisos sobre datos dudosos (consumo o precio raros, facturas leídas con poca seguridad) son solo para vos: se ven en la pantalla del asistente pero no se imprimen en la propuesta en PDF del cliente. Sí se imprimen los que le importan a él, como que el techo limita la instalación o que el clima fue estimado.

### Tus precios quedan guardados

Los supuestos avanzados (costo llave en mano por Wp, dólar, consumo en horas de sol y pago por energía inyectada) se recuerdan: lo que cambies queda como tu valor de partida para las próximas propuestas, sin tener que volver a cargarlo. Con «Volver a los valores de fábrica» (dentro de «Supuestos (avanzado)») recuperás los que trae la aplicación. Las propuestas ya guardadas como proyecto conservan los valores con que se hicieron.

Si pasan más de 30 días sin que toques el dólar guardado, arriba de «Supuestos (avanzado)» aparece un aviso: «Revisar dólar» te lleva al campo para actualizarlo y «Sigue igual» confirma que el valor sigue vigente (el aviso se va por otros 30 días).

### Copiar el resumen y enviarlo por WhatsApp

El botón «Copiar resumen» deja en el portapapeles un texto corto con la opción elegida (paneles, cobertura, ahorro por mes, inversión y años de recupero) para pegarlo directo en WhatsApp o en un mail.

Con el resumen listo, «Enviar por WhatsApp» abre WhatsApp (la aplicación o WhatsApp Web) con el texto ya escrito; lo revisás y lo mandás vos. Si escribís el teléfono del cliente (con código de área y sin el 15, por ejemplo `341 5551234`), abre directo ese chat; si lo dejás vacío, elegís el chat en WhatsApp. La aplicación no manda nada por su cuenta y el teléfono no se guarda.

### Retomar una propuesta

En la pestaña Proyectos, el botón «Ajustar en el asistente» vuelve a cargar en el asistente rápido un proyecto creado con él: ciudad, facturas, techo, supuestos y la opción que habías elegido. Cambiá lo que haga falta, tocá «Actualizar propuesta» y guardá: se actualiza el mismo proyecto (no se crea uno nuevo). Los proyectos armados directamente en Diseño no se pueden retomar ahí.

Además, al abrir el asistente aparece «Propuestas anteriores»: elegí una de las últimas ocho y tocá «Retomar» para ajustarla sin pasar por la pestaña Proyectos.

## Proyectos

Para crear uno, en la pestaña **Proyectos**:

1. Click en **+ Nuevo proyecto**.
2. Completá el nombre del proyecto, el cliente (opcional) y el tipo de
   instalación.
3. Elegí la ubicación en el mapa (clic, chincheta o buscador de direcciones)
   o tipeá latitud y longitud; completá nombre del sitio, altitud y país.
   Debajo del mapa aparecen los datos solares del lugar (se descargan de
   PVGIS y quedan guardados: Clima y Diseño ya no los vuelven a bajar).
4. Aceptá. El proyecto queda guardado y aparece en el tablero.

Desde el tablero podés **Abrir en Diseño**, **Editar** (nombre, cliente,
tipo y ubicación; el consumo cargado en Diseño se conserva), **Eliminar** o
**Actualizar** la vista. Si eliminás el proyecto que está abierto, se cierra
también en Diseño y Clima.

## Diseño

Al abrir un proyecto se pasa a la pestaña **Diseño**, un asistente de 8 pasos:

Todo lo que cargás en los pasos (equipos elegidos, parámetros, pérdidas,
costos, moneda y tipo de cambio, tarifa) se guarda solo en el
proyecto y vuelve a aparecer al reabrirlo. Los resultados no se guardan:
al reabrir hay que presionar de nuevo los botones de cálculo.

En **Economía** los costos se cargan en US$ (o en pesos, si lo elegís) y la
tarifa en pesos; con el tipo de cambio se pasa todo a pesos.

1. **Predimensionado**: una idea rápida de potencia, paneles, superficie y
   costo con un panel genérico.
2. **Catálogo**: panel e inversor (y batería en híbridos/aislados). La lista
   aparece completa y se acota mientras escribís (modelo o marca) o filtrás
   por marca y potencia; debajo se ven las características del equipo.
3. **Consumo**: el consumo anual y qué fracción cubrir (0,8 = 80 %), de
   cuatro formas:
   - **Total anual**: un número directo (se guarda en el proyecto al salir del campo).
   - **Facturas**: cada factura con su período (mensual, bimestral o
     personalizado), kWh e importe, o un CSV (botón "Guardar plantilla CSV";
     acepta `desde;hasta;kwh;importe;kwh_inyectados` o una columna `mes` como
     `2025-03`). Las bimestrales se reparten entre los meses por días; con un
     año completo se obtiene la estacionalidad real.
   - **Electrodomésticos**: potencia × horas de uso.
   - **Curva de medidor**: ver más abajo.

   El **perfil horario** reparte el consumo dentro del día y define el
   autoconsumo estimado.
4. **Dimensionamiento**: paneles, inversores, strings y orientación. Por
   defecto se usa la **orientación óptima** del sitio; destildala para fijar
   la inclinación y el azimut reales (por ejemplo los del techo: 0° = norte,
   90° = este) y el resultado informa cuánto se pierde respecto de la óptima.
   La tabla indica la **fuente de los datos climáticos**. Si no hubo
   conexión con PVGIS se usa una estimación de cielo despejado, que
   **sobrestima** la producción: aparece un aviso en naranja y también en la
   memoria; reintentá la descarga desde la pestaña Clima → «Actualizar
   datos» y volvé a dimensionar. Si el panel y el inversor no son
   compatibles (ningún largo de string entra en el rango de tensiones), se
   avisa en lugar de armar strings inválidos: el aviso explica por qué
   (cómo varía la tensión del panel entre frío y calor frente a la ventana
   del inversor), dice qué tensiones tendría que tener otro equipo y
   propone inversores del catálogo compatibles con el panel y paneles
   compatibles con el inversor, de potencia parecida. Elegí uno y tocá
   «Usar … y recalcular» (o hacé doble clic) para reemplazarlo y volver a
   dimensionar. El mismo detalle queda en el registro de resultados.

   **La instalación** se dibuja sola al dimensionar, en tres vistas:
   - **Vista 3D**: los paneles sobre el techo o en filas inclinadas sobre
     techo plano o suelo, con la estructura, el norte y el sol. Se puede
     **girar la vista** y elegir el **momento del sol** (invierno o verano;
     9 h, mediodía o 15 h solar) para ver cómo se mueven las sombras de las
     filas. Es la que va en la propuesta para el cliente.
   - **Plano del arreglo**: cada panel con el color de su string y su número,
     el recorrido del cableado con los bornes + y −, las medidas y, en filas
     inclinadas, el pasillo necesario para que una fila no le haga sombra a
     la siguiente al mediodía del 21 de junio.
   - **Esquema unifilar** con símbolos: strings, fusibles, seccionador, DPS,
     inversor, termomagnética, diferencial, medidor bidireccional y red, con
     las secciones de cable, los calibres y la puesta a tierra (lado DC en
     naranja, AC en azul).

   Montaje, disposición de los paneles (vertical u horizontal) y paneles por
   fila cambian el dibujo al instante, sin recalcular.

   Con **varios inversores** se dibuja todo el sistema: en la vista 3D y en el
   plano, cada inversor es un bloque de paneles rotulado («Inv. 1»,
   «Inversor 1»…), con un pasillo de servicio entre bloques; en el unifilar,
   cada inversor es una rama con sus strings y protecciones que llega al
   tablero general, y de ahí al DPS, el medidor y la red (con más de tres
   inversores se dibujan el primero, el segundo y el último). En plantas
   grandes la vista 3D dibuja las filas como tiras para seguir liviana.

   Los strings se verifican con las **temperaturas del sitio**: la mínima
   del año típico menos 5 °C (nunca más templada que −10 °C) para la Voc en
   frío, y la máxima del aire + 30 °C (nunca menos de 70 °C) para el piso
   MPPT. Si conocés la mínima récord de la zona, cargala en «Temperatura
   mínima de diseño». La tabla muestra la Voc máxima del string frente al
   máximo del inversor.
   El **criterio de dimensionamiento** se elige en residencial, híbrido y
   C&I: *por cobertura del consumo* (la cobertura objetivo es la misma del
   paso Consumo) o *por potencia objetivo* (los kWp que entran en el techo o
   que pidió el cliente; cargar una potencia elige ese criterio). Los parques
   van siempre por potencia objetivo y los aislados por el mes más
   desfavorable. Debajo de los resultados, **«Cómo se calculó, paso a paso»**
   muestra cada cuenta con su fórmula y los valores reemplazados: producción
   específica, potencia necesaria, Voc y Vmp corregidas por temperatura,
   largo mínimo y máximo del string, strings por MPPT, cantidad de
   inversores, verificaciones y baterías. La misma tabla va a la memoria.
5. **Simulación**: hora a hora (modelo de un diodo, temperatura de celda,
   reflexión, inversor y pérdidas editables). El **modelo de cielo difuso**
   (cómo pasa la irradiancia difusa al plano inclinado) se elige entre
   isotrópico (el más conservador, por defecto), Hay-Davies y Perez (el de
   PVsyst, unos % más en planos inclinados). Al final, **«Métodos de cálculo
   usados»** lista el modelo y el criterio de cada parte del cálculo; también
   va a la memoria, en «Bases y procedimiento de cálculo». Elegí el **montaje** de los
   paneles: sobre techo con cámara de aire (por defecto en residencial,
   híbrido y C&I), estructura abierta (parques y aislados) o integrado sin
   ventilación; cuanto menos se ventila el panel, más se calienta y menos
   produce (modelo térmico de PVsyst).

   **Sombras de obstáculos cercanos**: cargá en la tabla lo que puede tapar
   el sol (edificios, árboles, tanques): azimut desde el norte (0° norte,
   90° este, 180° sur, 270° oeste), altura por encima de los paneles,
   distancia horizontal, ancho y qué parte del arreglo queda a la sombra
   (100 % es lo más seguro). El diagrama de recorrido del sol (solsticios y
   equinoccios, mirando al norte) se actualiza al cargar: donde una curva
   pasa por detrás de un obstáculo, el sol queda tapado ese día a esa hora.
   La simulación descuenta la directa tapada y la parte de cielo que ocultan
   los obstáculos, y la tabla de pérdidas muestra cuánto restan las sombras.
   El relieve y las montañas ya vienen en el clima de PVGIS.

   Muestra producción, Performance
   Ratio, balance mensual consumo/producción, autoconsumo, día típico y mapa
   de calor. Con batería la despacha hora a hora y descuenta lo que se pierde
   al cargarla y descargarla.
6. **Economía**: costos, tarifa, financiamiento y, opcionalmente, el año de
   **reemplazo de los inversores** (duran 10 a 15 años, menos que los
   paneles; se cobra al costo por inversor, escalado como el O&M). Da VAN,
   TIR, payback, LCOE y el flujo de caja.
7. **Normativa**: el checklist eléctrico de Argentina, que incluye los
   límites de cada string: Voc en frío contra la tensión máxima del inversor
   y la del panel (errores; si la ficha del panel no la trae se suponen
   1000 V), fusible de string contra el fusible serie máximo del panel
   (error), y Vmp contra el rango MPPT y la corriente de cortocircuito contra
   la del inversor (advertencias). La app se usa solo para el diseño
   eléctrico: no calcula cargas de viento ni de nieve sobre la estructura.

   **Cables y protecciones** se calculan solos al dimensionar y se
   actualizan en el momento al cambiar el largo de los cables (DC: string →
   inversor; AC: inversor → tablero, en un sentido), la caída de tensión
   admitida (1,5 % por defecto) o el factor de corrección por temperatura y
   agrupamiento (0,8 sobre techo). Muestra:
   - **cables**: sección del cable DC de cada string (1,25 × Isc o el fusible,
     mínimo 4 mm²) y del cable AC de cada inversor (Ib ≤ In ≤ Iz, mínimo
     2,5 mm²), qué criterio manda (ampacidad, caída de tensión o sección
     mínima), la ampacidad corregida y la caída real; y el conductor de
     protección (mínimo 6 mm² para los marcos);
   - **protecciones**: fusibles gPV (desde 3 strings en paralelo),
     seccionador DC bajo carga, DPS DC y AC, termomagnética y diferencial, con
     su calibre y la tensión mínima (la Voc del string a la temperatura
     mínima de diseño).

   Con eso el chequeo de normativa verifica las protecciones en vez de
   avisar que faltan, el unifilar muestra los calibres y la memoria técnica
   suma la sección «Cables y protecciones». Es un predimensionado: el plano
   eléctrico definitivo lo firma un profesional matriculado.

8. **Reporte**: memoria técnica en HTML o PDF.

   **Escenarios para comparar**: poné un nombre (p. ej. «Panel 550 W»,
   «Con batería», «Techo al este») y **Guardar escenario** guarda los datos de
   entrada y los resultados del diseño actual. Probá otra alternativa y
   guardala también: la tabla muestra los escenarios lado a lado (equipos,
   potencia, producción, Performance Ratio, inversión, precio al cliente, VAN,
   TIR, recupero y LCOE) y marca en verde el mejor valor de cada fila.
   **Cargar y recalcular** vuelve a poner los datos de un escenario y
   recalcula dimensionamiento, simulación y economía; **Recalcular todo** hace
   lo mismo con los datos actuales. Si hay pasos con cambios sin recalcular,
   no deja guardar (las cifras no corresponderían a los datos).

   **Comparar alternativas de equipos**: sumá de dos a cuatro combinaciones de panel
   e inversor con su costo, y la app dimensiona, simula y calcula la economía
   de cada una con el resto del diseño igual. «Usar en el diseño» pasa la
   elegida al proyecto.

   **Propuesta comercial** para el cliente (HTML o PDF): precio final en
   US$ con su equivalente en pesos, ahorro en la factura y años de recupero,
   equipos y garantías, impacto ambiental (CO₂ evitado) y condiciones
   (validez, forma de pago, plazo, qué incluye y qué no). El precio es el
   costo del paso Economía × (1 + **margen**); el cliente no ve el desglose
   de costos, y el recupero se calcula con el precio de venta y compra al
   contado. Necesita la economía calculada y al día. Margen, condiciones y
   garantías se guardan con el proyecto.

   **Datos de la empresa…** abre la ficha con nombre, dirección, teléfono,
   correo, web, CUIT, profesional y matrícula, y el logo propio. Valen para
   todos los proyectos y aparecen en la propuesta y en la memoria técnica.

### Tipos de instalación

El tipo se elige al crear el proyecto y cambia qué pide el paso **Dimensionamiento**:

| Tipo | Qué dimensiona | Parámetros propios |
|---|---|---|
| Residencial | Paneles por cobertura del consumo o por potencia objetivo; suma inversores si hace falta | Criterio, relación DC/AC máxima, orientación |
| C&I | Igual, repartido en varios inversores | Criterio, potencia objetivo, orientación |
| Utility-scale | Planta por potencia objetivo con mesas, filas, GCR y seguidores | Montaje, paneles por mesa, medidas, GCR |
| Aislado | Arreglo por el mes más desfavorable y banco de baterías por autonomía | Batería, días de autonomía, orientación |
| Híbrido | Como residencial (cobertura o potencia objetivo) más banco de baterías | Criterio, batería, horas de autonomía, orientación |

En todos los tipos, los strings se arman con la configuración que menos
paneles agrega por encima del objetivo (todos los strings del mismo largo)
y la relación DC/AC se mide contra la potencia AC nominal del inversor.

- **Seguidores** (utility-scale): se simulan con su geometría real, el de
  1 eje horizontal norte-sur con ±60° y retroceso (backtracking) según el GCR
  y el de 2 ejes apuntando al sol; la ganancia sobre la estructura fija
  depende del sitio y figura en las notas. El inversor recorta en su
  potencia nominal igual que con estructura fija. Si las medidas de la mesa
  no alcanzan para sus paneles, se avisa (la superficie de terreno quedaría
  subestimada).
- **Aislados**: la orientación óptima es la que maximiza el **mes de menor
  sol** (el que dimensiona el arreglo): queda más inclinada que la óptima
  anual y el arreglo necesario es menor.

La simulación despacha la batería hora a hora (híbrido y aislado) y el
balance muestra autoconsumo, excedente y consumo sin abastecer.

### Curva de carga de un medidor

En Consumo → "Curva de medidor" se importa un CSV de fecha y hora con kW o
kWh (cualquier resolución de 1 hora o menos; hay plantilla). Se calcula un
perfil típico 12 meses × 24 horas que reemplaza al perfil genérico.

### Economía con tarifa real

- **Tarifa**: precio del kWh, cargo fijo mensual, un segundo tramo de precio
  por consumo mensual e impuestos. "Estimar de las facturas" separa el cargo
  fijo del precio variable por mínimos cuadrados (3 o más facturas).
- El ahorro se calcula mes a mes (factura sin solar menos factura con solar):
  el cargo fijo no se ahorra y los kWh del tramo caro se desplazan primero.
- **Net metering** arrastra créditos de un mes al siguiente y compensa como
  máximo el consumo (los créditos que sobran al final del año no se pagan);
  **net billing** paga el excedente al precio de inyección.
- **Reemplazo de inversores**: año opcional en que se reponen; entra en el
  flujo de caja y en el LCOE y se informa en los supuestos de la memoria.
- **Financiamiento**: pago inicial, tasa y plazo del crédito; también el
  crecimiento anual del consumo, la vida útil y las pérdidas (tildar
  "Pérdidas del sistema" en Simulación).
- **Sistemas aislados**: no hay red, así que no se pide esquema de excedentes
  ni precio de inyección. El precio del kWh es lo que cuesta hoy esa energía
  por otro medio (grupo electrógeno, por ejemplo) y el ahorro es el de los kWh
  que el sistema llega a abastecer.
- Con balance horario, el cuadro "Comparación de esquemas de excedentes"
  muestra VAN, TIR, payback y LCOE de los tres esquemas.

### Gráficos, tablas y reportes

Cada paso muestra sus resultados en tablas y gráficos (unifilar, layout,
consumo vs. producción, día típico, mapa de calor mes × hora, destino de la
energía, CAPEX, flujo de caja acumulado). La memoria técnica los incluye,
indica la fuente de los datos climáticos y la fecha de emisión, y se exporta
a **HTML** o **PDF** directamente desde el paso Reporte.

## Clima

Muestra, para la ubicación del proyecto abierto, la irradiación (GHI, DNI,
DHI), las horas sol pico, la temperatura y el viento: resumen anual,
gráficos mensuales, día típico por estación, mapas por mes y hora, y una
tabla mensual exportable a CSV. Los datos se descargan de PVGIS al abrir la
pestaña (hace falta conexión) salvo que ya los haya bajado el diálogo del
proyecto o Diseño; "Actualizar datos" los vuelve a bajar y Diseño usa los
nuevos en el próximo dimensionamiento.

## Catálogo

Explorá todos los paneles e inversores (base CEC + propios) con buscador,
filtros por marca, tecnología y rangos de potencia, tensiones, corrientes,
eficiencia y dimensiones; tocá el título de una columna para ordenar y
elegí una fila para ver su ficha completa. Baterías, estructuras y
electrodomésticos tienen los mismos filtros. Los componentes propios se
cargan en las pestañas "Mis paneles" / "Mis inversores". La base CEC que
trae pvlib no incluye paneles de más de ~510 W: para los modelos actuales
cargá el panel propio con los datos de su ficha técnica.

Al cargar un **inversor propio** se pide la **eficiencia** de la ficha
(europea o ponderada, p. ej. 97 %), no la "potencia FV máxima de entrada":
el modelo necesita la potencia DC con la que el inversor entrega su
potencia AC nominal, y se calcula como potencia AC / eficiencia.

## Respaldo

En **Proyectos → Exportar base…** se guarda todo el trabajo en un solo `.zip`:
clientes, proyectos (con sus facturas y curvas), versiones de diseño y catálogo
propio. Es la forma de hacer una copia de seguridad o de pasar a otra
computadora. **Importar base…** agrega lo que no existe y, si lo elegís,
reemplaza lo que ya existe con la versión del respaldo; lo que no está en el
respaldo no se toca.

Los datos de la empresa y los supuestos del asistente no van en ese archivo.
Todo está en la carpeta `%USERPROFILE%\.ingroma_solar`: copiarla entera, con la
app cerrada, también sirve de respaldo.

## Actualizaciones

Por ahora no hay actualización automática: para pasar a una versión nueva,
hay que descargar el instalador correspondiente y volver a instalar (pisa
la versión anterior, no toca la base de datos de proyectos).

## Problemas frecuentes

- **"No se pudo descargar clima de PVGIS"**: no hay conexión a internet o
  PVGIS no está disponible en ese momento. La app sigue funcionando con una
  estimación de cielo despejado: sirve para una idea preliminar, pero
  sobrestima la producción (no hay nubes) y queda advertida en la memoria.
  Cuando vuelva la conexión, usá «Actualizar datos» en la pestaña Clima y
  volvé a dimensionar.
- **La ventana no abre / se cierra sola**: revisá que Windows no esté
  bloqueando el ejecutable (SmartScreen). Click derecho → Propiedades →
  Desbloquear, si aparece esa opción.
