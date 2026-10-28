"""Descripciones (tooltips) de cada variable de entrada de Fundar.

Vienen de la interfaz Tkinter anterior (retirada; sigue en el historial de git). Esta es la única fuente.
"""

DESCRIPCIONES: dict[str, str] = {'L': 'Largo de la base, en la dirección x (planta).',
 'B': 'Ancho de la base, en la dirección y (planta).',
 'h': 'Canto (espesor) de la base.',
 'Df': 'Profundidad de fundación: desde el nivel del terreno natural hasta el plano de '
       'apoyo de la base.',
 'recub': 'Recubrimiento de hormigón sobre la armadura inferior de la base.',
 'bx': 'Lado de la columna en la dirección x.',
 'by': 'Lado de la columna en la dirección y.',
 'ecc_lado': 'Lado o esquina hacia donde se corre la columna, para bases de medianera '
             'o lindero. "Centrada" = columna en el centro de la base.',
 'ecc_dist': 'Distancia libre entre el borde de la columna y el borde de la base, '
             'medida en el lado/esquina elegido.',
 'fc': "f'c: resistencia característica a compresión del hormigón.",
 'fy': 'fy: tensión de fluencia del acero de la armadura.',
 'q_adm': 'Tensión admisible del suelo, ingresada en forma directa (alternativa a '
          'calcularla a partir de cohesión c y fricción φ).',
 'gamma_suelo': 'γ: peso específico (densidad) del suelo.',
 'delta': 'δ: ángulo de fricción entre la base y el suelo, usado en la verificación al '
          'deslizamiento.',
 'cohesion': 'c: cohesión del suelo (modelo Mohr-Coulomb). Se usa si no se ingresó '
             'q_adm en forma directa.',
 'phi': 'φ: ángulo de fricción interna del suelo. Se usa si no se ingresó q_adm en '
        'forma directa.',
 'Es': 'Es: módulo de elasticidad del suelo, para el asentamiento inmediato (A.5, '
       'opcional).',
 'nu': 'ν: coeficiente de Poisson del suelo, para el asentamiento inmediato (A.5, '
       'opcional).',
 'Cc': 'Cc: índice de compresión del suelo, para el asentamiento por consolidación '
       '(A.5, opcional).',
 'e0': 'e0: relación de vacíos inicial del suelo, para el asentamiento por '
       'consolidación (A.5, opcional).',
 'H_compresible': 'Espesor del estrato compresible bajo la base, para el asentamiento '
                  'por consolidación (A.5, opcional).',
 'db': 'd_b: diámetro de la barra de la armadura de la base (cara inferior).',
 'incluir_sup': 'Considera (tildada) o no (destildada) la armadura superior de la base '
                '(cara superior, por flexión invertida bajo levantamiento, B.9). '
                'Destildada: no se adopta ni se dibuja, aunque el chequeo de '
                'levantamiento siga informando si hiciera falta.',
 'db_top': 'd_b de la armadura superior (cara superior, por flexión invertida bajo '
           'levantamiento, B.9). Vacío = usar el mismo diámetro que la armadura '
           'inferior (d_b). Solo se adopta armadura superior si alguna combinación de '
           'carga última da Nu ≤ 0 (tracción neta en el arranque de columna) y está '
           'tildada «armadura superior».',
 'd_agg': 'd_agg: tamaño máximo del agregado grueso del hormigón (incide en el '
          'recubrimiento y la separación de barras).',
 'patilla_inf': 'Longitud de la patilla (tramo recto del gancho a 90°) de la armadura '
                'INFERIOR de la base (cm). Vacío = mínima reglamentaria 12·db (art. '
                '25.3.1). Es un dato de detallado/despiece; no altera las '
                'verificaciones.',
 'patilla_sup': 'Longitud de la patilla (tramo recto del gancho a 90°) de la armadura '
                'SUPERIOR de la base (cm). Vacío = barra recta sin gancho. Solo se '
                'representa si se adoptó armadura superior (levantamiento, B.9).',
 'tipo_columna': 'Ubicación de la columna en la planta de la estructura '
                 '(interior/borde/esquina), usada en el corte por punzonado (αs). Es un '
                 'mínimo: si la columna queda a menos de d/2 del borde de la base '
                 '(medianera/lindero), el punzonado se calcula con el perímetro recortado '
                 'por el borde y se usa la ubicación que deduce la geometría si es más '
                 'desfavorable.',
 'superficie_junta': 'Rugosidad de la junta hormigón-hormigón entre la columna y la '
                     'base, usada en corte por fricción.',
 'f1': 'f₁: factor de la sobrecarga L en las combinaciones últimas (A.4.3). 0.5 en '
       'general; 1.0 en depósitos, garajes y áreas con sobrecargas mayores a 500 '
       'kg/m².',
 'f2': 'f₂: factor de la carga de nieve S en las combinaciones últimas (A.4.3). 0.2 en '
       'general; 0.7 en zonas de nieve intensa o techos que retienen agua.',
 'fw': 'Factor de la carga de viento W en las combinaciones últimas (A.4.3). Depende del '
       'NIVEL con que cargaste W: 1.6 (o 1.5) si es viento de servicio (CIRSOC 102-2005); '
       '1.0 si es viento a nivel último (CIRSOC 102-25 / Ingrowind, Apéndice B). Con 1.0 las '
       'combinaciones de servicio usan 0,6·W y la W que acompaña a otra acción variable es '
       '0,5·W.',
 'industrial': 'Agrega la combinación industrial (A.4.3-7), para estructuras con '
               'equipos u operaciones que generan cargas vivas sostenidas altas.',
 'tipo': 'Tipo de acción según CIRSOC 201: D=permanente, L=sobrecarga, Lr=sobrecarga '
         'de techo, W=viento, E=sismo, S=nieve, R=lluvia, H=empuje de suelo, '
         'F=fluidos, T=temperatura.',
 'nombre': 'Nombre descriptivo de la hipótesis de carga.',
 'Rx': 'Reacción horizontal en la dirección x (Ton).',
 'Ry': 'Reacción horizontal en la dirección y (Ton).',
 'Rz': 'Reacción vertical (Ton). Rz(−) = compresión, Rz(+) = tracción o levantamiento.',
 'Mx': 'Momento flector alrededor del eje x (Ton·m).',
 'My': 'Momento flector alrededor del eje y (Ton·m).',
 'Mz': 'Momento torsor alrededor del eje z (Ton·m). No se usa en el cálculo de la '
       'base.',
 'tronco_h': 'Altura del tronco que sobresale del NTN (nivel de terreno natural), '
             'hasta el arranque de la estructura. La altura TOTAL del tronco (desde el '
             'tope de la base) se calcula como h_tronco + Df − h (suma el tramo '
             'enterrado entre el tope de la base y el NTN). Opcional: si se carga, el '
             'tronco se verifica estructuralmente (Bloque C: cuantía o pedestal '
             'simple, estribos, empalme espera-tronco, flexocompresión y esbeltez) y '
             'su peso propio suma a la capacidad al levantamiento (B.9).',
 'tronco_n_esquina': 'Cantidad de barras de esquina del tronco (una por vértice): 0 '
                     '(sin esquineros) o 4.',
 'tronco_n_cara_x': 'Cantidad de barras intermedias (sin contar esquinas) en CADA una '
                    'de las dos caras normales al eje x del tronco.',
 'tronco_n_cara_y': 'Cantidad de barras intermedias (sin contar esquinas) en CADA una '
                    'de las dos caras normales al eje y del tronco.',
 'tronco_de_esq': 'Diámetro de las barras de esquina del tronco. Las esquinas suelen '
                  'llevar mayor diámetro por recibir la mayor tensión en '
                  'flexocompresión biaxial.',
 'tronco_de_cx': 'Diámetro de las barras intermedias (sin contar esquinas) de las '
                 'caras ±x del tronco.',
 'tronco_de_cy': 'Diámetro de las barras intermedias (sin contar esquinas) de las '
                 'caras ±y del tronco.',
 'tronco_de': 'Diámetro de los estribos del tronco.',
 'tronco_se': 'Separación entre estribos del tronco (cm). Por defecto 15 cm.',
 'tronco_recub': 'Recubrimiento de hormigón del tronco (por defecto, el mismo de la '
                 'base).',
 'tronco_gancho': 'Los hierros de espera (o longitudinales del tronco) se disponen con '
                  'gancho estándar a 90° en su extremo anclado (art. 25.4.3), en vez '
                  'de barra recta. Reduce la longitud de anclaje requerida y aumenta '
                  'la capacidad al levantamiento por tracción (B.9).',
 'tronco_patilla': 'Longitud de la patilla (tramo recto del gancho a 90°) de los '
                   'hierros longitudinales del tronco (cm). Vacío = mínima '
                   'reglamentaria 12·db (art. 25.3.1). Dobla hacia el interior de la '
                   'sección, apoyando sobre la armadura inferior de la base. Solo '
                   'aplica si se tildó «gancho en espera».',
 'tronco_verificar': 'Tildada (por defecto): se corren las comprobaciones '
                     'estructurales del tronco (Bloque C: recubrimiento, '
                     'cuantía/pedestal simple, cantidad de barras, separación, '
                     'estribos, empalme espera-tronco, flexocompresión biaxial y '
                     'esbeltez). Destildada: no se verifica el tronco, pero se lo '
                     'sigue considerando para el peso propio (vuelco y levantamiento '
                     'B.9), el dibujo y el cómputo de materiales.'}
