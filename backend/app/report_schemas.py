from datetime import date, time
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, model_validator

Section = Literal['completed_work', 'results_achieved', 'pending_work', 'blockers_decisions', 'next_priorities']
SECTIONS = ('completed_work', 'results_achieved', 'pending_work', 'blockers_decisions', 'next_priorities')


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class CreateReport(Input):
    working_date: date
    populate: bool = True


class Version(Input):
    version: int = Field(ge=1)


class Entry(Input):
    section: Section
    text: str = Field(min_length=1, max_length=10000)
    task_id: UUID | None = None
    organization_id: UUID | None = None
    opportunity_id: UUID | None = None

    @model_validator(mode='after')
    def one_link(self):
        if sum(v is not None for v in (self.task_id, self.organization_id, self.opportunity_id)) > 1:
            raise ValueError('Choose at most one existing business record')
        return self


class SaveReport(Version):
    completed_work: str = Field(default='', max_length=10000)
    results_achieved: str = Field(default='', max_length=10000)
    pending_work: str = Field(default='', max_length=10000)
    blockers_decisions: str = Field(default='', max_length=10000)
    next_priorities: str = Field(default='', max_length=10000)
    # Omitted fields are preserved. Supplied manual entries replace only manual entries.
    entries: list[Entry] | None = Field(default=None, max_length=100)
    exclude_entry_ids: list[UUID] = Field(default_factory=list, max_length=100)


class ReviewReport(Version):
    decision: Literal['Accepted', 'Returned for correction']
    reason: str = Field(default='', max_length=5000)

    @model_validator(mode='after')
    def return_reason(self):
        if self.decision == 'Returned for correction' and not self.reason:
            raise ValueError('A reason is required when returning a report')
        return self


class CorrectReport(Version):
    reason: str = Field(min_length=1, max_length=5000)


class LinkDocument(Version):
    task_evidence_id: UUID


class CalendarInput(Input):
    effective_from: date
    weekdays: list[int] = Field(min_length=1, max_length=7)
    due_time: time
    reason: str = Field(min_length=1, max_length=2000)

    @model_validator(mode='after')
    def calendar_values(self):
        if len(set(self.weekdays)) != len(self.weekdays) or any(d < 0 or d > 6 for d in self.weekdays):
            raise ValueError('Use distinct weekdays: Monday=0 through Sunday=6')
        if self.due_time.tzinfo is not None:
            raise ValueError('Supply local Cameroon time without an offset')
        return self


class ExceptionInput(Input):
    employee_id: UUID | None = None
    start_date: date
    end_date: date
    kind: Literal['approved_leave', 'non_working', 'working']
    reason: str = Field(min_length=1, max_length=2000)
    source_reference: str = Field(default='', max_length=500)

    @model_validator(mode='after')
    def valid_range(self):
        if not 0 <= (self.end_date - self.start_date).days <= 3660:
            raise ValueError('Choose an ordered date range of at most ten years')
        if self.kind == 'approved_leave' and (not self.employee_id or not self.source_reference):
            raise ValueError('Approved leave requires an employee and approval reference')
        return self


class RevokeException(Input):
    reason: str = Field(min_length=1, max_length=2000)
