import random
from typing import Any

from loguru import logger
from pydantic_core import from_json, to_json
from redis.asyncio import Redis

from app.config import settings

redis_client = Redis.from_url(settings.REDIS_URL, decode_responses=True)


async def set_cache(
    cache_key: str,
    data: Any,
    ttl: int | None = None,
) -> None:
    if not cache_key:
        return

    ttl = ttl or settings.CACHE_TTL + random.randint(0, 90)

    try:
        await redis_client.set(
            name=cache_key,
            value=to_json(data),
            ex=ttl,
        )

        logger.opt(depth=1).debug(
            "Redis cache SET successful | cache_key={} ttl={}",
            cache_key,
            ttl,
        )

    except Exception as e:
        logger.opt(exception=True, depth=1).warning(
            "Redis cache SET failed | error={} cache_key={} ttl={}",
            type(e).__name__,
            cache_key,
            ttl,
        )


async def get_cache(cache_key: str) -> Any | None:
    if not cache_key:
        return None

    try:
        cached_data = await redis_client.get(name=cache_key)

        if cached_data is not None:
            logger.opt(depth=1).debug(
                "Redis cache HIT | cache_key={}",
                cache_key,
            )
            return from_json(cached_data)

        logger.opt(depth=1).debug(
            "Redis cache MISS | cache_key={}",
            cache_key,
        )

    except Exception as e:
        logger.opt(exception=True, depth=1).warning(
            "Redis cache GET failed | error={} cache_key={}",
            type(e).__name__,
            cache_key,
        )

    return None


async def delete_cache(*cache_keys: str) -> None:
    if not cache_keys:
        return

    try:
        deleted_count = await redis_client.unlink(*cache_keys)

        logger.opt(depth=1).debug(
            "Redis cache UNLINK successful | requested_keys={} deleted_keys={}",
            len(cache_keys),
            deleted_count,
        )

    except Exception as e:
        logger.opt(exception=True, depth=1).warning(
            "Redis cache UNLINK failed | error={} cache_keys={}",
            type(e).__name__,
            cache_keys,
        )


async def delete_cache_pattern(
    pattern: str,
    count: int = 25,
) -> None:
    try:
        keys = []
        total_deleted = 0

        async for key in redis_client.scan_iter(
            match=pattern,
            count=count,
        ):
            keys.append(key)

            if len(keys) >= count:
                total_deleted += await delete_cache(*keys)
                keys.clear()

        if keys:
            total_deleted += await delete_cache(*keys)

        logger.opt(depth=1).debug(
            "Redis cache pattern UNLINK successful | pattern={} deleted_keys={}",
            pattern,
            total_deleted,
        )

    except Exception as e:
        logger.opt(exception=True, depth=1).warning(
            "Redis cache pattern UNLINK failed | error={} pattern={}",
            type(e).__name__,
            pattern,
        )
