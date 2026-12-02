"""Testes da logica do launcher (sem interface). Rodar:  python -m unittest discover -s tests -v"""
import json, os, sys, tempfile, threading, time, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from launcher_core import autostart, storage, community, search, sessions, recommend, security, integrity, providers, downloads, hotkeys, gamemode
from launcher_core.defaults import DEFAULTS

class T(unittest.TestCase):
    def setUp(self): self.tmp = Path(tempfile.mkdtemp())

class TestStorage(T):
    def test_atomic_and_backup(self):
        p = self.tmp / "c.json"; storage.write_json(p, {"a": 1}); storage.write_json(p, {"a": 2})
        self.assertEqual(json.loads(p.read_text())["a"], 2); self.assertEqual(json.loads((self.tmp / "c.json.bak").read_text())["a"], 1)
    def test_corrupt_recovers_from_backup(self):
        p = self.tmp / "c.json"; storage.write_json(p, {"a": 1}); storage.write_json(p, {"a": 2}); p.write_text("{quebrado")
        data, st = storage.read_json(p, {}); self.assertEqual((data["a"], st), (1, "recuperado_do_backup")); self.assertTrue(list(self.tmp.glob("c.json.corrupt-*")))
    def test_corrupt_without_backup_and_new(self):
        p = self.tmp / "x.json"; self.assertEqual(storage.read_json(p, {})[1], "novo"); p.write_text("nope"); d, st = storage.read_json(p, {"k": 1}); self.assertEqual((d, st), ({"k": 1}, "corrompido"))
    def test_bad_backup_not_overwritten_by_corrupt_main(self):
        p = self.tmp / "c.json"; storage.write_json(p, {"a": 1}); storage.write_json(p, {"a": 2}); p.write_text("lixo"); storage.write_json(p, {"a": 3})
        self.assertEqual(json.loads((self.tmp / "c.json.bak").read_text())["a"], 1)   # o lixo nunca vira backup
    def test_merge_and_validate(self):
        cfg, fixes = storage.merge_defaults(DEFAULTS, {"screensaver_min": "cinco", "theme": "Verde", "novo_campo": 7, "hotkeys": {"show": "Ctrl+Alt+H"}})
        self.assertEqual(cfg["screensaver_min"], 5); self.assertEqual(cfg["novo_campo"], 7); self.assertEqual(cfg["hotkeys"]["show"], "Ctrl+Alt+H"); self.assertEqual(cfg["hotkeys"]["search"], "Ctrl+Alt+F"); self.assertTrue(fixes)
        cfg.update(overlay_port=80, theme="Inexistente", sound_volume=500); f = storage.validate_config(cfg)
        self.assertEqual((cfg["overlay_port"], cfg["theme"], cfg["sound_volume"], len(f)), (1024, "Roxo Neon", 100, 3))
    def test_bool_is_not_int(self):
        cfg, fixes = storage.merge_defaults(DEFAULTS, {"screensaver_min": True}); self.assertEqual(cfg["screensaver_min"], 5)
    def test_migrate(self):
        c = {"config_version": 3}; storage.migrate(c); self.assertEqual(c["config_version"], 7)

class TestCommunity(T):
    def test_validate(self):
        ok = lambda u, a=False: community.validate_url(u, a)[0]
        self.assertTrue(ok("https://discord.gg/abc123")); self.assertTrue(ok("https://discord.com/invite/abc"))
        for bad in ("", "http://discord.gg/abc", "javascript:alert(1)", "https://discord.gg/SEU_CONVITE_AQUI", "file:///c:/x", "https://user:pw@discord.gg/abc", "https://evil.com/x", "https://discord.gg/", "https://discord.gg/a b"): self.assertFalse(ok(bad), bad)
        self.assertTrue(ok("https://meusite.com.br/discord", True)); self.assertFalse(ok("https://localhost/x", True))
    def test_load_edit_without_restart(self):
        p = community.config_path(self.tmp); self.assertTrue(community.ensure_file(p)); c = community.load(p); self.assertFalse(c["ok"]); self.assertTrue(c["enabled"])
        d = json.loads(p.read_text()); d["discord"]["url"] = "https://discord.gg/meuservidor"; d["discord"]["label"] = "Comunidade"; p.write_text(json.dumps(d))
        c = community.load(p); self.assertTrue(c["ok"]); self.assertEqual(c["label"], "Comunidade")
        d["discord"]["enabled"] = False; p.write_text(json.dumps(d)); self.assertFalse(community.load(p)["enabled"])
        community.ensure_file(p); self.assertEqual(json.loads(p.read_text())["discord"]["label"], "Comunidade")   # nao sobrescreve
    def test_broken_file(self):
        p = self.tmp / "c.json"; p.write_text("{oops"); c = community.load(p); self.assertFalse(c["ok"]); self.assertIn("invalido", c["message"])
        self.assertIn("nao encontrado", community.load(self.tmp / "nada.json")["message"])

