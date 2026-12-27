import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import Config  # noqa: E402
from roblox_api import Profile  # noqa: E402


@pytest.fixture
def config(tmp_path):
    return Config(user_id=42, webhook_url="https://discord.com/api/webhooks/1/SEGREDO",
                  data_file=tmp_path / "state.json")


class FakeRoblox:
    def __init__(self):
        self.profile = Profile(42, "user", "Nathan123", friends=120, followers=150,
                               following=80, avatar_url="https://example.com/avatar.png")
        self.error = None

    def get_profile(self, user_id):
        if self.error:
            raise self.error
        return self.profile


class FakeNotifier:
    def __init__(self):
        self.sent = []
        self.error = None

    def send(self, embed):
        if self.error:
            raise self.error
        self.sent.append(embed)


@pytest.fixture
def roblox():
    return FakeRoblox()


@pytest.fixture
def notifier():
    return FakeNotifier()


class Response:
    def __init__(self, status=200, body=None, headers=None):
        self.status_code = status
        self.body = body
        self.headers = headers or {}

    def json(self):
        if self.body is None:
            raise ValueError
        return self.body


class Session:
    """Devolve respostas (ou levanta exceções) na ordem informada."""

    def __init__(self, *results):
        self.results = list(results)

    def _next(self, *args, **kwargs):
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    request = post = _next
