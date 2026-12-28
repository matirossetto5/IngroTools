# Ingroma Solar

Diseño y cálculo de instalaciones fotovoltaicas, de punta a punta: residencial, comercial e industrial (C&I), parques con
estructura fija o seguidores de 1 y 2 ejes, sistemas aislados e híbridos. Se elige el equipo de un catálogo, se carga el
consumo (total, facturas, artefactos o curva de medidor), se dimensiona, se simula hora a hora, se calculan cables,
protecciones y economía, se controla la normativa eléctrica y salen la memoria técnica (HTML, PDF, Word), la planilla de
materiales y la propuesta para el cliente.

El [manual de usuario](docs/manual_usuario.md) explica cada pantalla. La versión web es una cotización rápida con el mismo
motor: ver [web/README.md](web/README.md).

## Desarrollo

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev,ui]"
pytest
python -m ui.app
```

Instalador de Windows: ver la [guía de empaquetado](docs/empaquetado.md).

## Cómo está organizado

```
engine/       motor de cálculo en Python puro, sin interfaz: es el mismo que corre en el navegador
  catalog/      paneles, inversores, baterías, estructuras (base CEC de pvlib y equipos propios en CSV)
  climate/      PVGIS, NASA POWER y archivo propio; posición del sol, irradiancia sobre el plano, sombras
  consumption/  facturas (PDF, foto, CSV), curva de medidor, perfiles y balance con la producción
  sizing/       potencia, strings, inversores, baterías, parques
  simulation/   simulación horaria, pérdidas, baterías, degradación
  electrical/   cables, protecciones, puesta a tierra
  regulations/  controles por país (hoy, Argentina): un país nuevo es un paquete de reglas nuevo
  financial/    inversión, tarifas, flujo de caja, VAN, TIR, LCOE, pesos y dólares
  diagrams/     unifilar, plano, vista 3D y gráficos (SVG)
  reports/      memoria técnica, propuesta comercial, planilla de Excel
  storage/      proyectos, clientes y versiones (SQLite), respaldo en .zip
  quick/        asistente rápido
ui/           interfaz de escritorio (PySide6); un módulo por paso del diseño en pages/design_steps/
web_api.py    puente entre el motor y la versión web
```

Los datos del usuario están en `~/.ingroma_solar` (base, catálogo propio, datos de la empresa y clima descargado). La
variable `INGROMA_SOLAR_CACHE_DIR` cambia la carpeta del clima.

## Criterios de cálculo elegidos

- La app es solo para el **diseño eléctrico y energético**: no calcula viento ni nieve sobre la estructura (el viento sobre
  paneles está en Ingrowind).
- Panel sin tensión máxima de sistema en la ficha: se suponen **1000 V** y se avisa.
- Los strings se verifican con la mínima del año típico menos 5 °C (nunca más templada que −10 °C) y con la máxima del aire
  más 30 °C (nunca menos de 70 °C).
- El análisis económico se hace en pesos o en dólares, con devaluación editable. El flujo se arma en pesos nominales y se
  convierte año a año.
- La batería empieza y termina el año con la misma carga, y lo que se pierde al cargar y descargar no cuenta como energía
  aprovechada ni como excedente.
- En los sistemas aislados no hay venta de excedentes: el precio del kWh es lo que cuesta hoy esa energía por otro medio.

## Límites conocidos

- La capacidad de la batería no baja de a poco con los años: solo se modela su reemplazo.
- La altura de los paneles bifaciales es fija (1 m, o 1,5 m con seguidor); se puede pasar al motor pero no se edita en
  pantalla.
- Un solo plano de paneles por proyecto: no se pueden poner orientaciones distintas en cada entrada del inversor (techo a dos
  aguas, este-oeste).
- La descarga de NASA POWER se probó solo con respuestas simuladas, no contra el servicio real.
