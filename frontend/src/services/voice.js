import { API_BASE_URL } from './api.js'

export class VoiceServiceError extends Error {
  constructor(message) {
    super(message)
    this.name = 'VoiceServiceError'
  }
}

export function getVoiceWebSocketUrl(baseUrl = API_BASE_URL) {
  let url
  try {
    url = new URL(baseUrl)
  } catch {
    throw new VoiceServiceError('The API address is not a valid URL.')
  }

  if (url.protocol === 'http:') {
    url.protocol = 'ws:'
  } else if (url.protocol === 'https:') {
    url.protocol = 'wss:'
  } else {
    throw new VoiceServiceError('The API address must use HTTP or HTTPS.')
  }

  url.pathname = '/ws/voice'
  url.search = ''
  url.hash = ''
  return url.toString()
}

export class VoiceSocketClient {
  constructor({ token, language, onEvent, onDisconnect }) {
    this.token = token
    this.language = language
    this.onEvent = onEvent
    this.onDisconnect = onDisconnect
    this.socket = null
    this.ready = false
    this.closedByClient = false
  }

  connect(timeoutMs = 15000) {
    return new Promise((resolve, reject) => {
      let settled = false
      const finish = (callback, value) => {
        if (settled) return
        settled = true
        window.clearTimeout(timeout)
        callback(value)
      }

      let socket
      try {
        socket = new WebSocket(getVoiceWebSocketUrl())
      } catch {
        reject(new VoiceServiceError('Could not create the voice connection.'))
        return
      }

      this.socket = socket
      socket.binaryType = 'arraybuffer'

      const timeout = window.setTimeout(() => {
        socket.close()
        finish(
          reject,
          new VoiceServiceError('The voice service did not respond in time.'),
        )
      }, timeoutMs)

      socket.onopen = () => {
        try {
          socket.send(JSON.stringify({ type: 'auth', token: this.token }))
          socket.send(JSON.stringify({ type: 'configure', language: this.language }))
        } catch {
          finish(
            reject,
            new VoiceServiceError('Could not authenticate with the voice service.'),
          )
          socket.close()
        }
      }

      socket.onmessage = (event) => {
        if (typeof event.data === 'string') {
          let message
          try {
            message = JSON.parse(event.data)
          } catch {
            this.onEvent({
              type: 'error',
              message: 'The voice service sent an invalid message.',
            })
            return
          }
          if (!message || typeof message !== 'object' || Array.isArray(message)) {
            this.onEvent({
              type: 'error',
              message: 'The voice service sent an invalid message.',
            })
            return
          }

          if (message.type === 'ready') {
            this.ready = true
            this.onEvent(message)
            finish(resolve, message)
          } else if (message.type === 'error') {
            const error = new VoiceServiceError(
              typeof message.message === 'string'
                ? message.message
                : 'The voice service encountered an error.',
            )
            this.onEvent({ type: 'error', message: error.message })
            if (!this.ready) finish(reject, error)
          } else {
            this.onEvent(message)
          }
          return
        }

        if (event.data instanceof ArrayBuffer) {
          this.onEvent({ type: 'audio', data: event.data })
          return
        }

        this.onEvent({
          type: 'error',
          message: 'The voice service sent an unsupported audio frame.',
        })
      }

      socket.onerror = () => {
        const error = new VoiceServiceError(
          'Could not connect to the voice service. Check the backend and try again.',
        )
        if (!this.ready) finish(reject, error)
      }

      socket.onclose = (event) => {
        const reason = event.code === 4401
          ? 'Your session expired. Please sign in again.'
          : 'The voice connection closed.'
        if (!settled) finish(reject, new VoiceServiceError(reason))
        if (!this.closedByClient) {
          this.onDisconnect({
            code: event.code,
            message: reason,
          })
        }
      }
    })
  }

  sendJson(message) {
    if (!this.socket || this.socket.readyState !== WebSocket.OPEN) {
      throw new VoiceServiceError('The voice connection is not open.')
    }
    this.socket.send(JSON.stringify(message))
  }

  sendAudio(pcm) {
    if (!this.socket || this.socket.readyState !== WebSocket.OPEN) {
      throw new VoiceServiceError('The voice connection is not open.')
    }
    if (this.socket.bufferedAmount > 1_000_000) {
      throw new VoiceServiceError(
        'Audio is being sent faster than the connection can process it.',
      )
    }
    this.socket.send(pcm)
  }

  close() {
    this.closedByClient = true
    if (
      this.socket &&
      (this.socket.readyState === WebSocket.CONNECTING ||
        this.socket.readyState === WebSocket.OPEN)
    ) {
      this.socket.close(1000, 'Client ended voice session')
    }
  }
}

export class PcmAudioEngine {
  constructor({ onPcm, onPlaybackStart, onPlaybackEnd }) {
    this.onPcm = onPcm
    this.onPlaybackStart = onPlaybackStart
    this.onPlaybackEnd = onPlaybackEnd
    this.stream = null
    this.context = null
    this.source = null
    this.worklet = null
    this.silentGain = null
    this.sources = new Set()
    this.nextPlaybackTime = 0
    this.playbackOpen = false
    this.playbackStarted = false
    this.sampleRate = 24000
    this.channels = 1
    this.pendingByte = null
    this.disposed = false
  }

