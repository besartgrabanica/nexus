import { AccessPanel } from '@/components/access/AccessPanel'

/** Who can see one document. Sharing a document with a person or team is the
 * same record as a line in its access list, so this is now simply the shared
 * <AccessPanel> — one place that answers "who can see this file" (inherited
 * access, restriction, people and teams, the download right). Public links
 * for people outside the company stay in ShareLinkDialog. */
export function DocumentSharePanel({ documentId }: { documentId: string }) {
  return <AccessPanel kind="document" id={documentId} />
}
