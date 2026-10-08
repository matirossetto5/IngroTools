# Estado del proyecto — Núcleo de cálculo SPRFV Edificio (CIRSOC 102-25)

> Este documento existe para que un chat nuevo (sin memoria de las conversaciones
> anteriores) pueda retomar el trabajo sin perder contexto. Cada bloque se trabaja
> en un chat separado; **al arrancar un chat nuevo, leer primero este archivo
> completo**, y después el archivo/módulo del bloque puntual que toque.

## 1. Qué es esto

Herramienta propia de cálculo de cargas de viento según el **Reglamento Argentino
de Acción del Viento sobre las Construcciones CIRSOC 102, edición julio 2025**,
para uso interno de INGROMA / Solana SRL. Inspirada en el alcance funcional de
Zonda/ZondaPro (que resuelve lo mismo para CIRSOC 102-2005) pero desarrollada
desde cero.

El proyecto completo cubre tres tipologías — **Edificio (SPRFV + C&R)**, **Cartel**
y **Cubierta Aislada** — con arquitectura por capas (núcleo de cálculo → directores
geométricos → escena 3D → GUI PySide6 → reportes). **Lo único implementado hasta
ahora es el núcleo de cálculo del SPRFV de Edificios**, Bloques 1a-1f (ver abajo).
El resto (C&R, Cartel, Cubierta Aislada, GUI, 3D, reportes) todavía no se empezó.

## 2. Archivos clave

