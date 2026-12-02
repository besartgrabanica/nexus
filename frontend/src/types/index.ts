export type GrantRole = 'viewer' | 'uploader' | 'editor' | 'admin'
export type DocumentStatus = 'draft' | 'in_review' | 'approved' | 'archived'

export interface Grant {
  id: string
  user_id: string | null
  team_id: string | null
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
  folder_id: string | null
  current_version_id: string | null
  current_version_mime_type: string | null
  owner_id: string | null
  owner_email: string | null
  deleted_at: string | null
  deleted_by: string | null
  purge_after: string | null
  legal_hold: boolean
  legal_hold_reason: string | null
  legal_hold_set_by: string | null
  legal_hold_set_at: string | null
  retention_policy_id: string | null
  created_at: string
  updated_at: string
}

export interface DocumentSearchResult extends Document {
  snippet: string | null
}

export interface Folder {
  id: string
  name: string
  parent_folder_id: string | null
  department_id: string | null
  project_id: string | null
  division_id: string | null
  created_at: string
  updated_at: string
}

export interface FolderBreadcrumbEntry {
  id: string
  name: string
}

export type MetadataFieldType = 'text' | 'number' | 'date' | 'boolean' | 'select'

export interface MetadataFieldDefinition {
  id: string
  department_id: string | null
  project_id: string | null
  field_key: string
  label: string
  field_type: MetadataFieldType
  required: boolean
  select_options: string[] | null
  sort_order: number
}

export interface DocumentMetadataValue {
  field_definition_id: string
  value: unknown
}

export type ApprovalStatus = 'pending' | 'approved' | 'rejected' | 'cancelled'

export interface ApprovalAssignment {
  id: string
  approver_user_id: string
  decision: ApprovalStatus
  decided_at: string | null
  comment: string | null
}

export interface ApprovalRequest {
  id: string
  document_id: string
  version_id: string
  requested_by: string
  requested_at: string
  status: ApprovalStatus
  assignments: ApprovalAssignment[]
}

export interface ShareLink {
  id: string
  document_id: string
  permissions: string
  expires_at: string
  max_views: number | null
  view_count: number
  revoked_at: string | null
  has_password: boolean
  created_at: string
}

export interface ShareLinkCreated extends ShareLink {
  token: string
}

export interface Subscription {
  id: string
  user_id: string
  document_id: string | null
  folder_id: string | null
  event_types: string[]
  created_at: string
}

export type ScopeType = 'department' | 'project' | 'division'

export interface ScopeRef {
  type: ScopeType
  id: string
}

export interface AiCitation {
  /** 'page' = a wiki page (page_id set); 'document' = a document (document_id set). */
  source_type: 'document' | 'page'
  document_id: string | null
  /** Title of the source — the document's or the wiki page's. */
  document_title: string
  version_id: string | null
  page_id: string | null
  chunk_index: number
  snippet: string
}

export interface AiQueryResponse {
  answer: string
  citations: AiCitation[]
}

export interface Team {
  id: string
  name: string
  description: string | null
  created_at: string
  updated_at: string
}

export interface TeamMember {
  id: string
  user_id: string
  email: string
  full_name: string
  created_at: string
}

export interface UserSearchResult {
  id: string
  email: string
  username: string | null
  full_name: string
}

export interface DocumentShare {
  id: string
  document_id: string
  user_id: string | null
  team_id: string | null
  role: GrantRole
  created_by: string
  created_at: string
}

export type ThreadParticipantReason = 'invited' | 'auto_mention'

export interface ThreadDocument {
  id: string
  document_id: string
  document_title: string | null
  added_by: string
  created_at: string
}

export interface ThreadParticipant {
  id: string
  user_id: string | null
  team_id: string | null
  user_email: string | null
  team_name: string | null
  added_by: string
  added_reason: ThreadParticipantReason
  created_at: string
}

export interface Thread {
  id: string
  title: string
  description: string | null
  created_by: string
  created_at: string
  updated_at: string
  documents: ThreadDocument[]
  participants: ThreadParticipant[]
}

export interface ThreadMessageMention {
  id: string
  user_id: string | null
  team_id: string | null
}

export interface ThreadMessage {
  id: string
  thread_id: string
  author_id: string
  body: string
  created_at: string
  mentions: ThreadMessageMention[]
}

export interface MentionTarget {
  type: 'user' | 'team'
  id: string
  label: string
}

export type PlannerTaskStatus = 'not_started' | 'in_progress' | 'blocked' | 'done' | 'cancelled'
export type RaciRole = 'responsible' | 'accountable' | 'consulted' | 'informed'

export interface PlannerTaskDocument {
  id: string
  document_id: string
  document_title: string | null
  added_by: string
  created_at: string
}

export interface PlannerTaskAssignee {
  id: string
  user_id: string | null
  team_id: string | null
  user_email: string | null
  team_name: string | null
  raci_role: RaciRole
  added_by: string
  created_at: string
}

export interface PlaneConnection {
  id: string
  base_url: string
  workspace_slug: string
  plane_project_id: string | null
  plane_project_name: string | null
  plane_module_id: string | null
  plane_module_name: string | null
  created_at: string
  updated_at: string
}

export interface PlaneProject {
  id: string
  name: string
  identifier: string | null
}

export interface PlaneModule {
  id: string
  name: string
}

export interface PlannerTaskPlaneLink {
  id: string
  task_id: string
  plane_issue_id: string
  last_pushed_at: string
  plane_issue_url: string | null
}

export interface PlannerTask {
  id: string
  title: string
  description: string | null
  task_type: string
  status: PlannerTaskStatus
  parent_task_id: string | null
  department_id: string | null
  project_id: string | null
  division_id: string | null
  start_date: string | null
  due_date: string | null
  created_by: string
  created_at: string
  updated_at: string
  documents: PlannerTaskDocument[]
  assignees: PlannerTaskAssignee[]
}

export interface WikiSpace {
  type: ScopeType
  id: string
  name: string
  parent_type: 'department' | 'project' | null
  parent_id: string | null
  parent_name: string | null
  can_edit: boolean
  page_count: number
}

/** Content-free page summary: tree nodes, recent list, backlinks, deleted list. */
export interface WikiPageNode {
  id: string
  title: string
  parent_page_id: string | null
  position: number
  department_id: string | null
  project_id: string | null
  division_id: string | null
  revision_number: number
  updated_by: string
  updated_at: string
  deleted_at: string | null
}

export interface WikiPage extends WikiPageNode {
  content: string
  created_by: string
  created_at: string
  can_edit: boolean
  breadcrumb: { id: string; title: string }[]
}

export interface WikiSearchResult extends WikiPageNode {
  snippet: string | null
}

export interface WikiRevision {
  revision_number: number
  title: string
  change_note: string | null
  created_by: string
  created_at: string
}

export interface WikiRevisionDetail extends WikiRevision {
  content: string
}

export interface WikiDiff {
  from_revision: number | null
  to_revision: number
  from_title: string | null
  to_title: string
  lines: { op: 'equal' | 'add' | 'remove'; text: string }[]
}
