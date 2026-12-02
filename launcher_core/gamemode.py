"""Game Mode: reduz distracoes enquanto voce joga. Nao encerra processos, antivirus, drivers nem servicos do Windows,
nao mexe no Defender/Windows Update e nao promete ganho de FPS. Tudo o que muda e restaurado ao sair."""
import os, subprocess
from pathlib import Path
from .security import validate_exe

def validate_action(a):
    """Acao externa configurada pelo usuario: {'name','path','args':[...],'when':'enter'|'exit'}. Sem shell."""
    if not isinstance(a, dict): return False, "acao invalida"
    if a.get("when") not in ("enter", "exit"): return False, "'when' deve ser enter ou exit"
    if not isinstance(a.get("args", []), list) or not all(isinstance(x, str) for x in a.get("args", [])): return False, "'args' deve ser uma lista de textos"
    return validate_exe(a.get("path", ""))

def run_actions(actions, when, runner=subprocess.Popen, log=lambda m: None):
    """Executa as acoes de 'enter' ou 'exit'. Devolve [(nome, ok, mensagem)]."""
    out = []
    for a in actions or []:
        if not isinstance(a, dict) or a.get("when") != when: continue
        ok, msg = validate_action(a); name = a.get("name") or Path(str(a.get("path", "?"))).name
        if ok:
            try: runner([a["path"], *a.get("args", [])], shell=False, creationflags=0x08000000 if os.name == "nt" else 0); msg = "executada"
            except Exception as e: ok, msg = False, str(e)
        out.append((name, ok, msg)); log(f"Game Mode ({when}) {name}: {msg}")
    return out

def wallpaper_command(exe, project):
    """Comando de linha de comando do Wallpaper Engine para abrir um wallpaper (opcional; nao testado neste ambiente)."""
    ok, msg = validate_exe(exe)
    if not ok: return None, f"Wallpaper Engine: {msg}"
    if not project or not os.path.exists(project): return None, "arquivo do wallpaper nao encontrado"
    return [exe, "-control", "openWallpaper", "-file", project], ""

class GameMode:
    """Guarda o estado anterior e restaura ao desativar. 'hooks' sao funcoes da interface (reduzir animacoes, pausar downloads...)."""
    def __init__(self, hooks, actions=lambda: [], runner=subprocess.Popen, log=lambda m: None):
        self.hooks, self.actions, self.runner, self.log, self.active = hooks, actions, runner, log, False
    def enter(self):
        if self.active: return False
        self.active = True
        for h in self.hooks: h.enter()
        run_actions(self.actions(), "enter", self.runner, self.log); return True
    def exit(self):
        if not self.active: return False
        self.active = False
        for h in reversed(self.hooks):
            try: h.exit()
            except Exception as e: self.log(f"Game Mode: falha ao restaurar {h}: {e}")
        run_actions(self.actions(), "exit", self.runner, self.log); return True
