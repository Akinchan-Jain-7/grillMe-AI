import { Mic, Square } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { formatSeconds } from '@/lib/format'

const MAX_SECONDS = 120

/** Records up to 2 minutes with MediaRecorder and hands the audio to `onRecorded`.
 *  Audio is sent once for transcription and never stored (server side or here). */
export function VoiceRecorder({
  onRecorded,
  disabled,
}: {
  onRecorded: (audio: Blob, fileName: string) => void
  disabled?: boolean
}) {
  const [recording, setRecording] = useState(false)
  const [seconds, setSeconds] = useState(0)
  const recorderRef = useRef<MediaRecorder | null>(null)
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null)

  useEffect(
    () => () => {
      if (timerRef.current) clearInterval(timerRef.current)
      recorderRef.current?.stream.getTracks().forEach((t) => {
        t.stop()
      })
    },
    [],
  )

  async function start() {
    if (typeof MediaRecorder === 'undefined' || !('mediaDevices' in navigator)) {
      toast.error("Your browser can't record audio. Type your answer instead.")
      return
    }
    let stream: MediaStream
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    } catch {
      toast.error('Microphone access was blocked. Allow it in your browser to answer by voice.')
      return
    }
    const recorder = new MediaRecorder(stream)
    const chunks: Blob[] = []
    recorder.ondataavailable = (e) => {
      if (e.data.size > 0) chunks.push(e.data)
    }
    recorder.onstop = () => {
      stream.getTracks().forEach((t) => {
        t.stop()
      })
      if (timerRef.current) clearInterval(timerRef.current)
      setRecording(false)
      const type = recorder.mimeType || 'audio/webm'
      const ext = type.includes('mp4') ? 'm4a' : type.includes('ogg') ? 'ogg' : 'webm'
      if (chunks.length) onRecorded(new Blob(chunks, { type }), `answer.${ext}`)
    }
    recorderRef.current = recorder
    recorder.start()
    setSeconds(0)
    setRecording(true)
    timerRef.current = setInterval(() => {
      setSeconds((s) => {
        if (s + 1 >= MAX_SECONDS) recorder.stop()
        return s + 1
      })
    }, 1000)
  }

  if (recording) {
    return (
      <Button
        variant="danger"
        size="sm"
        onClick={() => {
          recorderRef.current?.stop()
        }}
        aria-label="Stop recording and submit"
      >
        <Square className="size-4" aria-hidden /> Stop · {formatSeconds(seconds)} /{' '}
        {formatSeconds(MAX_SECONDS)}
      </Button>
    )
  }
  return (
    <Button variant="secondary" size="sm" disabled={disabled} onClick={() => void start()}>
      <Mic className="size-4" aria-hidden /> Answer by voice
    </Button>
  )
}
