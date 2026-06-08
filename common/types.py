from dataclasses import dataclass, field


@dataclass
class TaskPayload:
    task_id: str
    text: str
    tags: list[str] = field(default_factory=list)
    priority: str = ""
    due: str = ""
    archived: bool = False
    created_at: str = ""
    updated_at: str = ""
    position: int = 0


@dataclass
class ColumnPayload:
    column_id: str
    column_name: str
    position: int = 0
    column_type: str = ""
    accent_color: str = ""
    tasks: list[dict] = field(default_factory=list)


@dataclass
class BoardPayload:
    board_id: str
    board_name: str
    index: int
    schema_version: int
    archived: bool = False
    archived_at: str = ""
    archived_from_category: str = ""
    pinned: bool = False
    column_type_catalog_overrides: dict = field(default_factory=dict)
    columns: list[dict] = field(default_factory=list)


@dataclass
class ValidationResult:
    ok: bool
    payload: dict | None = None
    error: str = ""
    migrated: bool = False
