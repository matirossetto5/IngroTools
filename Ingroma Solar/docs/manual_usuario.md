# Manual de usuario — Ingroma Solar

## 1. Instalación

1. Ejecutá `IngromaSolar-Setup-<versión>.exe`.
2. Seguí el asistente (podés elegir crear un acceso directo en el Escritorio).
3. Al finalizar, la app queda disponible en el menú Inicio como **Ingroma Solar**.

La primera vez que se abre, crea automáticamente una base de datos local en:

```
%USERPROFILE%\.ingroma_solar\ingroma_solar.db
```

Ahí se guardan todos los proyectos, clientes y versiones de diseño. Para
hacer una copia de seguridad, alcanza con copiar ese archivo.

## 2. Flujo de trabajo

La app tiene dos pestañas: **Proyectos** y **Diseño**.

### 2.1 Crear un proyecto

En la pestaña **Proyectos**:

1. Click en **Nuevo proyecto**.
2. Completá el nombre del proyecto, el cliente (opcional) y el tipo de
   instalación.
3. Cargá los datos del sitio: nombre, latitud, longitud, altitud y país.
   La latitud/longitud se pueden obtener de Google Maps (click derecho
   sobre el punto → copiar coordenadas).
4. Aceptá. El proyecto queda guardado y aparece en la lista.

Desde la lista podés **Abrir en Diseño**, **Eliminar** o **Actualizar** la
vista.

### 2.2 Diseñar (caso residencial)

Al abrir un proyecto se pasa automáticamente a la pestaña **Diseño**. El
flujo tiene 5 pasos, de arriba hacia abajo:

1. **Catálogo**: la lista de paneles e inversores aparece completa apenas
   abrís el paso y se acota sola mientras escribís (modelo o marca) o
   filtrás por marca y potencia; debajo se ven las características del
   equipo elegido. Recorre miles de modelos reales (bases CEC/Sandia) más
   los propios.
2. **Consumo y cobertura**: cargá el consumo anual estimado del cliente
   (kWh/año) y qué fracción de ese consumo debe cubrir la instalación
   (por ejemplo, 0.8 = 80%). El consumo se puede cargar de tres formas:
   - **Total anual**: un número directo.
   - **Facturas**: cargá cada factura con su período (mensual, bimestral o
     personalizado), kWh e importe, o importá un CSV (hay una plantilla en
     el botón "Guardar plantilla CSV"; acepta `desde;hasta;kwh;importe;
     kwh_inyectados`, o una columna `mes` como `2025-03`). Las facturas
     bimestrales se reparten entre los meses por días. Con un año completo
     se obtiene el consumo mensual real (estacionalidad) y el precio medio
     de la energía; con menos de un año, los meses faltantes se completan
     con el promedio diario y se avisa. Se guardan en el proyecto.
   - **Electrodomésticos**: suma de potencia x horas de uso.

   El **perfil horario** elige cómo se reparte el consumo dentro del día y
   afecta el autoconsumo estimado. Después de simular, el paso Simulación
   muestra el balance mensual consumo/producción, el autoconsumo, la
   autosuficiencia y la energía comprada y exportada; la economía usa ese
   autoconsumo. En Economía, "Tomar de las facturas" copia el precio medio
   $/kWh (incluye cargos fijos e impuestos: ajustalo si hace falta).
3. Botón **1. Calcular dimensionamiento**: calcula cuántos paneles hacen
   falta, cómo se arman los strings, y la orientación óptima. Si hay
   conexión a internet, descarga datos climáticos reales de PVGIS; si no,
   usa una estimación de cielo despejado (se indica en los resultados).
4. Botón **2. Simular producción**: corre la simulación hora a hora
   (modelo de un diodo + pérdidas del sistema) y muestra la producción
   anual esperada y el Performance Ratio.
5. Completá los **parámetros económicos** (costos, tarifa, tasa de
   descuento) y usá el botón **3. Calcular economía** para ver VAN, TIR,
   payback y LCOE.
6. Botón **4. Chequear normativa**: corre el checklist de cumplimiento
   normativo (Argentina, por ahora) sobre el diseño actual.
7. Botón **5. Generar reporte HTML**: arma la memoria técnica completa
   (diagramas, fichas técnicas, producción, economía, normativa, cómputo y
   presupuesto) y la abre en el navegador. Desde ahí, **Imprimir → Guardar
   como PDF** genera el PDF final.
8. **Guardar versión**: guarda una foto del diseño actual (potencia,
   producción, VAN, TIR, etc.) asociada al proyecto, para poder comparar
   con diseños posteriores.

### 2.3 Alcance actual

Esta primera versión de la interfaz cubre de punta a punta el caso
**residencial on-grid**. Comercial/industrial, utility-scale y
aislado/off-grid ya están completamente calculados en el motor (podés
usarlos por Python directamente, ver `README.md`), pero todavía no tienen
su propia pantalla — se van a agregar siguiendo el mismo patrón.

## 3. Actualizaciones

