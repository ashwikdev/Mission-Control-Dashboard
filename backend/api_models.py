from __future__ import annotations

from pydantic import BaseModel, field_validator


class CreateProjectRequest(BaseModel):
    clickup_id: str

    @field_validator("clickup_id")
    @classmethod
    def validate_clickup_id(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized or not normalized.isdigit() or len(normalized) < 3:
            raise ValueError(
                "clickup_id must be a numeric ClickUp Space, Folder, or List ID"
            )
        return normalized
