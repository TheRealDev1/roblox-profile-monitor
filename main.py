"""Roblox Profile Monitor: detecta mudanças no seu perfil e avisa no Discord."""

import argparse
import copy
import json
import logging
import sys
import time
import uuid
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from config import Config, ConfigError, load_config
from discord_notifier import (DiscordError, DiscordNotifier, build_embed,
                              build_status_embed)
from roblox_api import Profile, RobloxAPIError, RobloxClient
from storage import StorageError, empty_state, load_state, save_state

log = logging.getLogger("monitor")

COUNT_FIELDS = ("friends", "followers", "following")
FIELDS = ("display_name",) + COUNT_FIELDS


def detect_changes(state: dict, profile: Profile, now: datetime) -> list[dict]:
    events = []
    for name in FIELDS:
        old, new = state.get(name), getattr(profile, name)
        if old is None or old == new:  # None = primeira leitura, sem alerta
            continue
        event = {"id": uuid.uuid4().hex, "type": name, "old": old, "new": new,
                 "timestamp": now.isoformat(timespec="seconds"), "sent": False}
        if name in COUNT_FIELDS:
            event["difference"] = new - old
        events.append(event)
    return events


def resolve_user_id(config: Config, state: dict, client: RobloxClient) -> int:
    if config.user_id:
        return config.user_id
    wanted = (config.username or "").lower()
    stored = state.get("user_id")
    if stored and (not wanted or wanted == (state.get("configured_username") or "").lower()):
        return stored
    if not config.username:
        raise ConfigError("Defina ROBLOX_USER_ID ou ROBLOX_USERNAME.")
    return client.resolve_username(config.username)


def flush_pending(state: dict, config: Config, notifier) -> None:
    """Envia, em ordem, o que ainda não foi entregue, gravando após cada envio."""
    if state.get("status_pending"):
        notifier.send(build_status_embed(state, datetime.now(timezone.utc), config.tz))
        state["status_pending"] = False
        save_state(config.data_file, state)
        log.info("Status atual enviado")

    for event in state["history"]:
        if event.get("sent"):
            continue
        user_id = event.get("user_id", state["user_id"])
        notifier.send(build_embed(event, user_id, config.tz,
                                  event.get("avatar_url", state.get("avatar_url", ""))))
        event["sent"] = True
        save_state(config.data_file, state)
        log.info("Notificação enviada: %s", event["type"])


def heartbeat_due(state: dict, now: datetime, hours: float) -> bool:
    last = state.get("last_check")
    return not last or now - datetime.fromisoformat(last) >= timedelta(hours=hours)


def run_check(config: Config, client, notifier, now: datetime | None = None) -> list[dict]:
    """Uma verificação completa. Retorna as alterações detectadas agora."""
    now = now or datetime.now(timezone.utc)
    state = load_state(config.data_file)

    delivery_error = None
    try:
        flush_pending(state, config, notifier)  # sobras de execuções anteriores
    except DiscordError as exc:
        delivery_error = exc

    user_id = resolve_user_id(config, state, client)
    profile = client.get_profile(user_id)  # se falhar, nada é alterado

    if state["user_id"] not in (None, user_id):
        log.warning("User ID mudou: registrando novos valores iniciais.")
        state.update({name: None for name in FIELDS})
    first_run = any(state[name] is None for name in FIELDS)
    status_due = heartbeat_due(state, now, config.heartbeat_hours)

    events = detect_changes(state, profile, now)
    for event in events:
        event["user_id"] = user_id
        event["avatar_url"] = profile.avatar_url
    state["history"].extend(events)

    identity_changed = (state["username"] != profile.username
                        or state["configured_username"] != config.username)
    state.update(user_id=user_id, username=profile.username,
                 configured_username=config.username,
                 avatar_url=profile.avatar_url,
                 **{name: getattr(profile, name) for name in FIELDS})
    if status_due:
        state["status_pending"] = True

    # Sem novidades, grava só o "sinal de vida", para não gerar um commit a cada 5 min.
    if events or first_run or identity_changed or heartbeat_due(state, now, config.heartbeat_hours):
        state["last_check"] = now.isoformat(timespec="seconds")
        save_state(config.data_file, state)

    log.info("%s | amigos=%d seguidores=%d seguindo=%d | %s",
             profile.username, profile.friends, profile.followers, profile.following,
             "valores iniciais registrados" if first_run else f"{len(events)} alteração(ões)")

    if delivery_error:
        raise delivery_error
    flush_pending(state, config, notifier)
    return events


