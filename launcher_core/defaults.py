"""Valores padrao da configuracao. Edite aqui para mudar o que um 'restaurar padrao' faz."""
CONFIG_VERSION = 7

THEMES = {"Roxo Neon": "#9a5cff", "Azul": "#4da3ff", "Verde": "#3ecf5a", "Roxo": "#a971ff", "Laranja": "#ff9d3d", "Vermelho": "#ff5469", "Rosa": "#ff6fb5"}
SORTS = ["A-Z", "Mais jogados", "Recentes", "Plataforma"]
ANIMATION_LEVELS = ["Normal", "Reduzida", "Desligada"]

DEFAULTS = {
    "config_version": CONFIG_VERSION, "ui_v": 6,
    # biblioteca
    "extra_folders": [], "hydra_folders": [], "manual_games": [], "minecraft_dirs": [], "fivem_servers": [],
    "favorites": [], "collections": {}, "tags": {}, "hidden": [], "sort": "A-Z",
    "scan_amazon": True, "scan_itch": True, "scan_msstore": True, "msstore_include": [], "msstore_exclude": [],
    "seen_builds": {}, "updated": {}, "notify_updates": True,
    # metadados / trailers
    "steamgriddb_key": "", "asked_key": False, "igdb_id": "", "igdb_secret": "", "rawg_key": "", "youtube_key": "",
    "use_igdb": True, "use_rawg": True, "use_youtube": True, "offline": False, "play_trailer": True, "volume": 0,
    # aparencia / desempenho
    "theme": "Roxo Neon", "icon_style": "Auto", "fullscreen": False, "animations": "Normal", "home_screen": True,
    "screensaver": True, "screensaver_min": 5, "sounds": True, "sound_volume": 60,
    # sistema
    "tray_close": False, "min_on_play": False, "start_with_windows": False, "overlay": True, "overlay_port": 8765,
    # recomendacoes
    "recommendations": True, "pref_genres": [],
    # modos
    "game_mode_auto": False, "game_mode_minimize": True, "wallpaper_exe": "", "wallpaper_game": "", "wallpaper_normal": "",
    "big_picture": False, "geometry": "",
    # atalhos globais (desligados por padrao para nao interferir nos jogos)
    "hotkeys_enabled": False,
    "hotkeys": {"show": "Ctrl+Alt+G", "search": "Ctrl+Alt+F", "game_mode": "Ctrl+Alt+M", "big_picture": "Ctrl+Alt+B"},
}

# limites numericos e opcoes validas (usado por storage.validate_config)
LIMITS = {"screensaver_min": (1, 120), "overlay_port": (1024, 65535), "sound_volume": (0, 100), "volume": (0, 100)}
CHOICES = {"theme": list(THEMES), "sort": SORTS, "animations": ANIMATION_LEVELS}
