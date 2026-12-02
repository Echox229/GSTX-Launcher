"""Provedores de metadados (IGDB, RAWG) e busca de trailer (YouTube Data API). Cada um e independente e recebe o cliente HTTP
por parametro (facil de testar). Nao inventam resultado: sem correspondencia confiavel, devolvem None."""
import difflib, threading, time
from dataclasses import dataclass, field
from .search import fold

class ProviderError(Exception):
    def __init__(self, kind, msg): super().__init__(msg); self.kind = kind     # auth | rate | network | other

@dataclass
class GameInfo:
    provider: str; name: str; summary: str = ""; genres: list = field(default_factory=list); released: str = ""
    cover_url: str = ""; art_url: str = ""; video_ids: list = field(default_factory=list)

class RateLimiter:
    def __init__(self, min_interval): self.min, self.last, self.lock = min_interval, 0.0, threading.Lock()
    def wait(self):
        with self.lock:
            d = self.last + self.min - time.time()
            if d > 0: time.sleep(d)
            self.last = time.time()

def best_match(name, candidates, threshold=0.82):
    best, score = None, 0.0
    for c in candidates or []:
        sc = difflib.SequenceMatcher(None, fold(c.get("name", "")).replace(" ", ""), fold(name).replace(" ", "")).ratio()
        if sc > score: best, score = c, sc
    return best if score >= threshold else None

def _request(http, method, url, **kw):
    try: r = http.request(method, url, timeout=15, **kw)
    except Exception as e: raise ProviderError("network", f"sem conexão ou tempo esgotado ({type(e).__name__})")
    if r.status_code in (401, 403): raise ProviderError("auth", f"credencial recusada (HTTP {r.status_code})")
    if r.status_code == 429: raise ProviderError("rate", "limite de requisições atingido (HTTP 429)")
    if r.status_code >= 400: raise ProviderError("other", f"erro HTTP {r.status_code}")
    try: return r.json()
    except ValueError: raise ProviderError("other", "resposta inválida")

class IgdbProvider:
    name = "igdb"
    def __init__(self, http, client_id, secret, clock=time.time, pause=0.3):
        self.http, self.cid, self.secret, self.clock = http, client_id, secret, clock
        self.token, self.exp, self.fail, self.limiter = "", 0.0, 0.0, RateLimiter(pause)
    def configured(self): return bool(self.cid and self.secret)
    def _token(self):
        if self.token and self.clock() < self.exp - 60: return self.token
        if self.clock() - self.fail < 600: raise ProviderError("auth", "IGDB indisponível (falha recente; confira o Client ID/Secret)")
        try:
            j = _request(self.http, "POST", "https://id.twitch.tv/oauth2/token", params=dict(client_id=self.cid, client_secret=self.secret, grant_type="client_credentials"))
            self.token, self.exp = j["access_token"], self.clock() + float(j.get("expires_in", 3600))
        except (ProviderError, KeyError) as e:
            self.fail = self.clock(); raise e if isinstance(e, ProviderError) else ProviderError("auth", "resposta sem token")
        return self.token
    def _post(self, endpoint, body):
        self.limiter.wait()
        try: return _request(self.http, "POST", "https://api.igdb.com/v4/" + endpoint, headers={"Client-ID": self.cid, "Authorization": "Bearer " + self._token()}, data=body.encode("utf-8"))
        except ProviderError as e:
            if e.kind == "auth": self.token, self.exp = "", 0.0
            raise
    def test(self):
        try: self._token(); return True, "IGDB conectado"
        except ProviderError as e: return False, str(e)
    def lookup(self, name):
        q = name.replace('"', "")
        res = self._post("games", f'search "{q}"; fields name,summary,genres.name,first_release_date,cover.image_id,artworks.image_id,screenshots.image_id,videos.video_id,videos.name; limit 6;')
        b = best_match(name, res)
        if not b: return None
        art = (b.get("artworks") or b.get("screenshots") or [{}])[0].get("image_id"); vids = b.get("videos") or []
        vids.sort(key=lambda v: "trailer" not in str(v.get("name", "")).lower())
        rel = time.strftime("%d/%m/%Y", time.gmtime(b["first_release_date"])) if b.get("first_release_date") else ""
        img = lambda kind, i: f"https://images.igdb.com/igdb/image/upload/t_{kind}/{i}.jpg" if i else ""
        return GameInfo("igdb", b["name"], b.get("summary", ""), [x["name"] for x in b.get("genres", [])], rel, img("cover_big_2x", (b.get("cover") or {}).get("image_id")), img("1080p", art), [v["video_id"] for v in vids if v.get("video_id")])

class RawgProvider:
    """RAWG nao tem capa vertical (so imagem de fundo). Exige citar o RAWG como fonte (a tela de Configuracoes faz isso)."""
    name = "rawg"
    def __init__(self, http, key, pause=0.25): self.http, self.key, self.limiter = http, key, RateLimiter(pause)
    def configured(self): return bool(self.key)
    def _get(self, path, **params):
        self.limiter.wait(); return _request(self.http, "GET", "https://api.rawg.io/api" + path, params={"key": self.key, **params})
    def test(self):
        try: self._get("/games", page_size=1); return True, "RAWG conectado"
        except ProviderError as e: return False, str(e)
    def lookup(self, name):
        res = self._get("/games", search=name, search_precise="true", page_size=6).get("results")
        b = best_match(name, res)
        if not b: return None
        det = self._get(f"/games/{b['id']}") if b.get("id") else {}
        rel = ""
        if b.get("released"):
            y, m, d = b["released"].split("-"); rel = f"{d}/{m}/{y}"
        return GameInfo("rawg", b["name"], det.get("description_raw", "") or "", [x["name"] for x in b.get("genres", [])], rel, "", b.get("background_image") or "", [])

class YoutubeProvider:
    """Procura o trailer oficial pela YouTube Data API (cada busca custa 100 unidades da cota diaria; o resultado e guardado)."""
    name = "youtube"
    BAD = ("reaction", "review", "gameplay", "walkthrough", "tutorial", "how to", "mod ", "análise", "analise", "let's play", "lets play", "parody", "fan made")
    def __init__(self, http, key): self.http, self.key = http, key
    def configured(self): return bool(self.key)
    def _search(self, q):
        return _request(self.http, "GET", "https://www.googleapis.com/youtube/v3/search", params=dict(part="snippet", q=q, type="video", maxResults=8, key=self.key, safeSearch="moderate"))
    def test(self):
        try: self._search("trailer"); return True, "YouTube conectado"
        except ProviderError as e: return False, str(e)
    def find_trailer(self, name):
        """Devolve (video_id, titulo, canal) do melhor candidato ou None. Descarta videos que nao mencionam o jogo."""
        items = self._search(f"{name} official trailer").get("items", []); n = fold(name); best, bs = None, 0
        for it in items:
            sn = it.get("snippet", {}); title, chan = sn.get("title", ""), sn.get("channelTitle", ""); ft = fold(title)
            if n not in ft or not (it.get("id") or {}).get("videoId"): continue
            sc = 3 + (2 if "trailer" in ft else 0) + (1 if "official" in ft else 0) + (1 if "official" in fold(chan) or n in fold(chan) else 0) - (4 if any(b in title.lower() for b in self.BAD) else 0)
            if sc > bs: best, bs = (it["id"]["videoId"], title, chan), sc
        return best if bs >= 4 else None
