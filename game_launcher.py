"""GSTX Launcher v7 - PySide6
Teclado: <-/-> navegar | ^ Continuar jogando | Enter detalhes | F favoritar | / busca | S ordenar | Q/E abas | T estatisticas | F2 config | F11 tela cheia | Esc voltar
Controle (Xbox/PlayStation): D-pad navega | A detalhes | B voltar | X ordenar | Y favorita | LB/RB abas | Back config | Start tela cheia | L3 estatisticas
"""
import sys, os, re, json, time, math, wave, struct, shutil, hashlib, datetime, subprocess, string, threading, gzip, logging, logging.handlers, webbrowser
import sqlite3, tempfile, difflib, random
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import requests
from launcher_core import (VERSION, storage, community, search as core_search, sessions as core_sessions, recommend as core_recommend, security, integrity,
                           providers, downloads, hotkeys, gamemode, autostart)
from launcher_core.defaults import DEFAULTS, THEMES, SORTS, ANIMATION_LEVELS
from PySide6.QtCore import (Qt, QTimer, QUrl, QRunnable, QThreadPool, QObject, Signal, QRectF, QPointF, QEvent, QSize,
                            QPropertyAnimation, QEasingCurve, QVariantAnimation, QAbstractNativeEventFilter, QByteArray, QLockFile)
from PySide6.QtGui import QPixmap, QPainter, QColor, QLinearGradient, QFont, QPainterPath, QPen, QPolygonF, QIcon, QKeyEvent, QCursor, QRadialGradient, QKeySequence
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QFrame, QLabel, QLineEdit, QComboBox, QPushButton,
                               QVBoxLayout, QHBoxLayout, QStackedLayout, QTabBar, QTabWidget, QScrollArea, QDialog,
                               QCheckBox, QSlider, QListWidget, QListWidgetItem, QFileDialog, QDialogButtonBox,
                               QGraphicsOpacityEffect, QSizePolicy, QSystemTrayIcon, QMenu, QAbstractButton, QGridLayout, QStackedWidget, QMessageBox, QTextBrowser, QKeySequenceEdit)
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput, QSoundEffect
from PySide6.QtMultimediaWidgets import QVideoWidget

APP_DIR = Path.home() / ".gamelauncher"
CACHE, COVERS = APP_DIR / "cache", APP_DIR / "covers"
CFG_FILE, STATS_FILE = APP_DIR / "config.json", APP_DIR / "stats.json"
for _d in (CACHE, COVERS): _d.mkdir(parents=True, exist_ok=True)

# ---- log de erros: <pasta do app>\logs\launcher.log (se nao der para gravar la, cai em APP_DIR) ----
BASE_DIR = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
def _open_log():
    for d in (BASE_DIR / "logs", APP_DIR):
        try:
            d.mkdir(parents=True, exist_ok=True)
            return d / "launcher.log", logging.handlers.RotatingFileHandler(d / "launcher.log", maxBytes=500_000, backupCount=2, encoding="utf-8")
        except OSError: continue
    return None, logging.NullHandler()
LOG_FILE, _h = _open_log()
LOG_DIR = LOG_FILE.parent if LOG_FILE else APP_DIR
RES_DIR = Path(getattr(sys, "_MEIPASS", BASE_DIR))   # onde o PyInstaller coloca logo.png / icon.ico
def asset(name):
    for d in (BASE_DIR, RES_DIR):
        if (d / name).exists(): return str(d / name)
    return ""
log = logging.getLogger("gl"); log.setLevel(logging.INFO)
_h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s")); log.addHandler(_h)

class Bus(QObject): error = Signal(str)
BUS, _last_err = Bus(), [0.0, ""]
def log_exc(et, ev, tb):
    msg = f"{et.__name__}: {ev}"
    if msg == _last_err[1] and time.time() - _last_err[0] < 5: return
    _last_err[:] = [time.time(), msg]; log.error("Erro nao tratado", exc_info=(et, ev, tb)); BUS.error.emit(msg)
    try: sys.__excepthook__(et, ev, tb)   # tambem mostra no terminal
    except Exception: pass
sys.excepthook = log_exc
threading.excepthook = lambda a: log_exc(a.exc_type, a.exc_value, a.exc_traceback)
SGDB = "https://www.steamgriddb.com/api/v2"
PLAT_ORDER = ["Steam", "Epic", "GOG", "Amazon", "itch.io", "Ubisoft", "EA", "Battle.net", "Riot", "Xbox", "MS Store", "Hydra", "FiveM", "Minecraft", "Outros"]
SKIP_EXE = re.compile(r"unins|crash|redist|setup|helper|updater|vc_|dxsetup|eac|launcher_?crash", re.I)

# ---------------- config / estatisticas ----------------
# Configuracao: valores padrao em launcher_core/defaults.py. A gravacao e atomica, com backup (.bak) e recuperacao se o arquivo corromper.
_raw, CFG_STATUS = storage.read_json(CFG_FILE, {})
CFG, CFG_FIXES = storage.merge_defaults(DEFAULTS, _raw)
CFG_FIXES += storage.validate_config(CFG) + storage.migrate(CFG)
STATS, STATS_STATUS = storage.read_json(STATS_FILE, {})
def save_cfg(): storage.write_json(CFG_FILE, CFG, indent=2)
def save_stats(): storage.write_json(STATS_FILE, STATS)
if CFG_STATUS != "ok": log.warning("config.json: %s", CFG_STATUS)
if STATS_STATUS != "ok": log.warning("stats.json: %s", STATS_STATUS)
for _m in CFG_FIXES: log.warning("Configuracao: %s", _m)
SESSIONS = core_sessions.SessionLog(APP_DIR / "sessions.json")
if SESSIONS.status not in ("ok", "novo"): log.warning("sessions.json: %s", SESSIONS.status)
_n = SESSIONS.reconcile()
if _n: log.info("%d sessao(oes) interrompida(s) encerrada(s) pela ultima vez vista", _n)

def _config_file(name, create):
    """config/<nome> ao lado do app (facil de editar no VS Code ou Bloco de Notas); sem permissao de gravacao, usa a pasta de dados do usuario."""
    for base in (BASE_DIR, APP_DIR):
        p = base / "config" / name
        if p.exists() or create(p): return p
    return BASE_DIR / "config" / name
def _make_gamemode(p):
    ajuda = "Acoes opcionais do Game Mode. Cada acao tem: name, path (programa), args (lista de textos) e when (enter ou exit). Sem shell; so .exe, .bat, .cmd ou .lnk existentes."
    try: storage.atomic_write(p, json.dumps({"_ajuda": ajuda, "actions": []}, indent=2, ensure_ascii=False), keep_backup=False); return True
    except OSError: return False
COMMUNITY_FILE, GAMEMODE_FILE = _config_file("community.json", community.ensure_file), _config_file("gamemode.json", _make_gamemode)
def gamemode_actions():
    try: a = json.loads(GAMEMODE_FILE.read_text("utf-8")).get("actions", [])
    except (OSError, ValueError, AttributeError): return []
    return a if isinstance(a, list) else []
if CFG.get("ui_v") != 6:   # visual GSTX: o tema roxo neon vira o padrao (so uma vez; depois voce troca em Configuracoes)
    CFG["theme"], CFG["ui_v"] = "Roxo Neon", 6
    try: save_cfg()
    except OSError: pass
def st(i): return STATS.setdefault(i, {"seconds": 0, "last": 0, "launches": 0, "days": {}})
def accent(): return THEMES.get(CFG["theme"], "#4da3ff")
def fmt_time(s):
    if s <= 0: return "Nunca jogado"
    if s < 60: return "menos de 1 min"
    if s < 3600: return f"{s // 60} min"
    return f"{s // 3600} h {(s % 3600) // 60} min"
def short_time(s): return "" if s <= 0 else (f"{s // 60}m" if s < 3600 else f"{s // 3600}h{(s % 3600) // 60:02d}")

# ---------------- scanners ----------------
def gid(platform, name): return platform + "_" + hashlib.md5(name.encode()).hexdigest()[:10]
def norm_name(s): return re.sub(r"[^a-z0-9]", "", re.sub(r"[™®©]", "", s.lower()))

def db_rows(path, sql):
    """Le um banco SQLite em modo somente leitura (se estiver travado, le uma copia temporaria)."""
    def run(con):
        try: con.row_factory = sqlite3.Row; return [dict(r) for r in con.execute(sql).fetchall()]
        finally: con.close()
    try: return run(sqlite3.connect(Path(path).as_uri() + "?mode=ro", uri=True, timeout=3))
    except sqlite3.Error:
        tmp = Path(tempfile.gettempdir()) / ("gl_" + hashlib.md5(str(path).encode()).hexdigest()[:8] + ".sqlite")
        shutil.copy2(path, tmp); return run(sqlite3.connect(str(tmp)))

def reg_subkeys(root, path, view):
    try:
        import winreg
        hive = winreg.HKEY_LOCAL_MACHINE if root == "HKLM" else winreg.HKEY_CURRENT_USER
        with winreg.OpenKey(hive, path, 0, winreg.KEY_READ | view) as k:
            for i in range(winreg.QueryInfoKey(k)[0]):
                try:
                    name = winreg.EnumKey(k, i)
                    with winreg.OpenKey(k, name) as sk:
                        vals = {}
                        for j in range(winreg.QueryInfoKey(sk)[1]):
                            n, v, _ = winreg.EnumValue(sk, j); vals[n] = v
                    yield name, vals
                except OSError: pass
    except Exception: return
def reg_both(root, path):
    for view in (0x0200, 0x0100): yield from reg_subkeys(root, path, view)

def steam_root():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            return Path(winreg.QueryValueEx(k, "SteamPath")[0])
    except Exception: return None

def scan_steam():
    out, root = [], steam_root()
    if not root: return out
    libs = {root}
    vdf = root / "steamapps" / "libraryfolders.vdf"
    if vdf.exists():
        libs |= {Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', vdf.read_text("utf-8", "ignore"))}
    for lib in libs:
        for acf in (lib / "steamapps").glob("appmanifest_*.acf"):
            t = acf.read_text("utf-8", "ignore")
            a, n = re.search(r'"appid"\s+"(\d+)"', t), re.search(r'"name"\s+"([^"]+)"', t)
            d, b = re.search(r'"installdir"\s+"([^"]+)"', t), re.search(r'"buildid"\s+"(\d+)"', t)
            if a and n and not re.match(r"Steamworks|Proton|Steam Linux", n.group(1)):
                out.append(dict(id="steam_" + a.group(1), name=n.group(1), platform="Steam", steam_id=a.group(1), build=b.group(1) if b else "",
                                launch=("uri", f"steam://rungameid/{a.group(1)}"),
                                install_dir=str(lib / "steamapps" / "common" / d.group(1)) if d else ""))
    return out

def scan_epic():
    out, d = [], Path(os.environ.get("PROGRAMDATA", "C:/ProgramData")) / "Epic/EpicGamesLauncher/Data/Manifests"
    for f in d.glob("*.item") if d.exists() else []:
        try:
            j = json.loads(f.read_text("utf-8", "ignore"))
            ns, cid, app = j["CatalogNamespace"], j["CatalogItemId"], j["AppName"]
            out.append(dict(id=gid("epic", j["DisplayName"]), name=j["DisplayName"], platform="Epic", install_dir=j.get("InstallLocation", ""),
                            launch=("uri", f"com.epicgames.launcher://apps/{ns}%3A{cid}%3A{app}?action=launch&silent=true")))
        except Exception: pass
    return out

EXES, LIB_FILE = {}, APP_DIR / "library.json"
def load_library():
    try: j = json.loads(LIB_FILE.read_text("utf-8")); EXES.update(j.get("exes", {})); return j.get("games", [])
    except Exception: return []
def save_library(games):
    try: LIB_FILE.write_text(json.dumps({"games": games, "exes": EXES}), "utf-8")
    except Exception as e: log.warning("save_library: %s", e)

def best_exe(folder: Path):
    k = str(folder)
    if k in EXES and os.path.exists(EXES[k]): return Path(EXES[k])
    try: exes = [e for e in folder.rglob("*.exe") if not SKIP_EXE.search(e.name)]
    except OSError: return None
    if not exes: return None
    best = max(exes, key=lambda e: e.stat().st_size); EXES[k] = str(best); return best

def scan_folders(root: Path, platform):
    out = []
    if not root.exists(): return out
    for sub in sorted(p for p in root.iterdir() if p.is_dir()):
        exe = best_exe(sub / "Content" if (sub / "Content").exists() else sub)
        if exe: out.append(dict(id=gid(platform.lower(), sub.name), name=sub.name, platform=platform, launch=("exe", str(exe)), install_dir=str(sub)))
    return out

def scan_xbox():
    out = []
    for l in string.ascii_uppercase: out += scan_folders(Path(f"{l}:/XboxGames"), "Xbox")
    return out

def scan_gog():
    out = []
    for _, v in reg_both("HKLM", r"SOFTWARE\GOG.com\Games"):
        n, exe = v.get("gameName"), v.get("exe")
        if n and exe and os.path.exists(exe):
            out.append(dict(id=gid("gog", n), name=n, platform="GOG", launch=("exe", exe), install_dir=v.get("path") or str(Path(exe).parent)))
    return out

def scan_ubisoft():
    out = []
    for key, v in reg_both("HKLM", r"SOFTWARE\Ubisoft\Launcher\Installs"):
        d = v.get("InstallDir")
        if d and os.path.exists(d):
            n = Path(os.path.normpath(d)).name
            out.append(dict(id=gid("ubisoft", n), name=n, platform="Ubisoft", install_dir=os.path.normpath(d), launch=("uri", f"uplay://launch/{key}/0")))
    return out

def scan_ea():
    out = scan_folders(Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "EA Games", "EA")
    for _, v in reg_both("HKLM", r"SOFTWARE\EA Games"):
        d = v.get("Install Dir")
        if d and os.path.exists(d):
            exe, n = best_exe(Path(d)), Path(os.path.normpath(d)).name
            if exe: out.append(dict(id=gid("ea", n), name=n, platform="EA", launch=("exe", str(exe)), install_dir=os.path.normpath(d)))
    return out

def scan_battlenet():
    out = []
    for _, v in reg_both("HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"):
        loc, nm = v.get("InstallLocation"), str(v.get("DisplayName", ""))
        if str(v.get("Publisher", "")).startswith("Blizzard") and loc and "Battle.net" not in nm and os.path.isdir(loc):
            exe = best_exe(Path(loc))
            if exe: out.append(dict(id=gid("battle.net", nm), name=nm, platform="Battle.net", launch=("exe", str(exe)), install_dir=loc))
    return out

RIOT_NAMES = {"valorant": "VALORANT", "league_of_legends": "League of Legends", "bacon": "Legends of Runeterra"}
def scan_amazon():
    out, db = [], Path(os.environ.get("LOCALAPPDATA", "")) / "Amazon Games" / "Data" / "Games" / "Sql" / "GameInstallInfo.sqlite"
    if db.exists():
        try:
            for t in [r["name"] for r in db_rows(db, "SELECT name FROM sqlite_master WHERE type='table'")]:
                rows = db_rows(db, f'SELECT * FROM "{t}"')
                if not rows or "ProductTitle" not in rows[0]: continue
                for r in rows:
                    title, pid, d, inst = r.get("ProductTitle"), r.get("Id"), r.get("InstallDirectory") or "", r.get("Installed")
                    if not (title and pid and d and os.path.isdir(d)) or (inst is not None and not inst): continue
                    g = dict(id=gid("amazon", title), name=title, platform="Amazon", install_dir=os.path.normpath(d), launch=("uri", f"amazon-games://play/{pid}"))
                    if r.get("ProductIconUrl"): g["cover_url"] = r["ProductIconUrl"]
                    out.append(g)
        except Exception as e: log.warning("Amazon Games (banco): %s", e)
    if not out:
        for l in string.ascii_uppercase: out += scan_folders(Path(f"{l}:/Amazon Games/Library"), "Amazon")
    return out

def scan_itch():
    out, base = [], Path(os.environ.get("APPDATA", "")) / "itch"
    db = base / "db" / "butler.db"
    if db.exists():
        try:
            rows = db_rows(db, "SELECT c.install_folder_name AS folder, c.verdict AS verdict, g.title AS title, g.cover_url AS cover FROM caves c LEFT JOIN games g ON g.id = c.game_id")
            for r in rows:
                try: v = json.loads(r.get("verdict") or "{}")
                except ValueError: v = {}
                bp = v.get("basePath")
                folder = Path(bp) if bp else (base / "apps" / r["folder"] if r.get("folder") else None)
                if not folder or not folder.is_dir(): continue
                exe = next((Path(bp) / c["path"] for c in (v.get("candidates") or []) if bp and str(c.get("path", "")).lower().endswith(".exe") and (Path(bp) / c["path"]).exists()), None) or best_exe(folder)
                name = r.get("title") or folder.name
                if exe:
                    g = dict(id=gid("itch", name), name=name, platform="itch.io", launch=("exe", str(exe)), install_dir=str(folder))
                    if r.get("cover"): g["cover_url"] = r["cover"]
                    out.append(g)
        except Exception as e: log.warning("itch.io (butler.db): %s", e)
    return out or scan_folders(base / "apps", "itch.io")

MS_CACHE = APP_DIR / "msstore.json"
MS_KNOWN = re.compile(r"minecraft|solitaire|forza|halo|gears|ageof|seaofthieves|flightsim|roblox|mahjong|minesweeper|candycrush|asphalt|starfield|grounded|hellblade", re.I)
MS_SKIP = re.compile(r"^(Windows\.|MicrosoftWindows\.|Microsoft\.(Windows|UI\.|NET|VCLibs|Services|Xbox|GamingApp|GamingServices|DesktopAppInstaller|Store|Win32WebViewHost|Paint|People|Office|Todos|Bing|Zune|Edge|OneDrive|ScreenSketch|YourPhone|PowerAutomate|Copilot|549981C3F5F10|MSPaint|StorePurchaseApp|WindowsTerminal|Whiteboard|Clipchamp)|NVIDIA|Realtek|DolbyLaboratories|Clipchamp|AD2F1837|MicrosoftTeams|MSTeams)", re.I)
def pretty_pkg(n): return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", n.split(".")[-1])

def ms_list_packages():
    ps = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8;$o=@();"
          "Get-AppxPackage | Where-Object { -not $_.IsFramework -and -not $_.IsResourcePackage -and $_.SignatureKind -eq 'Store' -and $_.InstallLocation } | ForEach-Object {"
          " try { $m=Get-AppxPackageManifest $_; $a=@($m.Package.Applications.Application)[0]; $x=$m.OuterXml;"
          " $o+=[pscustomobject]@{n=$_.Name;f=$_.PackageFamilyName;l=$_.InstallLocation;d=[string]$m.Package.Properties.DisplayName;a=[string]$a.Id;g=[bool]($x -match 'xbl|xboxlive|gamingservices|gameBar')} } catch {} };"
          "$o | ConvertTo-Json -Compress")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90, creationflags=0x08000000)
    j = json.loads(r.stdout) if r.stdout.strip() else []
    return [j] if isinstance(j, dict) else (j or [])

def msstore_cached():
    try: return json.loads(MS_CACHE.read_text("utf-8")).get("items", [])
    except Exception: return []

def msstore_candidates(force=False):
    """Apps da Microsoft Store que podem ser jogos (lista em cache por 6 h; g=True quando parece jogo)."""
    try:
        c = json.loads(MS_CACHE.read_text("utf-8"))
        if not force and time.time() - c.get("t", 0) < 6 * 3600: return c.get("items", [])
    except Exception: c = {}
    try:
        items = []
        for p in ms_list_packages():
            n, f, a = p.get("n") or "", p.get("f"), p.get("a")
            if not (n and f and a) or MS_SKIP.search(n): continue
            disp = p.get("d") or ""
            if not disp or disp.startswith("ms-resource:"): disp = pretty_pkg(n)
            items.append(dict(n=n, f=f, l=p.get("l") or "", a=a, d=disp, g=bool(p.get("g")) or bool(MS_KNOWN.search(n))))
        MS_CACHE.write_text(json.dumps({"t": time.time(), "items": items}), "utf-8"); return items
    except Exception: log.exception("Microsoft Store: falha ao listar apps"); return c.get("items", [])

def scan_msstore():
    inc, exc, out = set(CFG["msstore_include"]), set(CFG["msstore_exclude"]), []
    items = msstore_candidates()
    for it in items:
        if it["f"] in inc or (it["g"] and it["f"] not in exc):
            out.append(dict(id=gid("msstore", it["f"]), name=it["d"], platform="MS Store", install_dir=it["l"], launch=("uri", f"shell:AppsFolder\\{it['f']}!{it['a']}")))
    log.info("msstore: %d apps candidatos, %d marcados como jogo", len(items), len(out)); return out

def scan_riot():
    out, pd, rc = [], Path(os.environ.get("PROGRAMDATA", "C:/ProgramData")) / "Riot Games", None
    try:
        j = json.loads((pd / "RiotClientInstalls.json").read_text("utf-8"))
        rc = j.get("rc_default") or j.get("rc_live") or j.get("rc_beta")
    except Exception: pass
    if not rc or not os.path.exists(rc): rc = r"C:\Riot Games\Riot Client\RiotClientServices.exe"
    meta = pd / "Metadata"
    if not os.path.exists(rc) or not meta.is_dir(): return out
    for d in meta.iterdir():
        prod, _, line = d.name.partition(".")
        if prod not in RIOT_NAMES or line != "live": continue
        inst = ""
        for y in d.glob("*.product_settings.yaml"):
            m = re.search(r'product_install_full_path:\s*"?([^"\r\n]+)"?', y.read_text("utf-8", "ignore"))
            if m: inst = os.path.normpath(m.group(1).strip()); break
        if inst and not os.path.isdir(inst): continue
        out.append(dict(id=gid("riot", prod), name=RIOT_NAMES[prod], platform="Riot", install_dir=inst or str(Path("C:/Riot Games") / RIOT_NAMES[prod]),
                        launch=("cmd", [rc, f"--launch-product={prod}", f"--launch-patchline={line}"])))
    return out

def scan_fivem():
    d = Path(os.environ.get("LOCALAPPDATA", "")) / "FiveM"
    return [dict(id="fivem_app", name="FiveM", platform="FiveM", launch=("exe", str(d / "FiveM.exe")), install_dir=str(d))] if (d / "FiveM.exe").exists() else []

def mc_roots():
    h = Path.home()
    return [h / "curseforge" / "minecraft" / "Instances", h / "Documents" / "curseforge" / "minecraft" / "Instances",
            h / "Documents" / "Curse" / "Minecraft" / "Instances"] + [Path(p) for p in CFG["minecraft_dirs"]]

def _g(d, *ks):
    for k in ks: d = d.get(k) if isinstance(d, dict) else None
    return d

def scan_minecraft():
    out = []
    for root in mc_roots():
        if not root.is_dir(): continue
        for inst in sorted(p for p in root.iterdir() if p.is_dir()):
            f = inst / "minecraftinstance.json"
            if not f.exists(): continue
            try: j = json.loads(f.read_text("utf-8", "ignore"))
            except Exception as e: log.warning("minecraftinstance.json de %s: %s", inst.name, e); j = {}
            addons = j.get("installedAddons"); mods = f"{len(addons)} mods" if isinstance(addons, list) else ""
            info = "  •  ".join(x for x in (f"Minecraft {j.get('gameVersion', '?')}", _g(j, "baseModLoader", "name") or "", mods) if x)
            out.append(dict(id=gid("minecraft", str(inst)), name=j.get("name") or inst.name, platform="Minecraft", info=info, launch=("mc", str(inst)),
                            install_dir=str(inst), track_cmd=True, mc_dir=str(inst),
                            cover_url=_g(j, "installedModpack", "thumbnailUrl") or _g(j, "manifest", "thumbnailUrl")))
    return out

def nbt_read(b):
    if b[:2] == b"\x1f\x8b": b = gzip.decompress(b)
    pos = 0
    def u(fmt, n):
        nonlocal pos
        v = struct.unpack_from(fmt, b, pos)[0]; pos += n; return v
    def string():
        nonlocal pos
        n = u(">H", 2); s = b[pos:pos + n].decode("utf-8", "replace"); pos += n; return s
    def payload(t):
        nonlocal pos
        if t == 1: return u(">b", 1)
        if t == 2: return u(">h", 2)
        if t == 3: return u(">i", 4)
        if t == 4: return u(">q", 8)
        if t == 5: return u(">f", 4)
        if t == 6: return u(">d", 8)
        if t == 7: n = u(">i", 4); pos += n; return None
        if t == 8: return string()
        if t == 9:
            it, n = u(">b", 1), u(">i", 4); return [payload(it) for _ in range(n)]
        if t == 10:
            d = {}
            while True:
                tt = u(">b", 1)
                if tt == 0: return d
                k = string(); d[k] = payload(tt)
        if t == 11: n = u(">i", 4); pos += 4 * n; return None
        if t == 12: n = u(">i", 4); pos += 8 * n; return None
        raise ValueError(f"tag NBT desconhecida: {t}")
    t = u(">b", 1); string(); return payload(t)

def mc_servers():
    """Servidores de Minecraft: servers.dat (lista salva) + logs (conexoes reais) do .minecraft e das instancias do CurseForge."""
    found = {}
    def add(addr, name, d, joins=0):
        e = found.setdefault(addr.lower(), dict(name=name or addr, addr=addr, joins=0, where=set()))
        e["joins"] += joins; e["where"].add(d.name)
        if name and e["name"] == e["addr"]: e["name"] = name
    dirs = [Path(os.environ.get("APPDATA", "")) / ".minecraft"] + [Path(g["mc_dir"]) for g in scan_minecraft()]
    for d in dirs:
        f = d / "servers.dat"
        if f.exists():
            try:
                for s in nbt_read(f.read_bytes()).get("servers") or []:
                    if isinstance(s, dict) and s.get("ip"): add(s["ip"], s.get("name"), d)
            except Exception as e: log.warning("servers.dat de %s: %s", d.name, e)
        logs = d / "logs"
        if logs.is_dir():
            try: files = sorted(logs.glob("*.log*"), key=lambda p: p.stat().st_mtime, reverse=True)[:15]
            except OSError: files = []
            for lf in files:
                try:
                    raw = lf.read_bytes(); raw = gzip.decompress(raw) if lf.suffix == ".gz" else raw
                    for ip, port in re.findall(r"Connecting to ([\w.\-]+), (\d+)", raw.decode("utf-8", "ignore")):
                        add(ip if port == "25565" else f"{ip}:{port}", None, d, 1)
                except Exception: pass
    res = [dict(name=e["name"], addr=e["addr"], joins=e["joins"], where=", ".join(sorted(e["where"]))) for e in found.values()]
    return sorted(res, key=lambda e: (-e["joins"], e["name"].lower()))

def curseforge_exe():
    la, pf = os.environ.get("LOCALAPPDATA", ""), os.environ.get("ProgramFiles", "")
    for p in (Path(la) / "Programs" / "CurseForge Windows" / "CurseForge.exe", Path(pf) / "CurseForge Windows" / "CurseForge.exe", Path(la) / "CurseForge" / "CurseForge.exe"):
        if p.exists(): return str(p)
    return None

def fivem_addr(a):
    a = re.sub(r"^connect\s+", "", a.strip(), flags=re.I); a = re.sub(r"^https?://", "", a, flags=re.I).rstrip("/")
    m = re.search(r"servers\.fivem\.net/servers/detail/(\w+)", a)
    return "cfx.re/join/" + m.group(1) if m else a

def scan_manual():
    return [dict(id=m["id"], name=m["name"], platform="Outros", manual=True, launch=("exe", m["exe"]),
                 install_dir=str(Path(m["exe"]).parent)) for m in CFG["manual_games"] if m.get("exe")]

def scan_all():
    games = []
    fns = [scan_steam, scan_epic, scan_gog, scan_ubisoft, scan_ea, scan_battlenet, scan_riot, scan_xbox, scan_fivem, scan_minecraft]
    fns += [f for f, k in ((scan_amazon, "scan_amazon"), (scan_itch, "scan_itch"), (scan_msstore, "scan_msstore")) if CFG[k]] + [scan_manual]
    for fn in fns:
        t0 = time.time()
        try: r = fn(); games += r; log.info("scan %s: %d jogos em %.2fs", fn.__name__, len(r), time.time() - t0)
        except Exception: log.exception("Falha em %s", fn.__name__)
    for f in CFG["hydra_folders"]: games += scan_folders(Path(f), "Hydra")
    for f in CFG["extra_folders"]: games += scan_folders(Path(f), "Outros")
    xb = {norm_name(g["name"]) for g in games if g["platform"] == "Xbox"}
    games = [g for g in games if not (g["platform"] == "MS Store" and norm_name(g["name"]) in xb)]
    seen, uniq = set(), []
    for g in games:
        if g["id"] not in seen: seen.add(g["id"]); uniq.append(g)
    return uniq

