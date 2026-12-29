// Placa colaborante ALCOR 75 — «Manual Técnico Placa Colaborante Alcor 75», edición 2025 rev. 00.
// Todo lo de este archivo está transcripto del manual; nada es estimado.

export type Gauge = 22 | 20 | 18;
export const GAUGES: Gauge[] = [22, 20, 18];
export const DECK_GRADES = [21, 25, 30]; // hormigones que ofrece la herramienta

// Propiedades de la sección de acero sin hormigón (por metro de ancho). Acero ZAR 250, Fy = 250 MPa, galvanizado Z-275.
// Sx+ es el módulo efectivo para la fibra superior y Sx- para la inferior.
export interface DeckSection {
  gauge: Gauge;
  t: number; // mm, espesor de la chapa
  weight: number; // kg/m²
  As: number; // cm²/m, sección bruta
  Ix: number; // cm⁴/m, inercia efectiva
  SxTop: number; // cm³/m (Sx ef+)
  SxBot: number; // cm³/m (Sx ef-)
}

export const DECK_SECTIONS: Record<Gauge, DeckSection> = {
  22: { gauge: 22, t: 0.7, weight: 8.3, As: 9.58, Ix: 85.8, SxTop: 21.4, SxBot: 24.1 },
  20: { gauge: 20, t: 0.9, weight: 10.4, As: 12.3, Ix: 117.2, SxTop: 30.1, SxBot: 31.7 },
  18: { gauge: 18, t: 1.25, weight: 14.1, As: 17.1, Ix: 167, SxTop: 43.8, SxBot: 43.8 },
};

export const DECK = {
  ribHeight: 75, // mm, altura del nervio
  usefulWidth: 850, // mm, ancho útil
  // Detalles constructivos Alcor 75 (rev. 22), detalle 1: tres crestas por placa, a 139 mm de cada borde y a 286 mm entre sí.
  profile: { pitch: 286, edgeToCrest: 139, crests: 3 },
  minLength: 0.5, // m
  maxLength: 14.5, // m
  Fy: 250, // MPa
  concreteMinGrade: 21, // H21: hormigón de las tablas y mínimo exigido
  minToppingOverCrest: 50, // mm
  maxPointLoadFactor: 1.3, // cargas puntuales: carga uniforme equivalente amplificada un 30 %
  minSideBearing: 2, // cm, apoyo de los bordes longitudinales que llegan al borde de la losa
  minEndBearing: 5, // cm, «pisada» mínima de cada placa sobre la viga
  connector: { diameter: '3/4"', perValley: 1, perMeter: 3, shear: 9750, aboveCrest: 38.1 }, // kg, mm
  mesh: { name: "Q131 (Ø5 15x15)", area: 1.31, weight: 2.06, cover: 2.5 }, // cm²/m, kg/m², cm desde la cara superior
};

// Hormigón sobre la cresta (mm) que tabula el manual, con espesor total de losa = 75 + hc.
export const TOPPINGS = [50, 55, 60, 80, 100, 120];

// Tabla del punto 3 «Cubicación del hormigón y peso propio de los elementos»: volumen de hormigón (m³/m²) y peso del
// hormigón (kg/m²). El peso total del sistema es este más el de la placa.
export const CONCRETE_BY_TOPPING: Record<number, { volume: number; weight: number }> = {
  50: { volume: 0.088, weight: 210 },
  55: { volume: 0.093, weight: 222 },
  60: { volume: 0.098, weight: 234 },
  80: { volume: 0.118, weight: 282 },
  100: { volume: 0.138, weight: 330 },
  120: { volume: 0.158, weight: 378 },
};

// Tablas N° 2 y N° 3: sobrecarga admisible (kg/m²) de la losa compuesta simplemente apoyada, para H21. Ya descuentan el
// peso propio de placa, malla y hormigón. Salen del mínimo entre flexión, corte simple, corte por deslizamiento
// (shear bond) y flecha <= L/360 (Manual SDI/ANSI C-2011). La tabla está topada en 2000 kg/m².
export const LOAD_SPANS = [1.8, 2.0, 2.2, 2.4, 2.6, 2.8, 3.0, 3.2, 3.4, 3.6, 3.8, 4.0, 4.2, 4.4, 4.6, 4.8, 5.0];
export const LOAD_TABLE_CAP = 2000;

