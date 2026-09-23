"""
Ejemplo end-to-end: zapata aislada con N, Mx, My, Vx, Vy.

Ejecutar:  python examples/demo_zapata.py
Genera la memoria de cálculo por consola y un PDF en examples/memoria_demo.pdf.
"""

import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")  # consola Windows -> UTF-8
except Exception:
    pass

from fundar.core.geometria import Base, Columna
from fundar.core.materiales import Hormigon, Acero
from fundar.core.suelo import Suelo
from fundar.core.solicitaciones import Combinacion, TipoCombinacion
from fundar.calculo.pipeline import calcular_zapata
from fundar.reporte.memoria import memoria_texto, memoria_pdf


def main() -> None:
    base = Base(L=2.4, B=2.4, h=0.50, Df=1.20, recubrimiento=0.075)
    columna = Columna(bx=0.40, by=0.40)
    suelo = Suelo(q_adm=250.0, peso_especifico=18.0, delta=25.0)  # kPa, kN/m³, °
    hormigon = Hormigon(fc=25.0)
    acero = Acero(fy=420.0)

    combos = [
        # Servicio (para geotecnia): N, y algo de excentricidad por viento.
        Combinacion("D+L (serv)", TipoCombinacion.SERVICIO, N=900.0, Mx=60.0, My=40.0,
                    Vx=20.0, Vy=15.0),
        # Última (para estructura): 1.2D+1.6L aprox.
        Combinacion("1.2D+1.6L", TipoCombinacion.ULTIMA, N=1350.0, Mx=90.0, My=60.0,
                    Vx=30.0, Vy=22.0),
    ]

    rz = calcular_zapata(base, columna, suelo, hormigon, acero, combos, db=0.016)

    print(memoria_texto(rz))
    try:
        ruta = memoria_pdf(rz, "examples/memoria_demo.pdf")
        print(f"\nPDF generado: {ruta}")
    except Exception as exc:  # pragma: no cover
        print(f"\n(No se pudo generar PDF: {exc})")


if __name__ == "__main__":
    main()
