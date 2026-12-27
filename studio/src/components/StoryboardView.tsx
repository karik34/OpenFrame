import { useEffect, useState } from 'react'
import {
  MOTION_DESCRIPTION,
  MOTION_PRESETS,
  TRANSITION_TYPES,
  formatMotionLabel,
  projectAssetUrl,
} from '../types'
import type { MotionPreset, SceneSpec, TransitionType } from '../types'

interface StoryboardViewProps {
  projectId: string
  scenes: SceneSpec[]
  busy: boolean
  onSaveScene: (sceneId: string, updated: SceneSpec) => Promise<void>
  onCreateScene: (scene: SceneSpec) => Promise<void>
  onDeleteScene: (sceneId: string) => Promise<void>
  onGenerateTake: (sceneId: string, kind: 'image' | 'audio') => Promise<void>
  onOpenCompare: (scene: SceneSpec) => void
}

interface SceneCardProps {
  projectId: string
  scene: SceneSpec
  busy: boolean
  onSaveScene: (sceneId: string, updated: SceneSpec) => Promise<void>
  onDeleteScene: (sceneId: string) => Promise<void>
  onGenerateTake: (sceneId: string, kind: 'image' | 'audio') => Promise<void>
  onOpenCompare: (scene: SceneSpec) => void
}

