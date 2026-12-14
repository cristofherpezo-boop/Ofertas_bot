"""Lanza el bot en Windows en segundo plano: carga .env, guarda log y reinicia si se cae."""
import logging
import os
import subprocess
import sys
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
CLAVES = ("TELEGRAM_TOKEN", "TELEGRAM_CHAT_ID")
ESPERA = 30

log = logging.getLogger("lanzador")
log.setLevel(logging.INFO)
_h = RotatingFileHandler(RAIZ / "bot_pc.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
_h.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
log.addHandler(_h)


def leer_env(ruta):
    datos = {}
    for linea in ruta.read_text(encoding="utf-8-sig").splitlines():
        linea = linea.strip()
        if linea and not linea.startswith("#") and "=" in linea:
            clave, valor = linea.split("=", 1)
            datos[clave.strip()] = valor.strip().strip("\"'")
    return datos


def correr():
    ruta = RAIZ / ".env"
    datos = leer_env(ruta) if ruta.exists() else {}
    faltan = [c for c in CLAVES if not datos.get(c)]
    if faltan:
        log.error("Falta en .env: %s. No inicio el bot.", ", ".join(faltan))
        return
    env = {**os.environ, "ARCHIVO_VISTOS": str(RAIZ / "vistos_pc.json"),
           **datos, "PYTHONIOENCODING": "utf-8"}
    python = Path(sys.executable).with_name("python.exe")
    p = subprocess.Popen(
        [str(python), "-u", "main.py", "--tiendas", "platanitos"],
        cwd=RAIZ, env=env, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        encoding="utf-8", errors="replace", creationflags=subprocess.CREATE_NO_WINDOW)
    for linea in p.stdout:
        log.info("%s", linea.rstrip().replace(datos["TELEGRAM_TOKEN"], "***"))
    log.warning("El bot terminó con código %s", p.wait())


while True:
    try:
        correr()
    except Exception:
        log.exception("Error en el lanzador")
    time.sleep(ESPERA)
