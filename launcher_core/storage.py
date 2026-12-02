"""Gravacao segura de JSON: arquivo temporario + troca atomica, copia .bak e recuperacao de arquivos corrompidos."""
import copy, json, os, shutil, time
from pathlib import Path
from .defaults import CONFIG_VERSION, LIMITS, CHOICES

def _valid_json(path):
    try: json.loads(Path(path).read_text("utf-8")); return True
    except (OSError, ValueError): return False

def atomic_write(path, text, keep_backup=True):
    """Nunca deixa o arquivo pela metade: grava em .tmp e troca. Guarda o conteudo valido anterior em .bak."""
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp"); tmp.write_text(text, "utf-8")
    if keep_backup and path.exists() and _valid_json(path):
        try: shutil.copy2(path, path.with_name(path.name + ".bak"))
        except OSError: pass
    os.replace(tmp, path)

def write_json(path, data, indent=None): atomic_write(path, json.dumps(data, indent=indent, ensure_ascii=False))

def quarantine(path):
    """Renomeia um arquivo corrompido (nao apaga) para poder ser examinado depois."""
    path = Path(path); dest = path.with_name(f"{path.name}.corrupt-{int(time.time())}")
    try: os.replace(path, dest); return dest
    except OSError: return None

def read_json(path, default):
    """Devolve (dados, estado). estado: 'ok', 'novo', 'recuperado_do_backup' ou 'corrompido' (voltou ao padrao)."""
    path = Path(path); bak = path.with_name(path.name + ".bak")
    try:
        data = json.loads(path.read_text("utf-8"))
        if isinstance(data, type(default)): return data, "ok"
    except FileNotFoundError: pass
    except (OSError, ValueError): pass
    existed = path.exists()
    if existed: quarantine(path)
    try:
        data = json.loads(bak.read_text("utf-8"))
        if isinstance(data, type(default)):
            shutil.copy2(bak, path); return data, "recuperado_do_backup"
    except (OSError, ValueError): pass
    return default, ("corrompido" if existed else "novo")

def _compatible(default, value):
    if isinstance(default, bool): return isinstance(value, bool)
    if isinstance(default, int): return isinstance(value, int) and not isinstance(value, bool)
    if isinstance(default, float): return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, type(default))

def merge_defaults(defaults, loaded):
    """Mistura o que foi lido com os padroes. Valores com tipo errado voltam ao padrao. Devolve (config, correcoes)."""
    cfg, fixes = copy.deepcopy(defaults), []
    for k, v in (loaded or {}).items():
        if k in defaults and not _compatible(defaults[k], v): fixes.append(f"'{k}' tinha tipo invalido; voltou ao padrao"); continue
        if k == "hotkeys" and isinstance(v, dict): cfg[k].update({a: b for a, b in v.items() if isinstance(b, str)}); continue
        cfg[k] = v
    return cfg, fixes

def validate_config(cfg):
    """Corrige valores fora do limite ou opcao desconhecida (altera cfg). Devolve a lista de correcoes."""
    fixes = []
    for k, (lo, hi) in LIMITS.items():
        v = cfg.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and not lo <= v <= hi: cfg[k] = min(hi, max(lo, int(v))); fixes.append(f"'{k}' fora do limite ({lo}-{hi}); ajustado para {cfg[k]}")
    for k, opts in CHOICES.items():
        if k in cfg and cfg[k] not in opts: cfg[k] = opts[0]; fixes.append(f"'{k}' com opcao desconhecida; usando '{opts[0]}'")
    return fixes

def migrate(cfg):
    """Atualiza configuracoes antigas para a versao atual (sem apagar nada do usuario)."""
    ver, notes = cfg.get("config_version", 0), []
    if ver < 7:
        for k in ("hotkeys",): cfg.setdefault(k, {})
        notes.append("configuracao migrada para a versao 7")
    cfg["config_version"] = CONFIG_VERSION
    return notes

SECRET_KEYS = ("steamgriddb_key", "igdb_secret", "rawg_key", "youtube_key")
# dados da sua biblioteca: nao sao apagados ao 'restaurar configuracoes padrao'
USER_DATA_KEYS = ("favorites", "collections", "tags", "hidden", "manual_games", "fivem_servers", "seen_builds", "updated")

def export_config(cfg, path, include_secrets=False):
    """Exporta as configuracoes. Por padrao SEM chaves de API (para voce poder compartilhar o arquivo sem vazar credenciais)."""
    data = {k: v for k, v in cfg.items() if include_secrets or k not in SECRET_KEYS}
    write_json(path, {"gstx_launcher_config": True, "config": data}, indent=2)

def import_config(path, current, defaults):
    """Le um arquivo exportado e devolve (nova_config, correcoes). Chaves de API ausentes no arquivo continuam as atuais."""
    try: raw = json.loads(Path(path).read_text("utf-8"))
    except (OSError, ValueError) as e: raise ValueError(f"arquivo ilegivel: {e}")
    data = raw.get("config") if isinstance(raw, dict) and raw.get("gstx_launcher_config") else None
    if not isinstance(data, dict): raise ValueError("este arquivo nao e uma exportacao de configuracoes do launcher")
    cfg, fixes = merge_defaults(defaults, data); fixes += validate_config(cfg); migrate(cfg)
    for k in SECRET_KEYS:
        if not data.get(k) and current.get(k): cfg[k] = current[k]
    return cfg, fixes

def reset_to_defaults(cfg, defaults):
    """Restaura as configuracoes padrao mantendo seus favoritos, colecoes, tags, jogos manuais e chaves de API. Devolve o backup anterior."""
    old = json.loads(json.dumps(cfg)); keep = {k: cfg[k] for k in USER_DATA_KEYS + SECRET_KEYS if k in cfg}
    cfg.clear(); cfg.update(json.loads(json.dumps(defaults))); cfg.update(keep); return old
