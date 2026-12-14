"""Avisos por Telegram y registro de lo ya avisado."""
import asyncio
import html
import json
import logging
import os
import re
import time
from dataclasses import dataclass, field

import httpx

import config
from tallas import nivel

log = logging.getLogger("avisos")


@dataclass
class Oferta:
    tienda: str
    nombre: str
    url: str
    precio: float
    precio_antes: float
    descuento: float
    tallas: list = field(default_factory=list)   # tallas tuyas con stock ('' si no aplica)
    id: str = ""

    def claves(self) -> list:
        # Por ID/link y también por nombre: así un mismo producto publicado
        # dos veces (otro color o link) no te llega repetido.
        nombre = " ".join(self.nombre.lower().split())
        return [f"{self.tienda}|id|{self.id or self.url}", f"{self.tienda}|nombre|{nombre}"]


class Vistos:
    """Recuerda lo ya avisado. Un producto avisado NO se vuelve a enviar,
    salvo que su precio baje todavía más."""

    def __init__(self, ruta=config.ARCHIVO_VISTOS):
        self.ruta = ruta
        try:
            with open(ruta, encoding="utf-8") as f:
                self.datos = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            self.datos = {}

    def es_nueva(self, o: Oferta) -> bool:
        previos = [self.datos[k] for k in o.claves() if k in self.datos]
        if not previos:
            return True
        menor = min(p["precio"] for p in previos)
        return o.precio < menor - 0.009                 # solo si bajó más

    def marcar(self, o: Oferta):
        for k in o.claves():
            self.datos[k] = {"precio": o.precio, "t": time.time()}
        # olvidar lo de hace más de 30 días
        limite = time.time() - 30 * 86400
        self.datos = {k: v for k, v in self.datos.items() if v["t"] > limite}
        tmp = self.ruta + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.datos, f)
        os.replace(tmp, self.ruta)


ICONO = {"urgente": "🚨🚨 URGENTE", "alto": "🔥 Ofertón", "normal": "🏷️ Oferta"}


def texto(o: Oferta) -> str:
    n = nivel(o.descuento)
    tallas = ", ".join(t for t in o.tallas if t) or "—"
    return (
        f"<b>{ICONO[n]} -{o.descuento:.0f}% · {html.escape(o.tienda)}</b>\n"
        f"{html.escape(o.nombre)}\n"
        f"<b>S/ {o.precio:.2f}</b>  <s>S/ {o.precio_antes:.2f}</s>\n"
        f"Tallas: {html.escape(tallas)}\n"
        f"👉 {html.escape(o.url)}"
    )


class Telegram:
    def __init__(self, simular: bool = False):
        self.simular = simular or not (config.TELEGRAM_TOKEN and config.TELEGRAM_CHAT_ID)
        if self.simular:
            log.warning("Telegram sin configurar: los avisos solo se muestran en consola")
        self.http = httpx.AsyncClient(timeout=10)

    async def enviar(self, msg: str, silencioso: bool = False):
        if self.simular:
            limpio = re.sub(r"</?(b|s)>", "", msg)
            print("\n" + html.unescape(limpio) + "\n", flush=True)
            return
        url = f"https://api.telegram.org/bot{config.TELEGRAM_TOKEN}/sendMessage"
        payload = {
            "chat_id": config.TELEGRAM_CHAT_ID,
            "text": msg,
            "parse_mode": "HTML",
            "disable_notification": silencioso,
            "disable_web_page_preview": False,
        }
        for _ in range(3):
            try:
                r = await self.http.post(url, json=payload)
                if r.status_code == 429:
                    espera = r.json().get("parameters", {}).get("retry_after", 2)
                    await asyncio.sleep(espera)
                    continue
                r.raise_for_status()
                return
            except httpx.HTTPError as e:
                log.error("Telegram falló: %s", str(e).replace(config.TELEGRAM_TOKEN, "***"))
        log.error("No se pudo enviar el aviso a Telegram")

    async def oferta(self, o: Oferta):
        await self.enviar(texto(o), silencioso=nivel(o.descuento) == "normal")
