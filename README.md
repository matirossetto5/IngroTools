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
├── Ingroma-Fundar-main/     # Módulo — PySide6 (ui_pyside/); la Tkinter vieja se retiró
├── IngroCZ/                 # Módulo — PySide6
└── Ingroma-Losetas-Pretensadas-main/  # Módulo «Entrepisos» (losas SHAP + steel deck) — web empaquetada (Vite + React) en ventana Qt local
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

## Obras: los proyectos guardados dentro de IngroTools

Arriba del tablero está el panel **Obra**. «Nueva obra…» pide Obra, Comitente, Ubicación, Profesional y Revisión
y crea una carpeta en `Documentos/IngroTools/<obra>/` (con `obra.json`). Con una obra elegida (se recuerda entre
sesiones), cada herramienta que se abre:

- trae la barra de identificación cargada con los datos de la obra (y si se editan ahí, vuelven a la obra);
- propone su propia subcarpeta (`<obra>/Ingrohydra/`, `<obra>/Ingrowind/`, …) en todos los diálogos de Guardar,
  Abrir y Exportar (memorias PDF/Word/texto incluidas); Fundar además lista y crea ahí sus proyectos, con los datos
  de la obra precargados en «Nuevo proyecto»;
- muestra el nombre de la obra en el título de la ventana.

El panel lista los archivos de la obra por herramienta (doble clic para abrir), y tiene «Datos de la obra…» y
«Abrir carpeta». Cada herramienta conserva su formato de archivo; «Sin obra» deja todo como antes. Solar sigue
guardando sus proyectos en su base interna (`~/.ingroma_solar`); a la obra van sus exportaciones. Implementación:
`shared/ingro_brand/obras.py` (sin Qt), `obra_qt.py` (lo instala `apply_theme`) y `shell/ingro_shell/obras_panel.py`;
el tablero pasa la obra a la herramienta con las variables de entorno `INGRO_OBRA` e `INGRO_HERRAMIENTA`
(`INGRO_OBRAS_DIR` cambia la carpeta raíz).

## Tests

