import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ClipboardList, Plus } from 'lucide-react'
import { toast } from 'sonner'
import { api, send } from '@/lib/api'
import { useAuth } from '@/features/auth/auth-context'
import { PageHeader, Loading, ErrorState, EmptyState } from '@/components/shared'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'

const statuses = ['Planned', 'In Progress', 'Blocked', 'Completed', 'Cancelled']
const priorities = ['Low', 'Normal', 'High', 'Critical']
type Person = { id: string; name: string }
type Task = {
  id: string; title: string; description: string; owner_id: string; owner: string; creator_id: string;
  contributors: Person[]; organization_id: string | null; opportunity_id: string | null;
  priority: string; status: string; assigned_at: string; original_due_date: string; due_date: string;
  completed_at: string | null; outcome: string; reason: string; next_action: string; progress: number;
  critical_blocker: boolean; version: number; overdue: boolean;
}
type Evidence = { id: string; name: string; size: number; created_at: string }
type Deadline = { id: string; original_due_date: string; previous_due_date: string; requested_due_date: string;
  effective_due_date: string | null; reason: string; requester_id: string; approver_id: string | null;
  created_at: string; decided_at: string | null; decision: string; decision_note: string }
type Detail = Task & { linked_name: string; deadlines: Deadline[]; evidence: Evidence[] }
type TaskList = { items: Task[]; total: number; counts: Record<string, number> }
const stamp = (v: string) => new Date(v).toLocaleString()
const day = (v: string) => new Date(`${v}T12:00:00`).toLocaleDateString()
const closed = (t: Task) => ['Completed', 'Cancelled'].includes(t.status)
function Field({ name, label, children }: { name: string; label: string; children: ReactNode }) {
  return <div><label htmlFor={name} className="field-label">{label}</label>{children}</div>
}
function useRefresh() {
  const client = useQueryClient()
  return () => {
    void client.invalidateQueries({ queryKey: ['tasks'] })
    void client.invalidateQueries({ queryKey: ['notifications'] })
  }
}
function useDebounced(value: string) {
  const [valueNow, setValueNow] = useState(value)
  useEffect(() => { const timer = setTimeout(() => setValueNow(value), 250); return () => clearTimeout(timer) }, [value])
  return valueNow
}
function Status({ task }: { task: Task }) {
  return <span className={`inline-flex rounded-full px-2.5 py-1 text-xs font-medium ${task.status === 'Completed' ? 'bg-emerald-50 text-emerald-800' : task.critical_blocker || task.overdue ? 'bg-red-50 text-red-800' : 'bg-slate-100 text-slate-700'}`}>{task.status}{task.critical_blocker ? ' · Critical blocker' : task.overdue ? ' · Overdue' : ''}</span>
}