| Archivo | Qué es |
|---|---|
| `PROMPT_edificio_SPRFV_CIRSOC102-2025.md` | Especificación original de este bloque (pipeline, requisitos no negociables, orden de validación por bloques). Sigue vigente como contrato de trabajo. |
| `Reglamento-CIRSOC-102-25.pdf` | **Fuente de verdad normativa única.** Nunca asumir un valor de memoria ni tomarlo de un resumen sin verificarlo contra este PDF. |
| `CIRSOC INPRES 102 - Acción del Viento sobre Construcciones.pdf` | Edición anterior (2005/INPRES), no usar como fuente — solo por si hace falta comparar. |
| `ESTADO_PROYECTO.md` | Este archivo. |
| `viento102/` | Paquete Python del núcleo de cálculo. |
| `viento102/edificio_sprfv/` | Módulos del SPRFV de Edificio (Bloques 1a-1f). |
| `viento102/tests/test_bloque_1a.py` … `test_bloque_1f.py` | Tests, uno por bloque, cada uno citando el artículo/tabla del reglamento contra el que se verificó. |
| `main_qt.py`, `ui/` | **Interfaz nueva (PySide6)**: `python main_qt.py`. `ui/pages/edificio_page.py` (SPRFV de Edificio: formulario, vista de la nave, esquema de presiones, memoria + PDF), `ui/modelo_edificio.py` (lectura del formulario, sin Qt), `ui/reglamento.py` (mapa de viento del PDF), `ui/widgets/` (canvas matplotlib, visor del reporte). `ui/pages/cr_edificio_page.py` + `ui/modelo_cr.py` (C&R de Edificio, Parte 1, h ≤ 20 m: tabla de presiones por zona y área tributaria + memoria + PDF), `ui/widgets/formulario.py` (campos y bloque «viento y terreno» compartidos). `ui/pages/cartel_page.py` + `ui/modelo_cartel.py` (cartel libre lleno, Art. 4.4.1: fuerzas casos A/B/C, esquema en elevación `reportes/visual_cartel.py`, memoria + PDF). `ui/pages/cubierta_aislada_page.py` + `ui/modelo_cubierta_aislada.py` (cubierta aislada: SPRFV Art. 2.4.3 + C&R Art. 5.5, esquema `reportes/visual_cubierta_aislada.py`). `ui/pages/paneles_solares_page.py` + `ui/modelo_paneles.py` (paneles solares: techo inclinado Art. 4.5.3/5.11, paralelos al techo Art. 4.5.4, sobre terreno Art. 4.5.5; los campos cambian con la modalidad). `ui/pages/silos_tanques_page.py` + `ui/modelo_silos.py` (silos y tanques cilíndricos verticales: SPRFV Art. 4.5.2 + C&R Art. 5.10, aislado/agrupado/intermedio). `ui/pages/otras_estructuras_page.py` + `ui/modelo_otras.py` + `ui/widgets/tabla_secciones.py` (accesorios sobre edificios: equipos sobre techo, parapetos, voladizos, aleros adosados). Una pestaña por tipología con núcleo; hoy las siete: Edificio SPRFV, C&R de Edificio, Cartel, Cubierta aislada, Paneles solares, Silos y tanques y Otras estructuras. Tests: `ui/test_*_page.py`. El shell lanza esta. |
| `main.py` | Punto de entrada de la GUI Tkinter heredada (`gui/gui_edificio.py`), a retirar cuando se confirme la Qt. |
| `gui/gui_edificio.py` | Ventana gráfica (tkinter) del runner de SPRFV de Edificio. Reemplaza a `gui/interactivo.py` como forma normal de uso -- ver nota al final de la sección 9. |
| `gui/interactivo.py` | Modo interactivo por consola (pregunta-respuesta). Se mantiene para uso desde terminal / scripting, pero `Calcular_Edificio.bat` ahora abre la GUI en vez de esto. |
| `gui/ejecutar_edificio_cr.py` | Runner (sin Qt) de C&R de Edificio, Parte 1: orquesta `viento102/edificio_cr` (qh, `a`, GCp por zona/área, GCpi, Ec. 5.3-1, piso Art. 5.2.2) y arma la memoria de texto. Tests: `gui/test_ejecutar_edificio_cr.py`. Sin interfaz todavía: h > 20 m (Parte 2) y las cubiertas escalonada, 2 aguas múltiple, diente de sierra, cúpula y abovedada. |
| `gui/ejecutar_cartel.py` | Runner (sin Qt) de cartel libre lleno / pared libre llena: qh a z = h, Cf (casos A/B y franjas del C), reducciones de las Notas 1, 2 y 3, F = qh·G·Cf·As y memoria de texto. Tests: `gui/test_ejecutar_cartel.py`. Sin aplicar: reducción por esquina de retorno (marca «*»); Art. 4.4.2 (adosado) remite a paredes del Cap. 5. Convención B/s/h y Kd = 0,85 por verificar contra el PDF. |
| `gui/ejecutar_cubierta_aislada.py` | Runner (sin Qt) de cubierta aislada (vertiente única, dos aguas, diedro negativo): qh, `a`, SPRFV (casos A/B, CNW/CNL y franjas del viento paralelo) y C&R (zonas 1-3 por banda de área), con la aplicabilidad del Art. 5.5.1. Tests: `gui/test_ejecutar_cubierta_aislada.py`. Sin incluir Art. 2.4.3.1 (cenefas/parapetos y fricción, θ ≤ 5°). Convención L/B y significado de «con bloqueo» por verificar contra el PDF. |
| `gui/ejecutar_paneles_solares.py` | Runner (sin Qt) de paneles solares en tres modalidades (`techo_inclinado`, `techo_paralelo`, `terreno`): qh, GCrn/GCp, γp/γc/γE/E/γa, y para terreno las 9 condiciones del Art. 4.5.5.1 + Fn y Mc estáticos. Tests: `gui/test_ejecutar_paneles_solares.py`. **Terreno: solo término estático (Fig. 4.5-11 dinámica no implementada) → Fn y Mc subestimados, se avisa siempre.** Paralelos: GCp vía `ejecutar_edificio_cr.zonas_cubierta` (h ≤ 20 m). Por verificar: significado de WL/WS y de h en Fig. 4.5-9 / z de qh, y Kd. |
| `gui/ejecutar_silos_tanques.py` | Runner (sin Qt) de silos y tanques: qh, qz a C + H/2, SPRFV (pared, techo, fondo) y C&R (paredes, cubiertas, fondo, abierto arriba, empuje total), con aislado / agrupado / intermedio (en intermedio se informan ambos casos; SPRFV pared y techo además interpolados en s). Tests: `gui/test_ejecutar_silos_tanques.py`. Decisiones marcadas como aviso: GCpi = 0 en silos cerrados; pared aislada con la tabla de la Fig. 5.10-1 (la fórmula 5.10-2/3/4 no coincide, se muestra al lado); interpolación en s sobre la fuerza/Cp finales. |
| `gui/ejecutar_otras_estructuras.py`, `gui/tablas_resultado.py` | Runner (sin Qt) de accesorios: equipos sobre techo (Art. 4.5.1 + 5.8 + aviso 4.8), parapetos (2.4.5 + 5.6), voladizos (5.7; SPRFV 2.4.4 opcional si se da Cp superior) y aleros adosados (5.9, con la interpolación 20 < h < 30). `tablas_resultado.py` = secciones tabulares genéricas (también las usa silos). Tests: `gui/test_ejecutar_otras_estructuras.py`. El C&R de parapetos y voladizos solo con h ≤ 20 m; chimeneas, carteles abiertos, entramados y torres (Figs. 4.5-1 a 4.5-3) NO están en el núcleo. |
| `gui/ejecutar_edificio_sprfv.py` | Runner/CLI que arma el pipeline sobre `viento102` (`python -m gui.ejecutar_edificio_sprfv`); lo usan tanto `gui_edificio.py` como `interactivo.py`. |
| `reportes/memoria_pdf.py`, `reportes/visual_edificio.py` | Exportación a PDF y dibujos (matplotlib) de la memoria de cálculo, sin dependencia de tkinter. |

