from datetime import date
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, model_validator

Status = Literal['Planned', 'In Progress', 'Blocked', 'Completed', 'Cancelled']
Priority = Literal['Low', 'Normal', 'High', 'Critical']


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class CreateTask(Input):
    title: str = Field(min_length=2, max_length=180)
    description: str = Field(min_length=1, max_length=10000)
    owner_id: UUID
    contributor_ids: list[UUID] = Field(default_factory=list, max_length=50)
    organization_id: UUID | None = None
    opportunity_id: UUID | None = None
    priority: Priority = 'Normal'
    due_date: date


class Version(Input):
    version: int = Field(ge=1)


class Progress(Version):
    status: Status
    progress: int = Field(ge=0, le=100)
    note: str = Field(default='', max_length=10000)
    next_action: str = Field(default='', max_length=2000)
    reason: str = Field(default='', max_length=2000)
    outcome: str = Field(default='', max_length=10000)
    critical_blocker: bool = False

    @model_validator(mode='after')
    def required_details(self):
        if self.status in ('Blocked', 'Cancelled') and not self.reason:
            raise ValueError('A blocker or cancellation reason is required')
        if self.status == 'Completed' and not self.outcome:
            raise ValueError('A completion outcome is required')
        if self.critical_blocker and self.status != 'Blocked':
            raise ValueError('Critical blockers require Blocked status')
        return self


class Assignment(Version):
    owner_id: UUID
    contributor_ids: list[UUID] = Field(default_factory=list, max_length=50)
    reason: str = Field(min_length=1, max_length=2000)


class DeadlineRequest(Version):
    requested_due_date: date
    reason: str = Field(min_length=1, max_length=2000)


class DeadlineDecision(Version):
    decision: Literal['Approved', 'Rejected']
    note: str = Field(min_length=1, max_length=2000)