```bash
python -m pytest -q shell/tests shared/tests          # shell y piezas comunes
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

## Memorias e interfaz comunes (`shared/ingro_brand`)

Todas las herramientas deben verse y exportar igual. Para eso `shared/ingro_brand` aporta, además del tema:

- **`ingro_brand.memoria`** (sin Qt): modelo neutro `Memoria` (lista de `Bloque`: título, paso, texto, fórmula /
  reemplazo / resultado con marcado matemático, datos, notas, veredicto, figura) y un solo motor que exporta
  **PDF** (A4, carátula, índice con enlaces, membrete, pie «Página n de N», ecuaciones con fracciones reales),
  **Word**, **HTML** (visor en pantalla) y **texto**. Cada herramienta solo convierte su cálculo a bloques.
- **`ingro_brand.ventana`**: barra de marca, barra de identificación (Obra · Comitente · Ubicación · Profesional ·
  Revisión; se recuerda entre sesiones y entre herramientas, o viene de la obra elegida en el tablero), botones «Memoria PDF · Word · Texto» y las mismas
  acciones en Archivo > Exportar; Archivo > Guardar/Abrir datos (`archivo_datos`) ya era común.

Adoptado por **Ingrohydra** (todo), **IngroCZ** (informe del proyecto en PDF y Word, interfaz PySide6), **Ingroma Solar** (PDF y Word de la memoria técnica; el HTML y la propuesta comercial siguen propios), **Ingroma Fundar** (PDF y Word de zapata, base combinada y proyecto; el visor de la pestaña Informe sigue siendo el propio) e **Ingrowind** (PDF con el documento común; Word y texto por el puente
`reportes/memoria_comun.py`). **Entrepisos** (la web arma la memoria como datos neutros, `utils/memoria.ts`, y Python la saca en PDF, Word y texto; la interfaz web se mantiene; los esquemas del caso y los detalles de catálogo también van en el PDF y el Word). Ver `PLAN_MEJORAS.md`, Fase 9.

**Mismos formatos en todas:** las seis herramientas exportan la memoria en **PDF, Word y texto** por este motor
(mismo contenido en los tres). Ingrowind arma también el PDF de Edificio — SPRFV por acá (con la planta de zonas,
la geometría y las vistas 3D; también con la edición 2005), Fundar suma el texto (zapata, base combinada y proyecto)
y Solar el texto de la memoria técnica. Quedan propios solo los documentos que no son memoria de cálculo: el reporte
HTML y la propuesta comercial de Solar.

## Estado de cada módulo

| Módulo | UI | Estado |
|---|---|---|
| Ingroma Solar | PySide6 | Con el look de plataforma (marca, tema). Los gráficos de la memoria técnica también se ven en pantalla (en Economía, la producción proyectada). Solo diseño eléctrico: sin cargas de viento ni nieve (el viento sobre paneles está en Ingrowind) |
| Ingrohydra | PySide6 (`ui/`) | Con el look de plataforma. La interfaz Tkinter vieja (`gui/`) se retiró (paridad confirmada; sigue en el historial de git) |
| Ingrowind | PySide6 (`ui/`) | Pestañas «Edificio — SPRFV», «Cubiertas curvas» (bóvedas y cúpulas), «Edificio — C&R» (Partes 1 y 2, todas las formas de cubierta), «Cartel», «Cubierta aislada», «Silos y tanques», «Paneles solares» y «Otras estructuras» (todas con «Modelo 3D»; Edificio — SPRFV suma «Zonas en planta» y «Planta y gablete») en PySide6 (`ui/`, `python run_ui_qt.py`) con el look de plataforma; una pestaña por tipología con núcleo (`viento102/`). `python main.py` o `python run_ui_qt.py`. La ventana Tkinter anterior se retiró (paridad confirmada; sigue en el historial de git) |
| Ingroma Fundar | PySide6 (`ui_pyside/`) | Migrada: «Cargas» (con esquema), «Geometría y datos» (con esquemas), «Vista 3D», «Cómputos» e «Informe» (+PDF/Word) ya en PySide6 con estado compartido (`fundar/ui_pyside/`, `python run_ui_qt.py`); más bases combinadas y gestión de proyectos (plano de replanteo incluido): la UI PySide6 está completa y es la que abre el shell; la Tkinter se retiró (sigue en el historial de git) |
| IngroCZ | PySide6 | Interfaz migrada de Tkinter (retirada; queda en el historial de git): barra de marca, identificación y menú Exportar comunes |
| Entrepisos (ex Losetas Pretensadas) | Web (Vite + React) empaquetada | Losas huecas pretensadas SHAP y placa colaborante Alcor 75. Vista 3D interactiva de cada sistema (losas con alvéolos o placa, capa de hormigón, apoyos y puntales), también en la memoria. App de escritorio: `run_local.py` abre la UI ya compilada (`www/`) en una ventana Qt (QtWebEngine, de PySide6). Sin navegador, sin Node.js ni internet para usarla. Para modificar la UI: `npm install && npm run build` (regenera `www/`). El asistente IA necesita internet y `GEMINI_API_KEY` en `.env.local` |

### Ingrohydra (`ui/`)

Migración completa de las 3 pestañas (Canales, Bajantes, Conductales) a
PySide6, más la pestaña nueva "Presión" (Darcy-Weisbach, con su memoria de cálculo), reusando el núcleo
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
Tkinter a `QPainter` (API `mostrar()`/`limpiar()`). Las pestañas «Bajantes» (bajadas con la
película anular de Wyly-Eaton y la sección crítica) y «Presión» (líneas de
energía y piezométrica del tramo) también tienen su sub-pestaña «Esquema». Los esquemas de cada pestaña también van
al PDF y al Word de la memoria, debajo del título de su parte (con el estado del último cálculo).

### Ingroma Fundar (`fundar/ui_pyside/`)

Migración terminada y la Tkinter retirada (2026-10-08; sigue en el historial de git). `python run_ui_qt.py`
(alias `python run_ui.py`) abre la pantalla de proyectos; dentro de un proyecto hay zapatas aisladas (Cargas,
Geometría y datos con esquemas, Vista 3D, Cómputos, Informe con PDF/Word), bases combinadas de N columnas y el
plano de replanteo. Un estado compartido (`EstadoFundacion`) recalcula solo al editar. El detalle de cómo se hizo
está en `Ingroma-Fundar-main/ESTADO_MIGRACION_PYSIDE6.md`. El controlador (`fundar/controlador.py`) y los logos
(`fundar/assets/`) salieron de la vieja carpeta `fundar/ui/`.

## Próximos pasos

1. ~~Migrar **Ingrowind** a PySide6~~ — hecho (`Ingrowind/ui/`, una pestaña por tipología; Tkinter retirada).
2. ~~Migrar **Ingroma Fundar** a PySide6~~ — hecho (`fundar/ui_pyside/`; Tkinter retirada).
3. ~~Portar los esquemas en vivo de Ingrohydra (`gui/diagrama.py`) a
   PySide6~~ — hecho (`ui/widgets/diagrama.py`, `QPainter`).
4. Decidir si **Entrepisos** (ex Losetas Pretensadas; web empaquetada en ventana Qt, ya con tests,
   revisión de seguridad y memoria por el motor común) se reescribe en PySide6. Ver `PLAN_MEJORAS.md`.
5. Evaluar si conviene que el shell embeba los módulos en pestañas dentro
   de una sola ventana en vez de lanzarlos como procesos aparte (hoy se
   prefirió procesos aparte por ser más simple y más seguro) — ya hay 4
   módulos completos en PySide6 (Solar, Ingrohydra, Ingrowind, Fundar).
