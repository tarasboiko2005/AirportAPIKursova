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