export const LOAD_NO_CONNECTORS: Record<Gauge, Record<number, number[]>> = {
  22: {
    50: [1195, 988, 834, 715, 621, 546, 484, 407, 342, 288, 243, 204, 170, 141, 116, 94, 74],
    55: [1263, 1045, 881, 756, 656, 577, 512, 435, 366, 309, 260, 219, 183, 152, 125, 101, 80],
    60: [1332, 1101, 929, 796, 692, 608, 540, 463, 391, 330, 278, 234, 196, 163, 135, 109, 87],
    80: [1605, 1327, 1120, 960, 834, 733, 651, 583, 495, 419, 355, 300, 253, 212, 176, 145, 117],
    100: [1878, 1553, 1310, 1123, 976, 858, 761, 682, 607, 515, 437, 371, 314, 264, 221, 183, 150],
    120: [2000, 1779, 1501, 1286, 1118, 982, 872, 781, 704, 615, 524, 446, 379, 320, 270, 225, 186],
  },
  20: {
    50: [1575, 1312, 1258, 962, 841, 744, 645, 548, 468, 400, 343, 294, 252, 215, 184, 156, 131],
    55: [1665, 1387, 1330, 1017, 889, 786, 689, 586, 500, 428, 367, 315, 270, 231, 197, 168, 141],
    60: [1755, 1462, 1402, 1072, 937, 829, 734, 624, 533, 456, 391, 336, 289, 247, 211, 180, 152],
    80: [2000, 1762, 1689, 1292, 1130, 999, 892, 787, 673, 578, 497, 428, 369, 318, 273, 233, 199],
    100: [2000, 2000, 1977, 1512, 1322, 1169, 1044, 940, 824, 709, 611, 528, 456, 394, 339, 292, 250],
    120: [2000, 2000, 2000, 1731, 1514, 1339, 1195, 1076, 976, 846, 730, 632, 547, 474, 410, 354, 304],
  },
  18: {
    50: [1727, 1473, 1279, 1126, 1003, 903, 819, 749, 679, 588, 511, 446, 389, 341, 298, 260, 227],
    55: [1826, 1557, 1352, 1190, 1060, 954, 866, 792, 725, 628, 547, 477, 417, 365, 319, 279, 244],
    60: [1925, 1641, 1425, 1254, 1118, 1006, 913, 834, 768, 670, 583, 509, 445, 390, 341, 299, 261],
    80: [2000, 1978, 1717, 1512, 1347, 1212, 1100, 1006, 925, 847, 739, 646, 566, 497, 436, 383, 337],
    100: [2000, 2000, 2000, 1769, 1576, 1418, 1287, 1177, 1083, 1002, 906, 794, 697, 613, 540, 476, 419],
    120: [2000, 2000, 2000, 2000, 1805, 1625, 1475, 1348, 1240, 1147, 1067, 949, 834, 735, 649, 573, 506],
  },
};

// Con un conector Ø 3/4" por valle (3 por metro). El manual no tabula 50 mm sobre la cresta con conectores.
export const LOAD_WITH_CONNECTORS: Record<Gauge, Record<number, number[]>> = {
  22: {
    55: [2000, 2000, 1639, 1351, 1127, 949, 805, 688, 590, 509, 440, 381, 330, 286, 247, 214, 184],
    60: [2000, 2000, 1736, 1431, 1193, 1005, 853, 729, 626, 539, 466, 404, 350, 304, 263, 227, 196],
    80: [2000, 2000, 2000, 1750, 1460, 1230, 1045, 893, 767, 662, 573, 496, 431, 374, 325, 281, 243],
    100: [2000, 2000, 2000, 2000, 1727, 1455, 1236, 1057, 909, 784, 679, 589, 512, 445, 386, 335, 290],
    120: [2000, 2000, 2000, 2000, 1993, 1680, 1428, 1222, 1050, 907, 786, 682, 593, 515, 448, 389, 337],
  },
  20: {
    55: [2000, 2000, 2000, 1736, 1455, 1232, 1051, 904, 782, 679, 592, 518, 455, 399, 351, 309, 272],
    60: [2000, 2000, 2000, 1841, 1543, 1306, 1115, 959, 829, 721, 629, 551, 483, 425, 374, 329, 289],
    80: [2000, 2000, 2000, 2000, 1895, 1605, 1371, 1180, 1021, 888, 776, 679, 597, 525, 463, 408, 359],
    100: [2000, 2000, 2000, 2000, 2000, 1904, 1627, 1400, 1213, 1055, 922, 808, 710, 626, 552, 487, 429],
    120: [2000, 2000, 2000, 2000, 2000, 2000, 1883, 1621, 1404, 1222, 1069, 937, 824, 726, 641, 566, 499],
  },
  18: {
    55: [2000, 2000, 2000, 2000, 1995, 1696, 1456, 1259, 1096, 959, 844, 745, 660, 586, 522, 465, 416],
    60: [2000, 2000, 2000, 2000, 2000, 1804, 1548, 1339, 1166, 1021, 898, 793, 703, 624, 556, 496, 443],
    80: [2000, 2000, 2000, 2000, 2000, 2000, 1918, 1660, 1446, 1267, 1115, 986, 874, 778, 693, 619, 554],
    100: [2000, 2000, 2000, 2000, 2000, 2000, 2000, 1980, 1726, 1512, 1332, 1178, 1046, 931, 831, 743, 665],
    120: [2000, 2000, 2000, 2000, 2000, 2000, 2000, 2000, 2000, 1758, 1549, 1371, 1217, 1084, 968, 866, 776],
  },
};

// Tabla N° 1: longitud máxima sin apuntalamiento (m), según tramos continuos de placa. SDI: peso de placa + hormigón
// fresco + carga de construcción de 100 kg/m² o 200 kg puntual al centro; tensión de trabajo 1560 kg/cm² y flecha
// L/180 o 19 mm. La separación entre apoyos es entre ejes, con pisada mínima de 5 cm. El manual no tabula 60 mm.
export type SpanCount = 1 | 2 | 3; // simple, doble, triple (o más)
export const UNSHORED_TOPPINGS = [50, 55, 80, 100, 120];
export const UNSHORED_LENGTH: Record<Gauge, Record<SpanCount, number[]>> = {
  22: { 1: [2.32, 2.27, 2.06, 1.94, 1.83], 2: [2.90, 2.84, 2.55, 2.27, 2.05], 3: [2.99, 2.93, 2.67, 2.51, 2.33] },
  20: { 1: [2.84, 2.78, 2.52, 2.36, 2.23], 2: [3.46, 3.40, 3.11, 2.92, 2.77], 3: [3.58, 3.51, 3.21, 3.02, 2.86] },
  18: { 1: [3.52, 3.44, 3.11, 2.91, 2.74], 2: [4.18, 4.10, 3.76, 3.54, 3.35], 3: [4.20, 4.16, 3.88, 3.66, 3.47] },
};
