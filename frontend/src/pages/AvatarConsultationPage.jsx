import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ConnectionState, Room, RoomEvent, Track } from 'livekit-client'
import Button from '../components/Button.jsx'
import Icon from '../components/Icon.jsx'
import { useAuth } from '../context/AuthContext.jsx'
import {
  AvatarApiError,
  createAvatarSession,
  endAvatarSession,
} from '../services/avatar.js'

const connectionLabels = {
  idle: 'Ready to begin',
  requesting: 'Requesting device access',
  connecting: 'Connecting to the call',
  agentJoining: 'Waiting for the AI assistant',
  avatarLoading: 'Preparing your avatar',
  connected: 'Consultation connected',
  ending: 'Ending consultation',
  disconnected: 'Connection lost',
  error: 'Connection issue',
}

function VideoTile({ track, title, isLocal, fallback }) {
  const videoRef = useRef(null)

  useEffect(() => {
    const element = videoRef.current
    if (!track || !element) return undefined

    track.attach(element)
    return () => {
      track.detach(element)
    }
  }, [track])

  return (
    <article className="overflow-hidden rounded-2xl border border-slate-700 bg-slate-950 shadow-sm">
      <div className="relative aspect-video min-h-56 bg-slate-900">
        <video
          ref={videoRef}
          autoPlay
          className={`size-full object-cover ${track ? '' : 'hidden'}`}
          muted={isLocal}
          playsInline
        />
        {!track && (
          <div className="absolute inset-0 grid place-items-center px-6 text-center">
            <div className="max-w-xs">
              <span className="mx-auto grid size-14 place-items-center rounded-2xl border border-slate-700 bg-slate-800 text-teal-300">
                <Icon name={isLocal ? 'cameraOff' : 'medical'} size={25} />
              </span>
              <p className="mt-4 text-sm font-medium text-white">{fallback.title}</p>
              <p className="mt-1 text-xs leading-5 text-slate-400">
                {fallback.description}
              </p>
            </div>
          </div>
        )}
        <div className="absolute bottom-3 left-3 rounded-lg bg-slate-950/75 px-3 py-1.5 text-xs font-medium text-white">
          {title}
        </div>
      </div>
    </article>
  )
}

function RemoteAudio({ track }) {
  const audioRef = useRef(null)

  useEffect(() => {
    const element = audioRef.current
    if (!track || !element) return undefined

    track.attach(element)
    return () => {
      track.detach(element)
    }
  }, [track])

  return <audio ref={audioRef} autoPlay />
}

function ControlButton({
  label,
  pressed,
  onClick,
  icon,
  danger = false,
  disabled = false,
}) {
  return (
    <button
      aria-label={label}
      aria-pressed={pressed}
      className={`grid size-12 place-items-center rounded-xl border transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-400 focus-visible:ring-offset-2 focus-visible:ring-offset-slate-950 disabled:cursor-not-allowed disabled:opacity-50 ${
        danger
          ? 'border-red-500 bg-red-600 text-white hover:bg-red-700'
          : pressed
            ? 'border-slate-600 bg-slate-800 text-white hover:bg-slate-700'
            : 'border-red-300 bg-red-50 text-red-700 hover:bg-red-100'
      }`}
      disabled={disabled}
      onClick={onClick}
      type="button"
    >
      <Icon name={icon} size={20} />
    </button>
  )
}

function formatDuration(seconds) {
  const minutes = Math.floor(seconds / 60)
  const remainingSeconds = seconds % 60
  return `${String(minutes).padStart(2, '0')}:${String(remainingSeconds).padStart(2, '0')}`
}

