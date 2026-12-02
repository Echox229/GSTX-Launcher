# Testes executados

**Ambiente:** Linux (desenvolvimento), Python 3.12, sem PySide6 real e sem Windows.

| Suíte | Comando | Resultado |
|---|---|---|
| Lógica (`launcher_core`) | `python -m unittest discover -s tests -v` | **43 testes, todos passaram** (inclui as funções do `build_app.py`) |
| Integração com PySide6 falso | `python tests/integration_stub.py` (na pasta do app) | passou: configuração corrompida, provedores IGDB/RAWG/YouTube (mock), Discord, sessões, bloqueios de segurança, atalhos, recomendações, relatórios |
| Análise estática | compilação + checagem de nomes indefinidos | sem erros |

O que os testes cobrem de verdade: gravação atômica e recuperação de JSON corrompido; validação e migração de configuração; validação do convite do Discord e releitura sem reiniciar;
pesquisa com acentos e filtros (inclui 20.000 jogos em < 2 s); sessões (inclusive fechamento inesperado); recomendações explicadas; verificador de integridade e reparo seguro; bloqueio de
protocolos/caminhos perigosos; provedores com erros de credencial/limite/rede; fila de downloads (progresso, repetição, cancelamento, arquivos incompletos); atalhos e conflitos; Game Mode (restauração).

**Não coberto (precisa abrir o app no Windows):** aparência/posição de qualquer widget, animações, trailers reais, controle Xbox/PlayStation, atalhos globais reais, Wallpaper Engine, formatos reais das lojas (Amazon/itch/Microsoft Store).
Nenhuma medição de FPS, consumo de CPU/memória do app em uso real foi feita aqui; use Configurações > Desempenho para ver os valores medidos na sua máquina.
