// Recomendaciones de los fabricantes que cierran las memorias, por tema: [título, puntos].

import { DECK } from "../steelDeck/alcor75";
import { fmt } from "./format";

export type Tema = [titulo: string, puntos: string[]];

/** Ficha técnica SHAP LHP rev. 0.7. `mortar`: litros por metro de junta de la losa elegida. */
export const recomendacionesShap = (mortar: number | undefined): Tema[] => [
  ["Transporte y acopio", [
    "Transporte: SHAP 60/120 apoyadas sobre su cara mayor con dos tirantes de 1 a 1,10 m (sección mínima 5×6 cm), uno próximo a cada extremo; máximo 8 losas de altura y voladizos de hasta 1,20 m. Asegurar con fajas.",
    "Acopio: piso firme y horizontal; en suelo virgen compactar y usar durmientes de madera o zapatas de hormigón de 0,25×0,25 m paralelas y niveladas.",
    "Pilas: tirantes alineados verticalmente, máximo 10 losas de altura y voladizos de hasta 0,60 m (SHAP 60/120). El tirante no debe sobresalir del borde de la losa.",
  ]],
  ["Izado", [
    "Eslingas: dos eslingas de acero de Ø 3/8\" como mínimo, o cinta de nylon de 6 capas y 8 cm de ancho, abrazando la losa a 1,20 m o menos de cada extremo.",
    "Autoelevador: aceptable tomándolas por debajo con voladizo menor a 1,20 m en ambos extremos y separación de uñas mayor a 1,00 m. Si no se cumple, usar percha.",
    "Losas de 1,20 m: de a una (voladizos ≤ 1,20 m) o de a dos superpuestas (voladizos ≤ 0,80 m). Losas de 0,60 m: de a una o dos lado a lado (solo espesor > 16 cm) con voladizos ≤ 1,20 m; hasta cuatro limitando los voladizos a 0,80 m.",
  ]],
  ["Apoyos", [
    "Profundidad de apoyo: 7 cm o más en la dirección de la luz; puede reducirse provisoriamente a 3,5 cm hasta vincular la losa con hormigón armado o ensanchar el apoyo.",
    "Superficie: dos superficies coplanares de hormigón o acero sin protuberancias, que tomen al menos 2/3 del ancho de la losa. No apoyar sobre material cerámico, madera, plástico ni yeso.",
    "Condiciones: dos apoyos, no más; nunca a lo largo del borde longitudinal. Con variaciones térmicas de más de 20 °C dejar 0,5 cm de separación con elementos no estructurales.",
    "Montaje: la losa sola no necesita puntales; con capa de compresión, ver la etapa constructiva.",
  ]],
  ["Juntas y nivelación", [
    "Nivelación: antes de llenar las juntas ajustar las diferencias de flecha con puntales para las más bajas y carga muerta para las más altas.",
    `Llenado: limpiar y humedecer los bordes; llenar con mortero de cemento 1:3 u hormigón H30 con piedra binder (agregado máx. 12 mm), compactando por varillado. Consumo: ${mortar === undefined ? "—" : fmt(mortar, 1)} litros por metro de junta.`,
    "Curado: tres días sin caminar ni cargar las losas. Recién después: voladizos, capas de compresión y mamposterías.",
  ]],
  ["Capa de compresión", [
    "Cuándo: carga mayor a la admisible de la losa sola, cargas predominantemente móviles, cargas puntuales que superen el 50 % de la solicitación admisible, flechas que varíen más del 40 % entre losas contiguas y zonas sísmicas.",
    "Espesor y material: 4 a 6 cm de hormigón H20 o superior, con malla Q131 o Q188. Llenar las juntas 72 h antes. Según la ficha no hace falta apuntalar (acá se verifica en la etapa constructiva); con más espesor, llenar por capas de 5 cm o apuntalar.",
    "Adherencia: instantes antes de hormigonar pintar la losa con adherente tipo Sikalátex (o lechada de cemento, agua y Sika-Cim en partes iguales).",
    "Voladizos: siempre con capa de 4 a 6 cm. SHAP 30 hasta 1,20 m; SHAP 60/120 series 1 y 2 (10 a 24 cm) hasta 1,40 m; serie 3 (16 a 24 cm) y espesores 26 y 30 hasta 1,00 m; series 4 hasta 0,40 m. Apuntalar el extremo; desapuntalar a los 10 días.",
  ]],
  ["Pases de instalaciones", [
    "Recortes: hasta el 35 % del ancho de la losa, sin límite de longitud, verificando la flexión de ese sector.",
    "Recortes mayores: disponer un soporte (chapa y planchuelas con varillas roscadas) que suspenda las losas cortadas y lleve la carga a losas, muros o vigas adyacentes.",
  ]],
  ["Cielorrasos aplicados", [
    "Solo con sobrecargas de baja intensidad (hasta 350 kg/m²) que no varíen rápidamente, y diferencia de temperatura entre la cara superior y el cielorraso menor a 15 °C.",
    "Junta elástica de 5 mm en los bordes longitudinales y alrededor de la losa. Si no se cumplen las condiciones, cielorraso suspendido (alambre galvanizado en la junta cada 0,40 m).",
  ]],
];

