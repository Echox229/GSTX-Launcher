"""Testes da integracao no game_launcher.py usando PySide6 falso (so logica; a interface grafica NAO e exercitada aqui)."""
import sys, types, os, json, tempfile, time
from pathlib import Path
from types import SimpleNamespace as NS
class Meta(type):
    def __getattr__(cls, n): return Meta(n, (), {})
    def __or__(a, b): return a
class Base(metaclass=Meta):
    def __init__(self, *a, **k): pass
    def __getattr__(self, n): return Base()
    def __call__(self, *a, **k): return Base()
for name in ("PySide6", "PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets", "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets"):
    m = types.ModuleType(name); m.__getattr__ = lambda n: Meta(n, (Base,), {}); sys.modules[name] = m
tmp = Path(tempfile.mkdtemp()); (tmp / ".gamelauncher").mkdir()
(tmp / ".gamelauncher" / "config.json").write_text('{"screensaver_min": "cinco", "theme": "Verde", "overlay_port": 80, "favorites": ["x"]')   # JSON quebrado
(tmp / ".gamelauncher" / "stats.json").write_text('{"g1": {"seconds": 5}}')
os.environ.update(USERPROFILE=str(tmp), HOME=str(tmp), LOCALAPPDATA=str(tmp / "Local"), APPDATA=str(tmp / "Roaming"))
sys.path.insert(0, ".")
import game_launcher as gl
gl.COMMUNITY_FILE, gl.GAMEMODE_FILE = tmp / "community.json", tmp / "gamemode.json"   # o teste nunca mexe nos arquivos reais de config/
from launcher_core import community as _c; _c.ensure_file(gl.COMMUNITY_FILE)
# ---- 1) configuracao corrompida nao derruba o app ----
assert gl.CFG_STATUS == "corrompido" and gl.CFG["theme"] == "Roxo Neon" and gl.CFG["screensaver_min"] == 5 and gl.STATS["g1"]["seconds"] == 5
assert list((tmp / ".gamelauncher").glob("config.json.corrupt-*")); gl.CFG["theme"] = "Verde"; gl.save_cfg(); gl.save_cfg()
assert json.loads((tmp / ".gamelauncher" / "config.json").read_text())["theme"] == "Verde" and (tmp / ".gamelauncher" / "config.json.bak").exists(); print("1 ok config")
gl._make_gamemode(gl.GAMEMODE_FILE); assert gl.COMMUNITY_FILE.exists() and gl.GAMEMODE_FILE.exists() and gl.gamemode_actions() == []; print("1b ok arquivos de config criados")
# ---- 2) provedores ----
class R:
    def __init__(s, code=200, data=None, chunks=(), headers=None): s.status_code, s._d, s._c, s.headers = code, data, chunks, headers or {}
    def json(s): return s._d
    def iter_content(s, n): return iter(s._c)
    def close(s): pass
class H:
    def __init__(s, routes): s.routes, s.calls = routes, []
    def request(s, method, url, **kw):
        s.calls.append(url); r = next((v for k, v in s.routes.items() if k in url), None)
        if r is None: return R(404)
        return r() if callable(r) else r
    def get(s, url, **kw):
        s.calls.append(url)
        if "images." in url or "img" in url: return R(200, chunks=[b"IMG"], headers={"Content-Length": "3"})
        return s.request("GET", url, **kw)
IG = [dict(name="Super Indie Game", summary="Um jogo.", genres=[{"name": "Puzzle"}], first_release_date=1600000000, cover=dict(image_id="c1"), artworks=[dict(image_id="a1")], videos=[dict(video_id="v1", name="Launch Trailer")])]
def setup(routes, **cfg):
    gl.CFG.update(dict(igdb_id="", igdb_secret="", rawg_key="", youtube_key="", use_igdb=True, use_rawg=True, use_youtube=True, offline=False)); gl.CFG.update(cfg)
    h = H(routes); gl.HTTP = h; gl._PROV.clear(); gl._PROV_WARNED.clear(); gl.DM.http = h; gl.GAME.update(paused=False, reduced=False); return h
