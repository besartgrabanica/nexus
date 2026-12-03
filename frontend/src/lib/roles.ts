import type { GrantRole, PlatformRole, User } from '@/types'

/** Roles inside one unit (department / project / division), weakest first. */
export const ROLES: GrantRole[] = ['reader', 'author', 'editor', 'manager']

export const ROLE_LABEL: Record<GrantRole, string> = {
  reader: 'Reader',
  author: 'Author',
  editor: 'Editor',
  manager: 'Manager',
}

export const ROLE_HINT: Record<GrantRole, string> = {
  reader: 'See and read',
  author: 'Also add files and pages, and change their own',
  editor: "Also change, move and remove anyone's",
  manager: 'Also decide who has access and share outside the unit',
}

/** Tool-wide roles, independent of any unit. */
export const PLATFORM_ROLES: PlatformRole[] = ['member', 'auditor', 'administrator']

export const PLATFORM_ROLE_LABEL: Record<PlatformRole, string> = {
  member: 'Member',
  auditor: 'Auditor',
  administrator: 'Administrator',
}

export const PLATFORM_ROLE_HINT: Record<PlatformRole, string> = {
  member: 'Only what their roles in departments and projects give them',
  auditor: 'Reads everything, including the logs; changes nothing',
  administrator: 'Manages users, units and access; does not see content',
}

export const isAdministrator = (user: User | null | undefined) => user?.platform_role === 'administrator'
export const isAuditor = (user: User | null | undefined) => user?.platform_role === 'auditor'
