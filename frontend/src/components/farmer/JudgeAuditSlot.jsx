import { useCallback, useEffect, useState } from 'react'
import { IconClipboard } from './Icons'

const STATUS_BADGE_CLASS = {
  Live: 'bg-emerald-100 text-emerald-800 border-emerald-300',
  Cached: 'bg-amber-100 text-amber-800 border-amber-300',
  Imported: 'bg-sky-100 text-sky-800 border-sky-300',
  Stale: 'bg-rose-100 text-rose-800 border-rose-300',
  Demo: 'bg-stone-100 text-stone-700 border-stone-300',
}

/**
 * Data Ingestion Audit, Freshness Monitor & MSAMB CSV Import Panel
 */
export default function JudgeAuditSlot({ t, onRatesUpdated }) {
  const [statusData, setStatusData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [syncing, setSyncing] = useState(false)
  const [syncMessage, setSyncMessage] = useState('')

  const [csvFile, setCsvFile] = useState(null)
  const [csvPreview, setCsvPreview] = useState(null)
  const [csvImportResult, setCsvImportResult] = useState(null)
  const [csvError, setCsvError] = useState('')

  const loadStatus = useCallback(async () => {
    try {
      const res = await fetch('/api/ingestion/status')
      if (res.ok) {
        setStatusData(await res.json())
      }
    } catch {
      // Backend offline
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    let active = true
    fetch('/api/ingestion/status')
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (active && data) setStatusData(data)
      })
      .catch(() => {})
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  const handleManualSync = async () => {
    setSyncing(true)
    setSyncMessage('')
    try {
      const res = await fetch('/api/ingestion/sync', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ lookbackDays: 30 }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.error || 'Sync failed')
      setSyncMessage('Sync completed. Audit logs updated.')
      await loadStatus()
      onRatesUpdated?.()
    } catch (err) {
      setSyncMessage(`Sync error: ${err.message}`)
    } finally {
      setSyncing(false)
    }
  }

  const handlePreviewCsv = async () => {
    if (!csvFile) return
    setCsvError('')
    setCsvImportResult(null)
    const form = new FormData()
    form.append('file', csvFile)
    try {
      const res = await fetch('/api/ingestion/csv/preview', { method: 'POST', body: form })
      const data = await res.json()
      if (!res.ok) throw new Error(data.error || 'Preview failed')
      setCsvPreview(data)
    } catch (err) {
      setCsvError(err.message)
    }
  }

  const handleImportCsv = async () => {
    if (!csvFile) return
    setCsvError('')
    const form = new FormData()
    form.append('file', csvFile)
    try {
      const res = await fetch('/api/ingestion/csv/import', { method: 'POST', body: form })
      const data = await res.json()
      if (!res.ok) throw new Error(data.error || 'Import failed')
      setCsvImportResult(data.importLog)
      setCsvPreview(null)
      await loadStatus()
      onRatesUpdated?.()
    } catch (err) {
      setCsvError(err.message)
    }
  }

  return (
    <section className="bd-audit-slot space-y-6 text-left" aria-label={t.audit.title}>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="bd-audit-icon" style={{ margin: 0 }}>
            <IconClipboard size={24} />
          </div>
          <div>
            <span className="bd-tag is-ochre">{t.audit.badge}</span>
            <h1 className="bd-section-title" style={{ fontSize: '1.35rem', marginTop: 4 }}>
              Data Ingestion & Freshness Monitor
            </h1>
          </div>
        </div>
        <button
          type="button"
          onClick={handleManualSync}
          disabled={syncing}
          className="rounded-lg bg-emerald-800 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-900 disabled:opacity-50"
        >
          {syncing ? 'Syncing...' : 'Sync APIs Now'}
        </button>
      </div>

      {syncMessage && (
        <div className="rounded-lg border border-stone-300 bg-stone-50 px-4 py-2 text-sm text-stone-800">
          {syncMessage}
        </div>
      )}

      {loading ? (
        <p className="text-sm text-stone-600">Loading ingestion status...</p>
      ) : !statusData ? (
        <p className="text-sm text-rose-700">
          Backend ingestion API is not reachable. Start the backend server to view live audit data.
        </p>
      ) : (
        <>
          {/* Source Freshness Cards */}
          <div className="grid gap-4 md:grid-cols-3">
            {statusData.sources.map((src) => (
              <div
                key={src.source}
                className="rounded-xl border border-stone-200 bg-white p-4 shadow-sm space-y-2"
              >
                <div className="flex items-center justify-between">
                  <h3 className="font-semibold text-stone-900">{src.source}</h3>
                  <span
                    className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                      STATUS_BADGE_CLASS[src.freshness_status] || STATUS_BADGE_CLASS.Demo
                    }`}
                  >
                    {src.freshness_status}
                  </span>
                </div>
                <div className="text-xs text-stone-600 space-y-1">
                  <div>Latest Obs Date: {src.latest_observation_date || 'None'}</div>
                  <div>
                    Last Success:{' '}
                    {src.last_successful_fetch
                      ? new Date(src.last_successful_fetch).toLocaleString()
                      : 'Never'}
                  </div>
                  <div>Stored Records: {src.total_stored_records}</div>
                  {src.last_run && (
                    <div>
                      Last Run: {src.last_run.records_inserted} ins / {src.last_run.records_duplicate}{' '}
                      dup / {src.last_run.records_rejected} rej
                    </div>
                  )}
                  {src.last_run?.error_message && (
                    <div className="text-rose-700">Error: {src.last_run.error_message}</div>
                  )}
                </div>
              </div>
            ))}
          </div>

          {/* 90-Day Coverage & Rate Limit */}
          <div className="rounded-xl border border-stone-200 bg-stone-50 p-4 flex flex-wrap justify-between gap-4 text-xs text-stone-700">
            <div>
              <strong>Historical Coverage:</strong> {statusData.coverage.distinct_trading_days} /{' '}
              {statusData.coverage.target_days} trading days (
              {statusData.coverage.earliest_date || '—'} to {statusData.coverage.latest_date || '—'})
            </div>
            <div>
              <strong>CEDA Quota (1h):</strong> {statusData.ceda_rate_limit.usedLastHour} /{' '}
              {statusData.ceda_rate_limit.maxPerHour} used
            </div>
          </div>

          {/* MSAMB CSV Upload */}
          <div className="rounded-xl border border-stone-200 bg-white p-4 space-y-3">
            <h2 className="font-semibold text-stone-900">MSAMB CSV Import</h2>
            <div className="flex flex-wrap items-center gap-3">
              <input
                type="file"
                accept=".csv,text/csv"
                onChange={(e) => {
                  setCsvFile(e.target.files?.[0] || null)
                  setCsvPreview(null)
                  setCsvImportResult(null)
                  setCsvError('')
                }}
                className="text-sm text-stone-700"
              />
              <button
                type="button"
                disabled={!csvFile}
                onClick={handlePreviewCsv}
                className="rounded-lg border border-stone-300 bg-stone-100 px-3 py-1.5 text-sm font-medium text-stone-800 disabled:opacity-40"
              >
                Preview CSV
              </button>
              {csvPreview && (
                <button
                  type="button"
                  onClick={handleImportCsv}
                  className="rounded-lg bg-emerald-800 px-3 py-1.5 text-sm font-medium text-white"
                >
                  Confirm Import ({csvPreview.validCount} valid)
                </button>
              )}
            </div>

            {csvError && <p className="text-xs text-rose-700">{csvError}</p>}

            {csvPreview && (
              <div className="space-y-2 text-xs">
                <div className="text-stone-700">
                  Total: {csvPreview.totalRows} · Valid: {csvPreview.validCount} · Invalid:{' '}
                  {csvPreview.invalidCount}
                </div>
                <div className="overflow-x-auto border border-stone-200 rounded-lg">
                  <table className="w-full text-left border-collapse">
                    <thead className="bg-stone-100">
                      <tr>
                        <th className="p-2">Row</th>
                        <th className="p-2">Market</th>
                        <th className="p-2">Commodity</th>
                        <th className="p-2">Variety</th>
                        <th className="p-2">Modal (₹/qtl)</th>
                        <th className="p-2">Date</th>
                        <th className="p-2">Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {csvPreview.previewRows.map((r) => (
                        <tr key={r.rowNumber} className="border-t border-stone-200">
                          <td className="p-2">{r.rowNumber}</td>
                          <td className="p-2">{r.market}</td>
                          <td className="p-2">{r.commodity}</td>
                          <td className="p-2">{r.variety}</td>
                          <td className="p-2">{r.modal_price}</td>
                          <td className="p-2">{r.price_date}</td>
                          <td className="p-2">
                            {r.valid ? (
                              <span className="text-emerald-700">Valid</span>
                            ) : (
                              <span className="text-rose-700">{r.errors.join('; ')}</span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {csvImportResult && (
              <div className="rounded-lg bg-emerald-50 border border-emerald-200 p-3 text-xs text-emerald-900">
                Imported <strong>{csvImportResult.original_filename}</strong>: Accepted{' '}
                {csvImportResult.accepted_count}, Duplicates {csvImportResult.duplicate_count},
                Rejected {csvImportResult.rejected_count}, Conflicts{' '}
                {csvImportResult.conflict_count}.
              </div>
            )}
          </div>
        </>
      )}
    </section>
  )
}
