// Sushi Go! game + trained AI, running fully in the browser.
// The Game class mirrors sushigo/game.py, scoring.py and env.py line for line, so the
// exported networks see exactly the same observation they saw in training.
;(function () {
  const D = (typeof window !== 'undefined' ? window : globalThis).SUSHI_DATA   // written by export_web.py
  const N_TYPES = D.names.length
  const C = Object.fromEntries(D.names.map((name, i) => [name, i]))          // card name -> number
  const KEEP = N_TYPES                                                        // "keep my chopsticks" action
  const ON_WASABI = { [C.EGG]: D.wasabi_slots.EGG, [C.SALMON]: D.wasabi_slots.SALMON, [C.SQUID]: D.wasabi_slots.SQUID }

  // a pick as a list of cards. From the database it can be a number, an array, or {0: .., 1: ..}
  const asCards = a => Array.isArray(a) ? a.map(Number) : (a && typeof a === 'object' ? Object.values(a).map(Number) : [Number(a)])
  const zeros = n => new Array(n).fill(0)
  const sum = a => a.reduce((x, y) => x + y, 0)
  const argmax = a => a.reduce((best, v, i) => v > a[best] ? i : best, 0)

  // seeded random numbers, so every player in an online room deals the same deck
  function mulberry32(seed) {
    return function () {
      seed |= 0; seed = seed + 0x6D2B79F5 | 0
      let t = Math.imul(seed ^ seed >>> 15, 1 | seed)
      t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t
      return ((t ^ t >>> 14) >>> 0) / 4294967296
    }
  }

  // ---------------- cards ----------------

  function buildDeck(random) {
    const deck = []
    D.deck_counts.forEach((count, card) => { for (let i = 0; i < count; i++) deck.push(card) })
    for (let i = deck.length - 1; i > 0; i--) {                    // shuffle
      const j = Math.floor(random() * (i + 1));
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
    constructor(n, deck = null, seed = null) {
      this.n = n
      const random = seed === null ? Math.random : mulberry32(seed)
      this.deck = deck ? deck.slice() : buildDeck(random)          // a fixed deck is only for tests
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

    canUseChopsticks(seat) {
      // chopsticks on the table, and at least 2 cards to take
      return this.played[seat][C.CHOPSTICKS] > 0 && sum(this.hands[seat]) >= 2
    }

    step(actions) {
      // actions[p] = a card, or [card, card] to use chopsticks
      const picks = actions.map(asCards)
      picks.forEach((cards, p) => {
        const hand = this.hands[p].slice()
        if (cards.length === 2 && !this.canUseChopsticks(p)) throw new Error(`player ${p} can't use chopsticks`)
        cards.forEach(c => { if (!(hand[c] > 0)) throw new Error(`player ${p} doesn't have card ${c}`); hand[c] -= 1 })
      })
      const passed = this.hands.map((h, p) => {
        const c = h.slice()
        picks[p].forEach(card => { c[card] -= 1 })
        if (picks[p].length === 2) c[C.CHOPSTICKS] += 1
        return c
      })
      picks.forEach((cards, p) => {
        cards.forEach(card => {                                    // in order: wasabi, then nigiri
          this.hands[p][card] -= 1
          addToPlayed(this.played[p], card)
          if (card === C.PUDDING) this.puddings[p] += 1
        })
        if (cards.length === 2) {                                  // chopsticks go back into the hand
          this.played[p][C.CHOPSTICKS] -= 1
          this.hands[p][C.CHOPSTICKS] += 1
        }
      })
      this.hands = [this.hands[this.n - 1], ...this.hands.slice(0, -1)]   // pass hands left
      if (sum(this.hands[0]) === 0) this.endRound()                       // new round resets known
      else this.updateKnown(passed, picks)
    }

    updateKnown(passed, picks) {
      for (let s = 0; s < this.n; s++) {
        let k = this.known[s]
        for (let p = 0; p < this.n; p++) {
          if (p === s) continue
          picks[p].forEach(c => { if (k[p][c] > 0) k[p][c] -= 1 })
          if (picks[p].length === 2) k[p][C.CHOPSTICKS] += 1      // their chopsticks went into that hand
        }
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

    obsFor(seat, pending = null) {
      // exactly env.obs_for(): counts / 5, then round, puddings, scores, cards left,
      // and the chopsticks question (pending = the card already picked this turn)
      const n = this.n
      const order = [seat, ...Array.from({ length: n - 1 }, (_, i) => (seat + i + 1) % n)]
      const others = order.slice(1)
      const hand = this.hands[seat].slice()
      if (pending !== null) hand[pending] -= 1
      const counts = [hand, this.played[seat], ...others.map(p => this.played[p]),
        ...others.map(p => this.known[seat][p])].flat().map(x => x / 5)
      const extra = [1, 2, 3].map(r => this.round === r ? 1 : 0)
        .concat(order.map(p => this.puddings[p] / 10), order.map(p => this.scores[p] / 50),
          [sum(this.hands[seat]) / D.hand_size[n]], [pending !== null ? 1 : 0],
          zeros(N_TYPES).map((_, c) => c === pending ? 1 : 0))
      return counts.concat(extra)
    }

    maskFor(seat, pending = null) {
      // legal actions: cards in hand (minus the pending one), KEEP only for the chopsticks question
      const hand = this.hands[seat].slice()
      if (pending !== null) hand[pending] -= 1
      return hand.map(c => c > 0).concat([pending !== null])
    }

    lead(seat) {
      // points ahead of the best other player (negative = behind)
      return this.scores[seat] - Math.max(...this.scores.filter((_, p) => p !== seat))
    }
  }

  // ---------------- the trained networks ----------------

  function forward(layers, x) {
    // tanh hidden layers, plain last layer
    layers.forEach((layer, i) => {
      x = layer.w.map((row, j) => row.reduce((acc, w, k) => acc + w * x[k], layer.b[j]))
      if (i < layers.length - 1) x = x.map(Math.tanh)
    })
    return x
  }

  function policyProbs(layers, obs, legal) {
    // action probabilities; illegal actions get 0%
    const logits = forward(layers, obs)
    const maxLogit = Math.max(...logits.filter((_, i) => legal[i]))
    const exp = logits.map((v, i) => legal[i] ? Math.exp(v - maxLogit) : 0)
    const total = sum(exp)
    return exp.map(e => e / total)
  }

  // the value network predicts the rest of the game's reward (points ahead, divided by 10)
  const valueOf = (layers, obs) => forward(layers, obs)[0] * 10

  // ---------------- move ratings (the review) ----------------

  const LABELS = ['Best', 'Good', 'Inaccuracy', 'Mistake', 'Blunder']

  function rateMove(probs, chosen, legal) {
    // compare your pick with the AI's favourite: 1 = same as the AI, near 0 = the AI hated it
    const choices = legal.filter(Boolean).length
    const best = argmax(probs)
    const score = probs[chosen] / probs[best]
    let label = chosen === best ? 'Best' : score >= 0.5 ? 'Good' : score >= 0.2 ? 'Inaccuracy' : score >= 0.05 ? 'Mistake' : 'Blunder'
    if (choices === 1) label = 'Forced'
    return { label, score, best, forced: choices === 1 }
  }

  // ---------------- a match: one game from one player's point of view ----------------

  class Match {
    // n players, seed (shared in online rooms), mySeat = whose screen this is,
    // humans = { seat: name } for other people, every other seat is an AI
    constructor({ n, seed = null, mySeat = 1, humans = {} }) {
      this.n = n
      this.mySeat = mySeat
      this.humans = { ...humans, [mySeat]: 'You' }
      this.game = new Game(n, null, seed)
      this.policy = D.models[n].policy
      this.value = D.models[n].value
      this.turn = 0
      this.roundResults = []
      this.review = { moves: [], evals: [] }
    }

    isAI(seat) { return !(seat in this.humans) }

    makeAI(seat) { delete this.humans[seat] }                     // a player left: the AI takes over

    seatName(seat) {
      if (!this.isAI(seat)) return this.humans[seat]
      const ais = Array.from({ length: this.n - 1 }, (_, k) => (this.mySeat + k + 1) % this.n).filter(s => this.isAI(s))
      return ais.length === 1 ? 'AI' : `AI ${ais.indexOf(seat) + 1}`
    }

    decide(seat, pending = null) {
      // the policy's probabilities for one decision (first card, or the chopsticks question)
      const g = this.game
      return policyProbs(this.policy, g.obsFor(seat, pending), g.maskFor(seat, pending))
    }

    aiPick(seat) {
      // returns cards: [card] or [card, card] (chopsticks), plus what the AI considered
      const g = this.game
      const probs = this.decide(seat)
      const first = argmax(probs)
      const thinking = g.hands[seat].flatMap((c, i) => c > 0 ? [{ card: i, count: c, p: probs[i] }] : [])
      if (!g.canUseChopsticks(seat)) return { cards: [first], thinking }
      const p2 = this.decide(seat, first)
      const second = argmax(p2)
      const chop = { keep: p2[KEEP], p: second === KEEP ? p2[KEEP] : p2[second] }
      return { cards: second === KEEP ? [first] : [first, second], thinking, chop }
    }

    state() {
      const g = this.game, me = this.mySeat
      const winner = g.done ? g.winner() : undefined
      const makiNow = scoreMaki(g.played.map(makiIcons))          // maki standings if the round ended now
      return {
        n_players: this.n, you: me, round: g.round, turn: this.turn, hand: g.hands[me].slice(),
        players: [...Array(this.n).keys()].map(seat => ({
          seat, name: this.seatName(seat), is_you: seat === me, is_ai: this.isAI(seat),
          played: g.played[seat].slice(), score: g.scores[seat], puddings: g.puddings[seat],
          round_points: scoreOwn(g.played[seat]), maki: makiIcons(g.played[seat]),
          live: scoreOwn(g.played[seat]) + makiNow[seat],             // this round so far, maki included
          hand_size: sum(g.hands[seat]),
        })),
        round_results: this.roundResults,
        over: g.done,
        winner: !g.done ? null : (winner === null ? 'draw' : this.seatName(winner)),
        winner_seat: winner ?? null,
      }
    }

    // apply one turn: picks[seat] = [card] or [card, card] for every seat (yours, other humans', AIs')
    applyTurn(rawPicks, thinking = {}) {
      const g = this.game, n = this.n, me = this.mySeat
      const picks = {}
      for (let seat = 0; seat < n; seat++) picks[seat] = asCards(rawPicks[seat])
      const mine = picks[me]

      // review: how the AI would rate your pick (and your chopsticks choice), and the evaluation before it
      const obs = g.obsFor(me), legal = g.maskFor(me)
      const probs = policyProbs(this.policy, obs, legal)
      const base = { turn: this.turn, round: g.round, pick: this.turn % D.hand_size[n] + 1, hand: g.hands[me].slice() }
      // your time ran out and a random card was played for you, or the AI played this seat before you joined:
      // shown in the review, not counted in your accuracy
      const t = thinking[me] || {}
      const auto = t.before ? { label: 'Forced', forced: true, before: true }
        : t.auto ? { label: 'Forced', forced: true, auto: true } : {}
      this.review.evals.push({ turn: this.turn, round: g.round, lead: g.lead(me) + valueOf(this.value, obs) })
      this.review.moves.push({ ...base, kind: 'card', chosen: mine[0], probs, ...rateMove(probs, mine[0], legal), ...auto })
      if (g.canUseChopsticks(me)) {
        const legal2 = g.maskFor(me, mine[0])
        const probs2 = policyProbs(this.policy, g.obsFor(me, mine[0]), legal2)
        const chosen2 = mine.length === 2 ? mine[1] : KEEP
        this.review.moves.push({ ...base, kind: 'chopsticks', first: mine[0], chosen: chosen2, probs: probs2,
          ...rateMove(probs2, chosen2, legal2), ...auto })
      }

      // keep this round's final tables for the summary (the game clears them)
      const roundBefore = g.round, scoresBefore = g.scores.slice()
      const finalPlayed = g.played.map((p, seat) => {
        const c = p.slice()
        picks[seat].forEach(card => addToPlayed(c, card))
        if (picks[seat].length === 2) c[C.CHOPSTICKS] -= 1
        return c
      })

      g.step([...Array(n).keys()].map(seat => picks[seat]))
      this.turn += 1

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
        this.roundResults.push(roundEnd)
      }
      if (g.done) this.review.evals.push({ turn: this.turn, round: D.rounds, lead: g.lead(me), final: true })
      return { state: this.state(), turn: { picks, thinking }, round_end: roundEnd }
    }

    // solo game: you pick (one card, or two with chopsticks), every other seat is an AI
    playLocal(cards) {
      if (this.game.done) throw new Error('Game is over.')
      const picks = { [this.mySeat]: asCards(cards) }, thinking = {}
      for (let seat = 0; seat < this.n; seat++) {
        if (seat === this.mySeat) continue
        const ai = this.aiPick(seat)
        picks[seat] = ai.cards
        thinking[seat] = { options: ai.thinking, chop: ai.chop || null }
      }
      return this.applyTurn(picks, thinking)
    }

    summary(round = null) {
      // accuracy = how close your picks were to the AI's favourite (forced moves don't count)
      // round = 1, 2 or 3 for one round only; null for the whole game
      const moves = this.review.moves.filter(m => round === null || m.round === round)
      const rated = moves.filter(m => !m.forced)
      const counts = Object.fromEntries(LABELS.concat('Forced').map(l => [l, 0]))
      moves.forEach(m => { counts[m.label] += 1 })
      const accuracy = rated.length ? 100 * sum(rated.map(m => m.score)) / rated.length : 100
      return { accuracy, counts, moves, evals: this.review.evals }
    }
  }

  // names for every played slot (cards + nigiri on wasabi)
  const cardNames = Object.fromEntries(D.names.map((name, i) => [i, name]))
  Object.entries(D.wasabi_slots).forEach(([nigiri, slot]) => { cardNames[slot] = `WASABI_${nigiri}` })

  const api = { players: D.players, cards: cardNames, handSize: D.hand_size, KEEP, Game, Match, policyProbs, valueOf, rateMove, asCards }
  if (typeof window !== 'undefined') window.SushiGo = api
  if (typeof module !== 'undefined') module.exports = api
})()