/** Manual y guía rápida de instalación Alcor 75. */
export const recomendacionesDeck = (connectors: boolean): Tema[] => [
  ["Fijación y uniones", [
    "Antes de hormigonar fijar la placa a la estructura de apoyo en todos los valles con clavo de disparo, tornillo autoperforante o punto de soldadura (condición de validez de las tablas).",
    "Unión longitudinal placa-placa con tornillos autoperforantes T1 punta mecha 8 × 9/16\" cada 30/40 cm, en la pestaña del borde hembra.",
    "Placas con los valles lisos sobre las vigas; la primera con el borde macho hacia el interior de la losa, bien encuadrada, y el hembra de la siguiente sobre el macho. En los medios valles a los lados de cada unión, una fijación de cada lado. En apoyos que quedan ocultos, tirar un hilo de referencia al eje del perfil (guía rápida).",
    "Con soldadura en calibre 22, soldar a través de una arandela Ø 10 mm. En vigas de hormigón, taco de fijación rápida o clavo de disparo: uno por valle en vigas transversales y uno cada 40 cm como máximo en las longitudinales.",
    `Unión transversal sobre las vigas con pisada mínima de ${DECK.minEndBearing} cm por placa. Bordes longitudinales apoyados al menos ${DECK.minSideBearing} cm sobre vigas o muros; si no, apuntalar el borde libre hasta el fragüe.`,
    ...(connectors ? [`Conectores Ø ${DECK.connector.diameter}, uno por valle (${DECK.connector.perMeter} por metro), con resistencia al corte de ${fmt(DECK.connector.shear)} kg y sobresaliendo al menos ${fmt(DECK.connector.aboveCrest, 1)} mm de la cresta.`] : []),
  ]],
  ["Apuntalamiento", [
    "Puntales equidistantes en cada tramo, sin superar las longitudes de la Tabla N° 1, con tablas de 30 cm de ancho como mínimo.",
    "Retirarlos cuando el hormigón alcance el 80 % de su resistencia (no antes de 10 días, según el manual; la guía rápida de instalación indica 17 días de llenada la losa), manteniendo la humedad para el curado.",
    "Sin viga ni perfil en un borde longitudinal, apuntalarlo con una línea provisoria hasta el fragüe. En voladizos, el apuntalamiento temporal se consulta con el fabricante.",
    "Con alisado mecánico (helicóptero) disponer puntales adicionales para no afectar la adherencia.",
  ]],
  ["Hormigón y armaduras", [
    "Hormigón H21 como mínimo. No concentrar el hormigón en un punto ni acumularlo en el centro del tramo (deforma la placa sin arreglo): volcarlo sobre los apoyos y distribuirlo hacia el centro; con bomba, la manguera a 30 cm de la placa como máximo. Carretillas sobre tablones y acopio de materiales solo sobre las vigas.",
    `Malla de retracción ${DECK.mesh.name} (${fmt(DECK.mesh.area, 2)} cm²/m) a ${fmt(DECK.mesh.cover, 1)} cm de la cara superior. No es armadura resistente.`,
    "En placas de varios tramos, armadura superior (negativa) sobre los apoyos según cálculo del ingeniero estructural.",
    "En voladizos la placa es solo encofrado perdido: armadura superior en toda la longitud según cálculo de hormigón armado.",
    "En plenos, aberturas o perforaciones que comprometan la placa, refuerzos, apoyos o armaduras de borde. Los pases no previstos se cortan con disco diamantado (hormigón) y disco de corte (placa); prohibido perforar con herramientas de impacto.",
  ]],
  ["Cargas especiales", [
    "Cargas puntuales: carga uniforme equivalente amplificada un 30 % y verificación de punzonamiento. En estacionamientos se recomiendan 7,5 cm sobre la cresta (15 cm total).",
    "Cargas móviles: estado de carga especial (las tablas son para cargas estáticas uniformes).",
    "Muros transversales a la placa: carga puntual en el tramo; sus solicitaciones más las del resto no deben superar las de la sobrecarga tabulada.",
  ]],
  ["Acopio e instalación", [
    "No dejar las placas a la intemperie ni con productos químicos; acopiar sobre tirantes de madera con pendiente, sin cargas que las deformen.",
    "Tablones sobre la placa para el tránsito. Placas limpias (sin virutas) antes de hormigonar. No dejar placas sueltas al final de la jornada.",
  ]],
];
