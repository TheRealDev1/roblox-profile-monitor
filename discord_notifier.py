"""Envio de notificações ao Discord por Webhook, usando embeds."""

import logging
import time
from datetime import datetime, tzinfo

import requests

log = logging.getLogger(__name__)

GREEN, RED, BLUE = 0x2ECC71, 0xE74C3C, 0x3498DB

COUNT_LABELS = {
    "friends": ("Amigos", "NOVA AMIZADE DETECTADA", "ALTERAÇÃO NAS AMIZADES"),
    "followers": ("Seguidores", "NOVO SEGUIDOR DETECTADO", "SEGUIDORES DIMINUÍRAM"),
    "following": ("Seguindo", "ELA ESTÁ SEGUINDO MAIS PERFIS", "ELA ESTÁ SEGUINDO MENOS PERFIS"),
}


class DiscordError(Exception):
    pass


def escape(text: str) -> str:
    for char in "\\*_~`|>[]()":
        text = text.replace(char, "\\" + char)
    return text


def build_embed(event: dict, user_id: int, tz: tzinfo, avatar_url: str = "") -> dict:
    when = datetime.fromisoformat(event["timestamp"]).astimezone(tz)
    old, new = event["old"], event["new"]
    if event["type"] == "display_name":
        title, color = "DISPLAY NAME ALTERADO", BLUE
        lines = [f"Nome anterior: {escape(old)}", f"Nome atual: {escape(new)}"]
    else:
        label, up, down = COUNT_LABELS[event["type"]]
        diff = new - old
        title, color = (up, GREEN) if diff > 0 else (down, RED)
        if diff > 1 and event["type"] == "followers":
            title = "NOVOS SEGUIDORES DETECTADOS"
        before, after = ("antes", "agora") if label == "Seguindo" else ("anteriores", "atuais")
        lines = [f"{label} {before}: {old}", f"{label} {after}: {new}", f"Alteração: {diff:+d}"]
    link = f"https://www.roblox.com/users/{user_id}/profile"
    lines += ["", f"Data: {when:%d/%m/%Y}", f"Horário: {when:%H:%M}", "",
              f"[Abrir o perfil no Roblox]({link})"]
    embed = {
        "author": {"name": "[ROBLOX PROFILE MONITOR]"},
        "title": title,
        "url": link,
        "color": color,
        "description": "\n".join(lines),
    }
    if avatar_url:
        embed["thumbnail"] = {"url": avatar_url}
    return embed


def build_status_embed(profile: dict, when: datetime, tz: tzinfo) -> dict:
    local_when = when.astimezone(tz)
    link = f"https://www.roblox.com/users/{profile['user_id']}/profile"
    embed = {
        "author": {"name": "[ROBLOX PROFILE MONITOR]"},
        "title": "STATUS ATUAL DO PERFIL",
        "url": link,
        "color": BLUE,
        "description": "\n".join([
            f"**Username:** {escape(str(profile['username']))}",
            f"**Display Name:** {escape(str(profile['display_name']))}",
            "",
            f"**Amizades:** {profile['friends']}",
            f"**Seguidores:** {profile['followers']}",
            f"**Seguindo:** {profile['following']}",
            "",
            f"Data: {local_when:%d/%m/%Y}",
            f"Horário: {local_when:%H:%M}",
            "",
            f"[Abrir meu perfil no Roblox]({link})",
        ]),
    }
    if profile.get("avatar_url"):
        embed["thumbnail"] = {"url": profile["avatar_url"]}
    return embed


class DiscordNotifier:
    def __init__(self, webhook_url: str, session=None, timeout=15, attempts=4, sleep=time.sleep):
        self._url = webhook_url
        self.session = session or requests.Session()
        self.timeout = timeout
        self.attempts = attempts
        self.sleep = sleep

    def send(self, embed: dict) -> None:
        payload = {"embeds": [embed], "allowed_mentions": {"parse": []}}
        problem = "erro desconhecido"
        for attempt in range(1, self.attempts + 1):
            wait = 2 ** attempt
            try:
                response = self.session.post(self._url, json=payload, params={"wait": "true"},
                                             timeout=self.timeout)
            except requests.RequestException as exc:
                # Só o tipo: a mensagem original contém o endereço do Webhook.
                problem = f"falha de rede ({type(exc).__name__})"
            else:
                status = response.status_code
                if status in (200, 204):
                    return
                problem = f"HTTP {status}"
                if status == 429:
                    try:
                        wait = float(response.json()["retry_after"])
                    except (ValueError, KeyError, TypeError):
                        pass
                    if wait > 60:
                        break
                elif status < 500:
                    break  # Webhook inválido ou mensagem recusada: repetir não adianta
            if attempt < self.attempts:
                log.warning("Discord: %s; nova tentativa em %ss", problem, wait)
                self.sleep(wait)
        raise DiscordError(f"Não foi possível enviar ao Discord: {problem}")
