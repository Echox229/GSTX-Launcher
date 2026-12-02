# GSTX Launcher (Python + PySide6) — documento de retomada (v7.1)

## Como usar este documento
No chat novo, anexe estes arquivos: `game_launcher.py`, `requirements.txt`, `iniciar.bat`, `iniciar_debug.bat`, `build.bat`, `make_icon.py`, `logo.png`, `icon.ico` e este `.md`.
Cole a mensagem abaixo:

> Estou continuando um projeto de launcher de jogos para Windows feito em Python/PySide6. Leia o PROJETO_GameLauncher.md e o game_launcher.py anexados (versão 6 = visual GSTX neon roxo; a v4 funcionava na minha máquina, v5 e v6 ainda precisam ser testadas). Responda em português, me dê comandos prontos para PowerShell/cmd, e não reescreva o arquivo inteiro se uma edição pequena resolver. Quero continuar melhorando: [escreva aqui o que você quer].

## Quem é o usuário e o ambiente
- Fala português (BR), usa Windows, Python 3.13 instalado globalmente (sem venv), PySide6 6.12, pygame 2.6, psutil, requests.
- Pasta do projeto: `C:\Users\gd228\OneDrive\Documentos\Aplicativos Meus\GameLauncher` (OneDrive já desinstalado, o caminho é só um resquício).
- Usa PowerShell (`cd` sem `/d`, `.\script`) e às vezes cmd. Gosta de comandos prontos para colar.
- Tem canal/stream (por isso o overlay do OBS) e joga com controle Xbox.
- Quem escreveu o código não conseguiu rodar a interface (sem Windows/rede). Tudo foi validado só por compilação, checagem de nomes e testes das funções isoláveis. O usuário testou: a v4 abre normal.

## O que o app faz (v4)
- Biblioteca única de jogos: Steam, Epic, GOG, Ubisoft, EA, Battle.net, Riot (VALORANT/LoL/LoR), Xbox (X:\XboxGames), Hydra (pastas configuráveis), FiveM, instâncias Minecraft do CurseForge, pastas extras e jogos manuais (botão ＋).
- Capas e fundo: SteamGridDB (chave do usuário) com fallback na Steam. Trailer da Steam toca ao fundo (com cache). Descrição/gêneros/lançamento vêm da loja da Steam.
- Interface: carrossel com card que cresce no foco, fade entre fundos, linha "Continuar jogando", abas por loja + Recentes + Favoritos + Ocultos + coleções (📁), busca por nome ou #tag, ordenação.
- Tela de detalhes, tela de estatísticas (tempo por jogo, últimos 14 dias), galeria de capas/banners do SteamGridDB, menu de opções por jogo (botão direito / tecla M / X no controle).
- Overlay "Jogando agora" para OBS: servidor local em `http://localhost:8765/overlay`, mais `now_playing.txt`.
- Sons de navegação gerados por código, 6 temas de cor, ícone na bandeja, minimizar ao jogar.
- Controle Xbox/PlayStation via pygame, em todas as telas, incluindo diálogos e teclado virtual. Ícones de botões desenhados por código (Xbox, PlayStation ou teclado, automático).
- Servidores: aba FiveM (connect rápido via `fivem://connect/...`) e aba Minecraft (servidores lidos do `servers.dat` e dos logs das instâncias; botão copia o endereço).
- Log de erros e abertura rápida (cache da biblioteca + scan em segundo plano).

### v7.1: app instalável
- `CRIAR_APP.bat` → `build_app.py` (pip install → PyInstaller --onedir --windowed → copia para `%LOCALAPPDATA%\Programs\GSTX Launcher` preservando config/ e logs/ → atalhos). Dados do usuário ficam em `~\.gamelauncher` (fora do app). Janela lembra tamanho/posição (`CFG["geometry"]`); `QLockFile` impede duas instâncias. O `.exe` ainda não foi compilado/testado no Windows.

