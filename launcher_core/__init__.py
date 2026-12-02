"""Logica do GSTX Launcher separada da interface (sem PySide6): pode ser testada e editada sem abrir o app.

Modulos:
  defaults   valores padrao e limites da configuracao
  storage    gravacao atomica, backup, recuperacao de JSON corrompido, validacao e migracao
  community  botao do Discord (config/community.json)
  search     pesquisa sem acento/maiuscula com filtros
  sessions   historico de sessoes de jogo
  recommend  recomendacoes locais explicaveis
  integrity  verificacao de integridade e reparo seguro
  security   validacao de URLs, caminhos e comandos de inicializacao
  providers  IGDB, RAWG e YouTube (metadados, capas, trailers)
  downloads  fila de downloads de capas/imagens (nao baixa jogos)
  hotkeys    atalhos globais do Windows
  gamemode   Game Mode e integracao opcional com o Wallpaper Engine
"""
VERSION = "7.1"
