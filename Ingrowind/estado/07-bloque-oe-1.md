# Bloque OE-1: Otras Estructuras, SPRFV — Art. 4.5.1 (Cap. 4) — terminado

> Parte de [`ESTADO_PROYECTO.md`](../ESTADO_PROYECTO.md) (sección 5).

Fuente: Cap. 4, Art. 4.5.1 "Estructuras y equipamientos ubicados sobre
techos de edificios", Ecs. (4.5-2) Fh y (4.5-3) Fv (pág. Cap.4-104/105
del PDF). Paquete nuevo `viento102/otras_estructuras/` (primer artículo
de "otras estructuras" del Art. 4.5 — resto de 4.5.2 a 4.5.5 pendiente).
Tests en `test_bloque_oe1.py` (12).

- A diferencia de casi todo el Cap. 4/5, este artículo **no trae tabla
  ni figura propia**: son dos expresiones cerradas con reducción
  lineal de (GCr) — 1,9→1,0 (lateral, Fh) y 1,5→1,0 (vertical, Fv) — a
  medida que el área del equipamiento (Af/Ar) crece de `0,1·B·h`
  (o `0,1·B·L`) hasta el área total del edificio (`B·h` o `B·L`).
- **Resuelve la dependencia pendiente marcada en
  `edificio_cr/parte4_accesorios.py`** (Art. 5.8 de C&R: las funciones
  `calcular_presion_pared_equipo_sobre_techo` /
  `calcular_presion_cubierta_equipo_sobre_techo` reciben Ff/Fv como
  parámetro porque este Art. 4.5.1 no estaba implementado). Se
  actualizaron los docstrings de esas dos funciones para apuntar a
  `otras_estructuras.equipos_techo.calcular_fuerza_lateral` /
  `calcular_fuerza_vertical` en vez de marcarlo como "fuera de
  alcance".
- Fuera de este bloque: el punto de aplicación de Fh (altura sobre el
  techo >= centroide de Af, mencionado en el artículo) no se deriva
  automáticamente — es responsabilidad de quien ensambla el cálculo,
  mismo criterio que el resto del proyecto para geometría derivada.

> Interfaz y runner: ver `08-bloque-oe-2.md` (pestaña «Otras estructuras»).
