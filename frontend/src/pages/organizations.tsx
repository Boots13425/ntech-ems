import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { ArrowRight, Building2, ChevronLeft, ChevronRight, Handshake, MapPin, Plus, Search, UsersRound, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { EmptyState, ErrorState, Loading, PageHeader } from '@/components/shared'
import { OrganizationForm } from '@/features/organizations/organization-form'
import { useAuth } from '@/features/auth/auth-context'
import { api } from '@/lib/api'
import { initials } from '@/lib/utils'
import type { Classification, Organization, Page } from '@/types'

export function ClassBadges({ values }: { values: Classification[] }) { return <div className="flex flex-wrap gap-1.5">{values.map(value => <Badge variant="outline" key={value} className={`class-${value} rounded-md px-2 py-0.5 text-[9px] font-medium capitalize`}>{value}</Badge>)}</div> }
export default function OrganizationsPage({ classification }: { classification?: Classification }) {
  const auth = useAuth()
  const [params, setParams] = useSearchParams()
  const [creating, setCreating] = useState(false)
  const [search, setSearch] = useState(params.get('q') || '')
  const q = params.get('q') || ''
  const selectedClass = classification || params.get('classification') || ''
  const country = params.get('country') || ''
  const industry = params.get('industry') || ''
  const industryReview = params.get('industry_review') === 'true'
  const page = Math.max(1, Number(params.get('page')) || 1)
  const sort = params.get('sort') === 'name' ? 'name' : 'recent'
  function update(key: string, value: string) { const next = new URLSearchParams(params); if (value) next.set(key, value); else next.delete(key); next.delete('page'); setParams(next) }
  useEffect(() => { setSearch(q) }, [q])
  useEffect(() => {
    if (search.trim() === q) return
    const timer = window.setTimeout(() => {
      setParams(current => {
        const next = new URLSearchParams(current)
        if (search.trim()) next.set('q', search.trim()); else next.delete('q')
        next.delete('page')
        return next
      }, { replace: true })
    }, 300)
    return () => window.clearTimeout(timer)
  }, [search, q, setParams])
  useEffect(() => { if (params.get('new') && auth.can('organizations.create')) { setCreating(true); const next = new URLSearchParams(params); next.delete('new'); setParams(next, { replace: true }) } }, [params, setParams, auth])
  const queryString = new URLSearchParams({ q, page: String(page), page_size: '12', sort, ...(selectedClass ? { classification: selectedClass } : {}), ...(country ? { country } : {}), ...(industry ? { industry } : {}), ...(industryReview ? { industry_review: 'true' } : {}) })
  const query = useQuery({ queryKey: ['organizations', queryString.toString()], queryFn: () => api<Page<Organization>>(`/organizations?${queryString}`), placeholderData: keepPreviousData })
  const filters = useQuery({ queryKey: ['organization-filters'], queryFn: () => api<{ countries: string[]; industries: string[]; industry_options: string[] }>('/organizations/filters') })
  const title = classification === 'partner' ? 'Partners' : classification === 'customer' ? 'Customers' : 'Organizations'
  const Icon = classification === 'partner' ? Handshake : classification === 'customer' ? UsersRound : Building2
  const filtered = q || (!classification && selectedClass) || country || industry || industryReview
  return <><PageHeader eyebrow="Relationships" title={title} description={classification === 'partner' ? 'Your technology partners and the relationships behind your delivery ecosystem.' : classification === 'customer' ? 'A shared view of the organizations you serve.' : 'One directory for your prospects, customers, partners, and suppliers.'} action={auth.can('organizations.create') ? <Button onClick={() => setCreating(true)} className="shrink-0"><Plus className="size-4" />Add {classification || 'organization'}</Button> : undefined} />
    {classification && <div className="mb-5 flex items-start gap-3 rounded-lg border border-blue-100 bg-blue-50/60 px-4 py-3"><Icon className="mt-0.5 size-4 shrink-0 text-primary" /><p className="text-xs leading-5 text-slate-600">This view uses your shared organization directory. Detailed {classification === 'partner' ? 'capabilities, agreements, and partner intelligence' : 'requirements and account management'} will be added in a later phase.</p></div>}
    <section className="panel"><div className="flex flex-wrap items-center gap-3 border-b p-4 sm:px-5"><form role="search" className="flex h-10 min-w-[180px] flex-1 items-center gap-2 rounded-lg border bg-white px-3 sm:max-w-xs" onSubmit={event => { event.preventDefault(); update('q', search) }}><Search className="size-4 shrink-0 text-slate-400" /><input aria-label={`Search ${title.toLowerCase()}`} maxLength={180} title="Search by name, industry, specialty, notes, location, email, phone, or website" value={search} onChange={e => setSearch(e.target.value)} placeholder="Search names or keywords..." className="min-w-0 flex-1 bg-transparent text-xs outline-none" /></form>
    {!classification && <select aria-label="Filter by classification" className="select-input w-auto min-w-[130px] text-xs" value={selectedClass} onChange={e => update('classification', e.target.value)}><option value="">All relationships</option>{['prospect', 'customer', 'partner', 'supplier'].map(c => <option key={c} value={c}>{c[0].toUpperCase() + c.slice(1)}</option>)}</select>}
    <select aria-label="Filter by country" className="select-input w-auto min-w-[110px] text-xs" value={country} onChange={e => update('country', e.target.value)}><option value="">All countries</option>{filters.data?.countries.map(c => <option key={c}>{c}</option>)}</select>
    {filters.data && <select aria-label="Filter by industry" className="select-input w-auto max-w-44 text-xs" value={industry} onChange={e => update('industry', e.target.value)}><option value="">All industries</option>{Array.from(new Set([...filters.data.industry_options, ...filters.data.industries])).map(c => <option key={c}>{c}</option>)}</select>}
    <label className="flex items-center gap-2 text-xs"><input type="checkbox" checked={industryReview} onChange={e => update('industry_review', e.target.checked ? 'true' : '')} />Needs industry review</label>
    <div className="ml-auto"><select aria-label="Sort organizations" className="select-input w-auto text-xs" value={sort} onChange={e => update('sort', e.target.value)}><option value="recent">Newest first</option><option value="name">Name A–Z</option></select></div></div>
    <p role="status" aria-live="polite" className="border-b px-5 py-2 text-xs text-muted-foreground">{search.trim() !== q || query.isFetching ? 'Searching...' : query.data ? `${query.data.total} organizations found` : 'Search by name or keywords, such as security or technology.'}</p>
    {filtered && <div className="flex items-center justify-between border-b bg-slate-50/60 px-5 py-2.5 text-xs text-muted-foreground"><span>Showing filtered results</span><button className="flex items-center gap-1 hover:text-primary" onClick={() => { setSearch(''); setParams({}) }}><X className="size-3" />Clear filters</button></div>}
    {query.isPending ? <Loading label={`Loading ${title.toLowerCase()}…`} /> : query.error ? <div className="p-5"><ErrorState error={query.error} retry={() => { void query.refetch() }} /></div> : !query.data.items.length ? <EmptyState icon={Icon} title={filtered ? 'No matching organizations' : `No ${title.toLowerCase()} yet`} description={filtered ? 'Try another search or clear your filters to see more relationships.' : 'Create a real organization record to start building your shared directory. Your saved relationships will appear here.'} action={!filtered && auth.can('organizations.create') ? <Button onClick={() => setCreating(true)} size="sm"><Plus className="size-4" />Add your first {classification || 'organization'}</Button> : undefined} /> : <>
      <div className="hidden md:block"><table className="w-full table-fixed text-left"><thead className="table-head"><tr><th className="w-[35%] px-5 py-3.5">Organization</th><th className="w-[24%] px-4 py-3.5">Relationship</th><th className="w-[23%] px-4 py-3.5">Location</th><th className="w-[13%] px-4 py-3.5">Contacts</th><th className="w-[5%]"><span className="sr-only">View</span></th></tr></thead><tbody className="divide-y">{query.data.items.map(org => <tr key={org.id} className="group hover:bg-slate-50/70"><td className="px-5 py-4"><div className="flex min-w-0 items-center gap-3"><span className="flex size-10 shrink-0 items-center justify-center rounded-lg border bg-slate-50 text-[11px] font-semibold text-slate-500">{initials(org.name)}</span><div className="min-w-0"><Link className="block truncate text-xs font-semibold hover:text-primary hover:underline" to={`/organizations/${org.id}`}>{org.name}</Link><p className="mt-1 truncate text-[10px] text-muted-foreground">{org.industry || 'Industry not specified'}</p></div></div></td><td className="px-4 py-4"><ClassBadges values={org.classifications} /></td><td className="px-4 py-4"><p className="truncate text-xs text-slate-600">{org.country}</p>{org.city && <p className="mt-1 truncate text-[10px] text-muted-foreground">{org.city}</p>}</td><td className="px-4 py-4 text-xs text-muted-foreground">{org.contact_count}</td><td className="pr-4"><Link to={`/organizations/${org.id}`} aria-label={`View ${org.name}`} className="text-slate-300 hover:text-primary"><ArrowRight className="size-4" /></Link></td></tr>)}</tbody></table></div>
      <div className="divide-y md:hidden">{query.data.items.map(org => <Link key={org.id} to={`/organizations/${org.id}`} className="block p-5 hover:bg-slate-50"><div className="mb-3 flex items-center justify-between gap-3"><h2 className="min-w-0 truncate text-sm font-semibold">{org.name}</h2><ArrowRight className="size-4 shrink-0 text-slate-400" /></div><ClassBadges values={org.classifications} /><p className="mt-3 flex items-center gap-1.5 text-xs text-muted-foreground"><MapPin className="size-3" />{[org.city, org.country].filter(Boolean).join(', ')} · {org.contact_count} contacts</p></Link>)}</div>
    </>}
    {query.data && query.data.total > 0 && <div className="flex items-center justify-between gap-3 border-t px-5 py-4"><p className="text-[11px] text-muted-foreground">{(page - 1) * 12 + 1}–{Math.min(page * 12, query.data.total)} of {query.data.total} organizations</p><div className="flex items-center gap-2"><Button size="icon" variant="outline" aria-label="Previous page" disabled={page === 1 || query.isPlaceholderData} onClick={() => { const next = new URLSearchParams(params); next.set('page', String(page - 1)); setParams(next) }}><ChevronLeft className="size-4" /></Button><Button size="icon" variant="outline" aria-label="Next page" disabled={page * 12 >= query.data.total || query.isPlaceholderData} onClick={() => { const next = new URLSearchParams(params); next.set('page', String(page + 1)); setParams(next) }}><ChevronRight className="size-4" /></Button></div></div>}
    </section>{creating && <OrganizationForm classification={classification} onClose={() => setCreating(false)} />}
  </>
}
