import { IDENT_VACIA } from '@comun/obra';
import type { EstadoTipologias, Hipotesis, Tipologia as TipologiaComun } from '@comun/tipologias';

// Tipos de lo que intercambian la interfaz y el puente de Python (`web_api.py`).

// En las hipótesis de carga, las componentes son Rx, Ry, Rz, Mx, My y Mz (en la base combinada con sufijo de columna: Rx_1, …).
export type Tipologia = TipologiaComun & { hipotesis: Hipotesis[]; por_columna: boolean; columnas_hip: string[]; n_max: number };

export type Catalogos = { tipologias: Tipologia[]; tipos_accion: string[] };

export type Verificacion = { nombre: string; verifica: boolean; uso: number | null };
export type Combo = { nombre: string; tipo: string; N: string; Vx: string; Vy: string; Mx: string; My: string };
export type RubroComputo = { rubro: string; items: { nombre: string; detalle: string; cantidad: string; unidad: string; destacado: boolean }[] };

export type Resultado = {
  ok: boolean;
  error?: string;
  incompleto?: boolean;
  verifica?: boolean;
  titulo?: string;
  resumen?: Verificacion[];
  combos?: Combo[];
  armaduras?: string[];
  computo?: RubroComputo[];
  informe_html?: string;
  informe_txt?: string;
  vistas?: { clave: string; etiqueta: string }[];
};

export type Estado = EstadoTipologias;

export const ESTADO_INICIAL: Estado = { tipologia: 'aislada', ident: IDENT_VACIA, datos: {}, hipotesis: {} };
