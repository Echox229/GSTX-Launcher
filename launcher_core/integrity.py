"""Verificador de integridade. Cada item so e marcado 'ok' se foi realmente verificado; o que nao rodou aparece como 'pulado'.
Reparos so mexem em cache e configuracao. Jogos, saves e pastas pessoais nunca sao apagados."""
import json, os, shutil, tempfile, time
from dataclasses import dataclass
from pathlib import Path
from .storage import read_json, merge_defaults, validate_config, write_json
from .defaults import DEFAULTS

@dataclass
class Check:
    name: str
    status: str            # ok | aviso | erro | pulado
    detail: str = ""
    fix: str = ""          # chave do reparo disponivel ('' = nenhum)

def _bad_cache_files(cache_dir):
    meta_bad, empty, partial = [], [], []
    for d in Path(cache_dir).glob("*/"):
        if not d.is_dir(): continue
        m = d / "meta.json"
        if m.exists():
            try: json.loads(m.read_text("utf-8"))
            except (OSError, ValueError): meta_bad.append(m)
        for f in d.iterdir():
            if f.suffix == ".part": partial.append(f)
            elif f.suffix in (".jpg", ".png", ".mp4") and f.stat().st_size == 0: empty.append(f)
    return meta_bad, empty, partial

def _missing_games(games):
    out = []
    for g in games:
        kind, val = g.get("launch", ("", ""))
        path = val if kind == "exe" else (val[0] if kind == "cmd" and val else None)
        if path and not os.path.exists(path): out.append(g["name"])
        elif g.get("install_dir") and kind in ("exe", "cmd") and not os.path.isdir(g["install_dir"]): out.append(g["name"])
    return out

def run_checks(ctx, online=False):
    """ctx precisa de: cfg, stats, games, cache_dir, log_dir, cfg_file, stats_file, sessions_file e (opcional) test_providers()."""
    res = []
    for label, f, default in (("Arquivo de configuração", ctx.cfg_file, {}), ("Arquivo de estatísticas", ctx.stats_file, {}), ("Histórico de sessões", ctx.sessions_file, {"sessions": []})):
        if not Path(f).exists(): res.append(Check(label, "ok", "ainda não existe (será criado ao salvar)")); continue
        _, status = _peek(f, default)
        res.append(Check(label, {"ok": "ok", "recuperado_do_backup": "aviso", "corrompido": "erro"}.get(status, "ok"), {"ok": "válido", "recuperado_do_backup": "estava corrompido; use Reparar para restaurar do backup", "corrompido": "corrompido e sem backup"}.get(status, status), "restore_backup" if status != "ok" else ""))
    tmp, fixes = json.loads(json.dumps(ctx.cfg)), []
    fixes = validate_config(tmp)
    res.append(Check("Valores da configuração", "ok" if not fixes else "aviso", "todos dentro dos limites" if not fixes else "; ".join(fixes[:4]), "config_fix" if fixes else ""))
    dirs = [d for k in ("extra_folders", "hydra_folders", "minecraft_dirs") for d in ctx.cfg.get(k, []) if isinstance(d, str)]
    miss = [d for d in dirs if not os.path.isdir(d)]
    res.append(Check("Pastas de jogos configuradas", "ok" if not miss else "aviso", f"{len(dirs)} pasta(s) verificada(s)" if not miss else "não encontradas: " + ", ".join(miss[:3]) + ("…" if len(miss) > 3 else "")))
    mg = _missing_games(ctx.games)
    manual_missing = [m for m in ctx.cfg.get("manual_games", []) if isinstance(m, dict) and m.get("launch") and _missing_games([{"name": m.get("name", "?"), "launch": tuple(m["launch"]), "install_dir": m.get("install_dir", "")}])]
    res.append(Check("Executáveis e pastas dos jogos", "ok" if not mg else "aviso", f"{len(ctx.games)} jogo(s) verificado(s)" if not mg else f"{len(mg)} com caminho ausente: " + ", ".join(mg[:4]) + ("…" if len(mg) > 4 else ""), "remove_missing_manual" if manual_missing else ""))
    cache = Path(ctx.cache_dir)
    if cache.exists():
        mb, em, pa = _bad_cache_files(cache); n = len(mb) + len(em) + len(pa)
        res.append(Check("Cache de capas e metadados", "ok" if not n else "aviso", "consistente" if not n else f"{len(mb)} meta.json corrompido(s), {len(em)} arquivo(s) vazio(s), {len(pa)} download(s) incompleto(s)", "cache_fix" if n else ""))
        ids = {g["id"] for g in ctx.games}; nocover = [g["name"] for g in ctx.games if not (cache / g["id"] / "cover.jpg").exists() and not (cache / g["id"] / "cover.png").exists()]
        res.append(Check("Capas dos jogos", "ok" if not nocover else "aviso", "todos têm capa" if not nocover else f"{len(nocover)} sem capa: " + ", ".join(nocover[:4]) + ("…" if len(nocover) > 4 else ""), "refetch" if nocover else ""))
        orphan = [d.name for d in cache.iterdir() if d.is_dir() and d.name not in ids]
        res.append(Check("Cache sem jogo correspondente", "ok", f"{len(orphan)} pasta(s) de cache sem jogo na biblioteca (inofensivas)"))
    else: res.append(Check("Cache de capas e metadados", "pulado", "a pasta de cache ainda não existe"))
    try:
        Path(ctx.log_dir).mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=ctx.log_dir, delete=True): pass
        res.append(Check("Pasta de logs gravável", "ok", str(ctx.log_dir)))
    except OSError as e: res.append(Check("Pasta de logs gravável", "erro", str(e)))
    try:
        free = shutil.disk_usage(ctx.cache_dir if cache.exists() else Path(ctx.cache_dir).parent).free
        res.append(Check("Espaço em disco", "ok" if free > 300 * 2**20 else "aviso", f"{free // 2**20} MB livres"))
    except OSError as e: res.append(Check("Espaço em disco", "pulado", str(e)))
    tp = getattr(ctx, "test_providers", None)
    if online and tp:
        for name, (ok, msg) in tp().items(): res.append(Check(f"API {name}", "ok" if ok else "erro", msg))
    else: res.append(Check("Conexão com as APIs", "pulado", "verificação online não executada (use “Verificar com internet”)"))
    return res