class TestSearch(T):
    def setUp(self):
        super().setUp(); self.g = [dict(id="a", name="Pokémon Café Mix", platform="Steam"), dict(id="b", name="DOOM Eternal", platform="Epic"), dict(id="c", name="Hollow Knight", platform="GOG"), dict(id="d", name="Amnésia", platform="Steam")]
        self.ctx = search.Context(tags={"c": ["Metroidvania"]}, genres=lambda i: {"b": ["Shooter", "FPS"], "d": ["Horror"]}.get(i, []), favorites={"b"}, collections={"FPS": ["b"]}, stats={"b": {"seconds": 3600, "launches": 2}})
    def names(self, q): qq = search.parse_query(q); return [g["name"] for g in self.g if search.matches(qq, g, self.ctx)]
    def test_accent_case(self): self.assertEqual(self.names("pokemon cafe"), ["Pokémon Café Mix"]); self.assertEqual(self.names("AMNESIA"), ["Amnésia"]); self.assertEqual(self.names("café"), ["Pokémon Café Mix"])
    def test_filters(self):
        self.assertEqual(self.names("genero:fps"), ["DOOM Eternal"]); self.assertEqual(self.names("loja:steam"), ["Pokémon Café Mix", "Amnésia"]); self.assertEqual(self.names("#metroid"), ["Hollow Knight"])
        self.assertEqual(self.names("is:fav"), ["DOOM Eternal"]); self.assertEqual(self.names("col:fps"), ["DOOM Eternal"]); self.assertEqual(self.names("is:novo loja:steam"), ["Pokémon Café Mix", "Amnésia"]); self.assertEqual(self.names("is:jogado"), ["DOOM Eternal"])
    def test_words_and_genre_and_empty(self): self.assertEqual(self.names("horror"), ["Amnésia"]); self.assertEqual(self.names("doom xyz"), []); self.assertEqual(len(self.names("")), 4); self.assertIn("Nenhum jogo encontrado", search.describe_empty("xyz"))
    def test_large_library_speed(self):
        big = [dict(id=str(i), name=f"Jogo número {i} Ação", platform="Steam") for i in range(20000)]; q = search.parse_query("acao 19999"); t = time.time()
        r = [g for g in big if search.matches(q, g, self.ctx)]; self.assertEqual(len(r), 1); self.assertLess(time.time() - t, 2.0)

class TestSessions(T):
    def test_flow_and_crash_recovery(self):
        now = [1000.0]; p = self.tmp / "s.json"; log = sessions.SessionLog(p, clock=lambda: now[0]); sid = log.start("g1", "Jogo")
        self.assertEqual(log.start("g1", "Jogo"), sid)                                   # sem sessao duplicada
        now[0] += 600; log.beat(sid); now[0] += 5; s = log.finish(sid); self.assertEqual(s["secs"], 605); self.assertEqual(log.total_secs("g1"), 605)
        sid2 = log.start("g2", "Outro"); now[0] += 120; log.beat(sid2); now[0] += 4000                  # app fechado sem avisar
        log2 = sessions.SessionLog(p, clock=lambda: now[0]); self.assertEqual(log2.reconcile(), 1); r = [s for s in log2.recent() if s["game"] == "g2"][0]; self.assertEqual((r["secs"], r["estimated"]), (120, True))
    def test_never_seen_is_discarded_and_clear(self):
        log = sessions.SessionLog(self.tmp / "s.json"); sid = log.start("g", "G"); log.finish(sid, seen=False); self.assertEqual(log.recent(), []); sid = log.start("g", "G"); log.finish(sid); log.clear(); self.assertEqual(log.recent(), [])
    def test_corrupt_file(self):
        p = self.tmp / "s.json"; p.write_text("{"); self.assertEqual(sessions.SessionLog(p).items, [])

