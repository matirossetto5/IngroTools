[← Índice](../../ESTADO_PROYECTO.md)

# 6. Correcciones encontradas contra el prompt original

Estas son diferencias reales entre lo que decía el resumen del prompt de arranque
y lo que dice el reglamento. Quedan documentadas acá porque son fáciles de volver
a asumir mal si se repite el resumen de memoria en vez de volver a verificar:

1. **GCpi no está en el Art. 1.10** (clasificación cualitativa de cerramiento),
   sino en el **Art. 1.11 / Tabla 1.11-1** (valores numéricos). Son artículos
   distintos.
2. **La Categoría de Riesgo se define en el Art. 1.14** (Tabla 1.14-1), no en el
   1.5 (el 1.5 solo *consume* esa categoría para elegir el mapa de velocidad).
3. **Mapeo de mapas de velocidad** (esto sí coincidía con el prompt, confirmado
   literal): Categoría II → Fig. 1.5-1A; III y IV → Fig. 1.5-1B; I → Fig. 1.5-1C.
4. **La fórmula de ensamblado final NO es `p = q·G·Cp − qh·(±GCpi)`** como decía
   el resumen del prompt, sino `p = q·G·Cp − qi·(GCpi)` (Art. 2.4.1), donde `qi`
   es `qh` para edificios cerrados y para presión interna negativa en
   parcialmente cerrados/abiertos, pero es **`qz` evaluada a la altura de la
   abertura más alta** para la presión interna **positiva** en edificios
   parcialmente cerrados/abiertos (cambio explícito de la edición 2025 respecto
   de 2005, explicado en el comentario C 2.4.1: usar qh ahí daba hasta 59% de
   sobreconservadurismo en su propio ejemplo).
5. **Kz tope 2,41** (no 2,01 de 2005) — esto coincidía con el prompt, confirmado.
6. **El quiebre de tabla de Cp de cubierta (Fig. 2.4-1) está en θ=10°, no en 7°**
   como decía el prompt. El "7°" corresponde al campo de validez del Método
   Simplificado (Art. 2.5.2, Parte 2 del Cap. 2 — un procedimiento distinto, no
   implementado). "27°" no aparece en ninguna tabla de SPRFV verificada.
7. **Tabla 1.11-1 tiene 4 clasificaciones de cerramiento** (abierto,
   parcialmente abierto, parcialmente cerrado, cerrado), no 3 como decía la
   lista de entradas del prompt ("cerrado / parcialmente cerrado / abierto").
8. **B y L (Art. 1.3) no son medidas fijas del edificio**: B="dimensión normal
   al viento", L="dimensión paralela al viento", y como el SPRFV se calcula para
   las 2 direcciones normales (Art. 2.4.6), B y L se intercambian entre
   direcciones. Esto afecta a todo lo que use B/L: G/Gf (Bloque 1c) y Cp de
   pared (Bloque 1e). Se resolvió con `PlantaEdificio` (dimensiones físicas
   fijas) + `geometria_para_direccion()` en `tipos.py`, usado en el ensamblado
   (Bloque 1f).
9. En la Fig. 1.8-1 (Kzt) hay una **inconsistencia real dentro del propio
   reglamento**: la tabla genérica de K1 dice en su Nota 4 "usar para cualquier
   exposición", pero sus valores en realidad coinciden solo con Exposición C de
   la tabla de parámetros (que sí discrimina B/C/D). Se optó por usar siempre la
   fórmula con el cociente específico de la exposición (más preciso), documentado
   como decisión de criterio en `topografia.py`.
