import ipaddress
from functools import lru_cache

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from app.config import settings

_Network = ipaddress.IPv4Network | ipaddress.IPv6Network
_Address = ipaddress.IPv4Address | ipaddress.IPv6Address


@lru_cache(maxsize=8)
def _parse_trusted_networks(raw: str) -> tuple[_Network, ...]:
    networks: list[_Network] = []
    for entry in raw.split(","):
        cleaned = entry.strip()
        if cleaned:
            networks.append(ipaddress.ip_network(cleaned, strict=False))
    return tuple(networks)


def _parse_ip(raw: str) -> _Address | None:
    try:
        return ipaddress.ip_address(raw.strip())
    except ValueError:
        return None


def _is_trusted(ip: _Address, networks: tuple[_Network, ...]) -> bool:
    return any(ip in net for net in networks)


def _resolve_client_ip(
    headers: Headers, peer_ip: str, networks: tuple[_Network, ...]
) -> str:
    forwarded_for = headers.get("x-forwarded-for")
    if forwarded_for:
        valid_ips: list[_Address] = []
        for token in forwarded_for.split(","):
            parsed = _parse_ip(token)
            if parsed is not None:
                valid_ips.append(parsed)
        for ip in reversed(valid_ips):
            if not _is_trusted(ip, networks):
                return str(ip)
        if valid_ips:
            return str(valid_ips[0])

    real_ip = headers.get("x-real-ip")
    if real_ip:
        parsed_real = _parse_ip(real_ip)
        if parsed_real is not None:
            return str(parsed_real)

    return peer_ip


class ProxyHeadersMiddleware:
    """Trust X-Forwarded-Proto and X-Forwarded-* from trusted proxies."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        scope_type = scope.get("type")
        if scope_type not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        client = scope.get("client")
        peer_host = client[0] if client else None
        peer_addr = _parse_ip(peer_host) if peer_host else None
        networks = _parse_trusted_networks(settings.trusted_proxies)

        if peer_host and peer_addr is not None and _is_trusted(peer_addr, networks):
            headers = Headers(scope=scope)
            raw_proto = headers.get("x-forwarded-proto", "")
            proto = raw_proto.split(",")[0].strip().lower()
            if proto in ("http", "https"):
                if scope_type == "websocket":
                    scope["scheme"] = "wss" if proto == "https" else "ws"
                else:
                    scope["scheme"] = proto

            resolved_ip = _resolve_client_ip(headers, peer_host, networks)
            port = client[1] if client else 0
            scope["client"] = (resolved_ip, port)

        await self.app(scope, receive, send)
