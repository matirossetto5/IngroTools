"""Baja de PVGIS el año meteorológico típico (TMY) de cada ciudad de la cotización rápida y lo guarda, compacto, en
public/clima/<ciudad>.json. La app lo sirve desde el mismo sitio: PVGIS no se puede consultar directo desde el navegador
(no habilita CORS) y así además funciona sin conexión.

Lo corre el workflow «Clima PVGIS para Solar web» (GitHub sí llega a PVGIS); a mano: `python web/scripts/bajar_clima.py`
desde `Ingroma Solar/`. Solo baja lo que falta (`--todo` vuelve a bajar todo)."""

from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEB.parent))

from engine.quick.cities import ARGENTINE_CITIES  # noqa: E402
from web_api import archivo_clima  # noqa: E402

URL = "https://re.jrc.ec.europa.eu/api/v5_3/tmy?lat={lat:.4f}&lon={lon:.4f}&outputformat=json"
COLUMNAS = {"G(h)": 0, "Gb(n)": 0, "Gd(h)": 0, "T2m": 1, "WS10m": 1}  # decimales que se guardan


def compactar(tmy: dict, ciudad) -> dict:
    filas = tmy["outputs"]["tmy_hourly"]
    if len(filas) < 8000:
        raise ValueError(f"TMY incompleto ({len(filas)} horas)")
    datos = {k: [round(float(f[k]), d) if d else round(float(f[k])) for f in filas] for k, d in COLUMNAS.items()}
    return {"fuente": "PVGIS TMY v5.3", "ciudad": ciudad.label, "lat": ciudad.latitude, "lon": ciudad.longitude,
            "tiempo": [f["time(UTC)"] for f in filas], **datos}


def main() -> int:
    todo = "--todo" in sys.argv
    fallas = []
    for c in ARGENTINE_CITIES:
        destino = WEB / "public" / archivo_clima(c.label)
        if destino.exists() and not todo:
            continue
        for intento in range(4):
            try:
                with urllib.request.urlopen(URL.format(lat=c.latitude, lon=c.longitude), timeout=90) as r:
                    compacto = compactar(json.load(r), c)
                destino.parent.mkdir(parents=True, exist_ok=True)
                destino.write_text(json.dumps(compacto, separators=(",", ":")), encoding="utf-8")
                print(f"✔ {c.label}: {destino.stat().st_size / 1024:.0f} KB")
                break
            except Exception as e:  # noqa: BLE001 - PVGIS a veces corta: se reintenta
                print(f"… {c.label}: {e}")
                time.sleep(5 * (intento + 1))
        else:
            fallas.append(c.label)
        time.sleep(1)  # PVGIS pide no más de ~30 consultas por segundo
    if fallas:
        print("No se pudo bajar:", ", ".join(fallas))
    return 1 if fallas else 0


if __name__ == "__main__":
    raise SystemExit(main())
