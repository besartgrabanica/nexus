import { useEffect, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import api from '@/lib/api'
import { useMetadataFields, useDocumentMetadata } from '@/hooks/useMetadataFields'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/Card'
import { Input, Select } from '@/components/ui/Input'
import { Button } from '@/components/ui/Button'
import { toast } from '@/store/toast'
import type { Document } from '@/types'

export function MetadataForm({ document }: { document: Document }) {
  const queryClient = useQueryClient()
  const scopeParams = {
    department_id: document.department_id ?? undefined,
    project_id: document.project_id ?? undefined,
    division_id: document.division_id ?? undefined,
  }
  const { data: fields = [] } = useMetadataFields(scopeParams)
  const { data: values = [] } = useDocumentMetadata(document.id)

  const [draft, setDraft] = useState<Record<string, unknown>>({})

  useEffect(() => {
    setDraft(Object.fromEntries(values.map((v) => [v.field_definition_id, v.value])))
  }, [values])

  const saveMutation = useMutation({
    mutationFn: async () =>
      api.put(
        `/documents/${document.id}/metadata`,
        fields
          .filter((f) => draft[f.id] !== undefined && draft[f.id] !== '')
          .map((f) => ({ field_definition_id: f.id, value: draft[f.id] })),
      ),
    onSuccess: () => {
      toast('Metadata saved')
      queryClient.invalidateQueries({ queryKey: ['document-metadata', document.id] })
    },
    onError: () => toast('Could not save metadata — check required fields and types', 'destructive'),
  })

  if (fields.length === 0) return null

  return (
    <Card className="mb-4">
      <CardHeader>
        <CardTitle>Metadata</CardTitle>
        <Button size="sm" onClick={() => saveMutation.mutate()} loading={saveMutation.isPending}>
          Save
        </Button>
      </CardHeader>
      <CardContent className="grid grid-cols-2 gap-3">
        {fields.map((field) => (
          <div key={field.id}>
            <label className="text-xs text-muted-foreground mb-1 block">
              {field.label} {field.required && <span className="text-destructive">*</span>}
            </label>
            {field.field_type === 'select' ? (
              <Select
                value={(draft[field.id] as string) ?? ''}
                onChange={(e) => setDraft((d) => ({ ...d, [field.id]: e.target.value }))}
              >
                <option value="">—</option>
                {(field.select_options ?? []).map((opt) => (
                  <option key={opt} value={opt}>
                    {opt}
                  </option>
                ))}
              </Select>
            ) : field.field_type === 'boolean' ? (
              <input
                type="checkbox"
                checked={Boolean(draft[field.id])}
                onChange={(e) => setDraft((d) => ({ ...d, [field.id]: e.target.checked }))}
              />
            ) : (
              <Input
                type={field.field_type === 'number' ? 'number' : field.field_type === 'date' ? 'date' : 'text'}
                value={(draft[field.id] as string | number) ?? ''}
                onChange={(e) =>
                  setDraft((d) => ({
                    ...d,
                    [field.id]: field.field_type === 'number' ? Number(e.target.value) : e.target.value,
                  }))
                }
              />
            )}
          </div>
        ))}
      </CardContent>
    </Card>
  )
}
