"""Núcleo de cálculo de Paneles Solares, CIRSOC 102-25.

Fuente normativa: Cap. 4, Art. 4.5.3 (paneles de bajo perfil sobre
techos con theta<=7°, SPRFV, ``techo_bajo_perfil``), Art. 4.5.4
(paneles paralelos a la superficie del techo, cualquier inclinación,
``techo_paralelo``) y Art. 4.5.5 (paneles montados en el terreno con
inclinación fija, ``terreno_inclinacion_fija``); Cap. 5, Art. 5.11
(C&R de paneles sobre cubierta, remite 100% al Art. 4.5.3 -- ver
docstring de ``techo_bajo_perfil``).

Tipología completa salvo la parte DINÁMICA del Art. 4.5.5 (Fig.
4.5-11, coeficientes (GCgndinámico)/(GCgmdinámico) en función de la
frecuencia reducida y el amortiguamiento estructural): requiere la
frecuencia natural del sistema, un dato que este proyecto no deriva
en ningún bloque, y la figura es un conjunto de curvas paramétricas
en amortiguamiento -- ver FLAG en ``terreno_inclinacion_fija``. Las
funciones de fuerza/momento de diseño de paneles en el terreno usan
solo el término estático, documentado explícitamente como una
subestimación del valor completo del artículo.

FLAG encontrado en el análisis de bugs de la sesión: en
``techo_bajo_perfil.calcular_gcrn`` (Art. 4.5.3), el parámetro
``expuesto`` debe reflejar 2 criterios (d0/d1/d2 Y distancia <=1,5*Lp
al borde expuesto de la fila), pero ``panel_expuesto`` -- la única
función del módulo pensada para calcularlo -- solo cubre el primero.
El segundo es geometría derivada (posición del panel dentro de su
fila) que este proyecto no deriva automáticamente, mismo patrón que
la falta de derivación geométrica en ``edificio_cr``/
``cubierta_aislada``. Documentado explícitamente en el docstring de
ambas funciones; quien ensambla el cálculo debe verificar el segundo
criterio a mano antes de pasar ``expuesto=True``.
"""