export default function Tasks() {
  const auth = useAuth()
  const [params, setParams] = useSearchParams()
  const view = params.get('view') || 'all'
  const [search, setSearch] = useState(''), [status, setStatus] = useState(''), [priority, setPriority] = useState(''), [sort, setSort] = useState('due'), [page, setPage] = useState(1)
  const q = useDebounced(search)
  const queryString = new URLSearchParams({ view, q, sort, page: String(page) })
  if (status) queryString.set('status', status)
  if (priority) queryString.set('priority', priority)
  const query = useQuery({ queryKey: ['tasks', 'list', queryString.toString()], queryFn: () => api<TaskList>(`/tasks?${queryString}`), refetchInterval: 30_000 })
  const metrics = [['active', 'Active tasks'], ['mine', 'My tasks'], ['overdue', 'Overdue'], ['today', 'Due today'], ['upcoming', 'Next 7 days'], ['blocked', 'Blocked'], ['completed', 'Completed']]
  return <><PageHeader eyebrow="Operations" title={view === 'mine' ? 'My tasks' : 'Task management'} description="Clear ownership, practical next actions and a lasting record of the work." action={auth.can('tasks.create') ? <Button asChild><Link to="/tasks/new"><Plus className="size-4" />New task</Link></Button> : undefined} />
    <div className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-4 xl:grid-cols-7">{metrics.map(([key, label]) => <button key={key} aria-pressed={view === key} className={`panel p-4 text-left ${view === key ? 'ring-2 ring-primary' : ''}`} onClick={() => { setParams({ view: view === key ? 'all' : key }); setPage(1) }}><span className="text-xs text-muted-foreground">{label}</span><strong className={`mt-2 block text-2xl ${key === 'overdue' && query.data?.counts[key] ? 'text-red-700' : ''}`}>{query.data?.counts[key] ?? '—'}</strong></button>)}</div>
    <section className="panel"><div className="flex flex-wrap gap-3 border-b p-4">
      <Input aria-label="Search tasks" placeholder="Search task titles and descriptions" className="sm:max-w-xs" value={search} onChange={e => { setSearch(e.target.value); setPage(1) }} />
      <select aria-label="Filter by status" className="select-input" value={status} onChange={e => { setStatus(e.target.value); setPage(1) }}><option value="">All statuses</option>{statuses.map(s => <option key={s}>{s}</option>)}</select>
      <select aria-label="Filter by priority" className="select-input" value={priority} onChange={e => { setPriority(e.target.value); setPage(1) }}><option value="">All priorities</option>{priorities.map(s => <option key={s}>{s}</option>)}</select>
      <select aria-label="Sort tasks" className="select-input" value={sort} onChange={e => { setSort(e.target.value); setPage(1) }}><option value="due">Due date</option><option value="priority">Priority</option><option value="recent">Newest first</option></select>
      {view !== 'all' && <Button variant="ghost" onClick={() => { setParams({}); setPage(1) }}>Show all</Button>}
    </div>
    {query.isPending ? <Loading /> : query.error ? <ErrorState error={query.error} retry={() => { void query.refetch() }} /> : !query.data.items.length ? <EmptyState icon={ClipboardList} title="No tasks in this view" description="Change the filters or create a task linked to an existing business record." /> : <div className="divide-y">{query.data.items.map(t => <article key={t.id} className="grid gap-3 p-5 md:grid-cols-[minmax(0,1fr)_180px_160px]"><div><Link to={`/tasks/${t.id}`} className="font-semibold text-primary hover:underline">{t.title}</Link><p className="mt-1 text-xs text-muted-foreground">Owner: {t.owner}{t.contributors.length > 0 && ` · Contributors: ${t.contributors.map(p => p.name).join(', ')}`}</p>{t.next_action && <p className="mt-2 text-sm">Next: {t.next_action}</p>}</div><div><Status task={t} /><p className="mt-2 text-xs text-muted-foreground">{t.priority} priority · {t.progress}% complete</p></div><p className={`text-sm md:text-right ${t.overdue ? 'text-red-700' : ''}`}>Due {day(t.due_date)}</p></article>)}</div>}
    {query.data && <div className="flex items-center justify-between border-t p-4 text-xs"><span>{query.data.total} tasks · Page {page}</span><div className="flex gap-2"><Button variant="outline" size="sm" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</Button><Button variant="outline" size="sm" disabled={page * 20 >= query.data.total} onClick={() => setPage(page + 1)}>Next</Button></div></div>}</section>
    <p className="mt-3 text-xs text-muted-foreground">Counts include only records you can access. Deadlines use Cameroon dates. Completed and cancelled tasks are never overdue.</p>
  </>
}

