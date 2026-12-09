# Contraste con la calculadora web «CIRSOC Viento» (2026-12-09)

Fuente analizada: `https://cirsoc-viento-piloto.onrender.com/studio`, «CIRSOC Viento · Beta 1.0», etiqueta
«102-2025 · Uso personal». Es una aplicación web cuyo cálculo vive en módulos JavaScript servidos al navegador
(`/dist/packages/calculations/src/*.js`, `/dist/packages/reports/src/*.js`). Se leyó el código fuente de esos
módulos (no se ejecutó): `index.js` (Kz, qz, Kd, Ke, G/Gf), `topography.js`, `roof.js`, `vault.js`, `dome.js`,
`enclosure.js`, `response.js`, `global-minimum.js`, `cladding*.js`, `roof-additions.js`, `silo*.js`,
`chimney.js`, `free-sign.js`, `attached-sign.js`, `isolated*.js` y la tabla de ciudades de `input-tools.js`.

Es una **segunda lectura independiente** del CIRSOC 102-25: donde coincide con Ingrowind, sube la confianza;
donde difiere, hay que releer el PDF. Lo que se tomó de la web y no se pudo releer en el PDF en esta sesión
queda marcado **«pendiente de verificar contra el PDF»** (regla 6 de `ESTADO_PROYECTO.md`).

## 1. Qué coincide (sin cambios)

| Tema | Detalle |
|---|---|
| Tabla 1.9-1 | α, zg, ᾱ, b̄, c, l̄, ε̄, zmin para B/C/D: idénticos. |
| Kz (Tabla 1.13-1) | 2,41·(max(z, 5)/zg)^(2/α), tope 2,41: idéntico. |
| Ke (Tabla 1.12-1) | e^(−0,000119·altitud): idéntico. |
| Kd edificios | 0,85 (SPRFV y C&R). |
| GCpi (Tabla 1.11-1) | 0 / ±0,18 / ±0,55 / ±0,18: idéntico (4 clasificaciones). |
| Kzt (Fig. 1.8-1) | K1/(H/Lh) por exposición (loma 1,30/1,45/1,55; escarpa 0,75/0,85/0,95; colina 0,95/1,05/1,15), γ, μ (escarpa a sotavento 4), H ≥ 20 m en B y 5 m en C/D, H/Lh ≥ 0,2, nota 2 (H/Lh > 0,5 → 0,5 y Lh = 2H). La web tomó la misma decisión que Ingrowind sobre la inconsistencia de la nota 4 (cociente por exposición). |
| G y Gf (Ecs. 1.9-6 a 1.9-16) | Mismas fórmulas, gQ = gv = 3,4, Q con (B + h). |
| na (Ecs. 1.9-2/3/4) | 8,58/h^0,8; 14,93/h^0,9; 22,86/h; condiciones h < 90 m y h < 4·Lef. |
| Cp de cubierta (Fig. 2.4-1) | Barlovento y sotavento, h/L 0,25/0,5/1, θ 10–45° y 0,01θ desde 60°: mismos valores. Una diferencia de interpretación: con h/L ≤ 0,25 y 35° < θ < 45°, la web interpola la rama negativa hacia +0,4 (trata el valor único de 45° como ambas ramas); Ingrowind interpola hacia 0 según la nota 2 («si no hay valor del mismo signo, usar 0»). Se mantiene Ingrowind (sigue la nota y es más conservador). |
| Fig. 1.5-1D (ciudades) | Las 29 ciudades y sus V coinciden exactamente. |
| C&R paredes y cubiertas 5.3-2A a 5.3-2G | Extremos y áreas de quiebre idénticos (interpolación en log A). |
| C&R vertiente única, ramas negativas | Idénticas. |
| C&R abovedada 5.3-8, zona 1 | −0,75/−1,0/−1,5 para r = 0,2/0,3/0,5. Ingrowind interpola en r; la web se niega a interpolar (lo deja como consulta). |
| Carga mínima (Art. 2.1.5) | 0,75 kN/m² pared y 0,40 kN/m² cubierta proyectadas. |

## 2. Diferencias encontradas y qué se hizo

