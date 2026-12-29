import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api'
import { ErrorState, Loading } from '@/components/shared'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '@/components/ui/dialog'
import { sections, dateLabel, timestamp } from './types'
import type { Entry, Report, ReportSummary, History, Status } from './types'

export function ReportStatus({ status }: { status: Status }) {
  const colour = status === 'Accepted' ? 'bg-emerald-50 text-emerald-800' : status === 'Returned for correction' ? 'bg-amber-50 text-amber-900' : status === 'Submitted' ? 'bg-blue-50 text-blue-800' : 'bg-slate-100 text-slate-700'
  return <span className={`inline-flex rounded-full px-3 py-1 text-xs font-medium ${colour}`}>{status}</span>
}

export function ReportTiming({ report }: { report: ReportSummary }) {
  return <div className="flex flex-wrap gap-x-5 gap-y-2 text-xs text-muted-foreground">
    <span>{report.due_at ? `Deadline: ${timestamp(report.due_at)}` : report.calendar_context.reason === 'calendar_unconfigured' ? 'Deadline not configured' : 'No deadline applies to this report'}</span>
    {report.last_submitted_at && <span>Submitted: {timestamp(report.last_submitted_at)}</span>}
    {report.first_submitted_at && report.first_submitted_at !== report.last_submitted_at && <span>First submitted: {timestamp(report.first_submitted_at)}</span>}
    {report.late === true && <span className="font-medium text-amber-800">Submitted late — actual submission time retained</span>}
    {report.late === false && <span className="text-emerald-700">Submitted on time</span>}
    {report.status === 'Draft' && report.due_at && new Date(report.due_at).getTime() < Date.now() && <span className="text-amber-800">Deadline passed. You can still submit.</span>}
    {report.next_working_date && <span>Next working day: {dateLabel(report.next_working_date)}</span>}
  </div>
}

export function EntrySource({ entry }: { entry: Pick<Entry, 'task_id' | 'organization_id' | 'opportunity_id'> }) {
  const target = entry.task_id ? `/tasks/${entry.task_id}` : entry.organization_id ? `/organizations/${entry.organization_id}` : entry.opportunity_id ? `/opportunities/${entry.opportunity_id}` : ''
  return target ? <Link to={target} className="text-xs text-primary underline">View linked {entry.task_id ? 'task' : entry.organization_id ? 'organization' : 'opportunity'}</Link> : null
}

export function ReportContents({ report }: { report: Report }) {
  return <div className="space-y-5">{sections.map(section => <section key={section.key} className="space-y-2 border-b pb-5 last:border-b-0"><h3 className="text-sm font-semibold">{section.label}</h3>{report[section.key].trim() && <p className="whitespace-pre-wrap break-words text-sm">{report[section.key]}</p>}<ul className="space-y-2">{report.entries.filter(e => e.section === section.key).map(entry => <li key={entry.id} className="rounded-lg bg-slate-50 p-3"><p className="whitespace-pre-wrap break-words text-sm">{entry.text}</p><span className="mt-1 block text-[11px] text-muted-foreground">{entry.source === 'ems' ? 'From EMS activity' : 'Reported by you'}</span><EntrySource entry={entry} /></li>)}</ul>{!report[section.key].trim() && !report.entries.some(e => e.section === section.key) && <p className="text-sm text-muted-foreground">Not completed yet</p>}</section>)}
    <section><h3 className="mb-2 text-sm font-semibold">Supporting documents</h3>{report.documents.length ? <ul className="space-y-2">{report.documents.map(file => <li key={file.id} className="break-words text-sm"><a className="text-primary underline" href={`/api/daily-reports/${report.id}/documents/${file.id}`}>{file.name}</a><span className="ml-2 text-xs text-muted-foreground">{Math.ceil(file.size / 1024)} KB</span></li>)}</ul> : <p className="text-sm text-muted-foreground">No documents attached. Documents are optional.</p>}</section>
  </div>
}

const actions: Record<string, string> = { created: 'Report started', draft_saved: 'Draft saved', activities_populated: 'EMS activities updated', document_uploaded: 'Document uploaded', document_linked: 'Document linked', submitted: 'Report submitted', returned: 'Returned for correction', correction_started: 'Corrections started', accepted: 'Report accepted' }

export function ReportHistory({ reportId }: { reportId: string }) {
  const [page, setPage] = useState(1), [selected, setSelected] = useState<Report | null>(null)
  const query = useQuery({ queryKey: ['daily-reports', reportId, 'history', page], queryFn: () => api<History>(`/daily-reports/${reportId}/history?page=${page}&page_size=10`) })
  return <section className="space-y-4"><h2 className="font-semibold">Manager feedback and report history</h2>{query.isPending ? <Loading /> : query.error ? <ErrorState error={query.error} retry={() => { void query.refetch() }} /> : <><ol className="divide-y">{query.data.items.map(event => <li key={event.id} className="space-y-2 py-3"><div className="flex flex-wrap justify-between gap-2"><strong className="text-sm">{actions[event.action] || 'Report updated'}</strong><span className="text-xs text-muted-foreground">{timestamp(event.at)}</span></div><p className="text-xs text-muted-foreground">{event.actor}</p>{event.reason && <p className="whitespace-pre-wrap break-words rounded-lg bg-slate-50 p-3 text-sm">{event.reason}</p>}{['submitted', 'returned', 'accepted'].includes(event.action) && <Button size="sm" variant="outline" onClick={() => setSelected(event.snapshot)}>View saved report</Button>}</li>)}</ol><div className="flex flex-wrap items-center justify-between gap-2"><Button size="sm" variant="outline" disabled={page === 1} onClick={() => setPage(page-1)}>Newer events</Button><span className="text-xs text-muted-foreground">Page {page}</span><Button size="sm" variant="outline" disabled={page*10 >= query.data.total} onClick={() => setPage(page+1)}>Older events</Button></div></>}
    <Dialog open={!!selected} onOpenChange={open => { if (!open) setSelected(null) }}><DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-2xl"><DialogTitle>Saved report {selected && `— ${dateLabel(selected.working_date)}`}</DialogTitle><DialogDescription>This is the preserved report at that point in its history.</DialogDescription>{selected && <><ReportStatus status={selected.status} /><ReportTiming report={selected} /><ReportContents report={selected} /></>}</DialogContent></Dialog>
  </section>
}
