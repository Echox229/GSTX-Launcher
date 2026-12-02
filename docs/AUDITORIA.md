# Auditoria dos elementos interativos (v7)

**Como foi feita:** leitura do código de cada elemento, ligação de cada ação a uma função existente e testes automáticos da lógica por trás
(`docs/TESTES.md`). **A interface gráfica não foi executada nesta etapa** (sem Windows/PySide6 no ambiente de desenvolvimento): a coluna "Falta confirmar" lista o que só você
consegue verificar abrindo o app.

| Elemento | Ação | Estado | Falta confirmar |
|---|---|---|---|
| Menu lateral: Início / Biblioteca / Recentes / Favoritos / Atualizados / Ocultos | troca de página/aba (`nav_to`) | ligado; item selecionado acompanha a aba | visual |
| Menu lateral: lojas e coleções | filtra a biblioteca | ligado (gerado das abas existentes) | — |
| Menu lateral: Servidores / Estatísticas / Configurações | abrem as telas | ligado | — |
| **Menu lateral: Discord** | abre o convite de `config/community.json` | ligado, validação testada (14 casos) | clicar com um convite real |
| Barra superior: busca | filtra com `core_search` (sem acento, filtros) | ligado; resultado vazio mostra mensagem + "Limpar filtros" | visual |
| Barra superior: ordenar | `on_sort` | ligado (só na Biblioteca) | — |
| Barra superior: sino | abre aba Atualizados ou avisa que não há | ligado | — |
| Barra superior: ＋ | adicionar jogo manual | ligado; inicialização validada por `security` | — |
| Barra superior: relógio / G | relógio; G abre o menu principal | ligado | — |
| Início: destaque, cartões, "Ver tudo" | abrem detalhes / aba Recentes | ligado | — |
| Início: pontinhos | indicam a posição (não clicáveis) | **somente indicador** | decidir se devem ser clicáveis |
| Início: motivo da recomendação | selo roxo no destaque | ligado, testado | visual |
| Biblioteca: carrossel, "Continuar jogando" | detalhes / jogar | ligado | — |
| Detalhes: Jogar / Favoritar / Opções / Voltar | ações do jogo | ligado | — |
| Menu do jogo | jogar por outra loja, saves, favoritar, ocultar, coleções, atalho | ligado | — |
| Menu principal | busca, ordenar, início, protetor, adicionar, Discord, histórico, Game Mode, Big Picture, integridade, tela cheia, sair | ligado | — |
| Configurações (9 abas) | salvar/cancelar; validações antes de fechar | ligado | abrir cada aba |
| Verificação de integridade | relatório + reparo seguro | ligado, testado | visual |
| Seletores de arquivo (Configurações) | importar/exportar, Wallpaper Engine | ligado | **não funcionam por controle** (limitação do Windows) |
| Atalhos globais | `RegisterHotKey` | ligado | testar no Windows real |
| Big Picture / Game Mode | `set_big` / `GameMode` | ligado | testar no Windows real |

Nenhum botão de teste/placeholder foi deixado de propósito. O botão do Discord, quando sem convite válido, **não faz nada além de avisar**.