| # | Tema | Ingrowind antes | Web | Acción |
|---|---|---|---|---|
| 1 | Aviso de V fuera de rango | Avisaba si V > 70 m/s | — | **Bug**: la propia Fig. 1.5-1D llega a 88,7 m/s (Comodoro Rivadavia) y 6 ciudades más superan 70 en Cat. III/IV, así que el aviso saltaba con valores del reglamento. Rango llevado a [30, 90]. |
| 2 | Altura sobre zg | Kz = 2,41 sin aviso | Corta el cálculo (C 1.13.1) | Aviso no bloqueante `aviso_altura_gradiente` en el SPRFV. |
| 3 | C&R vertiente única, curva positiva | 5.3-5A: +0,1 → +0,2; 5.3-5B: +0,4 → +0,5 (crecientes con A) | 5.3-5A: +0,3 → +0,2; 5.3-5B: +0,4 → +0,3 | Las dos lecturas no pueden ser ciertas a la vez, y un GCp positivo que crece con el área es atípico. Sin el PDF se adoptó la **envolvente**: 5.3-5A pasa a +0,3 → +0,2 (la de la web, mayor); 5.3-5B se deja en +0,4 → +0,5 (la propia, mayor). **Verificado en la sección 5** (5.3-5B se corrigió a +0,4 → +0,3). |
| 4 | Kd de silos y tanques | 0,85 (fila de edificios) | 1,0 (redondos), 0,95 con sistema resistente simétrico declarado | Solo se había transcripto la fila de edificios de la Tabla 1.6-1. Se adoptó 1,0 (`obtener_kd_tanque_redondo`): qz de silos sube ~18 %. Conservador aunque el PDF dijera 0,95. **Verificado en la sección 5** (pág. 45). Cartel, cubierta aislada, paneles y equipos siguen con 0,85, que coincide con la web. |

## 3. Funciones de la web incorporadas a Ingrowind

1. **Clasificación de cerramiento desde las aberturas** (`viento102/edificio_sprfv/clasificacion_cerramiento.py`,
   pestaña Edificio — SPRFV): con las áreas de aberturas de cada pared y de la cubierta, y las áreas brutas de la
   nave, aplica las definiciones del Art. 1.2/1.10. Los umbrales son abierto Ao ≥ 0,8·Ag; cerrado Ao ≤ min(0,4 m²; 0,01·Ag);
   parcialmente cerrado Ao > 1,10·Aoi, Ao > min(0,4; 0,01·Ag) y Aoi/Agi ≤ 0,20; parcialmente abierto es el residuo.
   El resultado se vuelca en el combo de clasificación. Umbrales tomados de la web (iguales a ASCE 7-22 Sec. 26.2):
   **verificados contra el PDF (sección 5)**.
2. **Factor de ráfaga elegible** (runner y pestaña SPRFV): G = 0,85 fijo (como antes, por defecto); G calculado para
   edificio rígido (Ec. 1.9-6); Gf para flexible (Ec. 1.9-10) con n1 dato o estimada por el Art. 1.9.3 y β en %.
   Como G depende de B y L, se calcula para las dos direcciones y se adopta la envolvente; la memoria muestra el
   paso a paso. Las funciones del núcleo ya estaban verificadas (Tabla C 1.9-1); lo nuevo es llevarlas a la interfaz,
   que era un pendiente de `ESTADO_PROYECTO.md` §8. Nota: para la nave por defecto (40 × 20 × 8 m, exp. C) el G
   calculado da 0,855, apenas mayor que 0,85.

## 4. Funciones de la web que quedan como ideas (no implementadas)

Ordenadas por valor estimado para Ingrowind:

1. **Cúpulas (Fig. 2.4-2) y cubiertas abovedadas (Fig. 2.4-3), SPRFV**: siguen pendientes en Ingrowind
   (`ESTADO_PROYECTO.md` §8). La web las tiene: bóveda circular con r = f/luz ≤ 0,5, viento normal: zona I
   −1,2 (r < 0,1), −1,65 + 4,5r (0,1 ≤ r ≤ 0,3), −0,3 (r > 0,3), alternativa positiva 0,105 + 1,39r en la mitad de
   barlovento de la zona I; zona II −0,75; zona III −0,5 (zonas por tercios del arco); viento paralelo: filas
   (−1,35, −0,8, −0,4) para r < 0,1 y (−1,1, −0,8, −0,4) / (−1,1, −1,0, −0,5) según r, cortes a luz/10 y luz/2.
   La cúpula es lectura gráfica (±0,025) con curvas A, B y C según f/D y hD/D. Antes de programarlo, transcribir
   las dos figuras del PDF y usar estos valores solo como control.
