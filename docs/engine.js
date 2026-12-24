// Sushi Go! game + trained AI, running fully in the browser.
// This mirrors sushigo/game.py, scoring.py and env.py line for line, so the
// exported networks see exactly the same observation they saw in training.
;(function () {
    const D = (typeof window !== 'undefined' ? window : globalThis).SUSHI_DATA   // written by export_web.py
    const N_TYPES = D.names.length
    const C = Object.fromEntries(D.names.map((name, i) => [name, i]))          // card name -> number
    const ON_WASABI = { [C.EGG]: D.wasabi_slots.EGG, [C.SALMON]: D.wasabi_slots.SALMON, [C.SQUID]: D.wasabi_slots.SQUID }
    const YOU = 1
  
    const zeros = n => new Array(n).fill(0)
    const sum = a => a.reduce((x, y) => x + y, 0)
  
    // ---------------- cards ----------------
  
    function buildDeck() {
      const deck = []
      D.deck_counts.forEach((count, card) => { for (let i = 0; i < count; i++) deck.push(card) })
      for (let i = deck.length - 1; i > 0; i--) {                    // shuffle
        const j = Math.floor(Math.random() * (i + 1));
        [deck[i], deck[j]] = [deck[j], deck[i]]
      }
      return deck
    }
  
    function deal(deck, n) {
      const hands = []
      for (let p = 0; p < n; p++) {
        const hand = zeros(N_TYPES)
        for (let i = 0; i < D.hand_size[n]; i++) hand[deck.pop()] += 1
        hands.push(hand)
      }
      return hands
    }
  
    function addToPlayed(played, card) {
      // a nigiri on top of an unused wasabi goes into its own "on wasabi" slot
      if (card in ON_WASABI && played[C.WASABI] > 0) {
        played[C.WASABI] -= 1
        played[ON_WASABI[card]] += 1
      } else {
        played[card] += 1
      }
    }
  
    // ---------------- scoring ----------------
  
    const NIGIRI_POINTS = [[C.EGG, 1], [C.SALMON, 2], [C.SQUID, 3],
      [D.wasabi_slots.EGG, 3], [D.wasabi_slots.SALMON, 6], [D.wasabi_slots.SQUID, 9]]
  
    function scoreOwn(p) {
      const tempura = Math.floor(p[C.TEMPURA] / 2) * 5
      const sashimi = Math.floor(p[C.SASHIMI] / 3) * 10
      const dumplings = [0, 1, 3, 6, 10, 15][Math.min(p[C.DUMPLING], 5)]
      const nigiri = sum(NIGIRI_POINTS.map(([slot, pts]) => p[slot] * pts))
      return tempura + sashimi + dumplings + nigiri
    }
  
    const makiIcons = p => p[C.MAKI_1] + 2 * p[C.MAKI_2] + 3 * p[C.MAKI_3]
  
    function scoreMaki(icons) {
      const points = zeros(icons.length)
      const top = Math.max(...icons)
      if (top === 0) return points
      const winners = icons.flatMap((x, p) => x === top ? [p] : [])
      winners.forEach(p => { points[p] = Math.floor(6 / winners.length) })
      const rest = icons.filter(x => x > 0 && x < top)
      if (winners.length === 1 && rest.length) {
        const second = Math.max(...rest)
        const seconds = icons.flatMap((x, p) => x === second ? [p] : [])
        seconds.forEach(p => { points[p] = Math.floor(3 / seconds.length) })
      }
      return points
    }
  
    function scorePudding(puddings) {
      const points = zeros(puddings.length)
      const hi = Math.max(...puddings), lo = Math.min(...puddings)
      if (hi === lo) return points
      const most = puddings.flatMap((x, p) => x === hi ? [p] : [])
      most.forEach(p => { points[p] = Math.floor(6 / most.length) })
      if (puddings.length > 2) {                                     // no penalty with 2 players
        const fewest = puddings.flatMap((x, p) => x === lo ? [p] : [])
        fewest.forEach(p => { points[p] = -Math.floor(6 / fewest.length) })
      }
      return points
    }
  
    function scoreRound(allPlayed) {
      const maki = scoreMaki(allPlayed.map(makiIcons))
      return allPlayed.map((p, i) => scoreOwn(p) + maki[i])
    }
  
    // ---------------- game (with hand tracking, like env.py) ----------------
  
    class Game {
      constructor(n, deck = null) {
        this.n = n
        this.deck = deck ? deck.slice() : buildDeck()                // a fixed deck is only for tests
        this.round = 1
        this.scores = zeros(n)
        this.puddings = zeros(n)
        this.done = false
        this.startRound()
      }
  
      startRound() {
        this.hands = deal(this.deck, this.n)
        this.played = Array.from({ length: this.n }, () => zeros(D.played_size))
        // known[s][p] = cards player s knows are in player p's hand
        this.known = Array.from({ length: this.n }, () => Array.from({ length: this.n }, () => zeros(N_TYPES)))
      }
  
      step(actions) {
        actions.forEach((card, p) => { if (!this.hands[p][card]) throw new Error(`player ${p} doesn't have card ${card}`) })
        const passed = this.hands.map((h, p) => { const c = h.slice(); c[actions[p]] -= 1; return c })
        actions.forEach((card, p) => {
          this.hands[p][card] -= 1
          addToPlayed(this.played[p], card)
          if (card === C.PUDDING) this.puddings[p] += 1
        })
        this.hands = [this.hands[this.n - 1], ...this.hands.slice(0, -1)]   // pass hands left
        if (sum(this.hands[0]) === 0) this.endRound()                       // new round resets known
        else this.updateKnown(passed, actions)
      }
  
      updateKnown(passed, actions) {
        for (let s = 0; s < this.n; s++) {
          let k = this.known[s]
          for (let p = 0; p < this.n; p++) if (p !== s && k[p][actions[p]] > 0) k[p][actions[p]] -= 1
          k = [k[this.n - 1], ...k.slice(0, -1)]                    // knowledge moves with the hands
          k[(s + 1) % this.n] = passed[s]                           // s knows the hand it just passed
          this.known[s] = k
        }
      }
  
      endRound() {
        scoreRound(this.played).forEach((s, p) => { this.scores[p] += s })
        if (this.round === D.rounds) {
          scorePudding(this.puddings).forEach((s, p) => { this.scores[p] += s })
          this.done = true
        } else {
          this.round += 1
          this.startRound()
        }
      }
  
      winner() {
        // highest score, then most pudding; still tied -> null (draw)
        const key = p => [this.scores[p], this.puddings[p]]
        const better = (a, b) => a[0] !== b[0] ? a[0] > b[0] : a[1] > b[1]
        let best = key(0)
        for (let p = 1; p < this.n; p++) if (better(key(p), best)) best = key(p)
        const tied = [...Array(this.n).keys()].filter(p => key(p)[0] === best[0] && key(p)[1] === best[1])
        return tied.length === 1 ? tied[0] : null
      }
  
      obsFor(seat) {
        // exactly env.obs_for(): counts / 5, then round, puddings, scores, cards left
        const n = this.n
        const order = [seat, ...Array.from({ length: n - 1 }, (_, i) => (seat + i + 1) % n)]
        const others = order.slice(1)
        const counts = [this.hands[seat], this.played[seat], ...others.map(p => this.played[p]),
          ...others.map(p => this.known[seat][p])].flat().map(x => x / 5)
        const extra = [1, 2, 3].map(r => this.round === r ? 1 : 0)
          .concat(order.map(p => this.puddings[p] / 10), order.map(p => this.scores[p] / 50),
            [sum(this.hands[seat]) / D.hand_size[n]])
        return counts.concat(extra)
      }
    }
  
    // ---------------- the trained network ----------------
  
    function policyProbs(layers, obs, hand) {
      // forward pass: tanh hidden layers, then card logits; illegal cards get 0%
      let x = obs
      layers.forEach((layer, i) => {
        x = layer.w.map((row, j) => row.reduce((acc, w, k) => acc + w * x[k], layer.b[j]))
        if (i < layers.length - 1) x = x.map(Math.tanh)
      })
      const legal = hand.map(c => c > 0)
      const maxLogit = Math.max(...x.filter((_, i) => legal[i]))
      const exp = x.map((v, i) => legal[i] ? Math.exp(v - maxLogit) : 0)
      const total = sum(exp)
      return exp.map(e => e / total)
    }
  
    const argmax = a => a.reduce((best, v, i) => v > a[best] ? i : best, 0)
  
    // ---------------- the same API the Python server had ----------------
  
    let session = null
  
    function seatName(n, seat) {
      if (seat === YOU) return 'You'
      return n === 2 ? 'AI' : `AI ${((seat - YOU) % n + n) % n}`
    }
  
    function state() {
      const g = session.game, n = g.n
      return {
        n_players: n, you: YOU, round: g.round, hand: g.hands[YOU].slice(),
        players: [...Array(n).keys()].map(seat => ({
          seat, name: seatName(n, seat), is_you: seat === YOU,
          played: g.played[seat].slice(), score: g.scores[seat], puddings: g.puddings[seat],
          round_points: scoreOwn(g.played[seat]), maki: makiIcons(g.played[seat]),
          hand_size: sum(g.hands[seat]),
        })),
        round_results: session.roundResults,
        over: g.done,
        winner: !g.done ? null : (g.winner() === null ? 'draw' : seatName(n, g.winner())),
      }
    }
  
    function newGame(players) {
      session = { game: new Game(players), layers: D.models[players], roundResults: [] }
      return { state: state() }
    }
  
    function play(card) {
      const g = session.game, n = g.n
      if (g.done) throw new Error('Game is over.')
      if (!g.hands[YOU][card]) throw new Error("You don't have that card.")
  
      // every AI decides from the same position, before anyone's card is applied
      const picks = { [YOU]: card }, thinking = {}
      for (let seat = 0; seat < n; seat++) {
        if (seat === YOU) continue
        const probs = policyProbs(session.layers, g.obsFor(seat), g.hands[seat])
        picks[seat] = argmax(probs)
        thinking[seat] = g.hands[seat].flatMap((c, i) => c > 0 ? [{ card: i, count: c, p: probs[i] }] : [])
      }
  
      // keep this round's final tables for the summary (the game clears them)
      const roundBefore = g.round, scoresBefore = g.scores.slice()
      const finalPlayed = g.played.map((p, seat) => { const c = p.slice(); addToPlayed(c, picks[seat]); return c })
  
      g.step([...Array(n).keys()].map(seat => picks[seat]))
  
      let roundEnd = null
      if (g.done || g.round !== roundBefore) {
        const maki = scoreMaki(finalPlayed.map(makiIcons))
        roundEnd = {
          round: roundBefore,
          players: finalPlayed.map((p, seat) => {
            const own = scoreOwn(p), gained = g.scores[seat] - scoresBefore[seat]
            return { seat, played: p, own, maki: maki[seat], pudding: gained - own - maki[seat], total: gained }
          }),
        }
        session.roundResults.push(roundEnd)
      }
      return { state: state(), turn: { picks, thinking }, round_end: roundEnd }
    }
  
    // names for all 14 slots, like /api/info
    const cardNames = Object.fromEntries(D.names.map((name, i) => [i, name]))
    Object.entries(D.wasabi_slots).forEach(([nigiri, slot]) => { cardNames[slot] = `WASABI_${nigiri}` })
  
    const api = { players: D.players, cards: cardNames, newGame, play, Game, policyProbs }
    if (typeof window !== 'undefined') window.SushiGo = api
    if (typeof module !== 'undefined') module.exports = api
  })()
  