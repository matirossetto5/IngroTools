# Intensidades de lluvia a verificar

Estas localidades (`estimado=True` en `ingrohydra/datos/intensidad_lluvia.py`) usan
un valor **estimado por analogía climática regional**, no tomado de la tabla de
referencia. La interfaz muestra una advertencia al elegirlas y la memoria de cálculo
las marca. Antes de usarlas en un proyecto ejecutivo, verificarlas contra la curva
IDF de la estación más cercana (INA, DNV, SMN, FICH-UNL, CURIHAM-UNR, LHA-UBA,
CETA-UNC, IHLLA) y, al confirmarlas, cambiar su registro a `estimado=False` con la
fuente citada.

Intensidad para T = 10 años, duración 10 min (mm/h):

| Verificada | Localidad | Región | Rango | Valor de diseño |
|---|---|---|---|---|
| [ ] | Formosa (Formosa) | NEA | 140–170 | 170 |
| [ ] | Concordia (Entre Rios) | Litoral | 120–150 | 150 |
| [ ] | Parana (Entre Rios) | Litoral | 108–132 | 132 |
| [ ] | Rio Cuarto (Cordoba) | Centro | 100–125 | 125 |
| [ ] | San Luis (San Luis) | Centro | 90–115 | 115 |
| [ ] | Santa Rosa (La Pampa) | Pampeana | 90–115 | 115 |
| [ ] | Bahia Blanca (Buenos Aires) | Pampeana | 85–110 | 110 |
| [ ] | San Salvador de Jujuy (Jujuy) | NOA | 95–120 | 120 |
| [ ] | Santiago del Estero (Santiago del Estero) | NOA | 100–125 | 125 |
| [ ] | San Fernando del Valle de Catamarca (Catamarca) | NOA | 90–115 | 115 |
| [ ] | La Rioja (La Rioja) | NOA | 85–110 | 110 |
| [ ] | San Juan (San Juan) | Cuyo | 65–90 | 90 |
| [ ] | Viedma (Rio Negro) | Patagonia | 38–52 | 52 |
| [ ] | San Carlos de Bariloche (Rio Negro) | Patagonia | 30–48 | 48 |
| [ ] | Rawson (Chubut) | Patagonia | 30–45 | 45 |
| [ ] | Comodoro Rivadavia (Chubut) | Patagonia | 30–45 | 45 |
| [ ] | Rio Gallegos (Santa Cruz) | Patagonia | 28–42 | 42 |
| [ ] | Ushuaia (Tierra del Fuego) | Patagonia | 25–40 | 40 |
