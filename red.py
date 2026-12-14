"""Cliente HTTP 'educado': cabeceras de navegador, reintentos y pausa si la tienda limita."""
import asyncio
import logging
import random
import time

import httpx

import config

log = logging.getLogger("red")


class Bloqueado(Exception):
    pass


class Cliente:
    def __init__(self, tienda: str, base: str):
        self.tienda = tienda
        self.pausa_hasta = 0.0          # si la tienda nos limita, esperamos hasta aquí
        self.fallos_seguidos = 0
        self.http = httpx.AsyncClient(
            base_url=base,
            http2=True,
            timeout=httpx.Timeout(15.0, connect=10.0),
            follow_redirects=True,
            headers={
                "User-Agent": config.USER_AGENT,
                "Accept-Language": "es-PE,es;q=0.9",
                "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
            },
        )

    def en_pausa(self) -> float:
        return max(0.0, self.pausa_hasta - time.monotonic())

    async def get(self, url: str, **kw) -> httpx.Response:
        if self.en_pausa():
            raise Bloqueado(f"{self.tienda} en pausa {self.en_pausa():.0f}s")
        for intento in range(3):
            try:
                r = await self.http.get(url, **kw)
            except httpx.HTTPError as e:
                log.warning("%s: error de red %s (intento %d)", self.tienda, e, intento + 1)
                await asyncio.sleep(2 * (intento + 1) + random.random())
                continue
            if r.status_code in (403, 429, 503):
                self.fallos_seguidos += 1
                espera = min(60 * 2 ** (self.fallos_seguidos - 1), 1800)  # 1, 2, 4... máx 30 min
                retry_after = r.headers.get("Retry-After")
                if retry_after and retry_after.isdigit():
                    espera = max(espera, int(retry_after))
                self.pausa_hasta = time.monotonic() + espera
                raise Bloqueado(f"{self.tienda} respondió {r.status_code}; pausa {espera}s")
            if r.status_code >= 500:
                await asyncio.sleep(2 * (intento + 1))
                continue
            self.fallos_seguidos = 0
            return r
        raise httpx.HTTPError(f"{self.tienda}: sin respuesta válida para {url}")

    async def close(self):
        await self.http.aclose()
