# CLAUDE.md — Ingrohydra

Contexto del proyecto para retomar el trabajo desde Claude Code.

## Que es

Software de escritorio en Python para el **calculo y diseno de instalaciones
pluviales, hidraulicas y de mecanica de los fluidos**. Pertenece a la familia
Ingro (misma linea que **IngroWind**) y replica su formato visual y su
arquitectura, con la idea de integrar todas las herramientas en un unico
sistema a futuro.

La logica de calculo proviene de la planilla `PC - Pluvial.xlsx` (raiz del
proyecto), que contiene tres hojas: canaletas/canales (Manning, 3 secciones),
conductales (red de canos por tramos) y datos de referencia.

## Como trabajar en este proyecto (instrucciones del usuario)

- Trabajar como desarrollador de software experimentado.
- Tener claros los **fundamentos de la mecanica de los fluidos** antes de
  implementar; cada formula debe poder rastrearse a su fuente.
- Mantener el proyecto **ordenado** y **coherente con IngroWind** (mismo
  formato visual y convenciones).
- Idioma de trabajo: espanol.

## Como ejecutar

```bash
python -m ui.app               # interfaz PRINCIPAL (PySide6, look INGROMA; la que abre el shell)
python main.py                 # interfaz Tkinter ORIGINAL (gui/, en retiro)
python -m pytest tests/ -q     # corre los tests
```

Requisitos: Python >= 3.9. La interfaz principal necesita el extra `ui`
(`pip install -e ".[ui]"`, agrega PySide6). El nucleo de calculo no tiene
dependencias externas; `tkinter` solo hace falta para la interfaz vieja `gui/`.

## Arquitectura

```
ingrohydra/                 Paquete de calculo (core sin dependencias externas)
├── datos/                  Tablas de referencia (un modulo por tabla)
│   ├── manning.py          Coeficientes de Manning por material
│   ├── viscosidad.py       Viscosidades cinematicas de fluidos
│   ├── rugosidad.py        Rugosidad absoluta de tuberias (para flujo a presion)
│   ├── intensidad_lluvia.py  Intensidad I [mm/h] de diseno por localidad (IDF, T=10 anos)
│   └── bajantes.py         Diametros comerciales de bajante PVC (nominal->interno)
├── core/                   Motor de calculo
│   ├── manning.py          Ecuacion de Manning: Q = (1/n).A.R^(2/3).S^(1/2)
│   ├── lluvia.py           Aporte pluvial: intensidad [mm/h] -> caudal [m3/s]
│   ├── cubierta.py         Area de influencia desde la geometria del techo
│   ├── bajante.py          Capacidad de bajante vertical (flujo anular, Wyly-Eaton)
│   └── conductal.py        Cano pluvial a seccion llena (A=pi.d2/4, R=d/4) + racional
├── procedimientos/
│   ├── canales.py          Canales abiertos: rectangular, trapezoidal, circular
│   ├── bajantes.py         Dimensionado de bajantes por tramo (una bajada por tramo)
│   └── conductales.py      Red pluvial por tramos (Sta acumulada, cotas, costos)
└── reporte/
    ├── memoria.py          Memoria de calculo de canales (segmentos etiquetados)
    ├── memoria_bajantes.py Memoria de calculo de bajantes
    ├── memoria_conductales.py Memoria de calculo de la red de conductales
    ├── word.py             Exportacion de memorias a Word (.docx; python-docx opcional)
    └── mathmarkup.py       Marcado matematico (\frac, ^{}, _{}, \sqrt) puro:
                            parse() + to_plain() + to_runs() (sin tkinter)

gui/app.py                  Ventana Tkinter (panel de datos + Notebook) — interfaz ORIGINAL, EN RETIRO
                             (la interfaz principal es `ui/`; `gui/` se conserva solo hasta confirmar paridad)
gui/widgets.py              Fabricas de controles reutilizables (campo, combo, tabla)
gui/memoria_view.py         Render de la memoria (tags + Canvas de formulas)
gui/panel_conductales.py    Pestana autonoma de la red de conductales
gui/mathtext.py             Render del marcado matematico en un Canvas
gui/diagrama.py             Esquemas en vivo (captacion + seccion del canal)

ui/app.py                   Interfaz PySide6 PRINCIPAL ("look INGROMA", ver pyproject.toml), EN PARALELO
                             con `gui/` (que se retirara) — reimplementa el mismo flujo (paneles, diagrama,
                             memoria, export Word) en Qt/QPainter en vez de Tkinter/Canvas.
                             Entry point propio: `ingrohydra-ui` (pyproject.toml). NO
                             reemplaza a `gui/` todavia: ambas coexisten y hay que revisar
                             las dos si se corrige un bug de calculo/dibujo compartido
                             (p.ej. `ui/widgets/diagrama.py` duplica `gui/diagrama.py`).
ui/widgets/diagrama.py       Version PySide6/QPainter de gui/diagrama.py (misma logica de dibujo)
ui/pages/                    Paginas de la ventana principal Qt

main.py                      Punto de entrada de gui/app.py (interfaz Tkinter, en retiro)
tests/                        pytest (validado contra la planilla de origen)
PC - Pluvial.xlsx             Planilla de origen con la logica de calculo
```