def _peek(path, default):
    """Le sem mover nada (read_json poderia colocar o arquivo corrompido em quarentena durante uma simples verificacao)."""
    try:
        if isinstance(json.loads(Path(path).read_text("utf-8")), type(default)): return None, "ok"
    except (OSError, ValueError): pass
    bak = Path(str(path) + ".bak")
    try:
        if isinstance(json.loads(bak.read_text("utf-8")), type(default)): return None, "recuperado_do_backup"
    except (OSError, ValueError): pass
    return None, "corrompido"

def apply_repairs(ctx, checks, allow_destructive=False):
    """Executa os reparos seguros dos itens com problema. Devolve a lista do que foi realmente feito."""
    done, fixes = [], {c.fix for c in checks if c.fix and c.status != "ok"}
    if "restore_backup" in fixes:
        for f in (ctx.cfg_file, ctx.stats_file, ctx.sessions_file):
            if Path(f).exists() and _peek(f, {} if "sessions" not in str(f) else {"sessions": []})[1] != "ok":
                _, st = read_json(f, {} if "sessions" not in str(f) else {"sessions": []}); done.append(f"{Path(f).name}: {st}")
    if "config_fix" in fixes:
        n = validate_config(ctx.cfg); ctx.save_cfg(); done.append(f"configuração: {n and len(n)} valor(es) corrigido(s)")
    if "cache_fix" in fixes:
        mb, em, pa = _bad_cache_files(ctx.cache_dir)
        for f in mb + em + pa:
            try: f.unlink()
            except OSError: pass
        done.append(f"cache: {len(mb) + len(em) + len(pa)} arquivo(s) inválido(s) removido(s); serão baixados de novo")
    if "refetch" in fixes:
        n = 0
        for g in ctx.games:
            m = Path(ctx.cache_dir) / g["id"] / "meta.json"
            try:
                d = json.loads(m.read_text("utf-8")); d.pop("fetched", None); d.pop("igdb_done", None); d.pop("sgdb_done", None); m.write_text(json.dumps(d), "utf-8"); n += 1
            except (OSError, ValueError): pass
        done.append(f"capas: {n} jogo(s) marcados para buscar a capa de novo na próxima verificação")
    if "remove_missing_manual" in fixes and allow_destructive:
        keep, gone = [], []
        for m in ctx.cfg.get("manual_games", []):
            if isinstance(m, dict) and m.get("launch") and _missing_games([{"name": m.get("name", "?"), "launch": tuple(m["launch"]), "install_dir": m.get("install_dir", "")}]): gone.append(m.get("name", "?"))
            else: keep.append(m)
        ctx.cfg["manual_games"] = keep; ctx.save_cfg(); done.append("jogos manuais removidos da lista (nenhum arquivo foi apagado): " + ", ".join(gone))
    return done
