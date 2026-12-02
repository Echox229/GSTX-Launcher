"""Cria o aplicativo (GSTXLauncher.exe), instala em %LOCALAPPDATA%\\Programs\\GSTX Launcher e cria os atalhos.
Use o CRIAR_APP.bat (dois cliques). Suas informacoes NAO ficam dentro do app: ficam em C:\\Users\\<voce>\\.gamelauncher,
entao reinstalar/atualizar nunca as apaga. config\\ e logs\\ da pasta instalada tambem sao preservados."""
import importlib.util, os, shutil, subprocess, sys
from pathlib import Path

APP_NAME, EXE = "GSTX Launcher", "GSTXLauncher.exe"

def dest_dir(env=None):
    env = env if env is not None else os.environ
    return Path(env.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Programs" / APP_NAME

def pyinstaller_args(root, have_ytdlp=False, have_ejs=False):
    root = Path(root); a = ["--noconfirm", "--clean", "--onedir", "--windowed", "--name", "GSTXLauncher",
                            "--distpath", str(root / "dist"), "--workpath", str(root / "build"), "--specpath", str(root / "build")]
    if (root / "icon.ico").exists(): a += ["--icon", str(root / "icon.ico")]
    for f in ("logo.png", "icon.ico"):
        if (root / f).exists(): a += ["--add-data", f"{root / f}{os.pathsep}."]
    if have_ytdlp: a += ["--hidden-import", "yt_dlp", "--collect-submodules", "yt_dlp"]
    if have_ejs: a += ["--collect-all", "yt_dlp_ejs"]
    return a + [str(root / "game_launcher.py")]

def install(dist_app, dest, project_config=None):
    """Copia o app gerado para dest. Apaga so o que e do programa (_internal e o exe); config/ e logs/ do dest ficam intactos."""
    dist_app, dest = Path(dist_app), Path(dest); dest.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(dest / "_internal", ignore_errors=True)
    for item in dist_app.iterdir():
        if item.name in ("config", "logs"): continue
        if item.is_dir(): shutil.copytree(item, dest / item.name, dirs_exist_ok=True)
        else: shutil.copy2(item, dest / item.name)
    if project_config and (Path(project_config) / "community.json").exists() and not (dest / "config" / "community.json").exists():   # leva o seu community.json se voce ja editou
        (dest / "config").mkdir(exist_ok=True); shutil.copy2(Path(project_config) / "community.json", dest / "config" / "community.json")
    return dest / EXE

def shortcut_script(target, workdir, name=APP_NAME):
    q = lambda p: str(p).replace("'", "''")
    return ("$s = New-Object -ComObject WScript.Shell; "
            "foreach ($d in @([Environment]::GetFolderPath('Desktop'), (Join-Path $env:APPDATA 'Microsoft\\Windows\\Start Menu\\Programs'))) { "
            f"$l = $s.CreateShortcut((Join-Path $d '{q(name)}.lnk')); $l.TargetPath = '{q(target)}'; $l.WorkingDirectory = '{q(workdir)}'; $l.IconLocation = '{q(target)},0'; $l.Description = '{q(name)}'; $l.Save() }}")

def tail(path, n=30):
    try: return "\n".join(Path(path).read_text("utf-8", errors="replace").splitlines()[-n:])
    except OSError: return "(sem log)"

class Fail(Exception): pass

def run(cmd, log, label):
    print(f"  {label} ...", flush=True)
    r = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT); log.flush()
    if r.returncode != 0: raise Fail(f"{label} falhou (codigo {r.returncode})")
    print("  ok", flush=True)

def main():
    root = Path(__file__).resolve().parent; os.chdir(root); logfile = root / "criar_app.log"
    print("=" * 56 + f"\n  {APP_NAME} - criando o aplicativo\n" + "=" * 56)
    print("Isso leva de 3 a 10 minutos na primeira vez. Nao feche esta janela.\n")
    try:
        with open(logfile, "w", encoding="utf-8") as log:
            if sys.version_info < (3, 10): raise Fail("Python 3.10 ou mais novo e necessario")
            print(f"[1/4] Python {sys.version.split()[0]}")
            print("[2/4] Instalando os pacotes necessarios"); run([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"], log, "pip install")
            if os.name == "nt": subprocess.run(["taskkill", "/im", EXE, "/f"], capture_output=True)   # fecha o app se estiver aberto
            print("[3/4] Gerando o aplicativo (PyInstaller)")
            args = pyinstaller_args(root, importlib.util.find_spec("yt_dlp") is not None, importlib.util.find_spec("yt_dlp_ejs") is not None)
            run([sys.executable, "-m", "PyInstaller", *args], log, "PyInstaller")
            dist_app = root / "dist" / "GSTXLauncher"
            if not (dist_app / EXE).exists(): raise Fail("o PyInstaller terminou, mas o .exe nao foi encontrado")
            print("[4/4] Instalando e criando atalhos"); dest = dest_dir(); exe = install(dist_app, dest, root / "config")
            if os.name == "nt": run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", shortcut_script(exe, dest)], log, "criando atalhos")
    except Fail as e:
        print(f"\nERRO: {e}\nVeja o arquivo criar_app.log (ultimas linhas abaixo) e me envie se precisar de ajuda:\n  {logfile}\n" + "-" * 56 + "\n" + tail(logfile)); return 1
    except Exception as e:
        print(f"\nERRO inesperado: {type(e).__name__}: {e}\nArquivo de log: {logfile}"); return 1
    print(f"\nPRONTO!\n  Aplicativo instalado em: {dest}\n  Atalhos criados na Area de Trabalho e no Menu Iniciar: \"{APP_NAME}\"\n"
          f"  Suas informacoes ficam em: {Path.home() / '.gamelauncher'}  (nao sao apagadas ao atualizar)\n")
    if hasattr(os, "startfile"):
        try: os.startfile(str(exe))
        except OSError: pass
    return 0

if __name__ == "__main__": sys.exit(main())
