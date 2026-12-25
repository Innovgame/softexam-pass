"""Low-level PyMuPDF layout extractor with Yuque watermark/header/footer filtering."""

from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import pymupdf
from PIL import Image


# Yuque export metadata noise lines (word count, URLs, trailing png query links)
_WORD_COUNT_RE = re.compile(r"^\d+\s*字$")
_YUQUE_URL_RE = re.compile(r"https?://www\.yuque\.com/\S+")
_PNG_QUERY_NOISE_RE = re.compile(r"^[0-9a-f]{8,}\.png&title=", re.IGNORECASE)
_PAGE_RATIO_RE = re.compile(r"^\d+\s*/\s*\d+$")


@dataclass(frozen=True)
class PageElement:
    """Single reading-order layout element extracted from a PDF page."""

    kind: Literal["heading", "text", "image"]
    page: int  # 1-based page number
    bbox: tuple[float, float, float, float]  # (x0, y0, x1, y1)
    text: str = ""
    font_size: float = 0.0
    width: int = 0
    height: int = 0
    xref: int = 0
    content_hash: str = ""
    image_bytes: bytes = b""
    ext: str = ""


def is_yuque_watermark_image(
    bbox: tuple[float, float, float, float], width: int, height: int
) -> bool:
    """Detect the full-page Yuque watermark overlay image."""
    bbox_w = bbox[2] - bbox[0]
    bbox_h = bbox[3] - bbox[1]
    if width >= 2000 and bbox_w > 540:
        return True
    if bbox[0] < 20 and bbox[2] > 565 and bbox_h > 300 and width >= 1800:
        return True
    return False


def _is_header_or_footer(bbox: tuple[float, float, float, float], text: str, font_size: float) -> bool:
    """Detect Yuque exported PDF headers, footers, page counters, and noise lines."""
    y0 = bbox[1]
    if y0 < 27.5 or y0 > 812.0:
        return True
    stripped = text.strip()
    if not stripped:
        return True
    if font_size <= 9.5 and (_WORD_COUNT_RE.match(stripped) or _PAGE_RATIO_RE.match(stripped)):
        return True
    if _YUQUE_URL_RE.search(stripped) or _PNG_QUERY_NOISE_RE.match(stripped):
        return True
    return False


def is_yellow_highlight_fill(fill: object) -> bool:
    """Detect Yuque's yellow answer highlight fill color (approx RGB 0.984, 0.871, 0.157)."""
    if not isinstance(fill, (tuple, list)) or len(fill) < 3:
        return False
    r, g, b = float(fill[0]), float(fill[1]), float(fill[2])
    return r >= 0.88 and g >= 0.72 and b <= 0.42


def extract_page_highlight_rects(page: pymupdf.Page) -> list[tuple[float, float, float, float]]:
    """Return bounding boxes `(x0, y0, x1, y1)` of yellow highlight rectangles on a page."""
    rects: list[tuple[float, float, float, float]] = []
    for d in page.get_drawings():
        if not is_yellow_highlight_fill(d.get("fill")):
            continue
        r = d.get("rect")
        if r is None:
            continue
        w = float(r.x1 - r.x0)
        h = float(r.y1 - r.y0)
        if w >= 8.0 and 6.0 <= h <= 120.0:
            rects.append((float(r.x0), float(r.y0), float(r.x1), float(r.y1)))
    return rects


