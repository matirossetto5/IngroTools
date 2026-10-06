import React, { useState } from 'react';
import { Bot, Loader2, Send } from 'lucide-react';
import { analyzeStructureWithAI } from '../services/geminiService';
import { InputState, CalculationResult } from '../types';
import ReactMarkdown from 'react-markdown'; // Actually, we'll render simple text or need a library. 
// Standard approach: just render text with newlines or basic formatting. 
// For this restricted env, I will just render text with whitespace-pre-wrap.

interface Props {
  inputs: InputState;
  results: CalculationResult;
}

const AIAssistant: React.FC<Props> = ({ inputs, results }) => {
  const [response, setResponse] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [query, setQuery] = useState('');

  const handleConsult = async () => {
    setLoading(true);
    const result = await analyzeStructureWithAI(inputs, results, query);
    setResponse(result);
    setLoading(false);
  };

  return (
    <div className="bg-gradient-to-br from-indigo-900 to-slate-900 rounded-2xl p-6 text-white shadow-xl relative overflow-hidden">
      <div className="absolute top-0 right-0 w-64 h-64 bg-indigo-500 rounded-full mix-blend-overlay filter blur-3xl opacity-20 -translate-y-1/2 translate-x-1/2"></div>
      
      <div className="relative z-10">
        <div className="flex items-center gap-3 mb-4">
          <div className="bg-indigo-500/30 p-2 rounded-lg backdrop-blur-sm">
            <Bot size={24} className="text-indigo-300" />
          </div>
          <div>
            <h3 className="font-bold text-lg">Asistente de Ingeniería IA</h3>
            <p className="text-indigo-200 text-xs">Potenciado por Gemini 3 Flash</p>
          </div>
        </div>

        {!response ? (
            <div className="space-y-4">
                <p className="text-slate-300 text-sm leading-relaxed">
                    ¿Tienes dudas sobre los resultados? Puedo analizar las fallas, sugerir optimizaciones de material o explicar el comportamiento estructural de esta loseta.
                </p>
                <div className="flex gap-2">
                    <input 
                        type="text" 
                        placeholder="Ej: ¿Cómo reduzco la tracción inferior?" 
                        className="flex-1 bg-slate-800/50 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-1 focus:ring-indigo-500"
                        value={query}
                        onChange={(e) => setQuery(e.target.value)}
                        onKeyDown={(e) => e.key === 'Enter' && handleConsult()}
                    />
                    <button
                        onClick={handleConsult}
                        disabled={loading}
                        className="bg-indigo-600 hover:bg-indigo-500 text-white px-4 py-2 rounded-lg font-medium text-sm transition-all flex items-center gap-2 disabled:opacity-50"
                    >
                        {loading ? <Loader2 className="animate-spin" size={16} /> : <Send size={16} />}
                        {loading ? 'Analizando...' : 'Consultar'}
                    </button>
                </div>
            </div>
        ) : (
            <div className="space-y-4 animate-fade-in">
                <div className="bg-slate-800/50 rounded-xl p-4 border border-slate-700/50 text-sm text-slate-200 leading-relaxed max-h-96 overflow-y-auto whitespace-pre-wrap">
                    {response}
                </div>
                <button 
                    onClick={() => setResponse(null)}
                    className="text-xs text-indigo-300 hover:text-white underline"
                >
                    Hacer otra consulta
                </button>
            </div>
        )}
      </div>
    </div>
  );
};

export default AIAssistant;
