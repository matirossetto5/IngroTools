"""Detector automático de datos de una factura eléctrica a partir de su texto
(el que se extrae de un PDF digital de la distribuidora).

Devuelve lo que encuentra —período, kWh consumidos, importe total, energía
inyectada, distribuidora y tarifa— y deja constancia de qué tan seguro está
de cada dato, para que la interfaz los muestre precargados y el usuario los
confirme antes de sumarlos: una lectura equivocada nunca entra sola al
cálculo. Es heurístico (palabras clave + formato argentino de fechas y
números); las facturas escaneadas o fotos requieren OCR, que acá no se hace."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from pydantic import ValidationError

from engine.consumption.bills import ElectricBill
from engine.consumption.csv_import import parse_date, parse_number

_DATE = r"\d{1,2}[/\-.]\d{1,2}[/\-.](?:\d{4}|\d{2})"
_NUMBER = r"-?\d[\d.,]*"
# Entre las dos fechas puede haber "al", "y", un guion... o nada: el OCR suele pegarlas.
_PERIOD_RE = re.compile(rf"({_DATE})\s*(?:(?:al|a|hasta|y|e|-|–|—)\s*)?({_DATE})", re.IGNORECASE)
# Consumo sin la unidad (muchas facturas escriben "Consumo: 322" a secas).
_KWH_BARE_RE = re.compile(
    r"(?:consumo(?:\s+total)?|total\s+a\s+facturar|energia\s+activa)\s*[:.]?\s*(\d{1,3}(?:[.,]\d{3})*|\d{1,6})(?![\d,.]*\s*[/%$])",
)
_PERIOD_DESDE_RE = re.compile(rf"desde\s*(?:el\s*)?({_DATE}).{{0,25}}?hasta\s*(?:el\s*)?({_DATE})", re.IGNORECASE)
_MONTHS = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
    "jul": 7, "ago": 8, "sep": 9, "set": 9, "oct": 10, "nov": 11, "dic": 12,
}
# "Período: JUN-2022", "Periodo facturado: junio 2022", "PERIODO: 06/2022" (mes completo, sin días).
_PERIOD_MONTH_RE = re.compile(
    r"per[ií]odo[^0-9a-z\n]{0,12}(?:facturado|de consumo)?[^0-9a-z\n]{0,6}"
    r"(?:(?P<name>[a-z]{3,10})[\s./-]*(?P<y1>\d{4}|\d{2})|(?P<m>\d{1,2})[/.-](?P<y2>\d{4}))\b",
    re.IGNORECASE,
)
_KWH_RE = re.compile(rf"({_NUMBER})\s*kwh\b", re.IGNORECASE)
_AMOUNT_RE = re.compile(rf"\$\s*({_NUMBER})|({_NUMBER})")

_DISTRIBUTORS = (
    ("Edenor", "edenor"),
    ("Edesur", "edesur"),
    ("EDELAP", "edelap"),
    ("EPEC", "epec"),
    ("EPE Santa Fe", "empresa provincial de la energia"),
    ("EPE Santa Fe", "epe santa fe"),
    ("EDEA", "edea"),
    ("EDES", "edes s.a"),
    ("Cooperativa eléctrica", "cooperativa"),
    ("EMSA Misiones", "emsa"),
    ("EDET", "edet"),
    ("EDESA", "edesa"),
    ("ENERSA", "enersa"),
    ("EDEMSA", "edemsa"),
    ("Energía San Juan", "energia san juan"),
    ("Energía de Catamarca", "ecsapem"),
    ("DPEC Corrientes", "dpec"),
    ("SECHEEP", "secheep"),
    ("Camuzzi/EDERSA", "edersa"),
    ("EDEN", "eden s.a"),
)
_TARIFF_RE = re.compile(r"\b(T[123]\s*[-–]?\s*(?:R[1-9]|G[1-9]|AP|[A-Z]{1,3}\d?))\b", re.IGNORECASE)

_KWH_PRIORITY = (
    # (palabras clave de la línea, puntaje): se prefiere el consumo total del período.
    (("consumo total", "total consumo", "energia total", "total energia", "consumo del periodo",
      "consumo facturado", "energia consumida", "total kwh"), 3),
    (("consumo", "energia activa", "energia", "kwh consumidos"), 2),
)
_KWH_EXCLUDE = ("inyect", "genera", "entreg", "excedent", "saldo", "credito", "potencia", "promedio",
                "anterior", "mismo periodo", "equivalente", "ahorro", "bonific")
_INJECT_WORDS = ("inyect", "excedente", "energia entregada", "generacion distribuida", "energia generada")
_AMOUNT_WORDS = (
    ("total a pagar", 4), ("importe total", 4), ("total factura", 4), ("total de la factura", 4),
    ("importe a pagar", 4), ("monto a pagar", 4), ("total a abonar", 4), ("total facturado", 3),
    ("total", 1),
)
MIN_PLAUSIBLE_KWH = 5.0  # "1 kWh" es una unidad suelta (p. ej. precio por kWh), no el consumo
MAX_PLAUSIBLE_KWH = 20_000.0
MIN_PLAUSIBLE_AMOUNT = 50.0  # una factura real nunca es de $1 o $8: es otro número suelto
_AMOUNT_EXCLUDE = ("subtotal", "sub total", "sub-total", "iva", "impuesto", "anterior", "vencido",
                   "interes", "kwh", "mora", "recargo", "saldo", "pagos")


@dataclass
class DetectedBill:
    """Datos detectados de una factura; los que no se encontraron quedan en `None`."""

    period_start: date | None = None
    period_end: date | None = None
    kwh: float | None = None
    amount: float | None = None
    injected_kwh: float = 0.0
    distributor: str | None = None
    tariff: str | None = None
    confidence: dict[str, str] = field(default_factory=dict)
    """Por campo: `alta` (palabra clave clara) o `baja` (inferido/ambiguo)."""
    warnings: list[str] = field(default_factory=list)

    @property
    def has_core_data(self) -> bool:
        return None not in (self.period_start, self.period_end, self.kwh)

    @property
    def needs_review(self) -> bool:
        return (not self.has_core_data) or "baja" in self.confidence.values() or bool(self.warnings)

    def to_bill(self) -> ElectricBill:
        """Arma la factura; falla con `ValueError` si faltan datos o son inválidos."""
        if not self.has_core_data:
            missing = [
                name for name, value in (("período", self.period_start and self.period_end), ("kWh", self.kwh))
                if not value
            ]
            raise ValueError("No se detectó: " + ", ".join(missing))
        try:
            return ElectricBill(
                period_start=self.period_start,  # type: ignore[arg-type]
                period_end=self.period_end,  # type: ignore[arg-type]
                kwh=self.kwh,  # type: ignore[arg-type]
                amount=self.amount,
                injected_kwh=self.injected_kwh,
            )
        except ValidationError as exc:
            raise ValueError(exc.errors()[0]["msg"]) from exc


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp")
_OCR_ENGINE = None


class OcrUnavailableError(RuntimeError):
    """No está instalado el motor de OCR (`pip install rapidocr-onnxruntime`)."""


def _ocr_engine():
    global _OCR_ENGINE
    if _OCR_ENGINE is None:
        try:
            from rapidocr_onnxruntime import (
                RapidOCR,
            )
        except ImportError as exc:
            raise OcrUnavailableError(
                "Para leer fotos o PDF escaneados instalá el reconocimiento de texto: pip install rapidocr-onnxruntime"
            ) from exc
        _OCR_ENGINE = RapidOCR()
    return _OCR_ENGINE


def _lines_from_ocr(results) -> str:
    """Arma renglones de texto con las cajas que devuelve el OCR: las que están a la misma altura
    se juntan, de izquierda a derecha, como se leen en la factura."""
    boxes = []
    for box, text, _conf in results or []:
        ys = [p[1] for p in box]
        xs = [p[0] for p in box]
        boxes.append(((min(ys) + max(ys)) / 2, max(ys) - min(ys), min(xs), text))
    if not boxes:
        return ""
    heights = sorted(h for _, h, _, _ in boxes)
    tolerance = max(4.0, heights[len(heights) // 2] * 0.6)
    boxes.sort()
    lines: list[list[tuple[float, float, str]]] = []
    line_y = None
    for y, _h, x, text in boxes:
        if line_y is None or abs(y - line_y) > tolerance:
            lines.append([])
            line_y = y
        lines[-1].append((x, y, text))
        line_y = sum(p[1] for p in lines[-1]) / len(lines[-1])
    return "\n".join("  ".join(t for _, _, t in sorted(line)) for line in lines)


def extract_text_from_image(path: str | Path, enhance: bool = False) -> str:
    """Texto de una foto o captura de una factura, con OCR. `enhance` mejora contraste y tamaño
    antes (ayuda en fotos oscuras, pero en capturas limpias puede empeorar la lectura)."""
    results, _ = _ocr_engine()(_prepare_image(path) if enhance else str(path))
    return _lines_from_ocr(results)


def _prepare_image(path: str | Path):
    """Imagen lista para el OCR: escala de grises, contraste y tamaño mínimo (las fotos chicas o
    con poca luz se leen mucho mejor así). Sin Pillow/numpy se le pasa el archivo tal cual."""
    try:
        import numpy as np
        from PIL import Image, ImageOps
    except ImportError:
        return str(path)
    with Image.open(path) as img:
        gray = ImageOps.autocontrast(ImageOps.exif_transpose(img).convert("L"), cutoff=1)
    if gray.width < 1600:
        factor = 1600 / gray.width
        gray = gray.resize((1600, round(gray.height * factor)), Image.LANCZOS)
    return np.array(gray)


def extract_text_and_source(path: str | Path) -> tuple[str, bool]:
    """Texto de una factura en PDF (digital o escaneado) o imagen, y si hizo falta OCR.
    Los PDF con texto se leen directo; los escaneados y las imágenes pasan por OCR."""
    path = Path(path)
    if path.suffix.lower() in IMAGE_SUFFIXES:
        return extract_text_from_image(path), True
    text = extract_text_from_pdf(path)
    if len(text.strip()) >= 40:
        return text, False
    ocr = _ocr_pdf_pages(path)
    return (ocr, True) if ocr else (text, False)


def extract_text(path: str | Path) -> str:
    return extract_text_and_source(path)[0]


def _ocr_pdf_pages(path: Path) -> str:
    try:
        import pymupdf
    except ImportError:
        return ""
    parts = []
    with pymupdf.open(str(path)) as doc:
        for page in doc:
            png = page.get_pixmap(dpi=200).tobytes("png")
            results, _ = _ocr_engine()(png)
            parts.append(_lines_from_ocr(results))
    return "\n".join(parts)


def extract_text_from_pdf(path: str | Path) -> str:
    """Texto de un PDF digital. Usa PyMuPDF (o pypdf si no está); un PDF
    escaneado devuelve texto vacío y el llamador debe avisarlo."""
    path = Path(path)
    try:
        import pymupdf
    except ImportError:
        pymupdf = None
    if pymupdf is not None:
        with pymupdf.open(str(path)) as doc:
            return "\n".join(page.get_text() for page in doc)
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError("Para leer PDF instalá PyMuPDF: pip install pymupdf") from exc
    return "\n".join(page.extract_text() or "" for page in PdfReader(str(path)).pages)


def _safe_date(text: str) -> date | None:
    try:
        return parse_date(text)
    except ValueError:
        return None


def _detect_period(lines: list[str], out: DetectedBill) -> None:
    folded = [_fold(ln) for ln in lines]
    candidates: list[tuple[int, date, date]] = []
    for idx, line in enumerate(lines):
        # El período puede estar en la línea de la etiqueta o en la siguiente.
        window = " ".join(lines[idx : idx + 2])
        near_label = any(k in " ".join(folded[idx : idx + 2]) for k in ("periodo", "consumo", "facturad", "lectura", "entre"))
        for regex in (_PERIOD_DESDE_RE, _PERIOD_RE):
            match = regex.search(line) or regex.search(window)
            if not match:
                continue
            start, end = _safe_date(match[1]), _safe_date(match[2])
            if start and end and start < end and (end - start).days <= 200:
                candidates.append((2 if near_label else 1, start, end))
                break
    if not candidates:
        if _detect_month_period(folded, out):
            return
        out.warnings.append("No se encontró el período de consumo (fechas desde/hasta).")
        return
    score, start, end = max(candidates, key=lambda c: (c[0], (c[2] - c[1]).days))
    out.period_start, out.period_end = start, end
    out.confidence["period"] = "alta" if score == 2 else "baja"
    # Las facturas suelen expresar "hasta" como la fecha de la lectura siguiente
    # (exclusiva). Se lo avisa si el período da un número de días raro.
    days = (end - start).days + 1
    if not 25 <= days <= 70 and days not in (89, 90, 91, 92, 181, 182, 183, 184, 365, 366):
        out.warnings.append(f"El período detectado dura {days} días; verificá las fechas.")


def _detect_month_period(folded_lines: list[str], out: DetectedBill) -> bool:
    """Si la factura solo dice el mes ("Período: JUN-2022") se toma el mes completo, marcado dudoso."""
    for line in folded_lines:
        match = _PERIOD_MONTH_RE.search(line)
        if not match:
            continue
        if match["name"]:
            month = _MONTHS.get(match["name"][:3])
            year_text = match["y1"]
        else:
            month, year_text = int(match["m"]), match["y2"]
        if month is None or not 1 <= month <= 12:
            continue
        year = int(year_text) + (2000 if len(year_text) == 2 else 0)
        if not 2000 <= year <= 2100:
            continue
        out.period_start = date(year, month, 1)
        out.period_end = date(year + (month == 12), month % 12 + 1, 1) - timedelta(days=1)
        out.confidence["period"] = "baja"
        out.warnings.append("La factura solo indica el mes del período; se tomó el mes completo. Verificá las fechas.")
        return True
    return False


def _numbers_kwh(line: str) -> list[float]:
    values = []
    for match in _KWH_RE.finditer(line):
        try:
            values.append(parse_number(match[1]))
        except ValueError:
            continue
    return values


def _bare_consumption(lines: list[str]) -> float | None:
    """Consumo escrito sin unidad ("Consumo: 322"); solo se usa si no hay nada en kWh."""
    for line in lines:
        folded = _fold(line)
        if any(w in folded for w in _KWH_EXCLUDE):
            continue
        match = _KWH_BARE_RE.search(folded)
        if match:
            try:
                value = parse_number(match[1])
            except ValueError:
                continue
            if 1 <= value <= 100_000:
                return value
    return None


def _detect_kwh(lines: list[str], out: DetectedBill) -> None:
    best: tuple[int, float] | None = None
    injected: list[float] = []
    for idx, line in enumerate(lines):
        folded = _fold(line)
        # El valor puede venir en la línea siguiente a la etiqueta (tablas partidas).
        values = _numbers_kwh(line) or (_numbers_kwh(lines[idx + 1]) if idx + 1 < len(lines) else [])
        if not values:
            continue
        if any(w in folded for w in _INJECT_WORDS):
            injected.append(values[0])
            continue
        if any(w in folded for w in _KWH_EXCLUDE):
            continue
        if values[0] < MIN_PLAUSIBLE_KWH:
            continue
        for words, score in _KWH_PRIORITY:
            if any(w in folded for w in words):
                if best is None or score > best[0]:
                    best = (score, values[0])
                break
    if best is not None:
        out.kwh = best[1]
        out.confidence["kwh"] = "alta" if best[0] >= 3 else "baja"
    else:
        # Último recurso: el mayor valor en kWh del documento, marcado como dudoso.
        every = [v for ln in lines for v in _numbers_kwh(ln) if MIN_PLAUSIBLE_KWH <= v <= MAX_PLAUSIBLE_KWH]
        bare = _bare_consumption(lines)
        if every:
            out.kwh = max(every)
            out.confidence["kwh"] = "baja"
        elif bare is not None:
            out.kwh = bare
            out.confidence["kwh"] = "baja"
        else:
            out.warnings.append("No se encontró el consumo en kWh.")
    if injected:
        out.injected_kwh = max(injected)
        out.confidence["injected_kwh"] = "alta"


def _detect_amount(lines: list[str], out: DetectedBill) -> None:
    best: tuple[int, float] | None = None
    lines = [ln.replace("*", " ") for ln in lines]  # relleno de asteriscos: "$*****1.168,72"
    for idx, line in enumerate(lines):
        folded = _fold(line)
        if any(w in folded for w in _AMOUNT_EXCLUDE):
            continue
        for word, score in _AMOUNT_WORDS:
            if word not in folded:
                continue
            tail = line[folded.index(word) + len(word) :] if len(folded) == len(line) else line
            found = _AMOUNT_RE.findall(tail) or (_AMOUNT_RE.findall(lines[idx + 1]) if idx + 1 < len(lines) else [])
            for dollar, bare in found:
                raw = dollar or bare
                try:
                    value = parse_number(raw)
                except ValueError:
                    continue
                if value >= MIN_PLAUSIBLE_AMOUNT and (best is None or score > best[0]):
                    best = (score, value)
                break
            break
    if best is not None:
        out.amount = best[1]
        out.confidence["amount"] = "alta" if best[0] >= 3 else "baja"


def _detect_distributor_and_tariff(text: str, out: DetectedBill) -> None:
    folded = _fold(text)
    for name, needle in _DISTRIBUTORS:
        if re.search(rf"\b{re.escape(needle)}", folded):
            out.distributor = name
            break
    match = _TARIFF_RE.search(text)
    if match:
        out.tariff = re.sub(r"\s+", "", match[1].upper()).replace("–", "-")


def detect_bill_data(text: str) -> DetectedBill:
    """Detecta los datos de una factura eléctrica en `text`."""
    detected = DetectedBill()
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in text.splitlines()]
    lines = [ln for ln in lines if ln]
    if not lines:
        detected.warnings.append("El documento no tiene texto (¿es un PDF escaneado o una foto?).")
        return detected
    _detect_period(lines, detected)
    _detect_kwh(lines, detected)
    _detect_amount(lines, detected)
    _detect_distributor_and_tariff(text, detected)
    if detected.kwh is not None and detected.period_start and detected.period_end and detected.injected_kwh > detected.kwh * 5:
        detected.warnings.append("La energía inyectada detectada es mucho mayor que el consumo; verificala.")
    return detected


def detect_bill_in_file(path: str | Path) -> DetectedBill:
    """Detecta los datos de una factura en PDF (digital o escaneado) o en una imagen."""
    text, used_ocr = extract_text_and_source(path)
    detected = detect_bill_data(text)
    if used_ocr and Path(path).suffix.lower() in IMAGE_SUFFIXES and not detected.has_core_data:
        # Segunda pasada con la imagen mejorada; se queda con la que detectó más datos.
        retry = detect_bill_data(extract_text_from_image(path, enhance=True))
        found = lambda d: sum(v is not None for v in (d.period_start, d.kwh, d.amount))
        if found(retry) > found(detected):
            detected = retry
    if used_ocr:
        # Una foto se lee con errores (un dígito de más o de menos pasa inadvertido): se pide revisar todo.
        detected.confidence = dict.fromkeys(detected.confidence, "baja")
        detected.warnings.insert(0, "Factura leída desde una foto: revisá todos los datos contra el papel.")
    return detected


def detect_bill_in_pdf(path: str | Path) -> DetectedBill:
    return detect_bill_in_file(path)
