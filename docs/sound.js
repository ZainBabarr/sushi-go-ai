// Sound effects and a very chill background loop, made in the browser with the Web Audio API
// (no audio files to download).
//   SushiSound.play('card')   you played a card (a soft tap)
//   SushiSound.play('pass')   hands passed
//   SushiSound.play('round')  round over       SushiSound.play('win') / ('lose')  game over
//   SushiSound.play('tick')   online timer, last seconds
// One button mutes everything (remembered in this browser). Browsers only allow sound after
// the first click, so nothing plays until then.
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
    card: () => {                                                    // a soft wooden tap: low pluck + tiny click
      tone(330, 0, 0.16, { type: 'sine', gain: 0.45, slideTo: 250 })
      tone(660, 0, 0.05, { type: 'triangle', gain: 0.12 })
      noise(0, 0.025, { from: 1800, to: 1200, q: 2, gain: 0.25 })
    },
    pass: () => noise(0, 0.28, { from: 500, to: 2600, q: 0.6, gain: 0.7 }),
    round: () => { tone(659, 0, 0.35, { gain: 0.6 }); tone(880, 0.12, 0.5, { gain: 0.6 }) },
    win: () => [523, 659, 784, 1047].forEach((f, i) => tone(f, i * 0.11, i === 3 ? 0.6 : 0.22, { type: 'triangle', gain: 0.7 })),
    lose: () => { tone(392, 0, 0.3, { type: 'triangle', gain: 0.6 }); tone(311, 0.22, 0.5, { type: 'triangle', gain: 0.6 }) },
    tick: () => tone(1200, 0, 0.04, { type: 'square', gain: 0.18 }),
  }

  // ---------------- background music: slow lo-fi chords, quiet bass, the odd soft note on top ----------------
  const MUSIC_VOLUME = 0.05
  const BAR = 4.8                                   // seconds per chord (about 50 beats a minute)
  const note = n => 440 * Math.pow(2, (n - 69) / 12)   // MIDI note number -> frequency
  // Fmaj7 · Em7 · Dm7 · Cmaj7 (warm and a bit sleepy)
  const CHORDS = [[53, 57, 60, 64], [52, 55, 59, 62], [50, 53, 57, 60], [48, 52, 55, 59]]
  const MELODY = [72, 74, 76, 79, 81, 84]           // C major pentatonic, upper octave
  let music = null                                  // { gain, echo, next, bar, timer } while playing

  function startMusic() {
    const a = audio(); if (!a || music) return
    const gain = a.createGain(), soft = a.createBiquadFilter()
    soft.type = 'lowpass'; soft.frequency.value = 1400                      // round off the edges
    // a gentle echo for the top notes
    const echo = a.createDelay(1), feedback = a.createGain(), echoOut = a.createGain()
    echo.delayTime.value = 0.42; feedback.gain.value = 0.32; echoOut.gain.value = 0.35
    echo.connect(feedback).connect(echo); echo.connect(echoOut).connect(soft)
    soft.connect(gain).connect(a.destination)
    gain.gain.setValueAtTime(0.0001, a.currentTime)
    gain.gain.exponentialRampToValueAtTime(MUSIC_VOLUME, a.currentTime + 3)     // fade in
    music = { gain, out: soft, echo, next: a.currentTime + 0.1, bar: 0 }
    music.timer = setInterval(scheduleMusic, 250)
    scheduleMusic()
  }

  function stopMusic() {
    if (!music || !ctx) return
    const m = music; music = null
    clearInterval(m.timer)
    m.gain.gain.cancelScheduledValues(ctx.currentTime)
    m.gain.gain.setValueAtTime(m.gain.gain.value, ctx.currentTime)
    m.gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.8)
    setTimeout(() => m.gain.disconnect(), 1200)
  }

  // a soft note into the music bus: slow fade in, hold, then fade out at the end
  function pad(freq, t, length, level, type = 'triangle', into = music.out) {
    const osc = ctx.createOscillator(), amp = ctx.createGain()
    osc.type = type; osc.frequency.value = freq
    const rise = Math.min(1.2, length / 3), fall = Math.min(1.5, length / 2)
    amp.gain.setValueAtTime(0.0001, t)
    amp.gain.exponentialRampToValueAtTime(level, t + rise)
    amp.gain.setValueAtTime(level, t + length - fall)
    amp.gain.exponentialRampToValueAtTime(0.0001, t + length)
    osc.connect(amp).connect(into)
    osc.start(t); osc.stop(t + length + 0.05)
  }

  // keep about two seconds of music scheduled ahead
  function scheduleMusic() {
    if (!music) return
    while (music.next < ctx.currentTime + 2) {
      const t = music.next, chord = CHORDS[music.bar % CHORDS.length]
      chord.forEach((n, i) => pad(note(n), t + i * 0.06, BAR + 1.2, 0.18))           // the chord, lightly strummed
      pad(note(chord[0] - 12), t, BAR + 0.6, 0.22, 'sine')                            // bass
      for (let beat = 0; beat < 4; beat++) {                                          // the odd soft note on top
        if (Math.random() < 0.3) {
          const n = MELODY[Math.floor(Math.random() * MELODY.length)]
          const at = t + beat * (BAR / 4) + (Math.random() < 0.5 ? 0 : BAR / 8)
          pad(note(n), at, 1.6, 0.07, 'sine'); pad(note(n), at, 1.6, 0.05, 'sine', music.echo)
        }
      }
      music.next += BAR; music.bar++
    }
  }

  window.SushiSound = {
    play(name) { if (!muted && SOUNDS[name]) try { SOUNDS[name]() } catch (e) { /* no sound is fine */ } },
    get muted() { return muted },
    toggle() {
      muted = !muted
      localStorage.setItem('sg_muted', muted ? '1' : '0')
      muted ? stopMusic() : startMusic()
      return muted
    },
  }
  // browsers only allow sound after a click: start the music on the first one
  document.addEventListener('pointerdown', () => { if (!muted) startMusic() }, { once: true })
})()
