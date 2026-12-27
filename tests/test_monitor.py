import os
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
import requests

from conftest import Response, Session
from discord_notifier import DiscordError
from main import dry_run, resolve_user_id, run_check
from roblox_api import RobloxAPIError, RobloxClient
from storage import empty_state, load_state

NOW = datetime(2026, 12, 26, 17, 35, tzinfo=timezone.utc)


def test_primeira_execucao_envia_status(config, roblox, notifier):
    assert run_check(config, roblox, notifier, NOW) == []
    assert len(notifier.sent) == 1
    assert notifier.sent[0]["title"] == "STATUS ATUAL DO PERFIL"
    state = load_state(config.data_file)
    assert (state["friends"], state["followers"], state["following"]) == (120, 150, 80)


def test_aumento_de_seguidores_sem_duplicar(config, roblox, notifier):
    run_check(config, roblox, notifier, NOW)
    roblox.profile = replace(roblox.profile, followers=151)
    [event] = run_check(config, roblox, notifier, NOW)
    run_check(config, roblox, notifier, NOW)
    assert event["difference"] == 1
    assert len(notifier.sent) == 2
    change_embed = next(embed for embed in notifier.sent if embed["title"] != "STATUS ATUAL DO PERFIL")
    assert change_embed["thumbnail"]["url"] == "https://example.com/avatar.png"
    assert len(load_state(config.data_file)["history"]) == 1


def test_api_busca_avatar():
    session = Session(
        Response(body={"name": "u", "displayName": "U"}),
        Response(body={"count": 120}),
        Response(body={"count": 150}),
        Response(body={"count": 80}),
        Response(body={"data": [{"imageUrl": "https://example.com/avatar.png", "state": "Completed"}]}),
    )
    profile = RobloxClient(session=session).get_profile(42)
    assert profile.avatar_url == "https://example.com/avatar.png"


def test_api_sem_url_de_avatar_usa_fallback():
    session = Session(
        Response(body={"name": "u", "displayName": "U"}),
        Response(body={"count": 120}),
        Response(body={"count": 150}),
        Response(body={"count": 80}),
        Response(body={"data": [{"state": "Pending"}]}),
    )
    profile = RobloxClient(session=session).get_profile(42)
    assert "headshot-thumbnail/image" in profile.avatar_url
    assert "userId=42" in profile.avatar_url


def test_diminuicao_de_amigos(config, roblox, notifier):
    run_check(config, roblox, notifier, NOW)
    roblox.profile = replace(roblox.profile, friends=119)
    [event] = run_check(config, roblox, notifier, NOW)
    assert (event["type"], event["old"], event["new"], event["difference"]) == ("friends", 120, 119, -1)


def test_alteracao_de_display_name_e_historico_acumulado(config, roblox, notifier):
    run_check(config, roblox, notifier, NOW)
    roblox.profile = replace(roblox.profile, display_name="NathanOfficial")
    run_check(config, roblox, notifier, NOW)
    roblox.profile = replace(roblox.profile, following=81)
    run_check(config, roblox, notifier, NOW)
    history = load_state(config.data_file)["history"]
    assert [e["type"] for e in history] == ["display_name", "following"]


def test_username_nao_gera_alerta(config, roblox, notifier):
    run_check(config, roblox, notifier, NOW)
    roblox.profile = replace(roblox.profile, username="outro")
    assert run_check(config, roblox, notifier, NOW) == []
    assert load_state(config.data_file)["username"] == "outro"


def test_falha_no_discord_reenvia_depois(config, roblox, notifier):
    run_check(config, roblox, notifier, NOW)
    roblox.profile = replace(roblox.profile, followers=151)
    notifier.error = DiscordError("fora do ar")
    with pytest.raises(DiscordError):
        run_check(config, roblox, notifier, NOW)
    notifier.error = None
    run_check(config, roblox, notifier, NOW)
    run_check(config, roblox, notifier, NOW)
    assert len(notifier.sent) == 2


def test_falha_no_roblox_preserva_estado(config, roblox, notifier):
    run_check(config, roblox, notifier, NOW)
    before = config.data_file.read_bytes()
    roblox.error = RobloxAPIError("HTTP 503")
    with pytest.raises(RobloxAPIError):
        run_check(config, roblox, notifier, NOW)
    assert config.data_file.read_bytes() == before


def test_sem_mudancas_so_grava_apos_o_intervalo(config, roblox, notifier):
    run_check(config, roblox, notifier, NOW)
    before = config.data_file.read_bytes()
    run_check(config, roblox, notifier, NOW + timedelta(minutes=5))
    assert config.data_file.read_bytes() == before
    run_check(config, roblox, notifier, NOW + timedelta(hours=25))
    assert config.data_file.read_bytes() != before
    assert len(notifier.sent) == 2
    status = notifier.sent[-1]
    assert status["title"] == "STATUS ATUAL DO PERFIL"
    assert "Nathan123" in status["description"]
    assert "user" in status["description"]
    assert "Amizades:** 120" in status["description"]
    assert "Seguidores:** 150" in status["description"]
    assert "Seguindo:** 80" in status["description"]
    assert status["thumbnail"]["url"] == "https://example.com/avatar.png"


def test_dry_run_nao_grava(config, roblox, notifier, capsys):
    run_check(config, roblox, notifier, NOW)
    before = config.data_file.read_bytes()
    events = dry_run(config, ["followers=+1", "friends=-1", "display_name=Novo"], client=None)
    assert len(events) == 3
    assert config.data_file.read_bytes() == before
    assert "DRY RUN" in capsys.readouterr().out


def test_contagem_ausente_nao_vira_zero():
    session = Session(Response(body={"name": "u", "displayName": "U"}), Response(body={}))
    with pytest.raises(RobloxAPIError):
        RobloxClient(session=session).get_profile(1)


def test_recupera_de_falha_temporaria():
    session = Session(requests.ConnectionError(), Response(429), Response(body={"data": [{"id": 7}]}))
    waits = []
    assert RobloxClient(session=session, sleep=waits.append).resolve_username("x") == 7
    assert len(waits) == 2


def test_username_so_e_consultado_uma_vez(config):
    cfg = replace(config, user_id=None, username="Fulano")
    state = {**empty_state(), "user_id": 9, "configured_username": "fulano"}
    assert resolve_user_id(cfg, state, client=None) == 9


@pytest.mark.skipif(os.environ.get("RUN_LIVE") != "1", reason="defina RUN_LIVE=1 para usar a API real")
def test_conexao_real_com_roblox():
    profile = RobloxClient().get_profile(1)
    assert profile.username and profile.followers >= 0