### v7: núcleo `launcher_core/` (leia README.md e docs/)
- Lógica sem interface em `launcher_core/` (defaults, storage, community, search, sessions, recommend, integrity, security, providers, downloads, hotkeys, gamemode, autostart) com testes em `tests/`. O `game_launcher.py` importa esses módulos (não os duplica).
- Config: `storage.read_json/write_json` (atômico + `.bak` + quarentena de arquivo corrompido), `merge_defaults/validate_config/migrate`. Padrões em `launcher_core/defaults.py`.
- Metadados: `provider_fill` (IGDB → RAWG → YouTube), `needs_lookup`, `meta["lookup"]`. Downloads de imagens via `DM` (DownloadManager). `GAME["paused"]/["reduced"]` = Game Mode.
- Discord: `config/community.json` + `Launcher.open_community/refresh_community`. Segurança: `security.validate_launch` em `play()`; só protocolos de lojas conhecidos.
- Novo: Sessões (`SESSIONS`), Integridade (`open_integrity`), Game Mode (`GameMode` + hooks), Big Picture (`set_big`), atalhos globais (`HotkeyManager` + `HotkeyFilter`), animações (`motion_scale`), recomendações na Início (`core_recommend`).
- Pendências e limites: `docs/PENDENCIAS.md`. Nada da v7 foi executado com a interface real ainda.

### Visual GSTX (v6, baseado no mockup que o usuário enviou)
- Menu lateral (`Sidebar`): logo, Início, Biblioteca, Recentes, Favoritos, Atualizados, Ocultos, LOJAS (uma por plataforma), COLEÇÕES, Servidores, Estatísticas, Configurações e status do controle (nome + bateria). As abas antigas viraram esses itens: `self.tabs` (QTabBar) continua existindo, **escondida**, só como lista/estado; o menu lateral chama `nav_to(chave)`.
- Duas páginas num `QStackedWidget`: **Início** (`HomePage`: destaque grande que gira a cada 9 s entre novidades, recentes e favoritos, com pontinhos; linha "Continuar jogando" com 3 cartões largos) e **Biblioteca** (o carrossel de antes, com fundo/trailer do jogo). `self.page` = "home" ou "lib"; `set_page()` troca (fundo e trailer do jogo só aparecem na Biblioteca; no Início o fundo é o `PurpleBg`).
- Navegação: no Início ←/→ gira o destaque (ou anda na linha), ↑/↓ alterna destaque/linha, Enter/A abre detalhes, Y/J joga, X/M opções, Q/E ou LB/RB vão para a Biblioteca. Na Biblioteca, Esc/B volta ao Início. Tecla H = Início. `target()` devolve o jogo em foco (detalhes > Início > carrossel).
- Barra superior: busca, ordenar (só na Biblioteca), sino (jogos atualizados), ＋ adicionar, relógio e botão "G" (menu F1).
- Arquivos de arte: `logo.png` (logo horizontal com fundo transparente) e `icon.ico`, procurados na pasta do app (e em `sys._MEIPASS` no exe). Sem eles, usa texto e ícone gerado.
- Tema padrão "Roxo Neon" (aplicado uma vez via `CFG["ui_v"]`); os outros temas continuam em Configurações. O exe agora se chama `GSTXLauncher`.
- **Ícones**: todos desenhados por código (traço em grade 24x24, `ICONS`, `paint_icon`, `icon_pm`, `mkicon`), sem emojis: menu lateral, barra superior, detalhes, estrelas dos cartões e bateria. Nos menus de opções (`ListMenu`) o emoji inicial do texto é trocado automaticamente por ícone (`EMOJI_ICON` / `split_icon`). Para adicionar um ícone novo: criar `_ic_<nome>(p, c)` no motor e usar o nome.
- `DimLayer` (pintada em código) escurece o fundo da Biblioteca, mais forte embaixo para a barra de atalhos ficar legível.
- A antiga tela inicial com relógio virou a página Início (o relógio ficou na barra superior).

