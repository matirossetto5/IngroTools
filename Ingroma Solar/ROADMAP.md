# Ingroma Solar — Software de Diseño y Cálculo de Instalaciones Fotovoltaicas

## Objetivo del proyecto

Software de escritorio para diseñar, calcular y generar documentación técnica de
instalaciones fotovoltaicas, cubriendo:

- Residencial / autoconsumo pequeño
- Comercial e industrial (C&I)
- Utility-scale (parques solares)
- Aislados / off-grid e híbridos

**Mercado inicial:** Argentina (normativa AEA, CIRSOC, generación distribuida
provincial), con arquitectura preparada para agregar normativas de otros países
sin reescribir el motor de cálculo.

**Objetivo de negocio:** uso interno en Ingroma Solar primero; arquitectura
pensada para comercializar como producto (SaaS) en una fase posterior sin
rehacer el motor de cálculo.

## Decisiones de arquitectura

- **Motor de cálculo:** Python puro (`pvlib-python`, `numpy`, `pandas`, `scipy`),
  sin dependencias de interfaz — reutilizable después detrás de una API.
- **Interfaz de escritorio (v1):** PySide6 (Qt para Python).
- **Base de datos local:** SQLite (proyectos, catálogo de componentes).
- **Empaquetado:** PyInstaller/Nuitka para distribución en Windows.
- **Fase SaaS (futura):** exponer el motor vía FastAPI + frontend web,
  reutilizando la lógica de `engine/` sin cambios estructurales.
- **Normativa:** motor de reglas parametrizable por país (empezando por
  Argentina), para poder agregar "paquetes normativos" de otros países.

## Estructura del repositorio

```
engine/     motor de cálculo puro (sin UI)
ui/         interfaz de escritorio (PySide6)
data/       catálogos de componentes y paquetes normativos
reports/    plantillas de reportes (memoria técnica, presupuesto)
tests/      tests del motor y la UI
```

## Plan por etapas

### Etapa 0 — Fundaciones
- Estructura del repo, modelos de datos base, testing, linting, control de versiones
- Esquema de normativa configurable por país

### Etapa 1 — Datos climáticos y de sitio
- Geolocalización, integración PVGIS / NASA POWER / TMY propio
- Posición solar, ángulos óptimos, sombreado de horizonte y cercano

### Etapa 2 — Catálogo de componentes
- Paneles (modelo de un diodo), inversores, baterías, estructuras, cableado, protecciones
- Importadores de datasheets/CSV y componentes custom

### Etapa 3 — Motor de dimensionamiento
- Residencial on-grid, C&I, utility-scale (trackers, layout de parque), off-grid/híbrido

### Etapa 4 — Cálculo eléctrico
- Strings, caída de tensión, protecciones, cortocircuito, puesta a tierra

### Etapa 5 — Cálculo estructural/mecánico (retirada)
- Retirada el 2026-12-07: la app se usa solo para el diseño eléctrico (sin cargas de viento ni nieve).
  El cálculo de viento sobre paneles sigue en Ingrowind.

### Etapa 6 — Simulación energética y pérdidas
- Modelo de un diodo horario, pérdidas (temperatura, soiling, mismatch, cableado,
  inversor, degradación), Performance Ratio, comparación de escenarios

### Etapa 7 — Análisis económico-financiero
- CAPEX/OPEX, tarifas, flujo de caja, LCOE, payback, VAN/TIR, financiamiento

### Etapa 8 — Cumplimiento normativo
- Motor de reglas por país, checklist automático de cumplimiento

### Etapa 9 — Diagramas y documentación técnica
- Diagrama unifilar, layout de paneles, fichas técnicas

### Etapa 10 — Generación de reportes
- Memoria técnica, cómputo y presupuesto, informe de producción, plantillas propias

### Etapa 11 — Gestión de proyectos
- CRM básico, versionado y comparación de proyectos

### Etapa 12 — Empaquetado y distribución (uso interno)
- Instalador Windows, actualizaciones, documentación de usuario

### Etapa 13 — Fase de comercialización
- API (FastAPI) sobre el motor existente, frontend web multiusuario,
  autenticación, planes/licencias, multi-tenant

## Estado actual

- [x] Etapa 0 — completa
- [x] Etapa 1 — completa
- [x] Etapa 2 — completa
- [x] Etapa 3 — completa
- [x] Etapa 4 — completa
- [x] Etapa 5 — retirada (solo diseño eléctrico)
- [x] Etapa 6 — completa
- [x] Etapa 7 — completa
- [x] Etapa 8 — completa
- [x] Etapa 9 — completa
- [x] Etapa 10 — completa
- [x] Etapa 11 — completa
- [x] Etapa 12 — completa
- [ ] Etapa 13
