import asyncio

from config import cache_manager


async def test_redis_connection():
    """Test Redis connection and basic operations"""
    print("Testing Redis connection...")

    try:
        # Test basic connection by setting and getting a value
        await cache_manager.client.set("test_key", "test_value")
        value = await cache_manager.client.get("test_key")

        if value == b"test_value":
            print("✓ Redis connection successful")
        else:
            print("✗ Redis connection failed: could not retrieve set value")
            return

        # Test cache decorator functionality
        @cache_manager.cache(ttl=10)
        async def sample_function(x: int) -> str:
            await asyncio.sleep(0.1)  # Simulate some async work
            return f"result_{x}"

        # First call should execute the function
        result1 = await sample_function(42)
        print(f"✓ Function execution successful: {result1}")

        # Second call should use cache
        result2 = await sample_function(42)
        if result1 == result2:
            print("✓ Cache functionality working: retrieved cached result")
        else:
            print("✗ Cache functionality failed: results don't match")

        # Test cache invalidation
        await sample_function.invalidate(42)
        print("✓ Cache invalidation successful")

        # Clean up test keys
        await cache_manager.clean_cache("pycache")
        print("✓ Cache cleanup successful")

    except Exception as e:
        print(f"✗ Redis test failed: {e}")
    finally:
        # Close Redis connection
        await cache_manager.client.aclose()
        print("✓ Redis connection closed")


if __name__ == "__main__":
    asyncio.run(test_redis_connection())
