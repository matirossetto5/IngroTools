// Memoria de cálculo en el formato neutro de la plataforma (`shared/ingro_brand/memoria`): TypeScript puro, sin React.
// La ventana de escritorio (`run_local.py`) pide este JSON a la página y Python lo saca en PDF, Word y texto con el
// mismo membrete, carátula, índice y pie que el resto de las herramientas. El texto es el mismo de las memorias de
// pantalla (`CalculationReport.tsx`, `SteelDeckReport.tsx`), en texto plano.

import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { CalculationResult, InputState } from "../types";
import { DeckSchemes, DECK_SCHEMES_NOTE, ShapSchemes, SHAP_SCHEMES_NOTE } from "../components/Schemes";
import { FigureSet, alcorFigureSet, shapFigureSet } from "../components/CatalogFigures";
import { Vista3DSvg, VISTA_3D_NOTA } from "../components/Vista3D";
import { escenaDeck, escenaShap } from "./escena3d";
import { designation, ESTIMATED_CHECKS_NOTE } from "../constants";
import { fmt } from "./format";
import { DECK } from "../steelDeck/alcor75";
import { CANTILEVER_COVER, CantileverDesign, CantileverInputs, REBAR_FY_MPA, barsLabel } from "./cantilever";
import { OCCUPANCY_LIMITS, SteelDeckInputs, SteelDeckResult } from "./steelDeck";
import { costTakeoff, moneyView, totalCost } from "./costs";
import { DEFAULT_TAKEOFF_SETTINGS, Takeoff, TakeoffItem, TakeoffSettings, deckTakeoff, priceKeys, shapTakeoff, totalQty, totalUnit, withWaste } from "./takeoff";
import type { ProjectInfo } from "./projectFile";

export type TipoBloque =
  | "titulo" | "seccion" | "sub" | "texto" | "dato" | "nota" | "ok" | "nok" | "sep" | "tabla" | "figura";

export interface BloqueNeutro {
  tipo: TipoBloque;
  texto?: string;
  filas?: string[][]; // tabla: la primera fila es el encabezado
  estilos?: string[]; // tabla: "", "rubro" o "destacado" por fila
  svg?: string; // figura: dibujo SVG autónomo (Python lo pasa a imagen); `texto` es la leyenda
  archivo?: string; // figura: imagen de catálogo, ruta relativa a www/ (Python la lee del disco)
}

export interface MemoriaNeutra {
  app: "INGROMA Entrepisos";
  nombreBase: string;
  titulo: string;
  subtitulo: string;
  producto: string;
  datos: [string, string][];
  resultados: [string, string][];
  proyecto: ProjectInfo;
  bloques: BloqueNeutro[];
}

const PRODUCTO = "INGROMA Entrepisos";
const verdict = (ok: boolean) => (ok ? "VERIFICA" : "NO VERIFICA");

class Constructor {
  bloques: BloqueNeutro[] = [];
  seccion(t: string) { this.bloques.push({ tipo: "seccion", texto: t }); }
  sub(t: string) { this.bloques.push({ tipo: "sub", texto: t }); }
  texto(t: string) { this.bloques.push({ tipo: "texto", texto: t }); }
  eq(t: string) { this.bloques.push({ tipo: "dato", texto: t }); }
  nota(t: string) { this.bloques.push({ tipo: "nota", texto: t }); }
  estimado() { this.nota(`VALOR ESTIMADO — no usar para decidir. ${ESTIMATED_CHECKS_NOTE}`); }
  veredicto(ok: boolean, t: string) { this.bloques.push({ tipo: ok ? "ok" : "nok", texto: t }); }
  tabla(titulo: string | undefined, filas: string[][], estilos?: string[]) {
    this.bloques.push({ tipo: "tabla", texto: titulo, filas, estilos: estilos ?? filas.map(() => "") });
  }
  figuraSvg(svg: string, leyenda: string) { this.bloques.push({ tipo: "figura", svg, texto: leyenda }); }
  figuraArchivo(archivo: string, leyenda: string) { this.bloques.push({ tipo: "figura", archivo, texto: leyenda }); }
  lista(titulo: string, items: string[]) {
    this.sub(titulo);
    this.texto(items.map((i) => `• ${i}`).join("\n"));
  }
}

