"""pytest configuration for MCP tests"""

import asyncio

import pytest


@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


# Configure pytest-asyncio to use session-scoped event loop
pytest_plugins = ("pytest_asyncio",)

def pytest_configure(config):
    config.option.asyncio_mode = "auto"
