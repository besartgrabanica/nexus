export type GrantRole = 'viewer' | 'uploader' | 'editor' | 'admin'
export type DocumentStatus = 'draft' | 'in_review' | 'approved' | 'archived'

export interface Grant {
  id: string
  user_id: string
  role: GrantRole
  department_id: string | null
  project_id: string | null
  division_id: string | null
  created_at: string
}

export interface User {
  id: string
  email: string
  full_name: string
  is_active: boolean
  is_superadmin: boolean
  created_at: string
}

export interface Me extends User {
  grants: Grant[]
}

export interface Department {
  id: string
  name: string
  description: string | null
  created_at: string
  updated_at: string
}

export interface Project {
  id: string
  name: string
  description: string | null
  department_ids: string[]
  created_at: string
  updated_at: string
}

export interface Division {
  id: string
  name: string
  description: string | null
  department_id: string | null
  project_id: string | null
  created_at: string
  updated_at: string
}

export interface DocumentVersion {
  id: string
  document_id: string
  version_number: number
  mime_type: string
  checksum: string
  size_bytes: number
  changelog_note: string | null
  created_by: string
  created_at: string
}

export interface Document {
  id: string
  title: string
  doc_type: string
  tags: string[]
  status: DocumentStatus
  department_id: string | null
  project_id: string | null
  division_id: string | null
  current_version_id: string | null
  deleted_at: string | null
  created_at: string
  updated_at: string
}

export type ScopeType = 'department' | 'project' | 'division'

export interface ScopeRef {
  type: ScopeType
  id: string
}
