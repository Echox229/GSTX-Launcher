"""Atalhos globais do Windows (RegisterHotKey). A validacao e pura (testavel); o registro real so roda no Windows."""
import sys

MODS = {"ctrl": 0x2, "control": 0x2, "alt": 0x1, "shift": 0x4, "win": 0x8, "meta": 0x8}
NAMED = {"space": 0x20, "tab": 0x09, "home": 0x24, "end": 0x23, "insert": 0x2D, "delete": 0x2E, "pageup": 0x21, "pagedown": 0x22, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28}
RESERVED = {(0x1, 0x73), (0x2 | 0x1, 0x2E), (0x2 | 0x4, 0x1B), (0x8, 0x4C), (0x1, 0x09), (0x2, 0x1B)}   # Alt+F4, Ctrl+Alt+Del, Ctrl+Shift+Esc, Win+L, Alt+Tab, Ctrl+Esc
MOD_NOREPEAT, WM_HOTKEY, ERROR_ALREADY_REGISTERED = 0x4000, 0x0312, 1409

def parse_hotkey(text):
    """'Ctrl+Alt+G' -> (modificadores, tecla_virtual). Levanta ValueError com mensagem em portugues."""
    parts = [p.strip().lower() for p in (text or "").replace(" ", "").split("+") if p.strip()]
    if not parts: raise ValueError("atalho vazio")
    key, mods = parts[-1], 0
    for m in parts[:-1]:
        if m not in MODS: raise ValueError(f"modificador desconhecido: {m}")
        mods |= MODS[m]
    if key in MODS: raise ValueError("falta a tecla principal")
    if len(key) == 1 and key.isalnum() and key.isascii(): vk = ord(key.upper())
    elif key.startswith("f") and key[1:].isdigit() and 1 <= int(key[1:]) <= 24: vk = 0x70 + int(key[1:]) - 1
    elif key in NAMED: vk = NAMED[key]
    else: raise ValueError(f"tecla desconhecida: {key}")
    if not mods: raise ValueError("use pelo menos um modificador (Ctrl, Alt, Shift ou Win)")
    if (mods, vk) in RESERVED: raise ValueError("combinação reservada pelo Windows")
    return mods, vk

def find_conflicts(mapping):
    """mapping: acao -> texto. Devolve {acao: mensagem} para combinacoes invalidas ou repetidas entre as acoes."""
    out, seen = {}, {}
    for action, text in mapping.items():
        if not (text or "").strip(): continue
        try: combo = parse_hotkey(text)
        except ValueError as e: out[action] = str(e); continue
        if combo in seen: out[action] = f"mesma combinação de “{seen[combo]}”"
        else: seen[combo] = action
    return out

class HotkeyManager:
    """Registra/libera atalhos. user32 pode ser injetado nos testes."""
    def __init__(self, user32=None):
        if user32 is None and sys.platform == "win32":
            import ctypes; user32 = ctypes.windll.user32; self._err = ctypes.get_last_error if hasattr(ctypes, "get_last_error") else lambda: ctypes.windll.kernel32.GetLastError()
        else: self._err = lambda: 0
        self.u, self.ids = user32, {}
    def register(self, action, text, idx):
        """(ok, mensagem). Nunca levanta erro: informa quando a combinacao nao pode ser registrada."""
        try: mods, vk = parse_hotkey(text)
        except ValueError as e: return False, str(e)
        if not self.u: return False, "atalhos globais so funcionam no Windows"
        if not self.u.RegisterHotKey(None, idx, mods | MOD_NOREPEAT, vk):
            return False, "já está em uso por outro programa" if self._err() == ERROR_ALREADY_REGISTERED else f"o Windows recusou o registro (erro {self._err()})"
        self.ids[idx] = action; return True, ""
    def unregister_all(self):
        for idx in list(self.ids):
            try: self.u.UnregisterHotKey(None, idx)
            except Exception: pass
        self.ids.clear()
    def action_for(self, idx): return self.ids.get(idx)