  async startCapture() {
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new VoiceServiceError(
        'This browser does not support microphone access.',
      )
    }
    if (!window.AudioContext || !window.AudioWorkletNode) {
      throw new VoiceServiceError(
        'This browser does not support the audio processing required for voice.',
      )
    }

    const stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: { ideal: 1 },
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      },
    })
    if (this.disposed) {
      for (const track of stream.getTracks()) track.stop()
      throw new VoiceServiceError('The voice session was cancelled.')
    }
    this.stream = stream
    this.context = new AudioContext()
    await this.context.resume()
    await this.context.audioWorklet.addModule(
      new URL(
        `${import.meta.env.BASE_URL}pcm-capture-worklet.js`,
        window.location.href,
      ),
    )
    if (this.disposed) {
      throw new VoiceServiceError('The voice session was cancelled.')
    }

    this.source = this.context.createMediaStreamSource(this.stream)
    this.worklet = new AudioWorkletNode(this.context, 'medopsis-pcm-capture', {
      numberOfInputs: 1,
      numberOfOutputs: 1,
      outputChannelCount: [1],
    })
    this.silentGain = this.context.createGain()
    this.silentGain.gain.value = 0
    this.worklet.port.onmessage = (event) => {
      if (!this.disposed && event.data instanceof ArrayBuffer) {
        this.onPcm(event.data)
      }
    }
    this.source.connect(this.worklet)
    this.worklet.connect(this.silentGain)
    this.silentGain.connect(this.context.destination)
  }

  beginPlayback(sampleRate, channels = 1) {
    if (!Number.isInteger(sampleRate) || sampleRate <= 0 || channels !== 1) {
      throw new VoiceServiceError('The voice service returned an invalid audio format.')
    }
    this.sampleRate = sampleRate
    this.channels = channels
    this.pendingByte = null
    this.playbackOpen = true
    this.playbackStarted = false
    if (this.sources.size === 0) {
      this.nextPlaybackTime = this.context?.currentTime || 0
    }
  }

  playPcm(bytes) {
    if (!this.context || !this.playbackOpen) {
      throw new VoiceServiceError(
        'Audio arrived before the voice service provided its audio format.',
      )
    }

    let data = bytes
    if (this.pendingByte !== null) {
      const combined = new Uint8Array(data.byteLength + 1)
      combined[0] = this.pendingByte
      combined.set(new Uint8Array(data), 1)
      data = combined.buffer
      this.pendingByte = null
    }
    if (data.byteLength % 2 !== 0) {
      this.pendingByte = new Uint8Array(data)[data.byteLength - 1]
      data = data.slice(0, data.byteLength - 1)
    }
    const sampleCount = data.byteLength / 2
    if (sampleCount === 0) return

    const view = new DataView(data)
    const samples = new Float32Array(sampleCount)
    for (let index = 0; index < sampleCount; index += 1) {
      const sample = view.getInt16(index * 2, true)
      samples[index] = sample < 0 ? sample / 0x8000 : sample / 0x7fff
    }

    const buffer = this.context.createBuffer(1, sampleCount, this.sampleRate)
    buffer.copyToChannel(samples, 0)
    const source = this.context.createBufferSource()
    source.buffer = buffer
    source.connect(this.context.destination)

    const startAt = Math.max(this.context.currentTime, this.nextPlaybackTime)
    this.nextPlaybackTime = startAt + buffer.duration
    this.sources.add(source)
    source.onended = () => {
      source.disconnect()
      this.sources.delete(source)
      if (!this.playbackOpen && this.sources.size === 0 && this.playbackStarted) {
        this.playbackStarted = false
        this.onPlaybackEnd()
      }
    }
    source.start(startAt)
    if (!this.playbackStarted) {
      this.playbackStarted = true
      this.onPlaybackStart()
    }
  }

  finishPlayback() {
    if (this.pendingByte !== null) {
      this.pendingByte = null
      throw new VoiceServiceError('The voice service returned incomplete PCM audio.')
    }
    this.playbackOpen = false
    if (this.sources.size === 0) {
      this.playbackStarted = false
      this.onPlaybackEnd()
    }
  }

  stopPlayback() {
    this.playbackOpen = false
    this.playbackStarted = false
    this.pendingByte = null
    this.nextPlaybackTime = this.context?.currentTime || 0
    for (const source of this.sources) {
      source.onended = null
      try {
        source.stop()
      } catch {
        continue
      }
      source.disconnect()
    }
    this.sources.clear()
  }

  get hasPlayback() {
    return this.sources.size > 0
  }

  async close() {
    if (this.disposed) return
    this.disposed = true
    this.stopPlayback()
    this.worklet?.port.close()
    this.source?.disconnect()
    this.worklet?.disconnect()
    this.silentGain?.disconnect()
    for (const track of this.stream?.getTracks() || []) track.stop()
    if (this.context && this.context.state !== 'closed') {
      await this.context.close()
    }
    this.context = null
    this.stream = null
  }
}
