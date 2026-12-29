# Pendientes de IngroTools

Lo que está abierto, por herramienta: datos o criterios que hay que confirmar, y mejoras propuestas. Lo que se resuelve se borra de acá; el
detalle técnico está en el README o las notas de cada carpeta.

## Para confirmar

| Herramienta | Qué | Con quién o con qué |
|---|---|---|
| Entrepisos | Cordones, pretensado, inercia y ancho de almas de las losas SHAP; f'c; resistencia nominal; adherencia de la capa sobre superficie lisa; voladizo de LH10 y LH12 serie 3 | SHAP |
| Entrepisos | Tabla N° 2 de Alcor 75, calibre 20, luces de 2,00 a 2,40 m (posible errata) | Alcor |
| Entrepisos | Fuerza de caminata P0 para pasarelas | Guía AISC DG11 |
| IngroCZ | Fórmulas contra el texto oficial del CIRSOC 303 (no se pudo consultar) y contra un ejemplo numérico resuelto | INTI-CIRSOC, manual AISI |
| Ingrowind | Valores leídos de gráficos y puntos de criterio de `ESTADO_PROYECTO.md`, sección 8; γc de paneles solares (posible errata de unidades del reglamento) | Revisor técnico |
| Ingrohydra | Intensidades de lluvia estimadas (`Ingrohydra/docs/lluvias_a_verificar.md`) | Curvas IDF locales |
| Ingrohydra | Conductales calculados con el diámetro nominal, como la planilla de referencia, y no con el interior | Criterio propio |
| Fundar, IngroCZ | Factor de viento por defecto 1,6. Con cargas del CIRSOC 102-2025 (Ingrowind) corresponde 1,0 | Criterio propio |
| Ingroma Solar | No abría desde el tablero en una máquina: falta el registro (`%TEMP%\ingroma_logs\ingroma_solar.log`) | Quien la usa |

## Mejoras propuestas

- **General.** Un mismo formato de archivo para el escritorio y la web (hoy solo Entrepisos lo tiene). Un instalador único. Apagar los sitios
  web viejos, uno por herramienta, y sus `firebase.json`.
- **Ingroma Solar.** Orientaciones distintas por entrada MPPT. Publicar un arreglo del intermediario de PVGIS, que hoy responde con error para
  ubicaciones propias (las 32 ciudades incluidas no lo usan).
- **Ingrowind.** Chimeneas, carteles abiertos y torres con la edición 2025. Comparación 2005/2025 en cubiertas curvas, silos, paneles y otras estructuras. Presión variable
  con la altura en la pared a barlovento.
- **Fundar.** Nivel freático. Verificación del momento en la junta columna-base con la armadura de espera. En bases combinadas, armadura
  transversal concentrada bajo las columnas. Plano y proyecto en la web.
- **IngroCZ.** Interacción flexión-corte por C.3.5 (b) y (c); hoy se usa (a), más conservadora.
- **Entrepisos.** Armadura negativa sobre apoyos y punzonamiento en steel deck. Criterio de rigidez para pisos de más de 9 Hz.