class TestRecommend(T):
    def test_explained_and_no_invention(self):
        games = [dict(id=str(i), name=n, platform="Steam") for i, n in enumerate(["A FPS jogado", "B FPS novo", "C Puzzle novo", "D Sem dados"])]
        gen = {"0": ["FPS"], "1": ["FPS"], "2": ["Puzzle"]}; stats = {"0": {"seconds": 36000, "launches": 20}}
        r = recommend.recommend(games, stats, {"0"}, lambda i: gen.get(i, []))
        self.assertEqual([g["name"] for g, _ in r][0], "B FPS novo"); self.assertIn("FPS", r[0][1]); self.assertNotIn("D Sem dados", [g["name"] for g, _ in r])
        self.assertEqual(recommend.recommend(games, {}, set(), lambda i: gen.get(i, [])), [])   # sem historico nao recomenda
        r2 = recommend.recommend(games, {}, set(), lambda i: gen.get(i, []), pref_genres=["puzzle"]); self.assertEqual(r2[0][0]["name"], "C Puzzle novo"); self.assertIn("Puzzle", r2[0][1])
        self.assertEqual(recommend.recommend(games, stats, {"0"}, lambda i: gen.get(i, []), hidden={"1"}), [])   # o unico candidato esta oculto

class TestSecurity(T):
    def test_launch(self):
        exe = self.tmp / "g.exe"; exe.write_bytes(b"x"); ok = security.validate_launch
        self.assertTrue(ok("uri", "steam://rungameid/10")[0]); self.assertTrue(ok("uri", "shell:AppsFolder\\Pkg!App")[0]); self.assertTrue(ok("exe", str(exe))[0]); self.assertTrue(ok("cmd", [str(exe), "--x"])[0])
        for k, v in (("uri", "file:///c:/windows/system32/calc.exe"), ("uri", "javascript:alert(1)"), ("uri", "ms-msdt:/id x"), ("uri", "cmd /c calc"), ("exe", str(self.tmp / "nao.exe")), ("exe", str(self.tmp / "a.txt")), ("exe", "x*.exe"), ("cmd", "calc"), ("cmd", []), ("zzz", "x")): self.assertFalse(ok(k, v)[0], (k, v))
    def test_urls_and_inside(self):
        self.assertTrue(security.is_web_url("https://a.com/x")); self.assertFalse(security.is_web_url("file:///x")); self.assertFalse(security.is_web_url("https://u:p@a.com"))
        self.assertTrue(security.inside(self.tmp, self.tmp / "a" / "b")); self.assertFalse(security.inside(self.tmp / "a", self.tmp / "a" / ".." / "b"))

class Ctx:
    pass
