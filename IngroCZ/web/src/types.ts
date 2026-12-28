import { IDENT_VACIA } from '@comun/obra';
import type { EstadoTipologias, Hipotesis, Tipologia as TipologiaComun } from '@comun/tipologias';

// Tipos de lo que intercambian la interfaz y el puente de Python (`web_api.py`).

export type Tipologia = TipologiaComun & { hipotesis: Hipotesis[] };

export type Catalogos = { tipologias: Tipologia[]; tipos_accion: [string, string][] };

export type Verificacion = { nombre: string; articulo: string; plano: string; demanda: string; capacidad: string; ratio: number | null; verifica: boolean };
export type Tramo = {
  clave: string; titulo: string; verifica: boolean; ratio: number | null; gobernante: string; articulo: string; advertencias: string[];
  verificaciones: Verificacion[]; solicitaciones: { nombre: string; valor: string }[]; propiedades: { nombre: string; valor: string }[];
};

export type Plano = { q: number; q_por_luz: number[] | null; x: number[]; M: number[]; V: number[]; d: number[]; reacciones: number[] };
export type Marca = { comb: number | null; x: number | null };
export type Diagramas = {
  geo: { luz: number; n_apoyos: number; n_luces: number; n_tillas: number; lu: number; condicion: string; pendiente: number;
    lateral: boolean; x_tillas: number[]; solapes: [number, number][] };
  seccion: { tipo: string; armado: string; lineas: [number, number][][]; H: number; B: number; B2: number; D: number; t: number; R: number; separacion: number };
  combinaciones: { nombre: string; ultima: boolean; fuerte: Plano; debil: Plano | null }[];
  gobernante: number;
  flecha_adm_mm: { fuerte: number; debil: number };
  marcas: Record<string, { rangos: [number, number][] | null; M_pos: Marca; M_neg: Marca; V: Marca }>;
};

export type Resultado = { ok: boolean; error?: string; verifica?: boolean; tramos?: Tramo[]; informe_html?: string; informe_txt?: string; diagramas?: Diagramas };

export type Estado = EstadoTipologias;

export const ESTADO_INICIAL: Estado = { tipologia: 'cubierta', ident: IDENT_VACIA, datos: {}, hipotesis: {} };
