# Plataforma INGROMA

Monorepo que reúne las herramientas de cálculo de INGROMA (Solar, Hydra,
Wind, Fundar, CZ) bajo una única plataforma con marca común, manteniendo
cada herramienta como un módulo independiente: se actualiza, se rompe o se
arregla sin afectar a las demás.

```
IngroTools/
├── shell/                 # Ventana de inicio INGROMA: tablero de módulos
│   ├── main.py             # python shell/main.py
│   └── ingro_shell/
├── shared/
│   └── ingro_brand/        # Marca compartida: ícono, isologo, QSS, FlowLayout
├── Ingroma Solar/          # Módulo — PySide6, ya con el look de plataforma
├── Ingrohydra/             # Módulo — PySide6 (ui/)
├── Ingrowind/               # Módulo — PySide6 (ui/); la Tkinter vieja se retiró
├── Ingroma-Fundar-main/     # Módulo — PySide6 (Tkinter heredada en fundar/ui/)
├── IngroCZ/                 # Módulo — Tkinter (pendiente)
└── Ingroma-Losetas-Pretensadas-main/  # Módulo — web empaquetada (Vite + React) en ventana Qt local
```

## Cómo funciona

El shell (`shell/main.py`) es una ventana INGROMA con un tablero de tarjetas,
una por herramienta. Al hacer clic en "Abrir", lanza esa herramienta como
**proceso aparte**, en su propia carpeta y con su propio intérprete (su
`.venv` si lo tiene, o el `python` del sistema si no) — así una herramienta
nunca puede romper a otra por una dependencia o un paquete con el mismo
nombre (`engine`, `ui`, `core` se repiten entre módulos).

```bash
cd shell
python main.py            # o el python del venv de tu elección con PySide6
```

Antes de lanzar un módulo, el shell verifica con el intérprete de ese módulo
que estén instaladas sus dependencias (`requires` en `shell/ingro_shell/modules.py`)
y, si falta algo, muestra qué instalar. La salida de error de cada módulo queda
en `%TEMP%\ingroma_logs\<módulo>.log` (botón "Ver registro" en la tarjeta), y si
el módulo se cierra con error al arrancar se muestra ese registro. Una tarjeta
muestra "● En ejecución" y no permite abrir dos veces el mismo módulo.

## Tests

```bash
python -m pytest -q shell/tests                       # shell
cd "Ingroma Solar" && python -m pytest -q             # cada módulo, desde su carpeta
```

GitHub Actions (`.github/workflows/tests.yml`) corre un job por módulo; ver el
estado de cada uno por separado en el PR. Terceros incluidos: `THIRD_PARTY.md`.

## Marca compartida (`shared/ingro_brand`)

Ícono, isologo y hoja de estilos (`style.qss`) de la plataforma viven acá,
no en cada módulo. Hoy los usa el shell; a medida que cada herramienta se
migre de Tkinter a PySide6, importa `ingro_brand` en vez de tener su propia
copia de estos archivos, para que un cambio de paleta o de logo se propague
a toda la plataforma con un solo commit.

`Ingroma Solar` ya usa esta marca compartida (`ui/__init__.py` agrega
`shared/` al `sys.path`; `ui/branding.py` solo re-exporta; el empaquetado
`packaging/ingroma_solar.spec` incluye `ingro_brand` y sus assets).

## Estado de cada módulo

| Módulo | UI | Estado |
|---|---|---|
| Ingroma Solar | PySide6 | Con el look de plataforma (marca, tema). Viento sobre paneles: usa el núcleo CIRSOC 102-25 de Ingrowind (`engine/structural/wind_cirsoc102.py`) |
| Ingrohydra | PySide6 (`ui/`) | Con el look de plataforma. La interfaz Tkinter vieja (`gui/`) se retiró (paridad confirmada; sigue en el historial de git) |
| Ingrowind | PySide6 (`ui/`) | Pestañas «Edificio — SPRFV», «Edificio — C&R» (Partes 1 y 2, todas las formas de cubierta), «Cartel», «Cubierta aislada», «Silos y tanques», «Paneles solares» y «Otras estructuras» en PySide6 (`ui/`, `python run_ui_qt.py`) con el look de plataforma; una pestaña por tipología con núcleo (`viento102/`). `python main.py` o `python run_ui_qt.py`. La ventana Tkinter anterior se retiró (paridad confirmada; sigue en el historial de git) |
| Ingroma Fundar | PySide6 (Tkinter heredada) | Migrada: «Cargas» (con esquema), «Geometría y datos» (con esquemas), «Vista 3D», «Cómputos» e «Informe» (+PDF/Word) ya en PySide6 con estado compartido (`fundar/ui_pyside/`, `python run_ui_qt.py`); más bases combinadas y gestión de proyectos (plano de replanteo incluido): la UI PySide6 está completa y es la que abre el shell; la Tkinter (`fundar/ui/`, `python run_ui.py`) queda hasta decidir su retiro |
| IngroCZ | Tkinter | Funciona, visual propio. Se corrigió una dependencia invertida (`informe_pdf.py` importaba de la GUI) |
| Losetas Pretensadas | Web (Vite + React) empaquetada | App de escritorio: `run_local.py` abre la UI ya compilada (`www/`) en una ventana Qt (QtWebEngine, de PySide6). Sin navegador, sin Node.js ni internet para usarla. Para modificar la UI: `npm install && npm run build` (regenera `www/`). El asistente IA necesita internet y `GEMINI_API_KEY` en `.env.local` |

