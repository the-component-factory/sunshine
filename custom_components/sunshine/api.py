"""Client for the Sunshine game stream host."""

from dataclasses import dataclass
from xml.etree.ElementTree import ParseError

import aiohttp
from defusedxml import ElementTree as ET

# Sunshine's default ports. The GameStream API is plain HTTP and needs no login.
# The Web UI API uses HTTPS with a self-signed certificate and Basic auth.
GAMESTREAM_PORT = 47989
WEB_UI_PORT = 47990

TIMEOUT = aiohttp.ClientTimeout(total=10)


class SunshineError(Exception):
    """Generic Sunshine error."""


class SunshineConnectionError(SunshineError):
    """Sunshine cannot be reached."""


class SunshineAuthError(SunshineError):
    """The Web UI username or password is wrong."""


@dataclass(frozen=True)
class ServerInfo:
    """State reported by the GameStream /serverinfo endpoint."""

    unique_id: str
    hostname: str
    version: str
    streaming: bool


class SunshineClient:
    """Talk to one Sunshine host."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        host: str,
        username: str,
        password: str,
    ) -> None:
        """Initialize the client."""
        self._session = session
        self.host = host
        self._auth = aiohttp.BasicAuth(username, password)

    @property
    def web_ui_url(self) -> str:
        """Return the base URL of the Web UI."""
        return f"https://{self.host}:{WEB_UI_PORT}"

    async def get_server_info(self) -> ServerInfo:
        """Return the current server state."""
        url = f"http://{self.host}:{GAMESTREAM_PORT}/serverinfo"
        try:
            async with self._session.get(url, timeout=TIMEOUT) as resp:
                resp.raise_for_status()
                text = await resp.text()
        except (aiohttp.ClientError, TimeoutError) as err:
            raise SunshineConnectionError(f"Cannot reach {url}: {err}") from err

        try:
            root = ET.fromstring(text)
        except ParseError as err:
            raise SunshineError(f"Invalid response from {url}") from err

        return ServerInfo(
            unique_id=root.findtext("uniqueid", ""),
            hostname=root.findtext("hostname", self.host),
            version=root.findtext("appversion", ""),
            streaming=root.findtext("state") == "SUNSHINE_SERVER_BUSY",
        )

    async def _web_request(self, method: str, path: str) -> None:
        url = f"{self.web_ui_url}{path}"
        try:
            # Without a username, Sunshine redirects to its welcome page.
            async with self._session.request(
                method, url, auth=self._auth, timeout=TIMEOUT, allow_redirects=False
            ) as resp:
                if resp.status in (301, 302, 307, 401):
                    raise SunshineAuthError("Invalid Web UI credentials")
                resp.raise_for_status()
        except aiohttp.ClientResponseError as err:
            raise SunshineError(f"{method} {url} failed: {err.status}") from err
        except (aiohttp.ClientError, TimeoutError) as err:
            raise SunshineConnectionError(f"Cannot reach {url}: {err}") from err

    async def check_auth(self) -> None:
        """Raise SunshineAuthError if the credentials are wrong."""
        await self._web_request("GET", "/api/clients/list")

    async def close_app(self) -> None:
        """Close the app that is streaming."""
        await self._web_request("POST", "/api/apps/close")

    async def restart(self) -> None:
        """Restart the Sunshine process."""
        try:
            await self._web_request("POST", "/api/restart")
        except SunshineConnectionError as err:
            # Sunshine restarts before it sends a response, so the connection drops.
            if not isinstance(err.__cause__, aiohttp.ServerDisconnectedError):
                raise
