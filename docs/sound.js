// Little sound effects, made in the browser with the Web Audio API (no audio files to download).
//   SushiSound.play('card')   card played      SushiSound.play('pass')  hands passed
//   SushiSound.play('pick')   chopsticks: first card chosen
//   SushiSound.play('round')  round over       SushiSound.play('win') / ('lose')  game over
//   SushiSound.play('tick')   online timer, last seconds
// Muting is remembered in this browser. Browsers only allow sound after the first click,
// so nothing plays until then.
;(function () {
  let ctx = null
  let muted = localStorage.getItem('sg_muted') === '1'
  const VOLUME = 0.22

  function audio() {
    if (!ctx) {
      const AC = window.AudioContext || window.webkitAudioContext
      if (!AC) return null
      ctx = new AC()
    }
    if (ctx.state === 'suspended') ctx.resume()
    return ctx
  }

  // one note: a waveform that fades out
  function tone(freq, start, length, { type = 'sine', gain = 1, slideTo = null } = {}) {
    const a = audio(); if (!a) return
    const t = a.currentTime + start
    const osc = a.createOscillator(), amp = a.createGain()
    osc.type = type
    osc.frequency.setValueAtTime(freq, t)
    if (slideTo) osc.frequency.exponentialRampToValueAtTime(slideTo, t + length)
    amp.gain.setValueAtTime(0.0001, t)
    amp.gain.exponentialRampToValueAtTime(VOLUME * gain, t + 0.01)
    amp.gain.exponentialRampToValueAtTime(0.0001, t + length)
    osc.connect(amp).connect(a.destination)
    osc.start(t); osc.stop(t + length + 0.02)
  }

  // a burst of filtered noise (card flicks, whooshes)
  function noise(start, length, { from = 2000, to = 2000, q = 1, gain = 1 } = {}) {
    const a = audio(); if (!a) return
    const t = a.currentTime + start
    const buffer = a.createBuffer(1, Math.ceil(a.sampleRate * length), a.sampleRate)
    const data = buffer.getChannelData(0)
    for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1
    const src = a.createBufferSource(), filter = a.createBiquadFilter(), amp = a.createGain()
    src.buffer = buffer
    filter.type = 'bandpass'; filter.Q.value = q
    filter.frequency.setValueAtTime(from, t)
    filter.frequency.exponentialRampToValueAtTime(to, t + length)
    amp.gain.setValueAtTime(0.0001, t)
    amp.gain.exponentialRampToValueAtTime(VOLUME * gain, t + length * 0.15)
    amp.gain.exponentialRampToValueAtTime(0.0001, t + length)
    src.connect(filter).connect(amp).connect(a.destination)
    src.start(t); src.stop(t + length + 0.02)
  }

  const SOUNDS = {
    card: () => { noise(0, 0.07, { from: 3200, to: 1400, q: 0.8, gain: 1.4 }); tone(520, 0.01, 0.06, { type: 'triangle', gain: 0.35 }) },
    pick: () => tone(660, 0, 0.08, { type: 'triangle', gain: 0.5 }),
    pass: () => noise(0, 0.28, { from: 500, to: 2600, q: 0.6, gain: 0.7 }),
    round: () => { tone(659, 0, 0.35, { gain: 0.6 }); tone(880, 0.12, 0.5, { gain: 0.6 }) },
    win: () => [523, 659, 784, 1047].forEach((f, i) => tone(f, i * 0.11, i === 3 ? 0.6 : 0.22, { type: 'triangle', gain: 0.7 })),
    lose: () => { tone(392, 0, 0.3, { type: 'triangle', gain: 0.6 }); tone(311, 0.22, 0.5, { type: 'triangle', gain: 0.6 }) },
    tick: () => tone(1200, 0, 0.04, { type: 'square', gain: 0.18 }),
  }

  window.SushiSound = {
    play(name) { if (!muted && SOUNDS[name]) try { SOUNDS[name]() } catch (e) { /* no sound is fine */ } },
    get muted() { return muted },
    toggle() { muted = !muted; localStorage.setItem('sg_muted', muted ? '1' : '0'); if (!muted) SushiSound.play('pick'); return muted },
  }
  // unlock audio on the first click anywhere (browser rule)
  document.addEventListener('pointerdown', () => { if (!muted) audio() }, { once: true })
})()
