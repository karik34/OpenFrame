import '@testing-library/jest-dom/vitest'
import { vi } from 'vitest'

// Shim native HTMLDialogElement modal methods absent in jsdom.
if (typeof HTMLDialogElement !== 'undefined') {
  if (!HTMLDialogElement.prototype.showModal) {
    HTMLDialogElement.prototype.showModal = function showModal() {
      this.setAttribute('open', '')
    }
  }
  if (!HTMLDialogElement.prototype.close) {
    HTMLDialogElement.prototype.close = function close() {
      this.removeAttribute('open')
      this.dispatchEvent(new Event('close'))
    }
  }
}

// Shim HTMLMediaElement playback methods in jsdom.
if (typeof HTMLMediaElement !== 'undefined') {
  HTMLMediaElement.prototype.play = vi.fn().mockResolvedValue(undefined)
  HTMLMediaElement.prototype.pause = vi.fn()
}

// Minimal controllable EventSource stub for SSE subscription tests.
class MockEventSource {
  onopen: (() => void) | null = null
  onerror: (() => void) | null = null
  onmessage: ((event: MessageEvent<string>) => void) | null = null
  readonly url: string

  constructor(url: string) {
    this.url = url
    window.setTimeout(() => {
      this.onopen?.()
      this.onmessage?.(
        new MessageEvent('message', {
          data: JSON.stringify({ event: 'snapshot', jobs: [] }),
        }),
      )
    }, 0)
  }

  close() {
    // No-op in tests.
  }
}

vi.stubGlobal('EventSource', MockEventSource)