Por ahora no hay actualización automática: para pasar a una versión nueva,
hay que descargar el instalador correspondiente y volver a instalar (pisa
la versión anterior, no toca la base de datos de proyectos). Un mecanismo
de actualización automática queda pendiente para cuando haya un canal de
distribución (fase de comercialización, etapa 13 del roadmap).

## 4. Problemas frecuentes

- **"No se pudo descargar clima de PVGIS"**: no hay conexión a internet o
  PVGIS no está disponible en ese momento. La app sigue funcionando con una
  estimación de cielo despejado (menos precisa, pero utilizable para un
  presupuesto preliminar).
- **La ventana no abre / se cierra sola**: revisá que Windows no esté
  bloqueando el ejecutable (SmartScreen). Click derecho → Propiedades →
  Desbloquear, si aparece esa opción.


## Pestaña Clima

Muestra, para la ubicación del proyecto abierto, la irradiación (GHI, DNI,
DHI), las horas sol pico, la temperatura y el viento: resumen anual,
gráficos mensuales, día típico por estación, mapas por mes y hora, y una
tabla mensual exportable a CSV. Los datos se descargan de PVGIS al abrir la
pestaña (hace falta conexión); "Actualizar datos" los vuelve a bajar.

## Pestaña Catálogo

Explorá todos los paneles e inversores (base CEC + propios) con buscador,
filtros por marca, tecnología y rangos de potencia, tensiones, corrientes,
eficiencia y dimensiones; tocá el título de una columna para ordenar y
elegí una fila para ver su ficha completa. Baterías, estructuras y
electrodomésticos tienen los mismos filtros. Los componentes propios se
cargan en las pestañas "Mis paneles" / "Mis inversores". La base CEC que
trae pvlib no incluye paneles de más de ~510 W: para los modelos actuales
cargá el panel propio con los datos de su ficha técnica.

## Tipos de instalación

El tipo se elige al crear el proyecto y cambia qué pide el paso **Dimensionamiento**:

| Tipo | Qué dimensiona | Parámetros propios |
|---|---|---|
| Residencial | Paneles por cobertura del consumo; suma inversores si hace falta | Relación DC/AC máxima |
| C&I | Igual, o una potencia objetivo (kWp), repartida en varios inversores | Potencia objetivo |
| Utility-scale | Planta por potencia objetivo con mesas, filas, GCR y seguidores | Montaje, paneles por mesa, medidas, GCR |
| Aislado | Arreglo por el mes más desfavorable y banco de baterías por autonomía | Batería, días de autonomía |
| Híbrido | Como residencial más banco de baterías | Batería, horas de autonomía |

La simulación despacha la batería hora a hora (híbrido y aislado) y el
balance muestra autoconsumo, excedente y consumo sin abastecer.

## Economía con tarifa real

- **Tarifa**: precio del kWh, cargo fijo mensual, un segundo tramo de precio
  por consumo mensual e impuestos. "Estimar de las facturas" separa el cargo
  fijo del precio variable por mínimos cuadrados (3 o más facturas).
- El ahorro se calcula mes a mes (factura sin solar menos factura con solar):
  el cargo fijo no se ahorra y los kWh del tramo caro se desplazan primero.
- **Net metering** arrastra créditos de un mes al siguiente; **net billing**
  paga el excedente al precio de inyección.
- **Financiamiento**: pago inicial, tasa y plazo del crédito; también el
  crecimiento anual del consumo, la vida útil y las pérdidas (tildar
  "Pérdidas del sistema" en Simulación).
- Con balance horario, el cuadro "Comparación de esquemas de excedentes"
  muestra VAN, TIR, payback y LCOE de los tres esquemas.

## Curva de carga de un medidor

En Consumo → "Curva de medidor" se importa un CSV de fecha y hora con kW o
kWh (cualquier resolución de 1 hora o menos; hay plantilla). Se calcula un
perfil típico 12 meses × 24 horas que reemplaza al perfil genérico.

## Viento sobre los paneles (CIRSOC 102-25)

En Normativa, cargá la velocidad básica V del mapa del reglamento, el tipo
de montaje, la exposición y la geometría. Se calcula la presión de succión
con el núcleo de Ingrowind (la velocidad se pasa también a la verificación
de la estructura). Es una estimación: no incluye la parte dinámica del
Art. 4.5.5 y debe validarla un ingeniero matriculado.

## Gráficos, tablas y reportes

Cada paso muestra sus resultados en tablas y gráficos (unifilar, layout,
consumo vs. producción, día típico, mapa de calor mes × hora, destino de la
energía, CAPEX, flujo de caja acumulado). La memoria técnica los incluye y
se exporta a **HTML** o **PDF** directamente desde el paso Reporte.

## Respaldo de la base de datos

En Proyectos: **Exportar base…** guarda clientes, proyectos (con sus
facturas y curvas), versiones de diseño y catálogo propio en un `.zip`.
**Importar base…** agrega lo que no existe y, si lo elegís, reemplaza lo que
ya existe con la versión del respaldo.