function SceneCard({
  projectId,
  scene,
  busy,
  onSaveScene,
  onDeleteScene,
  onGenerateTake,
  onOpenCompare,
}: SceneCardProps) {
  const [title, setTitle] = useState(scene.title)
  const [narration, setNarration] = useState(scene.narration)
  const [visualPrompt, setVisualPrompt] = useState(scene.visual_prompt)
  const [seedText, setSeedText] = useState(String(scene.seed))
  const [motion, setMotion] = useState<MotionPreset>(scene.motion)
  const [transition, setTransition] = useState<TransitionType>(scene.transition)
  const [paddingText, setPaddingText] = useState(String(scene.padding_sec))
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setTitle(scene.title)
    setNarration(scene.narration)
    setVisualPrompt(scene.visual_prompt)
    setSeedText(String(scene.seed))
    setMotion(scene.motion)
    setTransition(scene.transition)
    setPaddingText(String(scene.padding_sec))
  }, [scene])

  const activeImage = scene.image_takes.find((t) => t.take_id === scene.active_image_take)
  const activeAudio = scene.audio_takes.find((t) => t.take_id === scene.active_audio_take)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    const parsedSeed = Number.parseInt(seedText, 10)
    if (Number.isNaN(parsedSeed) || parsedSeed < 0) {
      setError('Seed must be a non-negative integer.')
      return
    }
    const parsedPadding = Number.parseFloat(paddingText)
    if (Number.isNaN(parsedPadding) || parsedPadding < 0) {
      setError('Tail pause must be zero or positive seconds.')
      return
    }
    setError(null)
    setSaving(true)
    try {
      await onSaveScene(scene.id, {
        ...scene,
        title: title.trim() || scene.title,
        narration,
        visual_prompt: visualPrompt,
        seed: parsedSeed,
        motion,
        transition,
        padding_sec: parsedPadding,
      })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save scene.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <li className="scene-card-shell">
      <article className="scene-card" aria-labelledby={`scene-heading-${scene.id}`}>
        <div className="scene-media-col">
          <div className="media-frame">
            {activeImage ? (
              <img
                src={projectAssetUrl(projectId, activeImage.asset_path)}
                alt={`${scene.title} active keyframe`}
                width={640}
                height={360}
              />
            ) : (
              <div className="media-placeholder">
                <span>No keyframe generated yet</span>
                <button
                  type="button"
                  className="btn btn-compact"
                  disabled={busy}
                  onClick={() => onGenerateTake(scene.id, 'image')}
                >
                  Generate Visual Take
                </button>
              </div>
            )}
          </div>

          <div className="scene-meta-row">
            <span className="badge badge-mono">{scene.id}</span>
            <span className="badge badge-info">{formatMotionLabel(scene.motion)}</span>
            <span className="badge badge-mono">seed {scene.seed}</span>
          </div>

          {activeAudio ? (
            <audio
              className="scene-audio"
              controls
              preload="metadata"
              aria-label={`Active narration audio for ${scene.title}`}
              src={projectAssetUrl(projectId, activeAudio.asset_path)}
            />
          ) : (
            <p className="muted">No audio take generated yet.</p>
          )}

          <button
            type="button"
            id={`compare-takes-${scene.id}`}
            className="btn btn-compact"
            onClick={() => onOpenCompare(scene)}
          >
            Compare Takes ({scene.image_takes.length} visual · {scene.audio_takes.length} audio)
          </button>
        </div>

        <form className="scene-form" onSubmit={handleSubmit}>
          <div className="section-bar">
            <h3 id={`scene-heading-${scene.id}`}>{scene.title}</h3>
          </div>

          {error && (
            <div className="status-banner status-banner-error" role="alert">
              {error}
            </div>
          )}

          <div className="field">
            <label htmlFor={`scene-title-${scene.id}`}>Scene title</label>
            <input
              id={`scene-title-${scene.id}`}
              name="title"
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              required
            />
          </div>

          <div className="field">
            <label htmlFor={`scene-narration-${scene.id}`}>Narration</label>
            <textarea
              id={`scene-narration-${scene.id}`}
              name="narration"
              value={narration}
              onChange={(e) => setNarration(e.target.value)}
              rows={2}
            />
          </div>

          <div className="field">
            <label htmlFor={`scene-prompt-${scene.id}`}>Visual prompt</label>
            <textarea
              id={`scene-prompt-${scene.id}`}
              name="visual_prompt"
              value={visualPrompt}
              onChange={(e) => setVisualPrompt(e.target.value)}
              rows={2}
            />
          </div>

          <div className="form-grid-3">
            <div className="field">
              <label htmlFor={`scene-seed-${scene.id}`}>Seed</label>
              <input
                id={`scene-seed-${scene.id}`}
                name="seed"
                type="text"
                inputMode="numeric"
                autoCorrect="off"
                autoCapitalize="none"
                spellCheck={false}
                value={seedText}
                onChange={(e) => setSeedText(e.target.value)}
              />
            </div>

            <div className="field">
              <label htmlFor={`scene-motion-${scene.id}`}>Camera motion</label>
              <select
                id={`scene-motion-${scene.id}`}
                name="motion"
                value={motion}
                aria-describedby={`scene-motion-hint-${scene.id}`}
                onChange={(e) => setMotion(e.target.value as MotionPreset)}
              >
                {MOTION_PRESETS.map((preset) => (
                  <option key={preset} value={preset}>
                    {formatMotionLabel(preset)}
                  </option>
                ))}
              </select>
              <span id={`scene-motion-hint-${scene.id}`} className="visually-hidden">
                {MOTION_DESCRIPTION}
              </span>
            </div>

            <div className="field">
              <label htmlFor={`scene-transition-${scene.id}`}>Transition</label>
              <select
                id={`scene-transition-${scene.id}`}
                name="transition"
                value={transition}
                onChange={(e) => setTransition(e.target.value as TransitionType)}
              >
                {TRANSITION_TYPES.map((item) => (
                  <option key={item} value={item}>
                    {item === 'cut' ? 'Cut' : 'Crossfade'}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="form-grid-2">
            <div className="field">
              <label htmlFor={`scene-padding-${scene.id}`}>Tail pause (sec)</label>
              <input
                id={`scene-padding-${scene.id}`}
                name="padding_sec"
                type="number"
                min="0"
                step="0.05"
                value={paddingText}
                onChange={(e) => setPaddingText(e.target.value)}
              />
            </div>
          </div>

          <div className="button-row">
            <button type="submit" className="btn btn-primary btn-compact" disabled={saving}>
              {saving ? 'Saving...' : 'Save Scene'}
            </button>
            <button
              type="button"
              className="btn btn-compact"
              disabled={busy}
              onClick={() => onGenerateTake(scene.id, 'image')}
            >
              New Visual Take
            </button>
            <button
              type="button"
              className="btn btn-compact"
              disabled={busy}
              onClick={() => onGenerateTake(scene.id, 'audio')}
            >
              New Audio Take
            </button>
            <span className="spacer" />
            <button
              type="button"
              className="btn btn-danger btn-compact"
              disabled={busy}
              onClick={() => onDeleteScene(scene.id)}
            >
              Remove Scene
            </button>
          </div>
        </form>
      </article>
    </li>
  )
}

export function StoryboardView({
  projectId,
  scenes,
  busy,
  onSaveScene,
  onCreateScene,
  onDeleteScene,
  onGenerateTake,
  onOpenCompare,
}: StoryboardViewProps) {
  const handleAddScene = async () => {
    const nextIdx = scenes.length + 1
    const slug = `${String(nextIdx).padStart(2, '0')}-scene-${nextIdx}`
    await onCreateScene({
      id: slug,
      title: `Scene ${nextIdx}`,
      narration: 'Describe what happens in this scene.',
      visual_prompt: 'Minimalist documentary composition with warm natural light',
      negative_prompt: null,
      seed: 100 * nextIdx + 7,
      motion: 'zoom_in',
      transition: 'cut',
      padding_sec: 0.25,
      voice: null,
      active_audio_take: null,
      active_image_take: null,
      audio_takes: [],
      image_takes: [],
    })
  }

  return (
    <section aria-labelledby="storyboard-heading">
      <div className="section-bar" style={{ marginBlockEnd: '1rem' }}>
        <h2>Storyboard &amp; Scenes</h2>
        <button type="button" className="btn" disabled={busy} onClick={handleAddScene}>
          Add Scene
        </button>
      </div>

      {scenes.length === 0 ? (
        <div className="empty-state">
          <h3>No scenes yet</h3>
          <p>Add a scene manually or run Build &amp; Render to generate scenes from the project topic.</p>
          <button type="button" className="btn btn-primary" disabled={busy} onClick={handleAddScene}>
            Add First Scene
          </button>
        </div>
      ) : (
        <ul className="scene-list" role="list">
          {scenes.map((scene) => (
            <SceneCard
              key={scene.id}
              projectId={projectId}
              scene={scene}
              busy={busy}
              onSaveScene={onSaveScene}
              onDeleteScene={onDeleteScene}
              onGenerateTake={onGenerateTake}
              onOpenCompare={onOpenCompare}
            />
          ))}
        </ul>
      )}
    </section>
  )
}
