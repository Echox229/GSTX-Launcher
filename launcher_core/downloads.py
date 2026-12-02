"""Fila de downloads de capas e imagens (NAO baixa jogos). Limite de simultaneos, deduplicacao, cancelamento, tentativas,
arquivos .part removidos em falhas e progresso real (so quando o servidor informa o tamanho)."""
import os, threading, time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

class DownloadError(Exception): pass
class OfflineError(DownloadError): pass
class PausedError(DownloadError): pass

@dataclass
class Task:
    url: str; dest: Path; state: str = "na fila"      # na fila | baixando | concluido | falhou | cancelado
    done: int = 0; total: int = 0; error: str = ""; tries: int = 0
    cancel: threading.Event = field(default_factory=threading.Event); finished: threading.Event = field(default_factory=threading.Event)

class DownloadManager:
    def __init__(self, http, max_workers=3, retries=3, backoff=1.0, offline=lambda: False, paused=lambda: False):
        self.http, self.retries, self.backoff, self.offline, self.paused = http, retries, backoff, offline, paused
        self.pool, self.tasks, self.lock = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="dl"), {}, threading.Lock()
    def fetch(self, url, dest, wait=True, timeout=180):
        """Baixa url para dest. Pedidos repetidos do mesmo destino compartilham a mesma tarefa."""
        if self.offline(): raise OfflineError("modo offline ativado")
        if self.paused(): raise PausedError("downloads pausados (Game Mode)")
        dest = Path(dest); key = str(dest)
        with self.lock:
            t = self.tasks.get(key)
            if not t or t.finished.is_set(): t = self.tasks[key] = Task(url, dest); self.pool.submit(self._run, t)
        if wait:
            if not t.finished.wait(timeout): raise DownloadError("tempo esgotado")
            if t.state != "concluido": raise DownloadError(t.error or t.state)
        return dest
    def _run(self, t):
        part = t.dest.with_name(t.dest.name + ".part")
        try:
            for attempt in range(1, self.retries + 1):
                t.tries = attempt; t.state = "baixando"; t.done = 0
                try: self._download(t, part); t.state = "concluido"; return
                except DownloadError as e:
                    if t.cancel.is_set(): t.state = "cancelado"; t.error = "cancelado"; return
                    t.error = str(e)
                except Exception as e:
                    if t.cancel.is_set(): t.state = "cancelado"; t.error = "cancelado"; return
                    t.error = f"{type(e).__name__}: {e}"
                if attempt < self.retries and not t.cancel.wait(self.backoff * 2 ** (attempt - 1)): continue
                break
            if t.state not in ("cancelado", "concluido"): t.state = "falhou"
        finally:
            if t.state != "concluido":
                try: part.unlink()
                except OSError: pass
            t.finished.set()
    def _download(self, t, part):
        t.dest.parent.mkdir(parents=True, exist_ok=True)
        r = self.http.get(t.url, stream=True, timeout=30)
        try:
            if r.status_code >= 400: raise DownloadError(f"HTTP {r.status_code}")
            try: t.total = int(r.headers.get("Content-Length") or 0)
            except (ValueError, AttributeError): t.total = 0
            with open(part, "wb") as f:
                for chunk in r.iter_content(1 << 16):
                    if t.cancel.is_set(): raise DownloadError("cancelado")
                    f.write(chunk); t.done += len(chunk)
        finally:
            close = getattr(r, "close", None)
            if close: close()
        if t.done == 0: raise DownloadError("arquivo vazio")
        if t.total and t.done != t.total: raise DownloadError(f"download incompleto ({t.done} de {t.total} bytes)")
        os.replace(part, t.dest)
    def cancel_all(self):
        with self.lock:
            for t in self.tasks.values():
                if not t.finished.is_set(): t.cancel.set()
    def snapshot(self, limit=40):
        """Lista para a tela: progress e None quando nao ha tamanho conhecido (a tela mostra 'processando', sem percentual inventado)."""
        with self.lock: ts = list(self.tasks.values())[-limit:]
        return [dict(name=t.dest.name, host=urlparse(t.url).hostname or "", state=t.state, done=t.done, total=t.total, progress=(t.done / t.total if t.total else None), error=t.error, tries=t.tries) for t in ts]
    def prune(self, keep=60):
        with self.lock:
            fin = [k for k, t in self.tasks.items() if t.finished.is_set()]
            for k in fin[:-keep] if len(fin) > keep else []: del self.tasks[k]
    @staticmethod
    def clean_partials(folder, older_than=3600):
        n = 0
        for f in Path(folder).rglob("*.part"):
            try:
                if time.time() - f.stat().st_mtime > older_than: f.unlink(); n += 1
            except OSError: pass
        return n
