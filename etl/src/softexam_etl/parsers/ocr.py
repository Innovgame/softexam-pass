"""Offline macOS Vision OCR backend with disk caching + optional VLM refinement hook."""

from __future__ import annotations

import hashlib
import io
import json
import platform
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from PIL import Image


@dataclass(frozen=True)
class OCRLine:
    """Single OCR line with normalized top-left bounding box [x, y, w, h]."""

    text: str
    bbox: tuple[float, float, float, float]
    confidence: float = 1.0


@dataclass(frozen=True)
class OCRResult:
    """Structured OCR result for one image."""

    lines: list[OCRLine] = field(default_factory=list)

    @property
    def full_text(self) -> str:
        return "\n".join(line.text for line in self.lines if line.text.strip())

    def to_dict(self) -> dict[str, object]:
        return {
            "lines": [
                {
                    "text": ln.text,
                    "bbox": list(ln.bbox),
                    "confidence": ln.confidence,
                }
                for ln in self.lines
            ]
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> OCRResult:
        raw_lines = data.get("lines", [])
        lines: list[OCRLine] = []
        if isinstance(raw_lines, list):
            for item in raw_lines:
                if not isinstance(item, dict):
                    continue
                bbox_raw = item.get("bbox", [0.0, 0.0, 0.0, 0.0])
                bbox = (
                    float(bbox_raw[0]),
                    float(bbox_raw[1]),
                    float(bbox_raw[2]),
                    float(bbox_raw[3]),
                )
                lines.append(
                    OCRLine(
                        text=str(item.get("text", "")),
                        bbox=bbox,
                        confidence=float(item.get("confidence", 1.0)),
                    )
                )
        return cls(lines=lines)


class OCRBackend(Protocol):
    """Protocol for pluggable OCR engines (macOS Vision, mock in tests, etc.)."""

    def recognize_batch(self, items: dict[str, bytes]) -> dict[str, OCRResult]:
        """Recognize text for a mapping of `{image_hash: image_bytes}`."""
        ...


_VISION_SWIFT_SOURCE = r"""
import Foundation
import Vision
import AppKit

struct InputItem: Decodable {
    let key: String
    let path: String
}

struct LineOut: Encodable {
    let text: String
    let bbox: [Double]
    let confidence: Float
}

struct ResultOut: Encodable {
    let key: String
    let lines: [LineOut]
    let error: String?
}

guard CommandLine.arguments.count >= 2 else {
    fputs("Usage: vision_ocr_bin <manifest.json>\n", stderr)
    exit(2)
}

let manifestURL = URL(fileURLWithPath: CommandLine.arguments[1])
let rawData = try Data(contentsOf: manifestURL)
let inputs = try JSONDecoder().decode([InputItem].self, from: rawData)

var outputs = Array<ResultOut?>(repeating: nil, count: inputs.count)
let lock = NSLock()
let semaphore = DispatchSemaphore(value: 4)

DispatchQueue.concurrentPerform(iterations: inputs.count) { idx in
    semaphore.wait()
    defer { semaphore.signal() }
    let item = inputs[idx]
    let url = URL(fileURLWithPath: item.path)
    guard let img = NSImage(contentsOf: url),
          let cgImage = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
        lock.lock()
        outputs[idx] = ResultOut(key: item.key, lines: [], error: "failed_to_load")
        lock.unlock()
        return
    }
    let req = VNRecognizeTextRequest()
    if #available(macOS 13.0, *) {
        req.revision = VNRecognizeTextRequestRevision3
    }
    req.recognitionLevel = .accurate
    req.usesLanguageCorrection = true
    req.recognitionLanguages = ["zh-Hans", "en-US"]

    let handler = VNImageRequestHandler(cgImage: cgImage, options: [:])
    do {
        try handler.perform([req])
        var lines: [LineOut] = []
        for obs in (req.results ?? []) {
            if let top = obs.topCandidates(1).first {
                let b = obs.boundingBox
                lines.append(LineOut(
                    text: top.string,
                    bbox: [
                        Double(b.origin.x),
                        Double(1.0 - b.origin.y - b.size.height),
                        Double(b.size.width),
                        Double(b.size.height)
                    ],
                    confidence: top.confidence
                ))
            }
        }
        lock.lock()
        outputs[idx] = ResultOut(key: item.key, lines: lines, error: nil)
        lock.unlock()
    } catch {
        lock.lock()
        outputs[idx] = ResultOut(key: item.key, lines: [], error: error.localizedDescription)
        lock.unlock()
    }
}

let finalOutputs = outputs.compactMap { $0 }
let encoded = try JSONEncoder().encode(finalOutputs)
FileHandle.standardOutput.write(encoded)
"""


class MacOSVisionOCR:
    """Offline bilingual (zh-Hans + en-US) OCR using macOS native Vision framework.

    Compiles a tiny cached Swift helper on demand, upscales low-res screenshots 2x
    with Pillow Lanczos to improve CJK/Latin recognition, and caches results by
    image SHA-256 on disk.
    """

    def __init__(
        self,
        cache_dir: Path,
        *,
        use_cache: bool = True,
        upscale_min_width: int = 1200,
    ) -> None:
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.cache_file = self.cache_dir / "ocr_cache.json"
        self.use_cache = use_cache
        self.upscale_min_width = upscale_min_width
        self._cache: dict[str, dict[str, object]] = {}
        if self.use_cache and self.cache_file.is_file():
            try:
                self._cache = json.loads(self.cache_file.read_text(encoding="utf-8"))
            except Exception:
                self._cache = {}

    def _ensure_binary(self) -> Path:
        if platform.system() != "Darwin":
            raise RuntimeError("MacOSVisionOCR requires macOS (Darwin).")
        if shutil.which("swiftc") is None:
            raise RuntimeError("swiftc not found; install Xcode Command Line Tools.")

        src_hash = hashlib.sha256(_VISION_SWIFT_SOURCE.encode("utf-8")).hexdigest()[:12]
        bin_path = self.cache_dir / f"vision_ocr_{src_hash}"
        if bin_path.is_file():
            return bin_path

        src_path = self.cache_dir / f"vision_ocr_{src_hash}.swift"
        src_path.write_text(_VISION_SWIFT_SOURCE, encoding="utf-8")
        subprocess.run(
            ["swiftc", "-O", str(src_path), "-o", str(bin_path)],
            check=True,
            capture_output=True,
            text=True,
        )
        src_path.unlink(missing_ok=True)
        return bin_path

    def _prepare_ocr_png(self, img_bytes: bytes, dest: Path) -> None:
        with Image.open(io.BytesIO(img_bytes)) as img:
            if img.mode != "RGB":
                if img.mode == "RGBA":
                    bg = Image.new("RGB", img.size, (255, 255, 255))
                    bg.paste(img, mask=img.split()[3])
                    img = bg
                else:
                    img = img.convert("RGB")
            if img.width < self.upscale_min_width:
                scale = 2.0 if img.width < 950 else 1.5
                img = img.resize(
                    (int(img.width * scale), int(img.height * scale)),
                    Image.Resampling.LANCZOS,
                )
            img.save(dest, format="PNG")

    def _save_cache(self) -> None:
        if not self.use_cache:
            return
        tmp = self.cache_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._cache, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.cache_file)

    def recognize_batch(self, items: dict[str, bytes]) -> dict[str, OCRResult]:
        """Recognize text for a batch of `{key: image_bytes}` using cache + Vision."""
        results: dict[str, OCRResult] = {}
        pending: dict[str, bytes] = {}

        for key, data in items.items():
            if self.use_cache and key in self._cache:
                results[key] = OCRResult.from_dict(self._cache[key])
            else:
                pending[key] = data

        if not pending:
            return results

        bin_path = self._ensure_binary()
        pending_keys = list(pending.keys())
        # Chunk into batches of 40 images to bound memory & show progress cleanly
        batch_size = 40
        for start in range(0, len(pending_keys), batch_size):
            chunk_keys = pending_keys[start : start + batch_size]
            with tempfile.TemporaryDirectory(prefix="softexam_ocr_") as tmpdir:
                tmp_path = Path(tmpdir)
                manifest = []
                for idx, key in enumerate(chunk_keys):
                    png_path = tmp_path / f"img_{idx:03d}.png"
                    self._prepare_ocr_png(pending[key], png_path)
                    manifest.append({"key": key, "path": str(png_path)})
                manifest_path = tmp_path / "manifest.json"
                manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

                proc = subprocess.run(
                    [str(bin_path), str(manifest_path)],
                    check=True,
                    capture_output=True,
                    text=True,
                )
                decoded = json.loads(proc.stdout)
                for row in decoded:
                    key = row["key"]
                    ocr_res = OCRResult.from_dict({"lines": row.get("lines", [])})
                    results[key] = ocr_res
                    self._cache[key] = ocr_res.to_dict()

            self._save_cache()

        return results


class VLMRefinerHook:
    """Optional VLM/LLM refinement hook for difficult formula or handwritten analysis pages.

    Disabled by default when `api_key` is empty so the pipeline runs 100% offline with
    zero external API cost. Future Step 4 tooling can pass credentials to refine draft items.
    """

    def __init__(
        self,
        *,
        api_base: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
    ) -> None:
        self.api_base = api_base
        self.api_key = api_key
        self.model = model

    @property
    def enabled(self) -> bool:
        return bool(self.api_base and self.api_key and self.model)

    def refine_formula_question(
        self, stem: str, image_paths: list[Path], ocr_hint: str
    ) -> dict[str, object] | None:
        """Return refined structured fields when VLM is configured, else None."""
        if not self.enabled:
            return None
        # Hook reserved for OpenAI-compatible Vision API integration in Step 4 proofing.
        return None