**Reorganización en carpetas (2026-09-24)**: separado en `viento102/` (núcleo
puro), `gui/` (entry points + runner CLI, tkinter) y `reportes/` (PDF +
dibujos), siguiendo el mismo patrón que Ingrohydra. No hubo cambios de
comportamiento, solo de ubicación/imports -- ver el `README.md` del monorepo,
sección "Próximos pasos".

El `Comparativo_CIRSOC102_2005_2025.docx` que menciona el prompt original **no
está presente como archivo local** — no se usó; toda la verificación se hizo
contra el PDF completo directamente.

## 3. Regla de trabajo (no negociable, viene del prompt original)

1. **Trazabilidad normativa**: cada función/constante cita en su docstring el
   artículo, tabla o figura exacta del CIRSOC 102-25 de la que proviene.
2. **Arquitectura antes que código**: el árbol de módulos se presentó y se validó
   antes de escribir la primera línea de cada bloque.
3. **Validación por bloques, en orden, sin avanzar sin confirmación**: 1a → 1b →
   1c → 1d → 1e → 1f (ver estado de cada uno más abajo). El plan original pedía
   trabajar así; ahora además cada bloque se trabaja en un **chat separado**.
4. **Tests con valores de referencia**: cada bloque tiene al menos un caso
   resuelto a mano o verificado contra un ejemplo del propio reglamento.
5. Sin UI ni dependencias gráficas — Python puro, dataclasses, pytest.
6. Si un valor no se pudo verificar contra el PDF, se marca explícitamente como
   pendiente — nunca se da como definitivo sin verificar.

## 4. Cómo verificar contra el PDF (importante para sesiones nuevas)

El texto plano extraído del PDF **desordena las tablas y figuras** porque el
reglamento usa un layout a dos columnas (REGLAMENTO | COMENTARIO). Varias veces
esto llevó a interpretar mal una tabla hasta que se renderizó la página como
imagen. **Regla práctica: para cualquier tabla o figura con estructura (columnas,
celdas de dos valores, fórmulas con exponentes/subíndices), renderizar la página
como imagen y leerla visualmente antes de transcribir valores** — no confiar en
la extracción de texto plano para eso.

Comando para renderizar páginas del PDF como imagen (ajustar el rango de páginas
y la carpeta de salida al `scratchpad` de la sesión activa):

```python
import fitz  # pip install pymupdf
doc = fitz.open('Reglamento-CIRSOC-102-25.pdf')
for i in range(N, M):  # 0-indexed
    pix = doc[i].get_pixmap(dpi=200)
    pix.save(f'pagina_{i+1}.png')
```

Para búsquedas de texto rápidas (ubicar en qué página está un artículo/tabla,
antes de decidir si hace falta la imagen), extraer el PDF completo a un .txt una
vez por sesión:

```python
import fitz
doc = fitz.open('Reglamento-CIRSOC-102-25.pdf')
with open('cirsoc102.txt', 'w', encoding='utf-8') as f:
    for i, p in enumerate(doc):
        f.write(f'\n===PAGE {i+1}===\n')
        f.write(p.get_text())
```

(Esto se hizo en el scratchpad de cada sesión anterior — no persiste entre
chats, hay que regenerarlo si se necesita.)

## 5. Estado por bloque

