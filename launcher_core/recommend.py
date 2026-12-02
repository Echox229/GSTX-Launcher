"""Recomendacoes locais e explicaveis. So usa dados que existem; sem dados suficientes, nao recomenda nada."""
from collections import Counter
from .search import fold

def taste_profile(games, stats, favorites, genres_of, pref_genres=()):
    """Peso por genero: favoritos (+3), horas jogadas (ate +5 por jogo), aberturas recentes e preferencias manuais (+6)."""
    w = Counter()
    for g in games:
        gen, s = genres_of(g["id"]), stats.get(g["id"], {})
        if not gen: continue
        pts = (3 if g["id"] in favorites else 0) + min(5, (s.get("seconds", 0) / 3600) * 0.5) + min(2, s.get("launches", 0) * 0.2)
        for x in gen: w[x] += pts
    for x in pref_genres: w[x] += 6
    return Counter({k: v for k, v in w.items() if v > 0})

def recommend(games, stats, favorites, genres_of, collections=None, pref_genres=(), limit=3, hidden=()):
    """Devolve [(jogo, motivo)] com jogos ainda nao iniciados que combinam com o seu gosto."""
    seen = {fold(x): x for g in games for x in genres_of(g["id"])}
    pref_genres = [seen.get(fold(x), x) for x in pref_genres]      # "shooter" e "Shooter" valem o mesmo
    prof = taste_profile(games, stats, favorites, genres_of, pref_genres)
    out = []
    fav_cols = {c for c, ids in (collections or {}).items() if any(i in favorites for i in ids)}
    for g in games:
        s = stats.get(g["id"], {})
        if g["id"] in hidden or s.get("seconds") or s.get("launches") or g["id"] in favorites: continue
        gen = genres_of(g["id"]); score, best = 0.0, None
        for x in gen:
            if prof.get(x, 0) > score: score, best = prof[x], x
        reason = None
        if best: reason = f"Recomendado porque você costuma jogar {best}" if best not in pref_genres or prof[best] > 6 else f"Recomendado porque {best} está nos seus gêneros preferidos"
        else:
            col = next((c for c in fav_cols if g["id"] in (collections or {}).get(c, [])), None)
            if col: score, reason = 1.0, f"Recomendado porque está na coleção “{col}”, que tem jogos seus favoritos"
        if reason: out.append((score, g["name"].lower(), g, reason))
    out.sort(key=lambda t: (-t[0], t[1]))
    return [(g, r) for _, _, g, r in out[:limit]]
