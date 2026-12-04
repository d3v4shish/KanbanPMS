"""Parse and classify the existing card deadline field for display and filters."""
from PyQt5.QtCore import QDate, Qt


def parseDueDate(raw):
    """Parse ISO dates and the legacy date formats accepted by the editor."""
    text = str(raw or "").strip()
    for date_format in (Qt.ISODate, "dd/MM/yyyy", "MM/dd/yyyy", "dd-MM-yyyy",
                        "dd MMM yyyy", "d MMM yyyy", "dd MMMM yyyy", "d MMMM yyyy"):
        parsed = QDate.fromString(text, date_format)
        if parsed.isValid():
            return parsed
    return QDate()


def dueDateKind(raw, parsed, completed=False, today=None):
    """Classify a deadline using the local calendar and resolved column type."""
    if not parsed.isValid():
        return "invalid" if str(raw or "").strip() else "none"
    if completed:
        return "completed"
    days = (today if today is not None else QDate.currentDate()).daysTo(parsed)
    if days < 0:
        return "due_overdue"
    if days == 0:
        return "due_today"
    if days <= 2:
        return "due_soon"
    if days <= 7:
        return "due_upcoming"
    return "due"


def matchesDueFilter(kind, due_filter):
    """Use the same matching rules for card widgets and saved board payloads."""
    if due_filter == "none":
        return kind == "none"
    if due_filter == "overdue":
        return kind == "due_overdue"
    if due_filter == "today":
        return kind == "due_today"
    if due_filter == "upcoming":
        return kind in {"due", "due_soon", "due_upcoming"}
    return True
