[← Índice](../../ESTADO_PROYECTO.md)

# 7. Convenciones adoptadas

- Todo el código y los docstrings en español, nombres de variables/funciones en
  español (`calcular_kz`, `obtener_gcpi`, etc.), salvo símbolos que son notación
  estándar del reglamento (`Kz`, `Cp`, `GCpi`, etc., usados tal cual en
  comentarios/nombres cuando no generan ambigüedad).
- Cada función pública cita artículo/tabla/figura exacta en su docstring.
- Cuando el reglamento da dos valores de Cp para un mismo punto (succión/presión,
  Nota 3 de Fig. 2.4-1), se devuelven ambos (`CasosCp`), nunca se descarta uno.
- Cuando hay una decisión de modelado que el reglamento no especifica con un
  algoritmo formal (p. ej. interpolación de tablas con signos mixtos), se
  documenta explícitamente en el docstring del módulo como "FLAG" o "supuesto",
  no se resuelve en silencio.
- Los tests, donde es posible, reproducen un ejemplo resuelto del propio
  reglamento (el caso más fuerte: Bloque 1c reproduce la Tabla C 1.9-1 completa,
  con coincidencia exacta en G=0,818 y Gf=1,162). Donde no hay ejemplo resuelto,
  se transcriben puntos tabulados exactos (sin interpolar) como caso base, y se
  agregan tests de interpolación/casos límite por separado.
- Sin dependencias gráficas ni de UI en `viento102/edificio_sprfv/`.
