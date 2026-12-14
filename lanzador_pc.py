"""Lanza el bot en Windows en segundo plano: carga .env, guarda log y reinicia si se cae."""
import ctypes
import logging
import os
import subprocess
import sys
import time
from ctypes import wintypes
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


class _Limites(ctypes.Structure):
    """JOBOBJECT_EXTENDED_LIMIT_INFORMATION de la API de Windows."""
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD), ("IoInfo", ctypes.c_uint64 * 6),
        ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]


def atar_procesos():
    """Mete al lanzador en un 'job' de Windows: si se cierra, Windows cierra también el bot."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = wintypes.HANDLE
    k.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k.GetCurrentProcess.restype = wintypes.HANDLE
    k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job = k.CreateJobObjectW(None, None)
    limites = _Limites(LimitFlags=0x2000)       # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not (job and k.SetInformationJobObject(job, 9, ctypes.byref(limites), ctypes.sizeof(limites))
            and k.AssignProcessToJobObject(job, k.GetCurrentProcess())):
        raise ctypes.WinError(ctypes.get_last_error())
    # 'job' no se cierra a propósito: Windows lo hace cuando termina el lanzador.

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


try:
    atar_procesos()
except OSError:
    log.exception("No pude atar el bot al lanzador")

while True:
    try:
        correr()
    except Exception:
        log.exception("Error en el lanzador")
    time.sleep(ESPERA)
