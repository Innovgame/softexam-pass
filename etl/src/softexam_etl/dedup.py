"""Exact hash deduplication, near-duplicate similarity detection, and quality auditing."""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from softexam_etl.schemas import ChapterAuditReport, Question
from softexam_etl.uid import compute_stem_hash, normalize_option, normalize_stem


# Flags that automatically route a question to `status = "draft"` for split-screen proofing
BLOCKING_QUALITY_FLAGS: frozenset[str] = frozenset(
    {
        "missing_answer",
        "options_count_not_4",
        "empty_option_text",
        "unrecognized_formula_image",
        "missing_analysis",
        "suspected_duplicate",
    }
)


@dataclass
class DedupAuditResult:
    """Output of deduplication and quality auditing for a single chapter."""

    questions: list[Question]
    report: ChapterAuditReport
    exact_duplicates_merged: int = 0
    suspected_duplicates_flagged: int = 0
    duplicate_pairs: list[dict[str, str | float]] = field(default_factory=list)


def _options_fingerprint(q: Question) -> str:
    parts: list[str] = []
    for sub in q.sub_questions:
        if sub.option_images:
            parts.extend(sub.option_images)
        else:
            parts.extend(normalize_option(o) for o in sub.options)
    return "|".join(parts)


def _options_similarity(q1: Question, q2: Question) -> float:
    """Measure similarity of option sets between two questions (0.0..1.0)."""
    if len(q1.sub_questions) != len(q2.sub_questions):
        return 0.0
    scores: list[float] = []
    for s1, s2 in zip(q1.sub_questions, q2.sub_questions):
        if s1.option_images or s2.option_images:
            set1 = set(s1.option_images)
            set2 = set(s2.option_images)
            if not set1 or not set2:
                scores.append(0.0)
            else:
                scores.append(len(set1 & set2) / max(len(set1 | set2), 1))
            continue
        t1 = "|".join(sorted(normalize_option(o) for o in s1.options))
        t2 = "|".join(sorted(normalize_option(o) for o in s2.options))
        if not t1 and not t2:
            scores.append(1.0)
        else:
            scores.append(SequenceMatcher(None, t1, t2).ratio())
    return sum(scores) / max(len(scores), 1)


def _char_ngram_cosine(a: str, b: str, n: int = 3) -> float:
    """Fast character n-gram cosine similarity (offline approximation before pgvector)."""
    if len(a) < n or len(b) < n:
        return SequenceMatcher(None, a, b).ratio()
    ca = Counter(a[i : i + n] for i in range(len(a) - n + 1))
    cb = Counter(b[i : i + n] for i in range(len(b) - n + 1))
    dot = sum(v * cb[k] for k, v in ca.items() if k in cb)
    if dot == 0:
        return 0.0
    na = math.sqrt(sum(v * v for v in ca.values()))
    nb = math.sqrt(sum(v * v for v in cb.values()))
    return dot / (na * nb)


def _question_richness_score(q: Question) -> tuple[int, int, int]:
    """Score a question by completeness to choose the richer record when merging duplicates."""
    answered = sum(1 for s in q.sub_questions if s.answer in ("A", "B", "C", "D"))
    analysis_len = sum(len(s.analysis.strip()) for s in q.sub_questions)
    valid_opts = sum(1 for s in q.sub_questions if len(s.options) == 4)
    return (answered, valid_opts, analysis_len)


