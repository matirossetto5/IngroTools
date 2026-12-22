// Tipos de lo que intercambian la interfaz y el puente de Python (`web_api.py`).

export type Condicion = Record<string, string[]>;

type Base = { etiqueta: string; si?: Condicion; ayuda?: string };
export type Campo =
  | (Base & { tipo: 'num'; k: string; unidad?: string })
  | (Base & { tipo: 'combo'; k: string; opciones: [string, string][]; unidad?: string })
  | (Base & { tipo: 'check'; k: string })
  | (Base & { tipo: 'nota' });

export type Seccion = { titulo: string; abierta: boolean; campos: Campo[]; si?: Condicion };

// Una hipótesis de carga: tipo de acción, nombre y las componentes (Rx, Ry, Rz, Mx, My, Mz; en la base combinada con
// sufijo de columna: Rx_1, …). Todo son textos, como en el escritorio.
export type Hipotesis = Record<string, string>;

export type Tipologia = {
  id: string;
  titulo: string;
  secciones: Seccion[];
  defectos: Record<string, string>;
  hipotesis: Hipotesis[];
  por_columna: boolean;
  columnas_hip: string[];
  n_max: number;
};

export type Catalogos = { tipologias: Tipologia[]; tipos_accion: string[] };

export type Verificacion = { nombre: string; verifica: boolean; uso: number };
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

export const CAMPOS_IDENT = ['Obra', 'Comitente', 'Ubicación', 'Profesional', 'Revisión'] as const;
export type Identificacion = Record<(typeof CAMPOS_IDENT)[number], string>;

export type Estado = {
  tipologia: string;
  ident: Identificacion;
  datos: Record<string, Record<string, string>>; // solo lo que difiere de los valores iniciales
  hipotesis: Record<string, Hipotesis[]>; // si falta, se usan las hipótesis iniciales
};

export const ESTADO_INICIAL: Estado = {
  tipologia: 'aislada',
  ident: { Obra: '', Comitente: '', Ubicación: '', Profesional: '', Revisión: '' },
  datos: {},
  hipotesis: {},
};
