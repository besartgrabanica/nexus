import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Eye, LayoutTemplate, Pencil, Plus, Trash2 } from 'lucide-react'
import api from '@/lib/api'
import { PageHeader, type Crumb } from '@/components/layout/PageHeader'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { Dialog } from '@/components/ui/Dialog'
import { Input, Select } from '@/components/ui/Input'
import { MarkdownEditor } from '@/components/wiki/MarkdownEditor'
import { templateScopeLabel } from '@/components/wiki/TemplateChooser'
import { WikiMarkdown } from '@/components/wiki/WikiMarkdown'
import { useUnsavedGuard } from '@/hooks/useUnsavedGuard'
import { useWikiSpaces, useWikiTemplate, useWikiTemplates } from '@/hooks/useWiki'
import { useCanManageTemplates } from '@/hooks/useWikiTemplatesAccess'
import { apiErrorDetail, apiErrorStatus, findSpace, scopeOfPage, scopeParams, spaceLabel, spacePath, templatesPath } from '@/lib/wiki'
import { isAdministrator } from '@/lib/roles'
import { formatDate } from '@/lib/utils'
import { useAuthStore } from '@/store/auth'
import { toast } from '@/store/toast'
import type { ScopeRef, ScopeType, WikiTemplate, WikiTemplateSummary } from '@/types'

const SCOPE_TYPES: ScopeType[] = ['department', 'project', 'division']

/** The space the templates screens were opened from (`?type=&id=`), if any. */
function useScopeFromQuery(): ScopeRef | null {
  const [searchParams] = useSearchParams()
  const type = searchParams.get('type') as ScopeType | null
  const id = searchParams.get('id')
  return type && id && SCOPE_TYPES.includes(type) ? { type, id } : null
}

function useCrumbs(scope: ScopeRef | null): { crumbs: Crumb[]; spaceName: string | null } {
  const { data: spaces = [] } = useWikiSpaces()
  const space = findSpace(spaces, scope)
  const spaceName = space ? spaceLabel(space) : null
  return {
    spaceName,
    crumbs: [{ label: 'Wiki', to: '/wiki' }, ...(scope && space ? [{ label: spaceLabel(space), to: spacePath(scope) }] : [])],
  }
}

function TemplatePreviewDialog({ template, onClose }: { template: WikiTemplateSummary | null; onClose: () => void }) {
  const { data, isLoading } = useWikiTemplate(template?.id)
  return (
    <Dialog open={template !== null} onClose={onClose} title={template ? `Template “${template.name}”` : ''} className="max-w-3xl">
      <div className="max-h-[70vh] overflow-y-auto">
        {isLoading || !data ? (
          <p className="empty-state">Loading…</p>
        ) : data.content.trim() ? (
          <WikiMarkdown content={data.content} />
        ) : (
          <p className="text-sm text-muted-foreground italic">This template is empty.</p>
        )}
      </div>
    </Dialog>
  )
}

/**
 * Page templates: the company-wide ones (kept by Administrators) and, when
 * opened from a space, that space's own (kept by its Managers).
 */