**Convencion GUI (a partir de v0.2)**: los helpers de controles viven en
`gui/widgets.py` (funciones libres: `campo`, `combo`, `combo_buscable`,
`tabla_bajantes`, `sin_acentos`) y el render de memoria en `gui/memoria_view.py`
(`texto`, `configurar_tags`, `render_memoria`, `MEM_BG`, `MATH_ESTILO`). **Cada
modulo nuevo = un panel propio** (como `gui/panel_conductales.py`), para que
`gui/app.py` no vuelva a crecer sin control.

### Uso como libreria

```python
from ingrohydra.procedimientos import canales
from ingrohydra.core import lluvia

ap  = lluvia.aporte(intensidad_mmh=200, area_m2=304)      # caudal a evacuar
res = canales.rectangular(base=0.48, tirante=0.07,
                          pendiente=0.005, n=0.016)        # capacidad del canal
ok  = canales.verificar(res.caudal, ap.caudal_m3s / 2)     # 2 tramos
```

## Fundamentos de calculo (resumen)

- **Manning** (canales y conductos): `Q = (1/n)·A·R^(2/3)·S^(1/2)`, con
  `R = A/P`. Sistema metrico (coeficiente 1.0).
- **Geometria de secciones**:
  - Rectangular: `A = b·y`, `P = b + 2y`. La hidraulica solo depende de `b` e
    `y`. La geometria constructiva de la canaleta admite paredes de distinta
    altura (`altura_izq`, `altura_der`) y pestanas de fijacion (`pestana_izq`,
    `pestana_der`). Desarrollo de chapa a plegar:
    `D = pestana_izq + altura_izq + b + altura_der + pestana_der`.
    **En la GUI el tirante NO se ingresa**: la altura de la pared es la
    profundidad total disponible y el factor de capacidad fija hasta que
    fraccion de esa altura llega el agua en diseno:
    `y = factor · min(altura_izq, altura_der)`. El resto es revancha
    (`min(altura) − y`). Con 50% el agua ocupa la mitad de la canaleta. El
    caudal se calcula a ese tirante (NO se vuelve a multiplicar Q por el
    factor). El nucleo (`canales.rectangular`) sigue aceptando `tirante`
    explicito con `factor` como multiplicador de Q (asi lo validan los tests
    contra la planilla); la logica tirante = factor·altura vive en la GUI, que
    llama al nucleo con `factor=1.0` y guarda el factor de diseno en
    `detalle['factor_capacidad']` para la memoria.
  - Trapezoidal: `A = (b + Z·y)·y`, `P = b + 2y·sqrt(1+Z^2)` (Z = talud H:1V).
    **En la GUI el tirante NO se ingresa** (misma logica que el rectangular):
    se ingresan base `b`, ancho superior `T` (medido al borde, a la altura
    total) y `altura` del canal. El talud se **deriva de la geometria total**:
    `Z = ((T − b) / 2) / altura`, y el tirante de diseno es `y = factor·altura`
    (el resto es revancha). Q se calcula a ese tirante llamando al nucleo
    `canales.trapezoidal(b, y, Z, ...)` con `factor=1.0` (NO se vuelve a
    multiplicar Q). La GUI guarda `factor_capacidad` y `altura` en `detalle`
    para la memoria, y distingue el ancho superior total (`T` ingresado) del
    ancho a nivel de agua (`b + 2·Z·y`, que el nucleo deja en
    `ancho_superior`). Se muestran Z y el tirante de diseno en vivo. El nucleo
    (`canales.trapezoidal` y `trapezoidal_por_ancho`) sigue aceptando `tirante`
    explicito con `factor` como multiplicador de Q (asi lo validan los tests).
  - Circular: con angulo mojado `theta = 2·acos(1 - 2·(y/D))`,
    `A = (theta - sin theta)·D^2/8`, `P = theta·D/2`.
