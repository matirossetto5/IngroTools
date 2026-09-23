from enum import StrEnum


class ProjectStatus(StrEnum):
    DRAFT = "draft"
    IN_PROGRESS = "in_progress"
    APPROVED = "approved"
    INSTALLED = "installed"
    CANCELLED = "cancelled"