export function WikiTemplatesPage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const scope = useScopeFromQuery()
  const administrator = isAdministrator(useAuthStore((s) => s.user))
  const { crumbs, spaceName } = useCrumbs(scope)
  const { data: templates = [], isLoading, error } = useWikiTemplates(scope)
  const canManageHere = useCanManageTemplates(scope)
  const canCreate = scope ? canManageHere : administrator
  const [preview, setPreview] = useState<WikiTemplateSummary | null>(null)
  const [deleting, setDeleting] = useState<WikiTemplateSummary | null>(null)

  const deleteMutation = useMutation({
    mutationFn: async (id: string) => api.delete(`/wiki/templates/${id}`),
    onSuccess: () => {
      toast('Template deleted')
      setDeleting(null)
      queryClient.invalidateQueries({ queryKey: ['wiki', 'templates'] })
    },
    onError: (err) => {
      setDeleting(null)
      toast(apiErrorDetail(err, 'Could not delete the template'), 'destructive')
    },
  })

  const query = scope ? `?type=${scope.type}&id=${scope.id}` : ''

  return (
    <div>
      <PageHeader
        title="Page templates"
        parents={crumbs}
        actions={
          canCreate && (
            <Button onClick={() => navigate(`/wiki/templates/new${query}`)}>
              <Plus className="w-4 h-4" /> New template
            </Button>
          )
        }
      />
      <p className="page-lead">
        A template gives a new page a head start: headings and text that are already in place. People choose one when they
        create a page.{' '}
        {scope
          ? `Shown here are the company-wide templates and the ones made for ${spaceName ?? 'this space'}.`
          : 'Shown here are the company-wide templates, offered in every space.'}
      </p>

      <Card>
        {isLoading ? (
          <div className="empty-state">Loading…</div>
        ) : error ? (
          <div className="empty-state">
            {apiErrorStatus(error) === 403 ? 'You don’t have access to the templates of this space.' : 'The templates can’t be shown right now.'}
          </div>
        ) : templates.length === 0 ? (
          <div className="empty-state">
            <LayoutTemplate className="w-8 h-8 mx-auto mb-2 opacity-60" aria-hidden />
            There are no templates yet.{canCreate && ' Create the first one with “New template”.'}
          </div>
        ) : (
          <div className="table-responsive">
            <table className="data-table" data-testid="templates-table">
              <thead>
                <tr>
                  <th>Template</th>
                  <th>Offered in</th>
                  <th>Last changed</th>
                  <th className="text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {templates.map((template) => (
                  <tr key={template.id}>
                    <td>
                      <div className="font-semibold text-heading">{template.name}</div>
                      {template.description && <div className="text-xs text-muted-foreground">{template.description}</div>}
                    </td>
                    <td>
                      <span className="tag-chip">{template.scope === 'global' ? 'Company-wide' : (spaceName ?? 'This space')}</span>
                    </td>
                    <td className="whitespace-nowrap">
                      {formatDate(template.updated_at)}
                      <div className="text-xs text-muted-foreground">{template.updated_by}</div>
                    </td>
                    <td className="text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <Button size="sm" variant="outline" onClick={() => setPreview(template)}>
                          <Eye className="w-3.5 h-3.5" /> Preview
                        </Button>
                        {template.can_manage && (
                          <>
                            <Button size="sm" variant="outline" onClick={() => navigate(`/wiki/templates/${template.id}/edit${query}`)}>
                              <Pencil className="w-3.5 h-3.5" /> Edit
                            </Button>
                            <Button
                              size="sm"
                              variant="ghost"
                              className="hover:text-destructive"
                              onClick={() => setDeleting(template)}
                              aria-label={`Delete template ${template.name}`}
                            >
                              <Trash2 className="w-3.5 h-3.5" /> Delete
                            </Button>
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <TemplatePreviewDialog template={preview} onClose={() => setPreview(null)} />

      <Dialog open={deleting !== null} onClose={() => setDeleting(null)} title="Delete this template?">
        <p className="text-sm text-foreground">
          “{deleting?.name}” will no longer be offered for new pages. Pages that were already made from it stay as they are.
        </p>
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setDeleting(null)}>
            Cancel
          </Button>
          <Button variant="destructive" onClick={() => deleting && deleteMutation.mutate(deleting.id)} loading={deleteMutation.isPending}>
            Delete template
          </Button>
        </div>
      </Dialog>
    </div>
  )
}

/** Create a template (/wiki/templates/new) or change one (/wiki/templates/:id/edit),
 * with the same editor as wiki pages. */
export function WikiTemplateEditPage() {
  const { templateId } = useParams<{ templateId: string }>()
  const isNew = !templateId
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const queryScope = useScopeFromQuery()
  const administrator = isAdministrator(useAuthStore((s) => s.user))
  const { data: existing, isLoading, error } = useWikiTemplate(templateId)
  const { crumbs, spaceName } = useCrumbs(queryScope)

  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [content, setContent] = useState('')
  // New templates opened from a space belong to it, unless an Administrator makes them company-wide.
  const [companyWide, setCompanyWide] = useState(!queryScope)
  const [original, setOriginal] = useState({ name: '', description: '', content: '' })
  const loadedFor = useRef<string | null>(null)

  useEffect(() => {
    if (!existing || loadedFor.current === existing.id) return
    loadedFor.current = existing.id
    setName(existing.name)
    setDescription(existing.description)
    setContent(existing.content)
    setOriginal({ name: existing.name, description: existing.description, content: existing.content })
  }, [existing])

  const dirty = name !== original.name || description !== original.description || content !== original.content
  useUnsavedGuard(dirty)

  const listPath = templatesPath(queryScope)
  const templateScope: ScopeRef | null = existing ? (existing.scope === 'unit' ? scopeOfPage(existing) : null) : companyWide ? null : queryScope

  const saveMutation = useMutation({
    mutationFn: async () => {
      const fields = { name: name.trim(), description: description.trim(), content }
      if (isNew) {
        return (await api.post<WikiTemplate>('/wiki/templates', { ...fields, ...(templateScope ? scopeParams(templateScope) : {}) })).data
      }
      return (await api.patch<WikiTemplate>(`/wiki/templates/${templateId}`, fields)).data
    },
    onSuccess: (saved) => {
      setOriginal({ name, description, content })
      queryClient.setQueryData(['wiki', 'template', saved.id], saved)
      queryClient.invalidateQueries({ queryKey: ['wiki', 'templates'] })
      toast(isNew ? 'Template created' : 'Template saved')
      navigate(listPath)
    },
    onError: (err) => toast(apiErrorDetail(err, 'Could not save the template'), 'destructive'),
  })

  function save() {
    if (!name.trim() || saveMutation.isPending) return
    saveMutation.mutate()
  }

  function cancel() {
    if (dirty && !window.confirm('Discard your changes to this template?')) return
    setOriginal({ name, description, content })
    navigate(listPath)
  }

  const title = isNew ? 'New template' : 'Edit template'
  const parents = [...crumbs, { label: 'Page templates', to: listPath }]

  const blocked = (() => {
    if (isNew) {
      if (!queryScope && !administrator) return 'Company-wide templates are kept by Administrators. Open the templates of a space to add one there.'
      return null
    }
    if (error) return 'This template doesn’t exist, or you don’t have access to it.'
    if (existing && !existing.can_manage) return 'You can use this template, but not change it.'
    return null
  })()

  if (blocked) {
    return (
      <div>
        <PageHeader title={title} parents={parents} />
        <Card className="empty-state">
          {blocked}{' '}
          <Link to={listPath} className="text-primary underline">
            Back to the templates
          </Link>
        </Card>
      </div>
    )
  }
  if (!isNew && (isLoading || !existing)) {
    return (
      <div className="text-sm text-muted-foreground">
        <PageHeader title={title} parents={parents} />
        Loading…
      </div>
    )
  }

  return (
    <div>
      <PageHeader
        title={title}
        parents={parents}
        actions={
          <>
            <Button variant="outline" onClick={cancel}>
              Cancel
            </Button>
            <Button onClick={save} loading={saveMutation.isPending} disabled={!name.trim()}>
              {isNew ? 'Create template' : 'Save'}
            </Button>
          </>
        }
      />

      <div className="grid grid-cols-1 md:grid-cols-12 gap-3 mb-3">
        <div className="md:col-span-4">
          <label className="form-label" htmlFor="template-name">
            Name
          </label>
          <Input
            id="template-name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={200}
            autoFocus={isNew}
            placeholder="e.g. Meeting notes"
          />
        </div>
        <div className="md:col-span-5">
          <label className="form-label" htmlFor="template-description">
            What it is for <span className="font-normal text-muted-foreground">(shown when choosing)</span>
          </label>
          <Input
            id="template-description"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            maxLength={500}
            placeholder="e.g. Agenda, decisions and action points of a meeting"
          />
        </div>
        <div className="md:col-span-3">
          <label className="form-label" htmlFor="template-scope">
            Offered in
          </label>
          {isNew && administrator && queryScope ? (
            <Select id="template-scope" value={companyWide ? 'global' : 'unit'} onChange={(e) => setCompanyWide(e.target.value === 'global')}>
              <option value="unit">{spaceName ?? 'This space'} only</option>
              <option value="global">Every space (company-wide)</option>
            </Select>
          ) : (
            <p id="template-scope" className="h-8 flex items-center text-sm text-foreground">
              {existing
                ? existing.scope === 'global'
                  ? 'Every space (company-wide)'
                  : `${spaceName ?? templateScopeLabel(existing)} only`
                : companyWide
                  ? 'Every space (company-wide)'
                  : `${spaceName ?? 'This space'} only`}
            </p>
          )}
        </div>
      </div>

      <MarkdownEditor value={content} onChange={setContent} onSave={save} scope={templateScope ?? queryScope} heightClass="h-[calc(100vh-216px)]" />
    </div>
  )
}