### Novidades da v5 (escritas sem poder rodar no Windows: validadas por compilação, checagem de nomes e testes com bancos/dados falsos)
- **Novas lojas**: Amazon Games (banco `%LOCALAPPDATA%\Amazon Games\Data\Games\Sql\GameInstallInfo.sqlite`, abre por `amazon-games://play/<id>`), itch.io (`%APPDATA%\itch\db\butler.db`, abre o exe) e Microsoft Store (PowerShell `Get-AppxPackage`, cache de 6 h em `msstore.json`, abre por `shell:AppsFolder\...`). Em Configurações > Lojas e IGDB dá para ligar/desligar cada uma e marcar quais apps da Microsoft Store são jogos.
- **IGDB** (chaves do app em dev.twitch.tv, Client ID/Secret em Configurações > Lojas e IGDB): completa capa, fundo, descrição (em inglês), gêneros e data de lançamento só do que faltou. O trailer do IGDB é um vídeo do YouTube, baixado com `yt-dlp` (`yt-dlp[default]` no `requirements.txt`). **Desde nov/2025 o yt-dlp exige um executor de JavaScript (Deno 2.3+ ou Node 22+) e o pacote yt-dlp-ejs; sem isso o YouTube devolve "Requested format is not available".** O app detecta o executor (`js_runtime()`), avisa uma vez na tela e no log, e só marca o jogo como falho por 24 h (`meta["yt_failed"]` = horário), depois tenta de novo. Se falhar, o jogo fica só com a imagem de fundo.
- **Página Início** (ver Visual GSTX acima) e **protetor de tela** (após N minutos sem usar, toca os trailers já baixados, sem som; sem trailers usa os fundos). Não ativa com jogo rodando, janela inativa ou diálogo aberto.
- **Bateria do controle**: pygame só informa níveis (vazia/baixa/média/cheia/cabo). Ícone no menu lateral; aviso quando fica baixa.
- **Estatísticas**: resumo semanal (total, variação, jogo mais jogado, dias jogados, sequência atual e recorde, média por dia).
- **Duplicados**: selo "também em ..." no card, nos detalhes e item "Jogar pela <loja>" no menu do jogo.
- **Saves**: item "Pasta de saves / configurações" no menu do jogo (procura em Documentos, Saved Games, AppData e Steam userdata; se nada for achado abre a busca no PCGamingWiki).
- **Atualizações da Steam**: compara o `buildid` dos manifests a cada escaneamento (a primeira vez só registra). Selo "ATUALIZADO", aba "Atualizados", aviso na tela e na bandeja; sai ao jogar ou pelo menu.
- **Log** agora fica em `<pasta do app>\logs\launcher.log` (cai em `~\.gamelauncher` se não der para gravar).

## Atalhos
Teclado: ←/→ navegar, ↑ Continuar jogando, Enter detalhes, M opções, F favoritar, S ordenar, Q/E abas, / ou Ctrl+F busca, G servidores, T estatísticas, F1 menu, F2 config, F11 tela cheia, Esc voltar.
Controle: D-pad/analógico navega, A detalhes, B voltar, X opções do jogo, Y favoritar, LB/RB abas, R3 busca (teclado virtual), Start menu principal, Back/View configurações, L3 estatísticas.

## Arquivos do projeto
- `game_launcher.py`: o app inteiro (arquivo único, ~1500 linhas).
- `requirements.txt`: PySide6, requests, pygame, psutil, pyinstaller.
- `iniciar.bat`: abre sem terminal (usa venv se existir, senão Python global). `iniciar_debug.bat`: abre com terminal e pausa, para ver erros.
- `build.bat` + `make_icon.py`: geram `dist\GameLauncher\GameLauncher.exe` com ícone (PyInstaller, modo --onedir).

