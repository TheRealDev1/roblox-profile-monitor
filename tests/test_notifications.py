import pytest
import requests
from datetime import datetime

from conftest import Response, Session
from config import ConfigError, load_config
from discord_notifier import (BLUE, GREEN, RED, DiscordError, DiscordNotifier,
                              build_embed, build_status_embed)

URL = "https://discord.com/api/webhooks/1/SEGREDO"


def event(kind, old, new):
    return {"type": kind, "old": old, "new": new, "timestamp": "2026-12-26T17:35:00+00:00"}


@pytest.mark.parametrize("data,color", [
    (event("followers", 150, 151), GREEN),
    (event("friends", 120, 119), RED),
    (event("display_name", "a", "b"), BLUE),
])
def test_cores_link_e_horario(config, data, color):
    embed = build_embed(data, 42, config.tz)
    assert embed["color"] == color
    assert "https://www.roblox.com/users/42/profile" in embed["description"]
    assert "26/12/2026" in embed["description"] and "14:35" in embed["description"]


def test_embed_inclui_avatar(config):
    embed = build_embed(event("followers", 150, 151), 42, config.tz,
                        "https://example.com/avatar.png")
    assert embed["thumbnail"] == {"url": "https://example.com/avatar.png"}


def test_status_completo(config):
    embed = build_status_embed({
        "user_id": 42,
        "username": "user",
        "display_name": "Nathan123",
        "friends": 120,
        "followers": 150,
        "following": 80,
        "avatar_url": "https://example.com/avatar.png",
    }, datetime.fromisoformat("2026-12-26T17:35:00+00:00"), config.tz)
    assert "Nathan123" in embed["description"]
    assert "user" in embed["description"]
    assert "Amizades:** 120" in embed["description"]
    assert "Seguidores:** 150" in embed["description"]
    assert "Seguindo:** 80" in embed["description"]
    assert embed["thumbnail"]["url"] == "https://example.com/avatar.png"


def test_envio_com_rate_limit():
    session = Session(Response(429, {"retry_after": 1.5}), Response(200, {}))
    waits = []
    DiscordNotifier(URL, session=session, sleep=waits.append).send({})
    assert waits == [1.5]


def test_webhook_nao_vaza_em_erros(caplog):
    error = requests.ConnectionError(f"falhou em {URL}")
    session = Session(error, error)
    with pytest.raises(DiscordError) as info:
        DiscordNotifier(URL, session=session, attempts=2, sleep=lambda _: None).send({})
    assert "SEGREDO" not in str(info.value) + caplog.text


def test_webhook_invalido_nao_aparece_no_erro(monkeypatch, config):
    assert "SEGREDO" not in repr(config)
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", "https://exemplo.invalid/SEGREDO")
    with pytest.raises(ConfigError) as info:
        load_config(env_file=None)
    assert "SEGREDO" not in str(info.value)
