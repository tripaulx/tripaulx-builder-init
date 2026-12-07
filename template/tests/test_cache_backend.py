import importlib.util


def test_redis_client_is_installed():
    # prod.py switches the cache to Django's RedisCache when REDIS_URL is set;
    # without the client every cache call (throttles, passkeys, the preview
    # gate) fails with ModuleNotFoundError.
    assert importlib.util.find_spec("redis") is not None
