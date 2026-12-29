import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ErrorState, Loading } from '@/components/shared'
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '@/components/ui/dialog'

type Task = { id: string; title: string }
type Evidence = { id: string; name: string; size: number }

export function DocumentPicker({ open, onClose, linked, onLink, busy, error }: { open: boolean; onClose: () => void; linked: string[]; onLink: (id: string) => void; busy: boolean; error: string }) {
  const [search, setSearch] = useState(''), [q, setQ] = useState(''), [page, setPage] = useState(1), [task, setTask] = useState<Task | null>(null)
  useEffect(() => { const timer = setTimeout(() => { setQ(search); setPage(1) }, 250); return () => clearTimeout(timer) }, [search])
  const tasks = useQuery({ queryKey: ['daily-report-documents', q, page], queryFn: () => api<{ items: Task[]; total: number }>(`/tasks?q=${encodeURIComponent(q)}&page=${page}`), enabled: open && !task })
  const evidence = useQuery({ queryKey: ['daily-report-documents', task?.id], queryFn: () => api<{ evidence: Evidence[] }>(`/tasks/${task!.id}`), enabled: open && !!task })
  return <Dialog open={open} onOpenChange={value => { if (!value && !busy) onClose() }}><DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-xl" showCloseButton={!busy}><DialogTitle>Link existing task evidence</DialogTitle><DialogDescription>Find an accessible task and choose a document. The existing file is linked without uploading another copy.</DialogDescription>
    {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
    {!task ? <><Input aria-label="Search tasks for documents" placeholder="Search task titles" value={search} disabled={busy} onChange={e => setSearch(e.target.value)} />{tasks.isPending ? <Loading /> : tasks.error ? <ErrorState error={tasks.error} /> : <><ul className="divide-y">{tasks.data.items.map(item => <li key={item.id}><button type="button" className="w-full rounded-lg px-2 py-3 text-left text-sm font-medium hover:bg-slate-50" onClick={() => setTask(item)}>{item.title}</button></li>)}</ul>{!tasks.data.items.length && <p className="text-sm text-muted-foreground">No accessible tasks found.</p>}<div className="flex justify-between"><Button variant="outline" size="sm" disabled={page === 1} onClick={() => setPage(page-1)}>Previous tasks</Button><Button variant="outline" size="sm" disabled={page*20 >= tasks.data.total} onClick={() => setPage(page+1)}>More tasks</Button></div></>}</> : <><Button variant="ghost" disabled={busy} onClick={() => setTask(null)}>Back to tasks</Button><h3 className="break-words font-medium">{task.title}</h3>{evidence.isPending ? <Loading /> : evidence.error ? <ErrorState error={evidence.error} /> : evidence.data.evidence.length ? <ul className="divide-y">{evidence.data.evidence.map(file => <li key={file.id} className="flex flex-wrap items-center justify-between gap-3 py-3"><span className="min-w-0 break-words text-sm">{file.name}<small className="block text-muted-foreground">{Math.ceil(file.size / 1024)} KB</small></span><Button size="sm" variant="outline" aria-label={`Link ${file.name}`} disabled={busy || linked.includes(file.id)} onClick={() => onLink(file.id)}>{linked.includes(file.id) ? 'Already linked' : 'Link document'}</Button></li>)}</ul> : <p className="text-sm text-muted-foreground">This task has no supporting documents.</p>}</>}
  </DialogContent></Dialog>
}