def _merge_duplicate(canonical: Question, duplicate: Question) -> Question:
    """Merge an exact duplicate into canonical, keeping richer answers/analysis & recording session."""
    merged_sessions = list(canonical.merged_sessions)
    if duplicate.exam_session and duplicate.exam_session != canonical.exam_session:
        if duplicate.exam_session not in merged_sessions:
            merged_sessions.append(duplicate.exam_session)

    # Prefer the richer sub-question analysis/answer if canonical is missing any
    new_subs = []
    for idx, c_sub in enumerate(canonical.sub_questions):
        if idx < len(duplicate.sub_questions):
            d_sub = duplicate.sub_questions[idx]
            ans = c_sub.answer or d_sub.answer
            analysis = (
                d_sub.analysis
                if len(d_sub.analysis.strip()) > len(c_sub.analysis.strip())
                else c_sub.analysis
            )
            new_subs.append(c_sub.model_copy(update={"answer": ans, "analysis": analysis}))
        else:
            new_subs.append(c_sub)

    return canonical.model_copy(
        update={
            "sub_questions": new_subs,
            "merged_sessions": merged_sessions,
            "source_pages": sorted(set(canonical.source_pages) | set(duplicate.source_pages)),
            "analysis_image_urls": list(
                dict.fromkeys(canonical.analysis_image_urls + duplicate.analysis_image_urls)
            ),
        }
    )


def audit_question(q: Question, extra_flags: list[str] | None = None) -> Question:
    """Run integrity checks on a question and set `quality_flags` + `status`."""
    flags: list[str] = list(dict.fromkeys((q.quality_flags or []) + (extra_flags or [])))

    for sub in q.sub_questions:
        if sub.answer not in ("A", "B", "C", "D"):
            if "missing_answer" not in flags:
                flags.append("missing_answer")
        if len(sub.options) != 4:
            if "options_count_not_4" not in flags:
                flags.append("options_count_not_4")
        elif any(not opt.strip() for opt in sub.options):
            if "empty_option_text" not in flags:
                flags.append("empty_option_text")
        if sub.option_images and len(sub.option_images) != 4:
            # Combined formula options trapped in 1..3 screenshots -> needs split-screen proofing
            if "unrecognized_formula_image" not in flags:
                flags.append("unrecognized_formula_image")
        if not sub.analysis.strip():
            if "missing_analysis" not in flags:
                flags.append("missing_analysis")

    if not q.exam_session:
        if "missing_exam_session" not in flags:
            flags.append("missing_exam_session")

    is_draft = any(f in BLOCKING_QUALITY_FLAGS for f in flags)
    return q.model_copy(
        update={
            "quality_flags": flags,
            "status": "draft" if is_draft else "published",
        }
    )


