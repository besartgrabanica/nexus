import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Lock, Trash2, UserPlus, Users, Users2, X } from 'lucide-react'
import api from '@/lib/api'
import { useItemAccess } from '@/hooks/useAccess'
import { useTeams } from '@/hooks/useTeams'
import { useAuthStore } from '@/store/auth'
import { UserPicker } from '@/components/shared/UserPicker'
import { Alert } from '@/components/ui/Alert'
import { Badge, ROLE_VARIANT } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { Select } from '@/components/ui/Input'
import { Switch } from '@/components/ui/Switch'
import { KIND_NOUN, apiErrorMessage, apiStatus, capitalize, describeOwnAccess } from '@/lib/access'
import { ROLES, ROLE_HINT, ROLE_LABEL, isAdministrator, isAuditor } from '@/lib/roles'
import { cn } from '@/lib/utils'
import { toast } from '@/store/toast'
import type { AccessGrant, AccessKind, GrantRole, ItemAccess, UserSearchResult } from '@/types'

/** Small lock shown next to the name of a restricted folder, file or page. */
export function RestrictedBadge({ kind, className, label = false }: { kind: AccessKind; className?: string; label?: boolean }) {
  const title = `Restricted — only the people listed on this ${KIND_NOUN[kind]} can get in`
  if (label) {
    return (
      <span className={cn('tag-chip inline-flex items-center gap-1 align-middle', className)} title={title}>
        <Lock className="w-3 h-3" aria-hidden /> Restricted
      </span>
    )
  }
  return (
    <span className={cn('inline-flex align-middle text-muted-foreground', className)} title={title}>
      <Lock className="w-3.5 h-3.5" aria-hidden />
      <span className="sr-only">Restricted</span>
    </span>
  )
}

/**
 * The one place that answers "who can get into this folder / file / wiki
 * page": where access comes from, whether the item is restricted, the people
 * and teams listed on it, and what the viewer themselves may do. Editable for
 * people who manage the item (its Managers, and Administrators), read-only
 * for everyone else.
 */