| Bloque | Contenido (Art./Fig.) | Módulo(s) | Tests | Estado |
|---|---|---|---|---|
| 1a | Velocidad básica + mapa de riesgo + direccionalidad + exposición (Arts. 1.5-1.7) | `tipos.py`, `constantes_terreno.py`, `velocidad_basica.py`, `direccionalidad.py`, `exposicion.py` | `test_bloque_1a.py` (11) | ✅ Confirmado |
| 1b | Factor topográfico Kzt (Art. 1.8) | `topografia.py` | `test_bloque_1b.py` (25) | ✅ Confirmado |
| 1c | Factor de ráfaga G/Gf (Art. 1.9) | `factor_rafaga.py` | `test_bloque_1c.py` (17) | ✅ Confirmado |
| 1d | Presión dinámica qz/qh, Tabla 1.13-1 (Art. 1.13) + Ke (Art. 1.12, sin bloque propio) | `presion_dinamica.py`, `altitud.py` | `test_bloque_1d.py` (22) | ✅ Confirmado |
| 1e | Coeficientes Cp de paredes y cubierta (Fig. 2.4-1) | `coeficientes_presion.py` | `test_bloque_1e.py` (36) | ✅ Confirmado |
| 1f | Ensamblado final por zona/dirección (Art. 2.4.1) + GCpi (Art. 1.11, sin bloque propio) + carga mínima (Art. 2.1.5) | `presion_interna.py`, `ensamblado.py`, `carga_minima.py` | `test_bloque_1f.py` (19) | ✅ Confirmado |

**Total: 130 tests, todos pasando.** Correr con:

```bash
cd viento102/..   # raíz del proyecto (donde está este archivo)
python -m pytest viento102/ -v
```

El pipeline completo (Bloques 1a-1f) está funcionalmente terminado. Lo que sigue
NO es parte de este pipeline: es el siguiente tramo del roadmap (ver sección 8).

### Detalle por bloque (un archivo por bloque, en `docs/estado/`)

- [Bloque 2: Componentes y Revestimientos (C&R) de Edificio — en curso](docs/estado/bloque_2.md)
- [Bloque 2b: Parte 2 del Cap. 5 (edificios h > 20 m) — terminado](docs/estado/bloque_2b.md)
- [Bloque 2c: Parte 4 del Cap. 5 (accesorios sobre techo) — parcial](docs/estado/bloque_2c.md)
- [Bloque 2c (cont.): Art. 5.9, aleros adosados a paredes — terminado](docs/estado/bloque_2c_cont.md)
- [Bloque CA-1: Cubierta Aislada, C&R — Art. 5.5 (Cap. 5, Parte 3) — terminado](docs/estado/bloque_ca_1.md)
- [Bloque Cartel-1: Cartel, SPRFV — Art. 4.4 (Cap. 4) — terminado](docs/estado/bloque_cartel_1.md)
- [Bloque OE-1: Otras Estructuras, SPRFV — Art. 4.5.1 (Cap. 4) — terminado](docs/estado/bloque_oe_1.md)
- [Bloque OE-2: Parapetos/voladizos SPRFV (Arts. 2.4.4/2.4.5) + carga mínima de otras estructuras (Art. 4.8) — terminado](docs/estado/bloque_oe_2.md)
- [Bloque CA-2: SPRFV de Cubierta Aislada — Art. 2.4.3 (Cap. 2) — terminado](docs/estado/bloque_ca_2.md)
- [Bloque ST-1: Silos y Tanques, SPRFV + C&R — Arts. 4.5.2 y 5.10 — terminado](docs/estado/bloque_st_1.md)
- [Bloque PS-1: Paneles solares de bajo perfil sobre techos — Art. 4.5.3 (Cap. 4) + Art. 5.11 (Cap. 5) — terminado](docs/estado/bloque_ps_1.md)
- [Bloque PS-2: cierre de "Paneles solares" — Art. 4.5.4 (Cap. 4) + Art. 4.5.5 (Cap. 4, sin parte dinámica) + Art. 5.12 (Cap. 5) — terminado](docs/estado/bloque_ps_2.md)

## 6–9. Correcciones, convenciones, alcance y plan

El código y los tests citan este documento por número de sección ("ESTADO_PROYECTO.md sección 7",
etc.). Cada una vive ahora en su propio archivo, con el mismo número:

- **Sección 6** — [Correcciones encontradas contra el prompt original](docs/estado/06_correcciones.md)
- **Sección 7** — [Convenciones adoptadas](docs/estado/07_convenciones.md)
- **Sección 8** — [Fuera de alcance / pendiente](docs/estado/08_fuera_de_alcance.md)
- **Sección 9** — [Plan de lo que falta](docs/estado/09_plan.md)
