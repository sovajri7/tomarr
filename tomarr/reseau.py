"""Les connexions vers l'extérieur : jamais vers une machine de la maison que l'admin n'a pas donnée, jamais sans fin, jamais plus lourdes que la mémoire."""
import asyncio
import contextlib
import ipaddress
import socket
import ssl
import time

import httpcore
import httpx

from . import base, carnet

NAT64 = ipaddress.ip_network("64:ff9b::/96")
MAXI, DUREE = 32 << 20, 150  # une réponse lue d'un seul bloc : octets, secondes
_essayees = {}  # (machine, port) -> quand : l'adresse que l'admin est en train d'essayer, avant de la garder


# ---------- dedans, dehors ----------
def dehors(ip):
    """Cette adresse est-elle sur internet, et non dans la maison ?"""
    a = ipaddress.ip_address(ip.split("%")[0])
    if a.version == 6 and (a.ipv4_mapped or a in NAT64):  # une adresse de la maison sait aussi s'écrire ainsi
        a = a.ipv4_mapped or ipaddress.IPv4Address(int(a) & 0xFFFFFFFF)
    return a.is_global and not (a.is_multicast or a.is_reserved or a.is_unspecified or getattr(a, "is_site_local", False))


def _place(url):
    u = httpx.URL(url)
    return u.raw_host.decode("ascii").lower(), u.port or (443 if u.scheme == "https" else 80)


def essayer(url):
    """L'admin essaie cette adresse : elle peut être dans la maison, comme celles qu'il a déjà gardées."""
    with contextlib.suppress(httpx.InvalidURL, UnicodeError, TypeError):
        _essayees[_place(url)] = time.time()


def donnee(hote, port):
    """L'admin a-t-il donné cette machine, et ce port ?"""
    c = (hote.lower(), port)
    if time.time() - _essayees.get(c, 0) < 900:
        return True
    for u in (*(s.get("url") for s in base.lire("indexeurs") or ()), (base.lire("flaresolverr") or {}).get("url")):
        with contextlib.suppress(httpx.InvalidURL, UnicodeError, TypeError):
            if u and _place(u) == c:
                return True
    return False


async def sur_internet(url):
    """Toutes les adresses de ce nom sont-elles sur internet ? C'est la question que l'on pose avant de suivre un lien ; `_Garde` la repose au moment de se connecter."""
    hote, port = _place(url)
    try:
        l = await asyncio.get_running_loop().getaddrinfo(hote, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as e:  # le nom ne se résout pas : internet est coupé ou le site a disparu, ce n'est pas une adresse défendue
        raise httpx.ConnectError(f"{hote} est introuvable pour l'instant") from e
    return bool(l) and all(dehors(x[4][0]) for x in l)


def _joignables(l, hote):
    r = list(dict.fromkeys(x[4][0] for x in l))
    if not r or not all(map(dehors, r)):
        raise httpcore.ConnectError(f"{hote} mène à une machine de la maison")
    return r[:4]


class _Garde(httpcore.AsyncNetworkBackend):
    """Ouvre les connexions. Le nom est résolu ici, une seule fois, et c'est cette adresse que l'on joint : un site ne peut pas être sur internet quand on vérifie, puis dans la maison quand on s'y connecte."""
    def __init__(self, vrai, maison):
        self.vrai, self.maison = vrai, maison

    async def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        if self.maison and donnee(host, port):
            return await self.vrai.connect_tcp(host, port, timeout, local_address, socket_options)
        fin = time.monotonic() + (timeout or 60)
        try:
            l = await asyncio.wait_for(asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM), timeout or 60)
        except TimeoutError as e:
            raise httpcore.ConnectTimeout(f"{host} est introuvable pour l'instant") from e
        except (OSError, UnicodeError) as e:
            raise httpcore.ConnectError(f"{host} est introuvable pour l'instant") from e
        l = _joignables(l, host)
        for k, ip in enumerate(l, 1):
            try:
                return await self.vrai.connect_tcp(ip, port, max(.5, (fin - time.monotonic()) / (len(l) - k + 1)), local_address, socket_options)
            except (httpcore.ConnectError, httpcore.ConnectTimeout):
                if k == len(l):
                    raise

    async def sleep(self, seconds):
        await self.vrai.sleep(seconds)


