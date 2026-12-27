import comfyuiAdapterSchema from './schemas/comfyui_adapter.schema.json'
import lockfileSchema from './schemas/lockfile.schema.json'
import profilesConfigSchema from './schemas/profiles_config.schema.json'
import projectManifestSchema from './schemas/project_manifest.schema.json'
import researchBriefSchema from './schemas/research_brief.schema.json'
import sceneSpecSchema from './schemas/scene_spec.schema.json'
import timelineIrSchema from './schemas/timeline_ir.schema.json'

export type MotionPreset = 'static' | 'zoom_in' | 'zoom_out' | 'pan_left' | 'pan_right'
export type TransitionType = 'cut' | 'crossfade'

export interface Resolution {
  width: number
  height: number
}

export interface StyleConfig {
  visual_style: string
  negative_prompt: string
  voice: string
  burn_captions: boolean
}

export interface TakeRecord {
  take_id: string
  asset_path: string
  sha256: string
  provider: string
  created_at: string
  metadata: Record<string, unknown>
}

export interface SceneSpec {
  id: string
  title: string
  narration: string
  visual_prompt: string
  negative_prompt: string | null
  seed: number
  motion: MotionPreset
  transition: TransitionType
  padding_sec: number
  voice: string | null
  active_audio_take: string | null
  active_image_take: string | null
  audio_takes: TakeRecord[]
  image_takes: TakeRecord[]
}

export interface ResearchBrief {
  topic: string
  summary: string
  key_points: string[]
  sources: string[]
}

export interface ProjectManifest {
  schema_version: string
  name: string
  slug: string
  topic: string
  default_profile: string
  fps: number
  resolution: Resolution
  style: StyleConfig
}

export interface ProviderBinding {
  provider: string
  options: Record<string, unknown>
}

export interface ExecutionProfile {
  description: string
  text: ProviderBinding
  speech: ProviderBinding
  alignment: ProviderBinding
  image: ProviderBinding
  video: ProviderBinding | null
  renderer: ProviderBinding
}

export interface ProfilesConfig {
  profiles: Record<string, ExecutionProfile>
}

export interface CaptionCue {
  index: number
  start_sec: number
  end_sec: number
  text: string
}

export interface VideoClip {
  id: string
  scene_id: string
  asset_path: string
  start_sec: number
  duration_sec: number
  motion: MotionPreset
  transition: TransitionType
}

export interface AudioClip {
  id: string
  scene_id: string
  asset_path: string
  start_sec: number
  duration_sec: number
  gain_db: number
}

export interface TimelineIR {
  schema_version: string
  project_slug: string
  fps: number
  resolution: Resolution
  total_duration_sec: number
  burn_captions: boolean
  video_track: VideoClip[]
  narration_track: AudioClip[]
  captions: CaptionCue[]
}

export interface NodeStatus {
  node_id: string
  stage: string
  cached: boolean
  reason: string
}

export interface ProjectExports {
  has_video: boolean
  video_url: string | null
  captions_url: string | null
  vtt_url: string
}

export interface ProjectSummary {
  project_id: string
  name: string
  slug: string
  topic: string
  default_profile: string
  fps: number
  resolution: Resolution
  scene_count: number
  has_video: boolean
}

export interface ProjectSnapshot {
  project_id: string
  manifest: ProjectManifest
  profiles: ProfilesConfig
  active_profile: string
  research: ResearchBrief | null
  narrative: string
  scenes: SceneSpec[]
  timeline: TimelineIR | null
  dag_status: NodeStatus[]
  exports: ProjectExports
}

export interface AdapterDescriptor {
  name: string
  capability: string
  description: string
}

export type JobKind = 'build' | 'render' | 'take_image' | 'take_audio'

export interface JobSubmission {
  kind: JobKind
  profile?: string | null
  stage?: string
  force?: boolean
  regenerate_script?: boolean
  scene_id?: string | null
  seed?: number | null
  voice?: string | null
}

export interface JobEvent {
  timestamp: string
  type: string
  message: string
  node_id: string | null
  cached: boolean | null
  progress_pct: number | null
}

export interface JobRecord {
  id: string
  project_id: string
  kind: JobKind
  status: 'queued' | 'running' | 'completed' | 'failed'
  created_at: string
  started_at: string | null
  finished_at: string | null
  progress_pct: number
  error: string | null
  events: JobEvent[]
  result: Record<string, unknown>
}

export const MOTION_PRESETS = sceneSpecSchema.$defs.MotionPreset.enum as MotionPreset[]
export const TRANSITION_TYPES = sceneSpecSchema.$defs.TransitionType.enum as TransitionType[]
export const MOTION_DESCRIPTION = sceneSpecSchema.properties.motion.description

export const EXPORTED_SCHEMAS: Record<string, unknown> = {
  project_manifest: projectManifestSchema,
  profiles_config: profilesConfigSchema,
  scene_spec: sceneSpecSchema,
  research_brief: researchBriefSchema,
  timeline_ir: timelineIrSchema,
  lockfile: lockfileSchema,
  comfyui_adapter: comfyuiAdapterSchema,
}

export function formatMotionLabel(preset: MotionPreset): string {
  switch (preset) {
    case 'static':
      return 'Static'
    case 'zoom_in':
      return 'Zoom In'
    case 'zoom_out':
      return 'Zoom Out'
    case 'pan_left':
      return 'Pan Left'
    case 'pan_right':
      return 'Pan Right'
  }
}

export function formatTimecode(seconds: number): string {
  const safe = Math.max(0, Number.isFinite(seconds) ? seconds : 0)
  const mins = Math.floor(safe / 60)
  const secs = safe - mins * 60
  return `${String(mins).padStart(2, '0')}:${secs.toFixed(1).padStart(4, '0')}`
}

export function projectAssetUrl(projectId: string, assetPath: string): string {
  return `/api/projects/${encodeURIComponent(projectId)}/files/${assetPath}`
}
