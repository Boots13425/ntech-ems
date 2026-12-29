export const sections = [
  { key: 'completed_work', label: 'Completed work', hint: 'What did you do today? Include work that is not recorded elsewhere in EMS.' },
  { key: 'results_achieved', label: 'Results achieved', hint: 'Describe the outcome, delivery or measurable progress.' },
  { key: 'pending_work', label: 'Pending work', hint: 'What remains unfinished, and why?' },
  { key: 'blockers_decisions', label: 'Blockers and decisions', hint: 'Explain any obstacle, decision made or support needed.' },
  { key: 'next_priorities', label: "Next working day's priorities", hint: 'What will you focus on during your next working day?' },
] as const
export type Section = typeof sections[number]['key']
export type Narrative = Record<Section, string>
export type Entry = {
  id: string; section: Section; text: string; active: boolean; source: 'manual' | 'ems';
  task_id: string | null; organization_id: string | null; opportunity_id: string | null;
}
export type ManualEntry = Pick<Entry, 'id' | 'section' | 'text' | 'task_id' | 'organization_id' | 'opportunity_id'>
export type Document = { id: string; name: string; size: number; content_type: string; created_at: string; task_evidence_id: string | null }
export type Status = 'Draft' | 'Submitted' | 'Returned for correction' | 'Accepted'
export type ReportSummary = Narrative & {
  id: string; employee_id: string; employee: string; working_date: string; status: Status; version: number;
  first_submitted_at: string | null; last_submitted_at: string | null; accepted_at: string | null;
  due_at: string | null; late: boolean | null; next_working_date: string | null;
  calendar_context: { reason?: string; obligation_required?: boolean | null };
}
export type Report = ReportSummary & { entries: Entry[]; documents: Document[] }
export type ReportList = { items: ReportSummary[]; total: number; page: number }
export type CalendarDay = { working_date: string; obligation_required: boolean | null; working: boolean | null; reason: string; due_at: string | null; next_working_date: string | null; report_id: string | null }
export type HistoryItem = { id: string; at: string; actor: string; action: string; reason: string; version: number; snapshot: Report }
export type History = { total: number; items: HistoryItem[] }

export function todayInCameroon() {
  const parts = new Intl.DateTimeFormat('en-GB', { timeZone: 'Africa/Douala', year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(new Date())
  const part = (name: string) => parts.find(p => p.type === name)!.value
  return `${part('year')}-${part('month')}-${part('day')}`
}
export const dateLabel = (day: string) => new Date(`${day}T12:00:00Z`).toLocaleDateString('en-GB', { timeZone: 'Africa/Douala', day: 'numeric', month: 'long', year: 'numeric' })
export const timestamp = (value: string) => new Date(value).toLocaleString('en-GB', { timeZone: 'Africa/Douala', dateStyle: 'medium', timeStyle: 'short' })
export const narrativeOf = (report: Report): Narrative => Object.fromEntries(sections.map(s => [s.key, report[s.key]])) as Narrative
export const manualOf = (report: Report): ManualEntry[] => report.entries.filter(e => e.source === 'manual').map(e => ({ id: e.id, section: e.section, text: e.text, task_id: e.task_id, organization_id: e.organization_id, opportunity_id: e.opportunity_id }))
export function missingSections(narrative: Narrative, entries: { section: Section; text: string }[]) {
  return sections.filter(s => !narrative[s.key].trim() && !entries.some(e => e.section === s.key && e.text.trim()))
}