# ---------------- metadata (SteamGridDB -> Steam) ----------------
def gdir(g): p = CACHE / g["id"]; p.mkdir(exist_ok=True); return p
def cover_path(g):
    c = COVERS / f"{g['id']}.img"
    if c.exists(): return c
    c = gdir(g) / "cover.jpg"
    return c if c.exists() else None
def bg_path(g):
    c = COVERS / f"{g['id']}_bg.img"
    if c.exists(): return c
    c = gdir(g) / "bg.jpg"
    return c if c.exists() else None
def read_meta(g):
    try: return json.loads((gdir(g) / "meta.json").read_text("utf-8"))
    except Exception: return {}
def get_json(url, headers=None):
    r = requests.get(url, headers=headers, timeout=15); r.raise_for_status(); return r.json()
GAME = {"paused": False, "reduced": False}   # estado temporario do Game Mode
HTTP = requests.Session(); HTTP.headers["User-Agent"] = "GSTX-Launcher/" + VERSION
DM = downloads.DownloadManager(HTTP, max_workers=3, offline=lambda: CFG["offline"], paused=lambda: GAME["paused"])   # fila de capas/imagens (nao baixa jogos)
def download(url, path): DM.fetch(url, path)
def sgdb_get(path):
    return get_json(SGDB + path, {"Authorization": f"Bearer {CFG['steamgriddb_key']}"}).get("data") or []
def steam_search(name):
    r = requests.get("https://store.steampowered.com/api/storesearch/", params={"term": name, "cc": "br", "l": "pt"}, timeout=15)
    items = r.json().get("items") or []
    return str(items[0]["id"]) if items else None

NO_STEAM, NO_SGDB, NO_IGDB = {"Riot", "FiveM", "Minecraft", "itch.io"}, {"Minecraft"}, {"Minecraft", "FiveM"}

# ---- provedores de metadados: launcher_core/providers.py (IGDB, RAWG) e busca de trailer no YouTube ----
_PROV, _PROV_WARNED = {}, set()
def provider(name):
    keys = {"igdb": (CFG["igdb_id"], CFG["igdb_secret"]), "rawg": (CFG["rawg_key"],), "youtube": (CFG["youtube_key"],)}[name]
    cls = {"igdb": providers.IgdbProvider, "rawg": providers.RawgProvider, "youtube": providers.YoutubeProvider}[name]
    c = _PROV.get(name)
    if not c or c[0] != keys: c = _PROV[name] = (keys, cls(HTTP, *keys))
    return c[1]
def active_providers(): return [p for p in ((provider("igdb") if CFG["use_igdb"] else None), (provider("rawg") if CFG["use_rawg"] else None)) if p and p.configured()]
def youtube_on(): return bool(CFG["use_youtube"] and provider("youtube").configured())
def _warn_provider(name, e):
    log.warning("%s: %s", name.upper(), e)
    if e.kind in ("auth", "rate") and (name, e.kind) not in _PROV_WARNED:
        _PROV_WARNED.add((name, e.kind)); BUS.error.emit(f"{name.upper()}: {e} Confira em Configurações > Lojas e metadados.")
def _look_of(meta):
    look = dict(meta.get("lookup") or {})
    if meta.get("igdb_done") and "igdb" not in look: look["igdb"] = {"t": meta.get("fetched", 0) or time.time(), "ok": True}   # dado de versoes antigas
    return look
def _lookup_due(look, name):
    last = look.get(name)
    return not last or time.time() - last["t"] > (14 * 86400 if last.get("ok") else 86400)   # consulta feita: nao repete por 14 dias (falha: tenta em 24 h)
def missing_data(meta, d): return dict(cover=not (d / "cover.jpg").exists(), bg=not (d / "bg.jpg").exists(), desc=not meta.get("desc"), trailer=not meta.get("trailer") and not meta.get("yt"))
def needs_lookup(g, meta, d):
    if g["platform"] in NO_IGDB or CFG["offline"] or GAME["paused"]: return False
    miss, look = missing_data(meta, d), _look_of(meta)
    if not any(miss.values()): return False
    if any(_lookup_due(look, p.name) for p in active_providers()): return True
    return bool(miss["trailer"] and youtube_on() and _lookup_due(look, "youtube"))
def _grab(url, dest, g, what):
    try: download(url, dest)
    except Exception as e: log.warning("%s de %s: %s", what, g["name"], e)
def provider_fill(g, meta, d):
    """Completa o que faltou (capa, fundo, descricao, generos, data, trailer) com IGDB e RAWG na ordem; depois procura o trailer no YouTube. Cada consulta fica registrada em meta['lookup']."""
    look = meta["lookup"] = _look_of(meta); name = re.sub(r"\s*[\(\[].*?[\)\]]", "", re.sub(r"[™®©]", "", g["name"])).strip() or g["name"]
    for p in active_providers():
        miss = missing_data(meta, d)
        if not any(miss.values()): break
        if not _lookup_due(look, p.name): continue
        try: info = p.lookup(name)
        except providers.ProviderError as e:
            look[p.name] = {"t": time.time(), "ok": False, "err": e.kind}; _warn_provider(p.name, e)
            if e.kind in ("network", "rate", "auth"): break
            continue
        look[p.name] = {"t": time.time(), "ok": True, "found": bool(info)}
        if not info: log.info("%s: sem correspondencia confiavel para %s", p.name.upper(), g["name"]); continue
        if miss["cover"] and info.cover_url: _grab(info.cover_url, d / "cover.jpg", g, "capa")
        if miss["bg"] and info.art_url: _grab(info.art_url, d / "bg.jpg", g, "fundo")
        if miss["desc"] and info.summary: meta["desc"], meta["desc_src"] = info.summary, p.name
        if not meta.get("genres") and info.genres: meta["genres"] = ", ".join(info.genres)
        if not meta.get("release") and info.released: meta["release"] = info.released
        if miss["trailer"] and info.video_ids: meta["yt"], meta["yt_src"] = info.video_ids[0], p.name
        log.info("%s: dados de %s preenchidos (%s)", p.name.upper(), g["name"], info.name)
    if missing_data(meta, d)["trailer"] and youtube_on() and _lookup_due(look, "youtube"):
        try:
            r = provider("youtube").find_trailer(name); look["youtube"] = {"t": time.time(), "ok": True, "found": bool(r)}
            if r: meta["yt"], meta["yt_title"], meta["yt_channel"], meta["yt_src"] = r[0], r[1], r[2], "youtube"; log.info("YouTube: trailer de %s = “%s” (%s)", g["name"], r[1], r[2])
            else: log.info("YouTube: nenhum trailer confiavel para %s", g["name"])
        except providers.ProviderError as e: look["youtube"] = {"t": time.time(), "ok": False, "err": e.kind}; _warn_provider("youtube", e)

def fetch_assets(g):
    d, meta, key = gdir(g), read_meta(g), CFG["steamgriddb_key"]
    if CFG["offline"] or GAME["paused"]: return meta
    ig = needs_lookup(g, meta, d)
    if meta.get("fetched", 0) > time.time() - 7 * 86400 and (not key or meta.get("sgdb_done") or g["platform"] in NO_SGDB) and cover_path(g) and not ig: return meta
    if g.get("cover_url") and not (d / "cover.jpg").exists():
        try: download(g["cover_url"], d / "cover.jpg")
        except Exception as e: log.warning("cover_url de %s: %s", g["name"], e)
    sid = g.get("steam_id") or meta.get("steam_id")
    if not sid and "steam_id" not in meta and g["platform"] not in NO_STEAM:
        try: sid = steam_search(g["name"]); meta["steam_id"] = sid
        except Exception as e: log.warning("steam_search de %s: %s", g["name"], e)
    elif sid: meta["steam_id"] = sid
    if key and not meta.get("sgdb_done") and g["platform"] not in NO_SGDB:
        try:
            sg_id = meta.get("sgdb_id") or (sgdb_get("/search/autocomplete/" + requests.utils.quote(g["name"])) or [{}])[0].get("id")
            meta["sgdb_id"] = sg_id
            if sg_id and not (d / "cover.jpg").exists():
                grids = sgdb_get(f"/grids/game/{sg_id}?dimensions=600x900&types=static")
                if grids: download(grids[0]["url"], d / "cover.jpg")
            if sg_id and not (d / "bg.jpg").exists():
                heroes = sgdb_get(f"/heroes/game/{sg_id}")
                if heroes: download(heroes[0]["url"], d / "bg.jpg")
            meta["sgdb_done"] = True
        except Exception as e: log.warning("SteamGridDB para %s: %s", g["name"], e)
    if sid:
        try:
            if not (d / "cover.jpg").exists():
                try: download(f"https://cdn.akamai.steamstatic.com/steam/apps/{sid}/library_600x900.jpg", d / "cover.jpg")
                except Exception: pass
            if "trailer" not in meta or "desc" not in meta or not (d / "bg.jpg").exists():
                det = get_json(f"https://store.steampowered.com/api/appdetails?appids={sid}&l=brazilian")[sid].get("data", {})
                if not (d / "cover.jpg").exists() and det.get("header_image"): download(det["header_image"], d / "cover.jpg")
                if not (d / "bg.jpg").exists() and det.get("background_raw"): download(det["background_raw"], d / "bg.jpg")
                mv = (det.get("movies") or [{}])[0].get("mp4", {})
                meta["trailer"] = mv.get("max") or mv.get("480") or ""
                meta["desc"] = det.get("short_description", "")
                meta["genres"] = ", ".join(x["description"] for x in det.get("genres", []))
                meta["release"] = (det.get("release_date") or {}).get("date", "")
        except Exception as e: log.warning("Steam appdetails de %s: %s", g["name"], e)
    if needs_lookup(g, meta, d):
        try: provider_fill(g, meta, d)
        except Exception as e: log.warning("Provedores para %s: %s", g["name"], e)
    meta["fetched"] = int(time.time()); storage.write_json(d / "meta.json", meta)
    return meta

YT_STATE = {"info": None, "warned": False}
def js_runtime():
    """Procura um executor de JavaScript para o yt-dlp (Deno 2.3+ ou Node 22+). Devolve (nome, caminho) ou None."""
    if YT_STATE["info"] is None:
        found = None
        dn = shutil.which("deno")
        if dn: found = ("deno", dn)
        else:
            nd = shutil.which("node")
            if nd:
                try:
                    v = subprocess.run([nd, "--version"], capture_output=True, text=True, timeout=10, creationflags=0x08000000).stdout.strip().lstrip("v")
                    if int(v.split(".")[0]) >= 22: found = ("node", nd)
                    else: log.warning("Node.js %s e antigo demais para o yt-dlp (precisa do 22 ou mais novo)", v)
                except Exception as e: log.warning("nao consegui ver a versao do Node.js: %s", e)
        YT_STATE["info"] = found or ()
        try:
            import yt_dlp.version as yv; ver = yv.__version__
        except Exception: ver = "nao instalado"
        log.info("Trailers do YouTube: yt-dlp %s, executor JavaScript: %s", ver, found[0] + " (" + found[1] + ")" if found else "NENHUM (instale o Deno ou o Node.js 22+)")
    return YT_STATE["info"] or None

def yt_warn(msg):
    if not YT_STATE["warned"]: YT_STATE["warned"] = True; BUS.error.emit(msg)

def yt_download(vid, d):
    import yt_dlp   # opcional: pip install -U "yt-dlp[default]"
    rt = js_runtime()
    base = {"format": "bv*[vcodec^=avc1][height<=720]+ba[ext=m4a]/b[ext=mp4][height<=720]/bv*[vcodec^=avc1][height<=720]/b[height<=720]/b", "merge_output_format": "mp4",
            "outtmpl": str(d / "trailer.%(ext)s"), "quiet": True, "no_warnings": True, "noplaylist": True, "socket_timeout": 20, "match_filter": yt_dlp.utils.match_filter_func("duration < 420")}
    extra = {"js_runtimes": {rt[0]: {}}} if rt else {}
    try:
        import yt_dlp_ejs  # noqa: F401  (scripts que resolvem os desafios do YouTube)
    except ImportError: extra["remote_components"] = ["ejs:github"]
    for opts in (extra, {}):
        try:
            with yt_dlp.YoutubeDL({**base, **opts}) as y: y.download(["https://www.youtube.com/watch?v=" + vid])
            return
        except (TypeError, ValueError, KeyError, AttributeError) as e:
            if not opts: raise
            log.warning("opcoes do yt-dlp nao aceitas (%s); tentando sem elas", e)

def fetch_trailer(g):
    d = gdir(g); mp4 = d / "trailer.mp4"
    if mp4.exists(): return str(mp4)
    if CFG["offline"] or GAME["paused"]: return ""
    meta = read_meta(g); url = meta.get("trailer")
    if url:
        try: download(url, mp4); return str(mp4)
        except Exception: mp4.unlink(missing_ok=True)
    elif meta.get("yt") and (not meta.get("yt_failed") or meta["yt_failed"] is True or time.time() - meta["yt_failed"] > 86400):   # trailer do IGDB (YouTube); tenta de novo depois de 24 h
        try:
            import yt_dlp  # noqa: F401
        except ImportError: yt_warn("Trailers do IGDB precisam do yt-dlp: rode  pip install -U \"yt-dlp[default]\""); return ""
        if not js_runtime(): yt_warn("Trailers do YouTube precisam do Deno ou do Node.js 22+ instalado (veja o log)."); return ""
        try:
            yt_download(meta["yt"], d)
            if mp4.exists(): return str(mp4)
            raise RuntimeError("o yt-dlp nao gerou trailer.mp4")
        except Exception as e:
            log.warning("trailer YouTube de %s: %s", g["name"], e)
            for f in d.glob("trailer.*"): f.unlink(missing_ok=True)
            if "not available" in str(e) or "JavaScript" in str(e): yt_warn("YouTube recusou o formato do trailer. Atualize: pip install -U \"yt-dlp[default]\"  (e confira o Deno/Node).")
            meta["yt_failed"] = int(time.time()); (d / "meta.json").write_text(json.dumps(meta), "utf-8")
    return ""

# ---------------- threads / tempo de jogo ----------------
class Sig(QObject): done = Signal(object)
class Job(QRunnable):
    def __init__(self, fn, cb):
        super().__init__(); self.fn, self.s = fn, Sig(); self.s.done.connect(cb)
    def run(self):
        try: self.s.done.emit(self.fn())
        except Exception: log.exception("Erro em tarefa de segundo plano"); self.s.done.emit(None)
POOL = QThreadPool(); POOL.setMaxThreadCount(4)

class Tracker(QObject):
    tick, ended = Signal(str, int), Signal(str, bool)
    def watch(self, g): threading.Thread(target=self._run, args=(g,), daemon=True).start()
    def _run(self, g):
        seen = False
        try: seen = self._loop(g)
        finally: self.ended.emit(g["id"], seen)
    def _loop(self, g):
        try: import psutil
        except Exception: return False
        d = os.path.normcase(os.path.normpath(g.get("install_dir") or ""))
        if not d or d == ".": return False
        seen, last, start = False, 0, time.time()
        while True:
            running, tc = False, g.get("track_cmd")
            for p in psutil.process_iter(["exe", "name", "cmdline"] if tc else ["exe"]):
                if tc:
                    if "java" in (p.info.get("name") or "").lower() and d in os.path.normcase(" ".join(p.info.get("cmdline") or [])): running = True; break
                    continue
                e = p.info.get("exe")
                if e and os.path.normcase(e).startswith(d): running = True; break
            now = time.time()
            if running: seen, last = True, now; self.tick.emit(g["id"], 5)
            elif seen and now - last > 20: return True
            elif not seen and now - start > 180: return False
            time.sleep(5)

_SYS_ANIM = [0.0, True]
def system_animations():
    """False se o Windows estiver com 'mostrar animacoes' desligado (Acessibilidade). Consulta no maximo a cada 5 s."""
    if time.time() - _SYS_ANIM[0] > 5:
        _SYS_ANIM[0] = time.time()
        if sys.platform == "win32":
            try: import ctypes; v = ctypes.c_int(1); ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(v), 0); _SYS_ANIM[1] = bool(v.value)   # SPI_GETCLIENTAREAANIMATION
            except Exception: _SYS_ANIM[1] = True
    return _SYS_ANIM[1]
def motion_scale():
    """0 = sem animacao, 0.5 = reduzida, 1 = normal. Game Mode e a preferencia de acessibilidade do Windows tambem desligam."""
    if GAME["reduced"] or CFG["animations"] == "Desligada" or not system_animations(): return 0.0
    return 0.5 if CFG["animations"] == "Reduzida" else 1.0

def fade(fx, a, b, ms):
    old = getattr(fx, "_anim", None)
    if old: old.stop()
    k = motion_scale()
    if k == 0: fx.setOpacity(b); fx._anim = None; return None
    an = QPropertyAnimation(fx, b"opacity", fx); an.setDuration(max(1, int(ms * k))); an.setStartValue(a); an.setEndValue(b)
    an.setEasingCurve(QEasingCurve.OutCubic); fx._anim = an; an.start(); return an

# ---------------- overlay para OBS (servidor local) ----------------
STATE, NOW_COVER = {"json": b'{"playing": false}'}, [None]
OVERLAY_HTML = """<!doctype html><meta charset="utf-8"><title>Jogando agora</title>
<style>html,body{margin:0;background:transparent;font-family:'Segoe UI',sans-serif;overflow:hidden}
#c{position:absolute;left:24px;bottom:24px;display:flex;gap:16px;align-items:center;padding:12px 26px 12px 12px;border-radius:16px;
background:rgba(10,14,22,.85);border-left:5px solid __ACCENT__;color:#fff;opacity:0;transform:translateY(24px);transition:all .55s}
#c.on{opacity:1;transform:none}img{width:72px;height:108px;object-fit:cover;border-radius:10px;background:#1d1535}
.k{font-size:12px;letter-spacing:2px;color:__ACCENT__;text-transform:uppercase;font-weight:700}.n{font-size:28px;font-weight:700}.t{font-size:15px;color:#b8c2d4}</style>
<div id="c"><img id="i"><div><div class="k">Jogando agora</div><div class="n" id="n"></div><div class="t" id="t"></div></div></div>
<script>let v=-1;const $=x=>document.getElementById(x);
function fmt(s){if(!s)return'Iniciando...';const m=Math.floor(s/60);return m<1?'agora mesmo':m<60?m+' min':Math.floor(m/60)+' h '+(m%60)+' min'}
async function tick(){try{const r=await(await fetch('/nowplaying.json',{cache:'no-store'})).json();
if(r.playing){if(r.ver!==v){v=r.ver;$('i').src='/cover?v='+r.ver}$('n').textContent=r.name;$('t').textContent=r.platform+' \\u2022 '+fmt(r.session);$('c').classList.add('on')}
else $('c').classList.remove('on')}catch(e){}}
setInterval(tick,2000);tick();</script>"""

def img_type(b): return "image/png" if b[:4] == b"\x89PNG" else "image/webp" if b[:4] == b"RIFF" else "image/jpeg"
class OverlayHandler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def reply(self, code, ctype, data):
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        p = self.path.split("?")[0]
        if p in ("/", "/overlay"): self.reply(200, "text/html; charset=utf-8", OVERLAY_HTML.replace("__ACCENT__", accent()).encode())
        elif p == "/nowplaying.json": self.reply(200, "application/json", STATE["json"])
        elif p == "/cover" and NOW_COVER[0] and os.path.exists(NOW_COVER[0]):
            b = Path(NOW_COVER[0]).read_bytes(); self.reply(200, img_type(b), b)
        else: self.reply(404, "text/plain", b"not found")
def start_overlay(port):
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", port), OverlayHandler)
        threading.Thread(target=srv.serve_forever, daemon=True).start(); return srv
    except OSError: return None

# ---------------- sons / icone ----------------
def make_wav(path, notes, vol=0.45):
    sr, frames = 44100, bytearray()
    for f, d in notes:
        n = int(sr * d)
        for i in range(n): frames += struct.pack("<h", int(math.sin(2 * math.pi * f * i / sr) * (1 - i / n) ** 2 * vol * 32767))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(bytes(frames))

class Sounds:
    NOTES = {"move": [(880, .045)], "select": [(660, .06), (990, .09)], "back": [(520, .06), (390, .1)], "fav": [(660, .05), (880, .05), (1175, .1)]}
    def __init__(self):
        self.fx, d = {}, APP_DIR / "sounds"; d.mkdir(exist_ok=True)
        for name, notes in self.NOTES.items():
            p = d / f"{name}.wav"
            if not p.exists(): make_wav(p, notes)
            e = QSoundEffect(); e.setSource(QUrl.fromLocalFile(str(p))); self.fx[name] = e
    def play(self, name):
        if CFG["sounds"] and name in self.fx: e = self.fx[name]; e.setVolume(CFG["sound_volume"] / 100); e.play()

def app_icon():
    ip = asset("icon.ico")
    if ip: return QIcon(ip)
    pm = QPixmap(256, 256); pm.fill(Qt.transparent); p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    path = QPainterPath(); path.addRoundedRect(QRectF(8, 8, 240, 240), 56, 56)
    g = QLinearGradient(0, 0, 256, 256); g.setColorAt(0, QColor(accent())); g.setColorAt(1, QColor("#2a1458")); p.fillPath(path, g)
    p.setPen(Qt.white); p.setFont(QFont("Segoe UI", 110, QFont.Bold)); p.drawText(QRectF(0, 0, 256, 256), Qt.AlignCenter, "G"); p.end()
    return QIcon(pm)

# ---------------- cards / carrossel ----------------
BASE_W, BASE_H, FOC_W, FOC_H, GAP, MW, MH = 190, 285, 250, 375, 14, 76, 114

def paint_cover(p, r, pm, name, rad=12):
    path = QPainterPath(); path.addRoundedRect(r, rad, rad); p.setClipPath(path)
    if pm and not pm.isNull() and 0.85 < pm.width() / pm.height() < 1.18 and r.height() > r.width() * 1.2:
        gr = QLinearGradient(r.topLeft(), r.bottomLeft()); gr.setColorAt(0, QColor("#2e2150")); gr.setColorAt(1, QColor("#0d0a1a")); p.fillRect(r, gr)
        side = r.width() * 0.78; p.drawPixmap(QRectF(r.center().x() - side / 2, r.center().y() - side / 2 - r.height() * 0.07, side, side), pm, QRectF(pm.rect()))
        p.setPen(Qt.white); p.setFont(QFont("Segoe UI", 9 if rad > 8 else 6, QFont.Bold))
        p.drawText(QRectF(r.left() + 6, r.bottom() - r.height() * 0.2, r.width() - 12, r.height() * 0.18), Qt.AlignCenter | Qt.TextWordWrap, name)
    elif pm and not pm.isNull():
        pw, ph, tr = pm.width(), pm.height(), r.width() / r.height()
        if pw / ph > tr: sw = ph * tr; src = QRectF((pw - sw) / 2, 0, sw, ph)
        else: sh = pw / tr; src = QRectF(0, (ph - sh) / 2, pw, sh)
        p.drawPixmap(r, pm, src)
    else:
        gr = QLinearGradient(r.topLeft(), r.bottomLeft()); gr.setColorAt(0, QColor("#2e2150")); gr.setColorAt(1, QColor("#0d0a1a"))
        p.fillRect(r, gr); p.setPen(Qt.white); p.setFont(QFont("Segoe UI", 12 if rad > 8 else 7, QFont.Bold))
        p.drawText(r.adjusted(8, 8, -8, -8), Qt.AlignCenter | Qt.TextWordWrap, name)

def load_pm(g):
    c = cover_path(g); return QPixmap(str(c)) if c else None

class Card(QWidget):
    clicked, context = Signal(object), Signal(object)
    def __init__(self, g, fav):
        super().__init__(); self.g, self.fav, self.s, self.pm = g, fav, 0.0, None
        self.anim = QVariantAnimation(self); self.anim.setDuration(190); self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._scale); self.load_cover(); self._scale(0.0)
    def load_cover(self): self.pm = load_pm(self.g); self.update()
    def _scale(self, v):
        self.s = float(v); self.setFixedSize(int(BASE_W + (FOC_W - BASE_W) * self.s), int(BASE_H + (FOC_H - BASE_H) * self.s)); self.update()
    def set_focus(self, on, instant=False):
        self.anim.stop()
        if instant: self._scale(1.0 if on else 0.0); return
        self.anim.setStartValue(self.s); self.anim.setEndValue(1.0 if on else 0.0); self.anim.start()
    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(4, 4, -4, -4); paint_cover(p, r, self.pm, self.g["name"])
        if self.s < 1: p.fillRect(r, QColor(0, 0, 0, int(120 * (1 - self.s))))
        p.setClipping(False)
        if self.s > 0:
            c = QColor(accent()); c.setAlpha(int(255 * self.s)); pen = QPen(c); pen.setWidth(3); p.setPen(pen); p.setBrush(Qt.NoBrush); p.drawRoundedRect(r, 12, 12)
        if self.fav: paint_icon(p, "star_on", QRectF(r.right() - 36, r.top() + 8, 24, 24), "#ffd54a", 1.6)
        also, upd, y = ALSO.get(self.g["id"]), self.g["id"] in CFG["updated"], r.top() + 8
        if upd: y = draw_pill(p, r.left() + 8, y, "ATUALIZADO", QColor(accent()), QColor("#08101c"), r.width() - 56)
        if also: draw_pill(p, r.left() + 8, y, "também em " + ", ".join(also), QColor(10, 14, 22, 215), QColor("#e8e3f5"), r.width() - 56)
    def mousePressEvent(self, e): self.clicked.emit(self)
    def contextMenuEvent(self, e): self.context.emit(self.g)

