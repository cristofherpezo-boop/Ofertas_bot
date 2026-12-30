"""Avisos por Telegram y registro de lo ya avisado."""
import asyncio
import html
import io
import json
import logging
import os
import re
import time
from dataclasses import dataclass, field, replace

import httpx
from PIL import Image, ImageOps

import config
from red import Cliente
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
    imagen: str = ""      # URL de la primera imagen (opcional)
    electro: bool = False   # electrodoméstico: no se le aplican las palabras de vajilla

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


MAX_PIE = 1024      # límite de Telegram para el texto de una foto
MAX_BYTES_IMAGEN = 5 * 1024 * 1024
MAX_PIXELES = 25_000_000    # la VM tiene poca memoria: no abrir imágenes gigantes
MAX_LADO = 1280
ESPERA_IMAGEN = 10          # segundos para descargar la imagen completa


def _largo(t: str) -> int:
    return len(t.encode("utf-16-le")) // 2      # Telegram cuenta en unidades UTF-16


def pie_de_foto(o: Oferta) -> str:
    """El mismo texto del aviso; si no cabe en una foto, recorta el nombre."""
    t, nombre = texto(o), o.nombre
    while _largo(t) > MAX_PIE and nombre:
        nombre = nombre[:-1]
        t = texto(replace(o, nombre=nombre.rstrip() + "…"))
    return t


def a_jpg(datos: bytes) -> bytes:
    """Convierte cualquier imagen a JPG RGB de máximo 1280 px de lado."""
    with Image.open(io.BytesIO(datos)) as img:
        if img.width * img.height > MAX_PIXELES:
            raise ValueError(f"imagen demasiado grande: {img.width}x{img.height}")
        img = ImageOps.exif_transpose(img)
        img.thumbnail((MAX_LADO, MAX_LADO))
        if img.mode != "RGB":       # lo transparente queda sobre fondo blanco
            img = img.convert("RGBA")
            fondo = Image.new("RGB", img.size, "white")
            fondo.paste(img, mask=img.getchannel("A"))
            img = fondo
        salida = io.BytesIO()
        img.save(salida, "JPEG", quality=88)
        return salida.getvalue()


class Telegram:
    def __init__(self, simular: bool = False):
        self.simular = simular or not (config.TELEGRAM_TOKEN and config.TELEGRAM_CHAT_ID)
        if self.simular:
            log.warning("Telegram sin configurar: los avisos solo se muestran en consola")
        self.http = httpx.AsyncClient(timeout=10)
        self.web = Cliente("Imágenes", "").http     # cabeceras de navegador, sin pausar tiendas
        self.sem_fotos = asyncio.Semaphore(2)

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

    async def _descargar(self, imagen: str) -> bytes:
        datos = bytearray()
        async with self.web.stream("GET", imagen, headers={"Accept": "image/*,*/*;q=0.5"}) as r:
            r.raise_for_status()
            async for trozo in r.aiter_bytes():
                datos += trozo
                if len(datos) > MAX_BYTES_IMAGEN:
                    raise ValueError("la imagen pesa más de 5 MB")
        return bytes(datos)

    async def _foto(self, imagen: str, pie: str, silencioso: bool) -> bool:
        """Descarga la imagen, la pasa a JPG y la envía como archivo. False si algo falla."""
        url = f"https://api.telegram.org/bot{config.TELEGRAM_TOKEN}/sendPhoto"
        datos = {
            "chat_id": config.TELEGRAM_CHAT_ID,
            "caption": pie,
            "parse_mode": "HTML",
            "disable_notification": "true" if silencioso else "false",
        }
        paso = "preparar"
        try:
            if _largo(pie) > MAX_PIE:
                raise ValueError("el texto no cabe en una foto")
            async with self.sem_fotos:
                paso = "descargar"
                original = await asyncio.wait_for(self._descargar(imagen), ESPERA_IMAGEN)
                paso = "convertir"
                jpg = await asyncio.to_thread(a_jpg, original)
            paso = "enviar"
            for _ in range(3):
                r = await self.http.post(url, data=datos,
                                         files={"photo": ("foto.jpg", jpg, "image/jpeg")})
                if r.status_code == 429:
                    espera = r.json().get("parameters", {}).get("retry_after", 2)
                    await asyncio.sleep(espera)
                    continue
                if r.status_code != 200:
                    raise ValueError(f"Telegram respondió {r.status_code}: {r.text[:300]}")
                return True
            raise ValueError("Telegram sigue limitando los envíos (429)")
        except Exception as e:      # la foto es opcional: el aviso sale igual, solo con texto
            motivo = f"{type(e).__name__}: {e}".replace(config.TELEGRAM_TOKEN, "***")
            log.warning("Foto no enviada, va solo el texto (al %s %s): %s", paso, imagen, motivo)
            return False

    async def oferta(self, o: Oferta):
        silencioso = nivel(o.descuento) == "normal"
        msg = texto(o)
        if o.imagen:
            if self.simular:
                msg += f"\n🖼️ {html.escape(o.imagen)}"
            elif await self._foto(o.imagen, pie_de_foto(o), silencioso):
                return
        await self.enviar(msg, silencioso=silencioso)
