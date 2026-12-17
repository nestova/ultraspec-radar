import { useCallback, useEffect, useMemo, useState } from 'react'

import './App.css'
import { downloadCsv, downloadXlsx, fetchDefaults, fetchMarkets, runSearch } from './api'
import { CandidateTable } from './components/CandidateTable'
import { ClusterMap } from './components/ClusterMap'
import { ControlRail } from './components/ControlRail'
import { formatCurrency, formatDateTime } from './format'
import type { Market, RunResult, SearchConfig } from './types'

export default function App() {
  const [defaults, setDefaults] = useState<SearchConfig | null>(null)
  const [config, setConfig] = useState<SearchConfig | null>(null)
  const [markets, setMarkets] = useState<Market[]>([])
  const [result, setResult] = useState<RunResult | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [group, setGroup] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    Promise.all([fetchDefaults(), fetchMarkets()])
      .then(([defaultConfig, marketList]) => {
        setDefaults(defaultConfig)
        setConfig(defaultConfig)
        setMarkets(marketList)
      })
      .catch((err: Error) => setError(err.message))
  }, [])

  const run = useCallback(async (next: SearchConfig) => {
    setBusy(true)
    setError(null)
    try {
      const data = await runSearch(next)
      setResult(data)
      setGroup('')
      setSelectedId(data.clusters[0]?.id ?? null)
    } catch (err) {
      setError((err as Error).message)
      setResult(null)
    } finally {
      setBusy(false)
    }
  }, [])

  const selected = useMemo(
    () => result?.clusters.find((cluster) => cluster.id === selectedId) ?? null,
    [result, selectedId],
  )

  const reviewCount = result?.summary.review_queue.length ?? 0

  const groups = useMemo(() => {
    const names = new Set<string>()
    result?.clusters.forEach((cluster) => cluster.candidates.forEach((candidate) => names.add(candidate.group)))
    return [...names].sort()
  }, [result])

  const pitchCount = useMemo(
    () =>
      result?.clusters.reduce(
        (total, cluster) =>
          total + cluster.candidates.filter((candidate) => candidate.builder_offer?.verdict === 'pitch').length,
        0,
      ) ?? 0,
    [result],
  )

  if (!config) {
    return (
      <div className="empty">
        <h3>{error ? 'Cannot reach the API' : 'Loading UltraSpec Radar…'}</h3>
        {error && <p>{error}</p>}
      </div>
    )
  }

  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand">
          <h1>UltraSpec Radar</h1>
          <span>New-construction clusters &amp; adjacent teardown targets</span>
        </div>
        <dl className="topbar-stats">
          <div className="stat">
            <dt>Anchors</dt>
            <dd>{result?.summary.anchors_found ?? '—'}</dd>
          </div>
          <div className="stat">
            <dt>Clusters</dt>
            <dd>{result?.summary.clusters_found ?? '—'}</dd>
          </div>
          <div className="stat">
            <dt>Parcels scanned</dt>
            <dd>{result?.summary.parcels_scanned ?? '—'}</dd>
          </div>
          <div className="stat">
            <dt>Candidates</dt>
            <dd>{result?.summary.candidates_returned ?? '—'}</dd>
          </div>
          <div className="stat">
            <dt>Anchor bar</dt>
            <dd>{result ? formatCurrency(result.summary.anchor_min_price_used) : '—'}</dd>
          </div>
          <div className="stat">
            <dt>Builder pitches</dt>
            <dd>{result ? pitchCount : '—'}</dd>
          </div>
          <div className="stat">
            <dt>Needs review</dt>
            <dd>{result ? reviewCount : '—'}</dd>
          </div>
          <div className="stat">
            <dt>Generated</dt>
            <dd>{result ? formatDateTime(result.summary.generated_at) : '—'}</dd>
          </div>
        </dl>
      </header>

      {error && <p className="notice">{error}</p>}
      {result && result.summary.stale_sources.length > 0 && (
        <p className="notice">
          Data older than {config.max_data_age_days} days from: {result.summary.stale_sources.join(', ')}.
          Re-ingest before using these records for outreach.
        </p>
      )}

      {result?.summary.notes.map((note) => (
        <p className="notice" key={note}>
          {note}
        </p>
      ))}

      <div className="layout">
        <ControlRail
          config={config}
          markets={markets}
          busy={busy}
          canExport={Boolean(result && result.summary.candidates_returned > 0)}
          onChange={(patch) => setConfig({ ...config, ...patch })}
          onRun={() => void run(config)}
          onExport={() => void downloadCsv(config).catch((err: Error) => setError(err.message))}
          onExportXlsx={() => void downloadXlsx(config).catch((err: Error) => setError(err.message))}
          onReset={() => defaults && setConfig(defaults)}
        />

        <main className="main">
          <ClusterMap
            clusters={result?.clusters ?? []}
            selected={selected}
            config={config}
            onSelectCluster={setSelectedId}
          />

          <section className="results">
            <div className="cluster-list">
              {!result && (
                <div className="empty">
                  <h3>Nothing scanned yet</h3>
                  <p>Set your thresholds and run a scan.</p>
                </div>
              )}
              {result?.clusters.length === 0 && (
                <div className="empty">
                  <h3>No clusters found</h3>
                  <p>Widen the cluster radius or allow lone anchors.</p>
                </div>
              )}
              {result?.clusters.map((cluster) => (
                <button
                  key={cluster.id}
                  type="button"
                  className="cluster-item"
                  aria-current={cluster.id === selectedId}
                  onClick={() => setSelectedId(cluster.id)}
                >
                  <strong>
                    {cluster.anchors[0].site_label ?? cluster.anchors[0].address}
                    {cluster.anchors.length > 1 ? ` +${cluster.anchors.length - 1}` : ''}
                  </strong>
                  <small>
                    {cluster.anchors.length} anchor{cluster.anchors.length === 1 ? '' : 's'} ·{' '}
                    {cluster.candidates.length} candidates
                  </small>
                  <small>
                    avg {formatCurrency(cluster.avg_anchor_price)}
                    {cluster.candidates[0] ? ` · top score ${cluster.candidates[0].score.toFixed(0)}` : ''}
                  </small>
                </button>
              ))}
            </div>
            <div className="candidates">
              {groups.length > 1 && (
                <div className="group-filter" role="group" aria-label="Filter by group">
                  {['', ...groups].map((name) => (
                    <button
                      key={name || 'all'}
                      type="button"
                      className="btn"
                      aria-pressed={group === name}
                      onClick={() => setGroup(name)}
                    >
                      {name || 'All'}
                    </button>
                  ))}
                </div>
              )}
              <CandidateTable cluster={selected} group={group} />
            </div>
          </section>
        </main>
      </div>
    </div>
  )
}
