# Ingroma Solar

Software de diseño y cálculo de instalaciones fotovoltaicas (residencial, C&I,
utility-scale y off-grid/híbrido), empezando por Argentina con arquitectura
preparada para otros países.

Ver el plan completo de desarrollo en [ROADMAP.md](ROADMAP.md).

## Setup de desarrollo

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev,ui]"
pytest
```

## Ejecutar la app de escritorio

```bash
python -m ui.app
```

Cubre de punta a punta los cinco tipos de instalación (residencial, C&I,
utility-scale con estructura fija o seguidores de 1 y 2 ejes, aislado e
híbrido): crear proyecto, elegir panel/inversor del catálogo, cargar el
consumo (total, facturas, artefactos o curva de medidor), dimensionar,
simular producción hora a hora, calcular economía con tarifa real,
chequear normativa (eléctrica, viento CIRSOC 102-25, estructura), generar la
memoria técnica en HTML/PDF y guardar versiones.

Requiere `pvlib >= 0.13` (con versiones anteriores la descarga de PVGIS
falla). El motor memoriza en cada serie de clima la posición solar, el
ángulo óptimo y la irradiancia sobre el plano, así que dimensionar y simular
tardan decenas de milisegundos; la descarga de PVGIS se hace una sola vez
por ubicación y la comparten el diálogo del proyecto, Clima y Diseño.

## Generar el instalador de Windows

```bash
pip install -e ".[ui,build]"
.\packaging\build.ps1 -Installer
```

Ver la [guía de empaquetado](docs/empaquetado.md) para el detalle. El
[manual de usuario](docs/manual_usuario.md) documenta el flujo completo de
la app ya instalada.