class Carousel(QScrollArea):
    focused, activated, contextRequested = Signal(object), Signal(object), Signal(object)
    def __init__(self):
        super().__init__(); self.setWidgetResizable(True); self.setFrameShape(QFrame.NoFrame); self.setFocusPolicy(Qt.NoFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setStyleSheet("QScrollArea{background:transparent;border:none;}"); self.viewport().setStyleSheet("background:transparent;")
        self.box = QWidget(); self.box.setStyleSheet("background:transparent;"); self.setWidget(self.box)
        self.lay = QHBoxLayout(self.box); self.lay.setSpacing(GAP); self.lay.setContentsMargins(60, 10, 60, 10)
        self.setFixedHeight(FOC_H + 40); self.cards, self.by_id, self.idx = [], {}, -1
        self.sa = QPropertyAnimation(self.horizontalScrollBar(), b"value", self); self.sa.setDuration(260); self.sa.setEasingCurve(QEasingCurve.OutCubic)
    def resizeEvent(self, e):
        super().resizeEvent(e); m = max(20, self.viewport().width() // 2 - FOC_W // 2); self.lay.setContentsMargins(m, 10, m, 10)
    def set_games(self, games, favs):
        while self.lay.count():
            w = self.lay.takeAt(0).widget()
            if w: w.deleteLater()
        self.cards, self.by_id, self.idx = [], {}, -1
        for g in games:
            c = Card(g, g["id"] in favs); c.clicked.connect(self.on_click); c.context.connect(self.contextRequested.emit)
            self.lay.addWidget(c, 0, Qt.AlignVCenter); self.cards.append(c); self.by_id[g["id"]] = c
    def on_click(self, c):
        i = self.cards.index(c)
        if i == self.idx: self.activated.emit(c.g)
        else: self.select(i)
    def select(self, i, instant=False):
        if not self.cards: return
        i = max(0, min(len(self.cards) - 1, i))
        if 0 <= self.idx < len(self.cards) and self.idx != i: self.cards[self.idx].set_focus(False, instant)
        self.idx = i; self.cards[i].set_focus(True, instant); target = i * (BASE_W + GAP)
        if instant: QTimer.singleShot(40, lambda: self.horizontalScrollBar().setValue(target))
        else: self.sa.stop(); self.sa.setStartValue(self.horizontalScrollBar().value()); self.sa.setEndValue(target); self.sa.start()
        self.focused.emit(self.cards[i].g)
    def move(self, d): self.select(self.idx + d)
    def wheelEvent(self, e): self.move(-1 if e.angleDelta().y() > 0 else 1)

# ---------------- "Continuar jogando" ----------------
class MiniCard(QWidget):
    clicked = Signal(object)
    def __init__(self, g):
        super().__init__(); self.g, self.on, self.pm = g, False, load_pm(g); self.setFixedSize(MW, MH)
    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(3, 3, -3, -3); paint_cover(p, r, self.pm, self.g["name"], 8)
        if not self.on: p.fillRect(r, QColor(0, 0, 0, 80))
        p.setClipping(False)
        if self.on: pen = QPen(QColor(accent())); pen.setWidth(3); p.setPen(pen); p.setBrush(Qt.NoBrush); p.drawRoundedRect(r, 8, 8)
    def mousePressEvent(self, e): self.clicked.emit(self.g)

class MiniRow(QWidget):
    activated = Signal(object)
    def __init__(self):
        super().__init__(); self.cards, self.idx, self.active = [], -1, False
        v = QVBoxLayout(self); v.setContentsMargins(20, 0, 0, 0); v.setSpacing(4)
        lbl = QLabel("CONTINUAR JOGANDO"); lbl.setStyleSheet("color:#8d98ad;font:700 12px 'Segoe UI';letter-spacing:2px;")
        self.row = QHBoxLayout(); self.row.setSpacing(10); v.addWidget(lbl); v.addLayout(self.row); self.hide()
    def set_games(self, games):
        while self.row.count():
            w = self.row.takeAt(0).widget()
            if w: w.deleteLater()
        self.cards, self.idx, self.active = [], -1, False
        for g in games:
            c = MiniCard(g); c.clicked.connect(self.activated.emit); self.row.addWidget(c); self.cards.append(c)
        self.row.addStretch(1); self.setVisible(bool(games))
    def set_active(self, on):
        self.active = on
        if on and self.idx < 0: self.idx = 0
        for i, c in enumerate(self.cards): c.on = on and i == self.idx; c.update()
    def move(self, d):
        if self.cards: self.idx = max(0, min(len(self.cards) - 1, self.idx + d)); self.set_active(True)
    def current(self): return self.cards[self.idx].g if 0 <= self.idx < len(self.cards) else None

# ---------------- icones de controle / teclado ----------------
XBOX_COL = {"A": "#6dc04b", "B": "#e8503f", "X": "#3d8be8", "Y": "#f2c230"}
PS_COL = {"A": "#7aa7ff", "B": "#ff7a85", "X": "#e99be0", "Y": "#6fe0b0"}
HINTS = {
    "pad": {"home": [("dpad", "Navegar"), ("A", "Detalhes"), ("Y", "Jogar"), ("X", "Opções"), ("LB/RB", "Biblioteca"), ("menu", "Menu")],
            "main": [("dpad", "Navegar"), ("A", "Detalhes"), ("B", "Voltar"), ("X", "Opções"), ("Y", "Favoritar"), ("LB/RB", "Abas"), ("R3", "Buscar"), ("menu", "Menu")],
            "details": [("A", "Jogar"), ("X", "Opções"), ("Y", "Favoritar"), ("B", "Voltar")], "stats": [("B", "Voltar")]},
    "kb": {"home": [("k:← →", "Navegar"), ("k:↑ ↓", "Linhas"), ("k:Enter", "Detalhes"), ("k:J", "Jogar"), ("k:M", "Opções"), ("k:Q / E", "Biblioteca"), ("k:F1", "Menu")],
           "main": [("k:← →", "Navegar"), ("k:↑", "Continuar"), ("k:Enter", "Detalhes"), ("k:M", "Opções"), ("k:S", "Ordenar"), ("k:F", "Favoritar"),
                    ("k:Q / E", "Abas"), ("k:/", "Buscar"), ("k:G", "Servidores"), ("k:F1", "Menu")],
           "details": [("k:Enter", "Jogar"), ("k:F", "Favoritar"), ("k:M", "Opções"), ("k:Esc", "Voltar")], "stats": [("k:Esc", "Voltar")]}}

class HintBar(QWidget):
    def __init__(self): super().__init__(); self.setFixedHeight(40); self.items, self.mode = [], "kb"
    def set_items(self, items, mode): self.items, self.mode = items, mode; self.update()
    def iw(self, k, fm):
        if k == "LB/RB": return 74
        if k in ("LB", "RB"): return 36
        if k.startswith("k:"): return max(26, fm.horizontalAdvance(k[2:]) + 16)
        return 26
    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        f = QFont("Segoe UI", 10); f.setWeight(QFont.DemiBold); p.setFont(f); fm = p.fontMetrics(); gap = 22
        ws = [self.iw(k, fm) + 7 + fm.horizontalAdvance(t) for k, t in self.items]
        x = (self.width() - (sum(ws) + gap * max(0, len(ws) - 1))) / 2; cy = self.height() / 2
        for (k, t), w in zip(self.items, ws):
            iw = self.iw(k, fm); self.icon(p, k, x, cy, iw, fm); p.setFont(f); p.setPen(QColor("#b7aedb"))
            p.drawText(QRectF(x + iw + 7, 0, fm.horizontalAdvance(t) + 4, self.height()), Qt.AlignVCenter | Qt.AlignLeft, t); x += w + gap
    def pill(self, p, x, cy, text):
        r = QRectF(x, cy - 10, 34, 20); p.setBrush(QColor("#3b4252")); p.setPen(QPen(QColor("#5a6682"), 1.5)); p.drawRoundedRect(r, 9, 9)
        f = QFont("Segoe UI", 8); f.setWeight(QFont.Bold); p.setFont(f); p.setPen(QColor("#e6ebf5")); p.drawText(r, Qt.AlignCenter, text)
    def face(self, p, k, r):
        c = r.center()
        if self.mode == "ps":
            p.setBrush(QColor("#262c3a")); p.setPen(QPen(QColor("#4a5570"), 1.5)); p.drawEllipse(r)
            pen = QPen(QColor(PS_COL[k]), 2.2); pen.setCapStyle(Qt.RoundCap); p.setPen(pen); p.setBrush(Qt.NoBrush); s = 5.0
            if k == "A": p.drawLine(QPointF(c.x() - s, c.y() - s), QPointF(c.x() + s, c.y() + s)); p.drawLine(QPointF(c.x() - s, c.y() + s), QPointF(c.x() + s, c.y() - s))
            elif k == "B": p.drawEllipse(c, s + 0.5, s + 0.5)
            elif k == "X": p.drawRect(QRectF(c.x() - s, c.y() - s, 2 * s, 2 * s))
            else: p.drawPolygon(QPolygonF([QPointF(c.x(), c.y() - s - 0.5), QPointF(c.x() + s + 1, c.y() + s), QPointF(c.x() - s - 1, c.y() + s)]))
        else:
            p.setBrush(QColor(XBOX_COL[k])); p.setPen(Qt.NoPen); p.drawEllipse(r)
            f = QFont("Segoe UI", 11); f.setWeight(QFont.Bold); p.setFont(f); p.setPen(QColor("#101520")); p.drawText(r, Qt.AlignCenter, k)
    def icon(self, p, k, x, cy, w, fm):
        p.setPen(Qt.NoPen)
        if k.startswith("k:"):
            r = QRectF(x, cy - 11, w, 22); p.setBrush(QColor("#2a3141")); p.setPen(QPen(QColor("#4a5570"), 1.5)); p.drawRoundedRect(r, 6, 6)
            p.setPen(QColor("#e6ebf5")); p.drawText(r, Qt.AlignCenter, k[2:])
        elif k in ("A", "B", "X", "Y"): self.face(p, k, QRectF(x, cy - 12, 24, 24))
        elif k in ("LB/RB", "LB", "RB"):
            lab = {"LB": "L1" if self.mode == "ps" else "LB", "RB": "R1" if self.mode == "ps" else "RB"}
            names = ["LB", "RB"] if k == "LB/RB" else [k]
            for i, n in enumerate(names): self.pill(p, x + i * 40, cy, lab[n])
        elif k == "dpad":
            c = QPointF(x + 13, cy); p.setBrush(QColor("#d5dbe8"))
            p.drawRoundedRect(QRectF(c.x() - 4, c.y() - 12, 8, 24), 3, 3); p.drawRoundedRect(QRectF(c.x() - 12, c.y() - 4, 24, 8), 3, 3)
            p.setBrush(QColor("#59647c")); p.drawEllipse(c, 2.2, 2.2)
        else:
            p.setBrush(QColor("#3b4252")); p.setPen(QPen(QColor("#5a6682"), 1.5)); p.drawEllipse(QRectF(x, cy - 12, 24, 24))
            p.setPen(QPen(QColor("#e6ebf5"), 1.8)); p.setBrush(Qt.NoBrush)
            if k == "menu":
                for dy in (-4, 0, 4): p.drawLine(QPointF(x + 6, cy + dy), QPointF(x + 18, cy + dy))
            elif k == "view": p.drawRect(QRectF(x + 6.5, cy - 5.5, 8, 8)); p.drawRect(QRectF(x + 9.5, cy - 2.5, 8, 8))
            else: p.drawEllipse(QPointF(x + 12, cy), 6.5, 6.5); p.setBrush(QColor("#e6ebf5")); p.drawEllipse(QPointF(x + 12, cy), 2.5, 2.5)

# ---------------- estilos ----------------
def tabs_css():
    return ("QTabBar::tab{color:#9aa4b5;background:transparent;padding:8px 16px;font:600 15px 'Segoe UI';}"
            f"QTabBar::tab:selected{{color:white;border-bottom:3px solid {accent()};}}")
def details_css():
    a = accent()
    return ("#details{background:rgba(9,6,20,242);}QLabel{color:#e8e3f5;background:transparent;}"
            "QPushButton{background:#2a1f4a;color:white;border:none;border-radius:8px;padding:10px 20px;font:600 15px 'Segoe UI';}"
            f"QPushButton:hover{{background:#3c2a6b;}}QPushButton#play{{background:{a};color:#08101c;}}QPushButton#play:hover{{background:{a};}}")
CTRL = ("QLineEdit,QComboBox{background:rgba(24,16,44,220);color:white;border:1px solid #3a2d5c;border-radius:8px;padding:6px 10px;font:14px 'Segoe UI';}"
        "QComboBox QAbstractItemView{background:#150f26;color:white;selection-background-color:#6d3fd1;}"
        "QPushButton{background:rgba(24,16,44,220);color:white;border:1px solid #3a2d5c;border-radius:8px;padding:6px 12px;font:16px 'Segoe UI';}"
        "QPushButton:hover{background:#2a1f4a;}")
DLG_CSS = ("QDialog{background:#120d22;}QLabel,QCheckBox{color:#e8e3f5;font:14px 'Segoe UI';}"
           "QLineEdit,QListWidget,QComboBox{background:#1a1430;color:white;border:1px solid #3a2d5c;border-radius:6px;padding:5px;font:14px 'Segoe UI';}"
           "QComboBox QAbstractItemView{background:#1a1430;color:white;}"
           "QPushButton{background:#2a1f4a;color:white;border:none;border-radius:6px;padding:7px 14px;font:600 13px 'Segoe UI';}QPushButton:hover{background:#3c2a6b;}"
           "QTabWidget::pane{border:1px solid #3a2d5c;border-radius:6px;}QTabBar::tab{background:#1a1430;color:#9aa4b5;padding:8px 16px;font:600 13px 'Segoe UI';}"
           "QTabBar::tab:selected{background:#2a1f4a;color:white;}")
def mkbtn(txt, tip, fn):
    b = QPushButton(txt); b.setToolTip(tip); b.setFocusPolicy(Qt.NoFocus); b.clicked.connect(lambda *_: fn()); return b

# ---------------- icones desenhados por codigo (traco, grade 24x24) ----------------
def _P(*cmds):
    """Monta um QPainterPath: ('M',x,y) ('L',x,y) ('C',x1,y1,x2,y2,x,y) ('Z',)."""
    path = QPainterPath()
    for c in cmds:
        k = c[0]
        if k == "M": path.moveTo(c[1], c[2])
        elif k == "L": path.lineTo(c[1], c[2])
        elif k == "C": path.cubicTo(c[1], c[2], c[3], c[4], c[5], c[6])
        elif k == "Z": path.closeSubpath()
    return path

def _star_path():
    pts = [QPointF(12 + (9.4 if i % 2 == 0 else 4.2) * math.cos(-math.pi / 2 + i * math.pi / 5), 12.8 + (9.4 if i % 2 == 0 else 4.2) * math.sin(-math.pi / 2 + i * math.pi / 5)) for i in range(10)]
    path = QPainterPath(); path.addPolygon(QPolygonF(pts)); path.closeSubpath(); return path

def _ic_home(p, c):
    p.drawPath(_P(("M", 3, 11), ("L", 12, 3.5), ("L", 21, 11)))
    p.drawPath(_P(("M", 5.5, 9.5), ("L", 5.5, 19), ("C", 5.5, 19.9, 6.1, 20.5, 7, 20.5), ("L", 17, 20.5), ("C", 17.9, 20.5, 18.5, 19.9, 18.5, 19), ("L", 18.5, 9.5)))
    p.drawPath(_P(("M", 10, 20.5), ("L", 10, 14.5), ("L", 14, 14.5), ("L", 14, 20.5)))
def _ic_gamepad(p, c):
    p.drawPath(_P(("M", 7, 6.5), ("L", 17, 6.5), ("C", 19.6, 6.5, 21.2, 8.6, 21.8, 12), ("L", 22.4, 16), ("C", 22.7, 18.4, 21.3, 19.6, 19.6, 18.8), ("L", 16.2, 16.6), ("L", 7.8, 16.6),
                 ("L", 4.4, 18.8), ("C", 2.7, 19.6, 1.3, 18.4, 1.6, 16), ("L", 2.2, 12), ("C", 2.8, 8.6, 4.4, 6.5, 7, 6.5), ("Z",)))
    p.drawLine(QPointF(7.2, 9.6), QPointF(7.2, 13.6)); p.drawLine(QPointF(5.2, 11.6), QPointF(9.2, 11.6))
    p.setBrush(c); p.drawEllipse(QPointF(15.8, 10.2), 0.9, 0.9); p.drawEllipse(QPointF(18.4, 12.6), 0.9, 0.9)
def _ic_clock(p, c): p.drawEllipse(QPointF(12, 12), 9, 9); p.drawPath(_P(("M", 12, 7), ("L", 12, 12), ("L", 15.5, 14)))
def _heart():
    return _P(("M", 12, 20.2), ("C", 6.5, 16.2, 3, 12.8, 3, 8.8), ("C", 3, 6, 5.1, 4, 7.6, 4), ("C", 9.5, 4, 11.1, 5, 12, 6.7), ("C", 12.9, 5, 14.5, 4, 16.4, 4), ("C", 18.9, 4, 21, 6, 21, 8.8), ("C", 21, 12.8, 17.5, 16.2, 12, 20.2), ("Z",))
def _ic_heart(p, c): p.drawPath(_heart())
def _ic_heart_on(p, c): p.setBrush(c); p.drawPath(_heart())
def _ic_sparkle(p, c):
    p.drawPath(_P(("M", 11, 3.5), ("C", 11.8, 8.8, 14.4, 11.4, 19.5, 12.2), ("C", 14.4, 13, 11.8, 15.6, 11, 20.9), ("C", 10.2, 15.6, 7.6, 13, 2.5, 12.2), ("C", 7.6, 11.4, 10.2, 8.8, 11, 3.5), ("Z",)))
    p.drawLine(QPointF(19, 3.2), QPointF(19, 7)); p.drawLine(QPointF(17.1, 5.1), QPointF(20.9, 5.1))
def _ic_eye(p, c):
    p.drawPath(_P(("M", 2, 12), ("C", 5, 6.6, 8.5, 5, 12, 5), ("C", 15.5, 5, 19, 6.6, 22, 12), ("C", 19, 17.4, 15.5, 19, 12, 19), ("C", 8.5, 19, 5, 17.4, 2, 12), ("Z",))); p.drawEllipse(QPointF(12, 12), 3, 3)
def _ic_eye_off(p, c): _ic_eye(p, c); p.drawLine(QPointF(4, 20), QPointF(20, 4))
def _ic_diamond(p, c): p.setBrush(c); p.drawPath(_P(("M", 12, 3), ("L", 21, 12), ("L", 12, 21), ("L", 3, 12), ("Z",)))
def _ic_folder(p, c):
    p.drawPath(_P(("M", 3, 7), ("L", 3, 18), ("C", 3, 19.1, 3.9, 20, 5, 20), ("L", 19, 20), ("C", 20.1, 20, 21, 19.1, 21, 18), ("L", 21, 9.5), ("C", 21, 8.4, 20.1, 7.5, 19, 7.5), ("L", 12, 7.5),
                 ("L", 10, 5), ("L", 5, 5), ("C", 3.9, 5, 3, 5.9, 3, 7), ("Z",)))
def _ic_globe(p, c):
    p.drawEllipse(QPointF(12, 12), 9, 9); p.drawEllipse(QPointF(12, 12), 4, 9); p.drawLine(QPointF(3, 12), QPointF(21, 12)); p.drawLine(QPointF(4.6, 7.4), QPointF(19.4, 7.4)); p.drawLine(QPointF(4.6, 16.6), QPointF(19.4, 16.6))
def _ic_chart(p, c):
    pen = QPen(p.pen()); pen.setWidthF(3.2); p.setPen(pen)
    p.drawLine(QPointF(6, 19.5), QPointF(6, 13)); p.drawLine(QPointF(12, 19.5), QPointF(12, 5)); p.drawLine(QPointF(18, 19.5), QPointF(18, 9.5))
def _ic_sliders(p, c):
    for y, a, b, kx in ((6, 6.5, 11.5, 9), (12, 12.5, 17.5, 15), (18, 5.5, 10.5, 8)):
        p.drawLine(QPointF(3, y), QPointF(a, y)); p.drawLine(QPointF(b, y), QPointF(21, y)); p.drawEllipse(QPointF(kx, y), 2.5, 2.5)
def _ic_bell(p, c):
    p.drawPath(_P(("M", 5.2, 17.4), ("C", 6.6, 16.2, 7, 14.3, 7, 11.2), ("C", 7, 7.7, 9.2, 5.4, 12, 5.4), ("C", 14.8, 5.4, 17, 7.7, 17, 11.2), ("C", 17, 14.3, 17.4, 16.2, 18.8, 17.4), ("Z",)))
    p.drawLine(QPointF(12, 3), QPointF(12, 5.4)); p.drawPath(_P(("M", 10, 19.8), ("C", 10.4, 20.9, 11.1, 21.4, 12, 21.4), ("C", 12.9, 21.4, 13.6, 20.9, 14, 19.8)))
def _ic_plus(p, c): p.drawLine(QPointF(12, 5), QPointF(12, 19)); p.drawLine(QPointF(5, 12), QPointF(19, 12))
def _ic_search(p, c): p.drawEllipse(QPointF(10.5, 10.5), 6.5, 6.5); p.drawLine(QPointF(15.4, 15.4), QPointF(20.5, 20.5))
def _ic_play(p, c): p.setBrush(c); p.drawPath(_P(("M", 8, 5.2), ("L", 19, 12), ("L", 8, 18.8), ("Z",)))
def _ic_star(p, c): p.drawPath(_star_path())
def _ic_star_on(p, c): p.setBrush(c); p.drawPath(_star_path())
def _ic_save(p, c):
    p.drawPath(_P(("M", 5, 4), ("L", 16, 4), ("L", 20, 8), ("L", 20, 19), ("C", 20, 19.6, 19.6, 20, 19, 20), ("L", 5, 20), ("C", 4.4, 20, 4, 19.6, 4, 19), ("L", 4, 5), ("C", 4, 4.4, 4.4, 4, 5, 4), ("Z",)))
    p.drawPath(_P(("M", 8, 4), ("L", 8, 8.5), ("L", 15, 8.5), ("L", 15, 4))); p.drawPath(_P(("M", 8, 20), ("L", 8, 14), ("L", 16, 14), ("L", 16, 20)))
def _ic_link(p, c):
    p.drawPath(_P(("M", 14, 4), ("L", 20, 4), ("L", 20, 10))); p.drawLine(QPointF(20, 4), QPointF(11, 13))
    p.drawPath(_P(("M", 18, 14), ("L", 18, 18.5), ("C", 18, 19.3, 17.3, 20, 16.5, 20), ("L", 5.5, 20), ("C", 4.7, 20, 4, 19.3, 4, 18.5), ("L", 4, 7.5), ("C", 4, 6.7, 4.7, 6, 5.5, 6), ("L", 10, 6)))
def _ic_image(p, c):
    p.drawRoundedRect(QRectF(3.5, 4.5, 17, 15), 2.5, 2.5); p.drawEllipse(QPointF(9, 10), 1.6, 1.6); p.drawPath(_P(("M", 4, 18), ("L", 9.5, 13), ("L", 13, 16.5), ("L", 16, 13.5), ("L", 20.5, 18)))
def _ic_monitor(p, c): p.drawRoundedRect(QRectF(3, 4.5, 18, 12), 2, 2); p.drawLine(QPointF(8, 20), QPointF(16, 20)); p.drawLine(QPointF(12, 16.5), QPointF(12, 20))
def _ic_check(p, c): p.drawPath(_P(("M", 5, 12.5), ("L", 10, 17.5), ("L", 19, 7)))
def _ic_trash(p, c):
    p.drawLine(QPointF(4, 7), QPointF(20, 7)); p.drawPath(_P(("M", 9, 7), ("L", 9, 4.5), ("L", 15, 4.5), ("L", 15, 7)))
    p.drawPath(_P(("M", 6, 7), ("L", 7, 19.5), ("C", 7, 20, 7.5, 20.5, 8, 20.5), ("L", 16, 20.5), ("C", 16.5, 20.5, 17, 20, 17, 19.5), ("L", 18, 7)))
    p.drawLine(QPointF(10.5, 11), QPointF(10.5, 17)); p.drawLine(QPointF(13.5, 11), QPointF(13.5, 17))
def _ic_moon(p, c):
    a, b = QPainterPath(), QPainterPath(); a.addEllipse(QPointF(12, 12), 8.5, 8.5); b.addEllipse(QPointF(16.8, 8.6), 7.2, 7.2); p.drawPath(a.subtracted(b))
def _ic_expand(p, c):
    for pts in (((4, 9), (4, 4), (9, 4)), ((15, 4), (20, 4), (20, 9)), ((20, 15), (20, 20), (15, 20)), ((9, 20), (4, 20), (4, 15))): p.drawPath(_P(("M", *pts[0]), ("L", *pts[1]), ("L", *pts[2])))
def _ic_power(p, c): p.drawArc(QRectF(4.5, 5.5, 15, 15), 120 * 16, 300 * 16); p.drawLine(QPointF(12, 3), QPointF(12, 11.5))
def _ic_info(p, c): p.drawEllipse(QPointF(12, 12), 9, 9); p.drawLine(QPointF(12, 11), QPointF(12, 16.5)); p.setBrush(c); p.drawEllipse(QPointF(12, 7.9), 0.7, 0.7)
def _ic_dots(p, c):
    p.setBrush(c)
    for x in (6, 12, 18): p.drawEllipse(QPointF(x, 12), 1.5, 1.5)
def _ic_sort(p, c):
    p.drawLine(QPointF(7, 20), QPointF(7, 4)); p.drawPath(_P(("M", 3.5, 7.5), ("L", 7, 4), ("L", 10.5, 7.5)))
    p.drawLine(QPointF(17, 4), QPointF(17, 20)); p.drawPath(_P(("M", 13.5, 16.5), ("L", 17, 20), ("L", 20.5, 16.5)))
def _ic_back(p, c): p.drawLine(QPointF(19, 12), QPointF(5, 12)); p.drawPath(_P(("M", 11, 6), ("L", 5, 12), ("L", 11, 18)))
def _ic_bolt(p, c): p.setBrush(c); p.drawPath(_P(("M", 13.5, 2.5), ("L", 5, 13.5), ("L", 11.5, 13.5), ("L", 10.5, 21.5), ("L", 19, 10.5), ("L", 12.5, 10.5), ("Z",)))
def _ic_discord(p, c):
    p.drawPath(_P(("M", 6.5, 5.5), ("L", 17.5, 5.5), ("C", 19.7, 5.5, 21, 6.8, 21, 9), ("L", 21, 14.5), ("C", 21, 16.7, 19.7, 18, 17.5, 18), ("L", 14.5, 18), ("L", 12, 20.8), ("L", 9.5, 18), ("L", 6.5, 18),
                 ("C", 4.3, 18, 3, 16.7, 3, 14.5), ("L", 3, 9), ("C", 3, 6.8, 4.3, 5.5, 6.5, 5.5), ("Z",)))
    p.setBrush(c); p.drawEllipse(QPointF(9, 11.8), 1.3, 1.3); p.drawEllipse(QPointF(15, 11.8), 1.3, 1.3)
ICONS = {k[4:]: v for k, v in dict(globals()).items() if k.startswith("_ic_")}

def paint_icon(p, name, rect, color, width=1.9):
    fn = ICONS.get(name)
    if not fn: return
    p.save(); p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform); p.translate(rect.x(), rect.y()); p.scale(rect.width() / 24.0, rect.height() / 24.0)
    c = QColor(color); pen = QPen(c); pen.setWidthF(width); pen.setCapStyle(Qt.RoundCap); pen.setJoinStyle(Qt.RoundJoin); p.setPen(pen); p.setBrush(Qt.NoBrush)
    fn(p, c); p.restore()

_ICON_PM = {}
def icon_pm(name, size=22, color="#e8e3f5", width=1.9):
    k = (name, size, QColor(color).name(), width)
    if k not in _ICON_PM:
        pm = QPixmap(size * 2, size * 2); pm.setDevicePixelRatio(2); pm.fill(Qt.transparent)
        p = QPainter(pm); paint_icon(p, name, QRectF(0, 0, size, size), color, width); p.end(); _ICON_PM[k] = pm
    return _ICON_PM[k]

def mkicon(name, size=22, off="#a99fd6", on="#ffffff", sel=None, width=1.9):
    """QIcon com cor normal, cor 'ligado/hover' e cor 'selecionado' (para botoes marcados e listas)."""
    ic, a, b = QIcon(), icon_pm(name, size, off, width), icon_pm(name, size, on, width); sp = icon_pm(name, size, sel, width) if sel else b
    for mode, state, pm in ((QIcon.Normal, QIcon.Off, a), (QIcon.Normal, QIcon.On, b), (QIcon.Active, QIcon.Off, b), (QIcon.Active, QIcon.On, b), (QIcon.Selected, QIcon.Off, sp), (QIcon.Selected, QIcon.On, sp)): ic.addPixmap(pm, mode, state)
    return ic

EMOJI_ICON = {"▶": "play", "★": "star_on", "☆": "star", "ℹ": "info", "🖼": "image", "📁": "folder", "📂": "folder", "🖥": "monitor", "💾": "save", "✔": "check", "🔗": "link", "👁": "eye",
              "🙈": "eye_off", "🗑": "trash", "🔎": "search", "🔍": "search", "⇅": "sort", "🏠": "home", "🌙": "moon", "🌐": "globe", "📊": "chart", "⚙": "sliders", "⛶": "expand",
              "✕": "power", "＋": "plus", "⋯": "dots", "💬": "discord", "🕘": "clock", "⚡": "bolt", "🩺": "check"}
def split_icon(label):
    """'💾  Pasta de saves' -> ('save', 'Pasta de saves'): troca o emoji inicial por um icone desenhado."""
    t = label.lstrip()
    if t and t[0] in EMOJI_ICON: return EMOJI_ICON[t[0]], t[1:].replace("\ufe0f", "", 1).lstrip()
    return None, label

class DimLayer(QWidget):
    """Escurece o fundo da Biblioteca (mais forte embaixo, para a barra de atalhos ficar legivel)."""
    def __init__(self): super().__init__(); self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
    def paintEvent(self, _):
        p = QPainter(self); g = QLinearGradient(0, 0, 0, self.height()); g.setColorAt(0, QColor(7, 4, 16, 150)); g.setColorAt(0.45, QColor(7, 4, 16, 70)); g.setColorAt(1, QColor(7, 4, 16, 240)); p.fillRect(self.rect(), g)


# ---------------- graficos / estatisticas ----------------
class BarChart(QWidget):
    def __init__(self, horizontal): super().__init__(); self.h, self.data = horizontal, []; self.setMinimumHeight(260)
    def set_data(self, data): self.data = data; self.update()
    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing); n = len(self.data)
        f = QFont("Segoe UI", 10 if self.h else 8); p.setFont(f); fm = p.fontMetrics(); ac = QColor(accent())
        if not n or not any(v for _, v in self.data):
            p.setPen(QColor("#7d889c")); p.drawText(self.rect(), Qt.AlignCenter, "Sem dados ainda. Jogue algo e volte aqui."); return
        mx = max(v for _, v in self.data) or 1
        if self.h:
            lw, vw, rh = 190, 100, self.height() / n
            for i, (lab, val) in enumerate(self.data):
                y = i * rh; p.setPen(QColor("#e8e3f5")); p.drawText(QRectF(0, y, lw - 10, rh), Qt.AlignVCenter | Qt.AlignRight, fm.elidedText(lab, Qt.ElideRight, int(lw - 10)))
                bw = max(3.0, (self.width() - lw - vw) * val / mx); path = QPainterPath(); path.addRoundedRect(QRectF(lw, y + rh * 0.22, bw, rh * 0.56), 5, 5); p.fillPath(path, ac)
                p.setPen(QColor("#9aa4b5")); p.drawText(QRectF(lw + bw + 8, y, vw, rh), Qt.AlignVCenter | Qt.AlignLeft, short_time(val))
        else:
            cw, base = self.width() / n, self.height() - 22
            for i, (lab, val) in enumerate(self.data):
                x, bh = i * cw, max(0.0, (base - 18) * val / mx); path = QPainterPath(); path.addRoundedRect(QRectF(x + cw * 0.18, base - bh, cw * 0.64, bh), 4, 4)
                p.fillPath(path, ac if val else QColor("#2a2145")); p.setPen(QColor("#9aa4b5")); p.drawText(QRectF(x, base + 4, cw, 16), Qt.AlignCenter, lab)
                if val: p.setPen(QColor("#e8e3f5")); p.drawText(QRectF(x - 6, base - bh - 16, cw + 12, 14), Qt.AlignCenter, short_time(val))

