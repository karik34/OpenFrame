import { useEffect, useRef, useState } from 'react'

interface NewProjectDialogProps {
  open: boolean
  onClose: () => void
  onCreate: (payload: { title: string; topic?: string; empty_scenes: boolean }) => Promise<void>
}

export function NewProjectDialog({ open, onClose, onCreate }: NewProjectDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const titleInputRef = useRef<HTMLInputElement>(null)
  const [title, setTitle] = useState('')
  const [topic, setTopic] = useState('')
  const [emptyScenes, setEmptyScenes] = useState(false)
  const [titleError, setTitleError] = useState<string | null>(null)
  const [submitError, setSubmitError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    if (open && !dialog.open) {
      setTitle('')
      setTopic('')
      setEmptyScenes(false)
      setTitleError(null)
      setSubmitError(null)
      dialog.showModal()
    } else if (!open && dialog.open) {
      dialog.close()
    }
  }, [open])

  // Fallback light-dismiss for browsers without native dialog closedby support.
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

  const validateTitle = (value: string): string | null => {
    if (!value.trim()) {
      return 'Enter a project title to create a new directory.'
    }
    return null
  }

  const handleCloseEvent = () => {
    const dialog = dialogRef.current
    if (dialog) {
      dialog.returnValue = ''
    }
    onClose()
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    const error = validateTitle(title)
    if (error) {
      setTitleError(error)
      titleInputRef.current?.focus()
      return
    }
    setSubmitting(true)
    setSubmitError(null)
    try {
      await onCreate({
        title: title.trim(),
        topic: topic.trim() || undefined,
        empty_scenes: emptyScenes,
      })
      dialogRef.current?.close()
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : 'Failed to create project.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <dialog
      ref={dialogRef}
      id="new-project-dialog"
      aria-labelledby="new-project-dialog-title"
      onClose={handleCloseEvent}
      {...({ closedby: 'any' } as Record<string, string>)}
    >
      <div className="dialog-header">
        <h1 id="new-project-dialog-title">New OpenFrame Project</h1>
        <button
          type="button"
          className="btn btn-compact"
          onClick={() => dialogRef.current?.close()}
          aria-label="Close new project dialog"
        >
          Close
        </button>
      </div>

      <form onSubmit={handleSubmit} noValidate>
        <div className="dialog-body">
          {submitError && (
            <div className="status-banner status-banner-error" role="alert">
              {submitError}
            </div>
          )}

          <div className="field">
            <label htmlFor="new-project-title">
              Project title <span aria-hidden="true">*</span>
            </label>
            <input
              ref={titleInputRef}
              id="new-project-title"
              name="title"
              type="text"
              required
              autoFocus
              value={title}
              aria-invalid={titleError ? 'true' : undefined}
              aria-describedby={titleError ? 'new-project-title-error' : 'new-project-title-hint'}
              onChange={(e) => {
                setTitle(e.target.value)
                if (titleError) setTitleError(null)
              }}
              onBlur={() => {
                if (title.length > 0) setTitleError(validateTitle(title))
              }}
              placeholder="Solar Energy Explainer"
            />
            <span id="new-project-title-hint" className="field-hint">
              Creates a Git-friendly directory inside your workspace using the slugified title.
            </span>
            {titleError && (
              <span id="new-project-title-error" className="field-error" role="alert">
                {titleError}
              </span>
            )}
          </div>

          <div className="field">
            <label htmlFor="new-project-topic">Topic prompt</label>
            <input
              id="new-project-topic"
              name="topic"
              type="text"
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              placeholder="How open hardware speeds up clean energy"
              aria-describedby="new-project-topic-hint"
            />
            <span id="new-project-topic-hint" className="field-hint">
              Optional. Defaults to the project title when left blank.
            </span>
          </div>

          <div className="checkbox-row">
            <input
              id="new-project-empty-scenes"
              name="empty_scenes"
              type="checkbox"
              checked={emptyScenes}
              onChange={(e) => setEmptyScenes(e.target.checked)}
            />
            <label htmlFor="new-project-empty-scenes">
              Generate research &amp; scenes automatically from topic
            </label>
          </div>
        </div>

        <div className="dialog-footer">
          <button
            type="button"
            className="btn"
            onClick={() => dialogRef.current?.close()}
            disabled={submitting}
          >
            Cancel
          </button>
          <button type="submit" className="btn btn-primary" disabled={submitting}>
            {submitting ? 'Creating...' : 'Create Project'}
          </button>
        </div>
      </form>
    </dialog>
  )
}