## Dados do usuário (ficam em `C:\Users\gd228\.gamelauncher\`)
- `config.json`: chave do SteamGridDB, favoritos, coleções, tags, ocultos, jogos manuais, servidores FiveM, pastas extras, tema, volumes etc.
- `stats.json`: tempo jogado, última vez, aberturas, tempo por dia.
- `library.json`: cache da última biblioteca. `msstore.json`: cache dos apps da Microsoft Store. O log fica em `<pasta do app>\logs\launcher.log` (inclui tempo de cada scanner).
- `cache\<id>\`: capa, fundo, trailer, meta.json. `covers\`: capas/banners escolhidos pelo usuário (não são apagados ao limpar o cache). `sounds\`: WAVs gerados.

## Estrutura do código (ordem no arquivo)
1. Config/estatísticas (`CFG`, `STATS`, `st(id)`), log (`log`, `BUS`, excepthook; `LOG_DIR`).
2. Scanners: `scan_steam/epic/gog/amazon/itch/msstore/ubisoft/ea/battlenet/riot/xbox/fivem/minecraft/manual`, `scan_all()` (roda em thread). `best_exe()` usa cache `EXES`.
3. Metadados: `fetch_assets(g)` (SteamGridDB → Steam → IGDB via `igdb_fill`), `fetch_trailer(g)`, `cover_path(g)`, `bg_path(g)`.
4. Threads: `Job` (QRunnable + sinal), `Tracker` (psutil, mede tempo de jogo; sinais `tick`/`ended`).
5. Overlay OBS (`OverlayHandler`, `start_overlay`), sons (`Sounds`), ícone (`app_icon`).
6. Widgets: `Card` (selos), `Carousel`, `BatteryIcon`, `HomeScreen`, `ScreenSaver`, `MiniRow`/`MiniCard`, `HintBar` (ícones de controle), `BarChart`, `StatsView`, `Details`.
7. Diálogos: `Settings` (abas), `AddGame`, `Organize`, `ListMenu`, `VirtualKeyboard`, `ServerEdit`, `ServersHub`, `Gallery`, `Toast`.
8. `Launcher` (QMainWindow): camadas (vídeo + imagem de fundo, escurecimento, UI), menus, teclado, controle (`pad_poll` / `pad_modal`).

Modelo de um jogo (dict): `id, name, platform, launch=(tipo, valor), install_dir` e opcionais `steam_id, build, manual, info, cover_url, track_cmd, mc_dir`.
Tipos de `launch`: `uri` (os.startfile), `exe` (Popen), `cmd` (Popen com lista, usado pela Riot), `mc` (abre o CurseForge).
Dialogs aceitam o controle implementando `pad_input(acao)`; os demais usam navegação genérica (`pad_modal`).

## Limitações e pontos não testados
- Minecraft/CurseForge: não há (que eu tenha confirmado) jeito de abrir uma instância específica de fora. O card abre o CurseForge, copia o nome da instância e o usuário clica em Play. O tempo de jogo é medido quando o java da instância aparece.
- Riot: comando `RiotClientServices.exe --launch-product=<produto> --launch-patchline=live` é o padrão conhecido, mas não foi confirmado na máquina do usuário.
- Detecção de GOG, Ubisoft, EA e Battle.net lê o registro do Windows (palpite não testado em máquina real). Hydra depende de pastas configuradas em Configurações > Pastas.
- Controle PlayStation: mapeamento de botões é palpite (SDL HIDAPI); Xbox é o caso principal.
- Seletores de arquivo/pasta do Windows não são controláveis por controle.
- Enums do Qt são usados no estilo curto (`Qt.AlignCenter`), que funciona no PySide6 6.12 do usuário.

- v5: Amazon Games, itch.io e Microsoft Store dependem de formatos internos dos apps (não confirmados na máquina do usuário). A detecção de "o que é jogo" na Microsoft Store é uma heurística; o tempo de jogo de apps UWP pode não ser medido (o Windows protege esses processos).
- v5: descrições do IGDB vêm em inglês; trailers do IGDB dependem do `yt-dlp` e do YouTube.
- v5: tecla H abre o Início. Protetor de tela e "abrir no Início" são configuráveis em Configurações > Aparência e som.

## Ideias que ficaram para depois
- Discord Rich Presence e atualizar a categoria da live na Twitch automaticamente (as chaves do Twitch já são usadas pelo IGDB).
- Modo live (silenciar sons e esconder jogos privados), backup/restauração das configurações, iniciar com o Windows.
- Ajustes finos do visual depois que o usuário testar (tamanhos, espaçamentos, cores).
- Instalador de verdade.
- Importar listas da Steam não instaladas.
- Se algo falhar: pedir as últimas linhas de `launcher.log` (`Get-Content ".\logs\launcher.log" -Tail 40   # dentro da pasta do app`) ou rodar `iniciar_debug.bat`.
