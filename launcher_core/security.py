"""Validacao do que o launcher abre ou executa. Nada daqui usa shell: comandos sempre como lista de argumentos."""
import os, re
from urllib.parse import urlparse

# protocolos de lojas que o launcher pode abrir (steam://, amazon-games://, ...). Tudo fora desta lista e recusado.
SAFE_URI_SCHEMES = {"steam", "com.epicgames.launcher", "goggalaxy", "uplay", "origin", "origin2", "battlenet", "amazon-games", "itch", "xbox", "ms-windows-store", "fivem", "http", "https"}
EXE_EXT = (".exe", ".lnk", ".bat", ".cmd", ".com")

def is_https_url(url, allowed_hosts=None):
    try: u = urlparse((url or "").strip())
    except ValueError: return False
    if u.scheme != "https" or not u.hostname or u.username or u.password: return False
    return True if not allowed_hosts else any(u.hostname.lower() == h or u.hostname.lower().endswith("." + h) for h in allowed_hosts)

def is_web_url(url):
    try: u = urlparse((url or "").strip())
    except ValueError: return False
    return u.scheme in ("http", "https") and bool(u.hostname) and not (u.username or u.password)

def validate_uri(value):
    v = (value or "").strip()
    if re.search(r"[\x00-\x1f]", v): return False, "o endereco tem caracteres de controle"
    if v.lower().startswith("shell:appsfolder\\"): return True, ""
    scheme = v.split(":", 1)[0].lower() if ":" in v else ""
    if scheme not in SAFE_URI_SCHEMES: return False, f"protocolo '{scheme or '?'}' nao permitido"
    return True, ""

def validate_exe(path):
    p = (path or "").strip().strip('"')
    if not p or any(c in p for c in "*?<>|\x00"): return False, "caminho invalido"
    if not p.lower().endswith(EXE_EXT): return False, "so e permitido abrir .exe, .lnk, .bat ou .cmd"
    if not os.path.isfile(p): return False, "arquivo nao encontrado"
    return True, ""

def validate_launch(kind, value):
    """(ok, motivo) para o par (tipo, valor) de um jogo antes de executar."""
    if kind == "uri": return validate_uri(value)
    if kind == "exe": return validate_exe(value)
    if kind == "cmd":
        if not isinstance(value, (list, tuple)) or not value or not all(isinstance(a, str) for a in value): return False, "comando invalido"
        return validate_exe(value[0])
    if kind == "mc": return True, ""
    return False, f"tipo de inicializacao desconhecido: {kind}"

def inside(base, path):
    """True se path esta dentro de base (evita sair da pasta por '..')."""
    b, p = os.path.normcase(os.path.realpath(base)), os.path.normcase(os.path.realpath(path))
    return p == b or p.startswith(b + os.sep)
