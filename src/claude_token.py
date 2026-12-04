"""Token de larga duración de `claude` para las tareas desatendidas (gestores C1/M1/A1, supervisor, diagnósticos).

El login interactivo del Mac caduca (30-nov/2-dic: «this login reached its time limit»). `claude setup-token` genera un
token pensado para trabajos automáticos; se guarda en ~/financial_archive/config/claude.env (fuera del repo, chmod 600):

    CLAUDE_CODE_OAUTH_TOKEN=sk-ant-oat01-...

Si el fichero no existe o no trae el token, no se añade nada y `claude` usa el login del Mac (comportamiento anterior).
Ruta alternativa (tests): FIN_CLAUDE_ENV.
"""
from __future__ import annotations

import os
from pathlib import Path

CLAVE = "CLAUDE_CODE_OAUTH_TOKEN"


def ruta() -> Path:
    return Path(os.environ.get("FIN_CLAUDE_ENV", Path.home() / "financial_archive" / "config" / "claude.env"))


def token() -> str | None:
    try:
        for linea in ruta().read_text(encoding="utf-8").splitlines():
            linea = linea.strip()
            if linea.startswith("export "):
                linea = linea[7:].strip()
            if linea.startswith(CLAVE + "="):
                v = linea.split("=", 1)[1].strip().strip('"').strip("'")
                return v or None
    except OSError:
        pass
    return None


def con_token(env: dict) -> dict:
    """Copia de `env` con CLAUDE_CODE_OAUTH_TOKEN añadido si hay token guardado."""
    t = token()
    return {**env, CLAVE: t} if t else dict(env)
