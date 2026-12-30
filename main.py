"""Bot de ofertas: vigila tiendas y avisa por Telegram de descuentos >= 70 % en tu talla.

Uso:
    python main.py                 # corre para siempre
    python main.py --una-vez       # una sola vuelta (para probar)
    python main.py --simular       # no envía a Telegram, imprime en consola
    python main.py --tiendas hm levis
"""
import argparse
import asyncio
import logging
import random

import httpx

import config
from avisos import Telegram, Vistos
from red import Bloqueado
from tallas import _norm, _patron
from tiendas import TODAS

log = logging.getLogger("bot")
EXCLUIR = _patron(config.EXCLUIR_PALABRAS)
EXCLUIR_ELECTRO = _patron([p for p in config.EXCLUIR_PALABRAS if p not in config.PALABRAS_NO_ELECTRO])


async def vigilar(tienda, tg: Telegram, vistos: Vistos, lock: asyncio.Lock, una_vez: bool):
    bloqueada = False

    async def notificar(oferta):
        if oferta.precio_antes < config.PRECIO_ANTES_MINIMO.get(tienda.clave, 0):
            return
        if (EXCLUIR_ELECTRO if oferta.electro else EXCLUIR).search(_norm(oferta.nombre)):
            return
        async with lock:
            if not vistos.es_nueva(oferta):
                return
            vistos.marcar(oferta)
        log.info("OFERTA %s -%.0f%% %s", oferta.tienda, oferta.descuento, oferta.nombre)
        await tg.oferta(oferta)

    while True:
        try:
            await tienda.buscar(notificar)
            if bloqueada:
                log.info("%s volvió a responder", tienda.nombre)
                bloqueada = False
        except Bloqueado as e:
            log.warning("%s", e)
            bloqueada = True
        except (httpx.HTTPError, ValueError) as e:
            log.warning("%s: %s", tienda.nombre, e)
        except Exception:
            log.exception("%s: error inesperado", tienda.nombre)

        if una_vez:
            return
        base = config.INTERVALOS[tienda.clave]
        espera = base * random.uniform(1 - config.JITTER, 1 + config.JITTER)
        espera = max(espera, tienda.cli.en_pausa())
        await asyncio.sleep(espera)


async def principal(args):
    tg = Telegram(simular=args.simular)
    vistos = Vistos()
    lock = asyncio.Lock()
    tiendas = [TODAS[t]() for t in args.tiendas]
    log.info("Vigilando: %s", ", ".join(t.nombre for t in tiendas))
    try:
        await asyncio.gather(*(vigilar(t, tg, vistos, lock, args.una_vez) for t in tiendas))
    finally:
        for t in tiendas:
            await t.cli.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--una-vez", action="store_true")
    ap.add_argument("--simular", action="store_true")
    ap.add_argument("--tiendas", nargs="+", default=list(TODAS), choices=list(TODAS))
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        asyncio.run(principal(args))
    except KeyboardInterrupt:
        pass
