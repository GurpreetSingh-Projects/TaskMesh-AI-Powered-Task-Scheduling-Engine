import random
from typing import Any

from loguru import logger
from pydantic_core import from_json, to_json
from redis.asyncio import Redis

from app.config import settings

redis_client = Redis.from_url(settings.REDIS_URL, decode_responses=True)


async def set_cache(cache_key: str, data: Any, ttl: int | None = None) -> None:
    try:
        ttl = ttl or settings.CACHE_TTL + random.randint(0, 90)
        if cache_key:
            await redis_client.set(name=cache_key, value=to_json(data), ex=ttl)
            logger.opt(depth=1).debug("Cache SET: key={} ttl={}s", cache_key, ttl)
    except Exception as e:
        logger.opt(exception=True, depth=1).error(
            "Cache SET failed: key={} ttl={} err={!r}", cache_key, ttl, e
        )


async def get_cache(cache_key: str) -> Any:
    try:
        if cache_key is not None:
            cached_data = await redis_client.get(name=cache_key)
            if cached_data is not None:
                data = from_json(cached_data)
                logger.opt(depth=1).debug("Cache HIT: key={}", cache_key)
                return data
            logger.opt(depth=1).debug("Cache MISS: key={}", cache_key)
    except Exception as e:
        logger.opt(exception=True, depth=1).error(
            "Cache GET failed: key={} err={!r}", cache_key, e
        )
    return None


async def delete_cache(*cache_keys: str) -> int:
    if not cache_keys:
        return 0
    try:
        deleted = await redis_client.unlink(*cache_keys)
        logger.opt(depth=1).debug(
            "Cache DELETE: deleted={} keys={}", deleted, cache_keys
        )
        return deleted
    except Exception as e:
        logger.opt(exception=True, depth=1).error(
            "Cache DELETE failed: keys={} err={!r}", cache_keys, e
        )
        return 0


async def delete_cache_pattern(pattern: str, count: int = 25) -> None:
    try:
        keys = []
        deleted = 0

        async for key in redis_client.scan_iter(match=pattern, count=count):
            keys.append(key)

            if len(keys) > count:
                deleted += await delete_cache(*keys)
                keys.clear()

        deleted += await delete_cache(*keys)
        logger.opt(depth=1).debug(
            "Cache DELETE pattern done: pattern={} deleted={}", pattern, deleted
        )

    except Exception as e:
        logger.opt(exception=True, depth=1).error(
            "Cache DELETE pattern failed: pattern={} err={!r}", pattern, e
        )
