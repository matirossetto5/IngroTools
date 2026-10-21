import React, { useState, useMemo } from 'react';
import InputForm from './components/InputForm';
import ResultsDashboard from './components/ResultsDashboard';
import AIAssistant from './components/AIAssistant';
import SteelDeckForm from './components/SteelDeckForm';
import SteelDeckResults from './components/SteelDeckResults';
import { DEFAULT_INPUTS } from './constants';
import { calculateSlab } from './utils/calculations';
import { calculateSteelDeck, DEFAULT_STEEL_DECK } from './utils/steelDeck';
import { Ruler, Activity, Info } from 'lucide-react';

type System = 'losetas' | 'steeldeck';

const SYSTEMS: { id: System; label: string }[] = [
  { id: 'losetas', label: 'Losas huecas SHAP' },
  { id: 'steeldeck', label: 'Steel deck Alcor 75' },
];

const App: React.FC = () => {
  const [system, setSystem] = useState<System>('losetas');
  const [inputs, setInputs] = useState(DEFAULT_INPUTS);
  const [deckInputs, setDeckInputs] = useState(DEFAULT_STEEL_DECK);

  // Memoize calculations
  const results = useMemo(() => calculateSlab(inputs), [inputs]);
  const deckResults = useMemo(() => calculateSteelDeck(deckInputs), [deckInputs]);

  return (
    <div className="min-h-screen bg-slate-50 pb-20">
      {/* Header */}
      <header className="bg-white border-b border-slate-200 sticky top-0 z-30">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-2">
            <div className="bg-blue-600 p-2 rounded-lg">
              <Ruler className="text-white" size={20} />
            </div>
            <h1 className="text-xl font-bold text-slate-800 tracking-tight">INGROMA <span className="text-blue-600">Entrepisos</span></h1>
          </div>
          <nav className="flex bg-slate-100 rounded-lg p-1 gap-1">
            {SYSTEMS.map(s => (
              <button
                key={s.id}
                onClick={() => setSystem(s.id)}
                className={`px-3 py-1.5 text-sm rounded-md font-medium transition-colors ${
                  system === s.id ? 'bg-white text-blue-700 shadow-sm' : 'text-slate-500 hover:text-slate-700'
                }`}
              >
                {s.label}
              </button>
            ))}
          </nav>
          <div className="hidden lg:flex items-center gap-4 text-sm font-medium text-slate-500">
             <span className="flex items-center gap-1"><Activity size={16}/> Verificación en tiempo real</span>
          </div>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-8">

          {/* Left Column: Inputs (Sticky on desktop) */}
          <div className="xl:col-span-3">
            <div className="sticky top-24 space-y-6">
              {system === 'losetas'
                ? <InputForm data={inputs} onChange={setInputs} />
                : <SteelDeckForm data={deckInputs} onChange={setDeckInputs} />}

              <div className="bg-blue-50 border border-blue-100 p-4 rounded-xl">
                 <div className="flex gap-2 items-start">
                    <Info className="text-blue-600 mt-0.5" size={16} />
                    <p className="text-xs text-blue-800 leading-relaxed">
                        {system === 'losetas'
                          ? 'Seleccione la línea SHAP, el espesor y la serie, y ajuste la capa de compresión para verificar si cumple con las cargas requeridas.'
                          : 'Seleccione calibre, espesor de hormigón y conectores. Se verifica con las tablas del manual Alcor 75 y se justifica con el cálculo de la sección compuesta.'}
                    </p>
                 </div>
              </div>
            </div>
          </div>

          {/* Right Column: Visualization & Results */}
          <div className="xl:col-span-9 space-y-6">
            {system === 'losetas' ? (
              <>
                {/* Top Row: AI */}
                <div className="grid grid-cols-1 gap-6">
                    <AIAssistant inputs={inputs} results={results} />
                </div>

                {/* Main Dashboard */}
                <ResultsDashboard results={results} inputs={inputs} />
              </>
            ) : (
              <SteelDeckResults inputs={deckInputs} results={deckResults} />
            )}
          </div>
        </div>
      </main>
    </div>
  );
};

export default App;