2. **Geometría por alero y cumbrera**: la web pide altura de alero y de cumbrera y deriva θ y h (h = alero si
   θ ≤ 10°, media si no; Art. 1.2). Ingrowind pide h y θ: evita errores de quien confunde h con el alero. También
   tiene un agua (con borde alto elegible) y cuatro aguas con θ < 10° para el SPRFV.
3. ~~**Kzt variable con z y por dirección**~~ (hecho el 2026-12-09 en el SPRFV: Kzt por dirección y a la altura de la abertura; la pared a barlovento sigue con Kzt a z = h) — la web evalúa Kzt a cada altura (K3 depende de z) y permite perfiles
   distintos por dirección, o deriva los sentidos desde la ubicación en el relieve. Ingrowind usa un Kzt único
   ingresado. Agregaría un asistente de Kzt (el núcleo `topografia.py` ya existe) a la pestaña.
4. **Carga mínima calculada** (Art. 2.1.5): la web integra 0,75/0,40 kN/m² sobre las proyecciones de pared y
   cubierta por dirección y da la fuerza; Ingrowind solo lo menciona como referencia.
5. **Chimeneas circulares** (Kd 0,95/1,0, frecuencia de un tubo empotrado según C 1.9-11), **carteles adosados**,
   **marquesinas adosadas** en C&R y **mapa de zonas de C&R** con áreas efectivas por tipo de elemento (correa,
   fijación, abertura): tipologías o vistas que Ingrowind no tiene.
6. ~~**Orientación con brújula**~~ — hecho el 2026-12-09 en el SPRFV (rumbo de la cumbrera → ejes cardinales y flecha del Norte).
7. **Trazabilidad por paso**: cada valor de la web guarda fórmula, sustitución y cita; Ingrowind lo hace en el texto
   de la memoria. No hace falta cambiarlo.

## 5. Verificación contra el PDF (2026-12-09)

Los tres puntos que habían quedado «pendientes de verificar» se releyeron en el PDF del reglamento:

- **Fig. 5.3-5A/5B (págs. 195-196):** medición de píxeles a 400 dpi. La curva positiva decrece con el área:
  +0,3 → +0,2 (5.3-5A) y **+0,4 → +0,3** (5.3-5B). La lectura propia de 5.3-5B (+0,4 → +0,5) era incorrecta y se
  corrigió; la web tenía razón. Las curvas negativas ya coincidían.
- **Tabla 1.6-1 (pág. 45):** Kd de redondas y octogonales = 1,00 (0,95 con sistema estructural no asimétrico, nota α):
  el Kd de silos queda confirmado. Cuadradas 0,90 y hexagonales 0,95 (no usadas hoy).
- **Art. 1.2 (pág. 27):** los umbrales de clasificación de cerramiento coinciden exactamente.

La sección anterior («Para el revisor técnico») queda cerrada; el resto de los valores sin verificar sigue en
`ESTADO_PROYECTO.md` y en los archivos de `estado/`.

## 6. Rediseño de la pestaña «Edificio — SPRFV» (visor 3D propio)

- **Visor 3D nuevo** (`ui/widgets/visor_3d.py`, dibujado con QPainter) sobre una escena sin Qt
  (`reportes/escena_3d.py`, con tests): proyección ortográfica, caras traseras ocultas, sombreado plano, piso con
  grilla y sombra, flechas repartidas sobre cada cara (largo ∝ |p|, con largo mínimo legible), un rótulo por zona,
  flechas tenues de las caras ocultas, flecha de viento, leyenda fría/cálida, ejes de referencia, vistas
  predefinidas y cartel con Cp, GCpi, q, qi y p al pasar el mouse. Modo «Geometría» con cotas (L, B, alero,
  cumbrera y θ) y modo «Presiones». Reemplaza los 3D de matplotlib de la pantalla (ver §7 para el PDF).