class StatsView(QFrame):
    def __init__(self, win):
        super().__init__(win.centralWidget()); self.win = win; self.setObjectName("details"); self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(details_css()); self.hide()
        v = QVBoxLayout(self); v.setContentsMargins(90, 50, 90, 40); v.setSpacing(14)
        t = QLabel("Estatísticas"); t.setStyleSheet("color:white;font:700 36px 'Segoe UI';")
        self.sum = QLabel(); self.sum.setStyleSheet("color:#b8c2d4;font:16px 'Segoe UI';")
        self.week = QLabel(); self.week.setWordWrap(True); self.week.setTextFormat(Qt.RichText); self.week.setStyleSheet("color:#b8c2d4;font:15px 'Segoe UI';")
        row = QHBoxLayout(); row.setSpacing(40); self.top, self.days = BarChart(True), BarChart(False)
        for title, ch in (("Mais jogados", self.top), ("Últimos 14 dias", self.days)):
            col = QVBoxLayout(); lab = QLabel(title); lab.setStyleSheet("color:#b79bff;font:600 16px 'Segoe UI';"); col.addWidget(lab); col.addWidget(ch, 1); row.addLayout(col, 1)
        close = mkbtn("Voltar", "", self.close_); h = QHBoxLayout(); h.addWidget(close); h.addStretch(1)
        v.addWidget(t); v.addWidget(self.sum); v.addWidget(self.week); v.addLayout(row, 1); v.addLayout(h)
        self.fx = QGraphicsOpacityEffect(self); self.setGraphicsEffect(self.fx)
    def open(self):
        by = {g["id"]: g for g in self.win.games}; tot = sum(s["seconds"] for s in STATS.values()); played = sum(1 for s in STATS.values() if s["seconds"] > 0)
        self.top.set_data(sorted(((by[i]["name"], s["seconds"]) for i, s in STATS.items() if i in by and s["seconds"] > 0), key=lambda x: -x[1])[:8])
        today, days = datetime.date.today(), []
        for d in range(13, -1, -1):
            day = today - datetime.timedelta(days=d); k = day.isoformat()
            days.append((day.strftime("%d/%m"), sum(s.get("days", {}).get(k, 0) for s in STATS.values())))
        self.days.set_data(days); week = sum(v for _, v in days[-7:]); nz = lambda s: fmt_time(s) if s > 0 else "—"
        self.sum.setText(f"Total: {nz(tot)}     •     Jogos jogados: {played}     •     Hoje: {nz(days[-1][1])}     •     Últimos 7 dias: {nz(week)}")
        self.week.setText(week_html(self.win.games))
        self.setGeometry(self.parent().rect()); self.show(); self.raise_(); fade(self.fx, 0.0, 1.0, 220); self.win.refresh_hints()
    def close_(self): self.hide(); self.win.setFocus(); self.win.refresh_hints()

# ---------------- detalhes ----------------
class Details(QFrame):
    def __init__(self, win):
        super().__init__(win.centralWidget()); self.win, self.g = win, None
        self.setObjectName("details"); self.setAttribute(Qt.WA_StyledBackground, True); self.setStyleSheet(details_css()); self.hide()
        lay = QHBoxLayout(self); lay.setContentsMargins(90, 60, 90, 60); lay.setSpacing(44)
        self.cover = QLabel(); self.cover.setFixedSize(300, 450); self.cover.setAlignment(Qt.AlignCenter)
        r = QVBoxLayout(); r.setSpacing(10)
        self.t = QLabel(); self.t.setWordWrap(True); self.t.setStyleSheet("color:white;font:700 38px 'Segoe UI';")
        self.meta = QLabel(); self.meta.setWordWrap(True); self.meta.setStyleSheet("color:#b79bff;font:600 15px 'Segoe UI';")
        self.desc = QLabel(); self.desc.setWordWrap(True); self.desc.setAlignment(Qt.AlignTop | Qt.AlignLeft); self.desc.setStyleSheet("font:16px 'Segoe UI';")
        self.org = QLabel(); self.org.setWordWrap(True); self.org.setStyleSheet("color:#c4a8ff;font:14px 'Segoe UI';")
        self.stats = QLabel(); self.stats.setStyleSheet("color:#9aa4b5;font:14px 'Segoe UI';")
        row = QHBoxLayout(); row.setSpacing(10)
        self.playb, self.favb, self.optb, self.backb = QPushButton("  Jogar"), QPushButton(), QPushButton("  Opções"), QPushButton("  Voltar"); self.playb.setObjectName("play")
        for b in (self.playb, self.favb, self.optb, self.backb): b.setFocusPolicy(Qt.NoFocus); row.addWidget(b); b.setIconSize(QSize(18, 18))
        for b, nm, col in ((self.playb, "play", "#08101c"), (self.optb, "dots", "#e8e3f5"), (self.backb, "back", "#e8e3f5")): b.setIcon(mkicon(nm, 18, col, col))
        row.addStretch(1)
        self.playb.clicked.connect(lambda: self.win.play(self.g)); self.favb.clicked.connect(lambda: self.win.fav(self.g))
        self.optb.clicked.connect(lambda: self.win.game_menu(self.g)); self.backb.clicked.connect(self.close_)
        r.addWidget(self.t); r.addWidget(self.meta); r.addWidget(self.desc, 1); r.addWidget(self.org); r.addWidget(self.stats); r.addSpacing(6); r.addLayout(row)
        lay.addWidget(self.cover, 0, Qt.AlignTop); lay.addLayout(r, 1)
        self.fx = QGraphicsOpacityEffect(self); self.setGraphicsEffect(self.fx)
    def open(self, g):
        self.g = g; meta = read_meta(g); s = st(g["id"]); pm = load_pm(g)
        if not pm or pm.isNull(): self.cover.setPixmap(QPixmap()); self.cover.setText(g["name"]); self.cover.setStyleSheet("background:#1d1535;color:white;font:700 20px 'Segoe UI';border-radius:12px;")
        else: self.cover.setStyleSheet(""); self.cover.setPixmap(pm.scaled(300, 450, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.t.setText(g["name"]); self.meta.setText("  •  ".join(x for x in (g["platform"], g.get("info"), meta.get("genres"), meta.get("release")) if x))
        self.desc.setText(meta.get("desc") or "Sem descrição disponível para este jogo.")
        cols = [c for c, ids in CFG["collections"].items() if g["id"] in ids]; tags = CFG["tags"].get(g["id"], [])
        self.org.setText("   ".join(x for x in (("Coleções: " + ", ".join(cols)) if cols else "", " ".join("#" + t for t in tags),
                                                  ("também em " + ", ".join(ALSO[g["id"]])) if g["id"] in ALSO else "", "Atualizado" if g["id"] in CFG["updated"] else "") if x))
        last = time.strftime("%d/%m/%Y %H:%M", time.localtime(s["last"])) if s["last"] else "—"
        self.stats.setText(f"Tempo jogado: {fmt_time(s['seconds'])}     Última vez: {last}     Aberturas: {s['launches']}")
        self.refresh_fav(); self.setGeometry(self.parent().rect()); self.show(); self.raise_(); fade(self.fx, 0.0, 1.0, 220); self.win.refresh_hints()
    def refresh_fav(self):
        if self.g:
            fav = self.g["id"] in CFG["favorites"]; self.favb.setText("  Remover dos favoritos" if fav else "  Favoritar"); self.favb.setIcon(mkicon("star_on" if fav else "star", 18, "#ffd54a" if fav else "#e8e3f5", "#ffd54a" if fav else "#ffffff"))
    def close_(self): self.hide(); self.win.setFocus(); self.win.refresh_hints()

# ---------------- tela inicial, protetor de tela, bateria ----------------
WEEKDAYS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
MONTHS = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]
POWER_TXT = {"empty": "Bateria vazia", "low": "Bateria baixa", "medium": "Bateria média", "full": "Bateria cheia", "wired": "Conectado por cabo"}
def pt_date(d): return f"{WEEKDAYS[d.weekday()].capitalize()}, {d.day} de {MONTHS[d.month - 1]}"
def greeting(h): return "Bom dia" if 5 <= h < 12 else "Boa tarde" if 12 <= h < 18 else "Boa noite"

class BatteryIcon(QWidget):
    LEVEL = {"empty": 0.06, "low": 0.25, "medium": 0.6, "full": 1.0}
    def __init__(self, big=False):
        super().__init__(); self.level, self.big = None, big
        if big: self.setFixedSize(66, 28)
        else: self.setFixedSize(42, 18)
        self.hide()
    def set_power(self, pw):
        self.level = "full" if pw == "max" else pw
        self.setVisible(self.level in self.LEVEL or self.level == "wired"); self.update()
    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); w, h = self.width() - 5, self.height() - 2
        body, low = QRectF(1, 1, w - 1, h - 1), self.level in ("low", "empty"); col = QColor("#ff5469") if low else QColor("#e8e3f5")
        p.setPen(QPen(col, 1.6)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(body, 4, 4)
        p.setPen(Qt.NoPen); p.setBrush(col); p.drawRoundedRect(QRectF(w + 1.5, h * 0.3 + 1, 2.5, h * 0.4), 1, 1)
        lv = 1.0 if self.level == "wired" else self.LEVEL.get(self.level, 0)
        if lv: p.setBrush(col if low else QColor(accent())); p.drawRoundedRect(QRectF(3, 3, (body.width() - 4) * lv, body.height() - 4), 2, 2)
        if self.level == "wired": sz = body.height() - 3; paint_icon(p, "bolt", QRectF(body.center().x() - sz / 2, body.center().y() - sz / 2, sz, sz), "#08101c", 2.4)

# ---------------- visual GSTX: fundo neon, cartoes, menu lateral e tela Inicio ----------------
class PurpleBg(QWidget):
    """Fundo neon roxo (brilhos e riscos de luz) usado na tela Inicio."""
    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); w, h = self.width(), self.height(); p.fillRect(self.rect(), QColor("#07050f")); ac = QColor(accent())
        for cx, cy, rad, al in ((0.62, 0.0, 0.8, 90), (0.04, 0.95, 0.6, 62), (1.0, 0.72, 0.5, 46)):
            g = QRadialGradient(w * cx, h * cy, max(w, h) * rad); c1, c2 = QColor(ac), QColor(ac); c1.setAlpha(al); c2.setAlpha(0); g.setColorAt(0, c1); g.setColorAt(1, c2); p.fillRect(self.rect(), g)
        pen = QPen(QColor(ac.red(), ac.green(), ac.blue(), 38)); pen.setWidth(2); p.setPen(pen)
        for x0, y0, x1, y1 in ((0.50, 0.24, 0.78, 0.0), (0.88, 0.52, 1.0, 0.38), (0.28, 1.0, 0.58, 0.70), (0.0, 0.84, 0.14, 0.70)): p.drawLine(QPointF(w * x0, h * y0), QPointF(w * x1, h * y1))

def crop_fill(p, r, pm):
    pw, ph, tr = pm.width(), pm.height(), r.width() / r.height()
    if pw / ph > tr: sw = ph * tr; src = QRectF((pw - sw) / 2, 0, sw, ph)
    else: sh = pw / tr; src = QRectF(0, (ph - sh) / 2, pw, sh)
    p.drawPixmap(r, pm, src)

def paint_art(p, r, g, bgpm, cv):
    if bgpm and not bgpm.isNull(): crop_fill(p, r, bgpm); return
    gr = QLinearGradient(r.topLeft(), r.bottomRight()); gr.setColorAt(0, QColor("#2e2150")); gr.setColorAt(1, QColor("#0d0a1a")); p.fillRect(r, gr)
    if cv and not cv.isNull():
        hh = r.height() * 0.8; ww = hh * cv.width() / cv.height()
        p.drawPixmap(QRectF(r.center().x() - ww / 2, r.center().y() - hh / 2 - r.height() * 0.05, ww, hh), cv, QRectF(cv.rect()))
    else: p.setPen(QColor("white")); p.setFont(QFont("Segoe UI", 16, QFont.Bold)); p.drawText(r.adjusted(20, 20, -20, -20), Qt.AlignCenter | Qt.TextWordWrap, g["name"])

def glow_border(p, r, rad, on):
    c = QColor(accent()); p.setBrush(Qt.NoBrush)
    if on:
        for wd, al in ((10, 14), (7, 26), (4, 44), (2, 80)):
            g = QColor(c); g.setAlpha(al); pen = QPen(g); pen.setWidth(wd); p.setPen(pen); p.drawRoundedRect(r, rad, rad)
    c2 = QColor(c); c2.setAlpha(255 if on else 110); pen = QPen(c2); pen.setWidth(2 if on else 1); p.setPen(pen); p.drawRoundedRect(r, rad, rad)

def draw_chips(p, x, y, chips, px, maxx):
    f = QFont("Segoe UI"); f.setPixelSize(px); f.setWeight(QFont.DemiBold); p.setFont(f); fm = p.fontMetrics(); h = px + 12
    for t in chips:
        w = fm.horizontalAdvance(t) + 20
        if x + w > maxx: break
        p.setPen(QPen(QColor(255, 255, 255, 40), 1)); p.setBrush(QColor(40, 30, 70, 190)); p.drawRoundedRect(QRectF(x, y, w, h), 7, 7)
        p.setPen(QColor("#e8e3f5")); p.drawText(QRectF(x, y, w, h), Qt.AlignCenter, t); x += w + 8

def game_chips(g):
    gen = [x.strip() for x in (read_meta(g).get("genres") or "").split(",") if x.strip()]
    return ([g["platform"]] + gen)[:4]

class ArtCard(QWidget):
    """Cartao largo com a arte do jogo: grande (destaque) ou pequeno (linha de recomendados)."""
    clicked = Signal()
    def __init__(self, big):
        super().__init__(); self.big, self.g, self.bgpm, self.cv, self.chips, self.focus, self.reason = big, None, None, None, [], False, ""
        self.setCursor(Qt.PointingHandCursor); self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding); self.setMinimumHeight(250 if big else 150)
    def set_game(self, g, bgpm=None, cv=None, chips=(), reason=""): self.g, self.bgpm, self.cv, self.chips, self.reason = g, bgpm, cv, list(chips), reason; self.update()
    def set_focus(self, on): self.focus = on; self.update()
    def mousePressEvent(self, e): self.clicked.emit()
    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        r = QRectF(self.rect()).adjusted(8, 8, -8, -8); rad = 18 if self.big else 14; g = self.g
        path = QPainterPath(); path.addRoundedRect(r, rad, rad); p.save(); p.setClipPath(path)
        if g:
            paint_art(p, r, g, self.bgpm, self.cv)
            gr = QLinearGradient(r.topLeft(), r.bottomLeft()); gr.setColorAt(0, QColor(6, 4, 16, 10)); gr.setColorAt(0.5, QColor(6, 4, 16, 50)); gr.setColorAt(1, QColor(6, 4, 16, 235)); p.fillRect(r, gr)
        else: p.fillRect(r, QColor("#120d22"))
        p.restore()
        if g:
            pad, px, rw = (26, 34, 260) if self.big else (16, 21, 120)
            f = QFont("Segoe UI"); f.setPixelSize(px); f.setWeight(QFont.Bold); p.setFont(f); fm = p.fontMetrics()
            title, ty = fm.elidedText(g["name"], Qt.ElideRight, int(r.width() - pad * 2 - rw)), r.bottom() - (74 if self.big else 52)
            p.setPen(QColor(0, 0, 0, 150)); p.drawText(QPointF(r.left() + pad + 1, ty + 1), title); p.setPen(QColor("white")); p.drawText(QPointF(r.left() + pad, ty), title)
            draw_chips(p, r.left() + pad, ty + 12, self.chips, 12 if self.big else 10, r.right() - pad - rw)
            sd = st(g["id"]); tf = QFont("Segoe UI"); tf.setPixelSize(15 if self.big else 12); tf.setWeight(QFont.DemiBold); p.setFont(tf); p.setPen(QColor("#d8cffc"))
            txt = fmt_time(sd["seconds"]) + (("\nÚltima vez: " + time.strftime("%d/%m", time.localtime(sd["last"]))) if self.big and sd["last"] else "")
            p.drawText(QRectF(r.right() - rw - pad, r.bottom() - (80 if self.big else 52), rw, 64 if self.big else 40), Qt.AlignRight | Qt.AlignBottom, txt)
            y, also = r.top() + 12, ALSO.get(g["id"])
            if g["id"] in CFG["updated"]: y = draw_pill(p, r.left() + 14, y, "ATUALIZADO", QColor(accent()), QColor("#08101c"), r.width() - 80)
            if also: y = draw_pill(p, r.left() + 14, y, "também em " + ", ".join(also), QColor(10, 8, 22, 215), QColor("#e8e3f5"), r.width() - 80)
            if self.reason: draw_pill(p, r.left() + 14, y, self.reason, QColor(60, 30, 120, 230), QColor("#f1e9ff"), r.width() - 80)
            if g["id"] in CFG["favorites"]: paint_icon(p, "star_on", QRectF(r.right() - 42, r.top() + 12, 26, 26), "#ffd54a", 1.6)
        glow_border(p, r, rad, self.focus)

class DotsBar(QWidget):
    def __init__(self): super().__init__(); self.n, self.i = 0, 0; self.setFixedHeight(16)
    def set(self, n, i): self.n, self.i = n, i; self.setFixedWidth(max(1, n * 18)); self.update()
    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setPen(Qt.NoPen)
        for k in range(self.n):
            on = k == self.i; p.setBrush(QColor(accent()) if on else QColor(255, 255, 255, 70)); rr = 5.0 if on else 3.5; p.drawEllipse(QPointF(9 + k * 18, 8), rr, rr)

class HomePage(QWidget):
    """Tela Inicio: destaque grande (gira entre novidades, recentes e favoritos) e a linha 'Continuar jogando'."""
    def __init__(self, win):
        super().__init__(); self.win, self.sel, self.area, self.ri = win, 0, "hero", 0
        self.hero_games, self.row_games, self.row_title, self.pcache, self.reasons = [], [], "CONTINUAR JOGANDO", {}, {}
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(6)
        self.greet, self.upd = QLabel(), QLabel(); self.greet.setStyleSheet("color:#cfc6ee;font:600 17px 'Segoe UI';background:transparent;")
        head = QHBoxLayout(); head.setContentsMargins(10, 0, 10, 0); head.addWidget(self.greet); head.addStretch(1); head.addWidget(self.upd)
        self.hero = ArtCard(True); self.hero.clicked.connect(lambda: self.pick("hero", 0))
        self.mark, self.sec = QLabel(), QLabel("CONTINUAR JOGANDO"); self.mark.setStyleSheet("background:transparent;"); self.sec.setStyleSheet("color:white;font:700 17px 'Segoe UI';letter-spacing:1px;background:transparent;")
        self.dots = DotsBar(); self.more = QPushButton("Ver tudo  ›"); self.more.setFlat(True); self.more.setCursor(Qt.PointingHandCursor); self.more.setFocusPolicy(Qt.NoFocus); self.more.clicked.connect(self.see_all)
        sh = QHBoxLayout(); sh.setContentsMargins(14, 6, 14, 0); sh.addWidget(self.mark); sh.addSpacing(8); sh.addWidget(self.sec); sh.addStretch(1); sh.addWidget(self.dots); sh.addStretch(1); sh.addWidget(self.more)
        self.cards = [ArtCard(False) for _ in range(3)]; row = QHBoxLayout(); row.setSpacing(4)
        for i, c in enumerate(self.cards): c.clicked.connect(lambda i=i: self.pick("row", i)); row.addWidget(c, 1)
        v.addLayout(head); v.addWidget(self.hero, 5); v.addLayout(sh); v.addLayout(row, 3)
        self.timer = QTimer(self, interval=9000); self.timer.timeout.connect(self.auto)
    def showEvent(self, e): super().showEvent(e); self.timer.start(); self.refresh()
    def hideEvent(self, e): super().hideEvent(e); self.timer.stop()
    def art(self, g):
        c = self.pcache.get(g["id"])
        if c is None:
            bp = bg_path(g); c = self.pcache[g["id"]] = (QPixmap(str(bp)) if bp else None, load_pm(g), game_chips(g))
        return c
    def invalidate(self, g): self.pcache.pop(g["id"], None)
    def ids(self): return {g["id"] for g in self.hero_games + self.row_games}
    def build(self):
        hid = set(CFG["hidden"]); gs = [g for g in self.win.games if g["id"] not in hid]
        recent = sorted((g for g in gs if st(g["id"])["last"]), key=lambda g: -st(g["id"])["last"])
        upd, fav, seen, hero = [g for g in gs if g["id"] in CFG["updated"]], [g for g in gs if g["id"] in CFG["favorites"]], set(), []
        recs = core_recommend.recommend(gs, STATS, set(CFG["favorites"]), genres_of, CFG["collections"], CFG["pref_genres"], limit=2, hidden=hid) if CFG["recommendations"] else []
        self.reasons = {g["id"]: r for g, r in recs}
        for g in upd + recent[:3] + [g for g, _ in recs] + recent[3:] + fav + sorted(gs, key=lambda g: (-st(g["id"])["seconds"], g["name"].lower())):
            if g["id"] not in seen: seen.add(g["id"]); hero.append(g)
        self.hero_games = hero[:7]; self.row_games = (recent or sorted(gs, key=lambda g: g["name"].lower()))[:3]; self.row_title = "CONTINUAR JOGANDO" if recent else "SUA BIBLIOTECA"
    def refresh(self):
        self.build(); self.sel = min(self.sel, max(0, len(self.hero_games) - 1)); self.ri = min(self.ri, max(0, len(self.row_games) - 1)); ac = accent()
        self.mark.setPixmap(icon_pm("play", 16, ac, 2.2))
        self.more.setStyleSheet(f"QPushButton{{color:{ac};background:transparent;border:none;font:600 15px 'Segoe UI';}}QPushButton:hover{{color:white;}}")
        self.sec.setText(self.row_title); self.show_hero()
        for i, c in enumerate(self.cards):
            g = self.row_games[i] if i < len(self.row_games) else None; c.setVisible(g is not None)
            if g: c.set_game(g, *self.art(g))
            else: c.set_game(None)
        if self.area == "row" and not self.row_games: self.area = "hero"
        n = len(CFG["updated"]); self.upd.setStyleSheet(f"color:{ac};font:600 15px 'Segoe UI';background:transparent;")
        self.upd.setText(f"🆕  {n} jogo{'s' if n != 1 else ''} da Steam {'foram atualizados' if n != 1 else 'foi atualizado'}" if n else "")
        self.tick(); self.focus_vis()
    def tick(self):
        now = datetime.datetime.now(); t = f"{greeting(now.hour)}   •   {pt_date(now.date())}"
        if t != self.greet.text(): self.greet.setText(t)
    def show_hero(self):
        g = self.hero_games[self.sel] if self.hero_games else None
        if g: self.hero.set_game(g, *self.art(g), reason=self.reasons.get(g["id"], ""))
        else: self.hero.set_game(None)
        self.dots.set(len(self.hero_games), self.sel); self.dots.setVisible(len(self.hero_games) > 1)
    def focus_vis(self):
        self.hero.set_focus(self.area == "hero")
        for i, c in enumerate(self.cards): c.set_focus(self.area == "row" and i == self.ri)
    def current(self):
        if self.area == "row" and self.row_games: return self.row_games[min(self.ri, len(self.row_games) - 1)]
        return self.hero_games[min(self.sel, len(self.hero_games) - 1)] if self.hero_games else None
    def move(self, d):
        if self.area == "hero":
            n = len(self.hero_games)
            if n > 1: self.sel = (self.sel + d) % n; self.show_hero(); self.timer.start()
        else: self.ri = max(0, min(len(self.row_games) - 1, self.ri + d)); self.focus_vis()
    def vert(self, d):
        if d > 0 and self.area == "hero" and self.row_games: self.area = "row"; self.win.sfx("move")
        elif d < 0 and self.area == "row": self.area = "hero"; self.win.sfx("move")
        self.focus_vis()
    def pick(self, area, i):
        self.area = area
        if area == "row": self.ri = i
        self.focus_vis(); self.activate()
    def activate(self):
        g = self.current()
        if g: self.win.sfx("select"); self.win.details.open(g)
    def see_all(self): self.win.nav_to("Recentes" if self.row_title.startswith("CONT") else "Todos")
    def auto(self):
        w = self.win
        if (w.page == "home" and self.area == "hero" and len(self.hero_games) > 1 and w.isActiveWindow() and not w.overlays() and not w.saver.isVisible()
                and not QApplication.activeModalWidget()): self.move(1)

def side_css():
    ac = QColor(accent()); d, a = ac.darker(170).name(), ac.name()
    return ("QFrame#side{background:rgba(9,6,20,238);border-right:1px solid #251a45;}QLabel{background:transparent;}"
            "QPushButton#nav{background:transparent;color:#bdb5dc;border:1px solid transparent;border-radius:12px;padding:10px 16px;text-align:left;font:600 15px 'Segoe UI';}"
            "QPushButton#nav:hover{background:rgba(140,90,255,38);color:white;}"
            f"QPushButton#nav:checked{{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 {d},stop:1 {a});color:white;border:1px solid {a};}}"
            "QPushButton#navs{background:transparent;color:#a79fc9;border:1px solid transparent;border-radius:10px;padding:7px 16px;text-align:left;font:600 14px 'Segoe UI';}"
            "QPushButton#navs:hover{background:rgba(140,90,255,38);color:white;}"
            f"QPushButton#navs:checked{{background:rgba(140,90,255,70);color:white;border:1px solid {a};}}")