def extract_pdf_elements(
    pdf_path: Path,
    *,
    heading_min_size: float = 17.5,
    include_images: bool = True,
) -> list[PageElement]:
    """Extract clean reading-order headings, text lines, and content images from a PDF."""
    doc = pymupdf.open(pdf_path)
    elements: list[PageElement] = []

    try:
        for page_idx, page in enumerate(doc):
            page_no = page_idx + 1
            page_items: list[PageElement] = []
            text_dict = page.get_text("dict")

            for block in text_dict.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    spans = line.get("spans", [])
                    line_text = "".join(s.get("text", "") for s in spans)
                    stripped = line_text.strip()
                    if not stripped:
                        continue
                    sizes = [round(float(s.get("size", 0.0)), 1) for s in spans if s.get("text", "").strip()]
                    max_size = max(sizes) if sizes else 0.0
                    lbbox = tuple(float(v) for v in line.get("bbox", block["bbox"]))
                    if _is_header_or_footer(lbbox, stripped, max_size):
                        continue
                    # Skip document main title at top of page 1 (size ~20.0, y0 < 80)
                    if page_no == 1 and lbbox[1] < 82.0 and max_size >= 19.0:
                        continue

                    kind: Literal["heading", "text"] = (
                        "heading" if max_size >= heading_min_size else "text"
                    )
                    page_items.append(
                        PageElement(
                            kind=kind,
                            page=page_no,
                            bbox=lbbox,
                            text=line_text.rstrip(),
                            font_size=max_size,
                        )
                    )

            if include_images:
                for info in page.get_image_info(xrefs=True):
                    bbox = tuple(float(v) for v in info["bbox"])
                    w = int(info.get("width", 0))
                    h = int(info.get("height", 0))
                    if w < 12 or h < 12:
                        continue
                    if is_yuque_watermark_image(bbox, w, h):
                        continue
                    xref = int(info.get("xref", 0))
                    if xref <= 0:
                        continue
                    extracted = doc.extract_image(xref)
                    img_bytes = extracted.get("image", b"")
                    if not img_bytes:
                        continue
                    chash = hashlib.sha256(img_bytes).hexdigest()
                    page_items.append(
                        PageElement(
                            kind="image",
                            page=page_no,
                            bbox=bbox,
                            width=w,
                            height=h,
                            xref=xref,
                            content_hash=chash,
                            image_bytes=img_bytes,
                            ext=str(extracted.get("ext", "png")),
                        )
                    )

            # Sort within page by top y0 (with slight rounding to group same-row items) then x0
            page_items.sort(key=lambda el: (round(el.bbox[1] / 4.0) * 4.0, el.bbox[0]))
            elements.extend(page_items)
    finally:
        doc.close()

    return elements


def save_image_as_webp(
    image_bytes: bytes,
    output_path: Path,
    *,
    quality: int = 84,
    max_width: int = 1600,
    mask_corner_watermark: bool = False,
) -> Path:
    """Convert raw extracted image bytes into a lightweight WebP file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.exists():
        return output_path

    with Image.open(io.BytesIO(image_bytes)) as img:
        if img.mode not in ("RGB", "RGBA"):
            img = img.convert("RGB")
        # Composite transparent images onto white background for clean dark/light rendering
        if img.mode == "RGBA":
            bg = Image.new("RGB", img.size, (255, 255, 255))
            bg.paste(img, mask=img.split()[3])
            img = bg

        # Optional gentle cleanup of tiny bottom-right '@酥肉' corner tag on white-bg figures
        if mask_corner_watermark and img.width >= 500 and img.height >= 160:
            corner_w = min(92, int(img.width * 0.13))
            corner_h = min(30, int(img.height * 0.12))
            box = (img.width - corner_w, img.height - corner_h, img.width, img.height)
            # Only mask if the surrounding corner pixels are predominantly white
            crop = img.crop(box).convert("L")
            pixels = list(crop.getdata())
            white_ratio = sum(1 for p in pixels if p >= 230) / max(len(pixels), 1)
            if white_ratio >= 0.65:
                white_patch = Image.new("RGB", (corner_w, corner_h), (255, 255, 255))
                img.paste(white_patch, box[:2])

        if img.width > max_width:
            ratio = max_width / float(img.width)
            img = img.resize((max_width, max(1, int(img.height * ratio))), Image.Resampling.LANCZOS)

        img.save(output_path, format="WEBP", quality=quality, method=4)

    return output_path
