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
python -m ui.app               # interfaz (PySide6, look INGROMA; la que abre el shell)
python main.py                 # idem (atajo)
python -m pytest tests/ -q     # corre los tests
```

Requisitos: Python >= 3.9. La interfaz principal necesita el extra `ui`
(`pip install -e ".[ui]"`, agrega PySide6). El nucleo de calculo no tiene
dependencias externas.

## Arquitectura

```
ingrohydra/                 Paquete de calculo (core sin dependencias externas)
├── datos/                  Tablas de referencia (un modulo por tabla): manning, viscosidad (y densidad),
│                           rugosidad, intensidad_lluvia (IDF, T=10 anos), bajantes, conductales, presion
├── core/                   Motor: manning, lluvia, cubierta, bajante (Wyly-Eaton), conductal, presion
├── procedimientos/         canales, bajantes, conductales (red por tramos), presion
├── reporte/
│   ├── memoria*.py         Memorias por pestana: listas de segmentos (`Escritor`)
│   ├── comun.py            Segmentos -> memoria del motor comun (shared/ingro_brand/memoria)
│   ├── esquemas_svg.py     Esquemas de la web (los del escritorio estan en ui/widgets/diagrama.py)
│   └── mathmarkup.py       Marcado matematico (\frac, ^{}, _{}, \sqrt)
└── web_api.py              Puerta de entrada de la version web (Pyodide): JSON -> JSON

ui/                         Escritorio (PySide6): app.py, main_window.py, pages/ (una por pestana), widgets/
web/                        Version web (React + Pyodide); lo comun a todas las webs esta en shared/web
tests/                      pytest (validado contra la planilla de origen)
PC - Pluvial.xlsx           Planilla de origen con la logica de calculo
```

**Convencion GUI**: los controles reutilizables viven en `ui/widgets/fields.py`
(`spin_float`, `spin_int`, `combo`, `combo_buscable`) y el render de memoria en
`ui/widgets/memoria_view.py`. **Cada modulo nuevo = una pagina propia** en `ui/pages/`
(recibe `identificacion=` como callable), para que `main_window.py` no crezca sin control.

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
    (`canales.trapezoidal`) sigue aceptando `tirante`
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
  computa los metros de cano por diametro (longitud x cantidad en paralelo) y,
  si el usuario carga precios, el costo. Los avisos (velocidad, tapada, saltos
  de cota o reduccion de seccion entre tramos, diametro interno justo) no
  cambian `verifica`. Validado contra la hoja "Conductuales" (Ef, cotas, tapada
  y costo total $14250 con los precios de la planilla).
- **Conducciones a presion** (`core/presion.py`): Darcy-Weisbach + Colebrook.
  Calcula la perdida con un diametro, elige el menor que cumple V y H maximas, o
  resuelve el inverso (caudal que pasa con una carga disponible). Los diametros
  de `datos/presion.py` son nominales tomados como internos.
- **Memorias**: todas pasan por el motor comun de `shared/ingro_brand/memoria`
  (pantalla, PDF, Word y texto con el mismo contenido).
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

## Criterios de la interfaz

- **Manning n por material** y **lluvia por localidad**: al elegir de la lista el
  valor queda de solo lectura; se edita a mano con "Personalizado". Las
  localidades con `estimado=True` son estimaciones por analogia regional y se
  avisan en pantalla y en la memoria.
- **Aprovechamiento de chapa** (`canales.aprovecha_chapa`): el desarrollo
  deberia ser un submultiplo de 1.22 m; si no modula se avisa.
- **Traer de Canales**: Bajantes toma la cantidad de bajadas y el caudal por
  tramo de la pestana Canales.

## Pendiente

- Presion: red de varios tramos, bombas y curva del sistema.

## Convenciones y notas tecnicas

- **Una tabla de referencia = un modulo** en `ingrohydra/datos/`, con la fuente
  citada en el docstring.
- **Nucleo sin dependencias externas**; solo la libreria estandar.
- Al agregar un procedimiento, agregar su test y, si hay un ejemplo resuelto en
  la planilla, fijarlo como test de validacion.
- El angulo mojado de la seccion circular se **deriva** del grado de llenado
  y/D (no se pide por separado), para garantizar consistencia fisica.
```