class Sidebar(QFrame):
    """Menu lateral: logo, Inicio/Biblioteca/Recentes/Favoritos, lojas e colecoes (as abas do app), servidores, estatisticas, configuracoes e controle."""
    def __init__(self, win):
        super().__init__(); self.win, self.items = win, {}
        self.setObjectName("side"); self.setAttribute(Qt.WA_StyledBackground, True); self.setFixedWidth(256); self.setStyleSheet(side_css())
        v = QVBoxLayout(self); v.setContentsMargins(12, 18, 12, 14); v.setSpacing(2)
        self.logo = QLabel(); self.logo.setAlignment(Qt.AlignCenter); lp = asset("logo.png"); pm = QPixmap(lp) if lp else QPixmap()
        if not pm.isNull(): self.logo.setPixmap(pm.scaledToWidth(220, Qt.SmoothTransformation))
        else: self.logo.setText("GSTX  LAUNCHER"); self.logo.setStyleSheet("color:white;font:800 22px 'Segoe UI';")
        v.addWidget(self.logo); v.addSpacing(10)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame); sc.setFocusPolicy(Qt.NoFocus)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); sc.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff); sc.setStyleSheet("QScrollArea{background:transparent;border:none;}"); sc.viewport().setStyleSheet("background:transparent;")
        box = QWidget(); box.setStyleSheet("background:transparent;"); self.nav = QVBoxLayout(box); self.nav.setContentsMargins(0, 0, 0, 0); self.nav.setSpacing(2); sc.setWidget(box); v.addWidget(sc, 1)
        line = QFrame(); line.setFixedHeight(1); line.setStyleSheet("background:#2a2048;"); v.addSpacing(6); v.addWidget(line); v.addSpacing(6)
        for nm, txt, fn in (("globe", "Servidores", win.servers), ("chart", "Estatísticas", win.toggle_stats), ("sliders", "Configurações", win.open_settings)):
            b = QPushButton("  " + txt); b.setObjectName("nav"); b.setFocusPolicy(Qt.NoFocus); b.setCursor(Qt.PointingHandCursor); b.setIcon(mkicon(nm, 22, "#a99fd6", "#ffffff")); b.setIconSize(QSize(22, 22))
            b.clicked.connect(lambda *_, f=fn: f()); v.addWidget(b)
        self.discord = QPushButton("  Discord"); self.discord.setObjectName("nav"); self.discord.setFocusPolicy(Qt.NoFocus); self.discord.setCursor(Qt.PointingHandCursor)
        self.discord.setIcon(mkicon("discord", 22, "#a99fd6", "#ffffff")); self.discord.setIconSize(QSize(22, 22)); self.discord.clicked.connect(lambda *_: win.open_community()); v.addWidget(self.discord)
        self.dot, self.pad_lbl, self.batt = QLabel(), QLabel("Nenhum controle"), BatteryIcon(); self.dot.setFixedSize(22, 22); self.pad_lbl.setStyleSheet("color:#a79fc9;font:600 13px 'Segoe UI';"); self.set_pad(None)
        pr = QHBoxLayout(); pr.setContentsMargins(14, 8, 8, 0); pr.addWidget(self.dot); pr.addWidget(self.pad_lbl, 1); pr.addWidget(self.batt); v.addLayout(pr)
    def rebuild(self, names, cur):
        while self.nav.count():
            w = self.nav.takeAt(0).widget()
            if w: w.deleteLater()
        self.items = {}
        def add(key, name, text, small=False):
            b = QPushButton("  " + text); b.setObjectName("navs" if small else "nav"); b.setCheckable(True); b.setFocusPolicy(Qt.NoFocus); b.setCursor(Qt.PointingHandCursor)
            sz = 14 if small else 22; b.setIconSize(QSize(sz, sz)); b.setIcon(mkicon(name, sz, accent() if name == "diamond" else "#a99fd6", "#ffffff", width=2.3 if small else 1.9))
            b.clicked.connect(lambda *_, k=key: self.win.nav_to(k)); self.nav.addWidget(b); self.items[key] = b
        def head(t):
            l = QLabel(t); l.setStyleSheet("color:#6f6694;font:700 11px 'Segoe UI';letter-spacing:2px;padding:12px 6px 4px 6px;"); self.nav.addWidget(l)
        add("@home", "home", "Início")
        main = {"Todos": ("gamepad", "Biblioteca"), "Recentes": ("clock", "Recentes"), "Favoritos": ("heart", "Favoritos"), "Atualizados": ("sparkle", "Atualizados"), "Ocultos": ("eye_off", "Ocultos")}
        for n in names:
            if n in main: add(n, *main[n])
        plats, cols = [n for n in names if n in PLAT_ORDER], [n for n in names if n.startswith("📁 ")]
        if plats:
            head("LOJAS")
            for n in plats: add(n, "diamond", n, True)
        if cols:
            head("COLEÇÕES")
            for n in cols: add(n, "folder", n[2:], True)
        self.nav.addStretch(1); self.select(cur)
    def select(self, key):
        for k, b in self.items.items(): b.setChecked(k == key)
    def set_pad(self, name):
        self.pad_lbl.setText(name if name else "Nenhum controle"); self.dot.setPixmap(icon_pm("gamepad", 20, "#3ecf5a" if name else "#5b5080", 1.8))
    def set_power(self, lvl): self.batt.set_power(lvl)
    def set_community(self, c):
        """Aplica community.json ao botao: visivel/oculto, rotulo e aviso quando o convite esta invalido."""
        self.discord.setVisible(c["enabled"]); self.discord.setText("  " + c["label"]); self.discord.setToolTip(c["url"] if c["ok"] else c["message"])
        self.discord.setIcon(mkicon("discord", 22, "#a99fd6" if c["ok"] else "#6a5f94", "#ffffff"))

class ScreenSaver(QFrame):
    """Protetor de tela: toca os trailers ja baixados (sem som). Sem trailers, mostra os fundos dos jogos."""
    ANCH = [(0.06, 0.72), (0.60, 0.72), (0.06, 0.08), (0.60, 0.08)]
    def __init__(self, win):
        super().__init__(win.centralWidget()); self.win, self.items, self.i, self.k, self.pos0 = win, [], 0, 0, None
        self.setObjectName("saver"); self.setAttribute(Qt.WA_StyledBackground, True); self.setStyleSheet("#saver{background:#000;}"); self.setCursor(Qt.BlankCursor); self.hide()
        self.video = QVideoWidget(self); self.video.setAspectRatioMode(Qt.KeepAspectRatioByExpanding)
        self.img = QLabel(self); self.img.setAlignment(Qt.AlignCenter); self.img.setStyleSheet("background:transparent;")
        self.shade = QWidget(self); self.shade.setStyleSheet("background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 rgba(0,0,0,110),stop:0.5 rgba(0,0,0,0),stop:1 rgba(0,0,0,170));")
        self.clock = QLabel(self); self.clock.setStyleSheet("color:white;font:700 76px 'Segoe UI';background:transparent;")
        self.title = QLabel(self); self.title.setStyleSheet("color:#cfd7e6;font:600 18px 'Segoe UI';background:transparent;")
        self.player, self.audio = QMediaPlayer(self), QAudioOutput(self); self.audio.setVolume(0); self.player.setAudioOutput(self.audio); self.player.setVideoOutput(self.video)
        self.player.mediaStatusChanged.connect(self.on_status)
        self.rot = QTimer(self, interval=40000); self.rot.timeout.connect(self.next)
        self.drift = QTimer(self, interval=25000); self.drift.timeout.connect(self.move_text)
    def lay_out(self):
        r = self.rect(); self.video.setGeometry(r); self.img.setGeometry(r); self.shade.setGeometry(r); self.move_text(False)
    def resizeEvent(self, e): super().resizeEvent(e); self.lay_out()
    def move_text(self, advance=True):
        if advance: self.k = (self.k + 1) % len(self.ANCH)
        fx, fy = self.ANCH[self.k]; self.clock.adjustSize(); self.title.adjustSize()
        x, y = int(self.width() * fx), int(self.height() * fy); self.clock.move(x, y); self.title.move(x + 6, y + self.clock.height() + 2)
    def tick(self): self.clock.setText(time.strftime("%H:%M")); self.clock.adjustSize()
    def on_status(self, s):
        if s == QMediaPlayer.EndOfMedia and self.isVisible(): self.next()
    def next(self):
        if not self.items: self.title.setText(""); return
        g, kind, path = self.items[self.i % len(self.items)]; self.i += 1; self.title.setText(g["name"]); self.title.adjustSize()
        if kind == "video": self.img.hide(); self.video.show(); self.player.setSource(QUrl.fromLocalFile(path)); self.player.play()
        else:
            self.player.stop(); self.video.hide(); pm = QPixmap(path)
            if not pm.isNull(): self.img.setPixmap(pm.scaled(self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation))
            self.img.show()
        self.rot.start()
    def start(self):
        if self.isVisible(): return
        ok = [g for g in self.win.games if g["id"] not in CFG["hidden"]]
        vids = [(g, "video", str(p)) for g in ok if (p := CACHE / g["id"] / "trailer.mp4").exists()]
        imgs = [(g, "image", str(p)) for g in ok if (p := bg_path(g))]
        self.items = vids or imgs; random.shuffle(self.items); self.i = 0; self.pos0 = QCursor.pos()
        log.info("Protetor de tela: %d %s", len(self.items), "trailers" if vids else "fundos")
        self.setGeometry(self.parent().rect()); self.tick(); self.lay_out(); self.show(); self.raise_(); self.next(); self.rot.start(); self.drift.start()
    def stop(self): self.rot.stop(); self.drift.stop(); self.player.stop(); self.hide()

# ---------------- dialogos ----------------
class FolderList(QWidget):
    def __init__(self, title, paths):
        super().__init__(); v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.addWidget(QLabel(title))
        self.lw = QListWidget(); self.lw.addItems(paths); self.lw.setMaximumHeight(90); v.addWidget(self.lw)
        row = QHBoxLayout(); a, r = QPushButton("Adicionar pasta..."), QPushButton("Remover selecionada")
        a.clicked.connect(self.add); r.clicked.connect(self.rem); row.addWidget(a); row.addWidget(r); row.addStretch(1); v.addLayout(row)
    def add(self):
        d = QFileDialog.getExistingDirectory(self, "Escolha a pasta")
        if d: self.lw.addItem(os.path.normpath(d))
    def rem(self):
        for it in self.lw.selectedItems(): self.lw.takeItem(self.lw.row(it))
    def paths(self): return [self.lw.item(i).text() for i in range(self.lw.count())]

class Settings(QDialog):
    def __init__(self, win):
        super().__init__(win); self.win = win; self.setWindowTitle("Configurações"); self.setMinimumWidth(640); self.setStyleSheet(DLG_CSS)
        v = QVBoxLayout(self); self.tabw = tabs = QTabWidget(); v.addWidget(tabs)
        def page(title):
            w = QWidget(); l = QVBoxLayout(w); l.setSpacing(10); sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame); sc.setWidget(w); tabs.addTab(sc, title); return l
        def slider(l, text, val):
            lab, s = QLabel(), QSlider(Qt.Horizontal); s.setRange(0, 100); s.setValue(val)
            s.valueChanged.connect(lambda x: lab.setText(f"{text}: {x}%")); lab.setText(f"{text}: {val}%"); l.addWidget(lab); l.addWidget(s); return s
        def check(l, text, val): c = QCheckBox(text); c.setChecked(val); l.addWidget(c); return c
        def combo(l, text, items, cur):
            l.addWidget(QLabel(text)); c = QComboBox(); c.addItems(items); c.setCurrentText(cur if cur in items else items[0]); l.addWidget(c); return c
        g = page("Geral"); g.addWidget(QLabel("API key do SteamGridDB (steamgriddb.com > Preferences > API):"))
        self.key = QLineEdit(CFG["steamgriddb_key"]); self.key.setEchoMode(QLineEdit.Password); g.addWidget(self.key)
        self.trailer = check(g, "Tocar trailer ao focar em um jogo", CFG["play_trailer"]); self.vol = slider(g, "Volume do trailer", CFG["volume"])
        self.full = check(g, "Iniciar em tela cheia", CFG["fullscreen"])
        self.tray = check(g, "Ao fechar a janela, manter na bandeja do sistema", CFG["tray_close"])
        self.minp = check(g, "Minimizar ao iniciar um jogo (volta quando ele fechar)", CFG["min_on_play"])
        self.notify = check(g, "Avisar quando jogos da Steam forem atualizados", CFG["notify_updates"])
        self.autostart_cb = check(g, "Iniciar o launcher com o Windows", autostart.is_enabled())
        cb = QPushButton("Limpar cache de capas e trailers"); cb.clicked.connect(self.clear); g.addWidget(cb)
        lb = QPushButton("Abrir pasta de dados (config, estatísticas, cache)"); lb.clicked.connect(lambda: os.startfile(str(APP_DIR))); g.addWidget(lb)
        lg = QPushButton("Abrir pasta de logs (launcher.log)"); lg.clicked.connect(lambda: os.startfile(str(LOG_DIR))); g.addWidget(lg)
        self.msg = QLabel(""); g.addWidget(self.msg); g.addStretch(1)
        f = page("Pastas"); self.hydra = FolderList("Pastas de jogos do Hydra:", CFG["hydra_folders"]); f.addWidget(self.hydra)
        self.extra = FolderList("Outras pastas de jogos (uma subpasta por jogo):", CFG["extra_folders"]); f.addWidget(self.extra)
        self.mcd = FolderList("Pastas de instâncias do Minecraft/CurseForge (as padrão já são verificadas):", CFG["minecraft_dirs"]); f.addWidget(self.mcd)
        f.addWidget(QLabel("Steam, Epic, GOG, Amazon Games, itch.io, Microsoft Store, Ubisoft, EA, Battle.net, Riot, Xbox e FiveM são detectados sozinhos.\nPara qualquer outro jogo, use o botão ＋ da tela principal.")); f.addStretch(1)
        a = page("Aparência e som"); self.theme = combo(a, "Cor de destaque:", list(THEMES), CFG["theme"])
        self.icons = combo(a, "Ícones de botões:", ["Auto", "Xbox", "PlayStation", "Teclado"], CFG["icon_style"])
        self.snd = check(a, "Sons de navegação", CFG["sounds"]); self.svol = slider(a, "Volume dos sons", CFG["sound_volume"])
        self.home_cb = check(a, "Abrir na tela Início (destaques e jogos recentes) ao iniciar o launcher", CFG["home_screen"])
        self.ss_cb = check(a, "Protetor de tela com os trailers já baixados", CFG["screensaver"])
        self.ss_min = combo(a, "Iniciar o protetor de tela após (minutos sem usar):", ["1", "2", "5", "10", "15", "30"], str(CFG["screensaver_min"])); a.addStretch(1)
        s = page("Stream (OBS)"); self.ov = check(s, "Ativar overlay 'Jogando agora' (servidor local)", CFG["overlay"])
        url = f"http://localhost:{CFG['overlay_port']}/overlay"; lab = QLabel(f"No OBS: Fontes > Navegador > URL:\n{url}\nLargura 1280, altura 400. Fundo transparente automático.\n\nPara fonte de texto: {APP_DIR / 'now_playing.txt'}")
        lab.setTextInteractionFlags(Qt.TextSelectableByMouse); s.addWidget(lab); s.addStretch(1)
        ls = page("Lojas e metadados")
        self.sc_amz, self.sc_itch = check(ls, "Detectar jogos da Amazon Games", CFG["scan_amazon"]), check(ls, "Detectar jogos do itch.io", CFG["scan_itch"])
        self.sc_ms = check(ls, "Detectar jogos da Microsoft Store (marque abaixo o que é jogo)", CFG["scan_msstore"])
        self.msl = QListWidget(); self.msl.setMinimumHeight(120); self.ms_fill(msstore_cached()); ls.addWidget(self.msl)
        rb = QPushButton("Atualizar lista de apps da Microsoft Store"); rb.clicked.connect(self.ms_refresh); self.ms_msg = QLabel(""); ls.addWidget(rb); ls.addWidget(self.ms_msg)
        ls.addWidget(QLabel("IGDB (descrição, capa e trailer de jogos fora da Steam). Crie um app em dev.twitch.tv/console e cole as chaves.\nTrailers do IGDB vêm do YouTube: precisam do yt-dlp atualizado e do Deno (ou Node.js 22+) instalado."))
        self.igid, self.igsec = QLineEdit(CFG["igdb_id"]), QLineEdit(CFG["igdb_secret"]); self.igid.setPlaceholderText("Client ID"); self.igsec.setPlaceholderText("Client Secret"); self.igsec.setEchoMode(QLineEdit.Password)
        ls.addWidget(self.igid); ls.addWidget(self.igsec); self.use_igdb = check(ls, "Usar o IGDB", CFG["use_igdb"])
        ls.addWidget(QLabel("RAWG (alternativa gratuita; chave em rawg.io/apidocs). Dados fornecidos por RAWG (rawg.io): confira os termos de uso do serviço."))
        self.rawg = QLineEdit(CFG["rawg_key"]); self.rawg.setPlaceholderText("RAWG API key"); self.rawg.setEchoMode(QLineEdit.Password); ls.addWidget(self.rawg); self.use_rawg = check(ls, "Usar o RAWG", CFG["use_rawg"])
        ls.addWidget(QLabel("YouTube Data API (procura o trailer oficial quando IGDB/RAWG não trazem um; cada busca usa a cota diária da sua chave)."))
        self.ytkey = QLineEdit(CFG["youtube_key"]); self.ytkey.setPlaceholderText("YouTube Data API key"); self.ytkey.setEchoMode(QLineEdit.Password); ls.addWidget(self.ytkey); self.use_yt = check(ls, "Usar o YouTube", CFG["use_youtube"])
        self.offline = check(ls, "Modo offline (não consulta APIs nem baixa imagens)", CFG["offline"])
        tb = QPushButton("Testar conexão dos provedores"); tb.clicked.connect(self.test_conn); self.conn_msg = QLabel(""); self.conn_msg.setWordWrap(True); ls.addWidget(tb); ls.addWidget(self.conn_msg)
        rb2 = QPushButton("Buscar metadados de todos os jogos de novo"); rb2.clicked.connect(self.refresh_meta); ls.addWidget(rb2); ls.addStretch(1)
        pf = page("Desempenho"); self.anim = combo(pf, "Animações:", ANIMATION_LEVELS, CFG["animations"])
        pw = QLabel("“Reduzida” encurta as transições e “Desligada” remove todas. Se o Windows estiver com as animações desativadas (Acessibilidade), o launcher também não anima."); pw.setWordWrap(True); pf.addWidget(pw)
        self.diag = QLabel(""); self.diag.setWordWrap(True); self.diag.setTextInteractionFlags(Qt.TextSelectableByMouse)
        db = QPushButton("Atualizar diagnóstico"); db.clicked.connect(self.run_diag); pf.addWidget(db); pf.addWidget(self.diag); self.run_diag(); pf.addStretch(1)
        hkp = page("Atalhos globais"); self.hk_on = check(hkp, "Ativar atalhos globais (funcionam com o launcher em segundo plano)", CFG["hotkeys_enabled"]); self.hk_edits = {}
        for action, label in (("show", "Mostrar o launcher"), ("search", "Abrir a pesquisa"), ("game_mode", "Ligar/desligar o Game Mode"), ("big_picture", "Entrar/sair do Big Picture")):
            hkp.addWidget(QLabel(label)); e = QKeySequenceEdit(QKeySequence(CFG["hotkeys"].get(action, ""))); e.setMaximumSequenceLength(1); hkp.addWidget(e); self.hk_edits[action] = e
        hw = QLabel("Desligados por padrão para não interferir nos jogos. Use Ctrl, Alt, Shift ou Win + uma tecla. Se o Windows recusar uma combinação (já usada por outro programa), o launcher avisa qual. Para limpar um atalho, clique no campo e pressione Backspace."); hw.setWordWrap(True); hkp.addWidget(hw); hkp.addStretch(1)
        md = page("Modos e recomendações"); self.gm_auto = check(md, "Ligar o Game Mode automaticamente ao iniciar um jogo", CFG["game_mode_auto"]); self.gm_min = check(md, "Game Mode: minimizar o launcher", CFG["game_mode_minimize"])
        gw = QLabel("O Game Mode reduz animações, pausa os downloads de metadados e minimiza o launcher; tudo volta ao normal ao sair. Ele NÃO fecha programas, não mexe no antivírus, drivers ou serviços do Windows e não promete ganho de FPS."); gw.setWordWrap(True); md.addWidget(gw)
        gb = QPushButton("Abrir config/gamemode.json (ações externas opcionais)"); gb.clicked.connect(lambda: os.startfile(str(GAMEMODE_FILE))); md.addWidget(gb)
        md.addWidget(QLabel("Wallpaper Engine (opcional; ainda não testado em máquina real):"))
        self.we_exe, self.we_game, self.we_norm = self.path_row(md, "wallpaper64.exe ou wallpaper32.exe", CFG["wallpaper_exe"]), self.path_row(md, "Wallpaper do Game Mode (project.json)", CFG["wallpaper_game"]), self.path_row(md, "Wallpaper normal (project.json)", CFG["wallpaper_normal"])
        self.bp_cb = check(md, "Iniciar no modo Big Picture", CFG["big_picture"])
        self.recs_cb = check(md, "Recomendações locais na tela Início (usam favoritos, tempo de jogo e gêneros; nada sai do seu PC)", CFG["recommendations"])
        md.addWidget(QLabel("Gêneros preferidos (separados por vírgula):")); self.pref = QLineEdit(", ".join(CFG["pref_genres"])); md.addWidget(self.pref)
        cr = QPushButton("Limpar preferências de recomendação"); cr.clicked.connect(self.pref.clear); md.addWidget(cr); md.addStretch(1)
        mt = page("Manutenção"); mt.addWidget(QLabel(version_info()))
        for text, fn in (("Verificar integridade…", lambda: self.win.open_integrity(True)), ("Histórico de sessões…", self.show_history), ("Limpar histórico de sessões", self.clear_history),
                         ("Exportar configurações (sem chaves de API)…", self.export_cfg), ("Importar configurações…", self.import_cfg), ("Restaurar configurações padrão", self.reset_cfg),
                         ("Cancelar downloads de imagens em andamento", self.cancel_dl), ("Abrir config/community.json (botão do Discord)", lambda: os.startfile(str(COMMUNITY_FILE)))):
            b = QPushButton(text); b.clicked.connect(lambda *_, f=fn: f()); mt.addWidget(b)
        self.maint_msg = QLabel(""); self.maint_msg.setWordWrap(True); mt.addWidget(self.maint_msg); mt.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); v.addWidget(bb)
    def pad_tab(self, d): self.tabw.setCurrentIndex((self.tabw.currentIndex() + d) % self.tabw.count())
    def clear(self): self.win.clear_cache(); self.msg.setText("Cache limpo. Capas e trailers serão baixados de novo ao salvar.")
    def path_row(self, l, ph, val):
        row = QHBoxLayout(); e = QLineEdit(val); e.setPlaceholderText(ph); b = QPushButton("Escolher…")
        b.clicked.connect(lambda: e.setText(QFileDialog.getOpenFileName(self, ph, e.text() or str(Path.home()))[0] or e.text())); row.addWidget(e, 1); row.addWidget(b); l.addLayout(row); return e
    def test_conn(self):
        self.conn_msg.setText("Testando…")
        ps = [("IGDB", providers.IgdbProvider(HTTP, self.igid.text().strip(), self.igsec.text().strip())), ("RAWG", providers.RawgProvider(HTTP, self.rawg.text().strip())), ("YouTube", providers.YoutubeProvider(HTTP, self.ytkey.text().strip()))]
        def done(res):
            try: self.conn_msg.setText("Falha ao testar (veja o log)." if res is None else "\n".join(f"{n}: " + ("sem chave configurada" if ok is None else ("✔ " if ok else "✖ ") + msg) for n, (ok, msg) in res.items()))
            except RuntimeError: pass
        POOL.start(Job(lambda: {n: (p.test() if p.configured() else (None, "")) for n, p in ps}, done))
    def refresh_meta(self):
        n = 0
        for g in self.win.games:
            m = CACHE / g["id"] / "meta.json"
            try:
                d = json.loads(m.read_text("utf-8"))
                for k in ("lookup", "fetched", "igdb_done", "yt_failed"): d.pop(k, None)
                storage.write_json(m, d); n += 1
            except (OSError, ValueError): pass
        self.win.cache_cleared = True; self.conn_msg.setText(f"{n} jogo(s) serão consultados de novo quando você fechar as configurações.")
    def run_diag(self):
        try: import psutil; p = psutil.Process(); cpu, mem, th = p.cpu_percent(interval=0.3), p.memory_info().rss / 2**20, p.num_threads()
        except Exception as e: self.diag.setText(f"Diagnóstico indisponível: {e}"); return
        cache_mb = sum(f.stat().st_size for f in CACHE.rglob("*") if f.is_file()) / 2**20 if CACHE.exists() else 0.0
        snap = DM.snapshot(); act = sum(1 for t in snap if t["state"] in ("na fila", "baixando")); k = motion_scale()
        self.diag.setText(f"Memória do launcher: {mem:.0f} MB  •  CPU agora: {cpu:.0f}%  •  threads: {th}\nJogos na biblioteca: {len(self.win.games)}  •  cache: {cache_mb:.0f} MB em {sum(1 for _ in CACHE.glob('*/')) if CACHE.exists() else 0} pastas\n"
                          f"Downloads de imagens: {act} em andamento, {len(snap)} recentes  •  Game Mode: {'ligado' if self.win.gm and self.win.gm.active else 'desligado'}  •  animações: {'desligadas' if k == 0 else 'reduzidas' if k < 1 else 'normais'}")
    def show_history(self): TextDialog(self, "Histórico de sessões", history_html()).exec()
    def clear_history(self):
        if QMessageBox.question(self, "Limpar histórico", "Apagar todo o histórico de sessões?\nO tempo total jogado das estatísticas é mantido.") == QMessageBox.Yes: SESSIONS.clear(); self.maint_msg.setText("Histórico de sessões limpo.")
    def cancel_dl(self): DM.cancel_all(); self.maint_msg.setText("Downloads em andamento cancelados.")
    def export_cfg(self):
        path, _ = QFileDialog.getSaveFileName(self, "Exportar configurações", str(Path.home() / "gstx-launcher-config.json"), "JSON (*.json)")
        if path:
            try: storage.export_config(CFG, path); self.maint_msg.setText("Configurações exportadas. As chaves de API NÃO foram incluídas.")
            except OSError as e: self.maint_msg.setText(f"Não consegui exportar: {e}")
    def import_cfg(self):
        path, _ = QFileDialog.getOpenFileName(self, "Importar configurações", str(Path.home()), "JSON (*.json)")
        if not path: return
        try: new, fixes = storage.import_config(path, CFG, DEFAULTS)
        except ValueError as e: self.maint_msg.setText(f"Importação cancelada: {e}"); return
        if QMessageBox.question(self, "Importar", "Substituir as configurações atuais pelas do arquivo?\nUma cópia das atuais será guardada em config.before-import.json.") != QMessageBox.Yes: return
        storage.write_json(APP_DIR / "config.before-import.json", CFG, indent=2); CFG.clear(); CFG.update(new); save_cfg(); self.win.cache_cleared = True; self.reject()
    def reset_cfg(self):
        if QMessageBox.question(self, "Restaurar padrões", "Restaurar as configurações padrão?\nSeus favoritos, coleções, tags, jogos manuais e chaves de API são mantidos.\nUma cópia das atuais será guardada em config.before-reset.json.") != QMessageBox.Yes: return
        old = storage.reset_to_defaults(CFG, DEFAULTS); storage.write_json(APP_DIR / "config.before-reset.json", old, indent=2); save_cfg(); self.win.cache_cleared = True; self.reject()
    def accept_extra(self):
        hk = {a: e.keySequence().toString().split(",")[0].strip() for a, e in self.hk_edits.items()}
        bad = hotkeys.find_conflicts(hk) if self.hk_on.isChecked() else {}
        if bad: QMessageBox.warning(self, "Atalhos globais", "Corrija os atalhos:\n" + "\n".join(f"• {a}: {m}" for a, m in bad.items())); return False
        want = self.autostart_cb.isChecked()
        if want != autostart.is_enabled():
            ok, msg = autostart.set_enabled(want, autostart.command_line(getattr(sys, "frozen", False), sys.executable, str(Path(__file__).resolve())))
            if not ok: QMessageBox.warning(self, "Iniciar com o Windows", "Não consegui alterar: " + msg)
        CFG.update(hotkeys=hk, hotkeys_enabled=self.hk_on.isChecked(), animations=self.anim.currentText(), game_mode_auto=self.gm_auto.isChecked(), game_mode_minimize=self.gm_min.isChecked(),
                   wallpaper_exe=self.we_exe.text().strip(), wallpaper_game=self.we_game.text().strip(), wallpaper_normal=self.we_norm.text().strip(), big_picture=self.bp_cb.isChecked(),
                   recommendations=self.recs_cb.isChecked(), pref_genres=[x.strip() for x in self.pref.text().split(",") if x.strip()],
                   use_igdb=self.use_igdb.isChecked(), use_rawg=self.use_rawg.isChecked(), use_youtube=self.use_yt.isChecked(), offline=self.offline.isChecked(),
                   rawg_key=self.rawg.text().strip(), youtube_key=self.ytkey.text().strip())
        return True
    def ms_fill(self, items):
        try:
            self.msl.clear(); inc, exc = set(CFG["msstore_include"]), set(CFG["msstore_exclude"])
            for it in items or []:
                w = QListWidgetItem(it["d"]); w.setFlags(w.flags() | Qt.ItemIsUserCheckable); w.setData(Qt.UserRole, it["f"])
                w.setCheckState(Qt.Checked if (it["f"] in inc or (it["g"] and it["f"] not in exc)) else Qt.Unchecked); self.msl.addItem(w)
            if self.msl.count(): self.msl.setCurrentRow(0)
            if hasattr(self, "ms_msg"): self.ms_msg.setText(f"{self.msl.count()} apps encontrados." if self.msl.count() else "Nenhum app encontrado (ou ainda não escaneado).")
        except RuntimeError: pass
    def ms_refresh(self): self.ms_msg.setText("Procurando apps..."); POOL.start(Job(lambda: msstore_candidates(True), self.ms_fill))
    def save_ms(self):
        if not self.msl.count(): return
        inc, exc = [], []
        for i in range(self.msl.count()):
            it = self.msl.item(i); (inc if it.checkState() == Qt.Checked else exc).append(it.data(Qt.UserRole))
        CFG.update(msstore_include=inc, msstore_exclude=exc)
    def accept(self):
        if not self.accept_extra(): return
        CFG.update(steamgriddb_key=self.key.text().strip(), play_trailer=self.trailer.isChecked(), volume=self.vol.value(), fullscreen=self.full.isChecked(),
                   tray_close=self.tray.isChecked(), min_on_play=self.minp.isChecked(), hydra_folders=self.hydra.paths(), extra_folders=self.extra.paths(),
                   minecraft_dirs=self.mcd.paths(), theme=self.theme.currentText(), icon_style=self.icons.currentText(), sounds=self.snd.isChecked(),
                   sound_volume=self.svol.value(), overlay=self.ov.isChecked(),
                   notify_updates=self.notify.isChecked(), home_screen=self.home_cb.isChecked(), screensaver=self.ss_cb.isChecked(), screensaver_min=int(self.ss_min.currentText()),
                   scan_amazon=self.sc_amz.isChecked(), scan_itch=self.sc_itch.isChecked(), scan_msstore=self.sc_ms.isChecked(),
                   igdb_id=self.igid.text().strip(), igdb_secret=self.igsec.text().strip())
        self.save_ms()
        save_cfg(); super().accept()

