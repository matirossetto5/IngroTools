import React from 'react';
import ReactDOM from 'react-dom/client';
import { AuthGate } from './AuthGate';
import { borrarLocal } from './almacen';
import { Dialogos } from './Dialogo';
import { enEscritorio } from './escritorio';
import { descargar } from './memoriaArchivo';
import { Boton } from './ui';

type Opciones = { nombre: string; clave: string };

// Un error al dibujar dejaba la página en blanco, y como los datos quedan guardados, seguía en blanco al recargar. Acá se
// muestra qué pasó y se ofrece bajar los datos y empezar de nuevo.
class Rescate extends React.Component<{ opciones: Opciones; children: React.ReactNode }, { error: Error | null }> {
  state: { error: Error | null } = { error: null };
  static getDerivedStateFromError(error: Error) { return { error }; }
  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    const { nombre, clave } = this.props.opciones;
    const bajar = () => descargar(`${clave}.rescate.json`, new Blob([window.localStorage.getItem(clave) ?? ''], { type: 'application/json' }));
    const vaciar = () => { borrarLocal(clave); borrarLocal(`${clave}-archivo`); window.location.reload(); };
    return (
      <div className="min-h-screen flex items-center justify-center p-6">
        <div className="bg-white rounded-xl shadow p-6 max-w-md space-y-3">
          <h1 className="text-lg font-semibold text-slate-800">{nombre} tuvo un problema</h1>
          <p className="text-sm text-slate-600">No se pudo mostrar la pantalla. Los datos siguen guardados en este dispositivo: probá recargar y, si vuelve a pasar, bajá una copia y empezá de nuevo.</p>
          <p className="text-xs text-slate-500 break-words">{error.message}</p>
          <div className="flex flex-wrap gap-2">
            <Boton variante="primario" onClick={() => window.location.reload()}>Recargar</Boton>
            <Boton onClick={bajar}>Bajar una copia de los datos</Boton>
            <Boton onClick={vaciar}>Empezar de nuevo</Boton>
          </div>
        </div>
      </div>
    );
  }
}

export const montar = (App: React.ComponentType, opciones: Opciones): void => {
  // La rueda del mouse no debe cambiar valores de campos numéricos.
  document.addEventListener('wheel', () => {
    const el = document.activeElement;
    if (el instanceof HTMLInputElement && el.type === 'number') el.blur();
  }, { passive: true });

  ReactDOM.createRoot(document.getElementById('root')!).render(
    <React.StrictMode>
      <Rescate opciones={opciones}>
        <AuthGate nombre={opciones.nombre}>
          <App />
        </AuthGate>
        <Dialogos />
      </Rescate>
    </React.StrictMode>,
  );

  // Versión web instalable (PWA): el service worker guarda la app y el motor de Python para usarla sin conexión.
  if ('serviceWorker' in navigator && !enEscritorio()) {
    window.addEventListener('load', () => {
      navigator.serviceWorker.register('./sw.js').catch((e) => console.warn('Service worker no registrado:', e));
    });
  }
};