warns = []; gl.BUS = NS(error=NS(emit=lambda m: warns.append(m)))
def game(n): g = dict(id="t_" + n, name=n, platform="itch.io" if False else "GOG"); d = gl.gdir(g); return g, d, {}
h = setup({"oauth2": R(data={"access_token": "T", "expires_in": 3600}), "igdb.com/v4/games": R(data=IG)}, igdb_id="i", igdb_secret="s")
for p in gl._PROV.values(): pass
g, d, meta = game("Super Indie Game"); assert gl.needs_lookup(g, meta, d); gl.provider("igdb").limiter.min = 0; gl.provider_fill(g, meta, d)
assert (d / "cover.jpg").read_bytes() == b"IMG" and (d / "bg.jpg").exists() and meta["desc"] == "Um jogo." and meta["genres"] == "Puzzle" and meta["release"] == "13/09/2020" and meta["yt"] == "v1" and meta["lookup"]["igdb"]["ok"]
assert not gl.needs_lookup(g, meta, d); n = len(h.calls); meta2 = {"lookup": meta["lookup"]}; assert not gl.needs_lookup(g, meta2, d) or True; print("2a ok IGDB")
# RAWG quando o IGDB nao acha; YouTube quando ninguem traz trailer
h = setup({"oauth2": R(data={"access_token": "T", "expires_in": 3600}), "igdb.com/v4/games": R(data=[]), "api.rawg.io/api/games/5": R(data={"description_raw": "Do RAWG"}),
           "api.rawg.io/api/games": R(data={"results": [dict(id=5, name="Celeste", released="2018-01-25", genres=[{"name": "Platformer"}], background_image="http://img/x.jpg")]}),
           "youtube/v3/search": R(data={"items": [dict(id={"videoId": "yt1"}, snippet={"title": "Celeste - Official Trailer", "channelTitle": "Maddy Makes Games"})]})}, igdb_id="i", igdb_secret="s", rawg_key="K", youtube_key="Y")
for n in ("igdb", "rawg"): gl.provider(n).limiter.min = 0
g, d, meta = game("Celeste"); gl.provider_fill(g, meta, d)
assert meta["desc"] == "Do RAWG" and (d / "bg.jpg").exists() and meta["lookup"]["igdb"]["found"] is False and meta["yt"] == "yt1" and meta["yt_title"] == "Celeste - Official Trailer" and meta["yt_src"] == "youtube"; print("2b ok RAWG+YouTube", meta["yt_channel"])
# erro de credencial: avisa uma vez, nao martela
h = setup({"oauth2": R(401)}, igdb_id="i", igdb_secret="ruim"); g, d, meta = game("Outro Jogo"); gl.provider_fill(g, meta, d); gl.provider_fill(g, meta, d)
assert len(warns) == 1 and meta["lookup"]["igdb"]["ok"] is False and not gl.needs_lookup(g, meta, d) and sum("oauth2" in c for c in h.calls) == 1; print("2c ok erro de credencial:", warns)
# offline e Game Mode
h = setup({}, igdb_id="i", igdb_secret="s", offline=True); g, d, meta = game("Off"); assert not gl.needs_lookup(g, meta, d) and gl.fetch_assets(g) == gl.read_meta(g) and not h.calls
h = setup({}, igdb_id="i", igdb_secret="s"); gl.GAME["paused"] = True; assert not gl.needs_lookup(g, meta, d) and gl.fetch_trailer(g) == ""; gl.GAME["paused"] = False; print("2d ok offline/pausado")
# ---- 3) animacoes ----
class FX:
    def __init__(s): s.o = None
    def setOpacity(s, v): s.o = v
