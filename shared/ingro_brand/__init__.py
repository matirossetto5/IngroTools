"""ingro_brand — identidad visual y base común de la plataforma INGROMA.

Expone el ícono, el isologo y la hoja de estilos (QSS), la ventana estándar
(`ventana`), y el motor único de memorias de cálculo (`memoria`: PDF, Word,
HTML y texto con el mismo formato en todas las herramientas).

No depende de ningún módulo de negocio. Los nombres de `theme` (que necesitan
PySide6) se cargan recién al pedirlos, así `ingro_brand.memoria` se puede usar
sin Qt (p. ej. desde el núcleo de cálculo o en tests sin interfaz).
"""

__all__ = [
    "app_icon",
    "apply_theme",
    "install_wheel_guard",
    "logo_data_uri",
    "wordmark_pixmap",
]


def __getattr__(nombre):
    if nombre in __all__:
        from ingro_brand import theme
        return getattr(theme, nombre)
    raise AttributeError(f"module 'ingro_brand' has no attribute {nombre!r}")
