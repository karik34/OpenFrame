import { useEffect, useMemo, useRef, useState } from 'react'
import type { CSSProperties } from 'react'
import { formatMotionLabel, formatTimecode, projectAssetUrl } from '../types'
import type { ProjectExports, ProjectManifest, SceneSpec, TimelineIR } from '../types'

interface TimelinePreviewViewProps {
  projectId: string
  manifest: ProjectManifest
  scenes: SceneSpec[]
  timeline: TimelineIR | null
  exportsInfo: ProjectExports
  busy: boolean
  onRenderNow: () => Promise<void>
}

export function TimelinePreviewView({
  projectId,
  manifest,
  scenes,
  timeline,
  exportsInfo,
  busy,
  onRenderNow,
}: TimelinePreviewViewProps) {
  const [mode, setMode] = useState<'live' | 'rendered'>('live')
  const [playing, setPlaying] = useState(false)
  const [currentTime, setCurrentTime] = useState(0)
  const audioRef = useRef<HTMLAudioElement>(null)
  const activeAudioIdRef = useRef<string | null>(null)
  const lastTickRef = useRef<number | null>(null)

  const totalDuration = timeline?.total_duration_sec ?? 0

  useEffect(() => {
    setPlaying(false)
    setCurrentTime(0)
    activeAudioIdRef.current = null
    if (audioRef.current) {
      audioRef.current.pause()
    }
  }, [projectId, timeline?.total_duration_sec])

  const activeVideoClip = useMemo(() => {
    if (!timeline || timeline.video_track.length === 0) return null
    return (
      timeline.video_track.find(
        (clip) => currentTime >= clip.start_sec && currentTime < clip.start_sec + clip.duration_sec,
      ) ?? timeline.video_track[timeline.video_track.length - 1]
    )
  }, [timeline, currentTime])

  const activeAudioClip = useMemo(() => {
    if (!timeline || !activeVideoClip) return null
    return timeline.narration_track.find((clip) => clip.scene_id === activeVideoClip.scene_id) ?? null
  }, [timeline, activeVideoClip])

  const activeCaption = useMemo(() => {
    if (!timeline) return null
    return (
      timeline.captions.find(
        (cue) => currentTime >= cue.start_sec && currentTime <= cue.end_sec,
      ) ?? null
    )
  }, [timeline, currentTime])

  const sceneTitles = useMemo(
    () => Object.fromEntries(scenes.map((scene) => [scene.id, scene.title])),
    [scenes],
  )

  // Synchronized audio + clock playback loop covering both speech and tail padding gaps.
  useEffect(() => {
    if (!playing || mode !== 'live' || !timeline || totalDuration <= 0) {
      audioRef.current?.pause()
      lastTickRef.current = null
      return
    }

    lastTickRef.current = performance.now()
    const timer = window.setInterval(() => {
      const now = performance.now()
      const delta = (now - (lastTickRef.current ?? now)) / 1000
      lastTickRef.current = now
      setCurrentTime((prev) => {
        const next = prev + delta
        if (next >= totalDuration) {
          setPlaying(false)
          return totalDuration
        }
        return next
      })
    }, 50)

    return () => {
      window.clearInterval(timer)
    }
  }, [playing, mode, timeline, totalDuration])

  // Drive the hidden <audio> element from activeAudioClip & playhead state.
  useEffect(() => {
    const audio = audioRef.current
    if (!audio || mode !== 'live' || !playing || !activeAudioClip) {
      audio?.pause()
      return
    }

    const offsetInClip = currentTime - activeAudioClip.start_sec
    if (offsetInClip >= activeAudioClip.duration_sec) {
      // Currently inside the scene's silent tail padding gap.
      if (!audio.paused) audio.pause()
      return
    }

    const targetUrl = projectAssetUrl(projectId, activeAudioClip.asset_path)
    if (activeAudioIdRef.current !== activeAudioClip.id) {
      activeAudioIdRef.current = activeAudioClip.id
      audio.src = targetUrl
      try {
        audio.currentTime = Math.max(0, offsetInClip)
      } catch {
        // Browsers may reject seeking before metadata loads.
      }
      void audio.play().catch(() => {
        // Ignore autoplay restrictions in headless/non-interactive contexts.
      })
    } else if (audio.paused) {
      try {
        audio.currentTime = Math.max(0, offsetInClip)
      } catch {
        // Ignore seek errors before metadata loads.
      }
      void audio.play().catch(() => {})
    }
  }, [playing, mode, activeAudioClip, currentTime, projectId])

  const seekTo = (timeSec: number) => {
    const clamped = Math.max(0, Math.min(totalDuration, timeSec))
    setCurrentTime(clamped)
    const targetAudio = timeline?.narration_track.find(
      (clip) => clamped >= clip.start_sec && clamped < clip.start_sec + clip.duration_sec,
    )
    if (audioRef.current) {
      if (targetAudio) {
        const targetUrl = projectAssetUrl(projectId, targetAudio.asset_path)
        if (activeAudioIdRef.current !== targetAudio.id) {
          activeAudioIdRef.current = targetAudio.id
          audioRef.current.src = targetUrl
        }
        try {
          audioRef.current.currentTime = Math.max(0, clamped - targetAudio.start_sec)
        } catch {
          // Ignore seek errors prior to metadata load.
        }
      } else {
        audioRef.current.pause()
      }
    }
  }

  const posterUrl = useMemo(() => {
    const first = timeline?.video_track[0]
    return first ? projectAssetUrl(projectId, first.asset_path) : undefined
  }, [projectId, timeline])

  const playheadPct = totalDuration > 0 ? Math.min(100, (currentTime / totalDuration) * 100) : 0

  return (
    <section className="panel" aria-labelledby="timeline-heading">
      <div className="section-bar">
        <h2 id="timeline-heading">Timeline &amp; Preview</h2>
        <div className="segmented-control" role="group" aria-label="Preview mode">
          <button
            type="button"
            className="segmented-btn"
            aria-pressed={mode === 'live'}
            onClick={() => setMode('live')}
          >
            Live Audio-Synced Preview
          </button>
          <button
            type="button"
            className="segmented-btn"
            aria-pressed={mode === 'rendered'}
            onClick={() => {
              setPlaying(false)
              setMode('rendered')
            }}
          >
            Rendered MP4 Output
          </button>
        </div>
      </div>

      <audio ref={audioRef} preload="auto" aria-hidden="true" />

      {mode === 'live' ? (
        !timeline || timeline.video_track.length === 0 ? (
          <div className="empty-state">
            <h3>No compiled timeline yet</h3>
            <p>Run Build &amp; Render or Compile Timeline Only to assemble clips and captions.</p>
            <button type="button" className="btn btn-primary" disabled={busy} onClick={onRenderNow}>
              Build &amp; Render Now
            </button>
          </div>
        ) : (
          <>
            <div className="preview-stage">
              {activeVideoClip && (
                <img
                  key={`${activeVideoClip.id}-${playing ? 'play' : 'pause'}`}
                  src={projectAssetUrl(projectId, activeVideoClip.asset_path)}
                  alt={`${sceneTitles[activeVideoClip.scene_id] ?? activeVideoClip.scene_id} preview frame`}
                  width={manifest.resolution.width}
                  height={manifest.resolution.height}
                  className={`ken-burns-frame motion-${activeVideoClip.motion} ${playing ? 'is-playing' : ''}`}
                  style={
                    {
                      '--clip-duration': `${activeVideoClip.duration_sec}s`,
                    } as CSSProperties
                  }
                />
              )}
              {activeCaption && (
                <div className="preview-caption-overlay">
                  <span className="preview-caption-pill">{activeCaption.text}</span>
                </div>
              )}
            </div>

            <div className="transport-bar">
              <button
                type="button"
                id="timeline-play-toggle"
                className="btn btn-primary btn-compact"
                onClick={() => {
                  if (currentTime >= totalDuration) {
                    seekTo(0)
                  }
                  setPlaying((prev) => !prev)
                }}
              >
                {playing ? 'Pause' : 'Play'}
              </button>
              <button
                type="button"
                className="btn btn-compact"
                onClick={() => {
                  setPlaying(false)
                  seekTo(0)
                }}
              >
                Reset
              </button>
              <span className="timecode">
                {formatTimecode(currentTime)} / {formatTimecode(totalDuration)}
              </span>
              <div className="transport-scrubber">
                <label htmlFor="timeline-scrubber" className="visually-hidden">
                  Timeline playhead
                </label>
                <input
                  id="timeline-scrubber"
                  type="range"
                  min={0}
                  max={totalDuration}
                  step={0.1}
                  value={currentTime}
                  style={{ inlineSize: '100%' }}
                  onChange={(e) => seekTo(Number.parseFloat(e.target.value))}
                />
              </div>
            </div>
          </>
        )
      ) : exportsInfo.has_video && exportsInfo.video_url ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          <div className="preview-stage">
            <video
              controls
              width={manifest.resolution.width}
              height={manifest.resolution.height}
              poster={posterUrl}
              key={exportsInfo.video_url}
            >
              <source src={exportsInfo.video_url} type="video/mp4" />
              <track
                kind="captions"
                src={exportsInfo.vtt_url}
                srcLang="en"
                label="English"
                default
              />
            </video>
          </div>
          <div className="button-row">
            <a className="btn btn-primary btn-compact" href={exportsInfo.video_url} download>
              Download MP4
            </a>
            {exportsInfo.captions_url && (
              <a className="btn btn-compact" href={exportsInfo.captions_url} download>
                Download SRT Captions
              </a>
            )}
            <a className="btn btn-compact" href={exportsInfo.vtt_url} download>
              Download WebVTT
            </a>
          </div>
        </div>
      ) : (
        <div className="empty-state">
          <h3>No rendered MP4 yet</h3>
          <p>Render the current timeline to produce an H.264/AAC MP4 with captions.</p>
          <button type="button" className="btn btn-primary" disabled={busy} onClick={onRenderNow}>
            Render MP4 Now
          </button>
        </div>
      )}

      {timeline && totalDuration > 0 && (
        <div className="timeline-tracks" aria-label="Multi-track timeline">
          <div className="track-row">
            <span className="track-label">Video Track</span>
            <div className="track-lane">
              {timeline.video_track.map((clip) => {
                const share = (clip.duration_sec / totalDuration) * 100
                const isActive = activeVideoClip?.id === clip.id
                return (
                  <button
                    key={clip.id}
                    type="button"
                    className={`track-clip ${isActive ? 'is-active' : ''}`}
                    style={{ '--clip-share': `${share}%` } as CSSProperties}
                    onClick={() => seekTo(clip.start_sec)}
                  >
                    <span className="track-clip-title">
                      {sceneTitles[clip.scene_id] ?? clip.scene_id}
                    </span>
                    <span className="track-clip-meta">
                      {formatMotionLabel(clip.motion)} · {clip.duration_sec.toFixed(1)}s
                    </span>
                  </button>
                )
              })}
              <span
                className="track-playhead"
                style={{ '--playhead-pct': `${playheadPct}%` } as CSSProperties}
                aria-hidden="true"
              />
            </div>
          </div>

          <div className="track-row">
            <span className="track-label">Narration</span>
            <div className="track-lane">
              {timeline.narration_track.map((clip) => {
                const share = (clip.duration_sec / totalDuration) * 100
                const isActive = activeAudioClip?.id === clip.id
                return (
                  <button
                    key={clip.id}
                    type="button"
                    className={`track-clip track-clip-audio ${isActive ? 'is-active' : ''}`}
                    style={{ '--clip-share': `${share}%` } as CSSProperties}
                    onClick={() => seekTo(clip.start_sec)}
                  >
                    <span className="track-clip-title">{clip.scene_id}</span>
                    <span className="track-clip-meta">{clip.duration_sec.toFixed(1)}s</span>
                  </button>
                )
              })}
              <span
                className="track-playhead"
                style={{ '--playhead-pct': `${playheadPct}%` } as CSSProperties}
                aria-hidden="true"
              />
            </div>
          </div>

          <div className="track-row">
            <span className="track-label">Captions</span>
            <div className="track-lane">
              {timeline.captions.map((cue) => {
                const cueDur = Math.max(0.2, cue.end_sec - cue.start_sec)
                const share = (cueDur / totalDuration) * 100
                const isActive = activeCaption?.index === cue.index
                return (
                  <button
                    key={cue.index}
                    type="button"
                    className={`track-clip track-clip-caption ${isActive ? 'is-active' : ''}`}
                    style={{ '--clip-share': `${share}%` } as CSSProperties}
                    onClick={() => seekTo(cue.start_sec)}
                  >
                    <span className="track-clip-title">{cue.text}</span>
                    <span className="track-clip-meta">#{cue.index}</span>
                  </button>
                )
              })}
              <span
                className="track-playhead"
                style={{ '--playhead-pct': `${playheadPct}%` } as CSSProperties}
                aria-hidden="true"
              />
            </div>
          </div>
        </div>
      )}
    </section>
  )
}
