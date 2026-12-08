import { useRef, useState } from 'react'
import { getToken } from '../lib/auth'

const STAGES = [
  { id: 'products',         label: 'Products',          desc: 'Stock items → Products' },
  { id: 'parties',          label: 'Parties',           desc: 'Debtors → Clients · Creditors → Vendors' },
  { id: 'ledgers',          label: 'Ledgers',           desc: 'Chart of accounts → Ledger accounts' },
  { id: 'opening_balances', label: 'Opening Balances',  desc: 'Opening balances → Journal entry' },
  { id: 'vouchers',         label: 'Vouchers',          desc: 'Sales & purchase vouchers (dry-run only)' },
]

type StageStatus = 'pending' | 'done' | 'error'

interface StageResult {
  stage: string
  dry_run: boolean
  imported: number
  skipped: number
  errors: string[]
  warnings?: string[]
}

export function TallyImportPage() {
  const fileRef = useRef<HTMLInputElement>(null)
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [fileName, setFileName] = useState('')
  const [previewCounts, setPreviewCounts] = useState<Record<string, number>>({})
  const [stagePreviews, setStagePreviews] = useState<Record<string, object>>({})
  const [stageResults, setStageResults] = useState<Record<string, StageResult>>({})
  const [stageStatus, setStageStatus] = useState<Record<string, StageStatus>>({})
  const [uploading, setUploading] = useState(false)
  const [runningStage, setRunningStage] = useState<string | null>(null)
  const [expandedPreview, setExpandedPreview] = useState<string | null>(null)
  const [error, setError] = useState('')

  const handleUpload = async () => {
    const file = fileRef.current?.files?.[0]
    if (!file) return
    setError('')
    setUploading(true)
    setSessionId(null)
    setStageResults({})
    setStageStatus({})
    setStagePreviews({})
    try {
      const fd = new FormData()
      fd.append('file', file)
      const res = await fetch('/tally-import/upload', {
        method: 'POST', body: fd,
        headers: { 'Authorization': `Bearer ${getToken()}` },
      })
      if (!res.ok) {
        const e = await res.json().catch(() => ({}))
        throw new Error(e.detail || 'Upload failed')
      }
      const data = await res.json()
      setSessionId(data.session_id)
      setFileName(data.filename)
      setPreviewCounts(data.preview_counts || {})
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : 'Upload failed')
    } finally {
      setUploading(false)
    }
  }

  const loadPreview = async (stage: string) => {
    if (!sessionId) return
    if (stagePreviews[stage]) {
      setExpandedPreview(expandedPreview === stage ? null : stage)
      return
    }
    try {
      const res = await fetch(`/tally-import/preview/${sessionId}/${stage}`, {
        headers: { 'Authorization': `Bearer ${getToken()}` },
      })
      const data: object = await res.json()
      setStagePreviews(p => ({ ...p, [stage]: data }))
      setExpandedPreview(stage)
    } catch {}
  }

  const runStage = async (stage: string, dry_run: boolean) => {
    if (!sessionId) return
    setRunningStage(stage)
    try {
      const res = await fetch(
        `/tally-import/import/${sessionId}/${stage}?dry_run=${dry_run}`,
        { method: 'POST', headers: { 'Authorization': `Bearer ${getToken()}` } }
      )
      const data: StageResult = await res.json()
      setStageResults(r => ({ ...r, [stage]: data }))
      setStageStatus(s => ({ ...s, [stage]: data.errors.length > 0 ? 'error' : 'done' }))
    } catch (e: unknown) {
      setStageResults(r => ({
        ...r,
        [stage]: { stage, dry_run, imported: 0, skipped: 0, errors: [String(e)] },
      }))
      setStageStatus(s => ({ ...s, [stage]: 'error' }))
    } finally {
      setRunningStage(null)
    }
  }

  const statusColor = (s: StageStatus | undefined) => {
    if (s === 'done') return '#16a34a'
    if (s === 'error') return '#dc2626'
    return '#94a3b8'
  }

  const statusIcon = (s: StageStatus | undefined) => {
    if (s === 'done') return '✓'
    if (s === 'error') return '✗'
    return '○'
  }

  return (
    <div style={{ padding: 24, maxWidth: 820 }}>
      <h1 style={{ margin: '0 0 6px', fontSize: 22, fontWeight: 700 }}>Tally Import</h1>
      <p style={{ margin: '0 0 24px', color: '#6b7280', fontSize: 14 }}>
        Import data from Tally Prime / ERP 9. Export your company data as XML from
        <em> Gateway of Tally → Export → Masters</em>, then upload here.
      </p>

      {/* Upload area */}
      <div style={{ background: '#f8fafc', border: '2px dashed #e2e8f0', borderRadius: 12,
        padding: 28, textAlign: 'center', marginBottom: 28 }}>
        <div style={{ fontSize: 36, marginBottom: 10 }}>📂</div>
        <p style={{ margin: '0 0 16px', color: '#374151', fontWeight: 500 }}>
          {fileName ? `Selected: ${fileName}` : 'Select a Tally XML export file'}
        </p>
        <div style={{ display: 'flex', gap: 10, justifyContent: 'center', alignItems: 'center' }}>
          <input
            ref={fileRef}
            type="file"
            accept=".xml"
            onChange={() => setFileName(fileRef.current?.files?.[0]?.name || '')}
            style={{ display: 'none' }}
          />
          <button
            onClick={() => fileRef.current?.click()}
            style={{ padding: '8px 18px', borderRadius: 6, border: '1px solid #e2e8f0',
              background: '#fff', cursor: 'pointer', fontSize: 14 }}
          >
            Browse…
          </button>
          <button
            onClick={handleUpload}
            disabled={uploading || !fileName}
            style={{ padding: '8px 18px', borderRadius: 6, background: '#2563eb',
              color: '#fff', border: 'none', cursor: uploading || !fileName ? 'not-allowed' : 'pointer',
              opacity: !fileName ? 0.5 : 1, fontSize: 14, fontWeight: 600 }}
          >
            {uploading ? 'Uploading…' : 'Upload & Parse'}
          </button>
        </div>
        {error && <p style={{ color: '#dc2626', marginTop: 12, fontSize: 14 }}>{error}</p>}
      </div>

      {/* Stage-by-stage import */}
      {sessionId && (
        <>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 20 }}>
            <span style={{ background: '#dcfce7', color: '#16a34a', borderRadius: 6,
              padding: '4px 10px', fontSize: 13, fontWeight: 600 }}>
              ✓ Parsed successfully
            </span>
            <span style={{ color: '#6b7280', fontSize: 13 }}>
              {Object.values(previewCounts).reduce((a, b) => a + b, 0)} records found
            </span>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            {STAGES.map((s, idx) => {
              const count = previewCounts[s.id] ?? 0
              const result = stageResults[s.id]
              const status = stageStatus[s.id]
              const isRunning = runningStage === s.id
              const preview = stagePreviews[s.id]

              return (
                <div key={s.id} style={{ background: '#fff', border: '1px solid #e2e8f0',
                  borderRadius: 10, overflow: 'hidden' }}>
                  <div style={{ display: 'flex', alignItems: 'center', padding: '14px 18px', gap: 14 }}>
                    {/* Step number / status */}
                    <div style={{ width: 28, height: 28, borderRadius: '50%', display: 'flex',
                      alignItems: 'center', justifyContent: 'center', fontSize: 14, fontWeight: 700,
                      background: status ? statusColor(status) + '20' : '#f1f5f9',
                      color: status ? statusColor(status) : '#64748b', flexShrink: 0 }}>
                      {status ? statusIcon(status) : idx + 1}
                    </div>

                    <div style={{ flex: 1 }}>
                      <div style={{ fontWeight: 600, fontSize: 15 }}>{s.label}</div>
                      <div style={{ fontSize: 12, color: '#6b7280' }}>{s.desc}</div>
                    </div>

                    <div style={{ fontSize: 13, color: '#374151', fontWeight: 500, minWidth: 70, textAlign: 'right' }}>
                      {count} records
                    </div>

                    {/* Preview button */}
                    {count > 0 && (
                      <button
                        onClick={() => loadPreview(s.id)}
                        style={{ padding: '5px 12px', borderRadius: 6, border: '1px solid #e2e8f0',
                          background: '#fff', cursor: 'pointer', fontSize: 12, color: '#374151' }}
                      >
                        {expandedPreview === s.id ? 'Hide Preview' : 'Preview'}
                      </button>
                    )}

                    {/* Dry run / Import buttons */}
                    <button
                      onClick={() => runStage(s.id, true)}
                      disabled={isRunning || count === 0}
                      style={{ padding: '5px 12px', borderRadius: 6, border: '1px solid #e2e8f0',
                        background: '#fff', cursor: count === 0 ? 'not-allowed' : 'pointer',
                        fontSize: 12, opacity: count === 0 ? 0.4 : 1, color: '#374151' }}
                    >
                      {isRunning ? '…' : 'Dry Run'}
                    </button>
                    <button
                      onClick={() => runStage(s.id, false)}
                      disabled={isRunning || count === 0 || s.id === 'vouchers'}
                      title={s.id === 'vouchers' ? 'Voucher import is not yet automated' : ''}
                      style={{ padding: '5px 12px', borderRadius: 6, border: 'none',
                        background: s.id === 'vouchers' ? '#94a3b8' : '#2563eb',
                        color: '#fff', cursor: (count === 0 || s.id === 'vouchers') ? 'not-allowed' : 'pointer',
                        fontSize: 12, opacity: count === 0 ? 0.4 : 1, fontWeight: 600 }}
                    >
                      {isRunning ? '…' : 'Import'}
                    </button>
                  </div>

                  {/* Preview panel */}
                  {expandedPreview === s.id && preview && (
                    <div style={{ padding: '0 18px 14px', borderTop: '1px solid #f1f5f9' }}>
                      <pre style={{ background: '#f8fafc', borderRadius: 6, padding: 12,
                        fontSize: 12, overflowX: 'auto', maxHeight: 200, margin: '12px 0 0',
                        color: '#374151' }}>
                        {JSON.stringify(preview, null, 2)}
                      </pre>
                    </div>
                  )}

                  {/* Result panel */}
                  {result && (
                    <div style={{ padding: '10px 18px 14px', borderTop: '1px solid #f1f5f9',
                      background: result.errors.length > 0 ? '#fff5f5' : '#f0fdf4' }}>
                      <div style={{ display: 'flex', gap: 16, fontSize: 13 }}>
                        <span style={{ color: '#16a34a', fontWeight: 600 }}>
                          ✓ {result.imported} imported
                        </span>
                        {result.skipped > 0 && (
                          <span style={{ color: '#f59e0b' }}>⟳ {result.skipped} skipped</span>
                        )}
                        {result.dry_run && (
                          <span style={{ color: '#6b7280', fontStyle: 'italic' }}>(dry run)</span>
                        )}
                      </div>
                      {result.warnings?.map((w, i) => (
                        <div key={i} style={{ color: '#92400e', fontSize: 12, marginTop: 6 }}>⚠ {w}</div>
                      ))}
                      {result.errors.map((e, i) => (
                        <div key={i} style={{ color: '#dc2626', fontSize: 12, marginTop: 4 }}>✗ {e}</div>
                      ))}
                    </div>
                  )}
                </div>
              )
            })}
          </div>

          <div style={{ marginTop: 20, padding: '12px 16px', background: '#fffbeb',
            borderRadius: 8, border: '1px solid #fde68a', fontSize: 13, color: '#78350f' }}>
            <strong>Recommended order:</strong> Products → Parties → Ledgers → Opening Balances.
            Run each stage as a Dry Run first to check for errors before committing.
          </div>
        </>
      )}
    </div>
  )
}