class _GardeFil(httpcore.NetworkBackend):
    """Le même, pour le travail de fond qui se fait hors de la boucle principale."""
    def __init__(self, vrai):
        self.vrai = vrai

    def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        try:
            l = _joignables(socket.getaddrinfo(host, port, type=socket.SOCK_STREAM), host)
        except (OSError, UnicodeError) as e:
            raise httpcore.ConnectError(f"{host} est introuvable pour l'instant") from e
        for k, ip in enumerate(l, 1):
            try:
                return self.vrai.connect_tcp(ip, port, timeout, local_address, socket_options)
            except (httpcore.ConnectError, httpcore.ConnectTimeout):
                if k == len(l):
                    raise

    def sleep(self, seconds):
        time.sleep(seconds)


# ---------- parler à un site ----------
class _Suite(httpx.AsyncByteStream):
    def __init__(self, s, maxi=None):
        self.s, self.maxi = s, maxi

    async def __aiter__(self):
        n = 0
        try:
            async for m in self.s:
                yield m
                n += len(m)
                if self.maxi and n > self.maxi:
                    return
        except (ssl.SSLError, ConnectionError) as e:
            raise httpx.ReadError(str(e)) from e

    async def aclose(self):
        with contextlib.suppress(ssl.SSLError, ConnectionError):
            await self.s.aclose()


class Transport(httpx.AsyncHTTPTransport):
    """`maison` : les machines que l'admin a données sont permises, elles seules.
    Une connexion chiffrée qui casse remonte brute de Python, comme une erreur de disque : ici, c'est une coupure comme une autre."""
    def __init__(self, maison=False, **k):
        super().__init__(**k)
        self._pool._network_backend = _Garde(self._pool._network_backend, maison)

    async def handle_async_request(self, request):
        try:
            r = await super().handle_async_request(request)
        except (ssl.SSLError, ConnectionError) as e:
            raise httpx.ReadError(str(e), request=request) from e
        r.stream = _Suite(r.stream, 65536 if 300 <= r.status_code < 400 else None)  # d'un renvoi, seule l'adresse compte
        return r


async def corps(r, maxi=MAXI):
    """Le contenu d'une réponse. Au-delà de `maxi`, une fois décompressé, elle n'est pas ce qu'elle prétend."""
    b = bytearray()
    async for x in r.aiter_bytes():
        b += x
        if len(b) > maxi:
            raise httpx.ReadError("réponse anormalement grosse")
    return bytes(b)


class Client(httpx.AsyncClient):
    """Un client dont les réponses lues d'un bloc ont une taille et une durée."""
    def __init__(self, maison=False, limits=None, **k):
        super().__init__(transport=Transport(maison, **({"limits": limits} if limits else {})), **k)

    async def send(self, request, *, stream=False, **k):
        with carnet.appel(request.url.host) as mesure:
            if stream:
                r = await super().send(request, stream=True, **k)
                mesure["etat"] = r.status_code
                return r
            try:
                async with asyncio.timeout(DUREE):
                    r = await super().send(request, stream=True, **k)
                    mesure["etat"] = r.status_code
                    try:
                        r._content = await corps(r)
                    finally:
                        await r.aclose()
            except TimeoutError as e:
                raise httpx.ReadTimeout("réponse trop longue à venir", request=request) from e
            return r


def prendre(url, maxi=12 << 20, duree=40, **k):
    """(état, type, contenu) de cette adresse, renvois suivis. Pour le travail de fond."""
    t, fin, b = httpx.HTTPTransport(), time.monotonic() + duree, bytearray()
    t._pool._network_backend = _GardeFil(t._pool._network_backend)
    with httpx.Client(transport=t, follow_redirects=True, timeout=12, **k) as c, c.stream("GET", url) as r:
        for x in r.iter_bytes():
            b += x
            if len(b) > maxi or time.monotonic() > fin:
                raise httpx.ReadError("réponse trop grosse ou trop lente")
        return r.status_code, r.headers.get("content-type", ""), bytes(b)