- **Aporte pluvial**: `i = I/60` [lts/(min·m2)], `Q = i·A·C`, a m3/s dividiendo
  por 60000. `C` = coeficiente de escurrimiento (1.0 por defecto).
- **Bajantes verticales** (`core/bajante.py`): NO se calculan con Manning a
  seccion llena. Una bajante vertical trabaja en **flujo anular** (pelicula de
  agua contra la pared, aire al centro), asi que se dimensiona con la ecuacion
  de **Wyly-Eaton** (EN 12056-3):
  `Q_RWP = 2.5e-4 · k_B^(-1/6) · d^(8/3) · f^(5/3)` [lts/s], con `d` y `k_B`
  (rugosidad) en mm. El **factor de llenado `f = a/A`** se ingresa a mano; la
  norma recomienda `f = 0.33` (recta) o `0.20` (con quiebres/offsets), y la GUI
  muestra ambas como guia (`bajante.FACTORES_RECOMENDADOS`). `k_B = 0.25 mm`
  por defecto (PVC). Cada tramo de canaleta = una bajada
  (`procedimientos.bajantes.dimensionar_tramos` elige el menor diametro
  comercial que evacua el caudal del tramo). Fuente: HR Wallingford SR 620,
  ec. 10.1/10.2, Tabla 8. **Ojo**: el exponente de `k_B` es **-1/6** (mas
  rugoso => menos capacidad); el PDF escaneado de la guia perdio el signo, se
  confirmo porque solo asi la ec. 10.1 se reduce a la 10.2 simplificada.
- **Conductales** (`core/conductal.py`, `procedimientos/conductales.py`): red de
  caneria pluvial enterrada, calculada **a seccion llena** (NO flujo anular): un
  cano lleno de diametro `d` tiene `A = pi·d^2/4`, `P = pi·d`, `R = d/4`. La red
  se recorre tramo a tramo **acumulando** la superficie de evacuacion aguas
  abajo (`Sta`), y en cada tramo se compara la capacidad Manning
  `Qc = cantidad·V·A` con el caudal a evacuar por metodo racional
  `Qbi = Sta·I/(1000·3600)` [m3/s]. La **eficiencia** `Ef = Qc/Qbi` (>=1
  verifica). Cotas del invert: `Cf = Ci − S·L`; si un tramo no trae `Ci` se
  encadena con el `Cf` del anterior. **Tapada** al inicio `t = Cp − Ci − d`
  (ojo: la planilla rotula `t = Cp − Cf`, pero el valor real reproducido es
  `Cp − Ci − d` = `Δs − d`). El diametro puede fijarse o elegirse **automatico**
  (menor comercial que verifica, `seleccionar_diametro`). `resumen_costos`
  computa longitud y costo por diametro con precios de referencia editables
  (`datos/conductales.py`). Validado contra la hoja "Conductuales" (Ef, cotas,
  tapada y **costo total $14250**). Fuente: `PC - Pluvial.xlsx`.
