import base64
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class ParsedContent:
    content_type: str  # "text" or "images"
    text: Optional[str] = None
    # list of {"data": base64_str, "media_type": str} — one entry per page/image
    images: Optional[list] = None


def parse_file(file_path: Path) -> ParsedContent:
    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        return _parse_pdf(file_path)
    elif suffix in (".xlsx", ".xls"):
        return _parse_excel(file_path)
    elif suffix == ".csv":
        return _parse_csv(file_path)
    elif suffix in (".png", ".jpg", ".jpeg", ".tiff", ".tif", ".webp"):
        return _parse_image(file_path)
    else:
        raise ValueError(f"Unsupported file type: {suffix}")


def _parse_pdf(file_path: Path) -> ParsedContent:
    import pdfplumber

    parts = []
    with pdfplumber.open(file_path) as pdf:
        for i, page in enumerate(pdf.pages, 1):
            # Extract tables first — rent rolls are often tabular
            tables = page.extract_tables()
            for table in tables:
                if not table:
                    continue
                rows = []
                for row in table:
                    if row:
                        rows.append(",".join(str(cell) if cell is not None else "" for cell in row))
                if rows:
                    parts.append(f"[Table — page {i}]\n" + "\n".join(rows))

            text = page.extract_text()
            if text and text.strip():
                parts.append(f"[Page {i}]\n{text.strip()}")

    if not parts:
        # Scanned PDF — render each page as an image and use Claude vision
        return _render_pdf_as_images(file_path)

    return ParsedContent(content_type="text", text="\n\n".join(parts))


def _render_pdf_as_images(file_path: Path) -> ParsedContent:
    import io
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(str(file_path))
    images = []
    for page in pdf:
        bitmap = page.render(scale=2)  # 2× scale for legibility
        pil_img = bitmap.to_pil()
        buf = io.BytesIO()
        pil_img.save(buf, format="PNG")
        data = base64.standard_b64encode(buf.getvalue()).decode("utf-8")
        images.append({"data": data, "media_type": "image/png"})

    if not images:
        raise ValueError(f"Could not render any pages from PDF: {file_path.name}")

    return ParsedContent(content_type="images", images=images)


def _parse_excel(file_path: Path) -> ParsedContent:
    import pandas as pd

    xl = pd.ExcelFile(file_path)
    parts = []
    for sheet in xl.sheet_names:
        df = pd.read_excel(file_path, sheet_name=sheet, dtype=str)
        df = df.dropna(how="all")
        if df.empty:
            continue
        parts.append(f"[Sheet: {sheet}]\n{df.to_csv(index=False)}")

    if not parts:
        raise ValueError("No data found in Excel file.")

    return ParsedContent(content_type="text", text="\n\n".join(parts))


def _parse_csv(file_path: Path) -> ParsedContent:
    import pandas as pd

    df = pd.read_csv(file_path, dtype=str)
    df = df.dropna(how="all")
    if df.empty:
        raise ValueError("CSV file is empty.")

    return ParsedContent(content_type="text", text=df.to_csv(index=False))


def _parse_image(file_path: Path) -> ParsedContent:
    from PIL import Image
    import io

    suffix = file_path.suffix.lower()

    # Convert TIFF and other non-web formats to PNG for Claude vision
    if suffix in (".tiff", ".tif"):
        img = Image.open(file_path).convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        raw = buf.getvalue()
        media_type = "image/png"
    else:
        raw = file_path.read_bytes()
        media_type = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".webp": "image/webp",
        }.get(suffix, "image/jpeg")

    image_data = base64.standard_b64encode(raw).decode("utf-8")
    return ParsedContent(content_type="images", images=[{"data": image_data, "media_type": media_type}])