class TestIntegrity(T):
    def make(self):
        c = Ctx(); c.cache_dir = self.tmp / "cache"; c.log_dir = self.tmp / "logs"; c.cfg_file, c.stats_file, c.sessions_file = self.tmp / "config.json", self.tmp / "stats.json", self.tmp / "sessions.json"
        exe = self.tmp / "ok.exe"; exe.write_bytes(b"x")
        c.games = [dict(id="g1", name="Bom", platform="Manual", launch=("exe", str(exe)), install_dir=str(self.tmp)), dict(id="g2", name="Sumiu", platform="Manual", launch=("exe", str(self.tmp / "sumiu.exe")), install_dir=str(self.tmp / "x"))]
        c.cfg = json.loads(json.dumps(DEFAULTS)); c.cfg["manual_games"] = [dict(name="Sumiu", launch=["exe", str(self.tmp / "sumiu.exe")], install_dir=str(self.tmp / "x"))]; c.cfg["extra_folders"] = [str(self.tmp / "naoexiste")]
        c.saved = []; c.save_cfg = lambda: c.saved.append(1); c.stats = {}; return c
    def by(self, res): return {r.name: r for r in res}
    def test_detects_and_repairs(self):
        c = self.make(); (c.cache_dir / "g1").mkdir(parents=True); (c.cache_dir / "g1" / "meta.json").write_text("{x"); (c.cache_dir / "g1" / "cover.jpg").write_bytes(b""); (c.cache_dir / "g1" / "a.jpg.part").write_bytes(b"1")
        c.cfg["screensaver_min"] = 9999; storage.write_json(c.cfg_file, {"a": 1}); c.stats_file.write_text("{lixo")
        r = self.by(integrity.run_checks(c))
        self.assertEqual(r["Arquivo de configuração"].status, "ok"); self.assertEqual(r["Arquivo de estatísticas"].status, "erro"); self.assertEqual(r["Valores da configuração"].status, "aviso")
        self.assertEqual(r["Pastas de jogos configuradas"].status, "aviso"); self.assertEqual(r["Executáveis e pastas dos jogos"].fix, "remove_missing_manual"); self.assertEqual(r["Cache de capas e metadados"].fix, "cache_fix")
        self.assertEqual(r["Conexão com as APIs"].status, "pulado")                               # nao verificado -> nao pode ser 'ok'
        res = integrity.run_checks(c); done = integrity.apply_repairs(c, res)                       # sem permissao para o reparo destrutivo
        self.assertFalse((c.cache_dir / "g1" / "meta.json").exists()); self.assertFalse(list((c.cache_dir / "g1").glob("*.part"))); self.assertEqual(c.cfg["screensaver_min"], 120); self.assertEqual(len(c.cfg["manual_games"]), 1); self.assertTrue(c.saved)
        integrity.apply_repairs(c, res, allow_destructive=True); self.assertEqual(c.cfg["manual_games"], [])
    def test_all_good_and_online(self):
        c = self.make(); c.games = c.games[:1]; c.cfg["extra_folders"] = []; c.cfg["manual_games"] = []; r = integrity.run_checks(c, online=True); self.assertFalse([x for x in r if x.status in ("erro", "aviso") and x.name != "Capas dos jogos"])
        c.test_providers = lambda: {"IGDB": (False, "credencial recusada")}; r = self.by(integrity.run_checks(c, online=True)); self.assertEqual(r["API IGDB"].status, "erro")
    def test_check_does_not_move_corrupt_files(self):
        c = self.make(); c.stats_file.write_text("{lixo"); integrity.run_checks(c); self.assertTrue(c.stats_file.exists())

class FakeResp:
    def __init__(self, code=200, data=None, chunks=(), headers=None): self.status_code, self._d, self._c, self.headers = code, data, chunks, headers or {}
    def json(self):
        if self._d is None: raise ValueError
        return self._d
    def iter_content(self, n): return iter(self._c)
    def close(self): pass
class FakeHttp:
    def __init__(self, routes): self.routes, self.calls = routes, []
    def request(self, method, url, **kw):
        self.calls.append((method, url, kw)); r = next((v for k, v in self.routes.items() if k in url), None)
        if isinstance(r, Exception): raise r
        return r() if callable(r) else r
    get = lambda self, url, **kw: self.request("GET", url, **kw)

