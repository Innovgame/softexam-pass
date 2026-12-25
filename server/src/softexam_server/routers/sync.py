"""Delta-sync manifest (canary/production routing, <3KB) and local static pack delivery."""

from __future__ import annotations

import gzip
import hashlib
import json
import re
from typing import Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import FileResponse, Response
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from softexam_server.config import ServerSettings
from softexam_server.deps import get_app_settings, get_db, get_optional_user
from softexam_server.models import PublishRelease, User
from softexam_server.schemas import ManifestChapterDTO, ManifestVocabDTO, SyncManifestResponse

router = APIRouter(prefix="/api/v1/sync", tags=["sync"])

_SAFE_PACK_FILENAME_RE = re.compile(r"^[a-zA-Z0-9._-]+\.json\.gz$")


def _rewrite_bundle_url(entry: dict[str, Any], settings: ServerSettings) -> str:
    raw_url = str(entry.get("bundleUrl", ""))
    filename = str(entry.get("filename") or (raw_url.rsplit("/", 1)[-1] if "/" in raw_url else raw_url))
    if settings.pack_public_base_url and filename:
        return f"{settings.pack_public_base_url}/{filename}"
    return raw_url or f"/api/v1/sync/packs/{filename}"


def _build_manifest_response(
    payload: dict[str, Any],
    channel: Literal["production", "canary"],
    settings: ServerSettings,
) -> SyncManifestResponse:
    chapters: list[ManifestChapterDTO] = []
    for ch in payload.get("chapters", []):
        chapters.append(
            ManifestChapterDTO(
                chapterId=int(ch["chapterId"]),
                version=int(ch.get("version", 1)),
                questionCount=int(ch.get("questionCount", 0)),
                sha256=str(ch["sha256"]),
                bundleUrl=_rewrite_bundle_url(ch, settings),
            )
        )

    vocab_dto: ManifestVocabDTO | None = None
    v_raw = payload.get("vocab")
    if isinstance(v_raw, dict):
        vocab_dto = ManifestVocabDTO(
            version=int(v_raw.get("version", 1)),
            cardCount=int(v_raw.get("cardCount", 0)),
            sha256=str(v_raw["sha256"]),
            bundleUrl=_rewrite_bundle_url(v_raw, settings),
        )

    return SyncManifestResponse(
        globalVersion=str(payload.get("globalVersion", "2026.05.1")),
        minClientVersion=str(payload.get("minClientVersion", "1.0.0")),
        channel=channel,
        releaseNotes=str(payload.get("releaseNotes", "")),
        chapters=chapters,
        vocab=vocab_dto,
    )


@router.get("/manifest", response_model=SyncManifestResponse)
def get_sync_manifest(
    channel: Literal["production", "canary"] | None = Query(default=None),
    x_user_openid: str | None = Header(default=None, alias="X-User-OpenID"),
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
    settings: ServerSettings = Depends(get_app_settings),
) -> SyncManifestResponse:
    effective_openid = user.openid if user is not None else (x_user_openid or "").strip()
    is_canary_user = bool(effective_openid and effective_openid in settings.canary_openids)

    target_channel: Literal["production", "canary"]
    if channel == "canary":
        target_channel = "canary"
    elif channel == "production":
        target_channel = "production"
    else:
        target_channel = "canary" if is_canary_user else "production"

    release = db.scalar(
        select(PublishRelease)
        .where(PublishRelease.channel == target_channel, PublishRelease.is_active.is_(True))
        .order_by(desc(PublishRelease.created_at), desc(PublishRelease.id))
        .limit(1)
    )

    served_channel: Literal["production", "canary"] = target_channel
    if release is None and target_channel == "canary":
        # Fall back gracefully to production when no canary release is active
        release = db.scalar(
            select(PublishRelease)
            .where(PublishRelease.channel == "production", PublishRelease.is_active.is_(True))
            .order_by(desc(PublishRelease.created_at), desc(PublishRelease.id))
            .limit(1)
        )
        served_channel = "production"

    if release is not None:
        return _build_manifest_response(release.manifest_payload, served_channel, settings)

    # Fallback directly to Step 1 manifest.json on disk when DB has no release row yet
    manifest_file = settings.packs_dir / "manifest.json"
    if manifest_file.is_file():
        raw = json.loads(manifest_file.read_text(encoding="utf-8"))
        return _build_manifest_response(raw, "production", settings)

    return SyncManifestResponse(
        globalVersion="2026.05.0",
        minClientVersion="1.0.0",
        channel="production",
        releaseNotes="No packs published yet",
        chapters=[],
        vocab=None,
    )


@router.get("/packs/{filename}", response_model=None)
def download_static_pack(
    filename: str,
    decoded: bool = Query(
        default=False,
        description="When true, decompress .json.gz on the server for WeChat wx.request JSON compatibility",
    ),
    settings: ServerSettings = Depends(get_app_settings),
) -> Response:
    if not _SAFE_PACK_FILENAME_RE.match(filename):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid pack filename",
        )
    pack_path = (settings.packs_dir / filename).resolve()
    packs_root = settings.packs_dir.resolve()
    if packs_root not in pack_path.parents or not pack_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pack file not found")

    if decoded:
        gz_bytes = pack_path.read_bytes()
        gz_sha256 = hashlib.sha256(gz_bytes).hexdigest()
        raw_json_bytes = gzip.decompress(gz_bytes)
        json_sha256 = hashlib.sha256(raw_json_bytes).hexdigest()
        return Response(
            content=raw_json_bytes,
            media_type="application/json; charset=utf-8",
            headers={
                "X-Pack-Gzip-SHA256": gz_sha256,
                "X-Pack-JSON-SHA256": json_sha256,
                "Cache-Control": "public, max-age=300",
            },
        )

    return FileResponse(
        path=pack_path,
        media_type="application/gzip",
        filename=filename,
    )
