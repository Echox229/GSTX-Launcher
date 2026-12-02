"""Botao de comunidade (Discord). O endereco fica em um unico arquivo facil de editar: config/community.json."""
import json, re
from pathlib import Path
from urllib.parse import urlparse
from .storage import atomic_write

TEMPLATE = {"discord": {"enabled": True, "label": "Discord", "url": "https://discord.gg/SEU_CONVITE_AQUI", "openExternal": True, "allowAnyHost": False}}
DISCORD_HOSTS = ("discord.gg", "discord.com", "discordapp.com", "dsc.gg")

def config_path(base_dir): return Path(base_dir) / "config" / "community.json"

def ensure_file(path):
    """Cria o arquivo com o modelo se ele ainda nao existir (nunca sobrescreve o seu)."""
    path = Path(path)
    if not path.exists():
        try: atomic_write(path, json.dumps(TEMPLATE, indent=2, ensure_ascii=False), keep_backup=False)
        except OSError: return False
    return True

def validate_url(url, allow_any_host=False):
    """So aceita https, sem usuario/senha e (por padrao) apenas hosts do Discord. Devolve (ok, mensagem)."""
    url = (url or "").strip()
    if not url: return False, "Nenhum convite configurado."
    if "SEU_CONVITE" in url: return False, "O convite ainda e o texto de exemplo."
    if len(url) > 300 or re.search(r"[\s\x00-\x1f]", url): return False, "O endereco tem caracteres invalidos."
    try: u = urlparse(url)
    except ValueError: return False, "O endereco nao e uma URL valida."
    if u.scheme != "https": return False, "Use um endereco que comece com https://"
    if u.username or u.password or not u.hostname or "." not in u.hostname: return False, "O endereco nao e uma URL valida."
    host = u.hostname.lower()
    if not allow_any_host and not any(host == h or host.endswith("." + h) for h in DISCORD_HOSTS):
        return False, "O host precisa ser do Discord (discord.gg ou discord.com/invite). Para outro site, use \"allowAnyHost\": true."
    if host in ("discord.gg", "dsc.gg") and len(u.path.strip("/")) < 2: return False, "O convite parece incompleto."
    return True, ""

def load(path):
    """Le o arquivo a cada chamada (a alteracao vale sem recompilar). Nunca levanta erro."""
    out = {"enabled": True, "label": "Discord", "url": "", "ok": False, "message": "", "path": str(path)}
    try: raw = json.loads(Path(path).read_text("utf-8")).get("discord", {})
    except FileNotFoundError: out["message"] = "Arquivo community.json nao encontrado."; return out
    except (OSError, ValueError, AttributeError): out["message"] = "community.json esta invalido (confira as virgulas e as aspas)."; return out
    if not isinstance(raw, dict): out["message"] = "community.json esta invalido."; return out
    out["enabled"] = bool(raw.get("enabled", True)); lab = raw.get("label")
    out["label"] = lab.strip()[:24] if isinstance(lab, str) and lab.strip() else "Discord"
    out["url"] = raw.get("url") if isinstance(raw.get("url"), str) else ""
    out["ok"], out["message"] = validate_url(out["url"], bool(raw.get("allowAnyHost", False)))
    return out
