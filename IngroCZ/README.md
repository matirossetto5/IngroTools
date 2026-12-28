# IngroCZ

Verificación de correas C y Z conformadas en frío según **CIRSOC 303-2009**, con las combinaciones de **CIRSOC 101-2025**:
correas de cubierta, laterales y de entrepiso, simplemente apoyadas o continuas con empalmes sobre los pórticos.

```bash
pip install -r requirements.txt
python app.py [proyecto.json]          # aplicación de escritorio
python -m pytest                       # requiere requirements-dev.txt; los de la interfaz corren sin pantalla
```

La versión web usa este mismo motor (ver `web/README.md`).

## Qué hace

- Proyecto con varias correas (cantidad por correa), resumen y cómputo de acero, memoria en PDF y Word.
- Perfil del catálogo, o manual; dos perfiles C espalda con espalda (con o sin separador) o en tubo.
- Propuesta del perfil más liviano que verifica, y del espesor de los vanos intermedios.
- Estudio de correas (separación × luz × cantidad de tillas) sobre los perfiles de stock, con exportación a Excel.
- Proyectos predefinidos.

## Cómo está organizado

| Módulo | Qué resuelve |
|---|---|
| `entrada.py` | Lee el caso (diccionario del formulario, del archivo o de la web), lo valida y lo calcula |
| `dominio.py`, `materiales.py`, `catalogo.py`, `unidades.py`, `etiquetas.py` | Datos, aceros, perfiles, Ton → kN y textos de las opciones |
| `cargas.py` | Hipótesis → carga por metro en ejes de la correa; combinaciones últimas y de servicio |
| `viga_continua.py`, `analisis_correa.py`, `zonas.py` | Viga continua con rigidez por tramos, envolventes, empalmes y tillas |
| `geometria_seccion.py`, `torsion_seccion.py`, `ancho_efectivo.py`, `seccion_efectiva*.py`, `seccion_calculo.py` | Propiedades brutas, centro de corte y Cw, y sección efectiva (Cap. B) |
| `verif_*.py` | Una verificación por artículo |
| `main.py` | Arma el reporte de cada tramo: `calcular_tramos` |
| `informe_pdf.py`, `ui_dibujos.py`, `resumen_proyecto.py`, `estudio_correas.py`, `excel_estudio.py`, `seleccion_catalogo.py` | Salidas y estudios |
| `ui_qt/` | Interfaz PySide6 |

## Criterios de cálculo

**Convenciones.** x es el eje de la correa. Plano fuerte: carga perpendicular a la cubierta; plano débil: la componente en el
plano de la cubierta. M > 0 comprime el ala superior. Cargas en Ton (como en Ingroma Fundar); adentro, kN y m.

**Análisis.** Las tillas arriostran las dos alas y son apoyo de la correa solo en el plano débil. En el empalme trabajan los
dos perfiles superpuestos: 2·EI, y resistencias 2·Mn, 2·Vn y 2·Pn de un perfil (no las de un perfil de espesor doble).
La sobrecarga de uso L se alterna por vanos en las correas continuas.

**Combinaciones.** Últimas: CIRSOC 101-2025 art. 2.3.2. Servicio, para la flecha: las de tensiones admisibles de ASCE 7
(CIRSOC 101 no trae). El viento se carga de servicio (factor 1,6 o 1,5) o de nivel último (1,0, como lo entrega Ingrowind).

**Verificaciones** (CIRSOC 303). La resistencia es la de la sección efectiva por anchos efectivos.

| Verificación | Artículo | Criterio |
|---|---|---|
| Pandeo lateral-torsional | C.3.1.2.1 / C.3.1.4 | Ala libre: método general entre tillas. Ala abulonada a la chapa: separación entre tornillos |
| Factor R | C.3.1.3 | Opcional, con sus condiciones geométricas en las notas. La interfaz no lo usa |
| Corte | C.3.2.1 | Suma de almas. En el plano débil, la misma fórmula aplicada a las alas (extensión) |
| Flexión y corte | C.3.3 | M y V de la misma combinación y sección |
| Aplastamiento | C.3.4.1 | Solo con reacciones que comprimen. Apoyo extremo o interior según su posición, salvo que se fuerce |
| Flexión y aplastamiento | C.3.5 (a) | También en los empalmes, donde (b) y (c) podrían dar algo más |
| Flexión biaxial | C.5.2.1 | Pu = 0, punto por punto; Mnx es la de C.3.1 completa |
| Flecha | — | L/150, L/300 o un límite propio |

- **Correa lateral:** el viento va al plano fuerte y el peso al débil.
- **Dos perfiles armados:** sección compuesta, sin verificar los medios de unión; solo con perfiles C sin empalme.
- **Mny:** CIRSOC 303 no da fórmula para el eje débil de C y Z; se extienden B.2 y B.3, y las notas lo avisan.
- Los límites de validez del Cap. B, del factor R y del aplastamiento no frenan el cálculo: salen como advertencia.

## Pendiente de contrastar

- **φv = 0,95** constante (C.3.2.1): otras ediciones de AISI S100 lo hacen depender de h/t.
- **Tabla C.3-1** (factor R) para perfiles Z de entre 241 y 292 mm de altura.
- Los tests validan contra soluciones cerradas, simetrías y casos límite. Falta un ejemplo numérico resuelto (por ejemplo, del
  manual de AISI) que ancle Mn, Vn y Pn.