- **Formulario en secciones numeradas y plegables** (1 Geometría, 2 Viento y terreno, 3 Cerramiento con las
  aberturas plegadas, 4 Factor de ráfaga), acciones fijas al pie y clasificación de cerramiento con etiquetas
  legibles (los archivos guardados con la clave se siguen abriendo).
- **Tarjetas de resultados en vivo**: qh (con Kh, Kd, Ke), G, GCpi, presión y succión máximas.
- Pestañas: Modelo 3D · Zonas en planta (solo la planta, a todo el ancho, con la misma paleta) · Memoria de cálculo.

## 7. El mismo diseño en las demás pestañas y en el PDF

- **Edificio — C&R, Cartel, Cubierta aislada, Silos, Otras estructuras y Paneles solares** usan ahora el diseño de
  SPRFV (`ui/widgets/pagina.py`): secciones numeradas y plegables (las que dependen del modo se ocultan y la
  numeración se corre), acciones fijas al pie (Exportar PDF · Exportar texto · Restablecer), cuatro tarjetas de
  resultados en vivo y la pestaña «Modelo 3D» con selector de caso. Las tablas y pestañas de resultados anteriores
  se mantienen; la última es «Memoria de cálculo».
- **Escenas 3D por tipología** (`reportes/escenas_tipologias.py`, sin Qt): cartel (Casos A, B con la excentricidad
  y C por franjas), cubierta aislada (cada fila de CN con viento normal γ = 0°/180° y el caso paralelo por franjas),
  C&R de edificio (mapa de zonas de succión y de presión), silo (pared con p(α) de la Fig. 5.10-1, techo con las
  zonas 1/2 y la fuerza de arrastre), otras estructuras (equipo con Fh/Fv, parapeto Casos A/B, voladizo, alero) y
  paneles solares (por zona sobre techo, Fn sobre el terreno).
- **Esquemáticos (no son la figura del reglamento):** las zonas C&R se dibujan con ancho a (y el mapa solo para
  cubiertas a dos aguas; las otras formas muestran el volumen con una nota); las zonas de paneles, el voladizo y el
  alero tienen dimensiones ilustrativas. En la cubierta de vertiente única el borde alto queda a barlovento con
  γ = 0° — **verificado contra el PDF** (Fig. 2.4-4, Cap. 2-90: con γ = 0° el viento llega por el borde alto y
  CNW es la mitad alta; con γ = 180°, por el borde bajo). Se revisaron además los 56 pares CNW/CNL de su tabla
  contra el código: coinciden. La Fig. 2.4-6 (diedro negativo) es simétrica, con una sola tabla para γ = 0° y 180°.
- **PDF de todas las pestañas** (`memoria_pdf.generar_memoria_generica`): portada con los datos visibles del
  formulario y las tarjetas, una página por caso con la vista 3D (renderizada con el mismo visor) y la memoria de
  texto. El PDF de SPRFV también usa ahora el visor propio: geometría con cotas y, por dirección, la planta de
  zonas más la vista 3D de presiones.
- Silos: la tarjeta principal es la fuerza de arrastre del SPRFV (Ec. 4.5-1, la misma de la flecha del 3D) y debajo
  el empuje total de C&R Fe (Ec. 5.10-7); son dos magnitudes distintas.

## 8. Formato de las memorias PDF

Todas las memorias (SPRFV y las seis tipologías) salen con el formato de `reportes/documento_pdf.py`:

- A4 con márgenes fijos (20 mm laterales); las vistas 3D y los esquemas de planta van en hojas apaisadas.
- Carátula con el logo INGROMA, el título, los **datos de la obra** (obra, comitente, ubicación, calculista,
  revisión y fecha), los datos de entrada y los resultados principales.
- **Índice** con números de página, enlaces a cada página y marcadores en el panel lateral del visor de PDF
  (con PyMuPDF). Entran las secciones numeradas del reporte de texto.
- Membrete en cada hoja (logo, título de la memoria, obra y comitente) y pie con «INGROMA · Ingrowind»,
  revisión, fecha y «Página n de N». Metadatos del archivo: título, autor (el calculista), asunto.
- El reporte de texto ya no se sale del margen: las líneas largas se cortan con sangría, y un título de sección
  nunca queda solo al pie de una hoja. Cierra con «Alcance y limitaciones».
- Al exportar se piden los datos de la obra en un diálogo que recuerda los últimos valores.
