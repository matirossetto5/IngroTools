import React, { useRef } from 'react';
import { X, Save, FolderOpen } from 'lucide-react';
import { ProjectInfo } from '../utils/projectFile';

interface Props {
  isOpen: boolean;
  onClose: () => void;
  project: ProjectInfo;
  onChange: (p: ProjectInfo) => void;
  onSave: () => void;
  onOpen: (text: string) => void;
  message?: string;
}

const FIELDS: { key: keyof ProjectInfo; label: string }[] = [
  { key: 'obra', label: 'Obra' },
  { key: 'comitente', label: 'Comitente' },
  { key: 'ubicacion', label: 'Ubicación' },
  { key: 'profesional', label: 'Profesional responsable' },
  { key: 'matricula', label: 'Matrícula' },
];

// Datos del proyecto (aparecen en las memorias) y guardar/abrir el caso completo en un archivo
const ProjectDialog: React.FC<Props> = ({ isOpen, onClose, project, onChange, onSave, onOpen, message }) => {
  const fileRef = useRef<HTMLInputElement>(null);
  if (!isOpen) return null;

  const handleFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) file.text().then(onOpen);
    e.target.value = '';
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-sm" onClick={onClose}>
      <div className="bg-white rounded-xl shadow-2xl max-w-lg w-full border border-slate-200" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between p-4 border-b border-slate-200 bg-slate-50 rounded-t-xl">
          <h2 className="font-bold text-slate-800">Proyecto</h2>
          <button onClick={onClose} className="p-1 hover:bg-slate-200 rounded-full"><X size={20} className="text-slate-500" /></button>
        </div>
        <div className="p-5 space-y-3">
          {FIELDS.map(f => (
            <div key={f.key}>
              <label className="block text-xs font-medium text-slate-500 mb-1">{f.label}</label>
              <input
                type="text"
                value={project[f.key]}
                onChange={(e) => onChange({ ...project, [f.key]: e.target.value })}
                className="w-full p-2 text-sm border border-slate-300 rounded focus:ring-2 focus:ring-blue-500 outline-none"
              />
            </div>
          ))}
          <p className="text-[11px] text-slate-500">Estos datos encabezan las memorias de cálculo, que terminan con un espacio para la firma.</p>
        </div>
        <div className="p-4 border-t border-slate-200 bg-slate-50 rounded-b-xl flex flex-wrap gap-2 items-center">
          <button onClick={onSave} className="flex items-center gap-2 px-4 py-2 bg-slate-800 text-white rounded-lg text-sm hover:bg-slate-700">
            <Save size={16} /> Guardar caso
          </button>
          <button onClick={() => fileRef.current?.click()} className="flex items-center gap-2 px-4 py-2 bg-white border border-slate-300 text-slate-700 rounded-lg text-sm hover:bg-slate-100">
            <FolderOpen size={16} /> Abrir caso
          </button>
          <input ref={fileRef} type="file" accept=".json,application/json" className="hidden" onChange={handleFile} />
          {message && <span className="text-xs text-slate-600">{message}</span>}
        </div>
      </div>
    </div>
  );
};

export default ProjectDialog;