- **Exportacion a Word** (`reporte/word.py`): arma un `.docx` a partir de los
  mismos segmentos de memoria (canal + bajantes + conductales, con salto de
  pagina entre modulos). Las ecuaciones se escriben con super/subindices reales
  (`mathmarkup.to_runs`, que devuelve tramos `(texto, "" | "sup" | "sub")`), las
  secciones con sombreado y los datos alineados en fuente monoespaciada.
  `python-docx` es **dependencia opcional** (`word.DISPONIBLE`): si falta, la
  GUI avisa y el resto sigue funcionando. Para exportar se guardan los segmentos
  (`App._seg_canal`, `App._seg_baj`, `PanelConductales.memoria_segmentos`).
- **Area de influencia** (dos modos, selector en la GUI):
  1. *Area directa*: se ingresa el area que descarga en la canaleta; sin
     tramos (`n_tramos = 1`).
  2. *Medidas de faldon* (`core/cubierta.py`): `largo`, `ancho` y `n_tramos`.
     `A_faldon = largo·ancho`, `A_por_tramo = A_faldon / n_tramos`; cada
     tramo = una bajada.
- **Factor de capacidad**: se ingresa como **porcentaje** (capacidad util);
  50% ⇒ factor de seguridad = 2; 100% = sin reduccion. **En la GUI el campo
  vive en "Geometria de la seccion"** (no en los parametros hidraulicos),
  porque en rectangular y trapezoidal define el tirante de diseno.
  - *Rectangular y trapezoidal*: define el **tirante de diseno** como fraccion
    de la altura (`y = factor · altura`), y Q se calcula a ese tirante. Se
    dibuja el agua a ese nivel y la revancha por encima.
  - *Circular*: el llenado (`y/D`) se ingresa directo, asi que el factor actua
    como **multiplicador de Q** en `manning.caudal` (reduccion de capacidad por
    seguridad). La planilla original aplicaba 0.5 al rectangular.

## Estado actual

- **Modulo de canales COMPLETO** (3 secciones) + aporte pluvial + memoria de
  texto + GUI. Validados contra los tres ejemplos resueltos de la planilla
  (rectangular, trapezoidal, circular).
- **Modulo de bajantes verticales COMPLETO**: capacidad por flujo anular
  (Wyly-Eaton), seleccion del diametro comercial de PVC por tramo, factor de
  llenado manual con recomendaciones, memoria de calculo propia
  (`reporte/memoria_bajantes.py`) y pestana "Bajantes" en la GUI (tabla por
  tramo en vivo + memoria). Validado contra la Tabla 8 de EN 12056-3 (Ø100 mm ->
  10.7 l/s). La memoria de bajantes se anexa al .txt exportado.
- **Modulo de conductales COMPLETO**: red pluvial por tramos (metodo racional +
  Manning a seccion llena), superficie acumulada, seleccion automatica o fija
  de diametro, encadenado de cotas, tapada, verificacion por eficiencia y
  computo de costo por diametro. Pestana "Conductales" propia
  (`gui/panel_conductales.py`, tabla por tramo + resumen de costos + memoria).
  Validado contra la hoja "Conductuales" de la planilla.
- **Exportacion a Word (.docx) COMPLETA**: `reporte/word.py` con super/subindices
  reales; boton "Exportar memoria (Word .docx)" en la GUI. python-docx opcional.
- **GUI modularizada (v0.2)**: `gui/app.py` adelgazado; los helpers de controles
  pasaron a `gui/widgets.py` y el render de memoria a `gui/memoria_view.py`;
  cada modulo nuevo es un panel propio (`gui/panel_conductales.py`).
- **Empaquetado**: `pyproject.toml` (setuptools) con script `ingrohydra` y
  extras `[word]` / `[dev]`. `python -m build` genera wheel + sdist.
