"""Build citations only from actual retrieved node metadata."""
import json
import re
from pathlib import Path
from chat_service.schemas.chat import SourceNode

CITATION = re.compile(r"\[(\d+)\]")
INSUFFICIENT = "I couldn't find enough evidence in the indexed documents to answer that question."


def _available(settings, relative):
    if not relative:
        return False
    try:
        root = (settings.data_dir / "screenshots").resolve()
        path = (root / relative).resolve()
        return path.is_relative_to(root) and path.is_file()
    except (OSError, ValueError, TypeError):
        return False


def build_sources(hits, settings):
    """Merge chunks from the same page or sheet batch without losing evidence."""
    sources = {}
    seen_chunks = set()
    for hit in hits:
        meta = hit.get("metadata", {})
        kind = meta.get("source_type")
        name = meta.get("file_name")
        file_id = meta.get("file_id") or meta.get("source_path") or name
        text = hit.get("text", "")
        if not name or not file_id or not isinstance(text, str) or not text.strip():
            continue
        if kind == "visual":
            page = meta.get("page_number")
            if not isinstance(page, int) or page < 1:
                continue
            key = (file_id, kind, page)
            file_type = meta.get("file_type") or Path(name).suffix.lstrip(".").lower()
            detail = {
                "page_number": page,
                "slide_number": page if file_type == "pptx" else None,
                "screenshot_url": meta.get("screenshot_url"),
                "screenshot_available": _available(settings, meta.get("screenshot_path")),
            }
        elif kind == "excel":
            sheet = meta.get("sheet_name")
            rows = meta.get("row_data")
            if not sheet or not isinstance(rows, list):
                continue
            key = (file_id, kind, sheet, meta.get("row_start"), meta.get("row_end"))
            file_type = meta.get("file_type") or "xlsx"
            detail = {"sheet_name": sheet, "row_start": meta.get("row_start"),
                      "row_end": meta.get("row_end"), "row_data": rows,
                      "header_context": meta.get("header_context")}
        else:
            continue
        score = hit.get("score")
        # Duplicate retrievals and overlapping query routes must not repeat a chunk.
        identity = (key, hit.get("node_id") or text)
        if identity in seen_chunks:
            continue
        seen_chunks.add(identity)
        if key in sources:
            current = sources[key]
            current.text += "\n\n" + text
            if score is not None and (current.score is None or score > current.score):
                current.score = score
        else:
            sources[key] = SourceNode(citation_id=len(sources) + 1, file_name=name,
                                      file_type=file_type, source_type=kind,
                                      text=text, score=score, **detail)
    return list(sources.values())


def _terms(question):
    return set(re.findall(r"[a-z0-9]+", question.lower())) - {
        "the", "is", "a", "of", "in", "to", "and", "what", "does", "for", "which", "with",
    }


def _compact_rows(rows, question, budget=12000):
    """Select whole rows for large batches and explicitly mark incomplete evidence."""
    serialized = [(row, json.dumps(row, ensure_ascii=False, default=str)) for row in rows]
    if sum(len(text) + 2 for _, text in serialized) <= budget:
        return rows, True
    terms = _terms(question)
    ranked = sorted(enumerate(serialized),
                    key=lambda item: (-len(terms & _terms(item[1][1])), item[0]))
    chosen = []
    for index, (row, text) in ranked:
        size = len(text) + 2
        if size <= budget:
            chosen.append((index, row))
            budget -= size
    return [row for _, row in sorted(chosen)], False


def evidence_payload(sources, question):
    evidence = []
    for source in sources:
        item = {
            "citation_id": source.citation_id, "file_name": source.file_name,
            "source_type": source.source_type, "text": source.text[:6000],
            "text_complete": len(source.text) <= 6000,
        }
        if source.source_type == "visual":
            item["page_number"] = source.page_number
        else:
            rows, complete = _compact_rows(source.row_data or [], question)
            header = source.header_context
            # Avoid sending an unbounded individual header cell.
            header_fits = len(json.dumps(header, ensure_ascii=False, default=str)) <= 3000
            item.update({"sheet_name": source.sheet_name, "row_start": source.row_start,
                         "row_end": source.row_end, "raw_rows": rows,
                         "raw_rows_complete": complete,
                         "header_context": header if header_fits else None,
                         "header_complete": header_fits})
        evidence.append(item)
    return evidence


def finalize_answer(draft, plan, sources):
    """Fail closed on missing or invented citation numbers; renumber cited sources."""
    if draft.status == "insufficient":
        return INSUFFICIENT, "insufficient", []
    answer = draft.answer.strip()
    ids = [int(match) for match in CITATION.findall(answer)]
    by_id = {source.citation_id: source for source in sources}
    if not answer or not ids or any(number not in by_id for number in ids):
        return INSUFFICIENT, "insufficient", []
    ordered = list(dict.fromkeys(ids))
    used_kinds = {by_id[number].source_type for number in ordered}
    if plan.route == "mixed" and draft.status == "answered" and used_kinds != {"visual", "excel"}:
        return INSUFFICIENT, "insufficient", []
    if plan.route in {"visual", "excel"} and plan.route not in used_kinds:
        return INSUFFICIENT, "insufficient", []
    mapping = {old: new for new, old in enumerate(ordered, 1)}
    answer = CITATION.sub(lambda match: f"[{mapping[int(match.group(1))]}]", answer)
    citations = [by_id[old].model_copy(update={"citation_id": mapping[old]}) for old in ordered]
    return answer, draft.status, citations
