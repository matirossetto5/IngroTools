// Tablas del cómputo y del análisis económico, iguales en el panel de resultados y en la memoria.

import { CostSummary, costTakeoff, hasPrice, moneyView, totalCost } from "./costs";
import { fmt, fmtMax } from "./format";
import { Takeoff, TakeoffItem, TakeoffSettings, totalQty, totalUnit, withWaste } from "./takeoff";

interface TablaNeutra {
  filas: string[][]; // la primera es el encabezado
  estilos: string[]; // "", "rubro" o "destacado" por fila
  nota: string;
}

class Filas {
  filas: string[][];
  estilos = [""];
  constructor(private readonly encabezado: string[]) { this.filas = [encabezado]; }
  fila(celdas: string[], estilo = "") { this.filas.push(celdas); this.estilos.push(estilo); }
  rubro(texto: string) { this.fila([texto, ...this.encabezado.slice(1).map(() => "")], "rubro"); }
}

const BORDE = "Por metro de borde de voladizo";
const suma = (items: TakeoffItem[], valor: (it: TakeoffItem) => number) => items.reduce((s, it) => s + valor(it), 0);
const hormigon = (unit: string) => (unit === "m³/m²" ? 1 : unit === "l/m²" ? 0.001 : 0); // a m³/m²
const acero = (unit: string) => (unit === "kg/m²" ? 1 : 0);

export const tablaComputo = (takeoff: Takeoff, s: TakeoffSettings): TablaNeutra => {
  const { waste, area, edgeLength } = s;
  const conDesperdicio = <T,>(x: T) => (waste > 0 ? [x] : []);
  const conTotal = <T,>(x: T) => (area > 0 ? [x] : []);
  const t = new Filas(["Por m² de entrepiso", "Neto", ...conDesperdicio(`Con ${fmtMax(waste)} %`), "Unidad", ...conTotal(`Total (${fmtMax(area)} m²)`)]);
  const items = (lista: TakeoffItem[], medida: number) => {
    for (const it of lista) {
      const unidad = totalUnit(it.unit);
      t.fila([
        it.note ? `${it.item} (${it.note})` : it.item,
        fmt(it.qty, it.decimals),
        ...conDesperdicio(it.waste ? fmt(withWaste(it, waste), it.decimals) : "—"),
        it.unit,
        ...conTotal(medida > 0 ? `${fmt(totalQty(it, waste, medida), unidad === "u" ? 0 : it.decimals > 2 ? 2 : 1)} ${unidad}` : "—"),
      ]);
    }
  };
  items(takeoff.perM2, area);
  if (takeoff.perEdge.length > 0) {
    t.rubro(`${BORDE}${area > 0 && edgeLength > 0 ? ` (total: ${fmtMax(edgeLength)} m de borde)` : ""}`);
    items(takeoff.perEdge, edgeLength);
  }
  const total = (nombre: string, factor: (unit: string) => number, unit: string, dec: number, borde = 0) => {
    const conW = suma(takeoff.perM2, (it) => withWaste(it, waste) * factor(it.unit));
    t.fila([nombre, fmt(suma(takeoff.perM2, (it) => it.qty * factor(it.unit)), dec), ...conDesperdicio(fmt(conW, dec)), unit,
      ...conTotal(`${fmt(conW * area + borde, dec - 1)} ${totalUnit(unit)}`)], "destacado");
  };
  const barras = suma(takeoff.perEdge, (it) => (it.unit === "kg/m" ? totalQty(it, waste, edgeLength) : 0));
  total("Hormigón y mortero en obra", hormigon, "m³/m²", 3);
  total(`Acero en obra${area > 0 && barras > 0 ? " (el total incluye el voladizo)" : ""}`, acero, "kg/m²", 2, barras);
  return {
    filas: t.filas, estilos: t.estilos,
    nota: `${waste > 0
      ? `Desperdicio del ${fmtMax(waste)} % sobre hormigón, mortero, mallas, adherente, fijaciones, tornillos, conectores y barras (no sobre las piezas hechas a medida ni los puntales).`
      : "Cantidades netas, sin desperdicios."} Mallas sin solapes. No incluye armadura negativa sobre apoyos, encadenados ni vigas.`,
  };
};

export const costosDe = (takeoff: Takeoff, s: TakeoffSettings, laborKey: string): CostSummary => costTakeoff(takeoff, s.waste, s.prices, laborKey);

/** `undefined` si no hay ningún precio cargado para este cómputo. */
export const tablaCosto = (costs: CostSummary, s: TakeoffSettings): TablaNeutra | undefined => {
  const { waste, area, edgeLength, prices } = s;
  if (![...costs.perM2, ...costs.perEdge].some((l) => hasPrice(prices, l.key))) return undefined;
  const conTotal = <T,>(x: T) => (area > 0 ? [x] : []);
  const t = new Filas(["Por m² de entrepiso", "Cantidad", "Precio unitario", "Costo / m²", "Parte", ...conTotal(`Total (${fmtMax(area)} m²)`)]);
  const lineas = (lista: CostSummary["perM2"], medida: number, parte: boolean) => {
    for (const l of lista.filter((x) => x.key !== undefined)) {
      const sin = l.price === undefined;
      t.fila([
        l.item,
        `${fmt(l.qty, l.qty < 1 ? 3 : 2)} ${l.unit}`,
        sin ? "sin precio" : `${moneyView(l.price!, s)}/${l.unit}`,
        sin ? "—" : moneyView(l.cost, s),
        sin || !parte ? "" : `${fmt((100 * l.cost) / costs.costPerM2)} %`,
        ...conTotal(sin || medida === 0 ? "—" : moneyView(l.cost * medida, s)),
      ]);
    }
  };
  lineas(costs.perM2, area, true);
  if (costs.perEdge.length > 0) {
    t.rubro(`${BORDE}${area > 0 && edgeLength > 0 ? ` (${fmtMax(edgeLength)} m de borde)` : ""}`);
    lineas(costs.perEdge, edgeLength, false);
    t.fila(["Costo del voladizo, por metro de borde", "", "", costs.costPerEdge > 0 ? `${moneyView(costs.costPerEdge, s)}/m` : "—", "",
      ...conTotal(costs.costPerEdge * edgeLength > 0 ? moneyView(costs.costPerEdge * edgeLength, s) : "—")], "destacado");
  }
  t.fila([`Costo del entrepiso${costs.complete ? "" : " (parcial: faltan precios)"}`, "", "", `${moneyView(costs.costPerM2, s)}/m²`, "",
    ...conTotal(moneyView(totalCost(costs, area, edgeLength), s))], "destacado");
  return {
    filas: t.filas, estilos: t.estilos,
    nota: `Precios de la lista cargada por el usuario, aplicados a las cantidades con ${waste > 0 ? `el ${fmtMax(waste)} % de desperdicio` : "desperdicio nulo"}. ` +
      (costs.complete ? "" : `Sin precio (no suman): ${costs.missing.join("; ")}. `) +
      "No incluye vigas, encadenados, armadura negativa sobre apoyos, transporte ni izaje salvo que estén en los precios.",
  };
};
