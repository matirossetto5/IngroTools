"""ingro_brand — identidad visual compartida de la plataforma INGROMA.

Expone el ícono, el isologo y la hoja de estilos (QSS) usados por el shell
y, a futuro, por cada módulo migrado a PySide6, para que todas las
herramientas de la familia Ingro se vean como una única plataforma.

No depende de ningún módulo de negocio: solo assets estáticos + helpers de
Qt. Cambiar un color o el logo acá se propaga a toda la plataforma sin
tocar el código de cada herramienta.
"""

from ingro_brand.theme import (
    app_icon,
    apply_theme,
    install_wheel_guard,
    logo_data_uri,
    wordmark_pixmap,
)

__all__ = [
    "app_icon",
    "apply_theme",
    "install_wheel_guard",
    "logo_data_uri",
    "wordmark_pixmap",
]
