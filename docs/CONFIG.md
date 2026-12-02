# Onde mudar cada coisa

## Discord (botão no menu lateral)
Arquivo: `config/community.json` (ao lado do app). Abra no VS Code ou Bloco de Notas.
```json
{ "discord": { "enabled": true, "label": "Discord", "url": "https://discord.gg/SEU_CONVITE", "openExternal": true, "allowAnyHost": false } }
```
- `enabled`: `false` esconde o botão. `label`: texto do botão (até 24 caracteres).
- `url`: só **https**; por padrão só hosts do Discord (`discord.gg`, `discord.com`, `discordapp.com`, `dsc.gg`). Para outro endereço use `"allowAnyHost": true`.
- A alteração vale **sem recompilar**: o launcher relê o arquivo quando você volta para a janela e ao clicar no botão.
- Convite vazio, com o texto de exemplo ou inválido: o botão aparece apagado e, ao clicar, mostra o motivo e o caminho do arquivo. Nada é aberto.
- Se a pasta do app não for gravável (ex.: Program Files), o arquivo é criado em `C:\Users\<você>\.gamelauncher\config\`.

## Configurações do app
Tela **Configurações** (F2 / ⚙): Geral, Pastas, Aparência e som, Stream, Lojas e metadados, Desempenho, Atalhos globais, Modos e recomendações, Manutenção.
Os valores padrão e os limites ficam em `launcher_core/defaults.py` (um único lugar). Cores/temas: `THEMES` no mesmo arquivo.

## Metadados, capas e trailers
- Ordem: Steam → SteamGridDB → **IGDB** → **RAWG** → **YouTube** (só preenche o que faltou; cada consulta é registrada em `meta.json` e não repete por 14 dias; falhas tentam de novo em 24 h).
- Chaves: SteamGridDB, IGDB (Client ID/Secret do Twitch), RAWG, YouTube Data API. Ficam só no seu `config.json`; **exportar configurações não inclui as chaves**.
- RAWG: confira os termos de uso do serviço (atribuição); a tela mostra a fonte. YouTube: cada busca gasta cota da sua chave.
- Trailers do YouTube precisam de `yt-dlp[default]` e de **Deno ou Node.js 22+** (veja o log: "Trailers do YouTube: ...").
- **Modo offline**: nenhuma API é consultada e nenhuma imagem é baixada.

## Game Mode
Reduz animações, pausa downloads de metadados e minimiza o launcher; tudo é restaurado ao sair. **Não** fecha programas, não mexe em antivírus, drivers
ou serviços e não promete FPS. Ações externas opcionais em `config/gamemode.json` (`{"name","path","args":[],"when":"enter"|"exit"}`; sem shell; só .exe/.bat/.cmd/.lnk que existam).
Wallpaper Engine (opcional): `.exe` + dois `project.json` em Configurações > Modos (não testado em máquina real).

## Atalhos globais
Desligados por padrão. Configurações > Atalhos globais. Exigem Ctrl/Alt/Shift/Win + tecla; combinações reservadas do Windows e conflitos são recusados com mensagem.

## Pesquisa
Ignora maiúsculas e acentos. Filtros: `#tag`, `genero:fps`, `loja:steam`, `col:nome`, `is:fav`, `is:novo` (nunca jogado), `is:jogado`. Ex.: `acao genero:rpg is:novo`.

## Dados e privacidade
Tudo é local. Recomendações usam favoritos, tempo de jogo e gêneros já salvos; "Limpar preferências" apaga os gêneros preferidos digitados. Histórico de sessões: Manutenção > Limpar.
