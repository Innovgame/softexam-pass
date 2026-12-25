"""Chapter note PDF parser: extracts mindmaps (WebP) and topic importance hints."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from softexam_etl.parsers.pdf_blocks import extract_pdf_elements, save_image_as_webp
from softexam_etl.schemas import ImportanceLevel


@dataclass
class ChapterNoteMetadata:
    """Extracted mindmap paths and topic importance labels from a chapter note PDF."""

    mindmap_urls: list[str] = field(default_factory=list)
    low_priority_keywords: set[str] = field(default_factory=set)

    def infer_importance(self, topic_name: str) -> ImportanceLevel:
        """Infer `必背` vs `了解` for a micro-topic."""
        lowered = topic_name.lower()
        if "杂题" in topic_name or "了解" in topic_name:
            return "了解"
        for kw in self.low_priority_keywords:
            if kw and (kw in lowered or lowered in kw):
                return "了解"
        return "必背"


def parse_chapter_notes(
    note_pdf: Path | None,
    *,
    chapter_id: int,
    assets_root: Path,
) -> ChapterNoteMetadata:
    """Extract chapter mindmap image(s) and `了解` markers from the chapter note PDF."""
    meta = ChapterNoteMetadata()
    if note_pdf is None or not note_pdf.is_file():
        return meta

    elements = extract_pdf_elements(note_pdf, heading_min_size=14.8, include_images=True)
    seen_first_h2 = False
    seen_hashes: set[str] = set()
    mindmap_idx = 0
    ch_assets_dir = assets_root / f"ch{chapter_id:02d}"

    for el in elements:
        if el.kind == "heading":
            if el.font_size >= 20.0:
                seen_first_h2 = True
            if "了解" in el.text:
                cleaned = re.sub(r"[（(][^）)]*了解[^）)]*[）)]", "", el.text).strip().lower()
                if cleaned:
                    meta.low_priority_keywords.add(cleaned)
        elif el.kind == "image" and not seen_first_h2 and el.page <= 3:
            # Large overview mindmap images appear before the first H2 topic section
            if el.width >= 400 and el.height >= 300 and el.content_hash not in seen_hashes:
                seen_hashes.add(el.content_hash)
                mindmap_idx += 1
                filename = f"mindmap_{mindmap_idx:02d}_{el.content_hash[:10]}.webp"
                out_path = ch_assets_dir / filename
                save_image_as_webp(el.image_bytes, out_path, quality=86, mask_corner_watermark=True)
                meta.mindmap_urls.append(f"assets/ch{chapter_id:02d}/{filename}")

    return meta
