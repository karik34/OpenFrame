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

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, {
    ...init,
    headers: {
      ...(init?.body ? { 'Content-Type': 'application/json' } : {}),
      ...init?.headers,
    },
  })
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`
    try {
      const data = await response.json()
      if (typeof data?.detail === 'string') {
        detail = data.detail
      } else if (Array.isArray(data?.detail)) {
        detail = data.detail.map((item: { msg?: string }) => item.msg ?? 'Invalid input').join('; ')
      }
    } catch {
      // Keep status text fallback when response isn't JSON.
    }
    throw new Error(detail)
  }
  return (await response.json()) as T
}

export function fetchProjects(): Promise<ProjectSummary[]> {
  return requestJson<ProjectSummary[]>('/api/projects')
}

export function createProject(payload: {
  title: string
  topic?: string
  empty_scenes?: boolean
}): Promise<ProjectSnapshot> {
  return requestJson<ProjectSnapshot>('/api/projects', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function fetchProject(projectId: string, profile?: string): Promise<ProjectSnapshot> {
  const query = profile ? `?profile=${encodeURIComponent(profile)}` : ''
  return requestJson<ProjectSnapshot>(`/api/projects/${encodeURIComponent(projectId)}${query}`)
}

export function saveManifest(projectId: string, manifest: ProjectManifest): Promise<ProjectSnapshot> {
  return requestJson<ProjectSnapshot>(`/api/projects/${encodeURIComponent(projectId)}/manifest`, {
    method: 'PUT',
    body: JSON.stringify(manifest),
  })
}

export function saveResearch(projectId: string, brief: ResearchBrief): Promise<ProjectSnapshot> {
  return requestJson<ProjectSnapshot>(`/api/projects/${encodeURIComponent(projectId)}/research`, {
    method: 'PUT',
    body: JSON.stringify(brief),
  })
}

export function saveNarrative(projectId: string, markdown: string): Promise<ProjectSnapshot> {
  return requestJson<ProjectSnapshot>(`/api/projects/${encodeURIComponent(projectId)}/narrative`, {
    method: 'PUT',
    body: JSON.stringify({ markdown }),
  })
}

export function createScene(projectId: string, scene: SceneSpec): Promise<ProjectSnapshot> {
  return requestJson<ProjectSnapshot>(`/api/projects/${encodeURIComponent(projectId)}/scenes`, {
    method: 'POST',
    body: JSON.stringify(scene),
  })
}

export function saveScene(
  projectId: string,
  sceneId: string,
  scene: SceneSpec,
): Promise<ProjectSnapshot> {
  return requestJson<ProjectSnapshot>(
    `/api/projects/${encodeURIComponent(projectId)}/scenes/${encodeURIComponent(sceneId)}`,
    {
      method: 'PUT',
      body: JSON.stringify(scene),
    },
  )
}

export function deleteScene(projectId: string, sceneId: string): Promise<ProjectSnapshot> {
  return requestJson<ProjectSnapshot>(
    `/api/projects/${encodeURIComponent(projectId)}/scenes/${encodeURIComponent(sceneId)}`,
    {
      method: 'DELETE',
    },
  )
}

export function selectTake(
  projectId: string,
  sceneId: string,
  kind: 'image' | 'audio',
  takeId: string,
  profile?: string,
): Promise<ProjectSnapshot> {
  return requestJson<ProjectSnapshot>(
    `/api/projects/${encodeURIComponent(projectId)}/scenes/${encodeURIComponent(sceneId)}/takes/select`,
    {
      method: 'POST',
      body: JSON.stringify({ kind, take_id: takeId, profile }),
    },
  )
}

export function fetchAdapters(): Promise<AdapterDescriptor[]> {
  return requestJson<AdapterDescriptor[]>('/api/adapters')
}

export function fetchJobs(): Promise<{ jobs: JobRecord[] }> {
  return requestJson<{ jobs: JobRecord[] }>('/api/jobs')
}

export function submitJob(projectId: string, submission: JobSubmission): Promise<JobRecord> {
  return requestJson<JobRecord>(`/api/projects/${encodeURIComponent(projectId)}/jobs`, {
    method: 'POST',
    body: JSON.stringify(submission),
  })
}

export interface SsePayload {
  event: 'snapshot' | 'job_updated'
  jobs?: JobRecord[]
  job?: JobRecord
}

export function subscribeToEvents(
  onPayload: (payload: SsePayload) => void,
  onStatusChange?: (connected: boolean) => void,
): () => void {
  const source = new EventSource('/api/events')
  source.onopen = () => onStatusChange?.(true)
  source.onerror = () => onStatusChange?.(false)
  source.onmessage = (event: MessageEvent<string>) => {
    try {
      const parsed = JSON.parse(event.data) as SsePayload
      onStatusChange?.(true)
      onPayload(parsed)
    } catch {
      // Ignore malformed keepalive chunks.
    }
  }
  return () => {
    source.close()
  }
}