class AddGame(QDialog):
    def __init__(self, win):
        super().__init__(win); self.setWindowTitle("Adicionar jogo"); self.setMinimumWidth(520); self.setStyleSheet(DLG_CSS); v = QVBoxLayout(self)
        self.name, self.exe, self.cover = QLineEdit(), QLineEdit(), QLineEdit()
        for lab, ed, fn in (("Nome do jogo:", self.name, None), ("Executável ou atalho (.exe, .lnk, .url):", self.exe, self.pick_exe), ("Capa (opcional, PNG/JPG):", self.cover, self.pick_cover)):
            v.addWidget(QLabel(lab)); h = QHBoxLayout(); h.addWidget(ed)
            if fn: b = QPushButton("Procurar..."); b.clicked.connect(fn); h.addWidget(b)
            v.addLayout(h)
        self.err = QLabel(""); self.err.setStyleSheet("color:#ff7a85;"); v.addWidget(self.err)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); v.addWidget(bb)
    def pick_exe(self):
        f, _ = QFileDialog.getOpenFileName(self, "Escolha o executável", "", "Programas (*.exe *.lnk *.url *.bat);;Todos (*.*)")
        if f:
            self.exe.setText(os.path.normpath(f))
            if not self.name.text(): self.name.setText(Path(f).stem)
    def pick_cover(self):
        f, _ = QFileDialog.getOpenFileName(self, "Escolha a capa", "", "Imagens (*.png *.jpg *.jpeg *.webp *.bmp)")
        if f: self.cover.setText(os.path.normpath(f))
    def accept(self):
        n, e = self.name.text().strip(), self.exe.text().strip()
        if not n or not os.path.exists(e): self.err.setText("Informe um nome e um executável que exista."); return
        i = "manual_" + hashlib.md5((n + e).encode()).hexdigest()[:8]; CFG["manual_games"].append(dict(id=i, name=n, exe=e))
        c = self.cover.text().strip()
        if c and os.path.exists(c): shutil.copy(c, COVERS / f"{i}.img")
        save_cfg(); super().accept()

class Organize(QDialog):
    def __init__(self, win, g):
        super().__init__(win); self.g, self.deleted = g, set(); self.setWindowTitle(f"Coleções e tags - {g['name']}"); self.setMinimumWidth(480); self.setStyleSheet(DLG_CSS)
        v = QVBoxLayout(self); v.addWidget(QLabel("Coleções (marque as que incluem este jogo):"))
        self.cols = QListWidget(); self.cols.setMaximumHeight(150); v.addWidget(self.cols)
        for name, ids in CFG["collections"].items(): self.add_item(name, g["id"] in ids)
        row = QHBoxLayout(); self.new = QLineEdit(); self.new.setPlaceholderText("Nova coleção (ex: Co-op, Zerados)")
        add, rem = QPushButton("Criar"), QPushButton("Excluir selecionada"); add.clicked.connect(self.create); rem.clicked.connect(self.delete)
        row.addWidget(self.new, 1); row.addWidget(add); row.addWidget(rem); v.addLayout(row)
        v.addWidget(QLabel("Tags (separadas por vírgula; busque com # na busca):")); self.tags = QLineEdit(", ".join(CFG["tags"].get(g["id"], []))); v.addWidget(self.tags)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); v.addWidget(bb)
    def add_item(self, name, on):
        it = QListWidgetItem(name); it.setFlags(it.flags() | Qt.ItemIsUserCheckable); it.setCheckState(Qt.Checked if on else Qt.Unchecked); self.cols.addItem(it)
    def create(self):
        n = self.new.text().strip()
        if n and n not in [self.cols.item(i).text() for i in range(self.cols.count())]: self.add_item(n, True); self.new.clear()
    def delete(self):
        for it in self.cols.selectedItems(): self.deleted.add(it.text()); self.cols.takeItem(self.cols.row(it))
    def accept(self):
        for n in self.deleted: CFG["collections"].pop(n, None)
        for i in range(self.cols.count()):
            it = self.cols.item(i); ids = CFG["collections"].setdefault(it.text(), []); on = it.checkState() == Qt.Checked
            if on and self.g["id"] not in ids: ids.append(self.g["id"])
            elif not on and self.g["id"] in ids: ids.remove(self.g["id"])
        tags = [t.strip().lstrip("#") for t in self.tags.text().split(",") if t.strip()]
        if tags: CFG["tags"][self.g["id"]] = tags
        else: CFG["tags"].pop(self.g["id"], None)
        save_cfg(); super().accept()

# ---------------- janela principal ----------------
PAD_NAMES = ("A", "B", "X", "Y", "LB", "RB", "view", "menu", "L3", "R3")
PAD_MAP = {"xbox": dict(A=0, B=1, X=2, Y=3, LB=4, RB=5, view=6, menu=7, L3=8, R3=9), "ps": dict(A=0, B=1, X=2, Y=3, LB=9, RB=10, view=4, menu=6, L3=7, R3=8)}

GENRE_CACHE = {}
def genres_of(gid):
    """Generos do jogo (lidos uma vez do meta.json em cache)."""
    if gid not in GENRE_CACHE:
        try: GENRE_CACHE[gid] = [x.strip() for x in (json.loads((CACHE / gid / "meta.json").read_text("utf-8")).get("genres") or "").split(",") if x.strip()]
        except (OSError, ValueError): GENRE_CACHE[gid] = []
    return GENRE_CACHE[gid]
def search_ctx(): return core_search.Context(tags=CFG["tags"], genres=genres_of, favorites=set(CFG["favorites"]), collections=CFG["collections"], stats=STATS)
def fmt_dur(s): return "menos de 1 min" if s < 60 else f"{s // 60} min" if s < 3600 else f"{s // 3600}h {s % 3600 // 60:02d}min"
def open_url(u):
    """Abre um link no navegador padrao (so http/https)."""
    if security.is_web_url(u): return webbrowser.open(u)
    log.warning("Link recusado: %r", u); return False

def desktop_dir():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            return Path(os.path.expandvars(winreg.QueryValueEx(k, "Desktop")[0]))
    except Exception: return Path.home() / "Desktop"

def make_lnk(path, target, args="", workdir=""):
    q = lambda s: str(s).replace("'", "''")
    ps = f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{q(path)}');$s.TargetPath='{q(target)}';$s.Arguments='{q(args)}';$s.WorkingDirectory='{q(workdir)}';$s.Save()"
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True, creationflags=0x08000000, timeout=25)

def store_url(g):
    sid = g.get("steam_id") or read_meta(g).get("steam_id")
    return f"https://store.steampowered.com/app/{sid}" if sid else None

def http_bytes(url):
    r = requests.get(url, timeout=20); r.raise_for_status(); return r.content

def sgdb_game_id(g):
    meta = read_meta(g)
    if meta.get("sgdb_id"): return meta["sgdb_id"]
    sg = (sgdb_get("/search/autocomplete/" + requests.utils.quote(g["name"])) or [{}])[0].get("id")
    if sg: meta["sgdb_id"] = sg; (gdir(g) / "meta.json").write_text(json.dumps(meta), "utf-8")
    return sg

def gallery_items(g, kind):
    if not CFG["steamgriddb_key"]: return "Configure sua chave do SteamGridDB em Configurações para usar a galeria."
    sg = sgdb_game_id(g)
    if not sg: return "Jogo não encontrado no SteamGridDB."
    data = sgdb_get(f"/grids/game/{sg}?dimensions=600x900,342x482&types=static&nsfw=false" if kind == "grid" else f"/heroes/game/{sg}?types=static&nsfw=false")
    return [dict(url=x["url"], thumb=x.get("thumb") or x["url"]) for x in data[:40]] or "Nenhuma imagem encontrada para este jogo."

# ---------------- duplicados, saves, resumo semanal ----------------
ALSO = {}   # id do jogo -> plataformas onde ele tambem existe
def build_also(games):
    grp = {}
    for g in games:
        n = norm_name(g["name"])
        if len(n) >= 3: grp.setdefault(n, []).append(g)
    out = {}
    for gs in grp.values():
        plats = {x["platform"] for x in gs}
        if len(plats) > 1:
            for g in gs: out[g["id"]] = sorted(plats - {g["platform"]}, key=lambda p: PLAT_ORDER.index(p) if p in PLAT_ORDER else 99)
    return out

def draw_pill(p, x, y, text, bg, fg, maxw):
    f = QFont("Segoe UI", 8); f.setWeight(QFont.Bold); p.setFont(f); fm = p.fontMetrics()
    t = fm.elidedText(text, Qt.ElideRight, int(max(30, maxw - 14))); w = fm.horizontalAdvance(t) + 14
    p.setPen(Qt.NoPen); p.setBrush(bg); p.drawRoundedRect(QRectF(x, y, w, 18), 9, 9)
    p.setPen(fg); p.drawText(QRectF(x, y, w, 18), Qt.AlignCenter, t); return y + 22

def wiki_url(g): return "https://www.pcgamingwiki.com/w/index.php?search=" + requests.utils.quote(g["name"])

SAVE_CACHE, SAVE_SKIP = {}, {"temp", "packages", "microsoft", "google", "cache", "crashdumps", "d3dscache", "nvidia", "programs"}
def save_dirs(g):
    """Procura pastas de saves/configuracoes nos lugares comuns do Windows (nome do jogo ou da pasta de instalacao)."""
    if g["id"] in SAVE_CACHE: return [x for x in SAVE_CACHE[g["id"]] if x[1].is_dir()]
    names = {norm_name(g["name"])}
    if g.get("install_dir"): names.add(norm_name(Path(g["install_dir"]).name))
    names = {n for n in names if len(n) >= 3}
    h, out, seen = Path.home(), [], set()
    def ok(folder): fn = norm_name(folder); return any(fn == n or (len(n) >= 6 and n in fn) for n in names)
    def add(label, p):
        if p.is_dir() and str(p).lower() not in seen: seen.add(str(p).lower()); out.append((label, p))
    def look(parent, depth):
        try: subs = [x for x in parent.iterdir() if x.is_dir()]
        except OSError: return
        for x in subs:
            if ok(x.name): add(str(x).replace(str(h), "~"), x)
            elif depth > 1 and x.name.lower() not in SAVE_SKIP: look(x, depth - 1)
    docs = [h / "Documents"] + ([Path(os.environ["OneDrive"]) / "Documents"] if os.environ.get("OneDrive") else [])
    for d in docs: look(d / "My Games", 1); look(d, 1)
    look(h / "Saved Games", 1)
    for k in ("LOCALAPPDATA", "APPDATA"):
        if os.environ.get(k): look(Path(os.environ[k]), 2)
    look(h / "AppData" / "LocalLow", 2)
    sid, root = g.get("steam_id"), steam_root()
    if sid and root:
        for u in (root / "userdata").glob("*"): add("Steam (dados locais / nuvem)", u / sid)
    SAVE_CACHE[g["id"]] = out; return out

