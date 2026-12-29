// Memoria de cálculo en el formato neutro de la plataforma (`shared/ingro_brand/memoria`): TypeScript puro, sin React.
// La página la muestra con `components/MemoriaDialog.tsx` y la ventana de escritorio (`run_local.py`) pide el mismo JSON
// para sacarlo en PDF, Word y texto con el membrete, la carátula y el índice del resto de las herramientas.

import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { CalculationResult, InputState, VerificationCheck } from "../types";
import { DeckSchemes, DECK_SCHEMES_NOTE, ShapSchemes, SHAP_SCHEMES_NOTE } from "../components/Schemes";
import { FigureSet, alcorFigureSet, shapFigureSet } from "../components/CatalogFigures";
import { Vista3DSvg, VISTA_3D_NOTA } from "../components/Vista3D";
import { escenaDeck, escenaShap } from "./escena3d";
import { designation, ESTIMATED_CHECKS_NOTE, MN_OVER_MADM, MPA_TO_KGCM2, SLAB_FC, TENDON_COVER } from "../constants";
import { fmt, fmtCheck } from "./format";
import { DECK, LOAD_TABLE_CAP } from "../steelDeck/alcor75";
import { CANTILEVER_COVER, CantileverDesign, CantileverInputs, REBAR_FY_MPA, barsLabel } from "./cantilever";
import { nombreCombinacion } from "./combinaciones";
import { OCCUPANCY_LIMITS, SteelDeckInputs, SteelDeckResult } from "./steelDeck";
import { costosDe, tablaComputo, tablaCosto } from "./tablas";
import { DEFAULT_TAKEOFF_SETTINGS, Takeoff, TakeoffSettings, deckTakeoff, priceKeys, shapTakeoff } from "./takeoff";
import { Tema, recomendacionesDeck, recomendacionesShap } from "./recomendaciones";
import type { ProjectInfo } from "./projectFile";

type TipoBloque =
  | "titulo" | "seccion" | "sub" | "texto" | "dato" | "nota" | "ok" | "nok" | "sep" | "tabla" | "figura";

export interface BloqueNeutro {
  tipo: TipoBloque;
  texto?: string;
  filas?: string[][]; // tabla: la primera fila es el encabezado
  estilos?: string[]; // tabla: "", "rubro" o "destacado" por fila
  svg?: string; // figura: dibujo SVG autónomo (Python lo pasa a imagen); `texto` es la leyenda
  archivo?: string; // figura: imagen de catálogo, ruta relativa a www/ (Python la lee del disco)
  src?: string; // figura: dirección de esa imagen en la página
}