class TestProviders(T):
    IG = [dict(name="Other", summary="x"), dict(name="Super Indie Game", summary="Um jogo.", genres=[{"name": "Puzzle"}], first_release_date=1600000000, cover=dict(image_id="c1"), artworks=[dict(image_id="a1")], videos=[dict(video_id="v0", name="Gameplay"), dict(video_id="v1", name="Launch Trailer")])]
    def test_igdb(self):
        http = FakeHttp({"oauth2/token": FakeResp(data={"access_token": "T", "expires_in": 3600}), "igdb.com/v4/games": FakeResp(data=self.IG)}); p = providers.IgdbProvider(http, "id", "sec", pause=0)
        i = p.lookup("Super Indie Game (Demo)".split(" (")[0]); self.assertEqual((i.genres, i.released, i.video_ids[0]), (["Puzzle"], "13/09/2020", "v1")); self.assertTrue(i.cover_url.endswith("c1.jpg"))
        self.assertIsNone(p.lookup("Nada a ver com isso") if False else providers.best_match("Nada a ver", self.IG))
        p.lookup("Super Indie Game"); self.assertEqual(sum("oauth2" in c[1] for c in http.calls), 1)   # token reaproveitado
    def test_igdb_errors(self):
        p = providers.IgdbProvider(FakeHttp({"oauth2/token": FakeResp(401)}), "id", "bad", pause=0); self.assertEqual(p.test()[0], False)
        with self.assertRaises(providers.ProviderError) as e: p.lookup("X")
        self.assertEqual(e.exception.kind, "auth")                                                    # falha recente: nao martela a API
        n = len(p.http.calls); self.assertRaises(providers.ProviderError, p.lookup, "X"); self.assertEqual(len(p.http.calls), n)
        self.assertEqual(providers.IgdbProvider(FakeHttp({"oauth2": OSError("x")}), "i", "s").test()[0], False)
    def test_rawg(self):
        http = FakeHttp({"/games/7": FakeResp(data={"description_raw": "Descrição"}), "/games": FakeResp(data={"results": [dict(id=7, name="Celeste", released="2018-01-25", genres=[{"name": "Platformer"}], background_image="http://img/x.jpg")]})})
        i = providers.RawgProvider(http, "K", pause=0).lookup("Celeste"); self.assertEqual((i.released, i.genres, i.summary, i.cover_url), ("25/01/2018", ["Platformer"], "Descrição", "")); self.assertEqual(i.art_url, "http://img/x.jpg")
        self.assertIsNone(providers.RawgProvider(FakeHttp({"/games": FakeResp(data={"results": []})}), "K", pause=0).lookup("Nada"))
        with self.assertRaises(providers.ProviderError) as e: providers.RawgProvider(FakeHttp({"/games": FakeResp(429)}), "K", pause=0).lookup("X")
        self.assertEqual(e.exception.kind, "rate")
    def test_youtube(self):
        items = [dict(id={"videoId": "r"}, snippet={"title": "Hades REACTION trailer", "channelTitle": "Fan"}), dict(id={"videoId": "ok"}, snippet={"title": "Hades - Official Launch Trailer", "channelTitle": "Supergiant Games"}),
                 dict(id={"videoId": "x"}, snippet={"title": "Outro jogo qualquer trailer", "channelTitle": "Y"})]
        y = providers.YoutubeProvider(FakeHttp({"youtube/v3/search": FakeResp(data={"items": items})}), "K"); self.assertEqual(y.find_trailer("Hades")[0], "ok"); self.assertIsNone(y.find_trailer("Celeste"))
        with self.assertRaises(providers.ProviderError): providers.YoutubeProvider(FakeHttp({"search": FakeResp(403)}), "K").find_trailer("Hades")

