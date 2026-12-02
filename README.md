# GSTX Launcher

Launcher de jogos para Windows, feito em **Python + PySide6**, com visual neon roxo (menu lateral, busca no topo, destaque grande e "Continuar jogando").

> by: gustaa

## Recursos

- Biblioteca única juntando jogos de **Steam, Epic Games, Amazon Games, itch.io e Microsoft Store**
- Capa, descrição e trailer dos jogos via **IGDB** (e outros provedores configuráveis)
- Tela inicial com relógio e bateria, e protetor de tela com trailers
- Estatísticas de tempo de jogo, com resumo semanal
- Selo de jogos duplicados ("também em…")
- Atalho para as pastas de saves e configurações de cada jogo
- Aviso de jogos Steam atualizados
- Game Mode, Big Picture e atalhos globais
- Integração configurável com Discord
- Ícones desenhados em traço, sem emojis

## Requisitos

- Windows 10 ou 11
- Python 3.10 ou mais novo
- Dependências em `requirements.txt` (PySide6 e outras)

## Como instalar sem usar comandos

1. Baixe ou clone este repositório.
2. Dê dois cliques em `CRIAR_APP.bat`.
3. Ele gera o `.exe` na sua máquina, instala em `%LOCALAPPDATA%\Programs\GSTX Launcher` e cria os atalhos.

## Como rodar pelo código

```bash
pip install -r requirements.txt
python game_launcher.py
```

## Chaves de API

Provedores como IGDB, RAWG e YouTube precisam de chave própria. **Cada pessoa usa a sua**, configurada dentro do app. Nenhuma chave vem neste repositório.

## Onde ficam seus dados

Biblioteca, estatísticas e configurações ficam em `%USERPROFILE%\.gamelauncher`, fora da pasta do app. Atualizar ou reinstalar o launcher não apaga esses dados.

## Licença

[MIT](LICENSE)