function PeopleFields({ link, owner, setOwner, contributors, setContributors, knownPeople = [] }: { link: string; owner: string; setOwner: (s: string) => void; contributors: string[]; setContributors: (s: string[]) => void; knownPeople?: Person[] }) {
  const auth = useAuth()
  const query = useQuery({ queryKey: ['tasks', 'people', link], queryFn: () => api<Person[]>(`/tasks/people?${link}`), enabled: !!link && auth.can('tasks.assign') })
  if (!auth.can('tasks.assign')) return <p className="rounded-lg bg-slate-50 p-3 text-sm">Accountable owner: {auth.user?.full_name}</p>
  return <div className="space-y-4">{query.error && <ErrorState error={query.error} />}
    <Field name="task-owner" label="Accountable owner *"><select id="task-owner" className="select-input w-full" value={owner} required disabled={!link || query.isPending} onChange={e => { setOwner(e.target.value); setContributors(contributors.filter(id => id !== e.target.value)) }}><option value="">Choose an owner</option>{query.data?.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
    <fieldset><legend className="field-label">Contributors (optional)</legend><div className="max-h-40 space-y-2 overflow-y-auto rounded-lg border p-3">{query.data?.filter(p => p.id !== owner).map(p => <label key={p.id} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={contributors.includes(p.id)} onChange={e => setContributors(e.target.checked ? [...contributors, p.id] : contributors.filter(id => id !== p.id))} />{p.name}</label>)}{query.isSuccess && contributors.filter(id => !query.data.some(p => p.id === id)).map(id => <div key={id} className="space-y-2 text-sm text-amber-800"><p>{knownPeople.find(p => p.id === id)?.name || 'Unavailable contributor'} is no longer eligible.</p><Button type="button" size="sm" variant="outline" onClick={() => setContributors(contributors.filter(value => value !== id))}>Remove {knownPeople.find(p => p.id === id)?.name || 'unavailable contributor'}</Button></div>)}{!query.data?.length && <p className="text-xs text-muted-foreground">Choose a business record to find eligible staff.</p>}</div></fieldset>
  </div>
}

export function TaskCreate() {
  const auth = useAuth(), navigate = useNavigate(), refresh = useRefresh()
  const [params] = useSearchParams()
  const initialKind = params.has('organization_id') ? 'organization' : params.has('opportunity_id') ? 'opportunity' : auth.can('organizations.read') ? 'organization' : 'opportunity'
  const [kind, setKind] = useState(initialKind)
  const [selected, setSelected] = useState(params.get(`${initialKind}_id`) || '')
  const [search, setSearch] = useState(''), [owner, setOwner] = useState(auth.user?.id || ''), [contributors, setContributors] = useState<string[]>([])
  const q = useDebounced(search)
  const options = useQuery({ queryKey: ['tasks', 'links', kind, q, selected], queryFn: () => api<Person[]>(`/tasks/links?kind=${kind}&q=${encodeURIComponent(q)}${selected ? `&id=${selected}` : ''}`) })
  const mutation = useMutation({ mutationFn: (body: unknown) => send<Task>('/tasks', body), onSuccess: row => { refresh(); toast.success('Task assigned'); navigate(`/tasks/${row.id}`) } })
  if (!auth.can('tasks.create')) return <p>You do not have permission to create tasks.</p>
  const link = selected ? `${kind}_id=${selected}` : ''
  return <><PageHeader eyebrow="Operations" title="New task" description="Choose the existing record, one accountable owner and a clear deadline." />
    <form className="panel mx-auto max-w-3xl space-y-5 p-5 sm:p-7" onSubmit={e => {
      e.preventDefault(); if (!selected) return; const form = new FormData(e.currentTarget)
      mutation.mutate({ title: form.get('title'), description: form.get('description'), due_date: form.get('due_date'), priority: form.get('priority'), owner_id: owner, contributor_ids: contributors, [`${kind}_id`]: selected })
    }}>
      <Field name="task-title" label="Task title *"><Input id="task-title" name="title" required minLength={2} maxLength={180} placeholder="What needs to be done?" /></Field>
      <Field name="task-description" label="Description / expected result *"><Textarea id="task-description" name="description" required maxLength={10000} placeholder="Describe the work and what a useful result looks like." /></Field>
      <div className="grid gap-4 sm:grid-cols-2"><Field name="task-kind" label="Business record type"><select id="task-kind" className="select-input w-full" value={kind} onChange={e => { setKind(e.target.value); setSelected(''); setSearch(''); setContributors([]); setOwner(auth.user?.id || '') }}>{auth.can('organizations.read') && <option value="organization">Organization / customer / prospect / partner</option>}{auth.can('opportunities.read') && <option value="opportunity">Opportunity</option>}</select></Field>
      <Field name="task-record" label="Linked business record *"><Input id="task-record" value={search || (selected ? options.data?.[0]?.name || '' : '')} placeholder="Start typing to find a record" onChange={e => { setSearch(e.target.value); setSelected(''); setContributors([]); setOwner(auth.user?.id || '') }} /></Field></div>
      {options.error && <ErrorState error={options.error} />}
      {!selected && <div className="max-h-48 overflow-y-auto rounded-lg border" aria-label="Business record search results">{options.isPending ? <Loading /> : options.data?.length ? options.data.map(p => <button type="button" key={p.id} className="block w-full border-b p-3 text-left text-sm hover:bg-slate-50" onClick={() => { setSelected(p.id); setSearch('') }}>{p.name}</button>) : <p className="p-3 text-sm text-muted-foreground">No accessible records match. Create the business record first.</p>}</div>}
      <PeopleFields link={link} owner={owner} setOwner={setOwner} contributors={contributors} setContributors={setContributors} />
      <div className="grid gap-4 sm:grid-cols-2"><Field name="task-priority" label="Priority"><select id="task-priority" name="priority" defaultValue="Normal" className="select-input w-full">{priorities.map(p => <option key={p}>{p}</option>)}</select></Field><Field name="task-due" label="Due date *"><Input id="task-due" name="due_date" type="date" required /></Field></div>
      <p className="text-xs text-muted-foreground">Starts as Planned. Creator and assignment time are recorded automatically. Add supporting files from the task details.</p>
      {mutation.error && <ErrorState error={mutation.error} />}
      <div className="flex justify-end gap-3 border-t pt-4"><Button asChild variant="outline"><Link to="/tasks">Cancel</Link></Button><Button disabled={mutation.isPending || !selected || !owner}>Create task</Button></div>
    </form></>
}

function ProgressForm({ task }: { task: Detail }) {
  const refresh = useRefresh()
  const [status, setStatus] = useState(task.status)
  const mutation = useMutation({ mutationFn: (body: unknown) => send(`/tasks/${task.id}/progress`, body), onSuccess: () => { refresh(); toast.success('Progress saved') } })
  return <form className="space-y-4" onSubmit={e => {
    e.preventDefault(); const f = new FormData(e.currentTarget)
    mutation.mutate({ version: task.version, status, progress: Number(f.get('progress')), note: f.get('note'), next_action: f.get('next_action'), reason: f.get('reason') || '', outcome: f.get('outcome') || '', critical_blocker: f.get('critical') === 'on' })
  }}><div className="grid gap-4 sm:grid-cols-2"><Field name="progress-status" label="Status"><select id="progress-status" value={status} onChange={e => setStatus(e.target.value)} className="select-input w-full">{statuses.map(s => <option key={s}>{s}</option>)}</select></Field><Field name="progress-percent" label="Progress (%)"><Input id="progress-percent" name="progress" type="number" min={0} max={100} defaultValue={task.progress} required /></Field></div>
    <Field name="progress-note" label="Progress note"><Textarea id="progress-note" name="note" maxLength={10000} placeholder="What changed or what did you learn?" /></Field>
    <Field name="progress-next" label="Next action"><Input id="progress-next" name="next_action" maxLength={2000} defaultValue={task.next_action} /></Field>
    {['Blocked', 'Cancelled'].includes(status) && <Field name="progress-reason" label={status === 'Blocked' ? 'Blocker / support needed *' : 'Cancellation reason *'}><Textarea id="progress-reason" name="reason" required maxLength={2000} defaultValue={task.reason} /></Field>}
    {status === 'Blocked' && <label className="flex items-center gap-2 text-sm"><input name="critical" type="checkbox" defaultChecked={task.critical_blocker} />Critical blocker — alert authorised management immediately</label>}
    {status === 'Completed' && <><Field name="progress-outcome" label="Completion outcome *"><Textarea id="progress-outcome" name="outcome" required maxLength={10000} placeholder="What was delivered or achieved?" /></Field><p className="text-xs text-muted-foreground">Upload relevant evidence before completing. The completion date, outcome and files will be retained.</p></>}
    {mutation.error && <ErrorState error={mutation.error} />}<Button disabled={mutation.isPending}>Save progress</Button>
  </form>
}

function AssignmentForm({ task }: { task: Detail }) {
  const refresh = useRefresh(), navigate = useNavigate()
  const [owner, setOwner] = useState(task.owner_id), [contributors, setContributors] = useState(task.contributors.map(p => p.id))
  const mutation = useMutation({ mutationFn: (reason: string) => send(`/tasks/${task.id}/assignment`, { owner_id: owner, contributor_ids: contributors, reason, version: task.version }), onSuccess: () => { refresh(); toast.success('Assignment updated'); navigate('/tasks') } })
  return <details className="rounded-lg border p-4"><summary className="cursor-pointer text-sm font-semibold">Change owner or contributors</summary><form className="mt-4 space-y-4" onSubmit={e => { e.preventDefault(); mutation.mutate(String(new FormData(e.currentTarget).get('reason'))) }}>
    <PeopleFields knownPeople={task.contributors} link={task.organization_id ? `organization_id=${task.organization_id}` : `opportunity_id=${task.opportunity_id}`} owner={owner} setOwner={setOwner} contributors={contributors} setContributors={setContributors} />
    <Field name="assignment-reason" label="Reason for assignment change *"><Input id="assignment-reason" name="reason" required maxLength={2000} /></Field>{mutation.error && <ErrorState error={mutation.error} />}<Button disabled={mutation.isPending}>Save assignment</Button>
  </form></details>
}

function Deadlines({ task }: { task: Detail }) {
  const auth = useAuth(), refresh = useRefresh()
  const mutation = useMutation({ mutationFn: ({ path, body }: { path: string; body: unknown }) => send(`/tasks/${task.id}/deadlines${path}`, body), onSuccess: () => { refresh(); toast.success('Deadline request saved') } })
  const pending = task.deadlines.some(d => d.decision === 'Pending')
  return <section className="space-y-4"><h2 className="font-semibold">Deadline adjustments</h2><p className="text-sm">Original: {day(task.original_due_date)} · Current: {day(task.due_date)}</p>
    {!closed(task) && !pending && auth.can('tasks.update') && <form className="grid gap-3 rounded-lg border p-4 sm:grid-cols-2" onSubmit={e => { e.preventDefault(); const f = new FormData(e.currentTarget); mutation.mutate({ path: '', body: { version: task.version, requested_due_date: f.get('due'), reason: f.get('reason') } }) }}><Field name="deadline-date" label="Requested deadline *"><Input id="deadline-date" name="due" type="date" required /></Field><Field name="deadline-reason" label="Reason *"><Input id="deadline-reason" name="reason" required maxLength={2000} /></Field><p className="text-xs text-muted-foreground sm:col-span-2">The current deadline stays in force until a different authorised person approves.</p><Button disabled={mutation.isPending}>Request adjustment</Button></form>}
    {task.deadlines.map(d => <article key={d.id} className="space-y-2 rounded-lg border p-4 text-sm"><p className="font-medium">{d.decision} · {day(d.previous_due_date)} → {day(d.requested_due_date)}</p><p className="whitespace-pre-wrap">{d.reason}</p><p className="text-xs text-muted-foreground">Requested {stamp(d.created_at)}{d.decided_at && ` · Decided ${stamp(d.decided_at)}`}</p>{d.decision_note && <p>{d.decision_note}</p>}
      {d.decision === 'Pending' && !closed(task) && auth.can('tasks.deadline.approve') && d.requester_id !== auth.user?.id && <form className="flex flex-wrap items-end gap-3 border-t pt-3" onSubmit={e => { e.preventDefault(); const f = new FormData(e.currentTarget); mutation.mutate({ path: `/${d.id}/decision`, body: { version: task.version, decision: f.get('decision'), note: f.get('note') } }) }}><Field name={`decision-${d.id}`} label="Decision"><select id={`decision-${d.id}`} name="decision" className="select-input"><option>Approved</option><option>Rejected</option></select></Field><Field name={`decision-note-${d.id}`} label="Review note *"><Input id={`decision-note-${d.id}`} name="note" required maxLength={2000} /></Field><Button disabled={mutation.isPending}>Save decision</Button></form>}
      {d.decision === 'Pending' && d.requester_id === auth.user?.id && <p className="text-xs text-muted-foreground">Waiting for another authorised reviewer.</p>}
    </article>)}{mutation.error && <ErrorState error={mutation.error} />}
  </section>
}

function EvidenceFiles({ task }: { task: Detail }) {
  const auth = useAuth(), refresh = useRefresh()
  const [busy, setBusy] = useState(false), [error, setError] = useState(''), [progress, setProgress] = useState('')
  async function upload(files: FileList | null) {
    if (!files?.length) return
    setBusy(true); setError('')
    try {
      for (const [i, file] of Array.from(files).entries()) {
        if (file.size > 5 * 1024 * 1024) throw new Error(`${file.name}: each file must be no larger than 5 MB`)
        setProgress(`Uploading ${i + 1} of ${files.length}: ${file.name}`)
        await api(`/tasks/${task.id}/evidence?name=${encodeURIComponent(file.name)}`, { method: 'POST', body: file, headers: { 'Content-Type': 'application/octet-stream' } })
      }
      toast.success('Evidence uploaded')
    } catch (e) { setError(e instanceof Error ? e.message : 'Upload failed') }
    finally { setBusy(false); setProgress(''); refresh() }
  }
  return <section className="space-y-4"><h2 className="font-semibold">Attachments and evidence</h2><p className="text-sm text-muted-foreground">PDF, Office documents, text, CSV and images. Up to 5 MB per file and 50 MB per task. Files remain in the company database and require task access to download.</p>
    {!closed(task) && auth.can('tasks.evidence') && <Field name="task-files" label="Upload supporting files"><Input id="task-files" type="file" multiple disabled={busy} accept=".pdf,.docx,.xlsx,.pptx,.txt,.csv,.png,.jpg,.jpeg,.gif,.webp" onChange={e => { void upload(e.target.files); e.target.value = '' }} /></Field>}
    {busy && <p role="status" className="text-sm">{progress}</p>}{error && <p role="alert" className="text-sm text-destructive">{error}</p>}
    {!task.evidence.length && <p className="text-sm text-muted-foreground">No evidence attached yet.</p>}
    <ul className="divide-y">{task.evidence.map(file => <li key={file.id} className="flex flex-wrap justify-between gap-3 py-3"><a href={`/api/tasks/${task.id}/evidence/${file.id}`} className="text-sm font-medium text-primary underline">{file.name}</a><span className="text-xs text-muted-foreground">{Math.ceil(file.size / 1024)} KB · {stamp(file.created_at)}</span></li>)}</ul>
  </section>
}

function History({ id }: { id: string }) {
  const [page, setPage] = useState(1)
  const query = useQuery({ queryKey: ['tasks', id, 'history', page], queryFn: () => api<{ total: number; items: { id: string; action: string; actor: string; at: string; details: Record<string, unknown> }[] }>(`/tasks/${id}/history?page=${page}`) })
  if (query.isPending) return <Loading />
  if (query.error) return <ErrorState error={query.error} />
  return <section><h2 className="font-semibold">Activity history</h2><p className="mt-1 text-xs text-muted-foreground">Newest first. Saved events remain available after assignments or deadlines change.</p><ol className="mt-4 divide-y">{query.data.items.map(event => <li key={event.id} className="space-y-2 py-4"><div className="flex flex-wrap justify-between gap-2"><strong className="text-sm capitalize">{event.action.replaceAll('_', ' ')}</strong><span className="text-xs text-muted-foreground">{event.actor} · {stamp(event.at)}</span></div><dl className="grid gap-2 text-xs sm:grid-cols-2">{Object.entries(event.details).filter(([key, value]) => !key.endsWith('_id') && key !== 'contributors' && key !== 'previous' && value !== '' && value !== false).map(([key, value]) => <div key={key}><dt className="capitalize text-muted-foreground">{key.replaceAll('_', ' ')}</dt><dd className="whitespace-pre-wrap break-words">{typeof value === 'object' ? JSON.stringify(value) : String(value)}</dd></div>)}</dl></li>)}</ol><div className="flex justify-between border-t pt-4"><Button variant="outline" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</Button><span className="text-xs">Page {page} · {query.data.total} events</span><Button variant="outline" disabled={page * 30 >= query.data.total} onClick={() => setPage(page + 1)}>Next</Button></div></section>
}

export function TaskDetail() {
  const { id } = useParams(), auth = useAuth()
  const [tab, setTab] = useState('Overview')
  const query = useQuery({ queryKey: ['tasks', id], queryFn: () => api<Detail>(`/tasks/${id}`) })
  if (query.isPending) return <Loading />
  if (query.error) return <ErrorState error={query.error} retry={() => { void query.refetch() }} />
  const task = query.data
  return <><Link to="/tasks" className="mb-4 inline-block text-xs text-primary hover:underline">← All tasks</Link><PageHeader eyebrow="Task management" title={task.title} description={`Accountable owner: ${task.owner}`} /><div className="mb-5 flex flex-wrap items-center gap-3"><Status task={task} /><span className="text-sm">{task.priority} priority</span><span className={`text-sm ${task.overdue ? 'text-red-700' : ''}`}>Due {day(task.due_date)}</span><span className="text-sm text-muted-foreground">{task.progress}% complete</span></div>
    <section className="panel"><nav aria-label="Task sections" className="flex flex-wrap gap-1 border-b p-3">{['Overview', 'Progress and notes', 'Attachments and evidence', 'Activity history'].map(name => <Button key={name} variant={tab === name ? 'default' : 'ghost'} size="sm" aria-pressed={tab === name} onClick={() => setTab(name)}>{name}</Button>)}</nav><div className="space-y-6 p-5 sm:p-7">
      {tab === 'Overview' && <><div className="grid gap-6 md:grid-cols-2"><div><h2 className="font-semibold">Expected result</h2><p className="mt-2 whitespace-pre-wrap text-sm">{task.description}</p><p className="mt-4 text-sm">Linked record: <Link className="text-primary underline" to={task.organization_id ? `/organizations/${task.organization_id}` : `/opportunities/${task.opportunity_id}`}>{task.linked_name}</Link></p></div><dl className="space-y-3 text-sm"><div><dt className="text-xs text-muted-foreground">Contributors</dt><dd>{task.contributors.map(p => p.name).join(', ') || 'No contributors'}</dd></div><div><dt className="text-xs text-muted-foreground">Assigned</dt><dd>{stamp(task.assigned_at)}</dd></div><div><dt className="text-xs text-muted-foreground">Next action</dt><dd className="whitespace-pre-wrap">{task.next_action || 'No next action recorded'}</dd></div></dl></div>
        {task.reason && <div className="rounded-lg bg-amber-50 p-4 text-sm"><h2 className="font-semibold">{task.status === 'Cancelled' ? 'Cancellation reason' : 'Blocker'}</h2><p className="mt-1 whitespace-pre-wrap">{task.reason}</p></div>}
        {task.completed_at && <div className="rounded-lg bg-emerald-50 p-4 text-sm"><h2 className="font-semibold">Completed {stamp(task.completed_at)}</h2><p className="mt-1 whitespace-pre-wrap">{task.outcome}</p></div>}
        {!closed(task) && auth.can('tasks.assign') && <AssignmentForm key={task.version} task={task} />}<Deadlines key={`deadlines-${task.version}`} task={task} /></>}
      {tab === 'Progress and notes' && <><h2 className="font-semibold">Progress and notes</h2>{!closed(task) && auth.can('tasks.update') ? <ProgressForm key={task.version} task={task} /> : <p className="text-sm text-muted-foreground">{closed(task) ? 'This task is closed. Its outcome and evidence are retained.' : 'You have read-only access to this task.'}</p>}<History id={task.id} /></>}
      {tab === 'Attachments and evidence' && <EvidenceFiles task={task} />}
      {tab === 'Activity history' && <History id={task.id} />}
    </div></section>
  </>
}

export function LinkedTasks({ kind, id }: { kind: 'organization' | 'opportunity'; id: string }) {
  const auth = useAuth()
  const query = useQuery({ queryKey: ['tasks', 'linked', kind, id], queryFn: () => api<TaskList>(`/tasks?${kind}_id=${id}&page_size=5`), enabled: auth.can('tasks.read') })
  if (!auth.can('tasks.read')) return null
  return <section className="panel my-5 space-y-3 p-5"><div className="flex flex-wrap items-center justify-between gap-3"><h2 className="font-semibold">Accountable tasks</h2>{auth.can('tasks.create') && <Button size="sm" asChild><Link to={`/tasks/new?${kind}_id=${id}`}>Create linked task</Link></Button>}</div>{query.isPending ? <Loading /> : query.error ? <ErrorState error={query.error} /> : query.data.items.length ? <ul className="divide-y">{query.data.items.map(t => <li key={t.id} className="flex flex-wrap items-center justify-between gap-2 py-2"><Link to={`/tasks/${t.id}`} className="text-sm text-primary underline">{t.title}</Link><Status task={t} /></li>)}</ul> : <p className="text-sm text-muted-foreground">No central tasks linked yet.</p>}<Link to="/tasks" className="text-xs text-primary underline">Open task management</Link></section>
}
