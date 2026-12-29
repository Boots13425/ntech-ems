import { useEffect, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api, send, ApiError } from '@/lib/api'
import { useAuth } from '@/features/auth/auth-context'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '@/components/ui/dialog'
import { DocumentPicker } from './document-picker'
import { EntrySource, ReportContents, ReportHistory, ReportStatus, ReportTiming } from './report-view'
import { manualOf, narrativeOf, missingSections, sections, dateLabel } from './types'
import type { Report, History } from './types'

export function ReportEditor({ initial, onDirtyChange }: { initial: Report; onDirtyChange?: (dirty: boolean) => void }) {
  const auth = useAuth(), client = useQueryClient()
  const [report, setReport] = useState(initial), [narrative, setNarrative] = useState(narrativeOf(initial)), [manual, setManual] = useState(manualOf(initial))
  const [excluded, setExcluded] = useState<string[]>([]), [dirty, setDirty] = useState(false), [busy, setBusy] = useState(false), [error, setError] = useState(''), [notice, setNotice] = useState('')
  const [preview, setPreview] = useState(false), [picker, setPicker] = useState(false), [reason, setReason] = useState(''), [conflict, setConflict] = useState(false)
  const feedback = useQuery({ queryKey: ['daily-reports', report.id, 'feedback', report.version], queryFn: () => api<History>(`/daily-reports/${report.id}/history?page_size=10`), enabled: report.status === 'Returned for correction' })
  const editable = report.status === 'Draft' && auth.can('daily_reports.write')
  const imported = report.entries.filter(e => e.source === 'ems' && !excluded.includes(e.id))
  useEffect(() => { onDirtyChange?.(dirty); return () => onDirtyChange?.(false) }, [dirty, onDirtyChange])
  function adopt(next: Report) { setReport(next); setNarrative(narrativeOf(next)); setManual(manualOf(next)); setExcluded([]); setDirty(false); setConflict(false); void client.invalidateQueries({ queryKey: ['daily-reports'] }) }
  useEffect(() => {
    if (busy || initial.version <= report.version) return
    if (dirty) { setConflict(true); setError('This report changed in another session. Reload the latest version before saving.'); return }
    setReport(initial); setNarrative(narrativeOf(initial)); setManual(manualOf(initial)); setExcluded([])
  }, [initial, report.version, dirty, busy])
  useEffect(() => {
    if (!dirty) return
    const unload = (e: BeforeUnloadEvent) => { e.preventDefault(); e.returnValue = '' }
    const navigate = (e: MouseEvent) => { const a = (e.target as HTMLElement).closest('a'); if (a && !a.hasAttribute('download') && !a.href.includes('/documents/') && !window.confirm('Leave this report and discard unsaved changes?')) { e.preventDefault(); e.stopPropagation() } }
    window.addEventListener('beforeunload', unload); document.addEventListener('click', navigate, true)
    return () => { window.removeEventListener('beforeunload', unload); document.removeEventListener('click', navigate, true) }
  }, [dirty])
  async function run(action: () => Promise<void>) {
    setBusy(true); setError(''); setNotice('')
    try { await action() } catch (e) { setNotice(''); setError(e instanceof Error ? e.message : 'Unable to save report.'); if (e instanceof ApiError && e.status === 409) setConflict(true) } finally { setBusy(false) }
  }
  async function save() {
    if (!dirty) return report
    const next = await send<Report>(`/daily-reports/${report.id}`, { version: report.version, ...narrative, entries: manual.filter(e => e.text.trim()).map(({ id: _id, ...entry }) => entry), exclude_entry_ids: excluded }, 'PUT')
    adopt(next); return next
  }
  const changeEntry = (id: string, text: string) => { setManual(manual.map(e => e.id === id ? { ...e, text } : e)); setDirty(true) }
  async function review() {
    const missing = missingSections(narrative, [...manual, ...imported])
    if (missing.length) { setError(`Complete these sections or choose None today: ${missing.map(s => s.label).join(', ')}.`); return }
    await run(async () => { await save(); setPreview(true) })
  }
  async function upload(files: File[]) {
    await run(async () => {
      let current = await save()
      for (let i = 0; i < files.length; i++) {
        setNotice(`Uploading ${i + 1} of ${files.length}: ${files[i].name}`)
        await api(`/daily-reports/${current.id}/documents?version=${current.version}&name=${encodeURIComponent(files[i].name)}`, { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: files[i] })
        current = await api<Report>(`/daily-reports/${current.id}`); adopt(current)
      }
      setNotice('Supporting documents saved.')
    })
  }
  return <div className="space-y-5">
    <section className="panel space-y-4 p-5"><div className="flex flex-wrap items-center justify-between gap-3"><h2 className="font-semibold">{dateLabel(report.working_date)}</h2><ReportStatus status={report.status} /></div><ReportTiming report={report} />
      {report.status === 'Accepted' && <p className="text-sm">This report has been accepted and cannot be changed.</p>}
      {report.status === 'Submitted' && <p className="text-sm">Your report is awaiting Manager review.</p>}
      {report.status === 'Returned for correction' && <div className="space-y-3 rounded-lg bg-amber-50 p-4"><h3 className="font-medium">Manager requested corrections</h3><p className="whitespace-pre-wrap break-words text-sm">{feedback.data?.items.find(e => e.action === 'returned')?.reason || (feedback.error ? 'Unable to load feedback. Check report history below.' : 'Loading Manager feedback...')}</p>{auth.can('daily_reports.write') && <><label className="field-label" htmlFor="correction-reason">Correction explanation</label><Textarea id="correction-reason" value={reason} disabled={busy} maxLength={5000} onChange={e => setReason(e.target.value)} placeholder="Describe the corrections you will make" /><Button disabled={busy || !reason.trim()} onClick={() => void run(async () => { adopt(await send<Report>(`/daily-reports/${report.id}/correct`, { version: report.version, reason })); setNotice('Corrections started. Update your draft and submit it again.') })}>Start corrections</Button></>}</div>}
    </section>
    {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-destructive">{error}{conflict && <div className="mt-3"><p>Your edits have been kept on screen. Copy any changes you need before loading the latest saved report.</p><Button className="mt-2" variant="outline" disabled={busy} onClick={() => void run(async () => { adopt(await api<Report>(`/daily-reports/${report.id}`)) })}>Discard edits and load latest</Button></div>}</div>}
    {notice && <p role="status" className="text-sm text-emerald-800">{notice}</p>}
    {editable ? <>
      <div className="flex flex-wrap items-center justify-between gap-3"><p className="text-sm text-muted-foreground">Complete each section or select None today. Documents are optional.</p><Button variant="outline" disabled={busy || conflict} onClick={() => void run(async () => { const saved = await save(); adopt(await send<Report>(`/daily-reports/${report.id}/populate`, { version: saved.version })); setNotice('EMS activities refreshed.') })}>Refresh EMS activities</Button></div>
      <fieldset disabled={busy || conflict} className="min-w-0 space-y-5">{sections.map(section => <section className="panel space-y-3 p-5" key={section.key} aria-label={section.label}>
        <h2 className="font-semibold">{section.label}</h2><p className="text-xs text-muted-foreground">{section.hint}</p>
        {imported.filter(e => e.section === section.key).map(entry => <div className="space-y-2 rounded-lg bg-slate-50 p-3" key={entry.id}><p className="whitespace-pre-wrap break-words text-sm">{entry.text}</p><div className="flex flex-wrap items-center gap-3"><span className="text-xs text-muted-foreground">From EMS activity</span><EntrySource entry={entry} /><Button size="sm" variant="ghost" onClick={() => { setExcluded([...excluded, entry.id]); setDirty(true) }}>Exclude activity</Button></div></div>)}
        {excluded.some(id => report.entries.some(e => e.id === id && e.section === section.key)) && <Button size="sm" variant="ghost" onClick={() => { setExcluded(excluded.filter(id => !report.entries.some(e => e.id === id && e.section === section.key))); setDirty(true) }}>Undo exclusions in this section</Button>}
        <label className="field-label" htmlFor={section.key}>{section.label} notes</label><Textarea id={section.key} value={narrative[section.key]} maxLength={10000} onChange={e => { setNarrative({ ...narrative, [section.key]: e.target.value }); setDirty(true) }} />
        {manual.filter(e => e.section === section.key).map((entry, i) => <div key={entry.id} className="space-y-2 rounded-lg border p-3"><label className="field-label" htmlFor={`entry-${entry.id}`}>{section.label} item {i + 1}</label><Textarea id={`entry-${entry.id}`} value={entry.text} maxLength={10000} onChange={e => changeEntry(entry.id, e.target.value)} /><EntrySource entry={entry} /><Button size="sm" variant="ghost" onClick={() => { setManual(manual.filter(e => e.id !== entry.id)); setDirty(true) }}>Remove item {i + 1}</Button></div>)}
        <div className="flex flex-wrap gap-2"><Button variant="outline" size="sm" aria-label={`Add ${section.label.toLowerCase()} item`} disabled={manual.length >= 100} onClick={() => { setManual([...manual, { id: `manual-${Date.now()}-${Math.random().toString(36).slice(2)}`, section: section.key, text: '', task_id: null, organization_id: null, opportunity_id: null }]); setDirty(true) }}>Add item</Button><Button variant="ghost" size="sm" disabled={!!narrative[section.key].trim() || [...manual, ...imported].some(e => e.section === section.key && e.text.trim())} onClick={() => { setNarrative({ ...narrative, [section.key]: 'None today' }); setDirty(true) }}>None today</Button></div>
      </section>)}</fieldset>
      <section className="panel space-y-3 p-5"><h2 className="font-semibold">Supporting documents</h2><p className="text-xs text-muted-foreground">Optional. Up to 5 MB per file and 50 MB per report. Files are saved immediately.</p><ul className="space-y-2">{report.documents.map(file => <li key={file.id} className="break-words text-sm"><a href={`/api/daily-reports/${report.id}/documents/${file.id}`} className="text-primary underline">{file.name}</a></li>)}</ul><label htmlFor="report-files" className="field-label">Upload supporting documents</label><input id="report-files" type="file" multiple className="block w-full min-w-0 text-sm" disabled={busy || conflict} onChange={e => { const files = Array.from(e.target.files || []); e.target.value = ''; if (files.length) void upload(files) }} />{auth.can('tasks.read') && <Button variant="outline" disabled={busy || conflict} onClick={() => { setError(''); setPicker(true) }}>Link existing EMS document</Button>}</section>
      <div className="sticky bottom-3 z-10 flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-white p-4 shadow-sm"><span className="text-xs text-muted-foreground">{busy ? 'Saving...' : dirty ? 'Unsaved changes' : 'All changes saved'}</span><div className="flex flex-wrap gap-2"><Button variant="outline" disabled={busy || conflict} onClick={() => void run(async () => { await save(); setNotice('Draft saved.') })}>Save draft</Button><Button disabled={busy || conflict} onClick={() => void review()}>Review before submission</Button></div></div>
    </> : <section className="panel p-5"><ReportContents report={report} /></section>}
    <section className="panel p-5"><ReportHistory key={`${report.id}-${report.version}`} reportId={report.id} /></section>
    <DocumentPicker open={picker} onClose={() => setPicker(false)} linked={report.documents.flatMap(d => d.task_evidence_id ? [d.task_evidence_id] : [])} busy={busy} error={error} onLink={id => void run(async () => { const saved = await save(); await send(`/daily-reports/${report.id}/documents/link`, { version: saved.version, task_evidence_id: id }); adopt(await api<Report>(`/daily-reports/${report.id}`)); setPicker(false); setNotice('Existing document linked.') })} />
    <Dialog open={preview} onOpenChange={open => { if (!busy) setPreview(open) }}><DialogContent showCloseButton={!busy} className="max-h-[90dvh] overflow-y-auto sm:max-w-2xl"><DialogTitle>Review your daily report</DialogTitle><DialogDescription>Check your entries before submitting. Submitted reports can only be edited if returned by your Manager.</DialogDescription><ReportContents report={report} />{error && <p role="alert" className="text-sm text-destructive">{error}</p>}<div className="flex flex-wrap gap-3"><Button variant="outline" disabled={busy} onClick={() => setPreview(false)}>Continue editing</Button><Button disabled={busy || conflict} onClick={() => void run(async () => { adopt(await send<Report>(`/daily-reports/${report.id}/submit`, { version: report.version })); setPreview(false); setNotice('Report submitted for review.') })}>Submit report</Button></div></DialogContent></Dialog>
  </div>
}
