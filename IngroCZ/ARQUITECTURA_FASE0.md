# Fase 0 — Arquitectura (propuesta para validación)
**Proyecto:** Herramienta de cálculo y verificación de correas C y Z conformadas en frío — CIRSOC 303-2009
**Autor:** Matías Rossetto (INGROMA)
**Estado:** PROPUESTA — requiere validación explícita antes de pasar a Fase 1

> **Estado de implementación (actualizado 2026-10-07).** Este documento es la propuesta original de la Fase 0; el árbol de módulos de abajo NO coincide del todo con el código actual:
> - **No implementados** (previstos acá): `dsm.py`, `verif_distorsional.py` (DSM, AISI S100 Ap.1), `propiedades_efectivas.py`, `servicio.py`. El único método implementado es el de **ancho efectivo** (CIRSOC 303 Cap. B/C), que es el normativo; la ruta DSM complementaria no existe, por lo que ningún reporte trae el resultado "DSM — no normativo" que describe la regla de abajo. Decisión de alcance pendiente: implementarlo o dar de baja esa parte del diseño.
> - **Existen y no figuran en el árbol:** `analisis_correa.py`, `app.py` (interfaz Tkinter), `catalogo.py`, `entrada.py`, `informe_pdf.py`, `proyecto.py`, `seccion_efectiva.py`, `seccion_efectiva_debil.py`, `seleccion_catalogo.py`, `torsion_seccion.py`, `ui_dibujos.py`, `unidades.py`, `verif_flecha.py`.
> - `io_excel.py`: ver su docstring (vía alternativa, ya no es la interfaz principal).

---

## Regla arquitectónica no negociable (recordatorio)
- **Ancho efectivo (CIRSOC 303 Cap. B/C) = método gobernante/vinculante.** Define si el perfil verifica.
- **DSM (AISI S100 Ap.1) = complementario/comparativo.** Se calcula en paralelo, se reporta aparte y etiquetado "no normativo en Argentina". Nunca se combina ni decide la verificación.
- Cada verificación con ambas rutas devuelve **dos resultados separados y etiquetados**.
- Dos planos de solicitaciones que **nunca se mezclan**: SERVICIO (sin mayorar → flecha) vs MAYORADAS (combinaciones → resistencia).
- Cada función de cálculo cita en su docstring el artículo/capítulo (CIRSOC 303 / 101-2025 / 102-2025 / 103 / AISI S100 Ap.1).

---

## Punto 1 — Modelo de dominio (clases / estructuras de datos)

```
# --- Cargas (IDÉNTICO a Ingroma Fundar) ---
# Unidades: Ton y Ton·m.  Signo: Rz(-)=compresión, Rz(+)=tracción/levantamiento.
HipotesisDeCarga        # tipo(D|W|L|Lr|S|E|...), nombre, Rx, Ry, Rz, Mx, My, Mz
Combinacion             # nombre, plano(servicio|mayorada), factores:{hip->coef}
                        #   (mismo generador automático de combinaciones que Fundar)
EstadoDeCarga           # resultado de una combinación aplicada, propagado al modelo
                        #   de correa. MAPEO (confirmado): carga distribuida sobre la
                        #   correa = valor_hipótesis × separación_entre_correas.
                        #   Rz → carga transversal a la cubierta (proyectada s/ pendiente).

# --- Geometría del sistema ---
GeometriaPortico        # separacion_porticos(=luz), separacion_correas(=ancho
                        #   tributario), n_tillas, condicion_apoyo(simple|continua)
Solape                  # apoyo_id, longitud  (Z continua; independiente por apoyo)

# --- Perfil ---
Acero                   # Fy, Fu, E, G, nu
PerfilCZ                # tipo(C|Z), h, b_ala, d_labio, angulo_labio, t, r_doblado, acero
PropiedadesBrutas       # A, Ix, Iy, Sx, Sy, rx, ry, x0, y0, Cw, J, ...
PropiedadesEfectivas    # A_ef, Ix_ef, Sx_ef, ... (dependen de la tensión → iterativo)
PropiedadesDSM          # Pcrl, Pcrd, Mcrl, Mcrd (cargas/momentos críticos elásticos)

# --- Resultados ---
ResultadoVerificacion   # nombre, articulo, plano, demanda, capacidad, ratio,
                        #   verifica(bool), metodo(NORMATIVO|DSM), notas
Reporte                 # colección ordenada de ResultadoVerificacion + metadatos
```

> **Ingreso de cargas idéntico a Ingroma Fundar** (confirmado por el usuario):
> tabla con `Tipo` (desplegable: D, W, …) · `Nombre` · `Rx Ry Rz Mx My Mz`, en Ton y Ton·m,
> con `Rz(-)=compresión` / `Rz(+)=tracción/levantamiento`, y el mismo bloque de
> **Combinaciones** debajo. Este convenio de signos es el del **ingreso de cargas (global)**
> y NO debe confundirse con el convenio de **ejes locales del perfil** del Punto 3;
> ambos coexisten y se documentan por separado. Pendiente: ver el código de Fundar para
> replicar nombres de campos y el generador de combinaciones al detalle.

---

## Punto 2 — Estructura de módulos y firmas (sin implementación)

