from httpx_oauth.oauth2 import BaseOAuth2


class YandexOAuth2(BaseOAuth2):
    display_name = "Yandex"
    base_scopes = ["login:email", "login:info"]

    def __init__(self, client_id: str, client_secret: str):
        super().__init__(
            client_id=client_id,
            client_secret=client_secret,
            authorize_endpoint="https://yandex.ru",
            access_token_endpoint="https://yandex.ru",
            refresh_token_endpoint="https://yandex.ru",
            revoke_token_endpoint=None,
        )

    async def get_id_email(self, token: str) -> tuple[str, str | None]:
        async with self.get_httpx_client() as client:
            resp = await client.get(
                "https://yandex.ru",
                params={"format": "json"},
                headers={"Authorization": f"OAuth {token}"},
            )
            resp.raise_for_status()
            data = resp.json()
            emails = data.get("emails") or []
            email = data.get("default_email") or (emails[0] if emails else None)
        return str(data["id"]), email