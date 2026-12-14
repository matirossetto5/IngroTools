import React, { useEffect, useState } from 'react';
import { configFirebase, mailPermitido } from '../services/firebase';

type Estado = 'cargando' | 'sin-sesion' | 'ok' | 'no-autorizado';

// Pide iniciar sesión con Google antes de mostrar la app. Sin configuración de Firebase (escritorio, desarrollo) no hace nada.
export const AuthGate: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const config = configFirebase();
  const [estado, setEstado] = useState<Estado>(config ? 'cargando' : 'ok');
  const [error, setError] = useState('');
  const [salir, setSalir] = useState<(() => Promise<void>) | null>(null);
  const [entrar, setEntrar] = useState<(() => Promise<void>) | null>(null);

  useEffect(() => {
    if (!config) return;
    let baja = () => {};
    (async () => {
      const { initializeApp } = await import('firebase/app');
      const { getAuth, onAuthStateChanged, signInWithPopup, GoogleAuthProvider, signOut } = await import('firebase/auth');
      const auth = getAuth(initializeApp(config));
      setEntrar(() => async () => {
        setError('');
        try { await signInWithPopup(auth, new GoogleAuthProvider()); } catch (e: any) { setError(e?.message ?? 'No se pudo iniciar sesión.'); }
      });
      setSalir(() => () => signOut(auth));
      baja = onAuthStateChanged(auth, (u) => setEstado(!u ? 'sin-sesion' : mailPermitido(u.email) ? 'ok' : 'no-autorizado'));
    })().catch((e) => { setError(String(e)); setEstado('sin-sesion'); });
    return () => baja();
  }, []);

  if (estado === 'ok') return <>{children}</>;
  return (
    <div className="min-h-screen flex items-center justify-center p-6">
      <div className="bg-white rounded-xl shadow p-8 max-w-sm w-full text-center space-y-4">
        <img src="./icons/icon-192.png" alt="INGROMA" className="h-16 mx-auto" />
        <h1 className="text-lg font-semibold text-slate-800">INGROMA Entrepisos</h1>
        {estado === 'cargando' && <p className="text-slate-500 text-sm">Cargando…</p>}
        {estado === 'sin-sesion' && (
          <button onClick={() => entrar?.()} disabled={!entrar} className="w-full rounded-lg bg-slate-900 text-white py-2.5 text-sm font-medium disabled:opacity-50">
            Ingresar con Google
          </button>
        )}
        {estado === 'no-autorizado' && (
          <>
            <p className="text-sm text-red-600">Esta cuenta no tiene acceso.</p>
            <button onClick={() => salir?.()} className="text-sm underline text-slate-600">Usar otra cuenta</button>
          </>
        )}
        {error && <p className="text-xs text-red-600 break-words">{error}</p>}
      </div>
    </div>
  );
};
