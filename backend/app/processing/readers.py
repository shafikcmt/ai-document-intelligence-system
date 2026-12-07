"""Task 1: turn any supported file into text (+ structured tables for spreadsheets)."""
import io
import os
from dataclasses import dataclass, field

import pandas as pd
import pymupdf
from PIL import Image, ImageFilter, ImageOps

from ..config import settings

try:
    import pytesseract
except Exception:  # pragma: no cover
    pytesseract = None


class UnreadableFile(Exception):
    pass


@dataclass
class ReadResult:
    text: str
    method: str
    pages: int = 1
    tables: list = field(default_factory=list)  # [{sheet, columns, rows}]
    warnings: list = field(default_factory=list)


def preprocess(img: Image.Image) -> Image.Image:
    """Improve poor-quality scans: grayscale, autocontrast, upscale small, denoise, sharpen."""
    img = ImageOps.exif_transpose(img).convert("L")
    if min(img.size) < 1000:
        s = 1000 / min(img.size)
        img = img.resize((int(img.width * s), int(img.height * s)), Image.LANCZOS)
    img = ImageOps.autocontrast(img)
    img = img.filter(ImageFilter.MedianFilter(3)).filter(ImageFilter.SHARPEN)
    return img


def ocr_image(img: Image.Image) -> tuple[str, float]:
    if pytesseract is None:
        raise UnreadableFile("OCR engine (pytesseract) not installed")
    img = preprocess(img)
    try:
        data = pytesseract.image_to_data(img, lang=settings.ocr_lang, config="--psm 6",
                                         output_type=pytesseract.Output.DICT)
    except pytesseract.TesseractNotFoundError as e:
        raise UnreadableFile("tesseract binary not found") from e
    words = [(w, float(c)) for w, c in zip(data["text"], data["conf"]) if w.strip() and float(c) >= 0]
    conf = sum(c for _, c in words) / len(words) if words else 0.0
    text = pytesseract.image_to_string(img, lang=settings.ocr_lang, config="--psm 6")
    return text, conf


def read_pdf(path: str) -> ReadResult:
    try:
        doc = pymupdf.open(path)
    except Exception as e:
        raise UnreadableFile(f"corrupted or unreadable PDF: {e}") from e
    if doc.needs_pass:
        raise UnreadableFile("PDF is password protected")
    parts, warnings, used_ocr, used_text = [], [], False, False
    for i, page in enumerate(doc):  # page-by-page keeps memory flat for ~1000 page files
        try:
            txt = page.get_text("text").strip()
            if len(txt) >= 25:
                used_text = True
            else:  # scanned page -> render and OCR
                pix = page.get_pixmap(dpi=settings.ocr_dpi)
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                txt, conf = ocr_image(img)
                used_ocr = True
                if conf < 50:
                    warnings.append(f"page {i + 1}: low OCR confidence {conf:.0f}")
            parts.append(f"\n--- page {i + 1} ---\n{txt}")
        except UnreadableFile as e:
            warnings.append(f"page {i + 1}: {e}")
        except Exception as e:
            warnings.append(f"page {i + 1} failed: {e}")
    n = len(doc)
    doc.close()
    if not any(p.strip("\n- page0123456789") for p in parts):
        raise UnreadableFile("no text could be extracted from PDF")
    method = "mixed" if used_ocr and used_text else "ocr" if used_ocr else "text"
    return ReadResult("".join(parts), method, n, warnings=warnings)


def read_image(path: str) -> ReadResult:
    try:
        img = Image.open(path)
        frames, texts, warnings = getattr(img, "n_frames", 1), [], []
        for i in range(frames):  # multi-page TIFF
            img.seek(i)
            t, conf = ocr_image(img.copy())
            if conf < 50:
                warnings.append(f"frame {i + 1}: low OCR confidence {conf:.0f}")
            texts.append(f"\n--- page {i + 1} ---\n{t}")
    except UnreadableFile:
        raise
    except Exception as e:
        raise UnreadableFile(f"corrupted or unreadable image: {e}") from e
    text = "".join(texts)
    if not text.strip():
        raise UnreadableFile("OCR found no text in image")
    return ReadResult(text, "ocr", frames, warnings=warnings)


def _frames_to_result(frames: dict) -> ReadResult:
    tables, lines = [], []
    for name, df in frames.items():
        df = df.dropna(how="all").dropna(axis=1, how="all")
        if df.empty:
            continue
        df = df.astype(object).where(df.notna(), None)
        cols = [str(c) for c in df.columns]
        rows = df.values.tolist()
        tables.append({"sheet": str(name), "columns": cols, "rows": rows})
        lines.append(f"=== sheet: {name} ===")
        lines.append(" | ".join(cols))
        lines += [" | ".join("" if v is None else str(v) for v in r) for r in rows]
    if not tables:
        raise UnreadableFile("spreadsheet contains no data")
    return ReadResult("\n".join(lines), "spreadsheet", len(tables), tables=tables)


def read_spreadsheet(path: str, ext: str) -> ReadResult:
    try:
        if ext == ".csv":
            try:
                df = pd.read_csv(path, sep=None, engine="python", dtype=object)
            except UnicodeDecodeError:
                df = pd.read_csv(path, sep=None, engine="python", dtype=object, encoding="latin-1")
            return _frames_to_result({"csv": df})
        engine = "openpyxl" if ext == ".xlsx" else "xlrd"
        return _frames_to_result(pd.read_excel(path, sheet_name=None, engine=engine, dtype=object))
    except UnreadableFile:
        raise
    except Exception as e:
        raise UnreadableFile(f"corrupted or unreadable spreadsheet: {e}") from e


def read_file(path: str) -> ReadResult:
    ext = os.path.splitext(path)[1].lower()
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        raise UnreadableFile("file is missing or empty")
    if ext == ".pdf":
        return read_pdf(path)
    if ext in (".jpg", ".jpeg", ".png", ".tif", ".tiff"):
        return read_image(path)
    if ext in (".xlsx", ".xls", ".csv"):
        return read_spreadsheet(path, ext)
    raise UnreadableFile(f"unsupported file type {ext}")
