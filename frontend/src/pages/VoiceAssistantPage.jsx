import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import Button from '../components/Button.jsx'
import Icon from '../components/Icon.jsx'
import { useAuth } from '../context/AuthContext.jsx'
import { PcmAudioEngine, VoiceServiceError, VoiceSocketClient } from '../services/voice.js'

const languages = [
  { value: 'en', label: 'English' },
  { value: 'yo', label: 'Yoruba' },
  { value: 'ha', label: 'Hausa' },
  { value: 'ig', label: 'Igbo' },
]

const statusLabels = {
  idle: 'Not connected',
  permission: 'Microphone permission',
  connecting: 'Connecting',
  listening: 'Listening',
  processing: 'Processing',
  speaking: 'Speaking',
  ready: 'Ready for your next turn',
  error: 'Connection issue',
}

function getPermissionError(error) {
  if (error?.name === 'NotAllowedError' || error?.name === 'SecurityError') {
    return 'Microphone access was denied. Allow microphone access in your browser settings, then try again.'
  }
  if (error?.name === 'NotFoundError' || error?.name === 'DevicesNotFoundError') {
    return 'No microphone was found. Connect a microphone and try again.'
  }
  if (error?.name === 'NotReadableError' || error?.name === 'TrackStartError') {
    return 'The microphone is unavailable or being used by another application.'
  }
  return error?.message || 'The voice session could not be started.'
}