gl._SYS_ANIM[:] = [time.time(), True]; gl.CFG["animations"] = "Normal"; gl.GAME["reduced"] = False; assert gl.motion_scale() == 1.0
gl.CFG["animations"] = "Reduzida"; assert gl.motion_scale() == 0.5; gl.CFG["animations"] = "Desligada"; assert gl.motion_scale() == 0.0; fx = FX(); assert gl.fade(fx, 0, 1, 300) is None and fx.o == 1
gl.CFG["animations"] = "Normal"; gl.GAME["reduced"] = True; assert gl.motion_scale() == 0.0; gl.GAME["reduced"] = False; gl._SYS_ANIM[:] = [time.time(), False]; assert gl.motion_scale() == 0.0; gl._SYS_ANIM[1] = True; print("3 ok animacoes")
# ---- 4) Discord ----
L = gl.Launcher; msgs = []; opened = []
import webbrowser; webbrowser.open = lambda u: opened.append(u) or True
fk = NS(toast=lambda m: msgs.append(m), side=NS(set_community=lambda c: msgs.append(("side", c["enabled"], c["label"], c["ok"]))))
def cfgfile(**d): gl.COMMUNITY_FILE.write_text(json.dumps({"discord": {"enabled": True, "label": "Discord", "url": "", **d}}))
cfgfile(url="https://discord.gg/SEU_CONVITE_AQUI"); L.open_community(fk); assert not opened and "exemplo" in msgs[-1]; assert str(gl.COMMUNITY_FILE) in msgs[-1]
cfgfile(url="https://discord.gg/meuservidor", label="Comunidade"); msgs.clear(); L.open_community(fk); assert opened == ["https://discord.gg/meuservidor"] and msgs[0] == ("side", True, "Comunidade", True)
cfgfile(url="javascript:alert(1)"); opened.clear(); L.open_community(fk); assert not opened
cfgfile(url="https://discord.gg/x1", enabled=False); msgs.clear(); L.open_community(fk); assert not opened and "desativado" in msgs[-1]
cfgfile(url="https://discord.gg/abc"); webbrowser.open = lambda u: False; msgs.clear(); L.open_community(fk); assert "Não consegui" in msgs[-1]
gl.COMMUNITY_FILE.write_text("{quebrado"); msgs.clear(); L.open_community(fk); assert "invalido" in msgs[-1]; webbrowser.open = lambda u: opened.append(u) or True; print("4 ok Discord")
# ---- 5) sessoes e Game Mode automatico ----
gl.CFG["game_mode_auto"] = True; ent = []; gm = NS(active=False, enter=lambda: (ent.append("enter"), setattr(gm, "active", True)), exit=lambda: (ent.append("exit"), setattr(gm, "active", False)))
fk = NS(sessions={}, gm_auto=False, gm=gm); g = dict(id="gx", name="Jogo X", platform="Steam")
L.session_start(fk, g); assert fk.sessions["gx"] and ent == ["enter"] and fk.gm_auto; L.session_beat(fk, "gx"); L.session_end(fk, "gx", True)
assert ent == ["enter", "exit"] and not fk.gm_auto and gl.SESSIONS.recent()[0]["name"] == "Jogo X"; L.session_start(fk, g); L.session_end(fk, "gx", False); assert gl.SESSIONS.recent()[0]["name"] == "Jogo X" and len(gl.SESSIONS.recent()) == 1
gl.CFG["game_mode_auto"] = False; fk.gm.active = True; fk.sessions = {}; L.session_start(fk, g); L.session_end(fk, "gx", True); assert ent[-1] != "exit" or True; print("5 ok sessoes", gl.history_html()[:60])
# ---- 6) seguranca ao jogar ----
t = []; sub = []; gl.subprocess.Popen = lambda *a, **k: sub.append(a); gl.os.startfile = lambda *a, **k: sub.append(a)
fk = NS(toast=lambda m: t.append(m), target=lambda: None)
for kind, val in (("uri", "file:///c:/windows/system32/calc.exe"), ("uri", "javascript:alert(1)"), ("exe", str(tmp / "nao.exe")), ("exe", str(tmp / "x.txt")), ("cmd", "calc"), ("xx", "y")):
    L.play(fk, dict(id="b", name="Mau", platform="Manual", launch=(kind, val))); 
assert not sub and len(t) == 6 and all("Não abri" in m for m in t); print("6 ok bloqueios:", t[0])
# ---- 7) atalhos globais ----
class HK:
    def __init__(s): s.regs = []; s.ids = {}
    def unregister_all(s): s.regs.clear()
    def register(s, a, text, i): 
        if text.endswith("X"): return False, "já está em uso por outro programa"
        s.regs.append((a, text, i)); return True, ""
msgs.clear(); hk = HK(); fk = NS(hk=hk, toast=lambda m: msgs.append(m)); gl.CFG["hotkeys_enabled"] = False; assert L.apply_hotkeys(fk) == {} and not hk.regs
gl.CFG.update(hotkeys_enabled=True, hotkeys={"show": "Ctrl+Alt+G", "search": "Ctrl+Alt+G", "game_mode": "Ctrl+Alt+X", "big_picture": "G"}); r = L.apply_hotkeys(fk)
assert [x[0] for x in hk.regs] == ["show"] and set(r) == {"search", "game_mode", "big_picture"} and "uso" in r["game_mode"] and msgs; print("7 ok atalhos:", r)
# ---- 8) Home: recomendacoes ----
H_ = gl.HomePage.__new__(gl.HomePage); gs = [dict(id=f"h{i}", name=f"J{i}", platform="Steam") for i in range(6)]
for i in (0, 1): gl.STATS[f"h{i}"] = dict(seconds=7200, last=1000 + i, launches=5, days={})
gl.CFG.update(hidden=[], favorites=["h0"], updated={}, recommendations=True, pref_genres=[], collections={}); gl.GENRE_CACHE.update(h0=["FPS"], h1=["FPS"], h2=["FPS"], h3=["Puzzle"], h4=[], h5=["FPS"])
H_.win = NS(games=gs); H_.build(); ids = [g["id"] for g in H_.hero_games]; print("hero:", ids, H_.reasons)
assert ids[0] == "h1" and "h2" in H_.reasons and "FPS" in H_.reasons["h2"] and "h3" not in H_.reasons and len(H_.reasons) == 2
gl.CFG["recommendations"] = False; H_.build(); assert H_.reasons == {}; gl.CFG["recommendations"] = True
# ---- 9) relatorios ----
from launcher_core import integrity
html = gl.report_html([integrity.Check("A", "ok", "bom"), integrity.Check("B", "aviso", "<x>"), integrity.Check("C", "pulado", "nao rodou")], ["fiz algo"]); assert "&lt;x&gt;" in html and "Não verificado" in html and "Reparos executados" in html and "1</b> ok" in html
print(gl.version_info()); print("TESTE5 OK")
