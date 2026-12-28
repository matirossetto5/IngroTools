import React, { useEffect, useRef, useState } from 'react';
import { configFirebase, mailPermitido } from './firebase';

type Estado = 'cargando' | 'sin-sesion' | 'ok' | 'no-autorizado';
type Acciones = {
  entrarCorreo: (mail: string, clave: string) => Promise<void>;
  entrarGoogle: () => Promise<void>;
  recuperar: (mail: string) => Promise<void>;
  salir: () => Promise<void>;
};

// Mensajes en castellano para los errores más comunes de Firebase Auth.
const mensajeError = (e: any): string => {
  const c = String(e?.code ?? '');
  if (/invalid-credential|wrong-password|user-not-found|invalid-email/.test(c)) return 'Correo o contraseña incorrectos.';
  if (/too-many-requests/.test(c)) return 'Demasiados intentos. Esperá unos minutos o restablecé la contraseña.';
  if (/network-request-failed/.test(c)) return 'Sin conexión. Revisá internet e intentá de nuevo.';
  if (/popup-closed|cancelled-popup/.test(c)) return '';
  if (/operation-not-allowed/.test(c)) return 'Este método de ingreso no está habilitado en Firebase.';
  return e?.message ?? 'No se pudo iniciar sesión.';
};

// Pide iniciar sesión (correo y contraseña, o Google) antes de mostrar la app. Sin configuración de Firebase
// (escritorio, desarrollo) no hace nada.
export const AuthGate: React.FC<{ nombre: string; children: React.ReactNode }> = ({ nombre, children }) => {
  const config = configFirebase();
  const [estado, setEstado] = useState<Estado>(config ? 'cargando' : 'ok');
  const [error, setError] = useState('');
  const [aviso, setAviso] = useState('');
  const [ocupado, setOcupado] = useState(false);
  const [mail, setMail] = useState('');
  const [clave, setClave] = useState('');
  const acciones = useRef<Acciones | null>(null);
  const [listo, setListo] = useState(false);

  useEffect(() => {
    if (!config) return;
    let baja = () => {};
    (async () => {
      const { initializeApp } = await import('firebase/app');
      const a = await import('firebase/auth');
      const auth = a.getAuth(initializeApp(config));
      acciones.current = {
        entrarCorreo: async (m, c) => { await a.signInWithEmailAndPassword(auth, m.trim(), c); },
        entrarGoogle: async () => { await a.signInWithPopup(auth, new a.GoogleAuthProvider()); },
        recuperar: async (m) => { await a.sendPasswordResetEmail(auth, m.trim()); },
        salir: () => a.signOut(auth),
      };
      setListo(true);
      baja = a.onAuthStateChanged(auth, (u) => setEstado(!u ? 'sin-sesion' : mailPermitido(u.email) ? 'ok' : 'no-autorizado'));
    })().catch((e) => { setError(String(e)); setEstado('sin-sesion'); });
    return () => baja();
  }, []);

  const ejecutar = async (f: () => Promise<void>, okMsg = '') => {
    setError(''); setAviso(''); setOcupado(true);
    try { await f(); if (okMsg) setAviso(okMsg); } catch (e) { setError(mensajeError(e)); } finally { setOcupado(false); }
  };

  if (estado === 'ok') return <>{children}</>;
  const inp = 'w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400';
  return (
    <div className="min-h-screen flex items-center justify-center p-6">
      <div className="bg-white rounded-xl shadow p-8 max-w-sm w-full space-y-4">
        <img src="./icons/icon-192.png" alt="INGROMA" className="h-16 mx-auto" />
        <h1 className="text-lg font-semibold text-slate-800 text-center">INGROMA {nombre}</h1>
        {estado === 'cargando' && <p className="text-slate-500 text-sm text-center">Cargando…</p>}
        {estado === 'sin-sesion' && (
          <>
            {/* No hay alta de cuentas desde acá: las crea el administrador en la consola de Firebase (con el registro de
                usuarios nuevos desactivado), así nadie puede adelantarse a registrar un correo autorizado. */}
            <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); ejecutar(() => acciones.current!.entrarCorreo(mail, clave)); }}>
              <input type="email" autoComplete="username" required placeholder="Correo" value={mail} onChange={(e) => setMail(e.target.value)} className={inp} />
              <input type="password" autoComplete="current-password" required placeholder="Contraseña" value={clave} onChange={(e) => setClave(e.target.value)} className={inp} />
              <button type="submit" disabled={!listo || ocupado} className="w-full rounded-lg bg-slate-900 text-white py-2.5 text-sm font-medium disabled:opacity-50">
                Ingresar
              </button>
            </form>
            <button type="button" disabled={!listo || ocupado || !mail}
              onClick={() => ejecutar(() => acciones.current!.recuperar(mail), 'Si el correo está registrado, te enviamos un enlace para restablecer la contraseña.')}
              className="block mx-auto text-xs underline text-slate-600 disabled:opacity-40">
              Olvidé mi contraseña (escribí tu correo arriba)
            </button>
            <div className="flex items-center gap-2 text-xs text-slate-400"><hr className="flex-1" />o<hr className="flex-1" /></div>
            <button type="button" disabled={!listo || ocupado} onClick={() => ejecutar(() => acciones.current!.entrarGoogle())}
              className="w-full rounded-lg border border-slate-300 text-slate-700 py-2.5 text-sm font-medium disabled:opacity-50">
              Ingresar con Google
            </button>
          </>
        )}
        {estado === 'no-autorizado' && (
          <div className="text-center space-y-2">
            <p className="text-sm text-red-600">Esta cuenta no tiene acceso.</p>
            <button onClick={() => acciones.current?.salir()} className="text-sm underline text-slate-600">Usar otra cuenta</button>
          </div>
        )}
        {error && <p className="text-xs text-red-600 break-words text-center">{error}</p>}
        {aviso && <p className="text-xs text-green-700 text-center">{aviso}</p>}
      </div>
    </div>
  );
};
