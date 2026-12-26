"""Anexos do combate. Aceita apenas os GIFs configurados no projeto."""

import asyncio
import io
import logging
import time

import aiohttp
import discord

import config

from .cenas import GIFS, effect

logger = logging.getLogger(__name__)
MAX_BYTES = 8 * 1024 * 1024
SOURCES = {url: key for key, url in GIFS.items()}
LOCAL = config.ROOT / "data" / "efeitos_luta"


async def download(url):
    async with (
        aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=3)) as session,
        session.get(url, allow_redirects=False) as response,
    ):
        if response.status != 200 or response.content_type != "image/gif":
            return None
        if (response.content_length or 0) > MAX_BYTES:
            return None
        data = bytearray()
        async for chunk in response.content.iter_chunked(64 * 1024):
            if len(data) + len(chunk) > MAX_BYTES:
                return None
            data.extend(chunk)
        if data.startswith((b"GIF87a", b"GIF89a")) and data.endswith(b";"):
            return bytes(data)
    return None


class Animations:
    def __init__(self, fetch=download):
        self.fetch = fetch
        self.cache = {}
        self.retry = {}
        self.locks = {url: asyncio.Lock() for url in SOURCES}
        self.effects = {path.stem: path.read_bytes() for path in LOCAL.glob("*.gif")}

    async def original(self, url):
        async with self.locks[url]:
            if url in self.cache:
                return self.cache[url]
            if time.monotonic() < self.retry.get(url, 0):
                return None
            try:
                data = await self.fetch(url)
            except (aiohttp.ClientError, TimeoutError):
                data = None
            if data:
                self.cache[url] = data
            else:
                self.retry[url] = time.monotonic() + 300
                logger.warning("GIF indisponível para %s. Usando efeito local.", SOURCES[url])
            return data

    async def attachment(self, url):
        name = SOURCES.get(url)
        if name:
            data = await self.original(url)
            if not data:
                name = effect(name)
                data = self.effects.get(name)
        else:
            name = url.rsplit("/", 1)[-1].removesuffix(".gif")
            data = self.effects.get(name)
        if data:
            # Uma posição de leitura independente para cada envio simultâneo.
            return discord.File(io.BytesIO(data), filename=f"{name}.gif")
        return None
