"""Token de larga duración de claude (src/claude_token.py) en agente.entorno(), diag y scripts/c1_gestor.sh explicar."""
import os
import stat
import subprocess
from pathlib import Path

from src import claude_token
from src.paper import agente

REPO = Path(__file__).resolve().parents[1]


def _env(tmp_path, texto):
    f = tmp_path / "claude.env"
    f.write_text(texto, encoding="utf-8")
    return f


def test_sin_fichero_no_hay_token(tmp_path, monkeypatch):
    monkeypatch.setenv("FIN_CLAUDE_ENV", str(tmp_path / "no_existe.env"))
    assert claude_token.token() is None
    assert claude_token.con_token({"A": "1"}) == {"A": "1"}


def test_lee_formatos(tmp_path, monkeypatch):
    for texto in ("CLAUDE_CODE_OAUTH_TOKEN=abc123\n", 'export CLAUDE_CODE_OAUTH_TOKEN="abc123"\n',
                  "# comentario\nOTRA=x\nCLAUDE_CODE_OAUTH_TOKEN='abc123'\n"):
        monkeypatch.setenv("FIN_CLAUDE_ENV", str(_env(tmp_path, texto)))
        assert claude_token.token() == "abc123"
    monkeypatch.setenv("FIN_CLAUDE_ENV", str(_env(tmp_path, "CLAUDE_CODE_OAUTH_TOKEN=\n")))
    assert claude_token.token() is None


def test_entorno_agente_lleva_token_y_no_alpaca(tmp_path, monkeypatch):
    monkeypatch.setenv("FIN_CLAUDE_ENV", str(_env(tmp_path, "CLAUDE_CODE_OAUTH_TOKEN=tok\n")))
    monkeypatch.setenv("ALPACA_API_KEY", "secreto")
    e = agente.entorno()
    assert e["CLAUDE_CODE_OAUTH_TOKEN"] == "tok"
    assert not any(k.startswith(("ALPACA", "APCA")) for k in e)


def test_c1_explicar_pasa_token(tmp_path):
    falso = tmp_path / "claude_falso"
    falso.write_text('#!/bin/bash\necho "TOKEN=${CLAUDE_CODE_OAUTH_TOKEN:-}"\nenv | grep -c "^ALPACA" || true\n')
    falso.chmod(falso.stat().st_mode | stat.S_IEXEC)
    trabajo = tmp_path / "t"
    trabajo.mkdir()
    (trabajo / "prompt.txt").write_text("hola")
    base = {**os.environ, "FIN_C1_CLAUDE": str(falso), "ALPACA_API_KEY": "secreto"}

    def corre(env):
        return subprocess.run(["/bin/bash", str(REPO / "scripts" / "c1_gestor.sh"), "explicar", str(trabajo)],
                              env=env, capture_output=True, text=True, timeout=30).stdout.split()

    con = corre({**base, "FIN_CLAUDE_ENV": str(_env(tmp_path, "export CLAUDE_CODE_OAUTH_TOKEN=\"tok9\"\n"))})
    assert con == ["TOKEN=tok9", "0"]
    sin = corre({**base, "FIN_CLAUDE_ENV": str(tmp_path / "no_existe.env")})
    assert sin == ["TOKEN=", "0"]
