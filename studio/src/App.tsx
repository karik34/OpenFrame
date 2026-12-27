import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  createProject,
  createScene,
  deleteScene,
  fetchAdapters,
  fetchJobs,
  fetchProject,
  fetchProjects,
  saveManifest,
  saveNarrative,
  saveResearch,
  saveScene,
  selectTake,
  submitJob,
  subscribeToEvents,
} from './api'
import { AdaptersSchemaView } from './components/AdaptersSchemaView'
import { NewProjectDialog } from './components/NewProjectDialog'
import { RenderQueueAside } from './components/RenderQueueAside'
import { ResearchScriptView } from './components/ResearchScriptView'
import { StoryboardView } from './components/StoryboardView'
import { TakeCompareDialog } from './components/TakeCompareDialog'
import { TimelinePreviewView } from './components/TimelinePreviewView'
import type {
  AdapterDescriptor,
  JobRecord,
  JobSubmission,
  ProjectManifest,
  ProjectSnapshot,
  ProjectSummary,
  ResearchBrief,
  SceneSpec,
} from './types'

type StudioTab = 'storyboard' | 'research' | 'timeline' | 'adapters'

const TAB_LABELS: Record<StudioTab, string> = {
  storyboard: 'Storyboard & Scenes',
  research: 'Research & Script',
  timeline: 'Timeline & Preview',
  adapters: 'Profiles & Schemas',
}

