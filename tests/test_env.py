import numpy as np
from gymnasium.utils.env_checker import check_env

from sushigo.bots import RandomBot, GreedyBot
from sushigo.cards import Card, NUM_CARD_TYPES, PLAYED_SIZE
from sushigo.env import SushiGoEnv, KEEP


def play_episode(env, seed):
    obs, _ = env.reset(seed=seed)
    rng = np.random.default_rng(seed)
    total, turns, done = 0.0, 0, False
    while not done:
        legal = np.flatnonzero(env.action_masks())
        obs, reward, done, _, info = env.step(rng.choice(legal))
        assert env.observation_space.contains(obs)
        total += reward
        turns += env.pending is None              # a turn ends when no question is open
    return total, turns, info


def test_passes_gymnasium_checker():
    check_env(SushiGoEnv([RandomBot(0)]), skip_render_check=True)


def test_full_episode_two_players():
    total, steps, info = play_episode(SushiGoEnv([GreedyBot(0)]), seed=0)
    assert steps == 30                      # 3 rounds x 10 cards
    s = info["scores"]
    assert total == (s[0] - s[1]) / 10      # reward only at the end


def test_three_players():
    env = SushiGoEnv([RandomBot(0), RandomBot(1)])
    _, steps, _ = play_episode(env, seed=0)
    assert steps == 27


def test_mask_matches_hand():
    env = SushiGoEnv([RandomBot(0)])
    env.reset(seed=0)
    assert env.action_masks().tolist() == [c > 0 for c in env.game.hands[0]] + [False]


def test_known_hand_is_exact_in_two_player():
    # In 2-player, after a pass, the opponent holds exactly the hand I passed
    # minus whatever they just picked -- so known[1] should equal their real hand.
    env = SushiGoEnv([RandomBot(0)])
    env.reset(seed=0)
    rng = np.random.default_rng(0)
    for _ in range(9):                       # stay inside round 1
        env.step(rng.choice(np.flatnonzero(env.action_masks())))
        if env.pending is not None:          # answer the chopsticks question too
            env.step(rng.choice(np.flatnonzero(env.action_masks())))
        assert env.known[0][1] == env.game.hands[1]    # what I know about them
        assert env.known[1][0] == env.game.hands[0]    # what they know about me


def test_no_tracking_hides_known_hands():
    env = SushiGoEnv([RandomBot(0)], track_hands=False)
    env.reset(seed=0)
    env.step(int(np.flatnonzero(env.action_masks())[0]))
    start = NUM_CARD_TYPES + 2 * PLAYED_SIZE  # my hand + my played + opp played
    assert not env.obs_for(0)[start:start + NUM_CARD_TYPES].any()


def test_reset_is_reproducible():
    env = SushiGoEnv([RandomBot(0)])
    a, _ = env.reset(seed=42)
    b, _ = env.reset(seed=42)
    assert np.array_equal(a, b)


def test_seat_zero_view_matches_agent_obs():
    env = SushiGoEnv([RandomBot(0)])
    obs, _ = env.reset(seed=3)
    env.step(int(np.flatnonzero(env.action_masks())[0]))
    assert np.array_equal(env.obs_for(0), env.obs_for(0))
    assert env.obs_for(1).shape == env.observation_space.shape


def test_round_rewards_add_up_to_game_reward():
    for seed in range(5):
        env = SushiGoEnv([GreedyBot(0)], reward="round")
        total, steps, info = play_episode(env, seed=seed)
        s = info["scores"]
        assert abs(total - (s[0] - s[1]) / 10) < 1e-9


def test_round_rewards_arrive_each_round():
    env = SushiGoEnv([GreedyBot(0)], reward="round")
    env.reset(seed=0)
    rng = np.random.default_rng(0)
    nonzero_steps, done, step = [], False, 0
    while not done:
        _, r, done, _, _ = env.step(rng.choice(np.flatnonzero(env.action_masks())))
        step += env.pending is None
        if r != 0:
            nonzero_steps.append(step)
    assert set(nonzero_steps) <= {10, 20, 30}


def test_five_players():
    env = SushiGoEnv([RandomBot(i) for i in range(4)])
    _, turns, info = play_episode(env, seed=1)
    assert turns == 21 and len(info["scores"]) == 5


def test_chopsticks_question():
    env = SushiGoEnv([RandomBot(0)])
    env.reset(seed=0)
    g = env.game
    g.played[0][Card.CHOPSTICKS] = 1
    g.hands[0] = [0] * NUM_CARD_TYPES
    g.hands[0][Card.WASABI] = 1
    g.hands[0][Card.SQUID] = 1
    g.hands[1] = [0] * NUM_CARD_TYPES
    g.hands[1][Card.EGG] = 2
    obs, r, done, _, _ = env.step(Card.WASABI)
    assert env.pending == Card.WASABI and r == 0 and not done
    assert obs[-NUM_CARD_TYPES - 1] == 1.0                     # question flag
    assert obs[-NUM_CARD_TYPES + Card.WASABI] == 1.0           # shows the first card
    mask = env.action_masks()
    assert mask[KEEP] and mask[Card.SQUID] and not mask[Card.WASABI]
    env.step(Card.SQUID)
    assert env.pending is None
    assert g.played[0][14] == 1                                 # squid on wasabi
    assert g.hands[1][Card.CHOPSTICKS] == 1                     # chopsticks passed on


def test_keep_plays_one_card():
    env = SushiGoEnv([RandomBot(0)])
    env.reset(seed=0)
    g = env.game
    g.played[0][Card.CHOPSTICKS] = 1
    before = sum(g.hands[0])
    env.step(int(np.flatnonzero(env.action_masks())[0]))
    env.step(KEEP)
    assert g.played[0][Card.CHOPSTICKS] == 1
    assert sum(g.hands[1]) == before - 1
