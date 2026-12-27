// Sound effects and a very chill background loop, made in the browser with the Web Audio API
// (no audio files to download).
//   SushiSound.play('card')   you played a card (a soft tap)
//   SushiSound.play('pass')   hands passed
//   SushiSound.play('round')  round over       SushiSound.play('win') / ('lose')  game over
//   SushiSound.play('tick')   online timer, last seconds
// One sound on/off switch controls everything (remembered in this browser). The effects are mixed
// quieter than the music. Browsers only allow sound after the first click, so nothing plays until then.
;(function () {
  let ctx = null, master = null
  // overall volume 0-1 (0 = off). Older versions saved a mute switch instead.
  let volume = localStorage.getItem('sg_volume') !== null ? Number(localStorage.getItem('sg_volume'))
    : localStorage.getItem('sg_muted') === '1' ? 0 : 0.7
  const VOLUME = 0.05                               // effects: kept below the music
  const OVERALL = 0.6                               // everything quieter (0.8, then another -25%)

  function audio() {
    if (!ctx) {
      const AC = window.AudioContext || window.webkitAudioContext
      if (!AC) return null
      ctx = new AC()
      master = ctx.createGain()                     // every sound goes through this (the volume slider)
      master.gain.value = volume * OVERALL
      master.connect(ctx.destination)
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
    osc.connect(amp).connect(master)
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
    src.connect(filter).connect(amp).connect(master)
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

  // ---------------- background music: light, happy lo-fi loop ----------------
  // C - G - Am - F at about 86 beats a minute: soft chords, plucks on the off-beats, a bouncy bass,
  // a quiet shaker and the odd playful note on top (random, so it doesn't repeat exactly).
  const MUSIC_VOLUME = 0.08
  const BEAT = 0.7, BAR = BEAT * 4
  const note = n => 440 * Math.pow(2, (n - 69) / 12)   // MIDI note number -> frequency
  const CHORDS = [                                       // [chord notes, bass root]
    [[60, 64, 67, 72], 36],   // C
    [[59, 62, 67, 71], 43],   // G
    [[57, 60, 64, 69], 45],   // Am
    [[57, 60, 65, 69], 41],   // F
  ]
  const MELODY = [72, 74, 76, 79, 81, 84]           // C major pentatonic, upper octave
  let music = null                                  // { gain, out, echo, next, bar, timer } while playing

  function startMusic() {
    const a = audio(); if (!a || music) return
    const gain = a.createGain(), soft = a.createBiquadFilter()
    soft.type = 'lowpass'; soft.frequency.value = 2600                      // round off the edges
    const echo = a.createDelay(1), feedback = a.createGain(), echoOut = a.createGain()
    echo.delayTime.value = BEAT * 0.75; feedback.gain.value = 0.3; echoOut.gain.value = 0.3
    echo.connect(feedback).connect(echo); echo.connect(echoOut).connect(soft)
    soft.connect(gain).connect(master)
    gain.gain.setValueAtTime(0.0001, a.currentTime)
    gain.gain.exponentialRampToValueAtTime(MUSIC_VOLUME, a.currentTime + 2.5)   // fade in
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

  // one note into the music: fade in, hold, fade out at the end
  function pad(freq, t, length, level, type = 'triangle', into = music.out) {
    const osc = ctx.createOscillator(), amp = ctx.createGain()
    osc.type = type; osc.frequency.value = freq
    const rise = Math.min(0.6, length / 4), fall = Math.min(1, length / 2)
    amp.gain.setValueAtTime(0.0001, t)
    amp.gain.exponentialRampToValueAtTime(level, t + rise)
    amp.gain.setValueAtTime(level, t + length - fall)
    amp.gain.exponentialRampToValueAtTime(0.0001, t + length)
    osc.connect(amp).connect(into)
    osc.start(t); osc.stop(t + length + 0.05)
  }

  // a short plucked note (quick start, quick fade)
  function pluck(freq, t, length, level, type = 'triangle', into = music.out) {
    const osc = ctx.createOscillator(), amp = ctx.createGain()
    osc.type = type; osc.frequency.value = freq
    amp.gain.setValueAtTime(0.0001, t)
    amp.gain.exponentialRampToValueAtTime(level, t + 0.01)
    amp.gain.exponentialRampToValueAtTime(0.0001, t + length)
    osc.connect(amp).connect(into)
    osc.start(t); osc.stop(t + length + 0.05)
  }

  // a very quiet shaker tick (high noise, skips the softening filter)
  let shaker = null
  function shake(t, level) {
    if (!shaker) {
      shaker = ctx.createBuffer(1, Math.ceil(ctx.sampleRate * 0.05), ctx.sampleRate)
      const d = shaker.getChannelData(0)
      for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1
    }
    const src = ctx.createBufferSource(), hp = ctx.createBiquadFilter(), amp = ctx.createGain()
    src.buffer = shaker; hp.type = 'highpass'; hp.frequency.value = 6000
    amp.gain.setValueAtTime(level, t); amp.gain.exponentialRampToValueAtTime(0.0001, t + 0.045)
    src.connect(hp).connect(amp).connect(music.gain)
    src.start(t); src.stop(t + 0.05)
  }

  // keep about two seconds of music scheduled ahead
  function scheduleMusic() {
    if (!music) return
    while (music.next < ctx.currentTime + 2) {
      const t = music.next, [chord, root] = CHORDS[music.bar % CHORDS.length]
      chord.forEach(n => pad(note(n), t, BAR + 0.3, 0.025, 'sine'))                 // very soft chord underneath
      ;[1.5, 3.5].forEach(b => chord.slice(1).forEach(n => pluck(note(n), t + b * BEAT, 0.35, 0.06)))   // off-beat plucks
      pluck(note(root), t, BEAT * 1.6, 0.3, 'sine')                                  // bass: root…
      pluck(note(root + 7), t + 2 * BEAT, BEAT * 1.2, 0.22, 'sine')                  // …and fifth
      pluck(note(root + 12), t + 3.5 * BEAT, BEAT * 0.5, 0.14, 'sine')               // little pickup
      for (let e = 0; e < 8; e++) shake(t + e * BEAT / 2, e % 2 ? 0.05 : 0.025)      // shaker on the 8ths
      for (let e = 0; e < 8; e++) {                                                  // playful notes on top
        if (Math.random() < 0.28) {
          const n = MELODY[Math.floor(Math.random() * MELODY.length)]
          pluck(note(n), t + e * BEAT / 2, 0.6, 0.08, 'sine'); pluck(note(n), t + e * BEAT / 2, 0.6, 0.05, 'sine', music.echo)
        }
      }
      music.next += BAR; music.bar++
    }
  }

  window.SushiSound = {
    play(name) { if (volume > 0 && SOUNDS[name]) try { SOUNDS[name]() } catch (e) { /* no sound is fine */ } },
    get volume() { return volume },
    setVolume(v) {
      volume = Math.max(0, Math.min(1, v))
      localStorage.setItem('sg_volume', String(volume))
      if (master) master.gain.setTargetAtTime(volume * OVERALL, ctx.currentTime, 0.05)
      volume > 0 ? startMusic() : stopMusic()        // no music running at all when it's off
    },
  }
  // browsers only allow sound after a click: start the music on the first one
  document.addEventListener('pointerdown', () => { if (volume > 0) startMusic() }, { once: true })
})()
