import type { JobRecord, NodeStatus } from '../types'

interface RenderQueueAsideProps {
  dagStatus: NodeStatus[]
  jobs: JobRecord[]
  sseConnected: boolean
  busy: boolean
  onBuildAndRender: () => Promise<void>
  onCompileTimeline: () => Promise<void>
  onForceRebuild: () => Promise<void>
}

function statusBadgeClass(status: JobRecord['status']): string {
  switch (status) {
    case 'completed':
      return 'badge badge-clean'
    case 'failed':
      return 'badge badge-danger'
    case 'running':
      return 'badge badge-info'
    default:
      return 'badge badge-dirty'
  }
}

export function RenderQueueAside({
  dagStatus,
  jobs,
  sseConnected,
  busy,
  onBuildAndRender,
  onCompileTimeline,
  onForceRebuild,
}: RenderQueueAsideProps) {
  return (
    <aside className="studio-rail scrollable-panel" aria-label="Pipeline status and render queue">
      <section className="rail-section" aria-labelledby="rail-actions-heading">
        <h2 id="rail-actions-heading">Pipeline Actions</h2>
        <div className="rail-actions">
          <button
            type="button"
            id="btn-build-render"
            className="btn btn-primary"
            disabled={busy}
            onClick={onBuildAndRender}
          >
            Build &amp; Render MP4
          </button>
          <button
            type="button"
            id="btn-build-timeline"
            className="btn"
            disabled={busy}
            onClick={onCompileTimeline}
          >
            Compile Timeline Only
          </button>
          <button
            type="button"
            id="btn-force-rebuild"
            className="btn"
            disabled={busy}
            onClick={onForceRebuild}
          >
            Force Rebuild
          </button>
        </div>
      </section>

      <section className="rail-section" aria-labelledby="rail-dag-heading">
        <div className="section-bar">
          <h2 id="rail-dag-heading">DAG Cache Status</h2>
          <span className="badge badge-mono">
            {dagStatus.filter((n) => n.cached).length}/{dagStatus.length} clean
          </span>
        </div>
        <ul className="dag-list" role="list">
          {dagStatus.map((node) => (
            <li key={node.node_id} className="dag-item">
              <div className="dag-node-info">
                <span className="dag-node-id">{node.node_id}</span>
                <span className="dag-node-reason">{node.reason}</span>
              </div>
              <span className={node.cached ? 'badge badge-clean' : 'badge badge-dirty'}>
                {node.cached ? '✓ CLEAN' : '● DIRTY'}
              </span>
            </li>
          ))}
        </ul>
      </section>

      <section className="rail-section" aria-labelledby="rail-jobs-heading">
        <div className="section-bar">
          <h2 id="rail-jobs-heading">Render Queue</h2>
          <span className={sseConnected ? 'badge badge-clean' : 'badge badge-dirty'}>
            {sseConnected ? 'Live' : 'Reconnecting'}
          </span>
        </div>

        {jobs.length === 0 ? (
          <p className="muted">No jobs submitted yet. Trigger a build or take generation above.</p>
        ) : (
          <ul className="job-list" role="list">
            {jobs.slice(0, 8).map((job) => (
              <li key={job.id} className="job-card">
                <div className="job-header">
                  <span className="mono" style={{ fontWeight: 600 }}>
                    {job.kind}
                  </span>
                  <span className={statusBadgeClass(job.status)}>{job.status}</span>
                </div>
                <div className="muted mono">
                  {job.project_id} · #{job.id} · {job.progress_pct}%
                </div>
                <progress
                  value={job.progress_pct}
                  max={100}
                  aria-label={`${job.kind} job ${job.id} progress`}
                />
                {job.error && <p className="field-error">{job.error}</p>}
                {job.events.length > 0 && (
                  <details>
                    <summary className="muted" style={{ cursor: 'pointer' }}>
                      Event log ({job.events.length})
                    </summary>
                    <ul className="job-log">
                      {job.events.slice(-10).map((ev, idx) => (
                        <li key={`${job.id}-ev-${idx}`}>{ev.message}</li>
                      ))}
                    </ul>
                  </details>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>
    </aside>
  )
}