// ---------------------------------------------------------------------------------------------- figuras
// Los esquemas del caso (componentes React, SVG con estilos en línea) se pasan a SVG autónomo: uno por dibujo.
const svgsDe = (el: Parameters<typeof renderToStaticMarkup>[0]): string[] =>
  renderToStaticMarkup(el)
    .split(/(?=<svg[ >])/)
    .filter((s) => s.startsWith("<svg"))
    .map((s) => s.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" '));

const esquemas = (b: Constructor, svgs: string[], nota: string, vista3d?: string) => {
  b.seccion("1 bis. Esquemas");
  svgs.forEach((svg, i) => b.figuraSvg(svg, i === 0 ? "Corte transversal" : "Esquema longitudinal"));
  b.nota(nota);
  if (vista3d) {
    b.figuraSvg(vista3d, "Vista 3D");
    b.nota(VISTA_3D_NOTA);
  }
};

// Detalles constructivos del fabricante marcados para la memoria. `src` es la URL de la imagen dentro de www/.
const detalles = (b: Constructor, title: string, set: FigureSet) => {
  const figuras = set.figures.filter((f) => f.report);
  if (figuras.length === 0) return;
  b.seccion(title);
  for (const f of figuras) b.figuraArchivo(f.src.replace(/^[a-z]+:\/\/[^/]+/i, "").replace(/^\.?\//, ""), `${f.title}. ${f.caption}`);
  b.nota(`Dibujos de: ${set.source}`);
};

// ---------------------------------------------------------------------------------------------- voladizo
const voladizo = (b: Constructor, title: string, inputs: CantileverInputs, d: CantileverDesign, compressionNote: string, shearNote: string) => {
  const wu = 1.2 * d.wDead + 1.6 * d.wLive;
  b.seccion(title);
  b.texto(
    `Voladizo de ${fmt(inputs.length, 2)} m desde la cara del apoyo, con carga permanente de borde P = ${fmt(inputs.edgeLoad)} kg/m. ` +
    `Momento negativo en el empotramiento con armadura superior de acero ADN 420 (CIRSOC 201, φ = 0,9). ${compressionNote}`);
  b.eq(`qu = 1,2·${fmt(d.wDead, 1)} + 1,6·${fmt(d.wLive, 0)} = ${fmt(wu, 1)} kg/m²`);
  b.eq(`Mu = qu·Lv²/2 + 1,2·P·Lv = ${fmt(wu, 1)}·${fmt(inputs.length, 2)}²/2 + 1,2·${fmt(inputs.edgeLoad)}·${fmt(inputs.length, 2)} = ${fmt(d.Mu)} kgm/m`);
  b.eq(`d = h − ${fmt(CANTILEVER_COVER, 1)} = ${fmt(d.d, 1)} cm; b comp = ${fmt(d.b, 1)} cm; f'c = ${fmt(d.fc)} MPa; fy = ${REBAR_FY_MPA} MPa`);
  if (d.sectionOk) {
    b.eq(`As = 0,85·f'c·b·d/fy·(1 − √(1 − 2·Mu/(φ·0,85·f'c·b·d²))) = ${fmt(d.AsReq, 2)} cm²/m; As,mín = 0,0018·100·h = ${fmt(d.AsMin, 2)} cm²/m`);
    b.eq(`Se adopta ${barsLabel(d.bars)} = ${fmt(d.bars?.area ?? 0, 2)} cm²/m → a = ${fmt(d.a, 2)} cm; φMn = ${fmt(d.phiMn)} kgm/m ${d.Mu <= d.phiMn ? "≥" : "<"} Mu`);
  } else {
    b.eq("2·Mu/(φ·0,85·f'c·b·d²) > 1: la sección no alcanza, aumentar el espesor.");
  }
  b.eq(`Vu = qu·Lv + 1,2·P = ${fmt(d.Vu)} kg/m ${d.Vu <= d.phiVc ? "≤" : ">"} φVc = ${fmt(d.phiVc)} kg/m`);
  b.nota(`${shearNote} La armadura superior se prolonga dentro del tramo interior al menos el largo del voladizo más la longitud de anclaje. No se verifica la flecha del voladizo.`);
};

// ---------------------------------------------------------------------------------------------- cómputo
const notaComputo = (s: TakeoffSettings) =>
  `${s.waste > 0 ? `Desperdicio del ${fmt(s.waste, s.waste % 1 ? 1 : 0)} % sobre hormigón, mortero, mallas, adherente, fijaciones, tornillos, conectores y barras (no sobre las piezas hechas a medida ni los puntales). ` : "Cantidades netas, sin desperdicios. "}Mallas sin solapes. No incluye armadura negativa sobre apoyos, encadenados ni vigas.`;

const computo = (b: Constructor, title: string, takeoff: Takeoff | undefined, s: TakeoffSettings, laborKey: string) => {
  if (!takeoff) return;
  const { waste, area, edgeLength } = s;
  const showWaste = waste > 0;
  const showTotal = area > 0;
  const enc = ["Por m² de entrepiso", "Neto", ...(showWaste ? [`Con ${fmt(waste, waste % 1 ? 1 : 0)} %`] : []), "Unidad", ...(showTotal ? [`Total (${fmt(area, area % 1 ? 1 : 0)} m²)`] : [])];
  const filas: string[][] = [enc];
  const estilos: string[] = [""];
  const items = (list: TakeoffItem[], medida: number, mostrar: boolean) => {
    for (const it of list) {
      filas.push([
        it.note ? `${it.item} (${it.note})` : it.item,
        fmt(it.qty, it.decimals),
        ...(showWaste ? [it.waste ? fmt(withWaste(it, waste), it.decimals) : "—"] : []),
        it.unit,
        ...(showTotal ? [mostrar ? `${fmt(totalQty(it, waste, medida), totalUnit(it.unit) === "u" ? 0 : it.decimals > 2 ? 2 : 1)} ${totalUnit(it.unit)}` : "—"] : []),
      ]);
      estilos.push("");
    }
  };
  items(takeoff.perM2, area, true);
  if (takeoff.perEdge.length > 0) {
    const t = `Por metro de borde de voladizo${showTotal && edgeLength > 0 ? ` (total: ${fmt(edgeLength, edgeLength % 1 ? 1 : 0)} m de borde)` : ""}`;
    filas.push([t, ...enc.slice(1).map(() => "")]);
    estilos.push("rubro");
    items(takeoff.perEdge, edgeLength, edgeLength > 0);
  }
  b.seccion(title);
  b.tabla(undefined, filas, estilos);
  b.nota(notaComputo(s));

  const costs = costTakeoff(takeoff, waste, s.prices, laborKey);
  const priced = costs.perM2.some((l) => l.price !== undefined) || costs.perEdge.some((l) => l.price !== undefined);
  if (!priced) return;
  const total = totalCost(costs, area, edgeLength);
  const enc2 = ["Por m² de entrepiso", "Cantidad", "Precio unitario", "Costo / m²", ...(showTotal ? [`Total (${fmt(area, area % 1 ? 1 : 0)} m²)`] : [])];
  const f2: string[][] = [enc2];
  const e2: string[] = [""];
  const lineas = (list: typeof costs.perM2, medida: number) => {
    for (const l of list.filter((x) => x.key !== undefined)) {
      f2.push([
        l.item,
        `${fmt(l.qty, l.qty < 1 ? 3 : 2)} ${l.unit}`,
        l.price === undefined ? "sin precio" : `${moneyView(l.price, s)}/${l.unit}`,
        l.price === undefined ? "—" : moneyView(l.cost, s),
        ...(showTotal ? [l.price === undefined || medida === 0 ? "—" : moneyView(l.cost * medida, s)] : []),
      ]);
      e2.push("");
    }
  };
  lineas(costs.perM2, area);
  if (costs.perEdge.length > 0) {
    f2.push(["Por metro de borde de voladizo", ...enc2.slice(1).map(() => "")]);
    e2.push("rubro");
    lineas(costs.perEdge, edgeLength);
  }
  f2.push([`Costo del entrepiso${costs.complete ? "" : " (parcial: faltan precios)"}`, "", "", `${moneyView(costs.costPerM2, s)}/m²`, ...(showTotal ? [moneyView(total, s)] : [])]);
  e2.push("destacado");
  b.sub("Análisis económico");
  b.tabla(undefined, f2, e2);
  b.nota(
    `Precios de la lista cargada por el usuario, aplicados a las cantidades con ${waste > 0 ? `el ${fmt(waste, waste % 1 ? 1 : 0)} % de desperdicio` : "desperdicio nulo"}. ` +
    (costs.complete ? "" : `Sin precio (no suman): ${costs.missing.join("; ")}. `) +
    "No incluye vigas, encadenados, armadura negativa sobre apoyos, transporte ni izaje salvo que estén en los precios.");
};

// ---------------------------------------------------------------------------------------------- SHAP
export const memoriaShap = (
  inputs: InputState, results: CalculationResult, project: ProjectInfo, takeoffSettings: TakeoffSettings = DEFAULT_TAKEOFF_SETTINGS,
): MemoriaNeutra | undefined => {
  if (!results.details || !results.slabProperties) return undefined;
  const { details, slabProperties: slab } = results;
  const { geometry, selection } = inputs;
  const todo = results.checks.every((c) => c.passed);
  const b = new Constructor();

  b.seccion("1. Datos Generales");
  b.tabla(undefined, [
    ["Elemento", `Losa hueca pretensada ${selection.line}`],
    ["Designación", designation(selection.line, slab)],
    ["Serie armadura", String(slab.seriesLabel ?? slab.series)],
    ["Altura de loseta (h)", `${fmt(slab.thickness, 1)} cm`],
    ["Luz de cálculo (L)", `${fmt(geometry.span, 2)} m (+0,10 m de apoyo = ${fmt(geometry.span + 0.1, 2)} m)`],
    ["Fuente de datos", "Ficha técnica SHAP LHP rev. 0.7"],
    ["Capa de compresión", geometry.hasTopping ? `${fmt(geometry.toppingThickness * 100, 1)} cm` : "No considerada"],
    ["Hormigón de la capa", geometry.hasTopping ? `H${inputs.materials.concreteGrade}` : "-"],
  ]);

  esquemas(b, svgsDe(createElement(ShapSchemes, { inputs, slab, mesh: results.composite.suggestedMesh || undefined, shored: results.composite.shoredRequired })), SHAP_SCHEMES_NOTE,
    svgsDe(createElement(Vista3DSvg, { escena: escenaShap(inputs, slab, results.composite.shoredRequired) }))[0]);

  b.seccion("2. Análisis de Cargas (por metro de ancho)");
  const permanentes: string[][] = [["Cargas permanentes (D)", "Valor"], ["Peso propio loseta", `${fmt(details.loads.w_slab, 1)} kg/m`]];
  if (geometry.hasTopping) permanentes.push(["Peso capa de compresión", `${fmt(details.loads.w_topping, 1)} kg/m`]);
  permanentes.push(["Cargas muertas adicionales (pisos / cielorraso)", `${fmt(details.loads.w_dead_add, 1)} kg/m`]);
  permanentes.push(["Total D", `${fmt(details.loads.w_slab + details.loads.w_topping + details.loads.w_dead_add, 1)} kg/m`]);
  b.tabla(undefined, permanentes, permanentes.map((_, i) => (i === permanentes.length - 1 ? "destacado" : "")));
  b.tabla(undefined, [
    ["Sobrecargas (L)", "Valor"],
    ["Sobrecarga de uso", `${fmt(details.loads.w_live, 1)} kg/m`],
    ["Carga última (qu = 1,2D + 1,6L)", `${fmt(details.loads.w_u, 1)} kg/m`],
  ], ["", "", "destacado"]);

  b.seccion(`3. Propiedades de la Sección ${geometry.hasTopping ? "Compuesta" : "Simple"}`);
  const prop: string[][] = [["Propiedad", "Valor"],
    ["Área efectiva (Ag)", `${fmt(details.section.Ag, 1)} cm²`],
    ["Inercia base (Ibase)", `${fmt(details.section.I_base, 0)} cm⁴`]];
  if (geometry.hasTopping) prop.push(["Inercia compuesta (Icomp)", `${fmt(details.section.I_comp, 0)} cm⁴`]);
  prop.push(["Distancia al baricentro inferior (ybot)", `${fmt(details.section.y_bot, 2)} cm`]);
  prop.push(["Módulo resistente inferior (Sb)", `${fmt(details.section.Sb, 0)} cm³`]);
  prop.push(["Fuerza de pretensado (Pe)", `${fmt(details.stress.Pe, 0)} kg`]);
  b.tabla(undefined, prop);

  b.seccion("4. Verificación a Flexión");
  b.eq(`Momento último requerido  Mu = ${fmt(results.forces.momentUltimate, 0)} kgm`);
  b.eq(`Resistencia de diseño     φMn = ${fmt(results.capacity.phiMn, 0)} kgm`);
  b.veredicto(results.checks[0].passed, `Flexión: ${verdict(results.checks[0].passed)}`);
  b.nota(`Factor de reducción φ = ${fmt(details.coeffs.phi_flexure, 1)} (CIRSOC 201). ${geometry.hasTopping ? "Se considera acción compuesta loseta + capa." : "Resistencia nominal de la loseta aislada."}`);

  b.seccion("5. Verificación al Corte");
  b.texto("Se verifica el corte en la sección crítica (h/2) y en toda la longitud.");
  b.estimado();
  b.eq(`Corte último crítico (Vu) = ${fmt(results.forces.shearUltimate, 0)} kg`);
  b.eq(`Resistencia al corte (φVn) = ${fmt(results.checks[1].limit, 0)} kg`);
  b.veredicto(results.composite.horizontalShearPassed, `Estado de adherencia (rasante): ${results.composite.horizontalShearPassed ? "VERIFICA" : "FALLA"}`);

  b.seccion("6. Verificación de Deformaciones (Flechas)");
  b.estimado();
  const d = results.deflections;
  b.tabla(undefined, [
    ["Componente", "Deformación"],
    ["Contraflecha (pretensado)", `-${fmt(d.camber, 2)} cm`],
    ["Peso propio + cargas muertas", `+${fmt(d.instantDead, 2)} cm`],
    ["Sobrecarga de uso (instantánea)", `+${fmt(d.instantLive, 2)} cm`],
    ["Deformación diferida (fluencia)", `+${fmt(d.longTerm, 2)} cm`],
    ["Flecha activa (reglamentaria)", `${fmt(d.activeDeflection, 2)} cm`],
    [`Límite reglamentario (L/480)`, `${fmt(d.limits.l480, 2)} cm`],
  ], ["", "", "", "", "", "destacado", ""]);

  if (results.cantilever?.design) {
    voladizo(b, "6 bis. Voladizo", results.cantilever.inputs, results.cantilever.design,
      `Compresión en el ala inferior de la loseta (H30, 1 m de ancho). La ficha SHAP admite ${results.cantilever.limit !== undefined ? `hasta ${fmt(results.cantilever.limit, 2)} m para esta serie` : "un largo a consultar para esta serie"}, con capa de 4 a 6 cm.`,
      "Corte resistido solo por el hormigón de las almas (bw = 22 cm), sin contar el pretensado. Ficha SHAP: apuntalar el extremo, pelos Ø4,2 c/30 cm en las juntas, 1 Ø6 en el borde y desapuntalar a los 10 días.");
  }
  computo(b, "6 ter. Cómputo de Materiales", shapTakeoff(inputs, results), takeoffSettings, priceKeys.laborShap);

  b.seccion("7. Resumen de Verificaciones");
  b.tabla(undefined, [
    ["Verificación", "Solicitación", "Límite", "Estado"],
    ...results.checks.map((c) => {
      const dec = c.unit === "kgm" || c.unit === "kg" ? 0 : 2;
      return [`${c.label}${c.info ? ` — ${c.info}` : ""}`, `${fmt(c.value, dec)} ${c.unit}`, `${fmt(c.limit, dec)} ${c.unit}`, verdict(c.passed)];
    }),
  ]);
  b.nota("Servicio: (peso propio + cargas)·(L + 0,10)²/8 ≤ Madm de la ficha SHAP, criterio con el que el fabricante arma su tabla de luces máximas.");
  if (results.warnings.length > 0) b.texto(results.warnings.map((w) => `• ${w}`).join("\n"));

  b.seccion("8. Conclusión");
  b.veredicto(todo, todo ? "VERIFICA: la loseta cumple con todos los requisitos reglamentarios." : "NO VERIFICA: revisar los puntos marcados.");

  b.seccion("9. Consideraciones Generales y Recomendaciones de Montaje (Ficha SHAP)");
  b.lista("1. Transporte y acopio", [
    "Transporte: SHAP 60/120 apoyadas sobre su cara mayor con dos tirantes de 1 a 1,10 m (sección mínima 5×6 cm), uno próximo a cada extremo; máximo 8 losas de altura y voladizos de hasta 1,20 m. Asegurar con fajas.",
    "Acopio: piso firme y horizontal; en suelo virgen compactar y usar durmientes de madera o zapatas de hormigón de 0,25×0,25 m paralelas y niveladas.",
    "Pilas: tirantes alineados verticalmente, máximo 10 losas de altura y voladizos de hasta 0,60 m (SHAP 60/120). El tirante no debe sobresalir del borde de la losa.",
  ]);
  b.lista("2. Izado", [
    "Eslingas: dos eslingas de acero de Ø 3/8\" como mínimo, o cinta de nylon de 6 capas y 8 cm de ancho, abrazando la losa a 1,20 m o menos de cada extremo.",
    "Autoelevador: aceptable tomándolas por debajo con voladizo menor a 1,20 m en ambos extremos y separación de uñas mayor a 1,00 m. Si no se cumple, usar percha.",
    "Losas de 1,20 m: de a una (voladizos ≤ 1,20 m) o de a dos superpuestas (voladizos ≤ 0,80 m). Losas de 0,60 m: de a una o dos lado a lado (solo espesor > 16 cm) con voladizos ≤ 1,20 m; hasta cuatro limitando los voladizos a 0,80 m.",
  ]);
  b.lista("3. Apoyos", [
    "Profundidad de apoyo: 7 cm o más en la dirección de la luz; puede reducirse provisoriamente a 3,5 cm hasta vincular la losa con hormigón armado o ensanchar el apoyo.",
    "Superficie: dos superficies coplanares de hormigón o acero sin protuberancias, que tomen al menos 2/3 del ancho de la losa. No apoyar sobre material cerámico, madera, plástico ni yeso.",
    "Condiciones: dos apoyos, no más; nunca a lo largo del borde longitudinal. Con variaciones térmicas de más de 20 °C dejar 0,5 cm de separación con elementos no estructurales.",
    "Montaje: no necesitan apuntalarse (autorresistentes).",
  ]);
  b.lista("4. Juntas y nivelación", [
    "Nivelación: antes de llenar las juntas ajustar las diferencias de flecha con puntales para las más bajas y carga muerta para las más altas.",
    `Llenado: limpiar y humedecer los bordes; llenar con mortero de cemento 1:3 u hormigón H30 con piedra binder (agregado máx. 12 mm), compactando por varillado. Consumo: ${slab.mortar ?? "-"} litros por metro de junta.`,
    "Curado: tres días sin caminar ni cargar las losas. Recién después: voladizos, capas de compresión y mamposterías.",
  ]);
  b.lista("5. Capa de compresión", [
    "Cuándo: carga mayor a la admisible de la losa sola, cargas predominantemente móviles, cargas puntuales que superen el 50 % de la solicitación admisible, flechas que varíen más del 40 % entre losas contiguas y zonas sísmicas.",
    "Espesor y material: 4 a 6 cm de hormigón H20 o superior, con malla Q131 o Q188. Llenar las juntas 72 h antes. No hace falta apuntalar; con más espesor, llenar por capas de 5 cm o apuntalar.",
    "Adherencia: instantes antes de hormigonar pintar la losa con adherente tipo Sikalátex (o lechada de cemento, agua y Sika-Cim en partes iguales).",
    "Voladizos: siempre con capa de 4 a 6 cm. SHAP 30 hasta 1,20 m; SHAP 60/120 series 1 y 2 (10 a 24 cm) hasta 1,40 m; serie 3 (16 a 24 cm) y espesores 26 y 30 hasta 1,00 m; series 4 hasta 0,40 m. Apuntalar el extremo; desapuntalar a los 10 días.",
  ]);
  b.lista("6. Pases de instalaciones", [
    "Recortes: hasta el 35 % del ancho de la losa, sin límite de longitud, verificando la flexión de ese sector.",
    "Recortes mayores: disponer un soporte (chapa y planchuelas con varillas roscadas) que suspenda las losas cortadas y lleve la carga a losas, muros o vigas adyacentes.",
  ]);
  b.lista("7. Cielorrasos aplicados", [
    "Solo con sobrecargas de baja intensidad (hasta 350 kg/m²) que no varíen rápidamente, y diferencia de temperatura entre la cara superior y el cielorraso menor a 15 °C.",
    "Junta elástica de 5 mm en los bordes longitudinales y alrededor de la losa. Si no se cumplen las condiciones, cielorraso suspendido (alambre galvanizado en la junta cada 0,40 m).",
  ]);
  detalles(b, "10. Detalles Constructivos (Ficha SHAP)", shapFigureSet(geometry.hasTopping, !!results.cantilever));

  return {
    app: PRODUCTO, nombreBase: "memoria_entrepiso_shap",
    titulo: "Verificación de losa hueca pretensada SHAP",
    subtitulo: "Ficha técnica SHAP LHP rev. 0.7 — CIRSOC 201",
    producto: PRODUCTO,
    datos: [
      ["Elemento", designation(selection.line, slab)],
      ["Luz de cálculo", `${fmt(geometry.span, 2)} m`],
      ["Capa de compresión", geometry.hasTopping ? `${fmt(geometry.toppingThickness * 100, 1)} cm, H${inputs.materials.concreteGrade}` : "No"],
      ["Carga muerta adicional", `${fmt(inputs.loads.deadLoad, 0)} kg/m²`],
      ["Sobrecarga de uso", `${fmt(inputs.loads.liveLoad, 0)} kg/m²`],
    ],
    resultados: [
      ["Momento último / φMn", `${fmt(results.forces.momentUltimate, 0)} / ${fmt(results.capacity.phiMn, 0)} kgm`],
      ["Flecha activa", `${fmt(d.activeDeflection, 2)} cm (límite ${fmt(d.limits.l480, 2)})`],
      ["Conclusión", verdict(todo)],
    ],
    proyecto: project,
    bloques: b.bloques,
  };
};

// ---------------------------------------------------------------------------------------------- steel deck
export const memoriaSteelDeck = (
  inputs: SteelDeckInputs, r: SteelDeckResult, project: ProjectInfo, takeoffSettings: TakeoffSettings = DEFAULT_TAKEOFF_SETTINGS,
): MemoriaNeutra | undefined => {
  if (!r.valid) return undefined;
  const { section: s, flexure: fx, shear: sh, deflection: df, table: tb, unshored: un } = r;
  const hc = inputs.topping / 10;
  const h = r.totalThickness / 10;
  const todo = r.checks.every((c) => c.passed);
  const fyKg = DECK.Fy / 0.0980665;
  const fcKg = inputs.concreteGrade / 0.0980665;
  const tramos = inputs.spans === 1 ? "simple" : inputs.spans === 2 ? "doble" : "triple o más";
  const b = new Constructor();

  b.seccion("1. Datos Generales");
  b.tabla(undefined, [
    ["Sistema", "Placa colaborante Alcor 75 (steel deck)"],
    ["Calibre", `${s.gauge} (chapa de ${fmt(s.t, 2)} mm)`],
    ["Hormigón sobre cresta (hc)", `${inputs.topping} mm`],
    ["Espesor total de losa (h)", `${r.totalThickness} mm`],
    ["Hormigón", `H${inputs.concreteGrade}`],
    ["Separación entre apoyos (L)", `${fmt(inputs.span, 2)} m (entre ejes)`],
    ["Tramos de placa al hormigonar", tramos],
    ["Conectores de corte", inputs.connectors ? `sí, Ø ${DECK.connector.diameter} en cada valle` : "no"],
    ["Fuente de datos", "Manual Técnico Placa Colaborante Alcor 75 (2025, rev. 00)"],
  ]);
  b.texto(
    "Normas y criterio: la capacidad de carga se toma de las tablas del fabricante, desarrolladas según el Manual de Diseño SDI/ANSI C-2011 " +
    "(Steel Deck Institute) para losa de un tramo simplemente apoyada. Se agregan verificaciones teóricas independientes según SDI C-2017 y " +
    "CIRSOC 201-05, con las combinaciones de CIRSOC 101/201 (1,2 D + 1,6 L). Unidades: kg, m, cm.");

  esquemas(b, svgsDe(createElement(DeckSchemes, { inputs, r })), DECK_SCHEMES_NOTE,
    svgsDe(createElement(Vista3DSvg, { escena: escenaDeck(inputs, r) }))[0]);

  b.seccion("2. Materiales y Propiedades de la Sección");
  b.tabla(undefined, [
    ["Propiedad", "Valor"],
    ["Acero ZAR 250, Fy", `${DECK.Fy} MPa (${fmt(fyKg, 0)} kg/cm²)`],
    ["Hormigón, f'c", `${inputs.concreteGrade} MPa (${fmt(fcKg, 0)} kg/cm²)`],
    ["Área de acero, As", `${fmt(s.As, 2)} cm²/m`],
    ["Inercia efectiva de la chapa, Isf", `${fmt(s.Ix, 1)} cm⁴/m`],
    ["Módulos Sx+ / Sx−", `${fmt(s.SxTop, 1)} / ${fmt(s.SxBot, 1)} cm³/m`],
    ["Baricentro de la chapa, yb = Isf/Sx−", `${fmt(fx.yBot, 2)} cm`],
    ["Volumen de hormigón", `${fmt(r.concrete.volume, 3)} m³/m²`],
    ["Ec = 4700·√f'c", `${fmt(df.Ec * 0.0980665, 0)} MPa`],
  ]);
  b.nota("As, Isf, Sx, pesos y volúmenes: tablas del manual Alcor 75.");

  b.seccion("3. Análisis de Cargas (por metro de ancho)");
  const cargas: string[][] = [
    ["Concepto", "Valor"],
    ["Peso propio hormigón (manual, punto 3)", `${fmt(r.concrete.weight, 0)} kg/m²`],
    [`Peso propio placa cal. ${s.gauge}`, `${fmt(s.weight, 1)} kg/m²`],
    ["Peso propio del sistema (incluido en las tablas)", `${fmt(r.systemWeight, 1)} kg/m²`],
    ["Carga muerta adicional (contrapiso, solado, cielorraso)", `${fmt(inputs.deadLoad, 0)} kg/m²`],
    ["Sobrecarga de uso", `${fmt(inputs.liveLoad, 0)} kg/m²`],
  ];
  if (r.loadFactor !== 1) cargas.push(["Factor por cargas puntuales (manual: carga equivalente +30 %)", `× ${fmt(r.loadFactor, 2)}`]);
  cargas.push(["Carga superpuesta qs", `${fmt(r.superimposed, 0)} kg/m²`]);
  b.tabla(undefined, cargas, cargas.map((_, i) => (i === cargas.length - 1 ? "destacado" : "")));

  b.seccion("4. Verificación de la Capacidad de Carga (Tablas del Fabricante)");
  b.texto(
    "Las tablas de sobrecarga admisible de Alcor son el mínimo entre flexión, corte simple, corte por deslizamiento (adherencia placa-hormigón, shear bond) " +
    "y flecha ≤ L/360, según SDI/ANSI C-2011 y con hormigón H21 y 5 cm mínimo sobre la cresta. Descuentan el peso propio de placa, malla y hormigón y " +
    "aplican los factores de seguridad. La adherencia se determina con ensayos del fabricante (constantes m-k no publicadas), por eso esta verificación " +
    "gobierna y se toma de la tabla sin recalcularla. Valen si la placa se fija a los apoyos en todos los valles antes de hormigonar.");
  b.texto(`Tabla: ${tb.name}, calibre ${s.gauge}, losa de ${r.totalThickness} mm. Interpolación lineal en la luz:`);
  if (tb.outOfRange) {
    b.eq(`L = ${fmt(inputs.span, 2)} m > 5,00 m: fuera de la tabla, no se puede verificar con el manual.`);
  } else if (tb.spanLo === tb.spanHi) {
    b.eq(`qadm(L = ${fmt(tb.spanLo, 2)} m) = ${fmt(tb.value, 0)} kg/m²${tb.belowRange ? " (luz menor que 1,80 m: se toma el valor de 1,80 m)" : ""}`);
  } else {
    b.eq(`qadm = ${fmt(tb.qLo)} + (${fmt(tb.qHi)} − ${fmt(tb.qLo)})·(${fmt(inputs.span, 2)} − ${fmt(tb.spanLo, 2)})/(${fmt(tb.spanHi, 2)} − ${fmt(tb.spanLo, 2)}) = ${fmt(tb.value, 0)} kg/m²`);
  }
  b.eq(`qs = ${fmt(r.superimposed, 0)} kg/m² ${r.superimposed <= tb.value && !tb.outOfRange ? "≤" : ">"} qadm = ${fmt(tb.value, 0)} kg/m²`);
  b.veredicto(r.checks[0].passed, `Capacidad de carga: ${verdict(r.checks[0].passed)}`);
  if (tb.value >= 2000) b.nota("La tabla está topada en 2000 kg/m².");

  b.seccion("5. Etapa Constructiva: Longitud sin Apuntalar");
  b.texto(
    "Durante el hormigonado la placa sola resiste su peso, el del hormigón fresco y una carga de construcción de 100 kg/m² (o 200 kg puntual al centro). " +
    "La Tabla N° 1 del manual limita la tensión de trabajo a 1560 kg/cm² y la flecha a L/180 o 19 mm (criterio SDI), según la cantidad de tramos continuos.");
  b.eq(`Lmáx (${inputs.spans === 1 ? "simple" : inputs.spans === 2 ? "doble" : "triple"}) = ${fmt(un.maxLength, 2)} m${un.interpolated ? " (interpolada entre 55 y 80 mm)" : ""} — L = ${fmt(inputs.span, 2)} m → ${un.required ? "REQUIERE APUNTALAMIENTO" : "NO REQUIERE APUNTALAMIENTO"}`);
  if (un.required) b.eq(`${un.shoreLines} línea(s) de puntales por tramo: luz entre puntales ${fmt(un.subSpan, 2)} m ≤ ${fmt(un.subSpanMax, 2)} m (placa continua sobre los puntales)`);

  b.seccion("6. Verificaciones Teóricas Complementarias");
  b.texto(
    `Justifican la tabla del fabricante con los datos publicados de la sección. Estados límite últimos con qu = 1,2·(pp + Dadic) + 1,6·L = ` +
    `1,2·(${fmt(r.systemWeight, 1)} + ${fmt(inputs.deadLoad * r.loadFactor, 0)}) + 1,6·${fmt(inputs.liveLoad * r.loadFactor, 0)} = ${fmt(fx.wu, 0)} kg/m.`);
  b.sub("6.1 Flexión de la sección compuesta (SDI C-2017, CIRSOC 201)");
  b.texto("La placa actúa como armadura inferior y fluye entera; compresión con el bloque rectangular de Whitney.");
  b.eq(`T = As·Fy = ${fmt(s.As, 2)}·${fmt(fyKg, 0)} = ${fmt(fx.T, 0)} kg/m`);
  b.eq(`a = T/(0,85·f'c·b) = ${fmt(fx.T, 0)}/(0,85·${fmt(fcKg, 0)}·100) = ${fmt(fx.a, 2)} cm ${fx.blockInTopping ? "≤" : ">"} hc = ${fmt(hc, 1)} cm`);
  b.eq(`d = h − yb = ${fmt(h, 1)} − ${fmt(fx.yBot, 2)} = ${fmt(fx.d, 2)} cm`);
  b.eq(`Fluencia total de la chapa: c = a/β1 = ${fmt(fx.c, 2)} cm; ε sup. chapa = 0,003·(hc − c)/c = ${fmt(0.003 * (hc - fx.c) / fx.c, 5)} ${fx.fullYield ? "≥" : "<"} εy = ${fmt(DECK.Fy / 200000, 5)}`);
  b.eq(`Mn = T·(d − a/2) = ${fmt(fx.T, 0)}·(${fmt(fx.d, 2)} − ${fmt(fx.a / 2, 2)})/100 = ${fmt(fx.Mn, 0)} kgm/m; φ·Mn = ${fmt(fx.phi, 1)}·${fmt(fx.Mn, 0)} = ${fmt(fx.phiMn, 0)} kgm/m`);
  b.eq(`Mu = qu·L²/8 = ${fmt(fx.wu, 0)}·${fmt(inputs.span, 2)}²/8 = ${fmt(fx.Mu, 0)} kgm/m`);
  b.veredicto(r.checks[1].passed, `Flexión: ${verdict(r.checks[1].passed)}`);

  b.sub("6.2 Corte vertical (SDI C-2017, CIRSOC 201 art. 11.3)");
  b.texto("Resistencia del hormigón en toda el área de hormigón por metro de ancho (losa y nervios). No se suma el aporte de las almas de la chapa (del lado seguro).");
  b.eq(`φ·Vc = 0,75·0,17·√f'c·Ac = 0,75·0,17·√${inputs.concreteGrade} MPa·${fmt(sh.Ac, 0)} cm² = ${fmt(sh.phiVn, 0)} kg/m`);
  b.eq(`Vu = qu·L/2 = ${fmt(fx.wu, 0)}·${fmt(inputs.span, 2)}/2 = ${fmt(sh.Vu, 0)} kg/m (en el apoyo)`);
  b.veredicto(r.checks[2].passed, `Corte: ${verdict(r.checks[2].passed)}`);

  b.sub("6.3 Flecha en servicio (SDI C-2017)");
  b.texto(
    `Inercia de cálculo Id = (Iu + Ic)/2 en unidades de hormigón, n = Es/Ec = ${fmt(df.n, 2)}. El hormigón de los nervios se toma con su ancho medio ` +
    `Wr/Cs = ${fmt(df.ribRatio, 2)}, deducido del volumen del manual. Se verifica la carga superpuesta completa contra L/360, el límite de las tablas.`);
  b.eq(`Fisurada: b·ycc²/2 = n·As·(d − ycc) → ycc = ${fmt(df.ycc, 2)} cm; Ic = b·ycc³/3 + n·As·(d − ycc)² + n·Isf = ${fmt(df.Ic, 0)} cm⁴/m`);
  b.eq(`No fisurada: ycc = ${fmt(df.yccU, 2)} cm; Iu = ${fmt(df.Iu, 0)} cm⁴/m → Id = ${fmt(df.Id, 0)} cm⁴/m`);
  b.eq(`δ = 5·qs·L⁴/(384·Ec·Id) = ${fmt(df.delta, 3)} cm ${df.delta <= df.limit ? "≤" : ">"} L/360 = ${fmt(df.limit, 3)} cm`);
  b.veredicto(r.checks[3].passed, `Flecha: ${verdict(r.checks[3].passed)}`);
  b.nota("En todos los puntos de las Tablas N° 2 y 3 estas tres verificaciones dan relaciones de uso menores que 1 (flexión hasta 0,95, corte hasta 0,82 y flecha hasta 0,92): la capacidad tabulada queda limitada por la adherencia, que solo se determina por ensayo. Por eso se adopta la tabla como verificación determinante.");

  b.seccion("7. Reacciones de Servicio sobre las Vigas");
  b.texto(`Carga total de servicio: pp + qs = ${fmt(r.systemWeight, 1)} + ${fmt(r.superimposed, 0)} = ${fmt(r.systemWeight + r.superimposed, 0)} kg/m², tramos simplemente apoyados (hipótesis de las tablas).`);
  b.tabla(undefined, [
    ["Viga interior (dos tramos de L)", `${fmt(r.reactions.interior, 0)} kg/m`],
    ["Viga de borde (un tramo)", `${fmt(r.reactions.edge, 0)} kg/m`],
  ]);
  b.nota("Si la placa se deja continua, la viga interior recibe más (hasta 1,25 veces en dos tramos). Las vigas se diseñan como compuestas solo con conectores.");

  if (r.cantilever) {
    voladizo(b, "7 bis. Voladizo", r.cantilever.inputs, r.cantilever.design,
      `En voladizo la placa es solo encofrado perdido (manual Alcor). Compresión en la cara inferior de los nervios, con su ancho medio por metro (Wr/Cs = ${fmt(df.ribRatio, 2)}).`,
      "Corte resistido por el hormigón (Ac del manual), sin aporte de la chapa. Apuntalar durante el hormigonado: el manual remite al departamento técnico de Alcor para la longitud sin puntales en voladizo.");
  }

  if (r.vibration && inputs.vibration) {
    const v = r.vibration;
    b.seccion("7 ter. Vibraciones por Caminata (AISC Design Guide 11, 2.ª ed.)");
    b.texto(
      `Uso: ${OCCUPANCY_LIMITS[inputs.vibration.occupancy].label}, límite a0/g = ${fmt(v.limit * 100, 1)} %; amortiguamiento β = ${fmt(inputs.vibration.damping, 2)}. ` +
      `Peso para vibraciones: pp + muerta adicional + sobrecarga presente = ${fmt(r.systemWeight, 1)} + ${fmt(inputs.deadLoad)} + ${fmt(inputs.vibration.liveLoad)} = ${fmt(v.weight, 1)} kg/m². ` +
      `Hormigón con E dinámico = 1,35·Ec = ${fmt(v.EcDyn)} kg/cm² (n = ${fmt(v.nDyn, 2)}).`);
    b.eq(`Paño de losa: Iu = ${fmt(v.IuDyn)} cm⁴/m; Δj = 5·w·L⁴/(384·E·I) = ${fmt(v.slab.delta, 3)} cm; fj = 0,18·√(g/Δj) = ${fmt(v.slab.fn, 2)} Hz`);
    b.eq(`de = hc + dd/2 = ${fmt(v.de, 2)} cm; Ds = de³/12 = ${fmt(v.Ds, 1)} cm⁴/cm; Dj = ${fmt(v.slab.D, 1)} cm⁴/cm; Bj = 2,0·(Ds/Dj)^¼·L ≤ ⅔·Lviga = ${fmt(v.slab.B, 2)} m; Wj = ${fmt(v.slab.W)} kg`);
    if (v.beam) {
      b.eq(`Paño de viga: Ig = ${fmt(inputs.vibration.beamInertia)} cm⁴, Lg = ${fmt(inputs.vibration.beamSpan, 2)} m; Δg = ${fmt(v.beam.delta, 3)} cm; Bg = 1,8·(Dj/Dg)^¼·Lg ≤ ⅔·ancho del piso = ${fmt(v.beam.B, 2)} m; Wg = ${fmt(v.beam.W)} kg`);
    }
    b.eq(`fn = 0,18·√(g/(Δj${v.beam ? " + Δg" : ""})) = ${fmt(v.fn, 2)} Hz; W = ${v.beam ? "(Δj·Wj + Δg·Wg)/(Δj + Δg) = " : ""}${fmt(v.W)} kg`);
    b.eq(`ap/g = P0·e^(−0,35·fn)/(β·W) = 0,29 kN·e^(−0,35·${fmt(v.fn, 2)})/(${fmt(inputs.vibration.damping, 2)}·${fmt(v.W)} kg) = ${fmt(v.ratio * 100, 3)} % ${v.ratio <= v.limit ? "≤" : ">"} ${fmt(v.limit * 100, 1)} %`);
    b.nota("No se suma el peso propio de la viga (del lado seguro). La inercia de la viga la provee el proyectista (sección compuesta transformada). Con fn > 9 Hz la guía recomienda verificar además la rigidez ante carga puntual.");
  }

  computo(b, "7 quater. Cómputo de Materiales", deckTakeoff(inputs, r), takeoffSettings, priceKeys.laborDeck);

  b.seccion("8. Resumen de Verificaciones");
  b.tabla(undefined, [
    ["Verificación", "Solicitación", "Límite", "Estado"],
    ...r.checks.map((c) => {
      const dec = c.unit === "cm" || c.unit === "% g" ? 3 : 0;
      return [`${c.label}${c.info ? ` — ${c.info}` : ""}`, `${fmt(c.value, dec)} ${c.unit}`, `${fmt(c.limit, dec)} ${c.unit}`, verdict(c.passed)];
    }),
  ]);
  if (r.warnings.length > 0) b.texto(r.warnings.map((w) => `• ${w}`).join("\n"));

  b.seccion("9. Conclusión");
  b.veredicto(todo, todo
    ? `VERIFICA: losa Alcor 75 cal. ${s.gauge} de ${r.totalThickness} mm${un.required ? `, con ${un.shoreLines} línea(s) de puntales por tramo durante el hormigonado` : ", sin apuntalar"}.`
    : "NO VERIFICA: revisar los puntos marcados.");

  b.seccion("10. Disposiciones Constructivas (Manual Alcor 75)");
  b.lista("1. Fijación y uniones", [
    "Antes de hormigonar fijar la placa a la estructura de apoyo en todos los valles con clavo de disparo, tornillo autoperforante o punto de soldadura (condición de validez de las tablas).",
    "Unión longitudinal placa-placa con tornillos autoperforantes T1 punta mecha 8 × 9/16\" cada 30/40 cm, en la pestaña del borde hembra.",
    "Placas con los valles lisos sobre las vigas; la primera con el borde macho hacia el interior de la losa, bien encuadrada, y el hembra de la siguiente sobre el macho. En los medios valles a los lados de cada unión, una fijación de cada lado. En apoyos que quedan ocultos, tirar un hilo de referencia al eje del perfil (guía rápida).",
    "Con soldadura en calibre 22, soldar a través de una arandela Ø 10 mm. En vigas de hormigón, taco de fijación rápida o clavo de disparo: uno por valle en vigas transversales y uno cada 40 cm como máximo en las longitudinales.",
    `Unión transversal sobre las vigas con pisada mínima de ${DECK.minEndBearing} cm por placa. Bordes longitudinales apoyados al menos ${DECK.minSideBearing} cm sobre vigas o muros; si no, apuntalar el borde libre hasta el fragüe.`,
    ...(inputs.connectors ? [`Conectores Ø ${DECK.connector.diameter}, uno por valle (${DECK.connector.perMeter} por metro), con resistencia al corte de ${fmt(DECK.connector.shear)} kg y sobresaliendo al menos ${fmt(DECK.connector.aboveCrest, 1)} mm de la cresta.`] : []),
  ]);
  b.lista("2. Apuntalamiento", [
    "Puntales equidistantes en cada tramo, sin superar las longitudes de la Tabla N° 1, con tablas de 30 cm de ancho como mínimo.",
    "Retirarlos cuando el hormigón alcance el 80 % de su resistencia (no antes de 10 días, según el manual; la guía rápida de instalación indica 17 días de llenada la losa), manteniendo la humedad para el curado.",
    "Sin viga ni perfil en un borde longitudinal, apuntalarlo con una línea provisoria hasta el fragüe. En voladizos, el apuntalamiento temporal se consulta con el fabricante.",
    "Con alisado mecánico (helicóptero) disponer puntales adicionales para no afectar la adherencia.",
  ]);
  b.lista("3. Hormigón y armaduras", [
    "Hormigón H21 como mínimo. No concentrar el hormigón en un punto ni acumularlo en el centro del tramo (deforma la placa sin arreglo): volcarlo sobre los apoyos y distribuirlo hacia el centro; con bomba, la manguera a 30 cm de la placa como máximo. Carretillas sobre tablones y acopio de materiales solo sobre las vigas.",
    `Malla de retracción ${DECK.mesh.name} (${fmt(DECK.mesh.area, 2)} cm²/m) a ${fmt(DECK.mesh.cover, 1)} cm de la cara superior. No es armadura resistente.`,
    "En placas de varios tramos, armadura superior (negativa) sobre los apoyos según cálculo del ingeniero estructural.",
    "En voladizos la placa es solo encofrado perdido: armadura superior en toda la longitud según cálculo de hormigón armado.",
    "En plenos, aberturas o perforaciones que comprometan la placa, refuerzos, apoyos o armaduras de borde. Los pases no previstos se cortan con disco diamantado (hormigón) y disco de corte (placa); prohibido perforar con herramientas de impacto.",
  ]);
  b.lista("4. Cargas especiales", [
    "Cargas puntuales: carga uniforme equivalente amplificada un 30 % y verificación de punzonamiento. En estacionamientos se recomiendan 7,5 cm sobre la cresta (15 cm total).",
    "Cargas móviles: estado de carga especial (las tablas son para cargas estáticas uniformes).",
    "Muros transversales a la placa: carga puntual en el tramo; sus solicitaciones más las del resto no deben superar las de la sobrecarga tabulada.",
  ]);
  b.lista("5. Acopio e instalación", [
    "No dejar las placas a la intemperie ni con productos químicos; acopiar sobre tirantes de madera con pendiente, sin cargas que las deformen.",
    "Tablones sobre la placa para el tránsito. Placas limpias (sin virutas) antes de hormigonar. No dejar placas sueltas al final de la jornada.",
  ]);
  detalles(b, "11. Detalles Constructivos (Alcor 75)", alcorFigureSet({ connectors: inputs.connectors, shored: un.required, cantilever: !!r.cantilever }));

  return {
    app: PRODUCTO, nombreBase: "memoria_entrepiso_steeldeck",
    titulo: "Verificación de losa con placa colaborante",
    subtitulo: "Alcor 75 — SDI C-2017 / CIRSOC 201",
    producto: PRODUCTO,
    datos: [
      ["Sistema", `Alcor 75, calibre ${s.gauge}, losa de ${r.totalThickness} mm`],
      ["Separación entre apoyos", `${fmt(inputs.span, 2)} m`],
      ["Hormigón", `H${inputs.concreteGrade}, ${inputs.topping} mm sobre cresta`],
      ["Carga muerta adicional", `${fmt(inputs.deadLoad, 0)} kg/m²`],
      ["Sobrecarga de uso", `${fmt(inputs.liveLoad, 0)} kg/m²`],
    ],
    resultados: [
      ["Capacidad (tabla del fabricante)", `${fmt(r.superimposed, 0)} ≤ ${fmt(tb.value, 0)} kg/m²`],
      ["Apuntalamiento al hormigonar", un.required ? `${un.shoreLines} línea(s) por tramo` : "No requiere"],
      ["Conclusión", verdict(todo)],
    ],
    proyecto: project,
    bloques: b.bloques,
  };
};
