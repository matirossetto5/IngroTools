"""Tabla de intensidades de lluvia de diseno por localidad."""

import pytest

from ingrohydra.datos import intensidad_lluvia as il


# Las 24 jurisdicciones (23 provincias + CABA) que deben tener su capital.
JURISDICCIONES = {
    "Buenos Aires", "CABA", "Catamarca", "Chaco", "Chubut", "Cordoba",
    "Corrientes", "Entre Rios", "Formosa", "Jujuy", "La Pampa", "La Rioja",
    "Mendoza", "Misiones", "Neuquen", "Rio Negro", "Salta", "San Juan",
    "San Luis", "Santa Cruz", "Santa Fe", "Santiago del Estero",
    "Tierra del Fuego", "Tucuman",
}


def test_localidades_no_vacio():
    locs = il.localidades()
    assert "Rosario (Santa Fe)" in locs
    assert il.LOCALIDAD_PERSONALIZADA not in locs  # el sentinel no es una localidad


def test_estan_todas_las_capitales():
    provincias = {il.datos(loc).provincia for loc in il.localidades()}
    assert JURISDICCIONES <= provincias, JURISDICCIONES - provincias


def test_valor_diseno_es_extremo_superior_de_10min():
    d = il.datos("Cordoba (Cordoba)")
    assert d.rango(10) == (100, 125)
    assert il.valor_diseno("Cordoba (Cordoba)") == 125  # extremo superior a 10 min


def test_diseno_por_duracion():
    d = il.datos("Rosario (Santa Fe)")
    assert d.diseno(10) == 140
    assert d.diseno(60) == 52
    assert d.diseno(10) > d.diseno(60)  # a mayor duracion, menor intensidad


def test_localidad_inexistente():
    with pytest.raises(KeyError):
        il.valor_diseno("Ciudad Inexistente")


def test_valores_de_fuente_no_estimados():
    # Las 13 localidades tomadas de la tabla de referencia no son estimadas.
    for loc in ("Posadas (Misiones)", "Rosario (Santa Fe)", "Buenos Aires (CABA)",
                "Mendoza (Mendoza)", "Neuquen (Neuquen)", "Salta (Salta)"):
        assert il.datos(loc).estimado is False, loc


def test_valores_estimados_marcados():
    # Ciudades agregadas por analogia regional deben quedar marcadas.
    for loc in ("Ushuaia (Tierra del Fuego)", "San Juan (San Juan)",
                "Rawson (Chubut)"):
        assert il.datos(loc).estimado is True, loc


def test_rangos_coherentes():
    # min <= max en cada duracion, y a mayor duracion, menor intensidad.
    for loc in il.localidades():
        d = il.datos(loc)
        for dur, (imin, imax) in d.rangos.items():
            assert 0 < imin <= imax, f"{loc} @ {dur}min"
        assert d.diseno(10) >= d.diseno(30) >= d.diseno(60), loc


def test_es_estimada_distingue_tabla_de_referencia_y_analogia():
    estimadas = [l for l in il.localidades() if il.es_estimada(l)]
    verificadas = [l for l in il.localidades() if not il.es_estimada(l)]
    assert len(verificadas) == 13 and len(estimadas) == 18     # ver docstring del modulo
    assert "Comodoro Rivadavia (Chubut)" in estimadas         # mismos rangos que Rawson (estimada)
    assert il.es_estimada("Personalizado") is False
    assert il.es_estimada("Localidad inexistente") is False
