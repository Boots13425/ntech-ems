import { useState } from 'react'
import { Link, Outlet, useNavigate, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { api, send, ApiError } from '@/lib/api'
import { useAuth } from '@/features/auth/auth-context'
import { PageHeader, Loading, ErrorState } from '@/components/shared'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ReportEditor } from '@/features/daily-reports/editor'
import { ReportHistory, ReportStatus, ReportTiming } from '@/features/daily-reports/report-view'
import { todayInCameroon, dateLabel } from '@/features/daily-reports/types'
import type { Report, ReportList, CalendarDay } from '@/features/daily-reports/types'

export function EmployeeReportsGate() {
  const auth = useAuth()
  return auth.can('daily_reports.read') && !auth.user?.roles.includes('CEO') ? <Outlet /> : <section className="panel p-6"><h1 className="text-xl font-semibold">Employee reports unavailable</h1><p className="mt-2 text-sm">This interface is for employees managing their own daily reports.</p></section>
}
export default function DailyReports() {
  const auth = useAuth(), navigate = useNavigate(), { id } = useParams()
  const [dirty, setDirty] = useState(false)
  const [date, setDate] = useState(todayInCameroon()), [busy, setBusy] = useState(false), [error, setError] = useState<Error | null>(null)
  const day = useQuery({ queryKey: ['daily-reports', 'day', date], queryFn: () => api<CalendarDay>(`/daily-reports/calendar/day?working_date=${date}`), enabled: !id && !!date })
  const own = useQuery({ queryKey: ['daily-reports', 'own', auth.user!.id, date], queryFn: () => api<ReportList>(`/daily-reports?employee_id=${auth.user!.id}&date_from=${date}&date_to=${date}`), enabled: !id && !!date })
  const reportId = id || own.data?.items[0]?.id
  const detail = useQuery({ queryKey: ['daily-reports', 'detail', reportId], queryFn: () => api<Report>(`/daily-reports/${reportId}`), enabled: !!reportId })
  async function create() {
    setBusy(true); setError(null)
    try { const report = await send<Report>('/daily-reports', { working_date: date, populate: true }); navigate(`/daily-reports/${report.id}`) }
    catch (e) { if (e instanceof ApiError && e.status === 409) { await own.refetch(); setError(new Error('A report already exists for this date. Open the saved report below.')) } else setError(e as Error) } finally { setBusy(false) }
  }
  return <><PageHeader title="My Daily Report" description="Record your work, outcomes and priorities throughout the day." action={<Link className="text-sm font-medium text-primary underline" to="/daily-reports/history">My Reporting History</Link>} />
    {!id && <section className="panel mb-5 space-y-3 p-5"><label htmlFor="working-date" className="field-label">Working date</label><Input id="working-date" type="date" className="max-w-xs" value={date} max={todayInCameroon()} onChange={e => { if (!dirty || window.confirm('Change date and discard unsaved changes?')) setDate(e.target.value) }} />{day.data?.obligation_required === null && <p className="text-sm text-muted-foreground">The working schedule and deadline are not configured. You can still record and submit your work.</p>}{day.data?.obligation_required === false && <p className="text-sm text-muted-foreground">No report obligation applies to this date. You may record work voluntarily.</p>}{day.error && <ErrorState error={day.error} />}</section>}
    {error && <ErrorState error={error} />}
    {!date && !id ? <p>Select a working date.</p> : (!id && own.isPending) || (reportId && detail.isPending) ? <Loading /> : own.error && !id ? <ErrorState error={own.error} /> : detail.error ? <ErrorState error={detail.error} retry={() => { void detail.refetch() }} /> : detail.data && reportId ? detail.data.employee_id === auth.user!.id ? <ReportEditor key={detail.data.id} initial={detail.data} onDirtyChange={setDirty} /> : <p role="alert">Only your own reports are available in this interface.</p> : <section className="panel space-y-4 p-6"><h2 className="font-semibold">No report for {dateLabel(date)}</h2><p className="text-sm text-muted-foreground">Start a draft to collect your EMS activities and add work reported manually.</p>{auth.can('daily_reports.write') && <Button disabled={busy || !date || date > todayInCameroon()} onClick={() => void create()}>Start daily report</Button>}</section>}
  </>
}

export function MyReportingHistory() {
  const auth = useAuth()
  const [page, setPage] = useState(1), [status, setStatus] = useState(''), [from, setFrom] = useState(''), [to, setTo] = useState(''), [expanded, setExpanded] = useState<string | null>(null)
  const query = useQuery({ queryKey: ['daily-reports', 'my-history', auth.user!.id, page, status, from, to], queryFn: () => api<ReportList>(`/daily-reports?employee_id=${auth.user!.id}&page=${page}&page_size=20${status ? `&status=${encodeURIComponent(status)}` : ''}${from ? `&date_from=${from}` : ''}${to ? `&date_to=${to}` : ''}`) })
  return <><PageHeader title="My Reporting History" description="Your previous reports, submission dates and Manager feedback." action={<Link className="text-sm font-medium text-primary underline" to="/daily-reports">Current daily report</Link>} /><div className="panel mb-5 grid gap-4 p-5 sm:grid-cols-3"><div><label htmlFor="history-status" className="field-label">Status</label><select id="history-status" className="select-input" value={status} onChange={e => { setStatus(e.target.value); setPage(1) }}><option value="">All statuses</option>{['Draft', 'Submitted', 'Returned for correction', 'Accepted'].map(s => <option key={s}>{s}</option>)}</select></div><div><label htmlFor="history-from" className="field-label">From date</label><Input id="history-from" type="date" value={from} onChange={e => { setFrom(e.target.value); setPage(1) }} /></div><div><label htmlFor="history-to" className="field-label">To date</label><Input id="history-to" type="date" min={from} value={to} onChange={e => { setTo(e.target.value); setPage(1) }} /></div></div>
    {query.isPending ? <Loading /> : query.error ? <ErrorState error={query.error} /> : <div className="space-y-4">{!query.data.items.length && <p className="panel p-6 text-sm">No reports match these filters.</p>}{query.data.items.map(report => <article className="panel space-y-4 p-5" key={report.id}><div className="flex flex-wrap items-center justify-between gap-3"><Link className="font-semibold text-primary underline" to={`/daily-reports/${report.id}`}>{dateLabel(report.working_date)}</Link><ReportStatus status={report.status} /></div><ReportTiming report={report} /><Button size="sm" variant="outline" aria-expanded={expanded === report.id} onClick={() => setExpanded(expanded === report.id ? null : report.id)}>Manager feedback and history</Button>{expanded === report.id && <ReportHistory reportId={report.id} />}</article>)}<div className="flex items-center justify-between gap-3"><Button variant="outline" disabled={page === 1} onClick={() => setPage(page-1)}>Previous page</Button><span className="text-xs">Page {page}</span><Button variant="outline" disabled={page*20 >= query.data.total} onClick={() => setPage(page+1)}>Next page</Button></div></div>}
  </>
}