- **Memoria de calculo con desarrollo completo**: cada magnitud se documenta
  como formula -> sustitucion -> resultado, con notas de justificacion. Los
  valores usan **hasta 3 decimales** (`memoria.num`). Las ecuaciones y unidades
  se escriben con marcado matematico (`ingrohydra/reporte/mathmarkup.py`) y en
  la GUI se dibujan como **notacion matematica real** (fracciones con numerador
  sobre denominador, superindices y subindices) en Canvas embebidos
  (`gui/mathtext.py`, fuente serif "Cambria" italica). La exportacion a .txt
  convierte el marcado a texto plano (`mathmarkup.to_plain`), por eso se guarda
  `App._memoria_txt` (los Canvas embebidos no se pueden releer del widget).
- **Area de influencia por dos modos** (directa / medidas de faldon), con
  selector en la GUI y esquema de captacion en vivo.
- **Canaleta rectangular con geometria constructiva**: paredes de distinta
  altura + pestanas de fijacion, con el desarrollo de chapa desglosado en la
  memoria y en el esquema de la seccion.
- **Manning n por material**: al elegir un material del combo, n toma su valor
  tabulado y el campo queda de **solo lectura**; solo se edita a mano eligiendo
  "Personalizado" (`MATERIAL_PERSONALIZADO` en `gui/app.py`).
- **Aprovechamiento de chapa**: la chapa comercial viene de `1.22 m` de ancho.
  El desarrollo `D` deberia ser un submultiplo (`1.22/N`: 0.61, 0.406, 0.305,
  ...). Si no modula, se muestra un **aviso** (en el esquema y en la memoria)
  con el ancho sugerido mas proximo. Ver `canales.aprovecha_chapa` y
  `canales.submultiplos_chapa`.
- **Intensidad de lluvia por localidad**: combo **buscable** "Localidad" en
  "Aporte pluvial" (se tipea para filtrar, sin distinguir mayusculas/acentos)
  que, al elegir una ciudad, carga la intensidad de diseno `I` tabulada
  (curvas IDF, `T=10` anos, duracion 10 min que gobierna cubiertas; se adopta
  el extremo superior del rango como valor conservador) y deja el campo de solo
  lectura; con "Personalizado" se habilita la carga manual (mismo patron que el
  Manning n por material). Datos en `datos/intensidad_lluvia.py`: **las 24
  capitales** (23 provincias + CABA) mas ciudades relevantes (Rosario, Mar del
  Plata, Comodoro Rivadavia, Bahia Blanca, Bariloche, Concordia, Rio Cuarto).
  Cada registro trae la bandera `estimado`: los 13 valores de la tabla de
  referencia (fuentes INA/DNV/SMN) van con `estimado=False`; las ciudades
  agregadas por analogia climatica regional van con `estimado=True` y la
  **memoria las marca explicitamente** como valor a verificar contra la IDF
  local. El combo buscable se implementa con `App._combo_buscable`
  (filtra + despliega) y `_sin_acentos` en `gui/app.py`.
- Datos de referencia cargados (Manning, viscosidades, rugosidades).

## Hoja de ruta (pendiente)

1. **Conducciones a presion**: perdidas de carga (Darcy-Weisbach, diagrama de
   Moody). Ya estan los datos de rugosidad y viscosidad en `datos/`.
2. **Integracion con la familia Ingro** (sistema unico).
3. **Vinculacion con GitHub** (control de versiones) una vez terminada la
   herramienta.

Ya implementados (antes pendientes): **Conductales** (red pluvial por tramos,
validada contra la hoja "Conductuales") y **Exportacion a Word** (.docx, con
super/subindices reales).

## Convenciones y notas tecnicas

- **Una tabla de referencia = un modulo** en `ingrohydra/datos/`, con la fuente
  citada en el docstring.
- **Nucleo sin dependencias externas**; solo la libreria estandar.
- Al agregar un procedimiento, agregar su test y, si hay un ejemplo resuelto en
  la planilla, fijarlo como test de validacion.
- El angulo mojado de la seccion circular se **deriva** del grado de llenado
  y/D (no se pide por separado), para garantizar consistencia fisica.
```
