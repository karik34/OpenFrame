import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import type { ProjectSnapshot } from '../types'

function makeSnapshot(): ProjectSnapshot {
  return {
    project_id: 'openframe-demo',
    manifest: {
      schema_version: '0.1',
      name: 'OpenFrame Demo',
      slug: 'openframe-demo',
      topic: 'Open Source Video',
      default_profile: 'local-mock',
      fps: 24,
      resolution: { width: 1280, height: 720 },
      style: {
        visual_style: 'editorial',
        negative_prompt: 'blurry',
        voice: 'default',
        burn_captions: true,
      },
    },
    profiles: {
      profiles: {
        'local-mock': {
          description: 'Offline zero-GPU profile',
          text: { provider: 'mock-text', options: {} },
          speech: { provider: 'tone-speech', options: {} },
          alignment: { provider: 'deterministic-align', options: {} },
          image: { provider: 'procedural-image', options: {} },
          video: null,
          renderer: { provider: 'ffmpeg', options: {} },
        },
      },
    },
    active_profile: 'local-mock',
    research: {
      topic: 'Open Source Video',
      summary: 'A summary brief.',
      key_points: ['Git-friendly files'],
      sources: ['https://github.com/karik34/OpenFrame'],
    },
    narrative: '# OpenFrame Demo\n',
    scenes: [
      {
        id: '01-intro',
        title: 'Welcome to OpenFrame',
        narration: 'Meet OpenFrame.',
        visual_prompt: 'Minimalist studio desk',
        negative_prompt: null,
        seed: 101,
        motion: 'zoom_in',
        transition: 'cut',
        padding_sec: 0.25,
        voice: null,
        active_audio_take: 'aud-1',
        active_image_take: 'img-2',
        audio_takes: [
          {
            take_id: 'aud-1',
            asset_path: 'assets/audio/01-intro_aud1.wav',
            sha256: 'aaa',
            provider: 'tone-speech+deterministic-align',
            created_at: '2026-12-27T00:00:00Z',
            metadata: { duration_sec: 2.2 },
          },
        ],
        image_takes: [
          {
            take_id: 'img-1',
            asset_path: 'assets/images/01-intro_img1.png',
            sha256: 'bbb',
            provider: 'procedural-image',
            created_at: '2026-12-27T00:00:00Z',
            metadata: { seed: 101, width: 1280, height: 720 },
          },
          {
            take_id: 'img-2',
            asset_path: 'assets/images/01-intro_img2.png',
            sha256: 'ccc',
            provider: 'procedural-image',
            created_at: '2026-12-27T00:01:00Z',
            metadata: { seed: 909, width: 1280, height: 720 },
          },
        ],
      },
      {
        id: '02-modular-workflow',
        title: 'Modular & Provider Agnostic',
        narration: 'Swap local models freely.',
        visual_prompt: 'Geometric glowing nodes',
        negative_prompt: null,
        seed: 202,
        motion: 'pan_right',
        transition: 'cut',
        padding_sec: 0.25,
        voice: null,
        active_audio_take: null,
        active_image_take: null,
        audio_takes: [],
        image_takes: [],
      },
      {
        id: '03-community-future',
        title: 'Built for the Community',
        narration: 'Open video production for everyone.',
        visual_prompt: 'Collaborative filmmakers wide shot',
        negative_prompt: null,
        seed: 303,
        motion: 'zoom_out',
        transition: 'cut',
        padding_sec: 0.35,
        voice: null,
        active_audio_take: null,
        active_image_take: null,
        audio_takes: [],
        image_takes: [],
      },
    ],
    timeline: {
      schema_version: '0.1',
      project_slug: 'openframe-demo',
      fps: 24,
      resolution: { width: 1280, height: 720 },
      total_duration_sec: 2.45,
      burn_captions: true,
      video_track: [
        {
          id: 'video:01-intro',
          scene_id: '01-intro',
          asset_path: 'assets/images/01-intro_img2.png',
          start_sec: 0,
          duration_sec: 2.45,
          motion: 'zoom_in',
          transition: 'cut',
        },
      ],
      narration_track: [
        {
          id: 'audio:01-intro',
          scene_id: '01-intro',
          asset_path: 'assets/audio/01-intro_aud1.wav',
          start_sec: 0,
          duration_sec: 2.2,
          gain_db: 0,
        },
      ],
      captions: [
        {
          index: 1,
          start_sec: 0,
          end_sec: 2.2,
          text: 'Meet OpenFrame.',
        },
      ],
    },
    dag_status: [
      { node_id: 'research', stage: 'research', cached: true, reason: 'cached' },
      { node_id: 'visuals:01-intro', stage: 'visuals', cached: true, reason: 'cached' },
      { node_id: 'render', stage: 'render', cached: false, reason: 'upstream node dirty' },
    ],
    exports: {
      has_video: true,
      video_url: '/api/projects/openframe-demo/files/exports/openframe-demo.mp4?sha=abc12345',
      captions_url: '/api/projects/openframe-demo/files/exports/openframe-demo.srt?sha=abc12345',
      vtt_url: '/api/projects/openframe-demo/captions.vtt?sha=abc12345',
    },
  }
}

