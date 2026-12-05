class MedOpsisPcmCapture extends AudioWorkletProcessor {
  constructor() {
    super()
    this.targetSampleRate = 16000
    this.sampleStep = sampleRate / this.targetSampleRate
    this.nextSamplePosition = 0
    this.inputSamplesSeen = 0
    this.previousSample = 0
    this.outputSamples = new Int16Array(1600)
    this.outputLength = 0
  }

  process(inputs, outputs) {
    const inputChannels = inputs[0]
    const outputChannels = outputs[0]
    for (const channel of outputChannels || []) channel.fill(0)

    if (!inputChannels || inputChannels.length === 0 || !inputChannels[0]) {
      return true
    }

    const frameLength = inputChannels[0].length
    const startIndex = this.inputSamplesSeen
    const endIndex = startIndex + frameLength
    const sampleAt = (index) => {
      if (index < startIndex) return this.previousSample
      let sum = 0
      for (const channel of inputChannels) sum += channel[index - startIndex] || 0
      return sum / inputChannels.length
    }

    while (this.nextSamplePosition < endIndex - 1) {
      const lowerIndex = Math.floor(this.nextSamplePosition)
      const fraction = this.nextSamplePosition - lowerIndex
      const lower = sampleAt(lowerIndex)
      const upper = sampleAt(lowerIndex + 1)
      const sample = lower + (upper - lower) * fraction
      const clipped = Math.max(-1, Math.min(1, sample))
      this.outputSamples[this.outputLength] =
        clipped < 0 ? clipped * 0x8000 : clipped * 0x7fff
      this.outputLength += 1
      this.nextSamplePosition += this.sampleStep

      if (this.outputLength === this.outputSamples.length) {
        this.flushOutput()
      }
    }

    this.inputSamplesSeen = endIndex
    this.previousSample = sampleAt(endIndex - 1)
    return true
  }

  flushOutput() {
    if (this.outputLength === 0) return
    const bytes = new ArrayBuffer(this.outputLength * 2)
    const view = new DataView(bytes)
    for (let index = 0; index < this.outputLength; index += 1) {
      view.setInt16(index * 2, this.outputSamples[index], true)
    }
    this.port.postMessage(bytes, [bytes])
    this.outputLength = 0
  }
}

registerProcessor('medopsis-pcm-capture', MedOpsisPcmCapture)
