import { useEffect, useRef } from 'react'
import { projectAssetUrl } from '../types'
import type { SceneSpec } from '../types'

interface TakeCompareDialogProps {
  projectId: string
  scene: SceneSpec | null
  busy: boolean
  onClose: () => void
  onSelectTake: (sceneId: string, kind: 'image' | 'audio', takeId: string) => Promise<void>
  onGenerateTake: (sceneId: string, kind: 'image' | 'audio') => Promise<void>
}

export function TakeCompareDialog({
  projectId,
  scene,
  busy,
  onClose,
  onSelectTake,
  onGenerateTake,
}: TakeCompareDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    if (scene && !dialog.open) {
      dialog.showModal()
    } else if (!scene && dialog.open) {
      dialog.close()
    }
  }, [scene])

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog || 'closedBy' in HTMLDialogElement.prototype) return
    let pressedOutside = false
    const isOutside = (e: PointerEvent) => {
      const rect = dialog.getBoundingClientRect()
      return e.clientX < rect.left || e.clientX > rect.right || e.clientY < rect.top || e.clientY > rect.bottom
    }
    const onDown = (e: PointerEvent) => {
      pressedOutside = isOutside(e)
    }
    const onUp = (e: PointerEvent) => {
      if (pressedOutside && isOutside(e)) {
        dialog.close()
      }
      pressedOutside = false
    }
    dialog.addEventListener('pointerdown', onDown)
    dialog.addEventListener('pointerup', onUp)
    return () => {
      dialog.removeEventListener('pointerdown', onDown)
      dialog.removeEventListener('pointerup', onUp)
    }
  }, [])

  const handleClose = () => {
    if (dialogRef.current) {
      dialogRef.current.returnValue = ''
    }
    onClose()
  }

  return (
    <dialog
      ref={dialogRef}
      id="take-compare-dialog"
      className="dialog-wide"
      aria-labelledby="take-compare-title"
      onClose={handleClose}
      {...({ closedby: 'any' } as Record<string, string>)}
    >
      <div className="dialog-header">
        <h1 id="take-compare-title">
          {scene ? `Compare Takes — ${scene.title}` : 'Compare Takes'}
        </h1>
        <button
          type="button"
          className="btn btn-compact"
          onClick={() => dialogRef.current?.close()}
          autoFocus
        >
          Close
        </button>
      </div>

      {scene && (
        <div className="dialog-body">
          <section>
            <div className="section-bar">
              <h2>Visual Keyframe Takes ({scene.image_takes.length})</h2>
              <button
                type="button"
                className="btn btn-compact"
                disabled={busy}
                onClick={() => onGenerateTake(scene.id, 'image')}
              >
                Generate Another Visual Take
              </button>
            </div>
            {scene.image_takes.length === 0 ? (
              <p className="muted">No visual takes generated yet for this scene.</p>
            ) : (
              <div className="take-grid" style={{ marginBlockStart: '0.75rem' }}>
                {scene.image_takes.map((take) => {
                  const isActive = take.take_id === scene.active_image_take
                  const seedVal = take.metadata.seed
                  return (
                    <article
                      key={take.take_id}
                      className={`take-card ${isActive ? 'is-active' : ''}`}
                    >
                      <div className="media-frame">
                        <img
                          src={projectAssetUrl(projectId, take.asset_path)}
                          alt={`${scene.title} visual take ${take.take_id}`}
                          width={640}
                          height={360}
                        />
                      </div>
                      <div className="scene-meta-row">
                        <span className="badge badge-mono">#{take.take_id}</span>
                        {seedVal !== undefined && (
                          <span className="badge badge-mono">seed {String(seedVal)}</span>
                        )}
                        {isActive && <span className="badge badge-clean">Active</span>}
                      </div>
                      <p className="muted mono">
                        {take.provider} · {take.created_at}
                      </p>
                      <button
                        type="button"
                        className={`btn btn-compact ${isActive ? '' : 'btn-primary'}`}
                        disabled={busy || isActive}
                        onClick={() => onSelectTake(scene.id, 'image', take.take_id)}
                      >
                        {isActive ? 'Selected Visual Take' : 'Set Active Visual Take'}
                      </button>
                    </article>
                  )
                })}
              </div>
            )}
          </section>

          <section>
            <div className="section-bar">
              <h2>Narration Audio Takes ({scene.audio_takes.length})</h2>
              <button
                type="button"
                className="btn btn-compact"
                disabled={busy}
                onClick={() => onGenerateTake(scene.id, 'audio')}
              >
                Generate Another Audio Take
              </button>
            </div>
            {scene.audio_takes.length === 0 ? (
              <p className="muted">No audio takes generated yet for this scene.</p>
            ) : (
              <div className="take-grid" style={{ marginBlockStart: '0.75rem' }}>
                {scene.audio_takes.map((take) => {
                  const isActive = take.take_id === scene.active_audio_take
                  const dur = take.metadata.duration_sec
                  return (
                    <article
                      key={take.take_id}
                      className={`take-card ${isActive ? 'is-active' : ''}`}
                    >
                      <div className="scene-meta-row">
                        <span className="badge badge-mono">#{take.take_id}</span>
                        {typeof dur === 'number' && (
                          <span className="badge badge-mono">{dur.toFixed(2)}s</span>
                        )}
                        {isActive && <span className="badge badge-clean">Active</span>}
                      </div>
                      <audio
                        className="scene-audio"
                        controls
                        preload="metadata"
                        src={projectAssetUrl(projectId, take.asset_path)}
                      />
                      <p className="muted mono">
                        {take.provider} · {take.created_at}
                      </p>
                      <button
                        type="button"
                        className={`btn btn-compact ${isActive ? '' : 'btn-primary'}`}
                        disabled={busy || isActive}
                        onClick={() => onSelectTake(scene.id, 'audio', take.take_id)}
                      >
                        {isActive ? 'Selected Audio Take' : 'Set Active Audio Take'}
                      </button>
                    </article>
                  )
                })}
              </div>
            )}
          </section>
        </div>
      )}
    </dialog>
  )
}
