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

1. **Catálogo**: buscá un panel (por ejemplo, escribí el nombre de un
   fabricante) y elegilo de la lista; hacé lo mismo con el inversor.
   La búsqueda recorre miles de modelos reales (bases CEC/Sandia).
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