export function AccessPanel({ kind, id }: { kind: AccessKind; id: string }) {
  const queryClient = useQueryClient()
  const currentUser = useAuthStore((s) => s.user)
  const { data: access, isLoading, error } = useItemAccess(kind, id)
  const noun = KIND_NOUN[kind]

  const [confirmRestrict, setConfirmRestrict] = useState<boolean | null>(null)
  const [removing, setRemoving] = useState<string | null>(null)

  /** Every write answers with the new state of the list, so show that at
   * once, then refresh the lists that display lock icons or depend on access. */
  function applied(next: ItemAccess) {
    queryClient.setQueryData(['access', kind, id], next)
    if (kind === 'folder') {
      queryClient.invalidateQueries({ queryKey: ['folders-all'] })
      queryClient.invalidateQueries({ queryKey: ['folders'] })
      queryClient.invalidateQueries({ queryKey: ['folder', id] })
    }
    if (kind !== 'page') {
      queryClient.invalidateQueries({ queryKey: ['documents'] })
      queryClient.invalidateQueries({ queryKey: ['document'] })
    } else {
      queryClient.invalidateQueries({ queryKey: ['wiki'] })
    }
    queryClient.invalidateQueries({ queryKey: ['shared-with-me'] })
  }

  const restrictMutation = useMutation({
    mutationFn: async (restricted: boolean) =>
      (await api.put<ItemAccess>(`/access/${kind}/${id}/restricted`, { restricted })).data,
    onSuccess: (next) => {
      applied(next)
      setConfirmRestrict(null)
      toast(
        next.restricted
          ? `Restricted — only the people listed can get into this ${noun} now`
          : `Opened up — everyone with access to ${next.inherits_from} can get in again`,
      )
    },
    onError: (err) => toast(apiErrorMessage(err, 'Could not change this — check your permissions.'), 'destructive'),
  })

  const updateMutation = useMutation({
    mutationFn: async ({ grant, change }: { grant: AccessGrant; change: { role?: GrantRole; can_download?: boolean } }) =>
      (await api.patch<ItemAccess>(`/access/${kind}/${id}/grants/${grant.id}`, change)).data,
    onSuccess: (next, { grant, change }) => {
      applied(next)
      if (change.role) toast(`${grant.principal_name} is now ${ROLE_LABEL[change.role]} here`)
      else toast(`${grant.principal_name} ${change.can_download ? 'may download now' : 'can no longer download'}`)
    },
    onError: (err) => toast(apiErrorMessage(err, 'Could not change this — check your permissions.'), 'destructive'),
  })

  const removeMutation = useMutation({
    mutationFn: async (grant: AccessGrant) => (await api.delete<ItemAccess>(`/access/${kind}/${id}/grants/${grant.id}`)).data,
    onSuccess: (next, grant) => {
      applied(next)
      setRemoving(null)
      toast(`${grant.principal_name} was removed from the list`)
    },
    onError: (err) => toast(apiErrorMessage(err, 'Could not remove — check your permissions.'), 'destructive'),
  })

  if (isLoading) return <div className="empty-state">Loading…</div>
  if (error || !access) {
    return (
      <Alert variant="warning">
        {apiStatus(error) === 403
          ? `You don’t have access to this ${noun}, so you can’t see who else does.`
          : `Could not load who has access to this ${noun}.`}
      </Alert>
    )
  }

  const canManage = access.can_manage
  const ownAccess = describeOwnAccess(access.my_role, access.my_can_download)
  const source = access.inherits_from
  const inside = kind === 'folder' ? ' and everything in it' : kind === 'page' ? ' and its sub-pages' : ''

  return (
    <div className="space-y-4 text-sm">
      <p className="text-muted-foreground" data-testid="own-access">
        {ownAccess ??
          (isAdministrator(currentUser)
            ? `As an Administrator you decide who has access to this ${noun}, but you can’t open it yourself.`
            : isAuditor(currentUser)
              ? `As an Auditor you can read this ${noun}, but you can’t change anything.`
              : `You have no role on this ${noun}.`)}
        {!canManage && ownAccess && <> · Only Managers can change who has access.</>}
      </p>

      {/* Where access comes from, and the restricted switch. */}
      <div className="rounded-md border border-border p-3">
        <div className="flex items-start gap-3">
          {access.restricted ? (
            <Lock className="w-4 h-4 mt-0.5 shrink-0 text-warning" aria-hidden />
          ) : (
            <Users className="w-4 h-4 mt-0.5 shrink-0 text-muted-foreground" aria-hidden />
          )}
          <div className="min-w-0 flex-1">
            {access.restricted ? (
              <>
                <div className="font-semibold text-heading">Restricted — only the people listed below</div>
                <p className="text-muted-foreground mt-0.5">
                  Access from {source} does not count here. Nobody else can see this {noun}
                  {inside}.
                </p>
              </>
            ) : (
              <>
                <div className="font-semibold text-heading">Everyone with access to {source} can also get in here</div>
                <p className="text-muted-foreground mt-0.5">
                  They keep the role they have there. People listed below get in as well, or get more than they would
                  otherwise.
                </p>
              </>
            )}
          </div>
          {canManage && (
            <label className="flex items-center gap-2 shrink-0 text-xs font-semibold text-muted-foreground cursor-pointer">
              Restricted
              <Switch
                label={`Restrict this ${noun} to the people listed`}
                checked={confirmRestrict ?? access.restricted}
                disabled={restrictMutation.isPending}
                onChange={(next) => setConfirmRestrict(next === access.restricted ? null : next)}
              />
            </label>
          )}
        </div>

        {confirmRestrict !== null && (
          <Alert variant="warning" className="mt-3">
            {confirmRestrict ? (
              <>
                <strong className="text-heading">Restrict “{access.name}”?</strong> Everyone who only gets in through{' '}
                {source} loses access to this {noun}
                {inside} straight away. Only the people listed below stay
                {access.my_role ? ' — you are added to the list if you are not on it, so you keep your access' : ''}.
              </>
            ) : (
              <>
                <strong className="text-heading">Open “{access.name}” up again?</strong> Everyone with access to {source}{' '}
                will be able to get into this {noun}
                {inside} again, with the role they have there.
              </>
            )}
            <div className="mt-2 flex gap-2">
              <Button
                size="sm"
                variant={confirmRestrict ? 'destructive' : 'default'}
                loading={restrictMutation.isPending}
                onClick={() => restrictMutation.mutate(confirmRestrict)}
              >
                {confirmRestrict ? 'Restrict' : 'Open up'}
              </Button>
              <Button size="sm" variant="secondary" onClick={() => setConfirmRestrict(null)}>
                Cancel
              </Button>
            </div>
          </Alert>
        )}
      </div>

      {/* People and teams listed on the item itself. */}
      <div>
        <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground mb-2">
          {access.restricted ? 'People with access' : `Added on this ${noun}`}
        </h3>
        {access.grants.length === 0 ? (
          <p className="text-muted-foreground">
            {access.restricted
              ? `Nobody is listed yet — at the moment no one can get into this ${noun}.`
              : `Nobody has been added to this ${noun} directly.`}
          </p>
        ) : (
          <ul className="space-y-1.5">
            {access.grants.map((grant) => (
              <li key={grant.id} className="rounded-md border border-border px-3 py-2" data-testid="access-grant">
                <div className="flex items-center gap-3 flex-wrap">
                  {grant.team_id ? (
                    <Users2 className="w-4 h-4 shrink-0 text-muted-foreground" aria-hidden />
                  ) : null}
                  <div className="min-w-0 flex-1 basis-40">
                    <div className="font-medium text-heading truncate">{grant.principal_name}</div>
                    {grant.principal_detail && (
                      <div className="text-xs text-muted-foreground truncate">{grant.principal_detail}</div>
                    )}
                  </div>
                  {canManage ? (
                    <>
                      <Select
                        aria-label={`Role of ${grant.principal_name}`}
                        className="w-28"
                        value={grant.role}
                        title={ROLE_HINT[grant.role]}
                        disabled={updateMutation.isPending}
                        onChange={(e) => updateMutation.mutate({ grant, change: { role: e.target.value as GrantRole } })}
                      >
                        {ROLES.map((r) => (
                          <option key={r} value={r} title={ROLE_HINT[r]}>
                            {ROLE_LABEL[r]}
                          </option>
                        ))}
                      </Select>
                      <label className="flex items-center gap-1.5 text-xs whitespace-nowrap cursor-pointer">
                        <input
                          type="checkbox"
                          checked={grant.can_download}
                          disabled={updateMutation.isPending}
                          onChange={(e) => updateMutation.mutate({ grant, change: { can_download: e.target.checked } })}
                        />
                        Can download
                      </label>
                      <button
                        type="button"
                        title="Remove from the list"
                        aria-label={`Remove ${grant.principal_name}`}
                        onClick={() => setRemoving(removing === grant.id ? null : grant.id)}
                        className="shrink-0 p-1 rounded text-muted-foreground hover:text-destructive hover:bg-destructive/10"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </>
                  ) : (
                    <>
                      <Badge variant={ROLE_VARIANT[grant.role]} title={ROLE_HINT[grant.role]}>
                        {ROLE_LABEL[grant.role]}
                      </Badge>
                      <span className="text-xs text-muted-foreground whitespace-nowrap">
                        {grant.can_download ? 'Can download' : 'No downloading'}
                      </span>
                    </>
                  )}
                </div>
                {removing === grant.id && (
                  <div className="mt-2 pt-2 border-t border-border flex items-center gap-2 flex-wrap text-xs">
                    <span className="flex-1 min-w-[12rem] text-muted-foreground">
                      {access.restricted
                        ? `${grant.principal_name} will no longer be able to get into this ${noun}.`
                        : `${grant.principal_name} keeps only what ${source} gives them — if that is nothing, they lose this ${noun}.`}
                    </span>
                    <Button size="sm" variant="destructive" loading={removeMutation.isPending} onClick={() => removeMutation.mutate(grant)}>
                      Remove
                    </Button>
                    <Button size="sm" variant="secondary" onClick={() => setRemoving(null)}>
                      Cancel
                    </Button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>

      {canManage && <AddGrantRow kind={kind} id={id} listed={access.grants} onAdded={applied} />}
    </div>
  )
}

function AddGrantRow({
  kind,
  id,
  listed,
  onAdded,
}: {
  kind: AccessKind
  id: string
  listed: AccessGrant[]
  onAdded: (next: ItemAccess) => void
}) {
  const noun = KIND_NOUN[kind]
  const { data: teams = [] } = useTeams()
  const [principalType, setPrincipalType] = useState<'user' | 'team'>('user')
  const [person, setPerson] = useState<UserSearchResult | null>(null)
  const [teamId, setTeamId] = useState('')
  const [role, setRole] = useState<GrantRole>('reader')
  const [canDownload, setCanDownload] = useState(true)

  const availableTeams = teams.filter((t) => !listed.some((g) => g.team_id === t.id))
  const targetName = principalType === 'user' ? person?.full_name || person?.email : teams.find((t) => t.id === teamId)?.name
  const ready = principalType === 'user' ? Boolean(person) : Boolean(teamId)

  const addMutation = useMutation({
    mutationFn: async () =>
      (
        await api.post<ItemAccess>(`/access/${kind}/${id}/grants`, {
          ...(principalType === 'user' ? { user_id: person?.id } : { team_id: teamId }),
          role,
          can_download: canDownload,
        })
      ).data,
    onSuccess: (next) => {
      onAdded(next)
      toast(`${targetName} can now get into this ${noun} as ${ROLE_LABEL[role]}`)
      setPerson(null)
      setTeamId('')
    },
    onError: (err) =>
      toast(
        apiStatus(err) === 409
          ? `${targetName} is already on the list — change their role there.`
          : apiErrorMessage(err, 'Could not add — check your permissions.'),
        'destructive',
      ),
  })

  return (
    <form
      className="rounded-md border border-border p-3 space-y-2.5"
      onSubmit={(e) => {
        e.preventDefault()
        if (ready) addMutation.mutate()
      }}
    >
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Add someone</h3>
        <div className="inline-flex gap-1 p-0.5 rounded-md border border-border">
          {(['user', 'team'] as const).map((type) => (
            <button
              key={type}
              type="button"
              onClick={() => setPrincipalType(type)}
              aria-pressed={principalType === type}
              className={cn(
                'text-xs px-2.5 py-1 rounded font-semibold transition-colors',
                principalType === type ? 'bg-primary text-white' : 'text-muted-foreground hover:bg-accent hover:text-heading',
              )}
            >
              {type === 'user' ? 'Person' : 'Team'}
            </button>
          ))}
        </div>
      </div>

      <div className="flex gap-2 items-start flex-wrap sm:flex-nowrap">
        <div className="flex-1 min-w-[12rem]">
          {principalType === 'user' ? (
            person ? (
              <div className="form-control flex items-center justify-between gap-2">
                <span className="truncate">
                  <span className="font-medium text-heading">{person.full_name || person.email}</span>{' '}
                  <span className="text-xs text-muted-foreground">{person.email}</span>
                </span>
                <button
                  type="button"
                  onClick={() => setPerson(null)}
                  className="shrink-0 text-muted-foreground hover:text-heading"
                  aria-label="Choose someone else"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>
            ) : (
              <UserPicker onSelect={setPerson} placeholder="Search a colleague by name or e-mail…" />
            )
          ) : (
            <Select value={teamId} onChange={(e) => setTeamId(e.target.value)} aria-label="Team">
              <option value="">{availableTeams.length ? 'Select a team…' : 'No teams to add'}</option>
              {availableTeams.map((team) => (
                <option key={team.id} value={team.id}>
                  {team.name}
                </option>
              ))}
            </Select>
          )}
        </div>
        <Select value={role} onChange={(e) => setRole(e.target.value as GrantRole)} className="w-28" aria-label="Role">
          {ROLES.map((r) => (
            <option key={r} value={r} title={ROLE_HINT[r]}>
              {ROLE_LABEL[r]}
            </option>
          ))}
        </Select>
        <Button type="submit" loading={addMutation.isPending} disabled={!ready}>
          <UserPlus className="w-3.5 h-3.5" /> Add
        </Button>
      </div>

      <div className="flex items-center justify-between gap-x-4 gap-y-1 flex-wrap text-xs text-muted-foreground">
        <span>
          <strong className="text-foreground">{ROLE_LABEL[role]}:</strong> {capitalize(roleSentence(role))}
        </span>
        <label className="flex items-center gap-1.5 whitespace-nowrap cursor-pointer text-foreground">
          <input type="checkbox" checked={canDownload} onChange={(e) => setCanDownload(e.target.checked)} />
          Can download a copy
        </label>
      </div>
      {!canDownload && (
        <p className="text-xs text-muted-foreground">
          Without downloading, files open only as a preview with the reader’s name printed across it.
        </p>
      )}
    </form>
  )
}

/** The hints build on each other ("Also …"), so spell the lower roles out. */
function roleSentence(role: GrantRole) {
  return ROLES.slice(0, ROLES.indexOf(role) + 1)
    .map((r, i) => (i === 0 ? ROLE_HINT[r] : ROLE_HINT[r].replace(/^Also /, '')))
    .join('; ')
    .toLowerCase()
}

/** The access panel in a dialog — what "Manage access" opens everywhere. */
export function AccessDialog({
  kind,
  id,
  name,
  open,
  onClose,
}: {
  kind: AccessKind
  id: string
  name?: string
  open: boolean
  onClose: () => void
}) {
  return (
    <Dialog open={open} onClose={onClose} title={name ? `Who has access to “${name}”` : 'Who has access'} className="max-w-2xl">
      {open && <AccessPanel kind={kind} id={id} />}
    </Dialog>
  )
}
