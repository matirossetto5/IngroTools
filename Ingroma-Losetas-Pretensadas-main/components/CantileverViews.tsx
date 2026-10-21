import React from 'react';
import { CornerDownRight } from 'lucide-react';
import { CantileverDesign, CantileverInputs, CANTILEVER_COVER, REBAR_FY_MPA, barsLabel } from '../utils/cantilever';
import { fmt } from '../utils/format';

// Tarjeta del panel de resultados
export const CantileverCard: React.FC<{ inputs: CantileverInputs; design?: CantileverDesign; note?: string }> = ({ inputs, design, note }) => (
  <div className="bg-white p-5 rounded-xl shadow-sm border border-slate-200">
    <div className="flex items-center gap-2 mb-4 border-b pb-2">
      <CornerDownRight size={18} className="text-slate-600" />
      <h3 className="font-semibold text-slate-800">Voladizo de {fmt(inputs.length, 2)} m</h3>
    </div>
    {design ? (
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
        <div className="bg-slate-50 p-3 rounded border border-slate-100">
          <p className="text-xs text-slate-500">Momento negativo Mᵤ</p>
          <p className="text-lg font-bold text-slate-800">{fmt(design.Mu)} kgm/m</p>
          <p className="text-xs text-slate-500">Vᵤ = {fmt(design.Vu)} kg/m</p>
        </div>
        <div className="bg-slate-50 p-3 rounded border border-slate-100">
          <p className="text-xs text-slate-500">Armadura superior (ADN 420)</p>
          <p className="text-lg font-bold text-slate-800">{design.sectionOk ? barsLabel(design.bars) : 'Sección insuficiente'}</p>
          <p className="text-xs text-slate-500">
            {design.sectionOk ? `Requerida ${fmt(design.AsReq, 2)} · mínima ${fmt(design.AsMin, 2)} · colocada ${fmt(design.bars?.area ?? 0, 2)} cm²/m` : 'Aumentar el espesor de la losa'}
          </p>
        </div>
        <div className="bg-slate-50 p-3 rounded border border-slate-100">
          <p className="text-xs text-slate-500">Anclaje</p>
          <p className="text-sm text-slate-700">Prolongar la armadura dentro del tramo interior al menos el largo del voladizo más la longitud de anclaje.</p>
        </div>
      </div>
    ) : (
      <p className="text-sm text-red-600">{note}</p>
    )}
  </div>
);

// Sección de la memoria: carga, momento, armadura y corte, con las fórmulas y los números
export const CantileverReportSection: React.FC<{
  title: string; inputs: CantileverInputs; design: CantileverDesign; compressionNote: string; shearNote: string;
}> = ({ title, inputs, design: d, compressionNote, shearNote }) => {
  const wu = 1.2 * d.wDead + 1.6 * d.wLive;
  const Eq = ({ children }: { children: React.ReactNode }) => (
    <p className="font-mono text-xs bg-slate-50 border border-slate-200 rounded px-3 py-1.5 my-1">{children}</p>
  );
  return (
    <section className="page-break-avoid">
      <h3 className="text-lg font-bold border-b border-slate-300 mb-3 text-slate-800 uppercase text-sm">{title}</h3>
      <p className="text-sm mb-2">
        Voladizo de {fmt(inputs.length, 2)} m desde la cara del apoyo, con carga permanente de borde P = {fmt(inputs.edgeLoad)} kg/m.
        Momento negativo en el empotramiento con armadura superior de acero ADN 420 (CIRSOC 201, φ = 0,9). {compressionNote}
      </p>
      <Eq>q<sub>u</sub> = 1,2·{fmt(d.wDead, 1)} + 1,6·{fmt(d.wLive, 0)} = {fmt(wu, 1)} kg/m²</Eq>
      <Eq>M<sub>u</sub> = q<sub>u</sub>·L<sub>v</sub>²/2 + 1,2·P·L<sub>v</sub> = {fmt(wu, 1)}·{fmt(inputs.length, 2)}²/2 + 1,2·{fmt(inputs.edgeLoad)}·{fmt(inputs.length, 2)} = {fmt(d.Mu)} kgm/m</Eq>
      <Eq>d = h − {fmt(CANTILEVER_COVER, 1)} = {fmt(d.d, 1)} cm; b<sub>comp</sub> = {fmt(d.b, 1)} cm; f'<sub>c</sub> = {fmt(d.fc)} MPa; f<sub>y</sub> = {REBAR_FY_MPA} MPa</Eq>
      {d.sectionOk ? (
        <>
          <Eq>A<sub>s</sub> = 0,85·f'<sub>c</sub>·b·d/f<sub>y</sub>·(1 − √(1 − 2·M<sub>u</sub>/(φ·0,85·f'<sub>c</sub>·b·d²))) = {fmt(d.AsReq, 2)} cm²/m; A<sub>s,mín</sub> = 0,0018·100·h = {fmt(d.AsMin, 2)} cm²/m</Eq>
          <Eq>Se adopta {barsLabel(d.bars)} = {fmt(d.bars?.area ?? 0, 2)} cm²/m → a = {fmt(d.a, 2)} cm; φM<sub>n</sub> = {fmt(d.phiMn)} kgm/m {d.Mu <= d.phiMn ? '≥' : '<'} M<sub>u</sub></Eq>
        </>
      ) : (
        <Eq>2·M<sub>u</sub>/(φ·0,85·f'<sub>c</sub>·b·d²) &gt; 1: la sección no alcanza, aumentar el espesor.</Eq>
      )}
      <Eq>V<sub>u</sub> = q<sub>u</sub>·L<sub>v</sub> + 1,2·P = {fmt(d.Vu)} kg/m {d.Vu <= d.phiVc ? '≤' : '>'} φV<sub>c</sub> = {fmt(d.phiVc)} kg/m</Eq>
      <p className="text-xs text-slate-500 italic">* {shearNote} La armadura superior se prolonga dentro del tramo interior al menos el largo del voladizo más la longitud de anclaje. No se verifica la flecha del voladizo.</p>
    </section>
  );
};
