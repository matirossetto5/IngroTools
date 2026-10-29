import { describe, expect, it } from "vitest";
import { DEFAULT_GEMINI_MODEL, mensajeErrorIA, modeloGemini } from "./aiConfig";

describe("asistente IA: configuración", () => {
  it("usa el modelo por defecto y permite cambiarlo desde .env.local", () => {
    expect(modeloGemini(undefined)).toBe(DEFAULT_GEMINI_MODEL);
    expect(modeloGemini({ GEMINI_API_KEY: "k" })).toBe(DEFAULT_GEMINI_MODEL);
    expect(modeloGemini({ GEMINI_MODEL: "  gemini-otro  " })).toBe("gemini-otro");
    expect(modeloGemini({ GEMINI_MODEL: "   " })).toBe(DEFAULT_GEMINI_MODEL);
  });
});

describe("asistente IA: mensajes de error distintos por causa", () => {
  const e = (status: number | undefined, message = "") => ({ status, message });

  it("clave inválida, modelo retirado, cuota, servicio caído y sin conexión se distinguen", () => {
    const mensajes = {
      clave: mensajeErrorIA(e(400, "API key not valid. Please pass a valid API key.")),
      permiso: mensajeErrorIA(e(403, "denied")),
      modelo: mensajeErrorIA(e(404, "models/x is not found"), "modelo-x"),
      cuota: mensajeErrorIA(e(429, "RESOURCE_EXHAUSTED")),
      servicio: mensajeErrorIA(e(503, "overloaded")),
      red: mensajeErrorIA(new TypeError("Failed to fetch")),
    };
    expect(mensajes.clave).toMatch(/clave/i);
    expect(mensajes.permiso).toMatch(/clave/i);
    expect(mensajes.modelo).toMatch(/modelo-x/);
    expect(mensajes.modelo).toMatch(/GEMINI_MODEL/);
    expect(mensajes.cuota).toMatch(/cuota/i);
    expect(mensajes.servicio).toMatch(/503/);
    expect(mensajes.red).toMatch(/conexi/i);
    expect(mensajes.clave).not.toBe(mensajes.modelo);
    expect(new Set(Object.values(mensajes)).size).toBe(5); // clave (400) y permiso (403) comparten texto
  });

  it("un error desconocido conserva el detalle y no se confunde con falta de conexión", () => {
    const m = mensajeErrorIA(e(418, "soy una tetera"));
    expect(m).toMatch(/418/);
    expect(m).toMatch(/tetera/);
    expect(m).not.toMatch(/Sin conexión/);
    expect(mensajeErrorIA(null)).toMatch(/desconocido/);
  });
});
