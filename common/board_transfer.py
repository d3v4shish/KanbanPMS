from dataclasses import dataclass

from .common import ARCHIVED_CATEGORY_NAME, migrate_board_payload, utcNowIso, validate_board_payload


@dataclass
class BoardMovePlan:
    ok: bool
    payload: dict | None = None
    target_category: str = ""
    error: str = ""
    requires_category_prompt: bool = False


def normalizeCategoryName(category):
    return str(category or "").strip()


def resolveUniqueBoardTitle(title, existing_titles):
    candidate = str(title or "Board").strip() or "Board"
    seen = {str(item or "").strip().lower() for item in (existing_titles or [])}
    if candidate.lower() not in seen:
        return candidate
    suffix = 2
    while True:
        resolved = f"{candidate} ({suffix})"
        if resolved.lower() not in seen:
            return resolved
        suffix += 1


def planBoardMove(
    board_payload,
    source_category,
    target_category,
    existing_titles,
    target_index,
    target_writable=True,
):
    target = normalizeCategoryName(target_category)
    if not target:
        return BoardMovePlan(False, error="Target category is required")
    if not target_writable:
        return BoardMovePlan(False, target_category=target, error=f'Target category "{target}" is read-only')

    payload = validate_board_payload(migrate_board_payload(board_payload))
    payload["board_name"] = resolveUniqueBoardTitle(payload.get("board_name"), existing_titles)
    payload["index"] = max(0, int(target_index))

    if target == ARCHIVED_CATEGORY_NAME:
        payload["archived"] = True
        payload["archived_at"] = utcNowIso()
        payload["archived_from_category"] = normalizeCategoryName(source_category)
    else:
        payload["archived"] = False
        payload["archived_at"] = ""
        payload["archived_from_category"] = ""

    return BoardMovePlan(True, payload=payload, target_category=target)


def planBoardRestore(
    board_payload,
    available_categories,
    existing_titles_by_category,
    target_writable_by_category,
    fallback_category="",
):
    payload = validate_board_payload(migrate_board_payload(board_payload))
    original = normalizeCategoryName(payload.get("archived_from_category"))
    categories = {normalizeCategoryName(item) for item in available_categories or []}

    if original and original in categories:
        target = original
    else:
        target = normalizeCategoryName(fallback_category)
        if not target:
            return BoardMovePlan(False, requires_category_prompt=True, error="Original restore category is unavailable")

    return planBoardMove(
        payload,
        source_category=ARCHIVED_CATEGORY_NAME,
        target_category=target,
        existing_titles=(existing_titles_by_category or {}).get(target, []),
        target_index=len((existing_titles_by_category or {}).get(target, [])),
        target_writable=(target_writable_by_category or {}).get(target, True),
    )