def week_summary():
    today, by_day = datetime.date.today(), {}
    for s_ in STATS.values():
        for k, v in s_.get("days", {}).items(): by_day[k] = by_day.get(k, 0) + v
    iso = lambda i: (today - datetime.timedelta(days=i)).isoformat()
    wk, prev = [iso(i) for i in range(7)], [iso(i) for i in range(7, 14)]
    week, before = sum(by_day.get(k, 0) for k in wk), sum(by_day.get(k, 0) for k in prev)
    per = {i: sum(s_.get("days", {}).get(k, 0) for k in wk) for i, s_ in STATS.items()}
    per = {i: v for i, v in per.items() if v > 0}
    top = max(per.items(), key=lambda x: x[1], default=None)
    days = []
    for k, v in by_day.items():
        try:
            if v > 0: days.append(datetime.date.fromisoformat(k))
        except ValueError: pass
    best = cur = 0; last = None
    for d in sorted(days):
        cur = cur + 1 if last and (d - last).days == 1 else 1; best = max(best, cur); last = d
    streak, d = 0, today if by_day.get(today.isoformat(), 0) > 0 else today - datetime.timedelta(days=1)
    while by_day.get(d.isoformat(), 0) > 0: streak += 1; d -= datetime.timedelta(days=1)
    return dict(week=week, before=before, top=top, games=len(per), active=sum(1 for k in wk if by_day.get(k, 0) > 0), streak=streak, best=best, avg=week // 7)

def week_html(games):
    w = week_summary(); names = {g["id"]: g["name"] for g in games}; esc = lambda t: t.replace("&", "&amp;").replace("<", "&lt;")
    if not w["week"] and not w["best"]: return "<span style='color:#7d889c'>Resumo da semana: jogue algo e volte aqui.</span>"
    var = ""
    if w["before"] > 0:
        pct = round((w["week"] - w["before"]) * 100 / w["before"]); var = f" ({'↑' if pct >= 0 else '↓'} {abs(pct)}% vs semana anterior)"
    elif w["week"] > 0: var = " (semana anterior sem jogos)"
    parts = [f"<b style='color:#b79bff'>Semana:</b> {fmt_time(w['week']) if w['week'] else '—'}{var}"]
    if w["top"]: parts.append(f"Mais jogado: <b>{esc(names.get(w['top'][0], w['top'][0]))}</b> ({fmt_time(w['top'][1])})")
    parts += [f"Dias jogados: {w['active']}/7", f"Sequência: <b>{w['streak']}</b> {'dia' if w['streak'] == 1 else 'dias'} (recorde {w['best']})"]
    if w["week"]: parts.append(f"Média: {fmt_time(w['avg'])}/dia")
    return "  •  ".join(parts)

class Toast(QLabel):
    def __init__(self, parent):
        super().__init__(parent); self.setWordWrap(True); self.setMaximumWidth(720); self.hide()
        self.tm = QTimer(self, singleShot=True); self.tm.timeout.connect(self.hide)
    def say(self, text, ms=4200):
        self.setStyleSheet(f"background:rgba(16,22,34,242);color:white;border:1px solid {accent()};border-radius:10px;padding:12px 22px;font:600 14px 'Segoe UI';")
        self.setText(text); self.adjustSize(); self.move(max(10, (self.parent().width() - self.width()) // 2), 76); self.show(); self.raise_(); self.tm.start(ms)

class ListMenu(QDialog):
    def __init__(self, win, title, entries):
        super().__init__(win); self.entries, self.chosen = entries, None; self.setWindowTitle(title)
        self.setStyleSheet(DLG_CSS + f"QListWidget{{font:16px 'Segoe UI';}}QListWidget::item{{padding:10px;}}QListWidget::item:selected{{background:{accent()};color:#08101c;}}")
        v = QVBoxLayout(self); t = QLabel(title); t.setStyleSheet("font:700 18px 'Segoe UI';color:white;"); t.setWordWrap(True); v.addWidget(t)
        self.lw = QListWidget()
        self.lw.setIconSize(QSize(20, 20))
        for label, _ in entries:
            nm, txt = split_icon(label); it = QListWidgetItem(txt)
            if nm: it.setIcon(mkicon(nm, 20, "#cfc6ee", "#08101c", "#08101c"))
            self.lw.addItem(it)
        self.lw.setCurrentRow(0); self.lw.itemActivated.connect(lambda _: self.pick()); v.addWidget(self.lw)
        self.setMinimumWidth(430); self.lw.setMinimumHeight(min(52 * len(entries) + 8, 540)); self.lw.setFocus()
    def pick(self):
        r = self.lw.currentRow(); self.chosen = self.entries[r][1] if r >= 0 else None; self.accept()
    def pad_input(self, a):
        if a == "up": self.lw.setCurrentRow(max(0, self.lw.currentRow() - 1))
        elif a == "down": self.lw.setCurrentRow(min(self.lw.count() - 1, self.lw.currentRow() + 1))
        elif a == "A": self.pick()
        elif a in ("B", "menu"): self.reject()

class VirtualKeyboard(QDialog):
    ROWS = [list("1234567890"), list("qwertyuiop"), list("asdfghjkl-"), list("zxcvbnm.:/"), ["⇧", "Espaço", "⌫", "OK"]]
    SPANS = {"⇧": (0, 2), "Espaço": (2, 5), "⌫": (7, 2), "OK": (9, 1)}
    def __init__(self, win, text="", title="Digite"):
        super().__init__(win); self.setWindowTitle(title); self.setStyleSheet(DLG_CSS); self.shift, self.r, self.c = False, 1, 0
        v = QVBoxLayout(self); lab = QLabel(title); lab.setStyleSheet("font:700 16px 'Segoe UI';color:white;"); v.addWidget(lab)
        self.edit = QLineEdit(text); self.edit.setStyleSheet("font:20px 'Segoe UI';padding:10px;"); self.edit.returnPressed.connect(self.accept); v.addWidget(self.edit)
        grid = QGridLayout(); grid.setSpacing(6); v.addLayout(grid); self.btns = []
        for r, row in enumerate(self.ROWS):
            line = []
            for c, k in enumerate(row):
                b = QPushButton(k); b.setFocusPolicy(Qt.NoFocus); b.setMinimumSize(54, 48); b.clicked.connect(lambda _=False, k=k: self.press(k))
                col, span = self.SPANS.get(k, (c, 1)); grid.addWidget(b, r, col, 1, span); line.append(b)
            self.btns.append(line)
        v.addWidget(QLabel("Ⓐ digitar    Ⓧ apagar    Ⓨ espaço    LB/RB maiúsculas    Start confirmar    Ⓑ cancelar".replace("Ⓐ", "A").replace("Ⓧ", "X").replace("Ⓨ", "Y").replace("Ⓑ", "B")))
        self.setMinimumWidth(660); self.refresh(); self.edit.setFocus()
    def label(self, k): return k.upper() if self.shift and len(k) == 1 else k
    def refresh(self):
        for r, line in enumerate(self.btns):
            for c, b in enumerate(line):
                b.setText(self.label(self.ROWS[r][c])); b.setStyleSheet(f"background:{accent()};color:#08101c;" if (r, c) == (self.r, self.c) else "")
    def press(self, k):
        if k == "⇧": self.shift = not self.shift
        elif k == "Espaço": self.edit.insert(" ")
        elif k == "⌫": self.edit.backspace()
        elif k == "OK": self.accept(); return
        else: self.edit.insert(self.label(k))
        self.refresh()
    def pad_input(self, a):
        if a in ("up", "down"): self.r = max(0, min(len(self.ROWS) - 1, self.r + (1 if a == "down" else -1)))
        elif a in ("left", "right"): self.c += 1 if a == "right" else -1
        elif a == "A": self.press(self.ROWS[self.r][min(self.c, len(self.ROWS[self.r]) - 1)]); return
        elif a == "X": self.edit.backspace()
        elif a == "Y": self.edit.insert(" ")
        elif a in ("LB", "RB"): self.shift = not self.shift
        elif a == "menu": self.accept(); return
        elif a == "B": self.reject(); return
        self.c = max(0, min(len(self.ROWS[self.r]) - 1, self.c)); self.refresh()

class ServerEdit(QDialog):
    def __init__(self, parent, s=None):
        super().__init__(parent); self.setWindowTitle("Servidor FiveM"); self.setStyleSheet(DLG_CSS); self.setMinimumWidth(500); s = s or {}
        v = QVBoxLayout(self); self.name, self.addr = QLineEdit(s.get("name", "")), QLineEdit(s.get("addr", ""))
        v.addWidget(QLabel("Nome do servidor:")); v.addWidget(self.name)
        v.addWidget(QLabel("Endereço (ip:porta, cfx.re/join/código ou link do servidor):")); v.addWidget(self.addr)
        self.err = QLabel(""); self.err.setStyleSheet("color:#ff7a85;"); v.addWidget(self.err)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); v.addWidget(bb)
    def accept(self):
        if not self.name.text().strip() or not fivem_addr(self.addr.text()): self.err.setText("Preencha o nome e o endereço."); return
        super().accept()
    def result_dict(self): return dict(name=self.name.text().strip(), addr=self.addr.text().strip())

class ServersHub(QDialog):
    def __init__(self, win):
        super().__init__(win); self.win, self.mc = win, []; self.setWindowTitle("Servidores"); self.setMinimumSize(780, 540)
        self.setStyleSheet(DLG_CSS + f"QListWidget{{font:15px 'Segoe UI';}}QListWidget::item{{padding:9px;}}QListWidget::item:selected{{background:{accent()};color:#08101c;}}")
        v = QVBoxLayout(self); self.tabw = QTabWidget(); v.addWidget(self.tabw, 1)
        def buttons(items):
            row = QHBoxLayout()
            for txt, fn in items:
                b = QPushButton(txt); b.setFocusPolicy(Qt.NoFocus); b.clicked.connect(lambda _=False, fn=fn: fn()); row.addWidget(b)
            row.addStretch(1); return row
        f = QWidget(); fl = QVBoxLayout(f); self.flist = QListWidget(); self.flist.itemActivated.connect(lambda _: self.connect()); fl.addWidget(self.flist, 1)
        fl.addLayout(buttons((("▶ Conectar", self.connect), ("Adicionar", self.add), ("Editar", self.edit), ("Remover", self.remove), ("Abrir FiveM", self.open_fivem))))
        fl.addWidget(QLabel("Controle: A conectar  •  X adicionar  •  Y editar  •  Select remover  •  LB/RB trocar aba  •  B fechar"))
        m = QWidget(); ml = QVBoxLayout(m); self.mstat = QLabel(""); ml.addWidget(self.mstat)
        self.mlist = QListWidget(); self.mlist.itemActivated.connect(lambda _: self.copy()); ml.addWidget(self.mlist, 1)
        ml.addLayout(buttons((("Copiar endereço", self.copy), ("Abrir CurseForge", self.win.open_curseforge), ("Atualizar", self.load_mc))))
        ml.addWidget(QLabel("Os servidores vêm da lista salva do jogo e dos logs das suas instâncias.  Controle: A copiar  •  LB/RB trocar aba  •  B fechar"))
        self.tabw.addTab(f, "FiveM"); self.tabw.addTab(m, "Minecraft"); self.fill(); self.load_mc(); self.flist.setFocus()
    def fill(self):
        self.flist.clear(); lst = CFG["fivem_servers"]
        for i in sorted(range(len(lst)), key=lambda i: (-lst[i].get("last", 0), lst[i]["name"].lower())):
            it = QListWidgetItem(f"{lst[i]['name']}        {lst[i]['addr']}"); it.setData(Qt.UserRole, i); self.flist.addItem(it)
        if lst: self.flist.setCurrentRow(0)
    def cur_idx(self, lw):
        it = lw.currentItem(); return it.data(Qt.UserRole) if it else None
    def connect(self):
        i = self.cur_idx(self.flist)
        if i is None: return
        s = CFG["fivem_servers"][i]
        try: os.startfile("fivem://connect/" + fivem_addr(s["addr"]))
        except Exception as e: log.exception("fivem connect"); self.win.toast(f"Não consegui abrir o FiveM: {e}"); return
        s["last"] = int(time.time()); save_cfg(); self.win.toast(f"Conectando em {s['name']}..."); self.accept()
    def add(self):
        d = ServerEdit(self)
        if d.exec(): CFG["fivem_servers"].append(dict(d.result_dict(), last=0)); save_cfg(); self.fill()
    def edit(self):
        i = self.cur_idx(self.flist)
        if i is None: return
        d = ServerEdit(self, CFG["fivem_servers"][i])
        if d.exec(): CFG["fivem_servers"][i].update(d.result_dict()); save_cfg(); self.fill()
    def remove(self):
        i = self.cur_idx(self.flist)
        if i is not None: CFG["fivem_servers"].pop(i); save_cfg(); self.fill()
    def open_fivem(self):
        exe = Path(os.environ.get("LOCALAPPDATA", "")) / "FiveM" / "FiveM.exe"
        if exe.exists(): subprocess.Popen([str(exe)], cwd=str(exe.parent)); self.win.toast("Abrindo o FiveM...")
        else: self.win.toast("FiveM não encontrado em %LOCALAPPDATA%\\FiveM.")
    def load_mc(self):
        self.mstat.setText("Procurando servidores nas suas instâncias..."); self.mlist.clear(); POOL.start(Job(mc_servers, self.mc_loaded))
    def mc_loaded(self, res):
        try:
            self.mc = res or []; self.mlist.clear()
            for i, s in enumerate(self.mc):
                it = QListWidgetItem(f"{s['name']}        {s['addr']}        {str(s['joins']) + ' conexões' if s['joins'] else 'só na lista'}        [{s['where']}]"); it.setData(Qt.UserRole, i); self.mlist.addItem(it)
            self.mstat.setText(f"{len(self.mc)} servidores encontrados." if self.mc else "Nenhum servidor encontrado. Confira as pastas de instâncias em Configurações > Pastas.")
            if self.mc: self.mlist.setCurrentRow(0)
        except RuntimeError: pass
    def copy(self):
        i = self.cur_idx(self.mlist)
        if i is not None: QApplication.clipboard().setText(self.mc[i]["addr"]); self.win.toast(f"Endereço copiado: {self.mc[i]['addr']}")
    def pad_input(self, a):
        fiv = self.tabw.currentIndex() == 0; lw = self.flist if fiv else self.mlist
        if a == "up": lw.setCurrentRow(max(0, lw.currentRow() - 1))
        elif a == "down": lw.setCurrentRow(min(lw.count() - 1, lw.currentRow() + 1))
        elif a in ("LB", "RB"): self.tabw.setCurrentIndex(1 - self.tabw.currentIndex())
        elif a == "A": self.connect() if fiv else self.copy()
        elif a == "X" and fiv: self.add()
        elif a == "Y" and fiv: self.edit()
        elif a == "view" and fiv: self.remove()
        elif a in ("B", "menu"): self.reject()

class Gallery(QDialog):
    def __init__(self, win, g):
        super().__init__(win); self.win, self.g, self.kind, self.items = win, g, "grid", []; self.setWindowTitle(f"Galeria - {g['name']}"); self.resize(1000, 660)
        self.setStyleSheet(DLG_CSS + f"QListWidget::item:selected{{background:{accent()};border-radius:8px;}}QTabBar::tab{{padding:8px 18px;}}")
        v = QVBoxLayout(self); self.tabs = QTabBar(); self.tabs.setFocusPolicy(Qt.NoFocus); self.tabs.addTab("Capas"); self.tabs.addTab("Banners de fundo"); v.addWidget(self.tabs)
        self.lw = QListWidget(); self.lw.setViewMode(QListWidget.IconMode); self.lw.setResizeMode(QListWidget.Adjust); self.lw.setMovement(QListWidget.Static)
        self.lw.setSpacing(10); self.lw.itemActivated.connect(lambda _: self.choose()); v.addWidget(self.lw, 1)
        self.status = QLabel(""); v.addWidget(self.status); row = QHBoxLayout()
        for txt, fn in (("Escolher do computador...", self.from_disk), ("Restaurar padrão", self.restore), ("Fechar", self.accept)):
            b = QPushButton(txt); b.setFocusPolicy(Qt.NoFocus); b.clicked.connect(lambda _=False, fn=fn: fn()); row.addWidget(b)
        row.addStretch(1); v.addLayout(row)
        v.addWidget(QLabel("Enter ou duplo clique aplica a imagem.  Controle: A aplicar  •  Y restaurar padrão  •  LB/RB trocar aba  •  B fechar"))
        self.tabs.currentChanged.connect(self.load); self.load()
    def dest(self, kind=None): return COVERS / (f"{self.g['id']}.img" if (kind or self.kind) == "grid" else f"{self.g['id']}_bg.img")
    def load(self, *_):
        self.kind = "grid" if self.tabs.currentIndex() == 0 else "hero"; self.lw.clear(); self.items = []; self.status.setText("Buscando imagens no SteamGridDB...")
        self.lw.setIconSize(QSize(150, 225) if self.kind == "grid" else QSize(330, 128)); k, g = self.kind, self.g
        POOL.start(Job(lambda: (k, gallery_items(g, k)), self.items_ready))
    def items_ready(self, res):
        try:
            if not res: self.status.setText("Falha ao buscar (veja o log)."); return
            k, items = res
            if k != self.kind: return
            if isinstance(items, str): self.status.setText(items); return
            self.items = items; self.status.setText(f"{len(items)} imagens. Escolha uma.")
            for i, it in enumerate(items):
                self.lw.addItem(QListWidgetItem("")); POOL.start(Job(lambda i=i, u=it["thumb"]: (k, i, http_bytes(u)), self.thumb_ready))
            self.lw.setCurrentRow(0)
        except RuntimeError: pass
    def thumb_ready(self, res):
        try:
            if not res: return
            k, i, data = res; pm = QPixmap()
            if k == self.kind and pm.loadFromData(data) and i < self.lw.count(): self.lw.item(i).setIcon(QIcon(pm))
        except RuntimeError: pass
    def choose(self):
        r = self.lw.currentRow()
        if not 0 <= r < len(self.items): return
        k, url, dest = self.kind, self.items[r]["url"], self.dest(); self.status.setText("Baixando imagem...")
        POOL.start(Job(lambda: (dest.write_bytes(http_bytes(url)), k)[1], self.saved))
    def saved(self, res):
        try:
            self.status.setText("Aplicado!" if res else "Falha ao baixar a imagem (veja o log)."); self.win.refresh_visuals(self.g)
        except RuntimeError: pass
    def from_disk(self):
        f, _ = QFileDialog.getOpenFileName(self, "Escolha a imagem", "", "Imagens (*.png *.jpg *.jpeg *.webp *.bmp)")
        if f: shutil.copy(f, self.dest()); self.status.setText("Aplicado!"); self.win.refresh_visuals(self.g)
    def restore(self):
        self.dest().unlink(missing_ok=True); self.status.setText("Padrão restaurado."); self.win.refresh_visuals(self.g)
    def pad_input(self, a):
        if a in ("left", "right", "up", "down"):
            key = {"left": Qt.Key_Left, "right": Qt.Key_Right, "up": Qt.Key_Up, "down": Qt.Key_Down}[a]
            for t in (QEvent.KeyPress, QEvent.KeyRelease): QApplication.sendEvent(self.lw, QKeyEvent(t, key, Qt.NoModifier))
        elif a == "A": self.choose()
        elif a in ("LB", "RB"): self.tabs.setCurrentIndex(1 - self.tabs.currentIndex())
        elif a == "Y": self.restore()
        elif a == "B": self.reject()

class TextDialog(QDialog):
    """Janela simples com texto HTML e botoes (usada pelo relatorio de integridade e pelo historico)."""
    def __init__(self, parent, title, html, buttons=()):
        super().__init__(parent); self.setWindowTitle(title); self.setMinimumSize(660, 500); self.setStyleSheet(DLG_CSS); v = QVBoxLayout(self)
        self.view = QTextBrowser(); self.view.setOpenLinks(False); self.view.setHtml(html); v.addWidget(self.view, 1)
        row, self.btns = QHBoxLayout(), {}
        for key, label in buttons: b = QPushButton(label); row.addWidget(b); self.btns[key] = b
        row.addStretch(1); c = QPushButton("Fechar"); c.clicked.connect(self.accept); row.addWidget(c); v.addLayout(row)
    def set_html(self, html): self.view.setHtml(html)

def html_esc(t): return str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
STATUS_UI = {"ok": ("✔", "#3ecf5a", "OK"), "aviso": ("▲", "#ffb938", "Aviso"), "erro": ("✖", "#ff5469", "Erro"), "pulado": ("○", "#8d98ad", "Não verificado")}
def report_html(checks, done=()):
    esc = html_esc
    n = {k: sum(1 for c in checks if c.status == k) for k in STATUS_UI}
    rows = "".join(f"<p style='margin:6px 0'><b style='color:{STATUS_UI[c.status][1]}'>{STATUS_UI[c.status][0]} {esc(c.name)}</b> — {STATUS_UI[c.status][2]}<br><span style='color:#b7aedb'>{esc(c.detail)}</span></p>" for c in checks)
    fixed = ("<h3>Reparos executados</h3>" + "".join(f"<p>• {esc(d)}</p>" for d in done)) if done else ""
    return f"<p><b>{n['ok']}</b> ok • <b>{n['aviso']}</b> avisos • <b>{n['erro']}</b> erros • <b>{n['pulado']}</b> não verificados</p>{rows}{fixed}"

def history_html():
    rows = SESSIONS.recent(200)
    if not rows: return "<p>Nenhuma sessão registrada ainda. As sessões aparecem aqui depois que o launcher detectar o jogo em execução.</p>"
    body = "".join(f"<tr><td>{time.strftime('%d/%m/%Y %H:%M', time.localtime(x['start']))}</td><td>&nbsp;{html_esc(x['name'])}&nbsp;</td><td>{'~' if x.get('estimated') else ''}{fmt_dur(x['secs'])}</td></tr>" for x in rows)
    return f"<p>Últimas {len(rows)} sessões. “~” = duração estimada (o launcher foi fechado antes do jogo terminar).</p><table cellpadding='4'>{body}</table>"

def version_info():
    try: import PySide6; q = PySide6.__version__
    except Exception: q = "?"
    try: import yt_dlp.version as yv; y = yv.__version__
    except Exception: y = "não instalado"
    return f"GSTX Launcher {VERSION} • Python {sys.version.split()[0]} • PySide6 {q} • yt-dlp {y}"

class _FlagHook:
    """Game Mode: animacoes desligadas e downloads de metadados pausados (volta ao normal ao sair)."""
    def enter(self): GAME["reduced"], GAME["paused"] = True, True
    def exit(self): GAME["reduced"], GAME["paused"] = False, False
class _WindowHook:
    def __init__(self, win): self.win, self.hid = win, False
    def enter(self):
        if CFG["game_mode_minimize"] and self.win.isVisible() and not self.win.isMinimized(): self.win.showMinimized(); self.hid = True
    def exit(self):
        if self.hid: self.hid = False; self.win.restore()
class _WallpaperHook:
    """Opcional: troca o wallpaper do Wallpaper Engine ao entrar/sair (precisa do .exe e dos wallpapers configurados)."""
    def _apply(self, project):
        cmd, msg = gamemode.wallpaper_command(CFG["wallpaper_exe"], project)
        if not cmd: log.warning("Wallpaper Engine: %s", msg); return
        try: subprocess.Popen(cmd, shell=False, creationflags=0x08000000)
        except Exception as e: log.warning("Wallpaper Engine: %s", e)
    def enter(self):
        if CFG["wallpaper_exe"] and CFG["wallpaper_game"]: self._apply(CFG["wallpaper_game"])
    def exit(self):
        if CFG["wallpaper_exe"] and CFG["wallpaper_normal"]: self._apply(CFG["wallpaper_normal"])

class HotkeyFilter(QAbstractNativeEventFilter):
    """Recebe o WM_HOTKEY do Windows e avisa o launcher."""
    def __init__(self, cb): super().__init__(); self.cb = cb
    def nativeEventFilter(self, event_type, message):
        if sys.platform == "win32":
            try:
                if bytes(event_type) == b"windows_generic_MSG":
                    import ctypes.wintypes as wt; msg = wt.MSG.from_address(int(message))
                    if msg.message == hotkeys.WM_HOTKEY: self.cb(int(msg.wParam))
            except Exception: pass
        return False, 0

class Launcher(QMainWindow):
    def __init__(self):
        super().__init__(); self.setWindowTitle("GSTX Launcher"); self.resize(1360, 860); self.setWindowIcon(app_icon())
        self.setStyleSheet("QMainWindow{background:#0a0714;}")
        self.games, self.cur, self.bg_pm, self.cache_cleared, self.now, self.quitting, self.srv = [], None, None, False, None, False, None
        self.last_act, self.page = time.time(), "home" if CFG["home_screen"] else "lib"
        self.sessions, self.gm_auto, self.was_fs, self.gm, self.big = {}, False, False, None, False
        self.tab_names = ["Todos", "Recentes", "Favoritos"]
        root = QWidget(); self.setCentralWidget(root); stack = QStackedLayout(root); stack.setStackingMode(QStackedLayout.StackAll)
        bgw = QWidget(); bl = QStackedLayout(bgw); bl.setStackingMode(QStackedLayout.StackAll)
        self.video = QVideoWidget(); self.video.setAspectRatioMode(Qt.KeepAspectRatioByExpanding); self.video.hide()
        self.bg = QLabel(); self.bg.setAlignment(Qt.AlignCenter); self.bg.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.bg_fx = QGraphicsOpacityEffect(self.bg); self.bg.setGraphicsEffect(self.bg_fx); bl.addWidget(self.video); bl.addWidget(self.bg); stack.addWidget(bgw)
        self.player, self.audio = QMediaPlayer(), QAudioOutput(); self.audio.setVolume(CFG["volume"] / 100)
        self.player.setAudioOutput(self.audio); self.player.setVideoOutput(self.video); self.player.setLoops(QMediaPlayer.Infinite)
        self.purple = PurpleBg(); bl.insertWidget(0, self.purple)
        self.dim = DimLayer(); stack.addWidget(self.dim)
        ui = QWidget(); ui.setAttribute(Qt.WA_TranslucentBackground); ui.setStyleSheet(CTRL); hl = QHBoxLayout(ui); hl.setContentsMargins(0, 0, 0, 0); hl.setSpacing(0)
        self.tabs = QTabBar(root); self.tabs.hide()   # so guarda a lista de abas; quem aparece e o menu lateral
        for t in self.tab_names: self.tabs.addTab(t)
        self.side = Sidebar(self); self.batt = self.side.batt; hl.addWidget(self.side)
        right = QWidget(); right.setAttribute(Qt.WA_TranslucentBackground); v = QVBoxLayout(right); v.setContentsMargins(34, 20, 34, 10); v.setSpacing(8); hl.addWidget(right, 1)
        self.search = QLineEdit(); self.search.setPlaceholderText("Buscar jogos ou #tags   ( / )"); self.search.addAction(mkicon("search", 18, "#8f86b8"), QLineEdit.LeadingPosition); self.search.setMinimumWidth(300); self.search.setMaximumWidth(560); self.search.setClearButtonEnabled(True)
        self.sort = QComboBox(); self.sort.addItems(SORTS); self.sort.setFocusPolicy(Qt.NoFocus); self.sort.setCurrentText(CFG["sort"] if CFG["sort"] in SORTS else "A-Z")
        self.bell, self.clock = mkbtn("", "Jogos da Steam atualizados", self.open_updates), QLabel(); self.bell.setIconSize(QSize(20, 20)); self.update_bell(); self.clock.setStyleSheet("color:#e8e3f5;font:700 18px 'Segoe UI';padding:0 8px;background:transparent;")
        avatar = mkbtn("G", "Menu (F1)", self.main_menu); avatar.setFixedSize(44, 44)
        avatar.setStyleSheet(f"QPushButton{{background:#1a1030;color:{accent()};border:2px solid {accent()};border-radius:22px;font:800 18px 'Segoe UI';}}QPushButton:hover{{background:#2a1a52;}}")
        addb = mkbtn("", "Adicionar jogo", self.add_game); addb.setIcon(mkicon("plus", 20, "#e8e3f5")); addb.setIconSize(QSize(20, 20)); addb.setFixedWidth(48); self.addb = addb
        top = QHBoxLayout(); top.setSpacing(10); top.addWidget(self.search, 3); top.addStretch(2); top.addWidget(self.sort); top.addWidget(self.bell); top.addWidget(addb); top.addWidget(self.clock); top.addWidget(avatar)
        self.recent = MiniRow(); self.recent.activated.connect(self.jump_to)
        self.info = QWidget(); iv = QVBoxLayout(self.info); iv.setContentsMargins(20, 0, 0, 0); iv.setSpacing(2)
        self.title = QLabel(); self.title.setStyleSheet("color:white;font:700 36px 'Segoe UI';"); self.sub = QLabel(); self.sub.setStyleSheet("color:#b7aedb;font:15px 'Segoe UI';")
        iv.addWidget(self.title); iv.addWidget(self.sub); self.info_fx = QGraphicsOpacityEffect(self.info); self.info.setGraphicsEffect(self.info_fx)
        self.car = Carousel(); self.car_fx = QGraphicsOpacityEffect(self.car); self.car.setGraphicsEffect(self.car_fx); self.hint = HintBar()
        lib = QWidget(); lib.setAttribute(Qt.WA_TranslucentBackground); lv = QVBoxLayout(lib); lv.setContentsMargins(0, 0, 0, 0)
        self.empty_lbl, self.empty_btn = QLabel(), QPushButton("Limpar filtros"); self.empty_lbl.setStyleSheet("color:#cfc6ee;font:600 20px 'Segoe UI';background:transparent;"); self.empty_lbl.setWordWrap(True)
        self.empty_btn.setFocusPolicy(Qt.NoFocus); self.empty_btn.clicked.connect(self.clear_filters); self.empty_box = QWidget(); eb = QVBoxLayout(self.empty_box)
        eb.addWidget(self.empty_lbl, 0, Qt.AlignCenter); eb.addWidget(self.empty_btn, 0, Qt.AlignCenter); self.empty_box.hide()
        lv.addStretch(1); lv.addWidget(self.empty_box); lv.addWidget(self.recent); lv.addSpacing(6); lv.addWidget(self.info); lv.addSpacing(4); lv.addWidget(self.car)
        self.home = HomePage(self); self.pages = QStackedWidget(); self.pages.addWidget(self.home); self.pages.addWidget(lib)   # 0 = Inicio, 1 = Biblioteca
        v.addLayout(top); v.addWidget(self.pages, 1); v.addWidget(self.hint)
        stack.addWidget(ui); stack.setCurrentWidget(ui); self.details, self.stats, self.toaster = Details(self), StatsView(self), Toast(root)
        self.saver = ScreenSaver(self)
        self.tabs.currentChanged.connect(self.on_tab); self.search.textChanged.connect(self.on_search); self.search.returnPressed.connect(self.setFocus)
        self.sort.currentIndexChanged.connect(self.on_sort); self.car.focused.connect(self.on_focus); self.car.activated.connect(lambda g: self.details.open(g))
        self.car.contextRequested.connect(self.on_context); BUS.error.connect(lambda m: self.toast("Aviso: " + m))
        self.debounce = QTimer(singleShot=True, interval=450); self.debounce.timeout.connect(self.start_trailer)
        self.track = Tracker(); self.track.tick.connect(self.on_tick); self.track.ended.connect(self.on_ended)
        try: self.snd = Sounds()
        except Exception: log.exception("Sons desativados"); self.snd = None
        self.init_tray(); self.apply_overlay(); self.pad_init(); self.side.rebuild(self.tab_names, ""); self.set_page(self.page, True); self.setFocus()
        self.sec = QTimer(self, interval=1000); self.sec.timeout.connect(self.on_second); self.sec.start(); self.on_second()
        QApplication.instance().installEventFilter(self)
        self.init_modes()
        QTimer.singleShot(50, self.load)
        if CFG["fullscreen"]: self.showFullScreen()
        elif CFG["geometry"]:   # lembra o tamanho e a posicao da janela da ultima vez
            try: self.restoreGeometry(QByteArray.fromBase64(CFG["geometry"].encode()))
            except Exception: log.warning("nao consegui restaurar a posicao da janela")
        if not CFG["steamgriddb_key"] and not CFG["asked_key"]: CFG["asked_key"] = True; save_cfg(); QTimer.singleShot(900, self.open_settings)

    # -- bandeja / overlay / tema / avisos --
    def init_tray(self):
        self.tray = QSystemTrayIcon(app_icon(), self); self.tray.setToolTip("GSTX Launcher"); m = QMenu()
        for txt, fn in (("Mostrar", self.restore), ("Servidores", self.servers), ("Estatísticas", self.toggle_stats), ("Configurações", self.open_settings), (None, None), ("Sair", self.quit_app)):
            if txt is None: m.addSeparator()
            else: a = m.addAction(txt); a.triggered.connect(lambda *_, f=fn: f())
        self.tray_menu = m; self.tray.setContextMenu(m)
        self.tray.activated.connect(lambda r: self.restore() if r in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None); self.tray.show()
    def restore(self):
        self.setWindowState(self.windowState() & ~Qt.WindowMinimized); self.show(); self.activateWindow(); self.raise_()
    def quit_app(self): self.quitting = True; self.hk.unregister_all(); self.close(); QApplication.quit()
    def apply_overlay(self):
        if CFG["overlay"] and not self.srv: self.srv = start_overlay(CFG["overlay_port"])
        elif not CFG["overlay"] and self.srv: self.srv.shutdown(); self.srv.server_close(); self.srv = None
    def apply_theme(self):
        self.tabs.setStyleSheet(tabs_css()); self.details.setStyleSheet(details_css()); self.stats.setStyleSheet(details_css())
        self.side.setStyleSheet(side_css()); self.purple.update(); self.home.refresh(); self.update_bell()
        self.side.rebuild(self.tab_names, "@home" if self.page == "home" else self.tab_names[self.tabs.currentIndex()])
        for c in self.car.cards + self.recent.cards: c.update()
        self.setWindowIcon(app_icon()); self.tray.setIcon(app_icon()); self.refresh_hints()
    def sfx(self, n):
        if self.snd: self.snd.play(n)
    def toast(self, text): self.toaster.say(text)
    def icon_mode(self):
        return {"Xbox": "xbox", "PlayStation": "ps", "Teclado": "kb"}.get(CFG["icon_style"], self.pad_style if self.pad else "kb")
    def refresh_hints(self):
        m = self.icon_mode(); ctx = "stats" if self.stats.isVisible() else "details" if self.details.isVisible() else "home" if self.page == "home" else "main"
        self.hint.set_items(HINTS["kb" if m == "kb" else "pad"][ctx], m)

    # -- dados (abertura rapida: cache da biblioteca primeiro, scan em segundo plano) --
    def load(self):
        if not self.games:
            cached = load_library()
            if cached: self.games = cached; self.after_scan(fetch=False)
        POOL.start(Job(scan_all, self.scan_done))
    def scan_done(self, res):
        if res is None: self.toast("Falha ao escanear a biblioteca. Veja o log em Configurações."); return
        self.check_updates(res)
        try: same = json.dumps(res, sort_keys=True, default=str) == json.dumps(self.games, sort_keys=True, default=str)
        except Exception: same = False
        save_library(res); log.info("Biblioteca: %d jogos (%s)", len(res), "sem mudanças" if same else "atualizada")
        if same:
            for g in self.games: POOL.start(Job(lambda g=g: (g, fetch_assets(g)), self.assets_ready))
        else: self.games = res; self.after_scan()
    def after_scan(self, fetch=True):
        ALSO.clear(); ALSO.update(build_also(self.games)); self.build_tabs(); self.refill(keep=self.cur["id"] if self.cur else None); self.update_recent()
        if fetch:
            for g in self.games: POOL.start(Job(lambda g=g: (g, fetch_assets(g)), self.assets_ready))
        self.home.refresh()
    def build_tabs(self):
        plats = [p for p in PLAT_ORDER if any(g["platform"] == p for g in self.games)]
        names = ["Todos", "Recentes", "Favoritos"] + (["Ocultos"] if CFG["hidden"] else []) + (["Atualizados"] if CFG["updated"] else []) + plats + ["📁 " + c for c in CFG["collections"]]
        cur = self.tab_names[self.tabs.currentIndex()] if 0 <= self.tabs.currentIndex() < len(self.tab_names) else "Todos"
        self.tabs.blockSignals(True)
        while self.tabs.count(): self.tabs.removeTab(0)
        for n in names: self.tabs.addTab(n)
        self.tab_names = names; self.tabs.setCurrentIndex(names.index(cur) if cur in names else 0); self.tabs.blockSignals(False)
        self.side.rebuild(names, "@home" if self.page == "home" else self.tab_names[self.tabs.currentIndex()])
        self.update_bell()
    def update_recent(self):
        hid = set(CFG["hidden"])
        self.recent.set_games(sorted((g for g in self.games if st(g["id"])["last"] and g["id"] not in hid), key=lambda g: -st(g["id"])["last"])[:6])
        self.home.refresh()
    def visible_games(self):
        t, q, hid, gs = self.tab_names[self.tabs.currentIndex()], core_search.parse_query(self.search.text()), set(CFG["hidden"]), []; ctx = search_ctx()
        for g in self.games:
            if (g["id"] in hid) != (t == "Ocultos"): continue
            if t == "Recentes" and not st(g["id"])["last"]: continue
            if t == "Favoritos" and g["id"] not in CFG["favorites"]: continue
            if t == "Atualizados" and g["id"] not in CFG["updated"]: continue
            if t in PLAT_ORDER and g["platform"] != t: continue
            if t.startswith("📁 ") and g["id"] not in CFG["collections"].get(t[2:], []): continue
            if not q.empty() and not core_search.matches(q, g, ctx): continue
            gs.append(g)
        mode = "Recentes" if t == "Recentes" else self.sort.currentText()
        def key(g):
            s, n = st(g["id"]), g["name"].lower()
            return {"Mais jogados": (-s["seconds"], n), "Recentes": (-s["last"], n), "Plataforma": (g["platform"], n)}.get(mode, (n,))
        return sorted(gs, key=key)
    def refill(self, *_, keep=None, near=0):
        gs = self.visible_games(); self.car.set_games(gs, CFG["favorites"])
        if gs: self.car.select(next((i for i, g in enumerate(gs) if g["id"] == keep), min(near, len(gs) - 1)), instant=True)
        else: self.cur = None; self.title.setText("Nenhum jogo aqui"); self.sub.setText(""); self.show_bg(None)
        self.show_empty(not gs); fade(self.car_fx, 0.0, 1.0, 280)
    def on_sort(self, *_): CFG["sort"] = self.sort.currentText(); save_cfg(); self.refill(keep=self.cur["id"] if self.cur else None)
    def assets_ready(self, res):
        if not res: return
        g, _ = res; self.home.invalidate(g); GENRE_CACHE.pop(g["id"], None); c = self.car.by_id.get(g["id"])
        if g["id"] in self.home.ids(): self.home.refresh()
        if c: c.load_cover()
        if self.cur and self.cur["id"] == g["id"]: self.show_bg(g); self.debounce.start()

    # -- foco / fundo / trailer --
    def update_info(self):
        g = self.cur
        if not g: return
        self.title.setText(g["name"]); self.sub.setText("  •  ".join([g["platform"], fmt_time(st(g["id"])["seconds"])] + (["Favorito"] if g["id"] in CFG["favorites"] else [])
                                                         + (["também em " + ", ".join(ALSO[g["id"]])] if g["id"] in ALSO else []) + (["Atualizado"] if g["id"] in CFG["updated"] else [])))
    def on_focus(self, g):
        self.cur = g; self.update_info(); fade(self.info_fx, 0.0, 1.0, 240); self.player.stop(); self.video.hide(); self.show_bg(g); self.debounce.start()
    def show_bg(self, g):
        p = bg_path(g) if (g and self.page == "lib") else None; self.bg_pm = QPixmap(str(p)) if p else QPixmap(); self.fit_bg(); fade(self.bg_fx, 0.0, 1.0, 320)
    def fit_bg(self):
        if self.bg_pm and not self.bg_pm.isNull(): self.bg.setPixmap(self.bg_pm.scaled(self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation))
        else: self.bg.clear()
    def resizeEvent(self, e):
        super().resizeEvent(e); self.fit_bg()
        for o in (self.details, self.stats, self.saver): o.setGeometry(0, 0, self.width(), self.height())
    def start_trailer(self):
        g = self.cur
        if g and CFG["play_trailer"] and self.page == "lib": POOL.start(Job(lambda: (g, fetch_trailer(g)), self.trailer_ready))
    def trailer_ready(self, res):
        if not res: return
        g, path = res
        if path and self.page == "lib" and self.cur and self.cur["id"] == g["id"]:
            self.player.setSource(QUrl.fromLocalFile(path)); self.video.show(); self.player.play()
            QTimer.singleShot(450, lambda: fade(self.bg_fx, 1.0, 0.0, 800) if self.cur and self.cur["id"] == g["id"] else None)

    # -- jogar / estatisticas / overlay --
    def publish(self):
        STATE["json"] = json.dumps(self.now or {"playing": False}).encode()
        try: (APP_DIR / "now_playing.txt").write_text(self.now["name"] if self.now else "", "utf-8")
        except OSError: pass
    def open_curseforge(self):
        exe = curseforge_exe()
        if exe: subprocess.Popen([exe], cwd=str(Path(exe).parent)); return True
        self.toast("CurseForge não encontrado. Abra o app manualmente."); return False
    def play(self, g=None):
        g = g or self.target()
        if not g: return
        kind, val = g["launch"]
        ok, why = security.validate_launch(kind, val)
        if not ok: log.warning("Inicializacao bloqueada de %s (%s %r): %s", g["name"], kind, val, why); self.toast(f"Não abri {g['name']}: {why}."); return
        try:
            if kind == "mc":
                if self.open_curseforge():
                    QApplication.clipboard().setText(g["name"]); self.toast(f"CurseForge aberto. Abra a instância “{g['name']}” e clique em Play (o nome foi copiado).")
                else: os.startfile(val)
                s = st(g["id"]); s["last"] = int(time.time()); s["launches"] += 1; save_stats(); self.track.watch(g); self.session_start(g); self.update_recent(); self.details.close_(); return
            if kind == "cmd": subprocess.Popen(val)
            elif kind == "exe" and val.lower().endswith(".exe"): subprocess.Popen([val], cwd=str(Path(val).parent))
            else: os.startfile(val)
        except Exception as e: log.exception("Falha ao iniciar %s", g["name"]); self.toast(f"Não consegui iniciar {g['name']}: {e}"); return
        s = st(g["id"]); s["last"] = int(time.time()); s["launches"] += 1; save_stats(); self.track.watch(g); self.mark_seen(g); self.session_start(g)
        cp = cover_path(g); NOW_COVER[0] = str(cp) if cp else None
        self.now = dict(playing=True, id=g["id"], name=g["name"], platform=g["platform"], session=0, ver=int(time.time() * 1000)); self.publish()
        self.sfx("select"); self.update_recent(); self.update_info(); self.sub.setText("Iniciando " + g["name"] + "..."); self.details.close_()
        if CFG["min_on_play"]: self.hide() if self.tray.isVisible() else self.showMinimized()
    def on_tick(self, gid_, n):
        self.session_beat(gid_); s = st(gid_); s["seconds"] += n; k = datetime.date.today().isoformat(); d = s.setdefault("days", {}); d[k] = d.get(k, 0) + n; save_stats()
        if self.now and self.now["id"] == gid_: self.now["session"] += n; self.publish()
        if self.cur and self.cur["id"] == gid_: self.update_info()
    def on_ended(self, gid_, seen):
        self.session_end(gid_, seen)
        if self.now and self.now["id"] == gid_:
            self.now = None; self.publish()
            if seen and CFG["min_on_play"]: self.restore()

    # -- acoes --
    def fav(self, g=None):
        g = g or self.target()
        if not g: return
        f = CFG["favorites"]; f.remove(g["id"]) if g["id"] in f else f.append(g["id"]); save_cfg()
        self.sfx("fav"); self.refill(keep=self.cur["id"] if self.cur else None, near=self.car.idx); self.details.refresh_fav()
    def tab(self, d):
        self.tabs.setCurrentIndex((self.tabs.currentIndex() + d) % len(self.tab_names)); self.sfx("move")
    def cycle_sort(self): self.sort.setCurrentIndex((self.sort.currentIndex() + 1) % len(SORTS)); self.sfx("move")
    def overlays(self): return self.details.isVisible() or self.stats.isVisible()
    def nav(self, d):
        if self.overlays(): return
        if self.page == "home": self.home.move(d); self.sfx("move"); return
        (self.recent.move if self.recent.active else self.car.move)(d); self.sfx("move")
    def enter_row(self):
        if self.page == "home": self.home.vert(-1) if not self.overlays() else None; return
        if not self.overlays() and self.recent.cards and self.recent.isVisible(): self.recent.set_active(True); self.sfx("move")
    def leave_row(self):
        if self.page == "home": self.home.vert(1) if not self.overlays() else None; return
        if self.recent.active: self.recent.set_active(False); self.sfx("move")
    def jump_to(self, g):
        self.recent.set_active(False); self.search.blockSignals(True); self.search.clear(); self.search.blockSignals(False)
        self.tabs.blockSignals(True); self.tabs.setCurrentIndex(0); self.tabs.blockSignals(False); self.set_page("lib"); self.refill(keep=g["id"]); self.sfx("select"); self.details.open(g)
    def act_a(self):
        if self.stats.isVisible(): return
        if self.details.isVisible(): self.play(self.details.g)
        elif self.page == "home": self.home.activate()
        elif self.recent.active and self.recent.current(): self.jump_to(self.recent.current())
        elif self.cur: self.sfx("select"); self.details.open(self.cur)
    def back(self):
        if self.stats.isVisible(): self.stats.close_(); self.sfx("back")
        elif self.details.isVisible(): self.details.close_(); self.sfx("back")
        elif self.recent.active: self.leave_row()
        elif self.search.hasFocus(): self.setFocus()
        elif self.page == "lib": self.set_page("home"); self.sfx("back")
        elif self.big: self.set_big(False)
        elif self.isFullScreen(): self.toggle_fs()
    def toggle_stats(self):
        if self.stats.isVisible(): self.stats.close_()
        else: self.details.hide(); self.stats.open()
        self.sfx("select")
    def toggle_fs(self): self.showNormal() if self.isFullScreen() else self.showFullScreen()
    def add_game(self):
        if not QApplication.activeModalWidget() and AddGame(self).exec(): self.load()
    def servers(self):
        if QApplication.activeModalWidget(): return
        ServersHub(self).exec(); self.setFocus()
    def organize(self, g):
        if g and Organize(self, g).exec():
            self.build_tabs(); self.refill(keep=self.cur["id"] if self.cur else None, near=self.car.idx)
            if self.details.isVisible(): self.details.open(g)
    def gallery(self, g):
        if g and not QApplication.activeModalWidget(): Gallery(self, g).exec(); self.refresh_visuals(g)
    def change_cover(self, g):
        f, _ = QFileDialog.getOpenFileName(self, "Escolha a capa", "", "Imagens (*.png *.jpg *.jpeg *.webp *.bmp)")
        if f and g: shutil.copy(f, COVERS / f"{g['id']}.img"); self.refresh_visuals(g)
    def refresh_visuals(self, g):
        self.home.invalidate(g); self.home.refresh(); c = self.car.by_id.get(g["id"])
        if c: c.load_cover()
        if self.cur and self.cur["id"] == g["id"]: self.show_bg(g); self.debounce.start()
        self.update_recent()
        if self.details.isVisible() and self.details.g and self.details.g["id"] == g["id"]: self.details.open(g)
    def remove_manual(self, g):
        CFG["manual_games"] = [m for m in CFG["manual_games"] if m["id"] != g["id"]]; save_cfg(); self.details.close_(); self.load()
    def open_folder(self, g):
        kind, val = g["launch"]; p = g.get("install_dir") or (str(Path(val).parent) if kind == "exe" else "")
        if p and os.path.isdir(p): os.startfile(p)
        else: self.toast("Não encontrei a pasta de instalação deste jogo.")
    def make_shortcut(self, g):
        kind, val = g["launch"]; name = re.sub(r'[\\/:*?"<>|]', "", g["name"]).strip() or "Jogo"; d = desktop_dir()
        try:
            if kind == "uri": (d / f"{name}.url").write_text(f"[InternetShortcut]\nURL={val}\n", "utf-8")
            elif kind == "exe": make_lnk(str(d / f"{name}.lnk"), val, "", str(Path(val).parent))
            elif kind == "cmd": make_lnk(str(d / f"{name}.lnk"), val[0], subprocess.list2cmdline(val[1:]), str(Path(val[0]).parent))
            else: self.toast("Este tipo de jogo não permite criar atalho."); return
            self.toast(f"Atalho “{name}” criado na área de trabalho.")
        except Exception as e: log.exception("Falha ao criar atalho"); self.toast(f"Não consegui criar o atalho: {e}")
    def toggle_hidden(self, g):
        h = CFG["hidden"]; h.remove(g["id"]) if g["id"] in h else h.append(g["id"]); save_cfg()
        self.build_tabs(); self.refill(near=self.car.idx); self.update_recent()
        self.toast(f"“{g['name']}” {'ocultado (aba Ocultos)' if g['id'] in h else 'voltou para a biblioteca'}.")
    def clear_cache(self):
        self.player.stop(); self.player.setSource(QUrl()); shutil.rmtree(CACHE, ignore_errors=True); CACHE.mkdir(parents=True, exist_ok=True); self.cache_cleared = True

    # -- menus --
    def run_menu(self, title, entries):
        if QApplication.activeModalWidget(): return
        dlg = ListMenu(self, title, entries); dlg.exec()
        if dlg.chosen: QTimer.singleShot(0, dlg.chosen)
        self.setFocus()
    def game_menu(self, g):
        if not g: return
        fav, hid, url = g["id"] in CFG["favorites"], g["id"] in CFG["hidden"], store_url(g)
        e = [("▶  Jogar", lambda: self.play(g)), ("★  Remover dos favoritos" if fav else "☆  Favoritar", lambda: self.fav(g)), ("ℹ  Detalhes", lambda: self.details.open(g)),
             ("🖼  Galeria de capas e banners", lambda: self.gallery(g)), ("📁  Coleções / Tags", lambda: self.organize(g)), ("📂  Abrir pasta de instalação", lambda: self.open_folder(g)),
             ("🖥  Criar atalho na área de trabalho", lambda: self.make_shortcut(g))]
        for o in reversed(self.dup_games(g)): e.insert(1, (f"▶  Jogar pela {o['platform']}", lambda o=o: self.play(o)))
        e.append(("💾  Pasta de saves / configurações", lambda: self.saves(g)))
        if g["id"] in CFG["updated"]: e.append(("✔  Marcar atualização como vista", lambda: self.mark_seen(g)))
        if url: e.append(("🔗  Ver na loja", lambda: open_url(url)))
        e.append(("👁  Reexibir jogo" if hid else "🙈  Ocultar jogo", lambda: self.toggle_hidden(g)))
        if g.get("manual"): e.append(("🗑  Remover da biblioteca", lambda: self.remove_manual(g)))
        self.run_menu(g["name"], e)
    def pad_options(self):
        self.game_menu(self.target())
    def pad_y(self): self.home_play() if (self.page == "home" and not self.overlays()) else self.fav()
    def on_context(self, g):
        c = self.car.by_id.get(g["id"])
        if c and self.car.cards.index(c) != self.car.idx: self.car.select(self.car.cards.index(c))
        self.game_menu(g)
    def main_menu(self):
        self.run_menu("Menu", [("🔎  Buscar", self.pad_search), (f"⇅  Ordenar: {self.sort.currentText()}", self.cycle_sort), ("🏠  Início", lambda: self.set_page("home")), ("🌙  Protetor de tela agora", self.sleep_screen), ("＋  Adicionar jogo", self.add_game),
                               ("🌐  Servidores (FiveM / Minecraft)", self.servers), ("📊  Estatísticas", self.toggle_stats), ("⚙  Configurações", self.open_settings),
                               ("💬  " + self.side.discord.text().strip(), self.open_community), ("🕘  Histórico de sessões", self.history_menu),
                               (f"⚡  Game Mode: {'desligar' if self.gm and self.gm.active else 'ligar'}", self.toggle_game_mode), (f"🖥  Big Picture: {'sair' if self.big else 'entrar'}", lambda: self.set_big(not self.big)),
                               ("🩺  Verificar integridade", self.open_integrity), ("⛶  Tela cheia", self.toggle_fs), ("✕  Sair do launcher", self.quit_app)])
    def pad_search(self):
        if QApplication.activeModalWidget(): return
        vk = VirtualKeyboard(self, self.search.text(), "Buscar jogo ou #tag")
        if vk.exec(): self.search.setText(vk.edit.text())
    def open_settings(self):
        if QApplication.activeModalWidget(): return
        if Settings(self).exec() or self.cache_cleared:
            self.cache_cleared = False; self.audio.setVolume(CFG["volume"] / 100); self.apply_theme(); self.apply_overlay(); self.apply_hotkeys(); self.refresh_community(); self.load()
        self.setFocus()

    # -- tela inicial / protetor / atualizacoes / duplicados / saves --
    def on_second(self):
        t = time.strftime("%H:%M")
        if t != self.clock.text(): self.clock.setText(t)
        self.home.tick()
        if self.saver.isVisible(): self.saver.tick(); return
        m = CFG["screensaver_min"]
        if CFG["screensaver"] and m and time.time() - self.last_act > m * 60 and self.can_saver(): self.sleep_screen()
    def can_saver(self):
        return self.isVisible() and not self.isMinimized() and self.isActiveWindow() and not self.now and not (self.gm and self.gm.active) and not QApplication.activeModalWidget()
    def sleep_screen(self):
        if QApplication.activeModalWidget() or self.saver.isVisible(): return
        self.player.stop(); self.saver.start()
    def wake(self):
        self.saver.stop(); self.last_act = time.time(); self.player.stop(); self.video.hide(); self.show_bg(self.cur); self.debounce.start()
    def eventFilter(self, obj, ev):
        t = ev.type()
        if t in (QEvent.KeyPress, QEvent.MouseButtonPress, QEvent.MouseButtonDblClick, QEvent.Wheel, QEvent.MouseMove):
            if self.saver.isVisible():
                if t == QEvent.MouseMove and self.saver.pos0 is not None and (QCursor.pos() - self.saver.pos0).manhattanLength() < 40: return True
                self.wake(); return t != QEvent.MouseMove
            self.last_act = time.time()
        return False
    def target(self):
        return self.details.g if self.details.isVisible() else (self.home.current() if self.page == "home" else self.cur)
    def home_play(self):
        g = self.target()
        if g: self.play(g)
    def on_tab(self, *_): self.set_page("lib"); self.refill()
    def on_search(self, *_):
        if self.search.text().strip() and self.page != "lib": self.set_page("lib")
        self.refill()
    def sync_nav(self):
        i = self.tabs.currentIndex(); self.side.select("@home" if self.page == "home" else (self.tab_names[i] if 0 <= i < len(self.tab_names) else "Todos"))
    def set_page(self, page, force=False):
        if page == self.page and not force: self.sync_nav(); return
        self.page = page; lib = page == "lib"; self.pages.setCurrentIndex(1 if lib else 0); self.dim.setVisible(lib); self.sort.setVisible(lib and not self.big); self.sync_nav()
        if lib: self.show_bg(self.cur); self.debounce.start()
        else: self.player.stop(); self.video.hide(); self.show_bg(None)
        self.refresh_hints(); self.page_fade(force)
    def nav_to(self, key):
        if key == "@home": self.set_page("home"); self.sfx("select"); return
        if key in self.tab_names:
            i = self.tab_names.index(key)
            if i != self.tabs.currentIndex(): self.tabs.setCurrentIndex(i)   # dispara on_tab -> mostra a biblioteca
            else: self.set_page("lib")
            self.sfx("move")
    def update_bell(self):
        n = len(CFG["updated"]); self.bell.setText(f" {n}" if n else ""); self.bell.setIcon(mkicon("bell", 20, accent() if n else "#e8e3f5", "#ffffff"))
    def open_updates(self):
        if "Atualizados" in self.tab_names: self.nav_to("Atualizados")
        else: self.toast("Nenhum jogo da Steam foi atualizado desde a última vez.")
    def check_updates(self, games):
        seen, new, changed = CFG["seen_builds"], [], False
        for g in games:
            b = g.get("build")
            if not b: continue
            old = seen.get(g["id"])
            if old != b:
                changed = True
                if old is not None: CFG["updated"][g["id"]] = int(time.time()); new.append(g)
            seen[g["id"]] = b
        if changed: save_cfg()
        if not new: return
        log.info("Jogos Steam atualizados: %s", ", ".join(g["name"] for g in new))
        if CFG["notify_updates"]:
            msg = f"“{new[0]['name']}” foi atualizado." if len(new) == 1 else f"{len(new)} jogos foram atualizados: " + ", ".join(g["name"] for g in new[:3]) + ("…" if len(new) > 3 else "")
            self.toast(msg)
            if not self.isActiveWindow(): self.tray.showMessage("GSTX Launcher", msg, QSystemTrayIcon.Information, 6000)
        self.build_tabs(); self.refill(keep=self.cur["id"] if self.cur else None, near=max(self.car.idx, 0))
    def mark_seen(self, g):
        if CFG["updated"].pop(g["id"], None) is None: return
        save_cfg(); self.build_tabs(); self.refill(keep=self.cur["id"] if self.cur else None, near=max(self.car.idx, 0))
    def dup_games(self, g):
        n = norm_name(g["name"]); return [x for x in self.games if x["id"] != g["id"] and x["platform"] != g["platform"] and norm_name(x["name"]) == n]
    def saves(self, g):
        ds = save_dirs(g)
        if len(ds) == 1: os.startfile(str(ds[0][1])); return
        if not ds: self.toast("Não achei pastas de saves automaticamente. Abrindo a busca no PCGamingWiki."); open_url(wiki_url(g)); return
        self.run_menu("Saves e configurações", [("📂  " + lab, lambda p=p: os.startfile(str(p))) for lab, p in ds] + [("🔎  Ver no PCGamingWiki", lambda: open_url(wiki_url(g)))])
    def read_power(self):
        try: lvl = self.pad.get_power_level() if self.pad else None
        except Exception: lvl = None
        lvl = "full" if lvl == "max" else None if lvl == "unknown" else lvl
        if lvl == self.pad_power: return
        prev, self.pad_power = self.pad_power, lvl; self.side.set_power(lvl)
        if lvl in ("low", "empty") and prev not in ("low", "empty"): self.toast("Bateria do controle baixa")

    # -- v7: sessoes, comunidade, Game Mode, Big Picture, atalhos globais, manutencao --
    def init_modes(self):
        self.hk = hotkeys.HotkeyManager(); self.hkfilter = HotkeyFilter(self.on_hotkey); QApplication.instance().installNativeEventFilter(self.hkfilter)
        self.gm = gamemode.GameMode([_FlagHook(), _WindowHook(self), _WallpaperHook()], gamemode_actions, log=log.info)
        self.refresh_community(); self.apply_hotkeys()
        n = DM.clean_partials(CACHE)
        if n: log.info("%d download(s) incompleto(s) antigo(s) removido(s) do cache", n)
        if CFG["big_picture"]: self.set_big(True)
    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.ActivationChange and self.isActiveWindow() and self.gm: self.refresh_community()   # editou community.json? vale ao voltar para o launcher
    def page_fade(self, first=False):
        if first or motion_scale() == 0: return
        fx = QGraphicsOpacityEffect(self.pages); self.pages.setGraphicsEffect(fx); an = fade(fx, 0.0, 1.0, 200)
        if an: an.finished.connect(lambda: QTimer.singleShot(0, lambda: self.pages.setGraphicsEffect(None)))
    def show_empty(self, empty):
        q, i = self.search.text().strip(), self.tabs.currentIndex()
        self.empty_lbl.setText(core_search.describe_empty(q)); self.empty_btn.setVisible(bool(q) or i != 0); self.empty_box.setVisible(empty)
    def clear_filters(self):
        self.search.clear()
        if self.tabs.currentIndex() != 0: self.tabs.setCurrentIndex(0)
        else: self.refill()
    # sessoes
    def session_start(self, g):
        self.sessions[g["id"]] = SESSIONS.start(g["id"], g["name"])
        if CFG["game_mode_auto"] and self.gm and not self.gm.active: self.gm_auto = True; self.gm.enter()
    def session_beat(self, gid_):
        sid = self.sessions.get(gid_)
        if sid: SESSIONS.beat(sid)
    def session_end(self, gid_, seen):
        sid = self.sessions.pop(gid_, None)
        if sid: SESSIONS.finish(sid, seen)
        if self.gm_auto and not self.sessions and self.gm: self.gm_auto = False; self.gm.exit()
    def history_menu(self):
        rows = SESSIONS.recent(30)
        e = [(f"🕘  {time.strftime('%d/%m %H:%M', time.localtime(x['start']))}   {x['name']}   ·   {'~' if x.get('estimated') else ''}{fmt_dur(x['secs'])}", lambda: None) for x in rows] or [("Nenhuma sessão registrada ainda", lambda: None)]
        self.run_menu("Histórico de sessões", e + [("🗑  Limpar histórico", lambda: self.run_menu("Limpar todo o histórico de sessões?", [("✔  Sim, limpar", self.clear_history), ("Cancelar", lambda: None)]))])
    def clear_history(self): SESSIONS.clear(); self.toast("Histórico de sessões limpo. O tempo total jogado das estatísticas foi mantido.")
    # comunidade (Discord)
    def refresh_community(self): self.side.set_community(community.load(COMMUNITY_FILE))
    def open_community(self):
        c = community.load(COMMUNITY_FILE); self.side.set_community(c)
        if not c["enabled"]: self.toast("O botão do Discord está desativado em community.json."); return
        if not c["ok"]: log.warning("Discord: %s (%s)", c["message"], COMMUNITY_FILE); self.toast(f"{c['message']} Edite o arquivo: {COMMUNITY_FILE}"); return
        try:
            if not security.is_https_url(c["url"]) or not webbrowser.open(c["url"]): raise RuntimeError("o navegador não abriu o link")
            self.toast("Abrindo o convite do Discord no navegador…")
        except Exception as e: log.warning("Discord: %s", e); self.toast(f"Não consegui abrir o Discord: {e}")
    # Game Mode / Big Picture
    def toggle_game_mode(self):
        if self.gm.active: self.gm_auto = False; self.gm.exit(); self.toast("Game Mode desativado: animações e downloads restaurados.")
        else: self.gm.enter(); self.toast("Game Mode ativado: animações desligadas e downloads de metadados pausados" + ("; launcher minimizado." if CFG["game_mode_minimize"] else "."))
    def set_big(self, on):
        if on == self.big: return
        self.big = on; CFG["big_picture"] = on; save_cfg()
        for w in (self.side, self.search, self.bell, self.addb): w.setVisible(not on)
        self.sort.setVisible(not on and self.page == "lib")
        if on: self.was_fs = self.isFullScreen(); self.showFullScreen(); self.set_page("home"); self.toast("Big Picture: use B (ou Esc) para sair.")
        else:
            if not self.was_fs: self.showNormal()
            self.set_page(self.page, True)
    # atalhos globais
    def apply_hotkeys(self):
        self.hk.unregister_all()
        if not CFG["hotkeys_enabled"]: return {}
        bad, res = hotkeys.find_conflicts(CFG["hotkeys"]), {}
        for i, (action, text) in enumerate(CFG["hotkeys"].items(), 1):
            if not text.strip(): continue
            if action in bad: res[action] = bad[action]; continue
            ok, msg = self.hk.register(action, text, i)
            if not ok: res[action] = msg
        for a, m in res.items(): log.warning("Atalho global %s (%s): %s", a, CFG["hotkeys"].get(a), m)
        if res: self.toast("Atalho(s) global(is) não registrado(s): " + "; ".join(f"{a} ({m})" for a, m in res.items()))
        return res
    def on_hotkey(self, idx):
        a = self.hk.action_for(idx)
        if a == "show": self.bring_front()
        elif a == "search": self.bring_front(); self.set_page("lib"); self.search.setFocus(); self.search.selectAll()
        elif a == "game_mode": self.toggle_game_mode()
        elif a == "big_picture": self.bring_front(); self.set_big(not self.big)
    def bring_front(self): self.restore(); self.show(); self.raise_(); self.activateWindow()
    # manutencao
    def integrity_ctx(self):
        c = type("Ctx", (), {})(); c.cfg, c.stats, c.games, c.cache_dir, c.log_dir = CFG, STATS, self.games, CACHE, LOG_DIR
        c.cfg_file, c.stats_file, c.sessions_file, c.save_cfg, c.test_providers = CFG_FILE, STATS_FILE, APP_DIR / "sessions.json", save_cfg, self.test_providers; return c
    def test_providers(self):
        out = {}
        for n, lab in (("igdb", "IGDB"), ("rawg", "RAWG"), ("youtube", "YouTube")):
            p = provider(n)
            if p.configured(): out[lab] = p.test()
        return out
    def open_integrity(self, from_settings=False):
        if QApplication.activeModalWidget() and not from_settings: return
        ctx = self.integrity_ctx(); state = {"checks": []}
        dlg = TextDialog(self, "Verificação de integridade", "<p>Verificando…</p>", (("online", "Verificar com internet"), ("repair", "Reparar (seguro)")))
        def show(checks, extra=()):
            try:
                if checks is None: dlg.set_html("<p>A verificação falhou. Veja o launcher.log.</p>"); return
                state["checks"] = checks; dlg.set_html(report_html(checks, extra))
            except RuntimeError: pass
        def run(online=False): dlg.set_html("<p>Verificando…</p>"); POOL.start(Job(lambda: integrity.run_checks(ctx, online), show))
        def repair():
            cs, allow = state["checks"], False
            if any(c.fix == "remove_missing_manual" and c.status != "ok" for c in cs):
                allow = QMessageBox.question(dlg, "Confirmar", "Remover da lista os jogos manuais cujo arquivo não existe mais?\nNenhum arquivo do seu PC será apagado.") == QMessageBox.Yes
            msgs = integrity.apply_repairs(ctx, cs, allow); show(integrity.run_checks(ctx), msgs or ["Nada para reparar."])
            if msgs: self.load()
        dlg.btns["online"].clicked.connect(lambda: run(True)); dlg.btns["repair"].clicked.connect(repair); run(False); dlg.exec(); self.setFocus()

    # -- teclado --
    def keyPressEvent(self, e):
        k, ctrl = e.key(), bool(e.modifiers() & Qt.ControlModifier)
        if k == Qt.Key_Escape: self.back()
        elif k == Qt.Key_F11: self.toggle_fs()
        elif k == Qt.Key_F2: self.open_settings()
        elif k == Qt.Key_F1: self.main_menu()
        elif self.search.hasFocus() and not (k == Qt.Key_F and ctrl): super().keyPressEvent(e)
        elif (k == Qt.Key_F and ctrl) or k == Qt.Key_Slash: self.search.setFocus(); self.search.selectAll()
        elif k == Qt.Key_T: self.toggle_stats()
        elif self.stats.isVisible(): pass
        elif self.details.isVisible():
            if k in (Qt.Key_Return, Qt.Key_Enter): self.play(self.details.g)
            elif k == Qt.Key_F: self.fav()
            elif k in (Qt.Key_M, Qt.Key_Menu): self.game_menu(self.details.g)
            elif k == Qt.Key_O: self.organize(self.details.g)
            elif k == Qt.Key_C: self.change_cover(self.details.g)
        elif k in (Qt.Key_Return, Qt.Key_Enter): self.act_a()
        elif k == Qt.Key_Left: self.nav(-1)
        elif k == Qt.Key_Right: self.nav(1)
        elif k == Qt.Key_Up: self.enter_row()
        elif k == Qt.Key_Down: self.leave_row()
        elif k == Qt.Key_Home: self.car.select(0)
        elif k == Qt.Key_End: self.car.select(len(self.car.cards) - 1)
        elif k == Qt.Key_F: self.fav()
        elif k in (Qt.Key_M, Qt.Key_Menu): self.pad_options()
        elif k == Qt.Key_G: self.servers()
        elif k == Qt.Key_H: self.set_page("home")
        elif k == Qt.Key_J: self.home_play()
        elif k == Qt.Key_S: self.cycle_sort()
        elif k == Qt.Key_Q: self.tab(-1)
        elif k == Qt.Key_E: self.tab(1)
        else: super().keyPressEvent(e)

    # -- controle (Xbox / PlayStation) via pygame, tambem dentro dos dialogos --
    def pad_init(self):
        self.pad, self.pad_style, self.prev, self.cool, self.pg, self.pad_power, self.pwr_t = None, "xbox", {}, 0, None, None, 0
        try:
            os.environ["SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS"] = "1"
            import pygame; pygame.init(); pygame.joystick.init(); self.pg = pygame
            self.pt = QTimer(interval=16); self.pt.timeout.connect(self.pad_poll); self.pt.start()
        except Exception: log.exception("pygame/controle indisponivel"); self.pg = None
    def send_key(self, key):
        w = QApplication.focusWidget() or QApplication.activeModalWidget()
        if w:
            for t in (QEvent.KeyPress, QEvent.KeyRelease): QApplication.sendEvent(w, QKeyEvent(t, key, Qt.NoModifier))
    def pad_modal(self, m, a):
        if hasattr(m, "pad_input"): m.pad_input(a); return
        fw = QApplication.focusWidget()
        if a in ("up", "down"):
            if isinstance(fw, QListWidget):
                r, n = fw.currentRow(), fw.count()
                if (a == "down" and r < n - 1) or (a == "up" and r > 0): self.send_key(Qt.Key_Down if a == "down" else Qt.Key_Up); return
            m.focusNextChild() if a == "down" else m.focusPreviousChild()
        elif a in ("left", "right"): self.send_key(Qt.Key_Left if a == "left" else Qt.Key_Right)
        elif a == "A":
            if isinstance(fw, QLineEdit):
                vk = VirtualKeyboard(m, fw.text(), "Digite")
                if vk.exec(): fw.setText(vk.edit.text())
            elif isinstance(fw, QAbstractButton): fw.click()
            elif isinstance(fw, QComboBox) and fw.count(): fw.setCurrentIndex((fw.currentIndex() + 1) % fw.count())
            elif isinstance(fw, QListWidget) and fw.currentItem() and fw.currentItem().flags() & Qt.ItemIsUserCheckable:
                it = fw.currentItem(); it.setCheckState(Qt.Unchecked if it.checkState() == Qt.Checked else Qt.Checked)
        elif a == "B": m.reject()
        elif a == "menu": m.accept()
        elif a in ("LB", "RB") and hasattr(m, "pad_tab"): m.pad_tab(-1 if a == "LB" else 1)
    def pad_poll(self):
        pg = self.pg; pg.event.pump(); n = pg.joystick.get_count()
        if self.pad is not None and n == 0: self.pad = None; self.side.set_pad(None); self.read_power(); self.refresh_hints(); return
        if self.pad is None and n:
            self.pad = pg.joystick.Joystick(0); self.pad.init(); nm = self.pad.get_name().lower(); self.side.set_pad(self.pad.get_name()[:22])
            self.pad_style = "ps" if any(x in nm for x in ("ps4", "ps5", "dualshock", "dualsense", "playstation", "wireless controller")) else "xbox"; self.pwr_t = 0; self.refresh_hints()
        if self.pad is None: return
        if time.time() - self.pwr_t > 20: self.pwr_t = time.time(); self.read_power()
        b = {i: self.pad.get_button(i) for i in range(min(self.pad.get_numbuttons(), 16))}; m = PAD_MAP[self.pad_style]
        acts = [nm for nm in PAD_NAMES if b.get(m[nm]) and not self.prev.get(m[nm])]; self.prev = b
        hx, hy = self.pad.get_hat(0) if self.pad.get_numhats() else (0, 0)
        if self.pad_style == "ps" and not self.pad.get_numhats(): hx, hy = b.get(14, 0) - b.get(13, 0), b.get(11, 0) - b.get(12, 0)
        ax, ay = self.pad.get_axis(0), self.pad.get_axis(1) if self.pad.get_numaxes() > 1 else 0
        dx, dy = hx or (1 if ax > .6 else -1 if ax < -.6 else 0), hy or (1 if ay < -.6 else -1 if ay > .6 else 0)
        d = "left" if dx < 0 else "right" if dx > 0 else "up" if dy > 0 else "down" if dy < 0 else None
        self.cool = max(0, self.cool - 16); modal = QApplication.activeModalWidget()
        if (acts or d) and self.isActiveWindow():
            self.last_act = time.time()
            if self.saver.isVisible(): self.wake(); return
        if modal:
            for a in acts: self.pad_modal(modal, a)
            if d and self.cool == 0: self.cool = 170; self.pad_modal(modal, d)
            return
        if not self.isActiveWindow(): return   # ignora o controle quando o jogo esta em foco
        actions = {"A": self.act_a, "B": self.back, "X": self.pad_options, "Y": self.pad_y, "LB": lambda: self.tab(-1), "RB": lambda: self.tab(1),
                   "view": self.open_settings, "menu": self.main_menu, "L3": self.toggle_stats, "R3": self.pad_search}
        for a in acts: QTimer.singleShot(0, actions[a])
        if d and self.cool == 0:
            self.cool = 170
            if d in ("left", "right"): self.nav(1 if d == "right" else -1)
            elif d == "up": self.enter_row()
            else: self.leave_row()
    def closeEvent(self, e):
        if CFG["tray_close"] and not self.quitting and self.tray.isVisible(): e.ignore(); self.hide(); return
        if not self.isFullScreen() and not self.big:
            try: CFG["geometry"] = bytes(self.saveGeometry().toBase64().data()).decode(); save_cfg()
            except Exception: log.warning("nao consegui salvar a posicao da janela")
        self.player.stop(); self.tray.hide(); self.hk.unregister_all()
        if self.gm: self.gm.exit()
        super().closeEvent(e)

if __name__ == "__main__":
    log.info("=== GSTX Launcher iniciado | Python %s ===", sys.version.split()[0])
    app = QApplication(sys.argv); app.setApplicationName("GSTX Launcher")
    lock = QLockFile(str(APP_DIR / "app.lock")); lock.setStaleLockTime(0)   # evita abrir o app duas vezes (duas copias gravariam a mesma configuracao)
    if not lock.tryLock(200): QMessageBox.information(None, "GSTX Launcher", "O GSTX Launcher já está aberto (veja a bandeja do sistema, perto do relógio)."); sys.exit(0)
    w = Launcher(); w.show(); sys.exit(app.exec())
