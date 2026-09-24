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
├── Ingrohydra/             # Módulo — PySide6 (ui/) + Tkinter viejo (gui/, sin tocar)
├── Ingrowind/               # Módulo — Tkinter (pendiente)
├── Ingroma-Fundar-main/     # Módulo — Tkinter (pendiente)
└── IngroCZ/                 # Módulo — Tkinter (pendiente)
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

## Marca compartida (`shared/ingro_brand`)

Ícono, isologo y hoja de estilos (`style.qss`) de la plataforma viven acá,
no en cada módulo. Hoy los usa el shell; a medida que cada herramienta se
migre de Tkinter a PySide6, importa `ingro_brand` en vez de tener su propia
copia de estos archivos, para que un cambio de paleta o de logo se propague
a toda la plataforma con un solo commit.

`Ingroma Solar` todavía tiene su propia copia local en
`ui/resources/` (no se tocó, para no arriesgar el módulo que ya funciona) —
es el mismo archivo, y es la próxima candidata para apuntar a
`shared/ingro_brand` en vez de duplicar.

## Estado de cada módulo

| Módulo | UI | Estado |
|---|---|---|
| Ingroma Solar | PySide6 | Con el look de plataforma (marca, tema) |
| Ingrohydra | PySide6 (`ui/`) | Con el look de plataforma. El Tkinter viejo (`gui/`) sigue andando, sin usarse desde el shell |
| Ingrowind | Tkinter | Funciona, visual propio (pendiente). Cálculo/UI separados en carpetas (`viento102/`, `gui/`, `reportes/`) |
| Ingroma Fundar | Tkinter | Funciona, visual propio (pendiente) |
| IngroCZ | Tkinter | Funciona, visual propio. Se corrigió una dependencia invertida (`informe_pdf.py` importaba de la GUI) |

### Ingrohydra (`ui/`)

Migración completa de las 3 pestañas (Canales, Bajantes, Conductales) a
PySide6, reusando el núcleo de cálculo (`ingrohydra/core`, `datos`,
`procedimientos`, `reporte`) sin ningún cambio. La memoria de cálculo
(fórmula → sustitución → resultado) se renderiza como HTML enriquecido
(`ui/widgets/mathview.py` traduce el marcado de `reporte.mathmarkup` a
superíndices/subíndices/fracciones reales), en vez del Canvas de Tkinter
original. Requiere el extra `ui` (`pip install -e ".[ui]"`, agrega
PySide6) — el Tkinter original (`gui/`, `python main.py`) se dejó intacto
y sigue funcionando igual que antes.

**Pendiente, no migrado en esta pasada:** los esquemas en vivo (sección del
canal, planta de captación) que dibujaba `gui/diagrama.py` — la nueva UI
muestra los mismos resultados numéricos y la misma memoria, pero todavía
sin el dibujo esquemático.

## Próximos pasos

1. Migrar **Ingrowind** a PySide6, ahora que ya está separado en carpetas
   (`viento102/` núcleo, `gui/` entry points + runner, `reportes/` PDF y
   dibujos — mismo patrón que Ingrohydra). IngroCZ e Ingrowind quedan
   resueltos en este punto.
2. Migrar **Ingroma Fundar** a PySide6 (siguiente candidato natural: como
   Ingrohydra, ya separa `core/calculo/reporte` de `ui`).
3. Portar los esquemas en vivo de Ingrohydra (`gui/diagrama.py`) a
   PySide6 (QPainter o matplotlib + `FigureCanvasQTAgg`, como ya usan
   Solar e Ingrowind).
4. Una vez que 2+ módulos estén en PySide6 (ya son 2: Solar e Ingrohydra),
   evaluar si conviene que el shell los embeba en pestañas dentro de una
   sola ventana en vez de lanzarlos como procesos aparte (hoy se prefirió
   procesos aparte por ser más simple y más seguro mientras se migra).
