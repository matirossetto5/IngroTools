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

Cubre de punta a punta el caso residencial on-grid: crear proyecto, elegir
panel/inversor del catálogo, dimensionar, simular producción, calcular
economía, chequear normativa, generar el reporte HTML y guardar versiones.
C&I, utility-scale y off-grid usan el mismo motor y se agregan como páginas
adicionales más adelante.

## Generar el instalador de Windows

```bash
pip install -e ".[ui,build]"
.\packaging\build.ps1 -Installer
```

Ver la [guía de empaquetado](docs/empaquetado.md) para el detalle. El
[manual de usuario](docs/manual_usuario.md) documenta el flujo completo de
la app ya instalada.