function AvatarConsultationPage() {
  const { token, expireSession } = useAuth()
  const navigate = useNavigate()
  const [phase, setPhase] = useState('idle')
  const [callVisible, setCallVisible] = useState(false)
  const [microphoneEnabled, setMicrophoneEnabled] = useState(false)
  const [cameraEnabled, setCameraEnabled] = useState(false)
  const [localVideoTrack, setLocalVideoTrack] = useState(null)
  const [remoteVideoTrack, setRemoteVideoTrack] = useState(null)
  const [remoteAudioTrack, setRemoteAudioTrack] = useState(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [elapsedSeconds, setElapsedSeconds] = useState(0)
  const roomRef = useRef(null)
  const sessionRef = useRef(null)
  const startedAtRef = useRef(null)
  const mountedRef = useRef(false)
  const endingRef = useRef(false)
  const callIdRef = useRef(0)
  const startingRef = useRef(false)

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
      const room = roomRef.current
      const session = sessionRef.current
      roomRef.current = null
      sessionRef.current = null
      room?.removeAllListeners()
      room?.disconnect().catch((disconnectError) => {
        console.error(
          'Could not disconnect the avatar room after leaving:',
          disconnectError,
        )
      })
      if (session) {
        endAvatarSession(session.room_name, token, true).catch((endError) => {
          console.error('Could not close the avatar room after leaving:', endError)
        })
      }
    }
  }, [token])

  useEffect(() => {
    if (!callVisible || !startedAtRef.current) return undefined

    const updateElapsed = () => {
      setElapsedSeconds(Math.floor((Date.now() - startedAtRef.current) / 1000))
    }
    updateElapsed()
    const interval = window.setInterval(updateElapsed, 1000)
    return () => window.clearInterval(interval)
  }, [callVisible, phase])

  useEffect(() => {
    if (!callVisible || !['agentJoining', 'avatarLoading'].includes(phase)) {
      return undefined
    }
    const timeout = window.setTimeout(() => {
      if (!remoteVideoTrack && mountedRef.current) {
        setError(
          'The avatar video has not appeared yet. Check that the MedOpsis avatar worker is running and connected to LiveKit.',
        )
      }
    }, 45000)
    return () => window.clearTimeout(timeout)
  }, [callVisible, phase, remoteVideoTrack])

  function handleUnauthorized(errorToHandle) {
    if (!(errorToHandle instanceof AvatarApiError) || errorToHandle.status !== 401) {
      return false
    }
    expireSession()
    navigate('/login', {
      replace: true,
      state: { notice: 'Your session expired. Please sign in again.' },
    })
    return true
  }

  function registerRoomEvents(room) {
    room.on(RoomEvent.ConnectionStateChanged, (state) => {
      if (!mountedRef.current || endingRef.current) return
      if (state === ConnectionState.Connected && room.remoteParticipants.size === 0) {
        setPhase('agentJoining')
      } else if (state === ConnectionState.Reconnecting) {
        setPhase('connecting')
      }
    })

    room.on(RoomEvent.ParticipantConnected, () => {
      if (mountedRef.current && !endingRef.current) setPhase('avatarLoading')
    })

    room.on(RoomEvent.ParticipantDisconnected, () => {
      if (!mountedRef.current || endingRef.current) return
      setRemoteVideoTrack(null)
      setRemoteAudioTrack(null)
      setPhase(room.remoteParticipants.size === 0 ? 'agentJoining' : 'avatarLoading')
    })

    room.on(RoomEvent.TrackSubscribed, (track) => {
      if (!mountedRef.current || endingRef.current) return
      if (track.kind === Track.Kind.Video) {
        setRemoteVideoTrack(track)
        setPhase('connected')
      } else if (track.kind === Track.Kind.Audio) {
        setRemoteAudioTrack(track)
      }
    })

    room.on(RoomEvent.TrackUnsubscribed, (track) => {
      if (!mountedRef.current) return
      if (track.kind === Track.Kind.Video) setRemoteVideoTrack(null)
      if (track.kind === Track.Kind.Audio) setRemoteAudioTrack(null)
    })

    room.on(RoomEvent.LocalTrackPublished, (publication) => {
      if (publication.source === Track.Source.Camera && publication.track) {
        setLocalVideoTrack(publication.track)
      }
    })

    room.on(RoomEvent.LocalTrackUnpublished, (publication) => {
      if (publication.source === Track.Source.Camera) setLocalVideoTrack(null)
    })

    room.on(RoomEvent.Disconnected, () => {
      if (!mountedRef.current || endingRef.current) return
      setPhase('disconnected')
      setError('The LiveKit connection closed. End this call and start a new one.')
    })
  }

  async function releaseSession(room, session) {
    room?.removeAllListeners()
    try {
      await room?.disconnect()
    } catch (disconnectError) {
      console.error('Could not disconnect the avatar room:', disconnectError)
    }
    if (roomRef.current === room) roomRef.current = null
    if (sessionRef.current === session) sessionRef.current = null
    if (session) {
      await endAvatarSession(session.room_name, token)
    }
  }

  async function startConsultation() {
    if (roomRef.current || startingRef.current) return

    const callId = ++callIdRef.current
    startingRef.current = true
    endingRef.current = false
    setError('')
    setNotice('')
    setCallVisible(true)
    setPhase('requesting')
    let session = null
    let room = null

    try {
      session = await createAvatarSession(token)
      sessionRef.current = session
      if (
        !mountedRef.current ||
        callIdRef.current !== callId ||
        endingRef.current
      ) {
        await endAvatarSession(session.room_name, token, true)
        return
      }

      room = new Room({ adaptiveStream: true, dynacast: true })
      roomRef.current = room
      registerRoomEvents(room)
      setPhase('connecting')
      await room.connect(session.server_url, session.participant_token)
      if (
        !mountedRef.current ||
        callIdRef.current !== callId ||
        endingRef.current
      ) {
        await releaseSession(room, session)
        return
      }

      setPhase('requesting')
      await room.localParticipant.setMicrophoneEnabled(true)
      if (
        !mountedRef.current ||
        callIdRef.current !== callId ||
        endingRef.current
      ) {
        await releaseSession(room, session)
        return
      }
      setMicrophoneEnabled(true)

      try {
        await room.localParticipant.setCameraEnabled(true)
        const cameraPublication = room.localParticipant.getTrackPublication(
          Track.Source.Camera,
        )
        setLocalVideoTrack(cameraPublication?.track || null)
        setCameraEnabled(true)
      } catch {
        setCameraEnabled(false)
        setNotice(
          'Camera access is unavailable. You can continue with audio, or check your browser camera permissions.',
        )
      }

      startedAtRef.current = Date.now()
      setElapsedSeconds(0)
      setPhase(room.remoteParticipants.size > 0 ? 'avatarLoading' : 'agentJoining')
    } catch (startError) {
      if (callIdRef.current !== callId || endingRef.current) return
      if (room || session) {
        try {
          await releaseSession(room, session)
        } catch (cleanupError) {
          console.error('Could not clean up the failed avatar call:', cleanupError)
        }
      }
      if (!mountedRef.current) return
      if (handleUnauthorized(startError)) return
      setCallVisible(true)
      setPhase('error')
      setError(
        startError?.name === 'NotAllowedError'
          ? 'Microphone access was denied. Allow microphone access in your browser settings and try again.'
          : startError.message || 'The consultation could not be started.',
      )
    } finally {
      if (callIdRef.current === callId) startingRef.current = false
    }
  }

  async function endConsultation() {
    callIdRef.current += 1
    startingRef.current = false
    const room = roomRef.current
    const session = sessionRef.current
    endingRef.current = true
    setPhase('ending')
    setError('')
    room?.removeAllListeners()
    try {
      await room?.disconnect()
    } catch (disconnectError) {
      console.error('Could not disconnect the avatar room:', disconnectError)
    }
    roomRef.current = null
    sessionRef.current = null
    setLocalVideoTrack(null)
    setRemoteVideoTrack(null)
    setRemoteAudioTrack(null)
    setCameraEnabled(false)
    setMicrophoneEnabled(false)
    setNotice('')
    startedAtRef.current = null

    try {
      if (session) await endAvatarSession(session.room_name, token)
      if (mountedRef.current) {
        setCallVisible(false)
        setPhase('idle')
      }
    } catch (endError) {
      if (!mountedRef.current) return
      if (handleUnauthorized(endError)) return
      setCallVisible(false)
      setPhase('error')
      setError(endError.message || 'The call ended, but the LiveKit room did not close cleanly.')
    } finally {
      endingRef.current = false
    }
  }

  async function toggleMicrophone() {
    const room = roomRef.current
    if (!room) return
    try {
      const enabled = !microphoneEnabled
      await room.localParticipant.setMicrophoneEnabled(enabled)
      setMicrophoneEnabled(enabled)
    } catch (toggleError) {
      setError(toggleError.message || 'The microphone setting could not be changed.')
    }
  }

  async function toggleCamera() {
    const room = roomRef.current
    if (!room) return
    try {
      const enabled = !cameraEnabled
      await room.localParticipant.setCameraEnabled(enabled)
      const publication = room.localParticipant.getTrackPublication(Track.Source.Camera)
      setLocalVideoTrack(enabled ? publication?.track || null : null)
      setCameraEnabled(enabled)
    } catch (toggleError) {
      setError(toggleError.message || 'The camera setting could not be changed.')
    }
  }

  const statusLabel = connectionLabels[phase] || connectionLabels.idle
  const showError = Boolean(error)

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      {!callVisible ? (
        <>
          <section className="grid gap-6 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm lg:grid-cols-[1.05fr_0.95fr]">
            <div className="flex flex-col justify-center p-6 sm:p-9">
              <p className="text-sm font-semibold text-teal-800">
                A more personal way to get health information
              </p>
              <h2 className="mt-3 max-w-xl text-2xl font-semibold tracking-tight text-slate-900 sm:text-3xl">
                AI Avatar Consultation
              </h2>
              <p className="mt-4 max-w-xl text-sm leading-6 text-slate-600 sm:text-base">
                Talk naturally with MedOpsis in a live video call. Ask health
                questions, hear a spoken response, and see the AI avatar as it
                speaks.
              </p>
              <div className="mt-6 flex flex-wrap items-center gap-3">
                <Button onClick={startConsultation}>
                  <Icon name="video" size={18} />
                  Start Consultation
                </Button>
                <span className="inline-flex items-center gap-2 text-xs text-slate-500">
                  <Icon className="text-teal-700" name="shield" size={16} />
                  Camera and microphone are controlled by you
                </span>
              </div>
              {showError && (
                <p
                  aria-live="assertive"
                  className="mt-5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
                  role="alert"
                >
                  {error}
                </p>
              )}
              {notice && (
                <p className="mx-4 mt-2 rounded-xl border border-amber-800 bg-amber-950/60 px-4 py-3 text-sm text-amber-100 sm:mx-5">
                  {notice}
                </p>
              )}
            </div>
            <div className="flex min-h-72 items-center justify-center border-t border-slate-200 bg-slate-50 p-6 lg:border-l lg:border-t-0">
              <div className="w-full max-w-sm rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                <div className="flex items-center gap-3">
                  <span className="grid size-11 place-items-center rounded-xl bg-teal-50 text-teal-800">
                    <Icon name="medical" size={22} />
                  </span>
                  <div>
                    <p className="text-sm font-semibold text-slate-900">
                      Live avatar session
                    </p>
                    <p className="mt-0.5 text-xs text-slate-500">
                      Video appears after the avatar joins
                    </p>
                  </div>
                </div>
                <div className="mt-5 grid aspect-video place-items-center rounded-xl border border-dashed border-slate-300 bg-slate-50 px-5 text-center">
                  <div>
                    <Icon
                      className="mx-auto text-slate-400"
                      name="video"
                      size={30}
                    />
                    <p className="mt-3 text-sm font-medium text-slate-700">
                      Your call preview
                    </p>
                    <p className="mt-1 text-xs leading-5 text-slate-500">
                      Your camera and the real AI avatar video will be shown
                      together in the call.
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </section>

          <aside className="flex items-start gap-3 rounded-xl border border-teal-100 bg-teal-50/70 p-4">
            <Icon className="mt-0.5 shrink-0 text-teal-800" name="shield" size={18} />
            <p className="text-sm leading-5 text-slate-700">
              MedOpsis provides informational support, not a diagnosis or
              substitute for professional care. Live audio and video are
              processed by the connected call and AI providers; avoid sharing
              information you do not want processed by those services.
            </p>
          </aside>
        </>
      ) : (
        <section className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-950 text-white shadow-lg">
          <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 px-4 py-4 sm:px-6">
            <div>
              <h2 className="font-semibold">AI Avatar Consultation</h2>
              <p className="mt-1 text-xs text-slate-400">
                Informational health support · Not a medical diagnosis
              </p>
            </div>
            <div className="flex items-center gap-3">
              {startedAtRef.current && (
                <span aria-label="Call duration" className="font-mono text-sm text-slate-300">
                  {formatDuration(elapsedSeconds)}
                </span>
              )}
              <span className="inline-flex items-center gap-2 rounded-full border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200">
                <span
                  className={`size-2 rounded-full ${
                    phase === 'connected'
                      ? 'bg-emerald-400'
                      : phase === 'error' || phase === 'disconnected'
                        ? 'bg-red-400'
                        : 'animate-pulse bg-amber-400'
                  }`}
                />
                {statusLabel}
              </span>
            </div>
          </header>

          <div className="grid gap-3 p-3 sm:p-5 lg:grid-cols-[1.35fr_0.85fr]">
            <VideoTile
              fallback={{
                title:
                  phase === 'connected'
                    ? 'Avatar video unavailable'
                    : 'Waiting for the AI avatar',
                description:
                  phase === 'connected'
                    ? 'The avatar audio may still be connected. If video does not return, end the call and try again.'
                    : 'The real avatar video feed will appear here when Beyond Presence joins the room.',
              }}
              title="MedOpsis AI"
              track={remoteVideoTrack}
            />
            <VideoTile
              fallback={{
                title: 'Camera is off',
                description:
                  'Turn on your camera when you are ready. Your microphone can stay active.',
              }}
              isLocal
              title="You"
              track={cameraEnabled ? localVideoTrack : null}
            />
          </div>

          <div aria-live="polite" className="px-4 pb-2 text-center text-sm text-slate-300">
            {phase === 'requesting' && 'Allow microphone and camera access to join.'}
            {phase === 'connecting' && 'Joining your secure LiveKit room…'}
            {phase === 'agentJoining' && 'The AI assistant is joining. This may take a few moments.'}
            {phase === 'avatarLoading' && 'The assistant joined. Waiting for the live avatar video…'}
            {phase === 'connected' && 'You are connected. Speak naturally to begin.'}
            {phase === 'disconnected' && 'The call connection was interrupted.'}
            {phase === 'ending' && 'Closing the call and releasing your devices…'}
            {phase === 'error' && 'The consultation could not connect.'}
          </div>
          {showError && (
            <p
              aria-live="assertive"
              className="mx-4 mt-2 rounded-xl border border-red-900 bg-red-950/70 px-4 py-3 text-sm text-red-100 sm:mx-5"
              role="alert"
            >
              {error}
            </p>
          )}

          <div className="flex items-center justify-center gap-3 px-4 py-5 sm:gap-4">
            <ControlButton
              icon={microphoneEnabled ? 'microphone' : 'microphoneOff'}
              label={microphoneEnabled ? 'Mute microphone' : 'Unmute microphone'}
              onClick={toggleMicrophone}
              pressed={microphoneEnabled}
              disabled={!roomRef.current}
            />
            <ControlButton
              icon={cameraEnabled ? 'video' : 'cameraOff'}
              label={cameraEnabled ? 'Turn camera off' : 'Turn camera on'}
              onClick={toggleCamera}
              pressed={cameraEnabled}
              disabled={!roomRef.current}
            />
            <ControlButton
              danger
              icon="phoneOff"
              label="End consultation"
              onClick={endConsultation}
            />
          </div>
          <p className="border-t border-slate-800 px-4 py-3 text-center text-xs leading-5 text-slate-400">
            Your camera and microphone are sent to the live call. Use the
            controls above to mute or turn off your camera at any time.
          </p>
        </section>
      )}
      {callVisible && remoteAudioTrack && <RemoteAudio track={remoteAudioTrack} />}
    </div>
  )
}

export default AvatarConsultationPage