function VoiceAssistantPage() {
  const { token, expireSession } = useAuth()
  const navigate = useNavigate()
  const [language, setLanguage] = useState('en')
  const [phase, setPhase] = useState('idle')
  const [permission, setPermission] = useState('unknown')
  const [error, setError] = useState('')
  const [transcript, setTranscript] = useState('')
  const [responseText, setResponseText] = useState('')
  const [canStartTurn, setCanStartTurn] = useState(false)
  const sessionRef = useRef(null)
  const engineRef = useRef(null)
  const captureEnabledRef = useRef(false)
  const activeRef = useRef(false)
  const startingRef = useRef(false)
  const mountedRef = useRef(false)
  const turnTranscriptRef = useRef('')
  const pendingPlaybackFinishRef = useRef(false)
  const englishTurnFinishingRef = useRef(false)
  const languageRef = useRef(language)
  languageRef.current = language

  function updatePhase(nextPhase) {
    if (mountedRef.current) setPhase(nextPhase)
  }

  function handlePlaybackEnd() {
    if (!activeRef.current || !pendingPlaybackFinishRef.current) return
    pendingPlaybackFinishRef.current = false

    if (languageRef.current === 'en') {
      englishTurnFinishingRef.current = false
      captureEnabledRef.current = true
      updatePhase('listening')
    } else {
      captureEnabledRef.current = false
      if (mountedRef.current) setCanStartTurn(true)
      updatePhase('ready')
    }
  }

  function releaseResources() {
    activeRef.current = false
    startingRef.current = false
    captureEnabledRef.current = false
    pendingPlaybackFinishRef.current = false
    englishTurnFinishingRef.current = false
    sessionRef.current?.close()
    sessionRef.current = null
    const engine = engineRef.current
    engineRef.current = null
    if (engine) void engine.close()
  }

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
      releaseResources()
    }
  }, [])

  function handleServerEvent(event) {
    if (!activeRef.current) return

    if (event.type === 'ready') {
      return
    }

    if (event.type === 'provider_status') {
      if (event.status === 'connecting') updatePhase('connecting')
      if (event.status === 'processing') {
        captureEnabledRef.current = false
        updatePhase('processing')
      }
      return
    }

    if (event.type === 'turn_started') {
      turnTranscriptRef.current = ''
      setTranscript('')
      setResponseText('')
      setError('')
      setCanStartTurn(false)
      captureEnabledRef.current = true
      updatePhase('listening')
      return
    }

    if (event.type === 'transcript' && typeof event.text === 'string') {
      if (event.speaker === 'assistant') {
        setResponseText((current) => current + event.text)
      } else if (event.complete) {
        turnTranscriptRef.current = event.text
        setTranscript(event.text)
      } else if (event.partial) {
        setTranscript(
          [turnTranscriptRef.current, event.text].filter(Boolean).join(' '),
        )
      } else if (event.final || event.speaker === 'user') {
        turnTranscriptRef.current = [
          turnTranscriptRef.current,
          event.text,
        ]
          .filter(Boolean)
          .join(' ')
        setTranscript(turnTranscriptRef.current)
      }
      return
    }

    if (event.type === 'response_text' && typeof event.text === 'string') {
      setResponseText(event.text)
      return
    }

    if (event.type === 'audio_start') {
      if (
        event.encoding !== 'pcm_s16le' ||
        !Number.isInteger(event.sample_rate) ||
        event.channels !== 1
      ) {
        setError('The voice service returned an unsupported audio format.')
        return
      }
      try {
        engineRef.current?.beginPlayback(event.sample_rate, event.channels)
      } catch (audioError) {
        setError(audioError.message)
      }
      return
    }

    if (event.type === 'audio') {
      try {
        if (
          languageRef.current === 'en' &&
          engineRef.current &&
          !engineRef.current.playbackOpen
        ) {
          engineRef.current.beginPlayback(engineRef.current.sampleRate, 1)
        }
        engineRef.current?.playPcm(event.data)
      } catch (audioError) {
        captureEnabledRef.current = false
        setError(audioError.message)
        updatePhase('error')
      }
      return
    }

    if (event.type === 'audio_end' || event.type === 'turn_complete') {
      captureEnabledRef.current = false
      pendingPlaybackFinishRef.current = true
      if (event.type === 'turn_complete') {
        englishTurnFinishingRef.current = true
      }
      try {
        engineRef.current?.finishPlayback()
      } catch (audioError) {
        pendingPlaybackFinishRef.current = false
        setError(audioError.message)
        updatePhase('error')
      }
      if (event.type === 'turn_complete') updatePhase('processing')
      return
    }

    if (event.type === 'error') {
      captureEnabledRef.current = false
      setError(event.message || 'The voice service encountered an error.')
      setCanStartTurn(!engineRef.current?.hasPlayback)
      updatePhase('error')
    }
  }

  function handleDisconnect({ code, message }) {
    if (!activeRef.current) return
    const expired = code === 4401
    releaseResources()
    if (!mountedRef.current) return
    setCanStartTurn(false)
    setError(message || 'The voice connection closed.')
    setPhase('error')
    if (expired) {
      expireSession()
      navigate('/login', {
        replace: true,
        state: { notice: 'Your session expired. Please sign in again.' },
      })
    }
  }

  async function startSession() {
    if (
      activeRef.current ||
      startingRef.current ||
      phase === 'permission' ||
      phase === 'connecting'
    ) {
      return
    }
    startingRef.current = true
    setError('')
    setTranscript('')
    setResponseText('')
    setCanStartTurn(false)
    setPermission('unknown')
    setPhase('permission')
    const selectedLanguage = language

    let engine
    try {
      engine = new PcmAudioEngine({
        onPcm: (pcm) => {
          if (!captureEnabledRef.current) return
          try {
            sessionRef.current?.sendAudio(pcm)
          } catch (audioError) {
            captureEnabledRef.current = false
            if (mountedRef.current) {
              setError(audioError.message)
              setPhase('error')
            }
          }
        },
        onPlaybackStart: () => {
          if (activeRef.current) updatePhase('speaking')
        },
        onPlaybackEnd: handlePlaybackEnd,
      })
      engineRef.current = engine
      await engine.startCapture()
      if (!mountedRef.current || !startingRef.current) {
        await engine.close()
        return
      }
      setPermission('granted')
      setPhase('connecting')
      activeRef.current = true

      const session = new VoiceSocketClient({
        token,
        language: selectedLanguage,
        onEvent: handleServerEvent,
        onDisconnect: handleDisconnect,
      })
      sessionRef.current = session
      const ready = await session.connect()
      if (!activeRef.current || !mountedRef.current) return

      if (selectedLanguage === 'en') {
        if (
          ready.output_format !== 'pcm_s16le' ||
          !Number.isInteger(ready.output_sample_rate) ||
          ready.output_sample_rate <= 0 ||
          ready.channels !== 1
        ) {
          throw new VoiceServiceError(
            'The voice service did not provide a supported output audio format.',
          )
        }
        engine.beginPlayback(ready.output_sample_rate, ready.channels)
        captureEnabledRef.current = true
        setPhase('listening')
      } else {
        session.sendJson({ type: 'start_turn' })
        setPhase('connecting')
      }
    } catch (startError) {
      releaseResources()
      if (!mountedRef.current) return
      setPermission((current) =>
        current === 'unknown' &&
        (startError?.name === 'NotAllowedError' ||
          startError?.name === 'SecurityError')
          ? 'denied'
          : current,
      )
      setError(getPermissionError(startError))
      setCanStartTurn(false)
      setPhase('error')
    } finally {
      startingRef.current = false
    }
  }

  function finishTurn() {
    if (!activeRef.current || !captureEnabledRef.current) return
    captureEnabledRef.current = false
    setCanStartTurn(false)
    setError('')
    if (languageRef.current === 'en') {
      englishTurnFinishingRef.current = true
    }
    try {
      sessionRef.current?.sendJson({ type: 'end_turn' })
      setPhase('processing')
    } catch (sendError) {
      setError(sendError.message)
      setPhase('error')
      setCanStartTurn(true)
    }
  }

  function startNextTurn() {
    if (!activeRef.current || !sessionRef.current) return
    setError('')
    setCanStartTurn(false)
    setTranscript('')
    setResponseText('')
    turnTranscriptRef.current = ''

    if (languageRef.current === 'en') {
      captureEnabledRef.current = true
      setPhase('listening')
      return
    }

    try {
      sessionRef.current.sendJson({ type: 'start_turn' })
      setPhase('connecting')
    } catch (sendError) {
      setError(sendError.message)
      setCanStartTurn(true)
      setPhase('error')
    }
  }

  function endSession() {
    releaseResources()
    setCanStartTurn(false)
    setError('')
    setTranscript('')
    setResponseText('')
    setPermission('unknown')
    setPhase('idle')
  }

  const selectedLanguage =
    languages.find((item) => item.value === language)?.label || 'English'
  const sessionActive = activeRef.current

  return (
    <section className="mx-auto max-w-3xl overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-4 sm:px-7">
        <div>
          <h2 className="font-semibold text-slate-900">Voice consultation</h2>
          <p className="mt-1 text-sm text-slate-500">
            A calm, conversational way to explore health information.
          </p>
        </div>
        <span className="inline-flex items-center gap-2 rounded-full bg-slate-100 px-3 py-1.5 text-xs font-medium text-slate-600">
          <span
            className={`size-2 rounded-full ${
              phase === 'listening'
                ? 'bg-emerald-500'
                : phase === 'speaking'
                  ? 'bg-teal-600'
                  : phase === 'error'
                    ? 'bg-red-500'
                    : 'bg-slate-400'
            }`}
          />
          {statusLabels[phase] || statusLabels.idle}
        </span>
      </div>

      <div className="px-5 py-8 sm:px-10 sm:py-10">
        <div className="relative mx-auto grid size-36 place-items-center rounded-full bg-teal-50 sm:size-40">
          {phase === 'listening' && (
            <span className="absolute inset-2 animate-pulse rounded-full border border-teal-200" />
          )}
          <span
            className={`relative grid size-24 place-items-center rounded-full text-white shadow-lg shadow-teal-900/10 sm:size-28 ${
              phase === 'error' ? 'bg-red-600' : 'bg-teal-700'
            }`}
          >
            <Icon name="microphone" size={36} />
          </span>
        </div>

        <div className="mt-6 text-center">
          <p className="text-sm font-medium text-slate-700">
            Selected language: <span className="text-teal-800">{selectedLanguage}</span>
          </p>
          <p className="mx-auto mt-2 max-w-lg text-sm leading-6 text-slate-600">
            {phase === 'idle' &&
              'Choose a language, then start. Your browser will ask for microphone access.'}
            {phase === 'permission' && 'Waiting for microphone permission…'}
            {phase === 'connecting' && 'Connecting securely to the voice service…'}
            {phase === 'listening' &&
              'Speak naturally. Select Finish turn when you are ready for a response.'}
            {phase === 'processing' && 'Your audio is being processed…'}
            {phase === 'speaking' && 'MedOpsis is speaking.'}
            {phase === 'ready' && 'Your response is complete. Start another turn when ready.'}
            {phase === 'error' && 'The voice session needs attention.'}
          </p>
        </div>

        <div className="mx-auto mt-6 max-w-sm text-left">
          <label
            className="mb-2 block text-sm font-medium text-slate-700"
            htmlFor="voice-language"
          >
            Conversation language
          </label>
          <select
            className="min-h-12 w-full rounded-xl border border-slate-300 bg-white px-3 text-sm text-slate-800 outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-600/20 disabled:cursor-not-allowed disabled:bg-slate-50"
            disabled={
              sessionActive ||
              phase === 'permission' ||
              phase === 'connecting'
            }
            id="voice-language"
            onChange={(event) => setLanguage(event.target.value)}
            value={language}
          >
            {languages.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </select>
        </div>

        {error && (
          <p
            aria-live="assertive"
            className="mx-auto mt-5 max-w-xl rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm leading-5 text-red-800"
            role="alert"
          >
            {error}
          </p>
        )}
        {permission === 'granted' && sessionActive && (
          <p className="mt-3 text-center text-xs text-emerald-700">
            Microphone permission granted for this session.
          </p>
        )}
        {permission === 'denied' && (
          <p className="mt-3 text-center text-xs text-amber-800">
            Microphone permission was denied.
          </p>
        )}

        <div className="mt-6 flex flex-wrap justify-center gap-3">
          {(phase === 'idle' || (phase === 'error' && !sessionActive)) && (
            <Button onClick={startSession}>
              <Icon name="microphone" size={18} />
              Start voice session
            </Button>
          )}
          {sessionActive && phase === 'listening' && (
            <Button onClick={finishTurn}>
              Finish turn
            </Button>
          )}
          {sessionActive && phase === 'ready' && canStartTurn && (
            <Button onClick={startNextTurn}>
              <Icon name="microphone" size={18} />
              Start next turn
            </Button>
          )}
          {sessionActive && phase === 'error' && canStartTurn && (
            <Button onClick={startNextTurn}>
              Try another turn
            </Button>
          )}
          {sessionActive && (
            <Button onClick={endSession} variant="secondary">
              End session
            </Button>
          )}
          {phase === 'error' && !sessionActive && (
            <Button onClick={endSession} variant="secondary">
              Dismiss
            </Button>
          )}
        </div>

        {(transcript || responseText) && (
          <div className="mx-auto mt-8 max-w-2xl space-y-4 text-left">
            {transcript && (
              <article className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Your transcript
                </h3>
                <p className="mt-2 whitespace-pre-wrap break-words text-sm leading-6 text-slate-700">
                  {transcript}
                </p>
              </article>
            )}
            {responseText && (
              <article className="rounded-xl border border-teal-100 bg-teal-50/60 p-4">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-teal-800">
                  MedOpsis response
                </h3>
                <p className="mt-2 whitespace-pre-wrap break-words text-sm leading-6 text-slate-800">
                  {responseText}
                </p>
              </article>
            )}
          </div>
        )}

        <aside className="mx-auto mt-7 flex max-w-xl items-start gap-3 rounded-xl border border-teal-100 bg-teal-50/70 p-4 text-left">
          <Icon className="mt-0.5 shrink-0 text-teal-800" name="shield" size={18} />
          <p className="text-sm leading-5 text-slate-700">
            MedOpsis provides health information and does not replace
            professional medical care. If you have urgent symptoms, contact
            local emergency services or a qualified healthcare professional.
          </p>
        </aside>
      </div>
    </section>
  )
}

export default VoiceAssistantPage