export interface MemoriaNeutra {
  app: "INGROMA Entrepisos";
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
const signo = (value: number, limit: number) => (value <= limit ? "≤" : ">");
const ultima = (D: number, L: number, dec = 1) =>
  (nombreCombinacion(D, L) === "1,4·D" ? `1,4·${fmt(D, dec)}` : `1,2·${fmt(D, dec)} + 1,6·${fmt(L, dec)}`);

// Las secciones y los subtítulos se numeran solos, en el orden en que se agregan
class Constructor {
  bloques: BloqueNeutro[] = [];
  private n = 0;
  private k = 0;
  seccion(t: string) { this.k = 0; this.bloques.push({ tipo: "seccion", texto: `${++this.n}. ${t}` }); }
  sub(t: string) { this.bloques.push({ tipo: "sub", texto: `${this.n}.${++this.k} ${t}` }); }
  texto(t: string) { this.bloques.push({ tipo: "texto", texto: t }); }
  eq(t: string) { this.bloques.push({ tipo: "dato", texto: t }); }
  nota(t: string) { this.bloques.push({ tipo: "nota", texto: t }); }
  estimado() { this.nota("Verificación con valores de sección estimados (ver «Propiedades de la sección»): sirve para predimensionar, no para decidir."); }
  tabla(filas: string[][], estilos?: string[]) {
    this.bloques.push({ tipo: "tabla", filas, estilos: estilos ?? filas.map(() => "") });
  }
  figuraSvg(svg: string, leyenda: string) { this.bloques.push({ tipo: "figura", svg, texto: leyenda }); }
  puntos(items: string[]) { this.texto(items.map((i) => `• ${i}`).join("\n")); }
  temas(temas: Tema[]) { for (const [titulo, puntos] of temas) { this.sub(titulo); this.puntos(puntos); } }
  // El veredicto de las verificaciones cuyo nombre empieza con `prefijo`
  veredicto(checks: VerificationCheck[], prefijo: string, texto = prefijo) {
    for (const c of checks.filter((x) => x.label.startsWith(prefijo))) {
      this.bloques.push({ tipo: c.passed ? "ok" : "nok", texto: `${texto}: ${verdict(c.passed)}${c.info ? `. ${c.info}.` : ""}` });
    }
  }
  resumen(checks: VerificationCheck[]) {
    this.tabla([
      ["Verificación", "Solicitación", "Límite", "Uso", "Estado"],
      ...checks.map((c) => [
        `${c.label}${c.estimated ? " (estimada)" : ""}${c.info ? ` — ${c.info}` : ""}`,
        `${fmtCheck(c.value, c.unit)} ${c.unit}`, `${fmtCheck(c.limit, c.unit)} ${c.unit}`,
        c.limit > 0 ? `${fmt((100 * Math.abs(c.value)) / c.limit, 0)} %` : "—", verdict(c.passed),
      ]),
    ]);
  }
  conclusion(ok: boolean, t: string) {
    this.seccion("Conclusión");
    this.bloques.push({ tipo: ok ? "ok" : "nok", texto: ok ? `VERIFICA: ${t}` : "NO VERIFICA: revisar los puntos marcados." });
  }
}

// ---------------------------------------------------------------------------------------------- figuras
// Los esquemas del caso (componentes React, SVG con estilos en línea) se pasan a SVG autónomo: uno por dibujo.
const svgsDe = (el: Parameters<typeof renderToStaticMarkup>[0]): string[] =>
  renderToStaticMarkup(el)
    .split(/(?=<svg[ >])/)
    .filter((s) => s.startsWith("<svg"))
    .map((s) => s.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" '));

const esquemas = (b: Constructor, svgs: string[], nota: string, vista3d: string) => {
  b.seccion("Esquemas");
  svgs.forEach((svg, i) => b.figuraSvg(svg, i === 0 ? "Corte transversal" : "Esquema longitudinal"));
  b.nota(nota);
  b.figuraSvg(vista3d, "Vista 3D");
  b.nota(VISTA_3D_NOTA);
};

// Detalles constructivos del fabricante marcados para la memoria. `src` es la dirección de la imagen dentro de www/.
const detalles = (b: Constructor, title: string, set: FigureSet) => {
  b.seccion(title);
  for (const f of set.figures.filter((x) => x.report)) {
    b.bloques.push({
      tipo: "figura", src: f.src, archivo: f.src.replace(/^[a-z]+:\/\/[^/]+/i, "").replace(/^\.?\//, ""), texto: `${f.title}. ${f.caption}`,
    });
  }
  b.nota(`Dibujos de: ${set.source}`);
};

// ---------------------------------------------------------------------------------------------- voladizo
const voladizo = (b: Constructor, checks: VerificationCheck[], inputs: CantileverInputs, d: CantileverDesign, notas: { compresion: string; corte: string }) => {
  const Lv = fmt(inputs.length, 2), P = fmt(inputs.edgeLoad);
  b.seccion("Voladizo");
  b.texto(
    `Voladizo de ${Lv} m desde la cara del apoyo, con una carga permanente de borde P = ${P} kg/m. Momento negativo en el ` +
    `empotramiento con armadura superior de acero ADN ${REBAR_FY_MPA} (CIRSOC 201-25, φ = 0,9). ${notas.compresion}`);
  b.eq(`MD = qD·Lv²/2 + P·Lv = ${fmt(d.wDead, 1)}·${Lv}²/2 + ${P}·${Lv} = ${fmt(d.MD)} kgm/m; ML = ${fmt(d.wLive)}·${Lv}²/2 = ${fmt(d.ML)} kgm/m`);
  b.eq(`Mu = ${ultima(d.MD, d.ML, 0)} = ${fmt(d.Mu)} kgm/m; Vu = ${ultima(d.VD, d.VL, 0)} = ${fmt(d.Vu)} kg/m`);
  b.eq(`d = h − ${fmt(CANTILEVER_COVER, 1)} = ${fmt(d.d, 1)} cm; b comprimido = ${fmt(d.b, 1)} cm; f'c = ${fmt(d.fc)} MPa; fy = ${REBAR_FY_MPA} MPa`);
  if (d.sectionOk) {
    b.eq(`As = 0,85·f'c·b·d/fy·(1 − √(1 − 2·Mu/(φ·0,85·f'c·b·d²))) = ${fmt(d.AsReq, 2)} cm²/m; As,mín = 0,0018·100·h = ${fmt(d.AsMin, 2)} cm²/m`);
    b.eq(`Se adopta ${barsLabel(d.bars)} = ${fmt(d.bars?.area ?? 0, 2)} cm²/m → a = ${fmt(d.a, 2)} cm; φMn = ${fmt(d.phiMn)} kgm/m`);
  } else {
    b.eq("2·Mu/(φ·0,85·f'c·b·d²) > 1: la sección no alcanza, aumentar el espesor.");
  }
  b.eq(`φVc = 0,75·0,66·λs·ρw^⅓·√f'c·bw·d = ${fmt(d.phiVc)} kg/m, con bw = ${fmt(d.bw, 1)} cm, ρw = ${fmt(d.rhoW, 4)} y λs = ${fmt(d.lambdaS, 2)} (Tabla 22.5.5.1)`);
  b.veredicto(checks, "Voladizo: longitud", "Longitud admitida por la ficha");
  b.veredicto(checks, "Voladizo: flexión", "Flexión negativa");
  b.veredicto(checks, "Voladizo: corte", "Corte");
  b.veredicto(checks, "Voladizo: espesor", "Espesor mínimo Lv/10 (Tabla 7.3.1.1)");
  b.nota(`${notas.corte} La armadura superior se prolonga dentro del tramo interior al menos el largo del voladizo más la longitud de anclaje.`);
};

const computo = (b: Constructor, takeoff: Takeoff, s: TakeoffSettings, laborKey: string) => {
  b.seccion("Cómputo de materiales");
  const cantidades = tablaComputo(takeoff, s);
  b.tabla(cantidades.filas, cantidades.estilos);
  b.nota(cantidades.nota);
  const costo = tablaCosto(costosDe(takeoff, s, laborKey), s);
  if (!costo) return;
  b.sub("Análisis económico");
  b.tabla(costo.filas, costo.estilos);
  b.nota(costo.nota);
};

// ---------------------------------------------------------------------------------------------- SHAP
export const memoriaShap = (
  inputs: InputState, r: CalculationResult, project: ProjectInfo, takeoffSettings: TakeoffSettings = DEFAULT_TAKEOFF_SETTINGS,
): MemoriaNeutra => {
  const { slab, section: s, capacity: cap, loads: q, forces, deflections: df, checks } = r;
  const { geometry, selection } = inputs;
  const nombre = designation(selection.line, slab);
  const capa = geometry.hasTopping;
  const t = capa ? geometry.toppingThickness * 100 : 0;
  const L = fmt(r.designSpan, 2);
  const todo = checks.every((c) => c.passed);
  const b = new Constructor();

  b.seccion("Datos generales");
  b.tabla([
    ["Dato", "Valor"],
    ["Losa hueca pretensada", nombre],
    ["Altura de la loseta (h)", `${fmt(slab.thickness, 1)} cm`],
    ["Momento admisible de servicio (Madm)", `${fmt(slab.madm)} kgm/m`],
    ["Luz libre", `${fmt(geometry.span, 2)} m`],
    ["Luz de cálculo (L = luz libre + 0,10 m)", `${L} m`],
    ["Capa de compresión", capa ? `${fmt(t, 1)} cm de H${inputs.materials.concreteGrade}, superficie ${geometry.isRoughSurface ? "rugosa" : "lisa"}` : "Sin capa"],
    ...(capa ? [["Puntales al hormigonar la capa", geometry.shored ? "Una línea al centro" : "Sin puntales"]] : []),
    ["Fuente de datos", "Ficha técnica SHAP LHP rev. 0.7"],
  ]);
  b.texto("Verificación por metro de ancho, con el CIRSOC 201-25 y las combinaciones de carga del CIRSOC 101-2025. Unidades: kg, m y cm.");

  esquemas(b, svgsDe(createElement(ShapSchemes, { inputs, slab, mesh: r.topping?.mesh })), SHAP_SCHEMES_NOTE,
    svgsDe(createElement(Vista3DSvg, { escena: escenaShap(inputs, slab) }))[0]);

  b.seccion("Análisis de cargas (por metro de ancho)");
  b.tabla([
    ["Carga", "Valor"],
    ["Peso propio de la loseta", `${fmt(q.self, 1)} kg/m`],
    ...(capa ? [["Peso de la capa de compresión", `${fmt(q.topping, 1)} kg/m`]] : []),
    ["Muerta adicional (pisos, cielorraso)", `${fmt(q.dead, 1)} kg/m`],
    ["Permanente (D)", `${fmt(q.permanent, 1)} kg/m`],
    ["Sobrecarga de uso (L)", `${fmt(q.live, 1)} kg/m`],
    [`Última (qu = ${q.combination})`, `${fmt(q.ultimate, 1)} kg/m`],
  ], ["", "", ...(capa ? [""] : []), "", "destacado", "", "destacado"]);
  b.nota("qu es la mayor entre 1,4·D y 1,2·D + 1,6·L.");

  b.seccion("Propiedades de la sección");
  b.nota(ESTIMATED_CHECKS_NOTE);
  b.tabla([
    ["Propiedad (por metro de ancho)", "Valor"],
    ["Área de la loseta, del peso propio (A)", `${fmt(slab.area)} cm²`],
    ["Inercia de la loseta (I1)", `${fmt(slab.inertia)} cm⁴`],
    ["Ancho de almas (bw)", `${fmt(slab.webWidth)} cm`],
    ["Fuerza de los cordones en rotura (T)", `${fmt(slab.tendonForce)} kg`],
    ["Pretensado efectivo (Pe = 0,65·T)", `${fmt(slab.prestressForce)} kg`],
    ["Excentricidad (e = h/2 − 3 cm)", `${fmt(slab.eccentricity, 2)} cm`],
    ...(capa ? [
      ["Relación de módulos capa/loseta (n)", fmt(s.n, 3)],
      ["Inercia de la sección compuesta (I)", `${fmt(s.I)} cm⁴`],
      ["Baricentro de la compuesta, desde abajo (yb)", `${fmt(s.yBot, 2)} cm`],
      ["Módulo resistente inferior de la compuesta (Sb)", `${fmt(s.Sb)} cm³`],
    ] : []),
    ["Módulo resistente inferior de la loseta (S1)", `${fmt(s.SbSlab)} cm³`],
  ]);

  b.seccion("Flexión");
  b.eq(`T de T·(d1 − a/2) = ${fmt(MN_OVER_MADM, 1)}·Madm, con d1 = h − ${TENDON_COVER} = ${fmt(slab.thickness - TENDON_COVER, 1)} cm y f'c = ${SLAB_FC} MPa → T = ${fmt(slab.tendonForce)} kg/m`);
  b.eq(`d = ${capa ? "h + t" : "h"} − ${TENDON_COVER} = ${fmt(cap.d, 1)} cm; bloque comprimido a = ${fmt(cap.a, 2)} cm${capa ? (cap.a <= t ? " (dentro de la capa)" : " (entra en la loseta)") : ""}`);
  b.eq(`φMn = 0,9·${fmt(cap.Mn)} = ${fmt(cap.phiMn)} kgm`);
  b.eq(`Mu = qu·L²/8 = ${fmt(q.ultimate, 1)}·${L}²/8 = ${fmt(forces.momentUltimate)} kgm ${signo(forces.momentUltimate, cap.phiMn)} φMn`);
  b.veredicto(checks, "Flexión");
  b.nota(`La ficha da el momento admisible de servicio; la resistencia nominal de la loseta se toma como ${fmt(MN_OVER_MADM, 1)}·Madm.`);

  b.seccion("Servicio");
  if (r.service.fromSheet) {
    b.eq(`M = (D + L)·L²/8 = ${fmt(q.permanent + q.live, 1)}·${L}²/8 = ${fmt(r.service.value)} kgm ${signo(r.service.value, r.service.limit)} Madm = ${fmt(r.service.limit)} kgm`);
    b.nota(`Es el criterio con el que el fabricante arma su tabla de luces máximas${capa ? "; la ficha da el Madm con capa de la serie" : ""}.`);
  } else {
    const M1 = ((q.self + (geometry.shored ? 0 : q.topping)) * r.designSpan ** 2) / 8;
    const M2 = forces.momentService - M1;
    b.texto("La ficha no da el momento admisible con capa de esta serie. Se limita la tracción en la cara inferior a la que la loseta sola tiene bajo su Madm.");
    b.estimado();
    b.eq(`M1 (sobre la loseta: peso propio${geometry.shored ? "" : " y capa"}) = ${fmt(M1)} kgm; M2 (sobre la compuesta: el resto) = ${fmt(M2)} kgm`);
    b.eq(`M equivalente = M1 + M2·S1/Sb = ${fmt(M1)} + ${fmt(M2)}·${fmt(s.SbSlab)}/${fmt(s.Sb)} = ${fmt(r.service.value)} kgm ${signo(r.service.value, r.service.limit)} Madm = ${fmt(r.service.limit)} kgm`);
  }
  b.veredicto(checks, "Servicio");

  b.seccion("Corte vertical");
  b.texto(
    "Resistencia del hormigón de las almas según el artículo 22.5.6.3: φVn = 0,75·mín(Vci; Vcw), sin armadura de corte. El pretensado se reduce cerca del " +
    "extremo según la longitud de transferencia (50 diámetros). Se verifica desde la sección crítica, a h/2 de la cara del apoyo, hasta el centro.");
  b.estimado();
  const { critical, worst } = r.shear;
  const secciones = worst === critical ? [critical] : [critical, worst];
  const fila = (nombre: string, f: (x: typeof critical) => string) => [nombre, ...secciones.map(f)];
  b.tabla([
    ["Por metro de ancho", "Sección crítica", ...(worst === critical ? [] : ["Sección más exigida"])],
    fila("Distancia al apoyo teórico (x)", (x) => `${fmt(x.x, 2)} m`),
    fila("Pretensado transferido", (x) => `${fmt(100 * x.transfer)} %`),
    fila("Compresión en el baricentro (fpc)", (x) => `${fmt(x.fpc, 1)} kg/cm²`),
    fila("Vcw = (0,29·√f'c + 0,3·fpc)·bw·dp", (x) => `${fmt(x.Vcw)} kg`),
    fila("Momento de fisuración (Mcre)", (x) => `${fmt(x.Mcre)} kgm`),
    fila("Vci = 0,05·√f'c·bw·dp + Vd + Vi·Mcre/Mmáx", (x) => (x.Vci > 1e6 ? "no gobierna" : `${fmt(x.Vci)} kg`)),
    fila("φVn", (x) => `${fmt(x.phiVn)} kg`),
    fila("Vu", (x) => `${fmt(x.Vu)} kg`),
    fila("Relación de uso", (x) => `${fmt((100 * x.Vu) / x.phiVn)} %`),
  ], ["", "", "", "", "", "", "", "", "", "destacado"]);
  b.veredicto(checks, "Corte vertical");

  if (r.topping) {
    const ch = checks.find((c) => c.label.startsWith("Corte horizontal"))!;
    b.seccion("Corte horizontal entre la losa y la capa");
    b.eq(`φVnh = 0,75·${geometry.isRoughSurface ? "0,55" : "0,20"} MPa·b·d = ${fmt(ch.limit)} kg ${ch.passed ? "≥" : "<"} Vu = ${fmt(ch.value)} kg (sección crítica)`);
    b.veredicto(checks, "Corte horizontal");
    b.nota(geometry.isRoughSurface
      ? "Superficie limpia, sin lechada e intencionalmente rugosa, con una amplitud de unos 6 mm (artículo 16.4.4.2)."
      : "El artículo 16.4.4.2 solo da resistencia sin conectores para superficie rugosa. Los 0,20 MPa de la superficie lisa son un valor habitual para losas extrudadas, a confirmar con SHAP.");

    const etapa = checks.find((c) => c.label.startsWith("Etapa constructiva"))!;
    b.seccion("Etapa constructiva");
    b.texto(`La loseta sola resiste su peso, la capa fresca y 100 kg/m² de operarios y equipos${geometry.shored ? ", con una línea de puntales al centro" : ""}. Se verifica en estado último y en servicio (Madm); figura la que gobierna.`);
    b.eq(`M = ${fmt(etapa.value)} kgm ${signo(etapa.value, etapa.limit)} ${fmt(etapa.limit)} kgm`);
    if (geometry.shored) b.eq(`Carga de la línea de puntales: 1,25·(capa + 100)·L/2 = ${fmt(r.topping.shoreLoad)} kg por metro`);
    b.veredicto(checks, "Etapa constructiva");
    b.eq(`Malla de retracción: 0,0018·100·t = ${fmt(r.topping.meshArea, 2)} cm²/m → ${r.topping.mesh}`);
  }

  b.seccion("Flechas");
  b.estimado();
  b.tabla([
    ["Componente (positiva hacia abajo)", "Flecha"],
    ["Contraflecha del pretensado", `${fmt(-df.camber, 2)} cm`],
    ["Cargas permanentes, inmediata", `${fmt(df.instantDead, 2)} cm`],
    ["Sobrecarga de uso, inmediata", `${fmt(df.instantLive, 2)} cm`],
    ["Diferida = 2·(permanentes − contraflecha)", `${fmt(df.longTerm, 2)} cm`],
    ["Activa (diferida, con la sobrecarga si la aumenta)", `${fmt(df.active, 2)} cm`],
  ], ["", "", "", "", "", "destacado"]);
  b.eq(`Activa: ${fmt(Math.abs(df.active), 2)} cm ${signo(Math.abs(df.active), df.limitActive)} L/480 = ${fmt(df.limitActive, 2)} cm; por sobrecarga: ${fmt(df.instantLive, 2)} cm ${signo(df.instantLive, df.limitLive)} L/360 = ${fmt(df.limitLive, 2)} cm (Tabla 24.2.2)`);
  b.veredicto(checks, "Flecha activa");
  b.veredicto(checks, "Flecha inmediata", "Flecha por sobrecarga");

  const pieza = checks.find((c) => c.label.startsWith("Longitud estándar"));
  if (pieza) {
    b.seccion("Longitud de la pieza");
    b.eq(`Pieza = luz libre + 0,20 m = ${fmt(pieza.value, 2)} m ${signo(pieza.value, pieza.limit)} ${fmt(pieza.limit, 2)} m, el largo máximo de la serie ${slab.seriesLabel}`);
    b.veredicto(checks, "Longitud estándar");
  }

  if (r.cantilever?.design) {
    voladizo(b, checks, r.cantilever.inputs, r.cantilever.design, {
      compresion: `Compresión en el ala inferior de la loseta (H${SLAB_FC}, 1 m de ancho). La ficha SHAP admite ${r.cantilever.limit !== undefined ? `hasta ${fmt(r.cantilever.limit, 2)} m para esta serie` : "un largo a consultar para esta serie"}, con capa de 4 a 6 cm.`,
      corte: "Corte resistido por el hormigón de las almas, sin contar el pretensado. Ficha SHAP: apuntalar el extremo, pelos Ø4,2 c/30 cm en las juntas, 1 Ø6 en el borde y desapuntalar a los 10 días.",
    });
  } else if (r.cantilever) {
    b.seccion("Voladizo");
    b.texto(`Voladizo de ${fmt(r.cantilever.inputs.length, 2)} m sin capa de compresión: la ficha SHAP la exige, de 4 a 6 cm y armada, y sin ella no hay sección que calcular.`);
    b.veredicto(checks, "Voladizo: longitud", "Longitud admitida por la ficha");
  }
  computo(b, shapTakeoff(inputs, r), takeoffSettings, priceKeys.laborShap);

  b.seccion("Resumen de verificaciones");
  b.resumen(checks);
  if (r.warnings.length > 0) b.puntos(r.warnings);
  b.conclusion(todo, `losa ${nombre}${capa ? ` con capa de ${fmt(t, 1)} cm` : ""} para ${fmt(geometry.span, 2)} m de luz libre${geometry.shored && capa ? ", con una línea de puntales al hormigonar la capa" : ""}.`);

  b.seccion("Recomendaciones de montaje (ficha SHAP)");
  b.temas(recomendacionesShap(slab.mortar));
  detalles(b, "Detalles constructivos (ficha SHAP)", shapFigureSet(capa, !!r.cantilever));

  return {
    app: PRODUCTO,
    titulo: "Verificación de losa hueca pretensada SHAP",
    subtitulo: "Ficha técnica SHAP LHP rev. 0.7 — CIRSOC 201-25",
    producto: PRODUCTO,
    datos: [
      ["Losa", nombre],
      ["Luz libre", `${fmt(geometry.span, 2)} m`],
      ["Capa de compresión", capa ? `${fmt(t, 1)} cm, H${inputs.materials.concreteGrade}` : "No"],
      ["Carga muerta adicional", `${fmt(q.dead)} kg/m²`],
      ["Sobrecarga de uso", `${fmt(q.live)} kg/m²`],
    ],
    resultados: [
      ["Flexión, Mu / φMn", `${fmt(forces.momentUltimate)} / ${fmt(cap.phiMn)} kgm`],
      ["Servicio, M / Madm", `${fmt(r.service.value)} / ${fmt(r.service.limit)} kgm`],
      ["Conclusión", verdict(todo)],
    ],
    proyecto: project,
    bloques: b.bloques,
  };
};

// ---------------------------------------------------------------------------------------------- steel deck
const lineas = (n: number) => `${n} línea${n > 1 ? "s" : ""} de puntales`;

export const memoriaSteelDeck = (
  inputs: SteelDeckInputs, r: SteelDeckResult, project: ProjectInfo, takeoffSettings: TakeoffSettings = DEFAULT_TAKEOFF_SETTINGS,
): MemoriaNeutra | undefined => {
  if (!r.valid) return undefined;
  const { section: s, flexure: fx, shear: sh, deflection: df, table: tb, unshored: un } = r;
  const hc = inputs.topping / 10;
  const h = r.totalThickness / 10;
  const todo = r.checks.every((c) => c.passed);
  const fyKg = DECK.Fy * MPA_TO_KGCM2;
  const fcKg = inputs.concreteGrade * MPA_TO_KGCM2;
  const tramos = inputs.spans === 1 ? "simple" : inputs.spans === 2 ? "doble" : "triple o más";
  const b = new Constructor();

  b.seccion("Datos generales");
  b.tabla([
    ["Dato", "Valor"],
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
    "CIRSOC 201-25, con las combinaciones de carga del CIRSOC 101-2025. Unidades: kg, m y cm.");

  esquemas(b, svgsDe(createElement(DeckSchemes, { inputs, r })), DECK_SCHEMES_NOTE,
    svgsDe(createElement(Vista3DSvg, { escena: escenaDeck(inputs, r) }))[0]);

  b.seccion("Materiales y propiedades de la sección");
  b.tabla([
    ["Propiedad", "Valor"],
    ["Acero ZAR 250, Fy", `${DECK.Fy} MPa (${fmt(fyKg, 0)} kg/cm²)`],
    ["Hormigón, f'c", `${inputs.concreteGrade} MPa (${fmt(fcKg, 0)} kg/cm²)`],
    ["Área de acero, As", `${fmt(s.As, 2)} cm²/m`],
    ["Inercia efectiva de la chapa, Isf", `${fmt(s.Ix, 1)} cm⁴/m`],
    ["Módulos Sx+ / Sx−", `${fmt(s.SxTop, 1)} / ${fmt(s.SxBot, 1)} cm³/m`],
    ["Baricentro de la chapa, yb = Isf/Sx−", `${fmt(fx.yBot, 2)} cm`],
    ["Volumen de hormigón", `${fmt(r.concrete.volume, 3)} m³/m²`],
    ["Ec = 4700·√f'c", `${fmt(df.Ec / MPA_TO_KGCM2, 0)} MPa`],
  ]);
  b.nota("As, Isf, Sx, pesos y volúmenes: tablas del manual Alcor 75.");

  b.seccion("Análisis de cargas (por metro de ancho)");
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
  b.tabla(cargas, cargas.map((_, i) => (i === cargas.length - 1 ? "destacado" : "")));

  b.seccion("Capacidad de carga (tablas del fabricante)");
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
  b.veredicto(r.checks, "Sobrecarga admisible", "Capacidad de carga");
  if (tb.value >= LOAD_TABLE_CAP) b.nota(`La tabla está topada en ${fmt(LOAD_TABLE_CAP)} kg/m².`);

  b.seccion("Etapa constructiva: longitud sin apuntalar");
  b.texto(
    "Durante el hormigonado la placa sola resiste su peso, el del hormigón fresco y una carga de construcción de 100 kg/m² (o 200 kg puntual al centro). " +
    "La Tabla N° 1 del manual limita la tensión de trabajo a 1560 kg/cm² y la flecha a L/180 o 19 mm (criterio SDI), según la cantidad de tramos continuos.");
  b.eq(`Lmáx (${inputs.spans === 1 ? "simple" : inputs.spans === 2 ? "doble" : "triple"}) = ${fmt(un.maxLength, 2)} m${un.interpolated ? " (interpolada entre 55 y 80 mm)" : ""} — L = ${fmt(inputs.span, 2)} m → ${un.required ? "REQUIERE APUNTALAMIENTO" : "NO REQUIERE APUNTALAMIENTO"}`);
  if (un.required) b.eq(`${lineas(un.shoreLines)} por tramo: luz entre puntales ${fmt(un.subSpan, 2)} m ≤ ${fmt(un.subSpanMax, 2)} m (placa continua sobre los puntales)`);

  b.seccion("Verificaciones teóricas complementarias");
  const D = r.systemWeight + inputs.deadLoad * r.loadFactor;
  b.texto(
    `Justifican la tabla del fabricante con los datos publicados de la sección. D = peso propio + muerta adicional = ${fmt(D, 1)} kg/m²; ` +
    `qu = ${fx.combination} = ${ultima(D, inputs.liveLoad * r.loadFactor)} = ${fmt(fx.wu)} kg/m.`);
  b.sub("Flexión de la sección compuesta (SDI C-2017)");
  b.texto("La placa actúa como armadura inferior y fluye entera; compresión con el bloque rectangular de Whitney.");
  b.eq(`T = As·Fy = ${fmt(s.As, 2)}·${fmt(fyKg, 0)} = ${fmt(fx.T, 0)} kg/m`);
  b.eq(`a = T/(0,85·f'c·b) = ${fmt(fx.T, 0)}/(0,85·${fmt(fcKg, 0)}·100) = ${fmt(fx.a, 2)} cm ${fx.blockInTopping ? "≤" : ">"} hc = ${fmt(hc, 1)} cm`);
  b.eq(`d = h − yb = ${fmt(h, 1)} − ${fmt(fx.yBot, 2)} = ${fmt(fx.d, 2)} cm`);
  b.eq(`Fluencia total de la chapa: c = a/β1 = ${fmt(fx.c, 2)} cm; ε en la fibra superior de la chapa = 0,003·(hc − c)/c = ${fmt(0.003 * (hc - fx.c) / fx.c, 5)} ${fx.fullYield ? "≥" : "<"} εy = ${fmt(DECK.Fy / 200000, 5)}`);
  b.eq(`Mn = T·(d − a/2) = ${fmt(fx.T, 0)}·(${fmt(fx.d, 2)} − ${fmt(fx.a / 2, 2)})/100 = ${fmt(fx.Mn, 0)} kgm/m; φ·Mn = ${fmt(fx.phi, 1)}·${fmt(fx.Mn, 0)} = ${fmt(fx.phiMn, 0)} kgm/m`);
  b.eq(`Mu = qu·L²/8 = ${fmt(fx.wu, 0)}·${fmt(inputs.span, 2)}²/8 = ${fmt(fx.Mu, 0)} kgm/m`);
  b.veredicto(r.checks, "Flexión compuesta", "Flexión");

  b.sub("Corte vertical (SDI C-2017)");
  b.texto("Resistencia del hormigón en toda el área de hormigón por metro de ancho (losa y nervios). No se suma el aporte de las almas de la chapa (del lado seguro).");
  b.eq(`φ·Vc = 0,75·0,17·√f'c·Ac = 0,75·0,17·√${inputs.concreteGrade} MPa·${fmt(sh.Ac, 0)} cm² = ${fmt(sh.phiVn, 0)} kg/m`);
  b.eq(`Vu = qu·L/2 = ${fmt(fx.wu, 0)}·${fmt(inputs.span, 2)}/2 = ${fmt(sh.Vu, 0)} kg/m (en el apoyo)`);
  b.veredicto(r.checks, "Corte vertical", "Corte");

  b.sub("Flecha en servicio (SDI C-2017)");
  b.texto(
    `Inercia de cálculo Id = (Iu + Ic)/2 en unidades de hormigón, n = Es/Ec = ${fmt(df.n, 2)}. El hormigón de los nervios se toma con su ancho medio ` +
    `Wr/Cs = ${fmt(df.ribRatio, 2)}, deducido del volumen del manual. Se verifica la carga superpuesta completa contra L/360, el límite de las tablas.`);
  b.eq(`Fisurada: b·ycc²/2 = n·As·(d − ycc) → ycc = ${fmt(df.ycc, 2)} cm; Ic = b·ycc³/3 + n·As·(d − ycc)² + n·Isf = ${fmt(df.Ic, 0)} cm⁴/m`);
  b.eq(`No fisurada: ycc = ${fmt(df.yccU, 2)} cm; Iu = ${fmt(df.Iu, 0)} cm⁴/m → Id = ${fmt(df.Id, 0)} cm⁴/m`);
  b.eq(`δ = 5·qs·L⁴/(384·Ec·Id) = ${fmt(df.delta, 3)} cm ${df.delta <= df.limit ? "≤" : ">"} L/360 = ${fmt(df.limit, 3)} cm`);
  b.veredicto(r.checks, "Flecha por cargas", "Flecha");
  b.nota("En todos los puntos de las Tablas N° 2 y 3 estas tres verificaciones dan relaciones de uso menores que 1 (flexión hasta 0,95, corte hasta 0,82 y flecha hasta 0,92): la capacidad tabulada queda limitada por la adherencia, que solo se determina por ensayo. Por eso se adopta la tabla como verificación determinante.");

  b.seccion("Reacciones de servicio sobre las vigas");
  b.texto(`Carga total de servicio: peso propio + muerta adicional + sobrecarga = ${fmt(r.systemWeight, 1)} + ${fmt(inputs.deadLoad)} + ${fmt(inputs.liveLoad)} = ${fmt(r.reactions.service, 1)} kg/m², tramos simplemente apoyados (hipótesis de las tablas).`);
  b.tabla([
    ["Viga", "Reacción"],
    ["Viga interior (dos tramos de L)", `${fmt(r.reactions.interior, 0)} kg/m`],
    ["Viga de borde (un tramo)", `${fmt(r.reactions.edge, 0)} kg/m`],
  ]);
  b.nota("Si la placa se deja continua, la viga interior recibe más (hasta 1,25 veces en dos tramos). Las vigas se diseñan como compuestas solo con conectores.");

  if (r.cantilever) {
    voladizo(b, r.checks, r.cantilever.inputs, r.cantilever.design, {
      compresion: `En voladizo la placa es solo encofrado perdido (manual Alcor). Compresión en la cara inferior de los nervios, con su ancho medio por metro (Wr/Cs = ${fmt(df.ribRatio, 2)}).`,
      corte: "Corte resistido por el hormigón de los nervios, sin aporte de la chapa. Apuntalar durante el hormigonado: el manual remite al departamento técnico de Alcor para la longitud sin puntales en voladizo.",
    });
  }

  if (r.vibration && inputs.vibration) {
    const v = r.vibration;
    b.seccion("Vibraciones por caminata (AISC Design Guide 11, 2.ª ed.)");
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
    b.veredicto(r.checks, "Vibraciones");
    b.nota("No se suma el peso propio de la viga (del lado seguro). La inercia de la viga la provee el proyectista (sección compuesta transformada). Con fn > 9 Hz la guía recomienda verificar además la rigidez ante carga puntual.");
  }

  computo(b, deckTakeoff(inputs, r)!, takeoffSettings, priceKeys.laborDeck);

  b.seccion("Resumen de verificaciones");
  b.resumen(r.checks);
  if (r.warnings.length > 0) b.puntos(r.warnings);
  b.conclusion(todo, `losa Alcor 75 cal. ${s.gauge} de ${r.totalThickness} mm${un.required ? `, con ${lineas(un.shoreLines)} por tramo durante el hormigonado` : ", sin apuntalar"}.`);

  b.seccion("Disposiciones constructivas (manual Alcor 75)");
  b.temas(recomendacionesDeck(inputs.connectors));
  detalles(b, "Detalles constructivos (Alcor 75)", alcorFigureSet({ connectors: inputs.connectors, shored: un.required, cantilever: !!r.cantilever }));

  return {
    app: PRODUCTO,
    titulo: "Verificación de losa con placa colaborante",
    subtitulo: "Manual Alcor 75 — SDI C-2017 — CIRSOC 201-25",
    producto: PRODUCTO,
    datos: [
      ["Sistema", `Alcor 75, calibre ${s.gauge}, losa de ${r.totalThickness} mm`],
      ["Separación entre apoyos", `${fmt(inputs.span, 2)} m`],
      ["Hormigón", `H${inputs.concreteGrade}, ${inputs.topping} mm sobre cresta`],
      ["Carga muerta adicional", `${fmt(inputs.deadLoad, 0)} kg/m²`],
      ["Sobrecarga de uso", `${fmt(inputs.liveLoad, 0)} kg/m²`],
    ],
    resultados: [
      ["Sobrecarga / admisible (tabla)", `${fmt(r.superimposed)} / ${tb.outOfRange ? "—" : fmt(tb.value)} kg/m²`],
      ["Apuntalamiento al hormigonar", un.required ? `${lineas(un.shoreLines)} por tramo` : "No requiere"],
      ["Conclusión", verdict(todo)],
    ],
    proyecto: project,
    bloques: b.bloques,
  };
};
