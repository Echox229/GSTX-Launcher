"""Iniciar com o Windows (chave HKCU\\...\\Run: nao precisa de administrador)."""
import sys
RUN_KEY, VALUE = r"Software\Microsoft\Windows\CurrentVersion\Run", "GSTXLauncher"

def command_line(frozen, executable, script=""):
    """Comando gravado no registro. Fora do exe usa pythonw (sem janela de terminal)."""
    if frozen: return f'"{executable}"'
    pyw = executable[:-10] + "pythonw.exe" if executable.lower().endswith("python.exe") else executable
    return f'"{pyw}" "{script}"'

def _w(winreg): 
    if winreg is None and sys.platform == "win32":
        import winreg as w; return w
    return winreg

def is_enabled(winreg=None):
    w = _w(winreg)
    if not w: return False
    try:
        with w.OpenKey(w.HKEY_CURRENT_USER, RUN_KEY) as k: w.QueryValueEx(k, VALUE); return True
    except OSError: return False

def set_enabled(on, cmd, winreg=None):
    """(ok, mensagem)."""
    w = _w(winreg)
    if not w: return False, "disponivel apenas no Windows"
    try:
        with w.OpenKey(w.HKEY_CURRENT_USER, RUN_KEY, 0, w.KEY_SET_VALUE) as k:
            if on: w.SetValueEx(k, VALUE, 0, w.REG_SZ, cmd)
            else:
                try: w.DeleteValue(k, VALUE)
                except FileNotFoundError: pass
        return True, ""
    except OSError as e: return False, str(e)