def deduplicate_and_audit(
    questions: list[Question],
    *,
    chapter_id: int,
    chapter_name: str,
    topic_count: int,
    mindmap_count: int = 0,
    near_dup_threshold: float = 0.90,
) -> DedupAuditResult:
    """Deduplicate exact `stem_hash` collisions, flag near-duplicates, and audit quality."""
    total_raw = len(questions)
    exact_merged = 0
    duplicate_pairs: list[dict[str, str | float]] = []

    # Step 1: Exact stem_hash deduplication (with safe disambiguation for same-stem distinct questions)
    kept: list[Question] = []
    by_raw_hash: dict[str, list[int]] = {}  # raw_stem_hash -> indices in `kept`
    used_final_hashes: set[str] = set()

    for q in questions:
        raw_hash = compute_stem_hash(q.shared_stem)
        merged_into_existing = False

        if raw_hash in by_raw_hash:
            for existing_idx in by_raw_hash[raw_hash]:
                existing = kept[existing_idx]
                opt_sim = _options_similarity(existing, q)
                if opt_sim >= 0.80:
                    # True exact duplicate (e.g. same question repeated in another exam session)
                    if _question_richness_score(q) > _question_richness_score(existing):
                        # Keep existing UID for stability, absorb richer analysis from q
                        kept[existing_idx] = _merge_duplicate(existing, q)
                    else:
                        kept[existing_idx] = _merge_duplicate(existing, q)
                    exact_merged += 1
                    duplicate_pairs.append(
                        {
                            "type": "exact_merged",
                            "canonical_uid": existing.uid,
                            "duplicate_uid": q.uid,
                            "similarity": round(opt_sim, 3),
                        }
                    )
                    merged_into_existing = True
                    break

        if merged_into_existing:
            continue

        # Ensure stem_hash uniqueness even when two distinct questions share an identical short stem
        final_hash = raw_hash
        if final_hash in used_final_hashes:
            fp = _options_fingerprint(q) or f"{q.exam_session or ''}:{q.exam_no or ''}:{len(kept)}"
            final_hash = compute_stem_hash(q.shared_stem, disambiguator=fp)
            if final_hash in used_final_hashes:
                final_hash = compute_stem_hash(q.shared_stem, disambiguator=f"{fp}:{q.uid}")
            q = q.model_copy(update={"stem_hash": final_hash})

        used_final_hashes.add(final_hash)
        by_raw_hash.setdefault(raw_hash, []).append(len(kept))
        kept.append(q)

    # Step 2: Near-duplicate similarity detection on normalized stems
    norm_stems = [normalize_stem(q.shared_stem) for q in kept]
    suspected_flags: dict[int, list[str]] = {}
    suspected_count = 0

    for i in range(len(kept)):
        si = norm_stems[i]
        if len(si) < 18:
            continue
        for j in range(i + 1, len(kept)):
            if j in suspected_flags:
                continue
            sj = norm_stems[j]
            if len(sj) < 18:
                continue
            # Quick length-ratio filter before computing n-gram cosine
            len_ratio = min(len(si), len(sj)) / max(len(si), len(sj))
            if len_ratio < 0.78:
                continue
            cos = _char_ngram_cosine(si, sj, n=3)
            if cos < near_dup_threshold - 0.05:
                continue
            seq_sim = SequenceMatcher(None, si, sj).ratio()
            blended = 0.5 * cos + 0.5 * seq_sim
            opt_sim = _options_similarity(kept[i], kept[j])
            # Flag as suspected duplicate only when BOTH stems are near-identical AND options overlap
            if (blended >= near_dup_threshold and opt_sim >= 0.55) or (
                blended >= 0.94 and opt_sim >= 0.35
            ):
                suspected_flags.setdefault(j, []).append("suspected_duplicate")
                suspected_count += 1
                duplicate_pairs.append(
                    {
                        "type": "suspected_duplicate",
                        "canonical_uid": kept[i].uid,
                        "duplicate_uid": kept[j].uid,
                        "similarity": round(blended, 3),
                    }
                )

    # Step 3: Quality auditing & statistics
    audited: list[Question] = []
    flag_counts: dict[str, int] = {}
    diagram_assets: set[str] = set()

    for idx, q in enumerate(kept):
        aq = audit_question(q, extra_flags=suspected_flags.get(idx))
        audited.append(aq)
        for f in aq.quality_flags:
            flag_counts[f] = flag_counts.get(f, 0) + 1
        for d in aq.diagram_urls:
            diagram_assets.add(d)
        for sub in aq.sub_questions:
            for oi in sub.option_images:
                diagram_assets.add(oi)

    published_count = sum(1 for q in audited if q.status == "published")
    draft_count = sum(1 for q in audited if q.status == "draft")

    report = ChapterAuditReport(
        chapter_id=chapter_id,
        name=chapter_name,
        total_raw_questions=total_raw,
        total_questions=len(audited),
        topic_count=topic_count,
        multi_blank_count=sum(1 for q in audited if q.is_multi_blank),
        grid2x2_count=sum(1 for q in audited if q.grid2x2),
        published_count=published_count,
        draft_count=draft_count,
        exact_duplicates_merged=exact_merged,
        suspected_duplicates_flagged=suspected_count,
        diagram_assets_count=len(diagram_assets),
        mindmap_assets_count=mindmap_count,
        quality_flag_breakdown=dict(sorted(flag_counts.items())),
        duplicate_pairs=duplicate_pairs,
    )

    return DedupAuditResult(
        questions=audited,
        report=report,
        exact_duplicates_merged=exact_merged,
        suspected_duplicates_flagged=suspected_count,
        duplicate_pairs=duplicate_pairs,
    )
