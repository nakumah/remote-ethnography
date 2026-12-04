from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from . import auth, database

router = APIRouter()
MAX_RESULTS = 100
PREVIEW_LENGTH = 240
SearchKind = Literal["participant", "message", "note", "tag", "translation", "draft", "final review", "send note"]


def _match_offset(text: str, folded_offset: int) -> int:
    """Translate a case-folded match offset to an index in the original text."""
    folded_position = 0
    for index, character in enumerate(text):
        folded_position += len(character.casefold())
        if folded_position > folded_offset:
            return index
    return len(text)


@router.get("/search")
def search(
    q: str = Query(min_length=1, max_length=200),
    participant_id: str | None = Query(default=None, max_length=128),
    consent_status: Literal["unknown", "obtained", "not_obtained", "withdrawn"] | None = None,
    tag: str | None = Query(default=None, max_length=120),
    date_from: date | None = None,
    date_to: date | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=MAX_RESULTS, ge=1, le=MAX_RESULTS),
    _user: dict[str, str] = Depends(auth.require_authenticated_user),
) -> dict[str, object]:
    """Find filtered, paginated matches across participant-owned text records.

    Only confirmed imports are included. Results are ordered by source table
    and record ID, and the extra-match check indicates whether another page
    exists without counting the entire result set. ``offset`` and ``limit``
    apply after filters and text matching; the maximum page size is 100.
    ``truncated`` is an alias for ``has_more``. Pages fetched in separate
    requests do not form a stable snapshot if records change.

    :returns: A mapping with ``results``, ``offset``, ``limit``, ``has_more``,
        and ``truncated``. Each result includes a bounded preview and its
        participant, record ID, and kind for :func:`search_detail`.
    :raises: HTTP 422 for a blank query or reversed date range; 404
        if a specified participant does not exist.
    """
    needle = q.strip().casefold()
    if not needle:
        raise HTTPException(status_code=422, detail="Enter a search term")
    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(status_code=422, detail="Start date must not be after end date")
    tag_key = tag.strip().casefold() if tag else None
    results: list[dict[str, object]] = []
    matched = 0
    with database.connection() as conn:
        conn.execute("BEGIN")
        if participant_id is not None and conn.execute(
            "SELECT 1 FROM participants WHERE id = ?", (participant_id,)
        ).fetchone() is None:
            raise HTTPException(status_code=404, detail="Participant not found")
        tagged_participants = None if not tag_key else {
            row["participant_id"] for row in conn.execute(
                "SELECT participant_id FROM participant_tags WHERE name_key = ?", (tag_key,)
            )
        }
        statements = (
            """SELECT p.id AS participant_id, p.pseudonym, p.id AS record_id,
                      'participant' AS kind, p.pseudonym AS content, p.created_at, p.consent_status
               FROM participants p WHERE p.pseudonym IS NOT NULL AND (? IS NULL OR p.id = ?)""",
            """SELECT p.id AS participant_id, p.pseudonym, m.id AS record_id,
                      'message' AS kind, m.original_text AS content, m.created_at, p.consent_status
               FROM messages m JOIN participants p ON p.id = m.participant_id
               WHERE (? IS NULL OR p.id = ?)""",
            """SELECT p.id AS participant_id, p.pseudonym, e.id AS record_id,
                      'message' AS kind, e.original_text AS content, i.created_at, p.consent_status
               FROM whatsapp_import_entries e
               JOIN whatsapp_imports i ON i.id = e.import_id
               JOIN participants p ON p.id = i.participant_id
               WHERE i.status = 'confirmed' AND (? IS NULL OR p.id = ?)""",
            """SELECT p.id AS participant_id, p.pseudonym, n.id AS record_id,
                      'note' AS kind, n.text AS content, n.created_at, p.consent_status
               FROM participant_notes n JOIN participants p ON p.id = n.participant_id
               WHERE (? IS NULL OR p.id = ?)""",
            """SELECT p.id AS participant_id, p.pseudonym, t.id AS record_id,
                      'tag' AS kind, t.name AS content, t.created_at, p.consent_status
               FROM participant_tags t JOIN participants p ON p.id = t.participant_id
               WHERE (? IS NULL OR p.id = ?)""",
            """SELECT p.id AS participant_id, p.pseudonym, v.id AS record_id,
                      a.kind AS kind, v.text AS content, v.created_at, p.consent_status
               FROM workflow_versions v JOIN workflow_artifacts a ON a.id = v.artifact_id
               JOIN participants p ON p.id = a.participant_id
               WHERE (? IS NULL OR p.id = ?)""",
            """SELECT p.id AS participant_id, p.pseudonym, r.id AS record_id,
                      'final review' AS kind, r.french_text AS content, r.created_at, p.consent_status
               FROM workflow_final_reviews r JOIN participants p ON p.id = r.participant_id
               WHERE (? IS NULL OR p.id = ?)""",
            """SELECT p.id AS participant_id, p.pseudonym, a.id AS record_id,
                      'send note' AS kind, a.note AS content, a.created_at, p.consent_status
               FROM workflow_final_actions a
               JOIN workflow_final_reviews r ON r.id = a.review_id
               JOIN participants p ON p.id = r.participant_id
               WHERE a.note IS NOT NULL AND (? IS NULL OR p.id = ?)""",
        )
        for statement in statements:
            for row in conn.execute(statement + " ORDER BY record_id", (participant_id, participant_id)):
                if consent_status and row["consent_status"] != consent_status:
                    continue
                if tagged_participants is not None and row["participant_id"] not in tagged_participants:
                    continue
                record_date = date.fromisoformat(row["created_at"][:10])
                if (date_from and record_date < date_from) or (date_to and record_date > date_to):
                    continue
                text = row["content"]
                folded = text.casefold()
                position = folded.find(needle)
                if position < 0:
                    continue
                if matched < offset:
                    matched += 1
                    continue
                if len(results) == limit:
                    return {"results": results, "truncated": True, "has_more": True,
                            "offset": offset, "limit": limit}
                if len(folded) != len(text):
                    position = _match_offset(text, position)
                start = max(0, position - PREVIEW_LENGTH // 3)
                preview = text[start:start + PREVIEW_LENGTH]
                if start:
                    preview = "…" + preview
                if start + PREVIEW_LENGTH < len(text):
                    preview += "…"
                results.append({
                    "participant_id": row["participant_id"],
                    "pseudonym": row["pseudonym"],
                    "record_id": row["record_id"],
                    "kind": row["kind"],
                    "preview": preview,
                    "created_at": row["created_at"],
                })
    return {"results": results, "truncated": False, "has_more": False,
            "offset": offset, "limit": limit}


@router.get("/search/detail")
def search_detail(
    participant_id: str = Query(min_length=1, max_length=128),
    record_id: str = Query(min_length=1, max_length=128),
    kind: SearchKind = Query(),
    _user: dict[str, str] = Depends(auth.require_authenticated_user),
) -> dict[str, str]:
    """Return a result's full text only when its kind and participant match.

    :returns: A mapping containing the full ``content`` string.
    :raises: HTTP 404 for a missing, mismatched, or unconfirmed record.
    """
    statements = {
        "participant": "SELECT pseudonym AS content FROM participants WHERE id = ? AND id = ? AND pseudonym IS NOT NULL",
        "message": """SELECT original_text AS content FROM messages WHERE participant_id = ? AND id = ?
                      UNION ALL
                      SELECT e.original_text AS content FROM whatsapp_import_entries e
                      JOIN whatsapp_imports i ON i.id = e.import_id
                      WHERE i.participant_id = ? AND e.id = ? AND i.status = 'confirmed'""",
        "note": "SELECT text AS content FROM participant_notes WHERE participant_id = ? AND id = ?",
        "tag": "SELECT name AS content FROM participant_tags WHERE participant_id = ? AND id = ?",
        "translation": """SELECT v.text AS content FROM workflow_versions v
                          JOIN workflow_artifacts a ON a.id = v.artifact_id
                          WHERE a.participant_id = ? AND v.id = ? AND a.kind = 'translation'""",
        "draft": """SELECT v.text AS content FROM workflow_versions v
                    JOIN workflow_artifacts a ON a.id = v.artifact_id
                    WHERE a.participant_id = ? AND v.id = ? AND a.kind = 'draft'""",
        "final review": "SELECT french_text AS content FROM workflow_final_reviews WHERE participant_id = ? AND id = ?",
        "send note": """SELECT a.note AS content FROM workflow_final_actions a
                        JOIN workflow_final_reviews r ON r.id = a.review_id
                        WHERE r.participant_id = ? AND a.id = ? AND a.note IS NOT NULL""",
    }
    params = (participant_id, record_id)
    with database.connection() as conn:
        row = conn.execute(statements[kind], params * 2 if kind == "message" else params).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Search result not found")
    return {"content": row["content"]}
