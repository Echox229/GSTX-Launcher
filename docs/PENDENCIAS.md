# Pendências e limites conhecidos (v7)

**Feito nesta fase:** núcleo separado e testado; config segura; Discord configurável; busca; sessões; recomendações; integridade; provedores (IGDB/RAWG/YouTube); fila de downloads; Game Mode; Big Picture; atalhos globais; animações (reduzida/desligada e respeito ao Windows); abas novas nas Configurações.

**Empacotamento (v7.1):** o `.exe` **não foi compilado aqui** (ambiente Linux, sem Windows). `CRIAR_APP.bat` o gera na sua máquina; as funções do `build_app.py` (argumentos do PyInstaller, instalação preservando config/logs, atalhos) têm testes, mas a execução completa do script no Windows ainda não foi confirmada.

**Não feito / parcial (fica para a próxima fase):**
1. **Divisão completa do `game_launcher.py`** em módulos de interface (`ui/`, `scanners/`). Só a lógica nova foi separada; mover a interface existente sem poder executá-la tem risco alto de quebrar algo que já funciona.
2. **Painel visual de downloads** com barra de progresso por item (os dados reais já existem em `DM.snapshot()`; hoje aparecem só como contagem em Desempenho).
3. **Microinterações**: transição de página e fades respeitam o nível de animação; elevação/zoom ao passar o mouse, skeletons de carregamento e animações de cartão ainda não.
4. **Big Picture** é simplificado (reusa a interface atual sem a barra lateral, em tela cheia).
5. **Wallpaper Engine** e **atalhos globais**: implementados com a API documentada, mas não testados em máquina real.
6. **Scanners** Amazon/itch/Microsoft Store dependem de formatos internos não confirmados (veja o log).
7. **Medições de desempenho** reais (CPU/GPU/FPS/memória) dependem da sua máquina.
8. Seletores de arquivo/pasta não são controláveis por controle.
