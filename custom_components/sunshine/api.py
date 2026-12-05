"""Client for the Sunshine game stream host."""

from dataclasses import dataclass
from xml.etree.ElementTree import ParseError

import aiohttp
from defusedxml import ElementTree

# Sunshine's default port. The GameStream API is plain HTTP on this port and
# needs no login. The Web UI API uses HTTPS on this port + 1, with a
# self-signed certificate and Basic auth.
DEFAULT_PORT = 47989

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
    # Old NVIDIA GameStream hosts and some forks answer /serverinfo too.
    is_sunshine: bool


class SunshineClient:
    """Talk to one Sunshine host."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        host: str,
        username: str,
        password: str,
        port: int = DEFAULT_PORT,
    ) -> None:
        """Initialize the client."""
        self._session = session
        self.host = host
        self.port = port
        self._auth = aiohttp.BasicAuth(username, password)

    @property
    def web_ui_url(self) -> str:
        """Return the base URL of the Web UI."""
        return f"https://{self.host}:{self.port + 1}"

    async def get_server_info(self) -> ServerInfo:
        """Return the current server state."""
        url = f"http://{self.host}:{self.port}/serverinfo"
        try:
            async with self._session.get(url, timeout=TIMEOUT) as resp:
                resp.raise_for_status()
                text = await resp.text()
        except (aiohttp.ClientError, TimeoutError) as err:
            msg = f"Cannot reach {url}: {err}"
            raise SunshineConnectionError(msg) from err

        try:
            root = ElementTree.fromstring(text)
        except ParseError as err:
            msg = f"Invalid response from {url}"
            raise SunshineError(msg) from err

        state = root.findtext("state", "")
        return ServerInfo(
            unique_id=root.findtext("uniqueid", ""),
            hostname=root.findtext("hostname", self.host),
            version=root.findtext("appversion", ""),
            streaming=state == "SUNSHINE_SERVER_BUSY",
            is_sunshine=state.startswith("SUNSHINE_SERVER_"),
        )

    async def _web_request(self, method: str, path: str) -> None:
        url = f"{self.web_ui_url}{path}"
        try:
            # Without a username, Sunshine redirects to its welcome page.
            async with self._session.request(
                method, url, auth=self._auth, timeout=TIMEOUT, allow_redirects=False
            ) as resp:
                if resp.status in (301, 302, 307, 401):
                    msg = "Invalid Web UI credentials"
                    raise SunshineAuthError(msg)
                resp.raise_for_status()
        except aiohttp.ClientResponseError as err:
            msg = f"{method} {url} failed: {err.status}"
            raise SunshineError(msg) from err
        except (aiohttp.ClientError, TimeoutError) as err:
            msg = f"Cannot reach {url}: {err}"
            raise SunshineConnectionError(msg) from err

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
