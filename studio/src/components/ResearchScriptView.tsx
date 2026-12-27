import { useEffect, useState } from 'react'
import type { ProjectManifest, ResearchBrief } from '../types'

interface ResearchScriptViewProps {
  manifest: ProjectManifest
  profileNames: string[]
  research: ResearchBrief | null
  narrative: string
  busy: boolean
  onSaveManifest: (updated: ProjectManifest) => Promise<void>
  onSaveResearch: (brief: ResearchBrief) => Promise<void>
  onSaveNarrative: (markdown: string) => Promise<void>
  onRegenerateScript: () => Promise<void>
}

export function ResearchScriptView({
  manifest,
  profileNames,
  research,
  narrative,
  busy,
  onSaveManifest,
  onSaveResearch,
  onSaveNarrative,
  onRegenerateScript,
}: ResearchScriptViewProps) {
  // Project manifest state
  const [name, setName] = useState(manifest.name)
  const [topic, setTopic] = useState(manifest.topic)
  const [defaultProfile, setDefaultProfile] = useState(manifest.default_profile)
  const [fpsText, setFpsText] = useState(String(manifest.fps))
  const [widthText, setWidthText] = useState(String(manifest.resolution.width))
  const [heightText, setHeightText] = useState(String(manifest.resolution.height))
  const [visualStyle, setVisualStyle] = useState(manifest.style.visual_style)
  const [negativePrompt, setNegativePrompt] = useState(manifest.style.negative_prompt)
  const [voice, setVoice] = useState(manifest.style.voice)
  const [burnCaptions, setBurnCaptions] = useState(manifest.style.burn_captions)
  const [dimError, setDimError] = useState<string | null>(null)

  // Research state
  const [briefTopic, setBriefTopic] = useState(research?.topic ?? manifest.topic)
  const [summary, setSummary] = useState(research?.summary ?? '')
  const [keyPointsText, setKeyPointsText] = useState((research?.key_points ?? []).join('\n'))
  const [sourcesText, setSourcesText] = useState((research?.sources ?? []).join('\n'))

  // Narrative state
  const [markdown, setMarkdown] = useState(narrative)

  useEffect(() => {
    setName(manifest.name)
    setTopic(manifest.topic)
    setDefaultProfile(manifest.default_profile)
    setFpsText(String(manifest.fps))
    setWidthText(String(manifest.resolution.width))
    setHeightText(String(manifest.resolution.height))
    setVisualStyle(manifest.style.visual_style)
    setNegativePrompt(manifest.style.negative_prompt)
    setVoice(manifest.style.voice)
    setBurnCaptions(manifest.style.burn_captions)
  }, [manifest])

  useEffect(() => {
    setBriefTopic(research?.topic ?? manifest.topic)
    setSummary(research?.summary ?? '')
    setKeyPointsText((research?.key_points ?? []).join('\n'))
    setSourcesText((research?.sources ?? []).join('\n'))
  }, [research, manifest.topic])

  useEffect(() => {
    setMarkdown(narrative)
  }, [narrative])

  const validateDimensions = (wRaw: string, hRaw: string): string | null => {
    const w = Number.parseInt(wRaw, 10)
    const h = Number.parseInt(hRaw, 10)
    if (Number.isNaN(w) || Number.isNaN(h) || w <= 0 || h <= 0) {
      return 'Width and height must be positive integers.'
    }
    if (w % 2 !== 0 || h % 2 !== 0) {
      return 'Width and height must be even integers for yuv420p H.264 rendering.'
    }
    return null
  }

  const handleManifestSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    const error = validateDimensions(widthText, heightText)
    if (error) {
      setDimError(error)
      return
    }
    const fps = Number.parseInt(fpsText, 10)
    if (Number.isNaN(fps) || fps < 1 || fps > 120) {
      setDimError('FPS must be between 1 and 120.')
      return
    }
    setDimError(null)
    await onSaveManifest({
      ...manifest,
      name: name.trim() || manifest.name,
      topic: topic.trim(),
      default_profile: defaultProfile,
      fps,
      resolution: {
        width: Number.parseInt(widthText, 10),
        height: Number.parseInt(heightText, 10),
      },
      style: {
        visual_style: visualStyle,
        negative_prompt: negativePrompt,
        voice: voice.trim() || 'default',
        burn_captions: burnCaptions,
      },
    })
  }

  const handleResearchSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    await onSaveResearch({
      topic: briefTopic.trim() || manifest.topic || manifest.name,
      summary,
      key_points: keyPointsText
        .split('\n')
        .map((line) => line.trim())
        .filter(Boolean),
      sources: sourcesText
        .split('\n')
        .map((line) => line.trim())
        .filter(Boolean),
    })
  }

  const handleNarrativeSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    await onSaveNarrative(markdown)
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
      <section className="panel" aria-labelledby="manifest-heading">
        <h2 id="manifest-heading">Project Settings (openframe.yaml)</h2>
        <form className="scene-form" onSubmit={handleManifestSubmit} noValidate>
          <div className="form-grid-2">
            <div className="field">
              <label htmlFor="manifest-name">Project name</label>
              <input
                id="manifest-name"
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
              />
            </div>
            <div className="field">
              <label htmlFor="manifest-topic">Topic</label>
              <input
                id="manifest-topic"
                type="text"
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
              />
            </div>
          </div>

          <div className="form-grid-3">
            <div className="field">
              <label htmlFor="manifest-profile">Default profile</label>
              <select
                id="manifest-profile"
                value={defaultProfile}
                onChange={(e) => setDefaultProfile(e.target.value)}
              >
                {profileNames.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="manifest-width">Width (px)</label>
              <input
                id="manifest-width"
                type="text"
                inputMode="numeric"
                value={widthText}
                aria-invalid={dimError ? 'true' : undefined}
                aria-describedby={dimError ? 'manifest-dim-error' : undefined}
                onChange={(e) => {
                  setWidthText(e.target.value)
                  if (dimError) setDimError(null)
                }}
                onBlur={() => setDimError(validateDimensions(widthText, heightText))}
              />
            </div>
            <div className="field">
              <label htmlFor="manifest-height">Height (px)</label>
              <input
                id="manifest-height"
                type="text"
                inputMode="numeric"
                value={heightText}
                aria-invalid={dimError ? 'true' : undefined}
                aria-describedby={dimError ? 'manifest-dim-error' : undefined}
                onChange={(e) => {
                  setHeightText(e.target.value)
                  if (dimError) setDimError(null)
                }}
                onBlur={() => setDimError(validateDimensions(widthText, heightText))}
              />
            </div>
          </div>

          {dimError && (
            <span id="manifest-dim-error" className="field-error" role="alert">
              {dimError}
            </span>
          )}

          <div className="form-grid-3">
            <div className="field">
              <label htmlFor="manifest-fps">Frame rate (FPS)</label>
              <input
                id="manifest-fps"
                type="number"
                min="1"
                max="120"
                value={fpsText}
                onChange={(e) => setFpsText(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="manifest-voice">Default voice</label>
              <input
                id="manifest-voice"
                type="text"
                value={voice}
                onChange={(e) => setVoice(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="manifest-style">Visual style</label>
              <input
                id="manifest-style"
                type="text"
                value={visualStyle}
                onChange={(e) => setVisualStyle(e.target.value)}
                placeholder="editorial documentary lighting"
              />
            </div>
          </div>

          <div className="field">
            <label htmlFor="manifest-negative">Default negative prompt</label>
            <input
              id="manifest-negative"
              type="text"
              value={negativePrompt}
              onChange={(e) => setNegativePrompt(e.target.value)}
            />
          </div>

          <div className="checkbox-row">
            <input
              id="manifest-burn-captions"
              type="checkbox"
              checked={burnCaptions}
              onChange={(e) => setBurnCaptions(e.target.checked)}
            />
            <label htmlFor="manifest-burn-captions">Burn captions into rendered MP4</label>
          </div>

          <div className="button-row">
            <button type="submit" className="btn btn-primary" disabled={busy}>
              Save Project Settings
            </button>
          </div>
        </form>
      </section>

      <section className="panel" aria-labelledby="research-heading">
        <div className="section-bar">
          <h2 id="research-heading">Research Brief (research/brief.yaml)</h2>
          <button type="button" className="btn btn-compact" disabled={busy} onClick={onRegenerateScript}>
            Regenerate Script &amp; Scenes from Topic
          </button>
        </div>

        <form className="scene-form" onSubmit={handleResearchSubmit}>
          <div className="field">
            <label htmlFor="research-topic">Research topic</label>
            <input
              id="research-topic"
              type="text"
              value={briefTopic}
              onChange={(e) => setBriefTopic(e.target.value)}
            />
          </div>
          <div className="field">
            <label htmlFor="research-summary">Summary</label>
            <textarea
              id="research-summary"
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
              rows={3}
            />
          </div>
          <div className="form-grid-2">
            <div className="field">
              <label htmlFor="research-points">Key points (one per line)</label>
              <textarea
                id="research-points"
                value={keyPointsText}
                onChange={(e) => setKeyPointsText(e.target.value)}
                rows={4}
              />
            </div>
            <div className="field">
              <label htmlFor="research-sources">Sources (one per line)</label>
              <textarea
                id="research-sources"
                value={sourcesText}
                onChange={(e) => setSourcesText(e.target.value)}
                rows={4}
              />
            </div>
          </div>
          <div className="button-row">
            <button type="submit" className="btn btn-primary" disabled={busy}>
              Save Research Brief
            </button>
          </div>
        </form>
      </section>

      <section className="panel" aria-labelledby="narrative-heading">
        <h2 id="narrative-heading">Master Narrative (script/narrative.md)</h2>
        <form className="scene-form" onSubmit={handleNarrativeSubmit}>
          <div className="field">
            <label htmlFor="narrative-markdown">Markdown script</label>
            <textarea
              id="narrative-markdown"
              className="code-editor"
              value={markdown}
              onChange={(e) => setMarkdown(e.target.value)}
            />
          </div>
          <div className="button-row">
            <button type="submit" className="btn btn-primary" disabled={busy}>
              Save Narrative Markdown
            </button>
          </div>
        </form>
      </section>
    </div>
  )
}
