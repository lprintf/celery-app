# uv add aioredis
# pip install redis
from __future__ import annotations

import functools
import hashlib
import pickle
from typing import Awaitable, Callable, Optional, ParamSpec, TypeVar

from redis.asyncio import Redis  # redis>=5 自带 asyncio 版

P = ParamSpec("P")
R = TypeVar("R")


class RedisCacheManager:
    """
    Redis缓存管理器，用于初始化和管理Redis客户端
    """

    def __init__(
        self, client: Redis = None, host="localhost", port=6379, db=0, **kwargs
    ):
        """
        初始化Redis缓存管理器

        Args:
            client: Redis客户端实例
            host: Redis主机地址
            port: Redis端口
            db: Redis数据库编号
            **kwargs: 传递给Redis客户端的其他参数
        """
        if client:  # 如果提供了自定义的Redis客户端，则使用它
            self.client = client
        else:
            self.client = Redis(host=host, port=port, db=db, **kwargs)

    def cache(
        self,
        ttl: Optional[int] = 3,
        namespace: str = "pycache",
        key_func: Optional[Callable[[str, tuple, dict], str]] = None,
    ) -> Callable[[Callable[P, Awaitable[R]]], Callable[P, Awaitable[R]]]:
        """
        异步函数 Redis 缓存装饰器（await 结果）。
        """
        return redis_cache_async(self.client, ttl, namespace, key_func)

    async def clean_cache(self, namespace: str = "pycache") -> None:
        """批量删除命名空间下的所有键，优化性能"""
        # 收集所有匹配的键
        keys = []
        async for key in self.client.scan_iter(f"{namespace}:*"):
            keys.append(key)
        # 检查是否需要包含命名空间本身的键
        if await self.client.exists(namespace):
            keys.append(namespace)
        # 批量删除（一次请求删除所有键）
        if keys:
            return await self.client.delete(*keys)
        return 0

    # 查看全部缓存
    def view_cache(self, namespace: str = "pycache") -> None:
        """
        查看全部缓存。
        """
        return self.client.scan_iter(match=f"{namespace}:*")

    # 查看全部缓存细节
    async def view_cache_details(self, namespace: str = "pycache") -> None:
        """
        查看全部缓存细节。
        """
        async for key in self.view_cache(namespace):
            print(f"{key}: {await self.client.get(key)}")


def _default_key(func_qualname: str, args: tuple, kwargs: dict) -> str:
    blob = pickle.dumps((args, sorted(kwargs.items())))
    return hashlib.sha1(blob).hexdigest()


def redis_cache_async(
    client: Redis,
    ttl: Optional[int] = None,
    namespace: str = "pycache",
    key_func: Optional[Callable[[str, tuple, dict], str]] = None,
) -> Callable[[Callable[P, Awaitable[R]]], Callable[P, Awaitable[R]]]:
    """
    异步函数 Redis 缓存装饰器（await 结果）。
    """

    def deco(func: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
        qname = f"{func.__module__}.{func.__qualname__}"
        make_key = key_func or _default_key

        @functools.wraps(func)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            cache_key = f"{namespace}:{qname}:{make_key(qname, args, kwargs)}"
            data = await client.get(cache_key)
            if data is not None:
                return pickle.loads(data)

            result: R = await func(*args, **kwargs)
            payload = pickle.dumps(result)
            if ttl is None:
                await client.set(cache_key, payload)
            else:
                await client.setex(cache_key, ttl, payload)
            return result

        async def invalidate(*args: P.args, **kwargs: P.kwargs) -> int:
            ck = f"{namespace}:{qname}:{make_key(qname, args, kwargs)}"
            return await client.delete(ck)

        wrapper.invalidate = invalidate  # type: ignore[attr-defined]
        return wrapper

    return deco


if __name__ == "__main__":
    import asyncio

    # 使用方式1: 通过管理器初始化
    cache_manager = RedisCacheManager(host="127.0.0.1", port=6379, db=0)

    @cache_manager.cache(ttl=120)
    async def fetch_costly_v2(user_id: int) -> dict:
        await asyncio.sleep(0.5)
        return {"id": user_id, "score": 99}

    # 使用方式2: 原有方式，手动传入client
    r = Redis.from_url("redis://localhost:6379/0")

    @redis_cache_async(client=r, ttl=120)
    async def fetch_costly(user_id: int) -> dict:
        await asyncio.sleep(0.5)
        return {"id": user_id, "score": 99}

    loop = asyncio.get_event_loop()
    data = loop.run_until_complete(fetch_costly(42))
    print(data)
    loop.run_until_complete(fetch_costly.invalidate(42))
    data = loop.run_until_complete(fetch_costly_v2(42))
    print(data)
    loop.run_until_complete(fetch_costly_v2.invalidate(42))
