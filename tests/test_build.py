"""Testes das funcoes do build_app.py (sem rodar o PyInstaller)."""
import os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import build_app

class TestBuild(unittest.TestCase):
    def setUp(self): self.tmp = Path(tempfile.mkdtemp())
    def test_args(self):
        (self.tmp / "icon.ico").write_bytes(b"i"); (self.tmp / "logo.png").write_bytes(b"l"); a = build_app.pyinstaller_args(self.tmp, True, True)
        self.assertIn("--windowed", a); self.assertIn("--onedir", a); self.assertEqual(a[a.index("--name") + 1], "GSTXLauncher"); self.assertEqual(a[-1], str(self.tmp / "game_launcher.py"))
        self.assertIn(f"{self.tmp / 'logo.png'}{os.pathsep}.", a); self.assertIn("yt_dlp_ejs", a); self.assertIn("--icon", a)
        b = build_app.pyinstaller_args(self.tmp); self.assertNotIn("yt_dlp", b)
        e = self.tmp / "vazio"; e.mkdir(); self.assertNotIn("--icon", build_app.pyinstaller_args(e))
    def test_install_preserves_user_files(self):
        dist, dest = self.tmp / "dist", self.tmp / "dest"; (dist / "_internal").mkdir(parents=True); (dist / "_internal" / "novo.dll").write_text("novo"); (dist / build_app.EXE).write_text("exe-novo")
        (dest / "_internal").mkdir(parents=True); (dest / "_internal" / "velho.dll").write_text("velho"); (dest / "config").mkdir(); (dest / "config" / "community.json").write_text("MEU"); (dest / "logs").mkdir(); (dest / "logs" / "launcher.log").write_text("log"); (dest / build_app.EXE).write_text("exe-velho")
        exe = build_app.install(dist, dest); self.assertEqual(exe.read_text(), "exe-novo"); self.assertTrue((dest / "_internal" / "novo.dll").exists()); self.assertFalse((dest / "_internal" / "velho.dll").exists())
        self.assertEqual((dest / "config" / "community.json").read_text(), "MEU"); self.assertEqual((dest / "logs" / "launcher.log").read_text(), "log")
    def test_install_brings_project_config_only_if_missing(self):
        dist, dest, proj = self.tmp / "dist", self.tmp / "dest", self.tmp / "proj"; dist.mkdir(); (dist / build_app.EXE).write_text("x"); proj.mkdir(); (proj / "community.json").write_text("DO PROJETO")
        build_app.install(dist, dest, proj); self.assertEqual((dest / "config" / "community.json").read_text(), "DO PROJETO")
        (dest / "config" / "community.json").write_text("EDITADO"); build_app.install(dist, dest, proj); self.assertEqual((dest / "config" / "community.json").read_text(), "EDITADO")
    def test_shortcut_script_escapes_quotes(self):
        sc = build_app.shortcut_script("C:/Users/O'Brien/App/GSTXLauncher.exe", "C:/Users/O'Brien/App"); self.assertIn("O''Brien", sc); self.assertIn("CreateShortcut", sc); self.assertIn("GSTX Launcher.lnk", sc)
    def test_dest_dir_and_tail(self):
        self.assertEqual(build_app.dest_dir({"LOCALAPPDATA": "C:/L"}), Path("C:/L") / "Programs" / "GSTX Launcher"); f = self.tmp / "l.log"; f.write_text("\n".join(str(i) for i in range(100))); self.assertEqual(build_app.tail(f, 3), "97\n98\n99"); self.assertEqual(build_app.tail(self.tmp / "x"), "(sem log)")

if __name__ == "__main__": unittest.main()