### Ingrohydra (`ui/`)

Migración completa de las 3 pestañas (Canales, Bajantes, Conductales) a
PySide6, más la pestaña nueva "Presión" (Darcy-Weisbach), reusando el núcleo
de cálculo (`ingrohydra/core`, `datos`, `procedimientos`, `reporte`). La memoria de cálculo
(fórmula → sustitución → resultado) se renderiza como HTML enriquecido
(`ui/widgets/mathview.py` traduce el marcado de `reporte.mathmarkup` a
superíndices/subíndices/fracciones reales), en vez del Canvas de Tkinter
original. Requiere el extra `ui` (`pip install -e ".[ui]"`, agrega
PySide6). La interfaz Tkinter original (`gui/`) se retiró tras confirmar
paridad (cálculo en vivo, derivados, identificación compartida, memoria
completa); sigue en el historial de git.

**Esquemas en vivo migrados** (`ui/widgets/diagrama.py`): sección del canal
(rectangular/trapezoidal/circular), esquema de captación (techo ->
canaleta) y perfil longitudinal de conductales, portados de Canvas de
Tkinter a `QPainter` (API `mostrar()`/`limpiar()`).

### Ingroma Fundar (`fundar/ui_pyside/`)

Migración en curso, pestaña por pestaña (la app Tkinter tiene ~4600 líneas
de UI, mucho más grande que Ingrohydra) — ver
`Ingroma-Fundar-main/ESTADO_MIGRACION_PYSIDE6.md` para el detalle y el
orden pendiente. Por ahora:

- **"Cargas" migrada** (`fundar/ui_pyside/pages/cargas_page.py`):
  coeficientes de combinación, alta/edición de hipótesis de carga y
  combinaciones generadas, calculando con el motor real
  (`fundar.ui.controlador`, sin cambios). Usa `campos_por_defecto()` para
  el resto de los datos de la fundación hasta que se migre "Geometría y
  datos".
- Las otras 4 pestañas (Geometría y datos, Vista 3D, Cómputos, Informe)
  son placeholders; siguen disponibles completas en la Tkinter
  (`python run_ui.py`). Probar la nueva: `python run_ui_qt.py`.
- No se renombró `fundar/ui/` (Tkinter) a `gui/` para igualar el patrón de
  Ingrohydra, porque rompería los tests `test_ui_*.py` existentes — la UI
  nueva vive en `fundar/ui_pyside/` en su lugar.

## Próximos pasos

1. Migrar **Ingrowind** a PySide6, ahora que ya está separado en carpetas
   (`viento102/` núcleo, `gui/` entry points + runner, `reportes/` PDF y
   dibujos — mismo patrón que Ingrohydra). IngroCZ e Ingrowind quedan
   resueltos en este punto.
2. Seguir migrando **Ingroma Fundar** a PySide6, pestaña por pestaña (ver
   `Ingroma-Fundar-main/ESTADO_MIGRACION_PYSIDE6.md`): sigue "Geometría y
   datos", después Vista 3D, Cómputos e Informe, y por último
   `app_combinada.py`/`proyectos.py`.
3. ~~Portar los esquemas en vivo de Ingrohydra (`gui/diagrama.py`) a
   PySide6~~ — hecho (`ui/widgets/diagrama.py`, `QPainter`).
4. Evaluar si conviene que el shell embeba los módulos en pestañas dentro
   de una sola ventana en vez de lanzarlos como procesos aparte (hoy se
   prefirió procesos aparte por ser más simple y más seguro mientras se
   migra) — ya hay 2 módulos completos en PySide6 (Solar, Ingrohydra) más
   Fundar en curso.
