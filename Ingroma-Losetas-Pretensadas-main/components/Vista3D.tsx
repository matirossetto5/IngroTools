import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Box } from 'lucide-react';
import { CAMARA_INICIAL, Camara, Escena, proyectar } from '../utils/escena3d';

// Vista 3D del entrepiso en SVG (sin librerías). `Vista3DSvg` es estática: la usa la memoria (PDF/Word) con la cámara
// inicial. `Vista3DCard` la hace interactiva: arrastrar gira, la rueda acerca, doble clic vuelve a la vista inicial.

const FONT = { fontFamily: 'system-ui, sans-serif' };
const ANCHO = 720, ALTO = 380, MARGEN = 60; // margen: que los rótulos de los bordes entren

export const Vista3DSvg: React.FC<{ escena: Escena; camara?: Camara; zoom?: number }> = ({ escena, camara = CAMARA_INICIAL, zoom = 1 }) => {
  const pr = useMemo(() => proyectar(escena, camara), [escena, camara]);
  const [x0, y0, x1, y1] = pr.caja;
  const s = Math.min((ANCHO - 2 * MARGEN) / Math.max(x1 - x0, 1e-6), (ALTO - 2 * MARGEN) / Math.max(y1 - y0, 1e-6)) * zoom;
  const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
  const X = (u: number) => ANCHO / 2 + (u - cx) * s;
  const Y = (v: number) => ALTO / 2 + (v - cy) * s;
  return (
    <svg viewBox={`0 0 ${ANCHO} ${ALTO}`} className="w-full h-auto" role="img" aria-label="Vista 3D del entrepiso">
      <rect x={0} y={0} width={ANCHO} height={ALTO} fill="#f8fafc" />
      {pr.caras.map((c, i) => (
        <polygon key={i} points={c.puntos.map(([u, v]) => `${X(u).toFixed(1)},${Y(v).toFixed(1)}`).join(' ')}
          fill={c.color} fillOpacity={c.opacidad} stroke={c.borde ?? c.color} strokeOpacity={c.borde ? 0.35 : c.opacidad}
          strokeWidth={c.borde ? 0.5 : 0.4} strokeLinejoin="round" />
      ))}
      {/* rótulos en dos pasadas (halo claro y texto): el rasterizador de la memoria no entiende paint-order */}
      {[true, false].map((halo) => pr.rotulos.map((r, i) => (
        <text key={`${halo}${i}`} x={X(r.x)} y={Y(r.y) - 8} fontSize={12} textAnchor="middle" style={FONT}
          fill={halo ? '#f8fafc' : '#0f172a'} stroke={halo ? '#f8fafc' : 'none'} strokeWidth={halo ? 3 : 0} strokeLinejoin="round">{r.texto}</text>
      )))}
    </svg>
  );
};

export const VISTA_3D_NOTA = 'Vista 3D ilustrativa: losas o placa, capa de hormigón (translúcida), apoyos y, en marrón, puntales provisorios. Los espesores y la luz están a escala real.';

export const Vista3DCard: React.FC<{ escena: Escena }> = ({ escena }) => {
  const [cam, setCam] = useState<Camara>(CAMARA_INICIAL);
  const [zoom, setZoom] = useState(1);
  const arrastre = useRef<{ x: number; y: number; cam: Camara } | null>(null);
  const caja = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = caja.current;
    if (!el) return;
    // la rueda acerca la vista sin desplazar la página (necesita un oyente no pasivo)
    const rueda = (e: WheelEvent) => { e.preventDefault(); setZoom((z) => Math.min(6, Math.max(0.4, z * (e.deltaY < 0 ? 1.12 : 1 / 1.12)))); };
    el.addEventListener('wheel', rueda, { passive: false });
    return () => el.removeEventListener('wheel', rueda);
  }, []);
  return (
    <div className="bg-white p-5 rounded-xl shadow-sm border border-slate-200">
      <div className="flex items-center gap-2 mb-3 border-b pb-2">
        <Box size={18} className="text-slate-600" />
        <h3 className="font-semibold text-slate-800">Vista 3D</h3>
      </div>
      <div
        ref={caja}
        className="cursor-grab active:cursor-grabbing select-none touch-none rounded-lg overflow-hidden"
        onPointerDown={(e) => { (e.target as Element).setPointerCapture?.(e.pointerId); arrastre.current = { x: e.clientX, y: e.clientY, cam }; }}
        onPointerMove={(e) => {
          const a = arrastre.current;
          if (!a) return;
          setCam({ giro: a.cam.giro - (e.clientX - a.x) * 0.4, inclinacion: Math.min(89, Math.max(-60, a.cam.inclinacion + (e.clientY - a.y) * 0.3)) });
        }}
        onPointerUp={() => { arrastre.current = null; }}
        onPointerCancel={() => { arrastre.current = null; }}
        onDoubleClick={() => { setCam(CAMARA_INICIAL); setZoom(1); }}
      >
        <Vista3DSvg escena={escena} camara={cam} zoom={zoom} />
      </div>
      <p className="text-[11px] text-slate-500 mt-2">Arrastrá para girar · rueda para acercar · doble clic vuelve a la vista inicial. {VISTA_3D_NOTA}</p>
    </div>
  );
};
