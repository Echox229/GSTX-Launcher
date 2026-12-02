"""Pesquisa local: ignora maiusculas/acentos e aceita filtros (#tag, genero:, loja:, col:, is:fav ...)."""
import re, unicodedata
from functools import lru_cache
from dataclasses import dataclass, field

@lru_cache(maxsize=8192)
def fold(s):
    s = unicodedata.normalize("NFKD", (s or "").lower())
    return re.sub(r"[^a-z0-9#:]+", " ", "".join(c for c in s if not unicodedata.combining(c))).strip()

@dataclass
class Query:
    words: list = field(default_factory=list); tags: list = field(default_factory=list); genres: list = field(default_factory=list)
    plats: list = field(default_factory=list); cols: list = field(default_factory=list); flags: set = field(default_factory=set)
    def empty(self): return not (self.words or self.tags or self.genres or self.plats or self.cols or self.flags)

PREFIX = {"genero": "genres", "genre": "genres", "g": "genres", "loja": "plats", "plat": "plats", "plataforma": "plats", "p": "plats", "col": "cols", "colecao": "cols"}
FLAGS = {"fav", "novo", "jogado"}

def parse_query(text):
    q = Query()
    for tok in fold(text).split():
        if tok.startswith("#") and len(tok) > 1: q.tags.append(tok[1:])
        elif ":" in tok:
            k, _, v = tok.partition(":")
            if k == "is" and v in FLAGS: q.flags.add(v)
            elif k in PREFIX and v: getattr(q, PREFIX[k]).append(v)
            elif tok.strip(":"): q.words.append(tok.replace(":", ""))
        else: q.words.append(tok)
    return q

@dataclass
class Context:
    tags: dict = field(default_factory=dict)            # id -> [tags]
    genres: object = lambda gid: []                      # funcao id -> [generos]
    favorites: set = field(default_factory=set)
    collections: dict = field(default_factory=dict)      # nome -> [ids]
    stats: dict = field(default_factory=dict)            # id -> {"seconds","launches",...}

def matches(q, g, ctx):
    if q.empty(): return True
    gid, name = g["id"], fold(g["name"])
    tags = [fold(t) for t in ctx.tags.get(gid, [])]; genres = [fold(x) for x in ctx.genres(gid)]
    if any(not any(t in x for x in tags) for t in q.tags): return False
    if any(not any(t in x for x in genres) for t in q.genres): return False
    if any(t not in fold(g.get("platform", "")) for t in q.plats): return False
    if q.cols and not all(any(t in fold(c) and gid in ids for c, ids in ctx.collections.items()) for t in q.cols): return False
    st = ctx.stats.get(gid, {}); played = bool(st.get("seconds") or st.get("launches"))
    if "fav" in q.flags and gid not in ctx.favorites: return False
    if "jogado" in q.flags and not played: return False
    if "novo" in q.flags and played: return False
    return all(w in name or any(w in t for t in tags) or any(w in x for x in genres) for w in q.words)

def describe_empty(text):
    """Mensagem para resultado vazio."""
    return f"Nenhum jogo encontrado para “{text.strip()}”." if text.strip() else "Nenhum jogo nesta lista."