def parse_simulation(items: list[str], base: Profile) -> Profile:
    changes = {}
    for item in items:
        key, separator, value = item.partition("=")
        if not separator or key not in FIELDS or not value:
            raise ConfigError(f"Simulação inválida: {item!r}. Ex.: followers=+1 display_name=Novo")
        if key == "display_name":
            changes[key] = value
            continue
        try:
            number = int(value)
        except ValueError:
            raise ConfigError(f"Valor numérico inválido: {item!r}") from None
        if value[0] in "+-":
            number += getattr(base, key)
        changes[key] = max(number, 0)
    return replace(base, **changes)


def dry_run(config: Config, simulate: list[str] | None, client) -> list[dict]:
    """Mostra o que seria enviado. Não grava nada e não fala com o Discord."""
    state = copy.deepcopy(load_state(config.data_file))
    if simulate:
        if any(state[name] is None for name in FIELDS):
            state = empty_state()
            state.update(user_id=config.user_id or 1, username="exemplo",
                         display_name="Nathan123", friends=120, followers=150, following=80)
        base = Profile(state["user_id"], state["username"],
                       *(state[name] for name in FIELDS),
                       avatar_url=state.get("avatar_url", ""))
        profile = parse_simulation(simulate, base)
    else:
        profile = client.get_profile(resolve_user_id(config, state, client))

    events = detect_changes(state, profile, datetime.now(timezone.utc))
    print(f"[DRY RUN] {len(events)} alteração(ões). Nada foi gravado ou enviado.")
    print(json.dumps(build_status_embed({
        "user_id": profile.user_id,
        "username": profile.username,
        "display_name": profile.display_name,
        "friends": profile.friends,
        "followers": profile.followers,
        "following": profile.following,
        "avatar_url": profile.avatar_url,
    }, datetime.now(timezone.utc), config.tz), ensure_ascii=False, indent=2))
    for event in events:
        embed = build_embed(event, profile.user_id, config.tz, profile.avatar_url)
        print(json.dumps(embed, ensure_ascii=False, indent=2))
    return events


def parse_args(argv):
    parser = argparse.ArgumentParser(description="Roblox Profile Monitor")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="não grava e não envia")
    mode.add_argument("--check-connection", action="store_true", help="testa as APIs do Roblox")
    mode.add_argument("--test-discord", action="store_true", help="envia uma mensagem de teste")
    mode.add_argument("--loop", action="store_true", help="repete localmente a cada intervalo")
    parser.add_argument("--simulate", nargs="+", metavar="CAMPO=VALOR",
                        help="com --dry-run; ex.: followers=+1 friends=-1 display_name=Novo")
    args = parser.parse_args(argv)
    if args.simulate and not args.dry_run:
        parser.error("--simulate só pode ser usado junto com --dry-run")
    return args


def main(argv=None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        config = load_config()
        client = RobloxClient()
        if args.dry_run:
            dry_run(config, args.simulate, client)
        elif args.check_connection:
            state = load_state(config.data_file)
            profile = client.get_profile(resolve_user_id(config, state, client))
            print(f"Conexão OK. User ID {profile.user_id} | {profile.username} | "
                  f"Display Name: {profile.display_name} | amigos {profile.friends} | "
                  f"seguidores {profile.followers} | seguindo {profile.following}")
        elif args.test_discord:
            DiscordNotifier(config.require_webhook()).send({
                "author": {"name": "[ROBLOX PROFILE MONITOR]"},
                "title": "TESTE DE CONEXÃO",
                "description": "O Webhook está funcionando.",
                "color": 0x3498DB,
            })
            print("Mensagem de teste enviada. Confira o canal do Discord.")
        else:
            notifier = DiscordNotifier(config.require_webhook())
            while True:
                try:
                    run_check(config, client, notifier)
                except (RobloxAPIError, DiscordError) as exc:
                    if not args.loop:
                        raise
                    log.error("%s", exc)
                if not args.loop:
                    break
                time.sleep(config.interval_minutes * 60)
    except KeyboardInterrupt:
        return 0
    except (ConfigError, StorageError, RobloxAPIError, DiscordError) as exc:
        log.error("%s", exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
