# Ingrohydra

Software de escritorio para el **calculo y diseno de instalaciones pluviales,
hidraulicas y de mecanica de los fluidos**. Forma parte de la familia de
herramientas Ingro (junto a IngroWind) y comparte su formato visual, pensado
para integrarse a futuro en un unico sistema.

## Estado (v0.2)

- **Canales / canaletas**: capacidad por Manning para secciones **rectangular,
  trapezoidal y circular** (a seccion parcial), con aporte pluvial (intensidad
  -> caudal), reparto por tramos y verificacion `Q_canal >= Q_a_evacuar`.
- **Bajantes verticales**: dimensionado por flujo anular (Wyly-Eaton,
  EN 12056-3), seleccion del diametro comercial de PVC por tramo.
- **Red de conductales**: caneria pluvial por tramos (metodo racional +
  Manning a seccion llena), con superficie acumulada, seleccion automatica de
  diametro, verificacion por eficiencia y **computo de longitudes/costo por
  diametro**.
- **Memorias de calculo** con desarrollo completo (formula -> sustitucion ->
  resultado) y notacion matematica real, exportables a **texto (.txt)** y a
  **Word (.docx)**.

Todo validado contra la planilla de origen `PC - Pluvial.xlsx`.

## Como ejecutar

```bash
python main.py                 # abre la interfaz grafica (PySide6)
python -m pytest tests/ -q     # corre los tests
```

Requisitos: Python >= 3.9 y PySide6 (`pip install -e ".[ui]"`).

## Instalacion como paquete

```bash
pip install -e .            # nucleo de calculo + GUI
pip install -e .[word]      # ademas, exportacion a Word (python-docx)
pip install -e .[dev]       # entorno de desarrollo (tests, build, openpyxl)
```

Tras instalar queda disponible el comando `ingrohydra` (abre la GUI). La
exportacion a Word requiere `python-docx`; sin el, el resto funciona igual y la
GUI avisa si se intenta exportar a .docx.

## Empaquetado

```bash
python -m build             # genera dist/*.whl y dist/*.tar.gz
```

## Proximos modulos

- Conducciones a presion (Darcy-Weisbach / Moody, ya hay datos de rugosidad).
- Integracion con la familia Ingro (sistema unico).
