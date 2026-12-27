"""Configuração carregada de variáveis de ambiente e do arquivo .env."""

import os
from dataclasses import dataclass, field
from datetime import timedelta, timezone, tzinfo
from pathlib import Path
from zoneinfo import ZoneInfo

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_FILE = BASE_DIR / "data" / "profile_history.json"
WEBHOOK_PREFIXES = (
    "https://discord.com/api/webhooks/",
    "https://discordapp.com/api/webhooks/",
    "https://ptb.discord.com/api/webhooks/",
    "https://canary.discord.com/api/webhooks/",
)


class ConfigError(Exception):
    """Configuração ausente ou inválida."""


def load_env_file(path: Path) -> None:
    """Lê um .env simples. Variáveis já definidas no sistema têm prioridade."""
    if not path.is_file():
        return
    # utf-8-sig: o Bloco de Notas do Windows pode gravar BOM.
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip().strip('"').strip("'")
        if value:
            os.environ.setdefault(key.strip(), value)


def _timezone(name: str) -> tzinfo:
    try:
        return ZoneInfo(name)
    except Exception:
        if name == "America/Sao_Paulo":
            return timezone(timedelta(hours=-3))
        raise ConfigError(f"TIMEZONE inválido: {name}") from None


def _number(name: str, default: float, minimum: float) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        raise ConfigError(f"{name} deve ser um número.") from None
    if not value >= minimum:
        raise ConfigError(f"{name} deve ser no mínimo {minimum}.")
    return value


@dataclass(frozen=True)
class Config:
    user_id: int | None = None
    username: str | None = None
    webhook_url: str | None = field(default=None, repr=False)  # nunca aparece em logs
    data_file: Path = DEFAULT_DATA_FILE
    tz: tzinfo = timezone(timedelta(hours=-3))
    heartbeat_hours: float = 24
    interval_minutes: float = 5

    def require_webhook(self) -> str:
        if not self.webhook_url:
            raise ConfigError("Defina DISCORD_WEBHOOK_URL no .env ou nos Secrets do GitHub.")
        return self.webhook_url


def load_config(env_file: Path | None = BASE_DIR / ".env") -> Config:
    if env_file:
        load_env_file(env_file)
    env = lambda name: os.environ.get(name, "").strip()

    user_id = None
    if env("ROBLOX_USER_ID"):
        if not env("ROBLOX_USER_ID").isdigit() or int(env("ROBLOX_USER_ID")) <= 0:
            raise ConfigError("ROBLOX_USER_ID deve conter apenas números.")
        user_id = int(env("ROBLOX_USER_ID"))

    webhook = env("DISCORD_WEBHOOK_URL") or None
    if webhook and not webhook.startswith(WEBHOOK_PREFIXES):
        # A mensagem não repete o valor, para não vazar o segredo.
        raise ConfigError("DISCORD_WEBHOOK_URL não parece ser um Webhook do Discord.")

    return Config(
        user_id=user_id,
        username=env("ROBLOX_USERNAME") or None,
        webhook_url=webhook,
        data_file=Path(env("DATA_FILE")) if env("DATA_FILE") else DEFAULT_DATA_FILE,
        tz=_timezone(env("TIMEZONE") or "America/Sao_Paulo"),
        heartbeat_hours=_number("HEARTBEAT_HOURS", 24, 0),
        interval_minutes=_number("INTERVAL_MINUTES", 2, 1),
    )