class TestDownloads(T):
    def mgr(self, resp, **kw):
        class H:
            def __init__(s): s.n = 0
            def get(s, url, **k): s.n += 1; return resp(s.n)
        h = H(); return downloads.DownloadManager(h, backoff=0.01, **kw), h
    def test_ok_progress_and_dedupe(self):
        m, h = self.mgr(lambda n: FakeResp(200, chunks=[b"ab", b"cd"], headers={"Content-Length": "4"})); d = self.tmp / "a" / "cover.jpg"
        r = [None, None]; ts = [threading.Thread(target=lambda i=i: r.__setitem__(i, m.fetch("http://x/c.jpg", d))) for i in (0, 1)]; [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(d.read_bytes(), b"abcd"); self.assertFalse(list(d.parent.glob("*.part"))); s = m.snapshot()[0]; self.assertEqual((s["state"], s["progress"], s["host"]), ("concluido", 1.0, "x"))
    def test_unknown_size_has_no_percentage(self):
        m, h = self.mgr(lambda n: FakeResp(200, chunks=[b"abc"])); m.fetch("http://x/a", self.tmp / "u.jpg"); self.assertIsNone(m.snapshot()[0]["progress"])
    def test_retry_then_ok_and_incomplete(self):
        m, h = self.mgr(lambda n: FakeResp(500) if n < 3 else FakeResp(200, chunks=[b"zz"], headers={"Content-Length": "2"})); m.fetch("http://x/a", self.tmp / "r.jpg"); self.assertEqual(h.n, 3)
        m2, _ = self.mgr(lambda n: FakeResp(200, chunks=[b"zz"], headers={"Content-Length": "9"}), retries=2); d = self.tmp / "i.jpg"
        with self.assertRaises(downloads.DownloadError): m2.fetch("http://x/a", d)
        self.assertFalse(d.exists()); self.assertFalse(list(self.tmp.glob("i.jpg.part")))              # nada incompleto fica no cache
    def test_offline_paused_cancel(self):
        m, _ = self.mgr(lambda n: FakeResp(200, chunks=[b"a"]), offline=lambda: True); self.assertRaises(downloads.OfflineError, m.fetch, "http://x", self.tmp / "o.jpg")
        m, _ = self.mgr(lambda n: FakeResp(200, chunks=[b"a"]), paused=lambda: True); self.assertRaises(downloads.PausedError, m.fetch, "http://x", self.tmp / "p.jpg")
        ev = threading.Event()
        def slow(n):
            def gen():
                for _ in range(200):
                    if ev.wait(0.01): return
                    yield b"a"
            return type("R", (), {"status_code": 200, "headers": {}, "iter_content": lambda s, n: gen(), "close": lambda s: None})()
        m, _ = self.mgr(slow); t = threading.Thread(target=lambda: self._try(m, self.tmp / "c.jpg")); t.start(); time.sleep(0.15); m.cancel_all(); t.join(5); self.assertEqual(m.snapshot()[0]["state"], "cancelado"); self.assertFalse((self.tmp / "c.jpg").exists())
    def _try(self, m, d):
        try: m.fetch("http://x/a", d)
        except downloads.DownloadError: pass
    def test_clean_partials(self):
        f = self.tmp / "a.jpg.part"; f.write_bytes(b"1"); old = time.time() - 7200; os.utime(f, (old, old)); self.assertEqual(downloads.DownloadManager.clean_partials(self.tmp), 1)

class TestHotkeys(T):
    def test_parse(self):
        self.assertEqual(hotkeys.parse_hotkey("Ctrl+Alt+G"), (0x3, ord("G"))); self.assertEqual(hotkeys.parse_hotkey("ctrl + shift + F5"), (0x6, 0x74)); self.assertEqual(hotkeys.parse_hotkey("Win+Space")[1], 0x20)
        for bad in ("", "G", "Ctrl", "Ctrl+Alt+Del", "Alt+F4", "Ctrl+Shift+Esc", "Win+L", "Ctrl+Foo+G", "Ctrl+@", "Ctrl+F25"): self.assertRaises(ValueError, hotkeys.parse_hotkey, bad)
    def test_conflicts_and_manager(self):
        c = hotkeys.find_conflicts({"a": "Ctrl+Alt+G", "b": "ctrl+alt+g", "c": "G", "d": ""}); self.assertEqual(set(c), {"b", "c"})
        class U32:
            def __init__(s): s.reg = []
            def RegisterHotKey(s, h, i, m, vk):
                if vk == ord("X"): return 0
                s.reg.append((i, m, vk)); return 1
            def UnregisterHotKey(s, h, i): s.reg = [r for r in s.reg if r[0] != i]
        u = U32(); m = hotkeys.HotkeyManager(u); m._err = lambda: 1409
        self.assertEqual(m.register("show", "Ctrl+Alt+G", 1), (True, "")); self.assertEqual(m.register("x", "Ctrl+Alt+X", 2), (False, "já está em uso por outro programa")); self.assertEqual(m.register("y", "Foo", 3)[0], False)
        self.assertEqual(m.action_for(1), "show"); m.unregister_all(); self.assertEqual(u.reg, []); self.assertIsNone(m.action_for(1))
        self.assertFalse(hotkeys.HotkeyManager(None).register("a", "Ctrl+Alt+G", 1)[0] if sys.platform != "win32" else False)

class TestGameMode(T):
    def test_actions_and_restore(self):
        exe = self.tmp / "tool.exe"; exe.write_bytes(b"x"); calls = []; log = []
        acts = [dict(name="Fechar overlay", path=str(exe), args=["--quiet"], when="enter"), dict(name="Voltar", path=str(exe), when="exit"), dict(name="Ruim", path=str(self.tmp / "nao.exe"), when="enter"), dict(path=str(exe), when="talvez"), "lixo"]
        class Hook:
            def __init__(s, n): s.n = n
            def enter(s): log.append("enter " + s.n)
            def exit(s): log.append("exit " + s.n)
        gm = gamemode.GameMode([Hook("anim"), Hook("net")], lambda: acts, runner=lambda cmd, **kw: calls.append((cmd, kw.get("shell"))))
        self.assertTrue(gm.enter()); self.assertFalse(gm.enter()); self.assertEqual(calls, [([str(exe), "--quiet"], False)])           # so a valida roda, sem shell
        self.assertTrue(gm.exit()); self.assertFalse(gm.exit()); self.assertEqual(log, ["enter anim", "enter net", "exit net", "exit anim"]); self.assertEqual(len(calls), 2)
    def test_wallpaper_command(self):
        exe, wp = self.tmp / "wallpaper64.exe", self.tmp / "project.json"; exe.write_bytes(b"x"); wp.write_text("{}")
        self.assertEqual(gamemode.wallpaper_command(str(exe), str(wp))[0], [str(exe), "-control", "openWallpaper", "-file", str(wp)]); self.assertIsNone(gamemode.wallpaper_command(str(exe), str(self.tmp / "no.json"))[0]); self.assertIsNone(gamemode.wallpaper_command("", str(wp))[0])

class TestConfigIO(T):
    def test_export_import_reset(self):
        cfg = json.loads(json.dumps(DEFAULTS)); cfg.update(theme="Verde", rawg_key="SEGREDO", favorites=["a"], igdb_secret="S2"); p = self.tmp / "e.json"
        storage.export_config(cfg, p); txt = p.read_text(); self.assertNotIn("SEGREDO", txt); self.assertNotIn("S2", txt); self.assertIn("Verde", txt)
        new, fixes = storage.import_config(p, {"rawg_key": "SEGREDO"}, DEFAULTS); self.assertEqual((new["theme"], new["rawg_key"], new["favorites"]), ("Verde", "SEGREDO", ["a"]))
        (self.tmp / "x.json").write_text('{"outro": 1}'); self.assertRaises(ValueError, storage.import_config, self.tmp / "x.json", {}, DEFAULTS); self.assertRaises(ValueError, storage.import_config, self.tmp / "nao.json", {}, DEFAULTS)
        old = storage.reset_to_defaults(cfg, DEFAULTS); self.assertEqual((cfg["theme"], cfg["favorites"], cfg["rawg_key"], old["theme"]), ("Roxo Neon", ["a"], "SEGREDO", "Verde"))
        storage.export_config(cfg, p, include_secrets=True); self.assertIn("SEGREDO", p.read_text())

class TestAutostart(T):
    def test_cmd_and_registry(self):
        self.assertEqual(autostart.command_line(True, "C:/App/GSTX.exe"), '"C:/App/GSTX.exe"'); self.assertEqual(autostart.command_line(False, "C:/Py/python.exe", "C:/a/game_launcher.py"), '"C:/Py/pythonw.exe" "C:/a/game_launcher.py"')
        class K:
            def __init__(s, d): s.d = d
            def __enter__(s): return s
            def __exit__(s, *a): return False
        class W:
            HKEY_CURRENT_USER, KEY_SET_VALUE, REG_SZ = 1, 2, 3
            def __init__(s): s.d = {}
            def OpenKey(s, *a): return K(s.d)
            def SetValueEx(s, k, n, r, t, v): s.d[n] = v
            def QueryValueEx(s, k, n):
                if n not in s.d: raise FileNotFoundError
                return s.d[n], 1
            def DeleteValue(s, k, n):
                if n not in s.d: raise FileNotFoundError
                del s.d[n]
        w = W(); self.assertFalse(autostart.is_enabled(w)); self.assertEqual(autostart.set_enabled(True, "cmd", w), (True, "")); self.assertTrue(autostart.is_enabled(w)); self.assertEqual(autostart.set_enabled(False, "", w), (True, "")); self.assertFalse(autostart.is_enabled(w)); self.assertTrue(autostart.set_enabled(False, "", w)[0])

if __name__ == "__main__": unittest.main()
