// Online rooms for Sushi Go! AI.
//
// How a room works (lockstep):
//   - Everyone gets the same random seed, so every browser deals the identical deck.
//   - Each turn, every human writes their pick to rooms/<code>/picks/<turn>/<seat>.
//   - The host's browser fills in the AI seats' picks for that turn (and picks for anyone
//     whose 25 seconds ran out). If the host leaves, the next connected player takes over.
//   - When a turn has a pick for every seat, every browser applies it locally.
//   - rooms/<code>/online/<uid> is true while that person's browser is connected
//     (Firebase removes it by itself when they close the tab or lose connection).
// So the database only ever stores picks, never the game itself.
//
// Two transports with the same methods:
//   FirebaseTransport  the real thing (needs docs/firebase-config.js)
//   LocalTransport     browser storage, for testing with several tabs (?local=1)
;(function () {
  const SDK = 'https://www.gstatic.com/firebasejs/10.12.2'

  class FirebaseTransport {
    async init(config) {
      const { initializeApp } = await import(`${SDK}/firebase-app.js`)
      const db = await import(`${SDK}/firebase-database.js`)
      const auth = await import(`${SDK}/firebase-auth.js`)
      const app = initializeApp(config)
      this.db = db
      this.database = db.getDatabase(app)
      const cred = await auth.signInAnonymously(auth.getAuth(app))   // anonymous: no sign-up needed
      this.uid = cred.user.uid
      return this
    }
    ref(path) { return this.db.ref(this.database, path) }
    async get(path) { return (await this.db.get(this.ref(path))).val() }
    set(path, value) { return this.db.set(this.ref(path), value) }
    update(path, values) { return this.db.update(this.ref(path), values) }
    push(path, value) { return this.db.push(this.ref(path), value) }
    on(path, callback) { return this.db.onValue(this.ref(path), snap => callback(snap.val())) }
    presence(path) {
      // true while connected; Firebase deletes it on disconnect, and we set it again on reconnect.
      // Returns a function that clears it straight away (for leaving a room on purpose).
      const mark = this.ref(path)
      const stop = this.db.onValue(this.ref('.info/connected'), snap => {
        if (!snap.val()) return
        this.db.onDisconnect(mark).remove().then(() => this.db.set(mark, true))
      })
      return () => { stop(); this.db.onDisconnect(mark).cancel(); return this.db.remove(mark) }
    }
  }

  class LocalTransport {
    // each value is stored under its own key, e.g. "sg:rooms/ABCD/picks/0/1", so tabs never overwrite each other
    async init() {
      this.uid = sessionStorage.getItem('sg_uid') || Math.random().toString(36).slice(2)
      sessionStorage.setItem('sg_uid', this.uid)
      this.listeners = new Set()
      this.channel = new BroadcastChannel('sushi-go-local')
      this.channel.onmessage = () => this.notifySoon()
      // other tabs see each stored value change separately; wait for the burst to finish
      // so nobody reads a half-written update (Firebase updates arrive all at once anyway)
      window.addEventListener('storage', () => this.notifySoon())
      return this
    }
    notify() { this.listeners.forEach(fn => fn()) }
    notifySoon() { clearTimeout(this.timer); this.timer = setTimeout(() => this.notify(), 60) }
    changed() { this.channel.postMessage('changed'); setTimeout(() => this.notify(), 0) }
    async get(path) { return this.read(path) }
    read(path) {
      const prefix = `sg:${path}`
      let result = null
      for (let i = 0; i < localStorage.length; i++) {
        const key = localStorage.key(i)
        if (key !== prefix && !key.startsWith(prefix + '/')) continue
        const value = JSON.parse(localStorage.getItem(key))
        if (key === prefix) return value
        const parts = key.slice(prefix.length + 1).split('/')
        result = result || {}
        let node = result
        parts.slice(0, -1).forEach(p => { node = node[p] = node[p] || {} })
        node[parts[parts.length - 1]] = value
      }
      return result
    }
    write(path, value) {
      if (value !== null && typeof value === 'object') Object.entries(value).forEach(([k, v]) => this.write(`${path}/${k}`, v))
      else localStorage.setItem(`sg:${path}`, JSON.stringify(value))
    }
    async set(path, value) {
      const prefix = `sg:${path}`
      for (let i = localStorage.length - 1; i >= 0; i--) {
        const key = localStorage.key(i)
        if (key === prefix || key.startsWith(prefix + '/')) localStorage.removeItem(key)
      }
      if (value !== null) this.write(path, value)
      this.changed()
    }
    async update(path, values) {
      // like Firebase: each key's old value is replaced, not merged
      Object.entries(values).forEach(([k, v]) => {
        const prefix = `sg:${path}/${k}`
        for (let i = localStorage.length - 1; i >= 0; i--) {
          const key = localStorage.key(i)
          if (key === prefix || key.startsWith(prefix + '/')) localStorage.removeItem(key)
        }
        if (v !== null) this.write(`${path}/${k}`, v)
      })
      this.changed()
    }
    async push(path, value) {
      await this.set(`${path}/${Date.now()}${Math.random().toString(36).slice(2, 6)}`, value)
    }
    presence(path) {
      // best effort for testing: drop the mark when the tab closes
      this.set(path, true)
      const drop = () => { localStorage.removeItem(`sg:${path}`); this.channel.postMessage('changed'); this.changed() }
      window.addEventListener('pagehide', drop)
      return () => { window.removeEventListener('pagehide', drop); drop() }
    }
    on(path, callback) {
      const fn = () => callback(this.read(path))
      this.listeners.add(fn)
      setTimeout(fn, 0)
      return () => this.listeners.delete(fn)
    }
  }

  // ---------------- rooms ----------------

  // random order (Fisher-Yates), used to seat players randomly
  function shuffle(list) {
    const a = list.slice()
    for (let i = a.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [a[i], a[j]] = [a[j], a[i]]
    }
    return a
  }

  const LETTERS = 'ABCDEFGHJKLMNPQRSTUVWXYZ'                      // no I or O, easy to read out
  const newCode = () => Array.from({ length: 4 }, () => LETTERS[Math.floor(Math.random() * LETTERS.length)]).join('')

  const DAY = 24 * 60 * 60 * 1000

  // roomIndex/<code> = when that room was last used. It lets any browser find and delete old rooms
  // (there's no server to do it), and lets a new room pick a code nobody is using.
  async function cleanup(t) {
    try {
      const index = (await t.get('roomIndex')) || {}
      for (const [code, at] of Object.entries(index)) {
        if (Date.now() - at < DAY) continue
        await t.set(`rooms/${code}`, null)
        await t.set(`roomIndex/${code}`, null)
      }
    } catch (e) { console.warn('Room cleanup skipped:', e.message) }   // never blocks making a room
  }
  const touch = (t, code) => t.set(`roomIndex/${code}`, Date.now()).catch(() => {})

  const Rooms = {
    async create(t, n, name) {
      await cleanup(t)
      // pick a code that isn't in use (a room from over a day ago can be reused)
      let code = null
      for (let i = 0; i < 20 && !code; i++) {
        const c = newCode()
        const created = await t.get(`rooms/${c}/created`)
        if (!created || Date.now() - created > DAY) code = c
      }
      if (!code) throw new Error('Couldn\'t find a free room code. Try again.')
      await t.set(`rooms/${code}`, {
        n, host: t.uid, status: 'lobby', created: Date.now(),
        players: { [t.uid]: { name, joined: Date.now() } },
      })
      await touch(t, code)
      return code
    },

    async join(t, code, name) {
      const room = await t.get(`rooms/${code}`)
      if (!room) throw new Error(`No room called ${code}.`)
      if (room.kicked && room.kicked[t.uid]) throw new Error('The host removed you from this room.')
      if (room.players && room.players[t.uid]) return room           // already in it
      if (room.status === 'playing') return Rooms.takeAISeat(t, code, room, name)
      if (room.status !== 'lobby') throw new Error('That game has already finished.')
      if (Object.keys(room.players || {}).length >= room.n) throw new Error('That room is full.')
      await t.set(`rooms/${code}/players/${t.uid}`, { name, joined: Date.now() })
      return room
    },

    // leaving the waiting room: you're taken off the list; if you were the host, the next person to join takes over
    leaveLobby(t, code, room) {
      const others = Object.entries(room.players || {}).filter(([uid]) => uid !== t.uid).sort((a, b) => a[1].joined - b[1].joined)
      const values = { [`players/${t.uid}`]: null }
      if (room.host === t.uid && others.length) values.host = others[0][0]
      return t.update(`rooms/${code}`, values)
    },

    // someone closed their tab in the waiting room: take them off the list (they can still join again),
    // and hand the host role on if it was the host who went
    dropFromLobby(t, code, uid, newHost) {
      const values = { [`players/${uid}`]: null }
      if (newHost) values.host = newHost
      return t.update(`rooms/${code}`, values)
    },

    // the host removes someone from the waiting room (and they can't join this room again)
    kick: (t, code, uid) => t.update(`rooms/${code}`, { [`players/${uid}`]: null, [`kicked/${uid}`]: true }),

    // joining a game already under way: take a seat that started as an AI (never one a player left,
    // which keeps its owner's uid so they can come back). The AI's earlier picks stay; you carry on from here.
    async takeAISeat(t, code, room, name) {
      const seats = room.seats || {}
      const free = Object.keys(seats).filter(s => seats[s].ai && !seats[s].uid)
      if (!free.length) throw new Error('That game has already started and every seat is taken.')
      const seat = free[Math.floor(Math.random() * free.length)]
      const done = Object.values(room.picks || {}).filter(p => Object.keys(p).length >= room.n).length   // turns played so far
      await t.update(`rooms/${code}`, { [`seats/${seat}`]: { uid: t.uid, name, ai: false, joinedTurn: done },
                                        [`players/${t.uid}`]: { name, joined: Date.now() } })
      const check = await t.get(`rooms/${code}/seats/${seat}`)          // someone else may have grabbed it at the same moment
      if (!check || check.uid !== t.uid) throw new Error('Someone just took that seat. Try joining again.')
      return room
    },

    async start(t, code, room) {
      // everyone who joined plus AIs for the empty seats, in a random seating order
      const humans = Object.entries(room.players).sort((a, b) => a[1].joined - b[1].joined).slice(0, room.n)
        .map(([uid, p]) => ({ uid, name: p.name, ai: false }))
      const everyone = humans.concat(Array.from({ length: room.n - humans.length }, () => ({ ai: true })))
      const seats = Object.fromEntries(shuffle(everyone).map((v, s) => [s, v]))
      await t.update(`rooms/${code}`, { status: 'playing', seed: Math.floor(Math.random() * 2 ** 31), seats })
      await touch(t, code)
    },

    pick: (t, code, turn, seat, card) => t.set(`rooms/${code}/picks/${turn}/${seat}`, card),

    fillAI(t, code, turn, picks, thinking) {
      const values = {}
      Object.entries(picks).forEach(([seat, card]) => { values[`picks/${turn}/${seat}`] = card })
      Object.entries(thinking).forEach(([seat, list]) => { values[`thinking/${turn}/${seat}`] = list })
      return t.update(`rooms/${code}`, values)
    },

    // mark this browser as connected to the room (so others can see if you leave)
    presence: (t, code) => t.presence(`rooms/${code}/online/${t.uid}`),

    // an AI takes over a seat; reclaim = the person came back and takes it again
    makeAI: (t, code, seat) => t.set(`rooms/${code}/seats/${seat}/ai`, true),
    reclaim: (t, code, seat) => t.set(`rooms/${code}/seats/${seat}/ai`, false),

    finish: (t, code) => t.set(`rooms/${code}/status`, 'done'),

    // same room, same people, new deal. Old picks are cleared first, then the new seed starts the game,
    // so no browser can apply an old pick to the new game. People who left become AIs.
    async rematch(t, code, room) {
      for (const key of ['picks', 'thinking']) await t.set(`rooms/${code}/${key}`, null)
      // same people, new random seating order
      const online = room.online || {}
      const players = Object.values(room.seats || {}).filter(Boolean)
        .map(v => v.ai || !v.uid || online[v.uid] ? { ...v } : { ...v, ai: true })
      const seats = Object.fromEntries(shuffle(players).map((v, s) => [s, v]))
      await t.update(`rooms/${code}`, { seats, status: 'playing', seed: Math.floor(Math.random() * 2 ** 31), games: (room.games || 1) + 1 })
      await touch(t, code)
    },
  }

  // ---------------- human vs AI results ----------------

  const Results = {
    record(t, { n, humans, winner }) {
      // anonymous: only the table size and who won
      return t.push('results', { n, humans, winner, at: Date.now() })
    },
  }

  async function connect() {
    // Firebase if configured, the local test transport with ?local=1, otherwise offline
    if (new URLSearchParams(location.search).has('local')) return new LocalTransport().init()
    if (window.FIREBASE_CONFIG) return new FirebaseTransport().init(window.FIREBASE_CONFIG)
    return null
  }

  window.SushiOnline = { connect, Rooms, Results }
})()