```
ingrocz/
├── dominio.py                 # las dataclasses de arriba
├── materiales.py              # aceros normalizados (Fy, Fu, E, G)
├── geometria_seccion.py       # propiedades BRUTAS del perfil C/Z
├── ancho_efectivo.py          # Cap. B — iterativo (B.2.1, B.2.3, B.3.1, B.4.2)
├── propiedades_efectivas.py   # ensambla la sección efectiva a partir de Cap. B
├── dsm.py                     # AISI Ap.1 — Pcrl/Pcrd/Mcrl/Mcrd (complementario)
├── cargas.py                  # hipótesis + generación de combinaciones (serv/may)
├── verif_flexion.py           # C.3.1.1 (arriostrada), C.3.1.4 (factor R)
├── verif_ltb.py               # C.3.1.2 pandeo lateral-torsional (AMBOS sentidos)
├── verif_distorsional.py      # pandeo distorsional (DSM/Schafer, complementario)
├── verif_corte.py             # C.3.2.1
├── verif_interacciones.py     # C.3.3 (M-V), C.3.5 (M-aplastamiento), C.5.2 (N-M)
├── verif_aplastamiento.py     # C.3.4.1 (web crippling)
├── viga_continua.py           # motor de análisis (ver Punto 4)
├── servicio.py                # flecha con cargas sin mayorar
├── io_excel.py                # lectura de planilla de entrada / escritura de reporte
└── main.py                    # orquestador

ejemplos_validacion/           # casos de "Ejemplos de Aplicación CIRSOC-303"
tests/                         # tests unitarios contra ejemplos resueltos
```

### Firmas representativas (contrato, sin cuerpo)
```python
def ancho_efectivo_rigidizado(w, t, f, k=4.0, E, Fy) -> float: ...        # B.2.1
def ancho_efectivo_alma_variable(...) -> float: ...                        # B.2.3
def rigidizador_borde(b, d, t, f, E) -> tuple[Ia, efectividad]: ...        # B.4.2
def propiedades_efectivas(perfil, f_compresion) -> PropiedadesEfectivas: ...# iterativo
def momento_nominal_arriostrado(perfil, Se) -> ResultadoVerificacion: ...  # C.3.1.1
def momento_nominal_ltb(perfil, Lu, Cb, sentido) -> ResultadoVerificacion: ...# C.3.1.2
def resistencia_corte(perfil, Fy) -> ResultadoVerificacion: ...            # C.3.2.1
def resolver_viga_continua(geometria, tramos_inercia, carga) -> DiagramaMV: ...
```

---

## Punto 3 — Convención de ejes y signos (definida una sola vez)

- **x** = eje longitudinal de la correa (dirección de la luz entre pórticos).
- **y** = eje FUERTE de flexión (mayor inercia). La flexión por cargas perpendiculares
  a la cubierta (gravedad y viento) actúa alrededor de este eje. → `Ix`, `Sx`, `Mx`.
- **z** = eje débil (menor inercia). → `Iy`, `Sy`, `My`.
- **Alto de alma `h`** medido en el plano de la cubierta según la inclinación real;
  para la componente de flexión se proyecta según pendiente de techo (a definir en carga).

**Signos de carga (crítico para pandeo lateral-torsional):**
- **Gravedad (+):** carga hacia el techo → **ala superior comprimida**, restringida por
  la cubierta (chapa). Aplica factor R (C.3.1.4) si es *through-fastened*.
- **Succión de viento (−):** levantamiento → **ala inferior comprimida y libre**
  (no arriostrada por la chapa). Caso normalmente gobernante de LTB.

> El módulo `verif_ltb.py` **siempre** evalúa los dos sentidos; nunca se asume uno solo.

---

## Punto 4 — Motor de viga continua (DECISIÓN DE MAYOR IMPACTO)

**Recomendación: método MATRICIAL de rigidez con inercia variable por tramos.**

Motivos:
- El solape en Z continua crea **zonas de doble espesor → inercia distinta** en tramos
  cortos junto a cada apoyo. Los coeficientes de tabla suponen sección constante y no
  representan esto.
- Permite mallar cada luz en subtramos: zona de solape (I doble), zona normal (I simple),
  y ubicar nodos en los apoyos y donde haga falta.
- Escala a N tramos, apoyos y condiciones (simple vs continua) con el mismo código.
- Es auditable: se ven las matrices de rigidez elemento por elemento.

**Alcance del motor:** elemento viga 2D (flexión en el plano fuerte), inercia constante
por elemento, apoyos como restricciones; los solapes se modelan subdividiendo el elemento.
Las *tillas* definen `Lu` y son apoyo de la correa SOLO en el plano débil (el de la
cubierta): ahí el motor las agrega como apoyos simples. En el plano fuerte no son apoyo.

Alternativa descartada: coeficientes de tabla (sólo válidos para inercia constante y
configuraciones estándar; inviables con solape de doble espesor).

---

## Pendientes que necesito de vos antes de Fase 1
1. **Modelo de datos de "Ingroma Fundar"** (hipótesis + combinaciones) para replicar campos.
2. **"Ejemplos de Aplicación del Reglamento CIRSOC-303"** (documento de casos resueltos) para validar cada bloque.
3. Validación explícita de estos 4 puntos.
