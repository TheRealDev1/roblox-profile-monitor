"""Cliente das APIs públicas do Roblox. Não usa login, senha nem cookies."""

import logging
import time
from dataclasses import dataclass

import requests

log = logging.getLogger(__name__)

USERS_API = "https://users.roblox.com/v1"
FRIENDS_API = "https://friends.roblox.com/v1"
THUMBNAILS_API = "https://thumbnails.roblox.com/v1"


class RobloxAPIError(Exception):
    pass


@dataclass(frozen=True)
class Profile:
    user_id: int
    username: str
    display_name: str
    friends: int
    followers: int
    following: int
    avatar_url: str = ""


class RobloxClient:
    def __init__(self, session=None, timeout=15, attempts=4, sleep=time.sleep):
        self.session = session or requests.Session()
        self.timeout = timeout
        self.attempts = attempts
        self.sleep = sleep

    def _request(self, method: str, url: str, **kwargs) -> dict:
        for attempt in range(1, self.attempts + 1):
            wait = 2 ** attempt
            try:
                response = self.session.request(method, url, timeout=self.timeout, **kwargs)
            except requests.RequestException as exc:
                problem = f"falha de rede ({type(exc).__name__})"
            else:
                status = response.status_code
                if status == 200:
                    try:
                        return response.json()
                    except ValueError:
                        problem = "resposta que não é JSON"
                elif status == 429 or status >= 500:
                    problem = f"HTTP {status}"
                    retry_after = response.headers.get("Retry-After", "")
                    if retry_after.isdigit():
                        if int(retry_after) > 60:  # deixa para a próxima execução
                            raise RobloxAPIError(f"Limite da API atingido em {url}")
                        wait = max(wait, int(retry_after))
                else:
                    raise RobloxAPIError(f"HTTP {status} em {url}")
            if attempt < self.attempts:
                log.warning("%s em %s; nova tentativa em %ss", problem, url, wait)
                self.sleep(wait)
        raise RobloxAPIError(f"{problem} em {url} após {self.attempts} tentativas")

    def resolve_username(self, username: str) -> int:
        data = self._request("POST", f"{USERS_API}/usernames/users",
                             json={"usernames": [username], "excludeBannedUsers": False})
        try:
            return int(data["data"][0]["id"])
        except (KeyError, IndexError, TypeError, ValueError):
            raise RobloxAPIError(f"Username não encontrado: {username}") from None

    def _count(self, user_id: int, kind: str) -> int:
        url = f"{FRIENDS_API}/users/{user_id}/{kind}/count"
        value = self._request("GET", url).get("count")
        # Um valor ausente nunca pode virar zero: geraria alerta falso.
        if type(value) is not int or value < 0:
            raise RobloxAPIError(f"Contagem inválida em {url}")
        return value

    def _avatar_url(self, user_id: int) -> str:
        data = self._request(
            "GET",
            f"{THUMBNAILS_API}/users/avatar-headshot",
            params={"userIds": str(user_id), "size": "150x150", "format": "Png", "isCircular": "false"},
        ).get("data")
        if not isinstance(data, list) or not data:
            raise RobloxAPIError("Avatar não encontrado na resposta")
        item = data[0] if isinstance(data[0], dict) else {}
        url = item.get("imageUrl")
        if item.get("state") == "Completed" and isinstance(url, str) and url:
            return url
        raise RobloxAPIError("Avatar sem URL na resposta")

    def get_profile(self, user_id: int) -> Profile:
        user = self._request("GET", f"{USERS_API}/users/{user_id}")
        name, display = user.get("name"), user.get("displayName")
        if not name or not display:
            raise RobloxAPIError("Perfil sem username ou Display Name na resposta")
        friends = self._count(user_id, "friends")
        followers = self._count(user_id, "followers")
        following = self._count(user_id, "followings")
        try:
            avatar_url = self._avatar_url(user_id)
        except RobloxAPIError as exc:
            log.warning("%s; usando imagem direta do perfil", exc)
            avatar_url = (
                f"https://www.roblox.com/headshot-thumbnail/image"
                f"?userId={user_id}&width=150&height=150&format=png"
            )
        return Profile(user_id, name, display,
                       friends=friends,
                       followers=followers,
                       following=following,
                       avatar_url=avatar_url)