describe('OpenFrame Studio App', () => {
  let fetchMock: ReturnType<typeof vi.fn>
  let snapshot: ProjectSnapshot

  beforeEach(() => {
    snapshot = makeSnapshot()
    fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      const method = (init?.method ?? 'GET').toUpperCase()

      if (url === '/api/projects' && method === 'GET') {
        return new Response(
          JSON.stringify([
            {
              project_id: snapshot.project_id,
              name: snapshot.manifest.name,
              slug: snapshot.manifest.slug,
              topic: snapshot.manifest.topic,
              default_profile: snapshot.manifest.default_profile,
              fps: snapshot.manifest.fps,
              resolution: snapshot.manifest.resolution,
              scene_count: snapshot.scenes.length,
              has_video: snapshot.exports.has_video,
            },
          ]),
          { status: 200 },
        )
      }
      if (url === '/api/adapters' && method === 'GET') {
        return new Response(
          JSON.stringify([
            { name: 'mock-text', capability: 'text', description: 'Offline mock text' },
            { name: 'ffmpeg', capability: 'renderer', description: 'FFmpeg renderer' },
          ]),
          { status: 200 },
        )
      }
      if (url === '/api/jobs' && method === 'GET') {
        return new Response(JSON.stringify({ jobs: [] }), { status: 200 })
      }
      if (url.startsWith('/api/projects/openframe-demo') && method === 'GET') {
        return new Response(JSON.stringify(snapshot), { status: 200 })
      }
      if (url === '/api/projects/openframe-demo/scenes/02-modular-workflow' && method === 'PUT') {
        const body = JSON.parse(String(init?.body))
        snapshot = {
          ...snapshot,
          scenes: snapshot.scenes.map((s) => (s.id === '02-modular-workflow' ? body : s)),
        }
        return new Response(JSON.stringify(snapshot), { status: 200 })
      }
      if (url === '/api/projects/openframe-demo/scenes/01-intro/takes/select' && method === 'POST') {
        const body = JSON.parse(String(init?.body))
        snapshot = {
          ...snapshot,
          scenes: snapshot.scenes.map((s) =>
            s.id === '01-intro' ? { ...s, active_image_take: body.take_id } : s,
          ),
        }
        return new Response(JSON.stringify(snapshot), { status: 200 })
      }
      if (url === '/api/projects/openframe-demo/jobs' && method === 'POST') {
        return new Response(
          JSON.stringify({
            id: 'job-001',
            project_id: 'openframe-demo',
            kind: 'build',
            status: 'queued',
            created_at: '2026-12-27T00:05:00Z',
            started_at: null,
            finished_at: null,
            progress_pct: 0,
            error: null,
            events: [
              {
                timestamp: '2026-12-27T00:05:00Z',
                type: 'queued',
                message: 'Queued build job',
                node_id: null,
                cached: null,
                progress_pct: 0,
              },
            ],
            result: {},
          }),
          { status: 200 },
        )
      }
      return new Response(JSON.stringify({ detail: 'Not mocked' }), { status: 404 })
    })
    vi.stubGlobal('fetch', fetchMock)
  })

  it('renders project workspace, single h1, DAG rail, and 3 storyboard scenes', async () => {
    render(<App />)

    const heading = await screen.findByRole('heading', { level: 1, name: 'OpenFrame Demo' })
    expect(heading).toBeInTheDocument()
    expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1)
    expect(screen.getByText('Welcome to OpenFrame')).toBeInTheDocument()
    expect(screen.getByText('Modular & Provider Agnostic')).toBeInTheDocument()
    expect(screen.getByText('Built for the Community')).toBeInTheDocument()
    expect(screen.getByText('visuals:01-intro')).toBeInTheDocument()
    expect(screen.getByText('● DIRTY')).toBeInTheDocument()
  })

  it('edits scene visual prompt and submits PUT update on Save Scene', async () => {
    const user = userEvent.setup()
    render(<App />)

    await screen.findByRole('heading', { level: 1, name: 'OpenFrame Demo' })
    const scene2Card = screen.getByRole('article', { name: 'Modular & Provider Agnostic' })
    const promptBox = within(scene2Card).getByLabelText('Visual prompt')
    await user.clear(promptBox)
    await user.type(promptBox, 'Glass prism over dark desk')
    await user.click(within(scene2Card).getByRole('button', { name: 'Save Scene' }))

    await waitFor(() => {
      const call = fetchMock.mock.calls.find(
        ([u, init]) =>
          String(u) === '/api/projects/openframe-demo/scenes/02-modular-workflow' &&
          init?.method === 'PUT',
      )
      expect(call).toBeDefined()
      const payload = JSON.parse(String(call?.[1]?.body))
      expect(payload.visual_prompt).toBe('Glass prism over dark desk')
    })
  })

  it('opens native Compare Takes dialog and switches active visual take', async () => {
    const user = userEvent.setup()
    render(<App />)

    await screen.findByRole('heading', { level: 1, name: 'OpenFrame Demo' })
    await user.click(screen.getByRole('button', { name: /Compare Takes \(2 visual · 1 audio\)/i }))

    const dialog = screen.getByRole('dialog', { name: /Compare Takes — Welcome to OpenFrame/i })
    expect(dialog).toHaveAttribute('open')

    await user.click(within(dialog).getByRole('button', { name: 'Set Active Visual Take' }))
    await waitFor(() => {
      const call = fetchMock.mock.calls.find(
        ([u, init]) =>
          String(u) === '/api/projects/openframe-demo/scenes/01-intro/takes/select' &&
          init?.method === 'POST',
      )
      expect(call).toBeDefined()
      const payload = JSON.parse(String(call?.[1]?.body))
      expect(payload).toMatchObject({ kind: 'image', take_id: 'img-1' })
    })
  })

  it('switches to Timeline & Preview, toggles Rendered MP4 player, and triggers Build & Render', async () => {
    const user = userEvent.setup()
    render(<App />)

    await screen.findByRole('heading', { level: 1, name: 'OpenFrame Demo' })
    await user.click(screen.getByRole('button', { name: 'Timeline & Preview' }))

    expect(screen.getByText('Video Track')).toBeInTheDocument()
    expect(screen.getByText('Narration')).toBeInTheDocument()
    expect(screen.getByText('Captions')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Play' })).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Rendered MP4 Output' }))
    expect(screen.getByRole('link', { name: 'Download MP4' })).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Build & Render MP4' }))
    await waitFor(() => {
      const call = fetchMock.mock.calls.find(
        ([u, init]) => String(u) === '/api/projects/openframe-demo/jobs' && init?.method === 'POST',
      )
      expect(call).toBeDefined()
    })
    expect(await screen.findByText(/#job-001/i)).toBeInTheDocument()
  })
})
