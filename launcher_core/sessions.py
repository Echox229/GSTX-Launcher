"""Historico de sessoes. Cada sessao e gravada ao iniciar (aberta) para que um fechamento inesperado nao a perca."""
import time, uuid
from pathlib import Path
from .storage import read_json, write_json

class SessionLog:
    def __init__(self, path, max_entries=2000, clock=time.time):
        self.path, self.max, self.clock = Path(path), max_entries, clock
        data, self.status = read_json(self.path, {"sessions": []})
        self.items = [s for s in data.get("sessions", []) if isinstance(s, dict) and "id" in s and "start" in s]
        self._flushed = 0.0
    def _save(self): write_json(self.path, {"sessions": self.items[-self.max:]}); self._flushed = self.clock()
    def reconcile(self):
        """No inicio do app: sessoes que ficaram abertas (queda de energia, fechamento forcado) sao encerradas pela ultima vez vista."""
        n = 0
        for s in self.items:
            if s.get("end") is None:
                end = s.get("last_seen") or s["start"]; s["end"], s["secs"], s["estimated"] = end, max(0, int(end - s["start"])), True; n += 1
        if n: self.items = [s for s in self.items if s["secs"] > 0]; self._save()
        return n
    def start(self, gid, name):
        """Evita sessoes duplicadas: se ja ha uma aberta para o mesmo jogo, reaproveita."""
        now = self.clock()
        for s in reversed(self.items):
            if s["game"] == gid and s.get("end") is None and now - (s.get("last_seen") or s["start"]) < 300: return s["id"]
        s = {"id": uuid.uuid4().hex[:8], "game": gid, "name": name, "start": now, "last_seen": now, "end": None, "secs": 0, "estimated": False}
        self.items.append(s); self._save(); return s["id"]
    def _find(self, sid): return next((s for s in reversed(self.items) if s["id"] == sid), None)
    def beat(self, sid):
        s = self._find(sid)
        if s and s.get("end") is None:
            s["last_seen"] = self.clock()
            if self.clock() - self._flushed > 30: self._save()
    def finish(self, sid, seen=True):
        """seen=False: o jogo nunca foi detectado em execucao; a sessao e descartada em vez de registrar tempo falso."""
        s = self._find(sid)
        if not s: return None
        if not seen: self.items.remove(s); self._save(); return None
        s["end"] = self.clock(); s["secs"] = max(0, int(s["end"] - s["start"])); self._save(); return s
    def recent(self, n=100): return sorted((s for s in self.items if s.get("end") is not None), key=lambda s: -s["start"])[:n]
    def total_secs(self, gid): return sum(s["secs"] for s in self.items if s["game"] == gid and s.get("end") is not None)
    def clear(self): self.items = []; self._save()
