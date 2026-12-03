import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus, Trash2 } from 'lucide-react'
import api from '@/lib/api'
import { useMetadataFields } from '@/hooks/useMetadataFields'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Input, Select } from '@/components/ui/Input'
import { toast } from '@/store/toast'
import type { MetadataFieldType } from '@/types'

const FIELD_TYPES: MetadataFieldType[] = ['text', 'number', 'date', 'boolean', 'select']

export function MetadataFieldsPanel({ scopeType, scopeId }: { scopeType: 'department' | 'project'; scopeId: string }) {
  const queryClient = useQueryClient()
  const scopeParam = { [`${scopeType}_id`]: scopeId }
  const { data: fields = [] } = useMetadataFields(scopeParam)

  const [key, setKey] = useState('')
  const [label, setLabel] = useState('')
  const [fieldType, setFieldType] = useState<MetadataFieldType>('text')
  const [required, setRequired] = useState(false)
  const [options, setOptions] = useState('')

  const createMutation = useMutation({
    mutationFn: async () =>
      api.post('/metadata-fields', {
        field_key: key,
        label,
        field_type: fieldType,
        required,
        select_options: fieldType === 'select' ? options.split(',').map((o) => o.trim()).filter(Boolean) : null,
        ...scopeParam,
      }),
    onSuccess: () => {
      toast('Metadata field created')
      setKey('')
      setLabel('')
      setOptions('')
      setRequired(false)
      queryClient.invalidateQueries({ queryKey: ['metadata-fields'] })
    },
    onError: () => toast('Could not create field — check the key is unique for this scope', 'destructive'),
  })

  const deleteMutation = useMutation({
    mutationFn: async (fieldId: string) => api.delete(`/metadata-fields/${fieldId}`),
    onSuccess: () => {
      toast('Field removed')
      queryClient.invalidateQueries({ queryKey: ['metadata-fields'] })
    },
    onError: () => toast('Could not remove field', 'destructive'),
  })

  return (
    <div className="space-y-4">
      <div className="space-y-1.5">
        {fields.length === 0 && <p className="text-sm text-muted-foreground">No custom metadata fields defined yet.</p>}
        {fields.map((field) => (
          <div key={field.id} className="flex items-center justify-between gap-3 px-3 py-2 rounded-md border border-border text-sm">
            <span>
              {field.label} <span className="text-muted-foreground">({field.field_key})</span>
            </span>
            <div className="flex items-center gap-2">
              <Badge variant="muted">{field.field_type}</Badge>
              {field.required && <Badge variant="warning">required</Badge>}
              <button onClick={() => deleteMutation.mutate(field.id)} className="shrink-0 p-1 rounded text-muted-foreground hover:text-destructive hover:bg-destructive/10">
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        ))}
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault()
          createMutation.mutate()
        }}
        className="space-y-2"
      >
        <div className="grid grid-cols-2 gap-2">
          <Input placeholder="Field key (e.g. expiry_date)" value={key} onChange={(e) => setKey(e.target.value)} required />
          <Input placeholder="Label (e.g. Expiry Date)" value={label} onChange={(e) => setLabel(e.target.value)} required />
        </div>
        <div className="grid grid-cols-2 gap-2 items-center">
          <Select value={fieldType} onChange={(e) => setFieldType(e.target.value as MetadataFieldType)}>
            {FIELD_TYPES.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </Select>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={required} onChange={(e) => setRequired(e.target.checked)} /> Required
          </label>
        </div>
        {fieldType === 'select' && (
          <Input placeholder="Options (comma separated)" value={options} onChange={(e) => setOptions(e.target.value)} required />
        )}
        <Button type="submit" loading={createMutation.isPending} disabled={!key.trim() || !label.trim()}>
          <Plus className="w-3.5 h-3.5" /> Add field
        </Button>
      </form>
    </div>
  )
}