export function App() {
  const [projects, setProjects] = useState<ProjectSummary[]>([])
  const [activeProjectId, setActiveProjectId] = useState<string | null>(null)
  const [activeProfile, setActiveProfile] = useState<string>('')
  const [project, setProject] = useState<ProjectSnapshot | null>(null)
  const [adapters, setAdapters] = useState<AdapterDescriptor[]>([])
  const [jobs, setJobs] = useState<JobRecord[]>([])
  const [sseConnected, setSseConnected] = useState(false)
  const [activeTab, setActiveTab] = useState<StudioTab>('storyboard')
  const [newProjectOpen, setNewProjectOpen] = useState(false)
  const [compareSceneId, setCompareSceneId] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [announcement, setAnnouncement] = useState('')

  const activeProjectIdRef = useRef<string | null>(null)
  const activeProfileRef = useRef<string>('')
  const completedJobIdsRef = useRef<Set<string>>(new Set())

  activeProjectIdRef.current = activeProjectId
  activeProfileRef.current = activeProfile

  const announce = useCallback((message: string) => {
    setAnnouncement('')
    window.setTimeout(() => setAnnouncement(message), 10)
  }, [])

  const refreshProject = useCallback(async (projectId: string, profileOverride?: string) => {
    const snap = await fetchProject(projectId, profileOverride)
    setProject(snap)
    setActiveProfile(snap.active_profile)
  }, [])

  const refreshProjectList = useCallback(async () => {
    const list = await fetchProjects()
    setProjects(list)
    return list
  }, [])

  useEffect(() => {
    let cancelled = false
    const bootstrap = async () => {
      setLoading(true)
      setError(null)
      try {
        const [projList, adapterList, jobPayload] = await Promise.all([
          fetchProjects(),
          fetchAdapters(),
          fetchJobs(),
        ])
        if (cancelled) return
        setProjects(projList)
        setAdapters(adapterList)
        setJobs(jobPayload.jobs)
        for (const j of jobPayload.jobs) {
          if (j.status === 'completed' || j.status === 'failed') {
            completedJobIdsRef.current.add(j.id)
          }
        }
        if (projList.length > 0) {
          const initialId = projList[0].project_id
          setActiveProjectId(initialId)
          const snap = await fetchProject(initialId)
          if (!cancelled) {
            setProject(snap)
            setActiveProfile(snap.active_profile)
          }
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Unable to connect to OpenFrame API server.')
        }
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    void bootstrap()
    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    const unsubscribe = subscribeToEvents(
      (payload) => {
        if (payload.event === 'snapshot' && payload.jobs) {
          setJobs(payload.jobs)
          return
        }
        if (payload.event === 'job_updated' && payload.job) {
          const updated = payload.job
          setJobs((prev) => {
            const exists = prev.some((item) => item.id === updated.id)
            if (!exists) return [updated, ...prev]
            return prev.map((item) => (item.id === updated.id ? updated : item))
          })
          if (
            (updated.status === 'completed' || updated.status === 'failed') &&
            !completedJobIdsRef.current.has(updated.id)
          ) {
            completedJobIdsRef.current.add(updated.id)
            announce(
              updated.status === 'completed'
                ? `${updated.kind} job completed for ${updated.project_id}.`
                : `${updated.kind} job failed: ${updated.error ?? 'Unknown error'}.`,
            )
            void refreshProjectList()
            if (activeProjectIdRef.current === updated.project_id) {
              void refreshProject(updated.project_id, activeProfileRef.current || undefined)
            }
          }
        }
      },
      (connected) => setSseConnected(connected),
    )
    return unsubscribe
  }, [announce, refreshProject, refreshProjectList])

  useEffect(() => {
    if (project) {
      document.title = `${project.manifest.name} — ${TAB_LABELS[activeTab]} | OpenFrame Studio`
    } else {
      document.title = 'OpenFrame Studio — Open-Source AI Video Production'
    }
  }, [project, activeTab])

  const busy = useMemo(
    () =>
      jobs.some(
        (j) =>
          j.project_id === activeProjectId &&
          (j.status === 'queued' || j.status === 'running'),
      ),
    [jobs, activeProjectId],
  )

  const profileNames = useMemo(
    () => (project ? Object.keys(project.profiles.profiles) : []),
    [project],
  )

  const compareScene = useMemo(
    () => project?.scenes.find((s) => s.id === compareSceneId) ?? null,
    [project, compareSceneId],
  )

  const handleSelectProject = async (nextId: string) => {
    setError(null)
    setActiveProjectId(nextId)
    setCompareSceneId(null)
    try {
      await refreshProject(nextId)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load project.')
    }
  }

  const handleSelectProfile = async (nextProfile: string) => {
    if (!activeProjectId) return
    setActiveProfile(nextProfile)
    try {
      await refreshProject(activeProjectId, nextProfile)
      announce(`Switched execution profile view to ${nextProfile}.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to switch profile.')
    }
  }

  const handleCreateProject = async (payload: {
    title: string
    topic?: string
    empty_scenes: boolean
  }) => {
    const snap = await createProject(payload)
    await refreshProjectList()
    setActiveProjectId(snap.project_id)
    setProject(snap)
    setActiveProfile(snap.active_profile)
    setActiveTab('storyboard')
    announce(`Created project ${snap.manifest.name}.`)
  }

  const handleSubmitJob = async (submission: JobSubmission) => {
    if (!activeProjectId) return
    setError(null)
    try {
      const job = await submitJob(activeProjectId, {
        ...submission,
        profile: activeProfile || undefined,
      })
      setJobs((prev) => (prev.some((j) => j.id === job.id) ? prev : [job, ...prev]))
      announce(`Queued ${submission.kind} job.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to submit job.')
    }
  }

  const handleSaveScene = async (sceneId: string, updated: SceneSpec) => {
    if (!activeProjectId) return
    const snap = await saveScene(activeProjectId, sceneId, updated)
    setProject(snap)
    announce(`Saved scene ${updated.title}.`)
  }

  const handleCreateScene = async (scene: SceneSpec) => {
    if (!activeProjectId) return
    setError(null)
    try {
      const snap = await createScene(activeProjectId, scene)
      setProject(snap)
      announce(`Added scene ${scene.title}.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to add scene.')
    }
  }

  const handleDeleteScene = async (sceneId: string) => {
    if (!activeProjectId) return
    setError(null)
    try {
      const snap = await deleteScene(activeProjectId, sceneId)
      setProject(snap)
      if (compareSceneId === sceneId) setCompareSceneId(null)
      announce(`Removed scene ${sceneId}.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to remove scene.')
    }
  }

  const handleGenerateTake = async (sceneId: string, kind: 'image' | 'audio') => {
    await handleSubmitJob({
      kind: kind === 'image' ? 'take_image' : 'take_audio',
      scene_id: sceneId,
    })
  }

  const handleSelectTake = async (sceneId: string, kind: 'image' | 'audio', takeId: string) => {
    if (!activeProjectId) return
    setError(null)
    try {
      const snap = await selectTake(
        activeProjectId,
        sceneId,
        kind,
        takeId,
        activeProfile || undefined,
      )
      setProject(snap)
      announce(`Activated ${kind} take ${takeId} on scene ${sceneId}.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to select take.')
    }
  }

  const handleSaveManifest = async (updated: ProjectManifest) => {
    if (!activeProjectId) return
    setError(null)
    try {
      const snap = await saveManifest(activeProjectId, updated)
      setProject(snap)
      setActiveProfile(snap.active_profile)
      await refreshProjectList()
      announce('Saved project settings.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save project settings.')
    }
  }

  const handleSaveResearch = async (brief: ResearchBrief) => {
    if (!activeProjectId) return
    setError(null)
    try {
      const snap = await saveResearch(activeProjectId, brief)
      setProject(snap)
      announce('Saved research brief.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save research brief.')
    }
  }

  const handleSaveNarrative = async (markdown: string) => {
    if (!activeProjectId) return
    setError(null)
    try {
      const snap = await saveNarrative(activeProjectId, markdown)
      setProject(snap)
      announce('Saved narrative Markdown.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save narrative.')
    }
  }

  return (
    <div className="studio-shell">
      <a href="#studio-main-heading" className="skip-link visually-hidden">
        Skip to main workspace
      </a>

      <header className="studio-topbar">
        <div className="topbar-brand">
          <svg
            className="brand-mark"
            viewBox="0 0 28 28"
            fill="none"
            aria-hidden="true"
          >
            <rect x="3" y="5" width="22" height="18" rx="3" stroke="currentColor" strokeWidth="2.2" />
            <line x1="8" y1="5" x2="8" y2="23" stroke="currentColor" strokeWidth="1.6" />
            <line x1="20" y1="5" x2="20" y2="23" stroke="currentColor" strokeWidth="1.6" />
            <polygon points="12,10.5 18,14 12,17.5" fill="currentColor" />
          </svg>
          <span className="brand-name">OpenFrame Studio</span>
          <span className="brand-version">v0.2.0-dev</span>
        </div>

        <div className="topbar-controls">
          {projects.length > 0 && (
            <div className="topbar-field">
              <label htmlFor="project-switcher">Project</label>
              <select
                id="project-switcher"
                value={activeProjectId ?? ''}
                onChange={(e) => void handleSelectProject(e.target.value)}
              >
                {projects.map((item) => (
                  <option key={item.project_id} value={item.project_id}>
                    {item.name}
                  </option>
                ))}
              </select>
            </div>
          )}

          {project && (
            <div className="topbar-field">
              <label htmlFor="profile-switcher">Profile</label>
              <select
                id="profile-switcher"
                value={activeProfile}
                onChange={(e) => void handleSelectProfile(e.target.value)}
              >
                {profileNames.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>

        <div className="topbar-actions">
          <button
            type="button"
            id="btn-new-project"
            className="btn btn-compact"
            onClick={() => setNewProjectOpen(true)}
          >
            New Project
          </button>
          {project && (
            <button
              type="button"
              id="btn-topbar-build"
              className="btn btn-primary btn-compact"
              disabled={busy}
              onClick={() => void handleSubmitJob({ kind: 'build', stage: 'render' })}
            >
              {busy ? 'Running...' : 'Build & Render'}
            </button>
          )}
        </div>
      </header>

      <main className="studio-workspace">
        {error && (
          <div className="status-banner status-banner-error" role="alert">
            {error}
          </div>
        )}

        {loading ? (
          <div className="empty-state">
            <h1 id="studio-main-heading" tabIndex={-1}>
              Loading OpenFrame Studio
            </h1>
            <p>Connecting to the local pipeline server...</p>
          </div>
        ) : !project ? (
          <div className="empty-state">
            <h1 id="studio-main-heading" tabIndex={-1}>
              OpenFrame Local Workspace
            </h1>
            <p>
              No projects found yet. Create a Git-friendly OpenFrame project to edit scripts,
              compare visual and audio takes, preview timelines, and render locally.
            </p>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => setNewProjectOpen(true)}
            >
              Create First Project
            </button>
          </div>
        ) : (
          <>
            <div className="workspace-header">
              <div>
                <h1 id="studio-main-heading" tabIndex={-1}>
                  {project.manifest.name}
                </h1>
                <p className="workspace-subtitle">
                  {project.manifest.resolution.width}×{project.manifest.resolution.height} ·{' '}
                  {project.manifest.fps} fps · {project.scenes.length} scene(s) ·{' '}
                  <span className="mono">{project.manifest.slug}</span>
                </p>
              </div>
              {project.exports.has_video && (
                <button
                  type="button"
                  className="btn btn-compact"
                  onClick={() => setActiveTab('timeline')}
                >
                  Open Rendered MP4
                </button>
              )}
            </div>

            <nav className="workspace-nav" aria-label="Workspace views">
              {(['storyboard', 'research', 'timeline', 'adapters'] as StudioTab[]).map((tab) => (
                <button
                  key={tab}
                  type="button"
                  className="nav-tab"
                  aria-current={activeTab === tab ? 'page' : undefined}
                  onClick={() => setActiveTab(tab)}
                >
                  {TAB_LABELS[tab]}
                </button>
              ))}
            </nav>

            {activeTab === 'storyboard' && (
              <StoryboardView
                projectId={project.project_id}
                scenes={project.scenes}
                busy={busy}
                onSaveScene={handleSaveScene}
                onCreateScene={handleCreateScene}
                onDeleteScene={handleDeleteScene}
                onGenerateTake={handleGenerateTake}
                onOpenCompare={(scene) => setCompareSceneId(scene.id)}
              />
            )}

            {activeTab === 'research' && (
              <ResearchScriptView
                manifest={project.manifest}
                profileNames={profileNames}
                research={project.research}
                narrative={project.narrative}
                busy={busy}
                onSaveManifest={handleSaveManifest}
                onSaveResearch={handleSaveResearch}
                onSaveNarrative={handleSaveNarrative}
                onRegenerateScript={() =>
                  handleSubmitJob({
                    kind: 'build',
                    stage: 'script',
                    regenerate_script: true,
                  })
                }
              />
            )}

            {activeTab === 'timeline' && (
              <TimelinePreviewView
                projectId={project.project_id}
                manifest={project.manifest}
                scenes={project.scenes}
                timeline={project.timeline}
                exportsInfo={project.exports}
                busy={busy}
                onRenderNow={() => handleSubmitJob({ kind: 'build', stage: 'render' })}
              />
            )}

            {activeTab === 'adapters' && (
              <AdaptersSchemaView
                profiles={project.profiles}
                activeProfile={activeProfile}
                adapters={adapters}
              />
            )}
          </>
        )}
      </main>

      <RenderQueueAside
        dagStatus={project?.dag_status ?? []}
        jobs={jobs}
        sseConnected={sseConnected}
        busy={busy || !project}
        onBuildAndRender={() => handleSubmitJob({ kind: 'build', stage: 'render' })}
        onCompileTimeline={() => handleSubmitJob({ kind: 'build', stage: 'timeline' })}
        onForceRebuild={() => handleSubmitJob({ kind: 'build', stage: 'render', force: true })}
      />

      <NewProjectDialog
        open={newProjectOpen}
        onClose={() => setNewProjectOpen(false)}
        onCreate={handleCreateProject}
      />

      <TakeCompareDialog
        projectId={project?.project_id ?? ''}
        scene={compareScene}
        busy={busy}
        onClose={() => setCompareSceneId(null)}
        onSelectTake={handleSelectTake}
        onGenerateTake={handleGenerateTake}
      />

      <div role="status" aria-live="polite" className="visually-hidden">
        {announcement}
      </div>
    </div>
  )
}

export default App
