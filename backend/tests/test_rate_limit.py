from airport.infrastructure.rate_limit import RedisRateLimiter
from tests.fakes import FakeClock, FakeRedis


def make_limiter(limit: int = 3) -> tuple[RedisRateLimiter, FakeRedis, FakeClock]:
    redis, clock = FakeRedis(), FakeClock()
    return RedisRateLimiter(redis, limit=limit, clock=clock), redis, clock


async def test_requests_up_to_the_limit_are_allowed() -> None:
    limiter, _, _ = make_limiter(limit=3)

    results = [await limiter.hit(client_id=1) for _ in range(3)]

    assert all(result.allowed for result in results)


async def test_request_over_the_limit_is_refused_with_retry_after() -> None:
    limiter, _, _ = make_limiter(limit=3)
    for _ in range(3):
        await limiter.hit(1)

    result = await limiter.hit(1)

    assert result.allowed is False
    assert result.retry_after == 45  # the clock stands 15 s into the minute


async def test_counter_starts_again_in_the_next_minute() -> None:
    limiter, _, clock = make_limiter(limit=1)
    await limiter.hit(1)
    assert (await limiter.hit(1)).allowed is False

    clock.now += 45  # the next minute begins

    assert (await limiter.hit(1)).allowed is True


async def test_each_client_has_its_own_counter() -> None:
    limiter, _, _ = make_limiter(limit=1)
    await limiter.hit(1)

    assert (await limiter.hit(1)).allowed is False
    assert (await limiter.hit(2)).allowed is True


async def test_counter_expires_by_itself_and_only_the_first_hit_sets_that() -> None:
    limiter, redis, _ = make_limiter()

    await limiter.hit(7)
    await limiter.hit(7)

    assert redis.counters == {"ratelimit:7:100": 2}
    assert redis.ttls == {"ratelimit:7:100": 60}


async def test_limiter_fails_open_when_redis_is_down() -> None:
    limiter, redis, _ = make_limiter(limit=1)
    redis.is_down = True

    results = [await limiter.hit(1) for _ in range(5)]

    assert all(result.allowed for result in results)


async def test_result_reports_limit_remaining_and_reset() -> None:
    limiter, _, _ = make_limiter(limit=3)

    results = [await limiter.hit(1) for _ in range(3)]

    assert [result.limit for result in results] == [3, 3, 3]
    assert [result.remaining for result in results] == [2, 1, 0]
    assert [result.reset for result in results] == [45, 45, 45]  # 15 s into the minute


async def test_refused_result_has_nothing_remaining_and_the_same_reset() -> None:
    limiter, _, _ = make_limiter(limit=1)
    await limiter.hit(1)

    refused = await limiter.hit(1)

    assert refused.allowed is False
    assert (refused.limit, refused.remaining, refused.reset) == (1, 0, 45)
    assert refused.retry_after == refused.reset


async def test_remaining_stays_at_zero_far_over_the_limit() -> None:
    limiter, _, _ = make_limiter(limit=1)

    results = [await limiter.hit(1) for _ in range(4)]

    assert [result.remaining for result in results] == [0, 0, 0, 0]


async def test_reset_counts_down_with_the_clock_and_starts_over_in_a_new_minute() -> None:
    limiter, _, clock = make_limiter(limit=5)
    assert (await limiter.hit(1)).reset == 45

    clock.now += 30  # 45 s into the minute
    assert (await limiter.hit(1)).reset == 15

    clock.now += 15  # the next minute starts: a fresh counter and a full window
    fresh = await limiter.hit(1)
    assert (fresh.remaining, fresh.reset) == (4, 60)


async def test_result_has_no_numbers_to_report_when_redis_is_down() -> None:
    limiter, redis, _ = make_limiter(limit=3)
    redis.is_down = True

    result = await limiter.hit(1)

    assert result.allowed is True
    assert result.limit is None


async def test_own_limit_replaces_the_default_for_that_call() -> None:
    limiter, _, _ = make_limiter(limit=100)

    results = [await limiter.hit(1, limit=2) for _ in range(3)]

    assert [result.allowed for result in results] == [True, True, False]
    assert [result.limit for result in results] == [2, 2, 2]
    assert [result.remaining for result in results] == [1, 0, 0]


async def test_no_own_limit_means_the_default() -> None:
    limiter, _, _ = make_limiter(limit=3)

    result = await limiter.hit(1, limit=None)

    assert (result.limit, result.remaining) == (3, 2)
