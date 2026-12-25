# Notas de trabalho - Controle de Midias

Arquivo vivo. Quem retomar (inclusive um Claude sem memoria) comeca por aqui. Atualizar a cada etapa: o que foi feito,
o que deu certo, o que deu errado, o que falta. Ultima atualizacao: 25/12/2026 (v8.1: revisao do codigo inteiro, defeitos e desempenho).

## Como retomar em 2 minutos
1. Ler `CLAUDE.md` (regras), `APPLE.md` (visual), este arquivo e o `README.md`. Estado do codigo: `git log --oneline | head`.
2. O dono (Igor, PT-BR) cola UM bloco de terminal na VM dele; nada de passos manuais. Respostas curtas, em portugues.
3. Antes de mexer: rodar `python3 tests/test_app.py` e `python3 tests/test_ui.py` (ver "Ambiente").
4. Fluxo de publicar uma versao: secao "Publicar uma versao nova".

## Roadmap combinado (tabela de 3 niveis, 17/12/2026)
| Nivel | Item | Estado |
|---|---|---|
| 1 Urgente | Galeria: imagens grandes com infos embaixo, alternando com a lista | FEITO e entregue (v5) |
| 1 | Tamanho da galeria P / M / G, escolha lembrada | FEITO e entregue (v5) |
| 1 | Ordenar por data inicial, data final e conclusao (cada uma crescente e decrescente) | FEITO no codigo (v6): "conclusao" = data final; sem data vai para o fim |
| 1 | Dois temas novos: branco e preto total (o atual e cinza) | FEITO no codigo (v6): select no topo, escolha lembrada |
| 1 | Tela larga (16:9 no computador) usar o espaco lateral | FEITO no codigo (v6) |
| 2 Importante | Filtro por nota e por ano | FEITO no codigo (v7): selects "Qualquer nota" (com/sem/so 10/9+/8+/7+/6+/5-) e "Qualquer ano" (anos que existem, com contagem, e Sem ano) |
| 2 | Resumo: media de nota por tipo e novo x repetido | FEITO no codigo (v7): tabela "Experiencia e nota (terminados)" no Resumo, respeita o periodo |
| 2 | Importar CSV (trazer o que ja existe no Anytype/planilha) | a fazer |
| 2 | Desfazer exclusao (lixeira) | FEITO (v8): aviso com Desfazer, lixeira de 30 dias em Ajustes |
| 2 | Botao de backup na pagina (o zip ja existe no servidor) | ja existe: links "Baixar tudo (CSV)" e "Backup completo (.zip)" no rodape do Registro; avisar o Igor |
| 3 Menos importante | Generos/etiquetas; varias passagens por item; meta anual; app no celular (icone); edicao em lote; texto cortado "Todas as plataformas" (corrigido na v7: "Toda plataforma") | app no celular FEITO (v8); a fazer o resto |

Resolvido (17/12): "filtro de conclusao" = STATUS (terminado/abandonado), o filtro de status que ja existe; na ordenacao, "conclusao" = data final.
Resolvido (17/12): a "segunda coisa" do pedido de 14/12 foi descartada pelo Igor (ignorar).

## Feito (log)
- 25/12 (manha): v8.1 = revisao geral pedida pelo Igor. Cada suspeita foi reproduzida antes de mexer.
  Defeitos corrigidos: sem rede, a tela mostrava como salvo/apagado o que nao foi; foto escolhida logo antes de Salvar nao ia junto; foto de um formulario descartado caia no proximo; app nao abria com o Tailscale desligado (pedido pendurado: agora 2,5 s e usa a copia, aviso em ~12 s); lixeira dizia 31 dias (UTC x hora local); toque duplo podia andar dois passos; "Mes" ficava velho com o app aberto; erro de disco cortava a conexao; caractere quebrado e numero gigante davam erro 500.
  Desempenho: gzip, ETag/304, conexao reaproveitada (HTTP/1.1), lista em lotes de 90, busca pre-calculada. Medido com 2.000 registros em celular simulado: abrir 3,9 -> 0,5 s, busca ~190 -> ~12 ms por letra, lista 907 -> 84 KB.
- 25/12: v8 = visual refeito inteiro pelo `APPLE.md` (pedido do Igor; ele escolheu: neutro com a cor vindo das capas; temas Branco, Preto e Automatico, sem o Cinza; icones de linha no lugar dos emojis; junto a lixeira com Desfazer e o app no celular; importar CSV ficou para depois).
  Celular: barra de vidro embaixo (Midias, Resumo, Ajustes) e botao +. Computador: coluna do lado com os tipos. Tocar num item abre a ficha pintada com a cor da capa; Editar abre o formulario. Folhas puxam com o dedo. Calendario com as capas, muda de mes arrastando.
  Servidor: tabela `lixeira` + pasta `lixeira/` (fotos), `GET/DELETE /api/lixeira`, `POST /api/lixeira/ID/restaurar`, `DELETE /api/lixeira/ID`, `DELETE /api/midias/ID?definitivo=1` (o instalador usa), manifesto, `sw.js` e icones. user_version 4. Voltar para a v7 funciona (ela ignora a tabela nova).
- 06/12 a 09/12: v1..v3 (tipos, regua de tamanho, foto, dados em /opt/midias-dados, plataformas, ano).
- 14-15/12: v4 = nota 1-10 + marcacao "ja consumi antes" (revisto) + "Notas" virou "Observacoes". Testes: servidor, pagina, bloco (114 cenarios), mutacao.
- 18/12 (manha): v7 no codigo: filtro por nota (#fn) e por ano (#fa) junto dos outros filtros; Resumo ganhou a tabela #t3 (Novos / De novo / Nota media por tipo e total, so terminados no periodo); filtros em tela larga ficam do tamanho do texto (podem ir para 2 linhas), rotulos de ordenar encurtados ("Data final: mais recente primeiro"); teste novo mede se algum rotulo de filtro fica cortado. So a pagina mudou (servidor e instalador iguais).
- 17/12 (noite): v6 no codigo: ordenar por data inicial/final (4 opcoes no select de ordem; sem data vai para o fim), temas Cinza/Branco/Preto (select no topo, localStorage midias.tema, aplicado no <head> para nao piscar; testes conferem contraste >= 4,5 nos 3 temas), tela larga (>= 900 px: pagina ate 2400 px, lista em colunas, filtros numa linha, resumo em 2 colunas).
- 17/12 (noite): v5 entregue (galeria) e rodou na VM. Detalhes: v5 no codigo: minificacao removida (index.html = fonte legivel), galeria Lista/Galeria com tamanhos P/M/G lembrados em localStorage (midias.vista, midias.gtam). Testes de pagina e servidor passam.
- 17/12: v4 entregue; limite de 25 KB do bloco tirado: codigo no GitHub, bloco pequeno (1,2 KB) baixa `pacote/midias.tar.xz` de um commit fixo e confere o sha256.
  Igor colou na VM: "ATUALIZADO - Midias na versao ac7a5970", 5 registros antes e depois. FUNCIONOU.

## Em andamento agora
- v8.1 (inclui a v8): testes do servidor, da pagina e do bloco OK. O Igor ainda nao contou se colou a v8. NAO testado: docker de verdade e o celular dele (Moto G56, Hermit).
- App no celular precisa do https (bloco https/https-servicos-bloco.txt do Projeto, porta do servico com um 2 na frente); sem ele so cria atalho.
- Proximo: importar CSV (com previa e confirmacao), depois o nivel 3 (generos/etiquetas, varias passagens, meta anual, edicao em lote).
- Fonte da verdade = este repositorio. As copias do codigo no Projeto SERVIDOR (pasta midias/) sao antigas; la so as NOTAS e o bloco ficam em dia.

## O que deu certo / errado (licoes)
- Errado, corrigido (v8): aviso com botao por cima de um `<dialog>` modal nao aceita toque (tudo fora do dialogo fica inerte): o `#avisos` muda para dentro da folha de cima (`casaAviso`).
- Errado, corrigido (v8): `transition:transform` do toque brigava com a mola e a capa pulava ao mudar de tamanho: classe `voando` desliga a transicao.
- Errado, corrigido (v8): `.sel` era a caixa do select E o dia escolhido do calendario. Nome de estilo curto se repete: conferir com grep.
- Cuidado (testes): `inner_text` volta vazio em item com `content-visibility` ainda nao desenhado; usar `text_content`. `Input.synthesizeScrollGesture` nao rola nada aqui; simular com `dispatchTouchEvent`.
- Certo: testar o bloco em terminal simulado (pty) com docker/curl falsos; mutacao (estragar um ponto por vez) acha buracos reais nos testes.
- Errado, corrigido: `it.revisto&&el(...)` desenhava um "0" em todo item (el() so ignora null/false) -> usar `>0&&`.
- Errado, corrigido: na mutacao do bloco, os cenarios `pacote-*` usavam o involucro original; agora derivam do bloco em teste (BASE).
- Errado, corrigido (18/12): editei index.html direto em vez de index.src.html; make_block recusou o bloco ("desatualizado"). Hoje a fonte e a pasta `pagina/`.
- Errado, corrigido: texto do filtro "Todas as experiencias" cortava no celular de 390 px -> "Nova ou repetida".
- Cuidado: `project_write` de um doc que ja existe e recusado na 1a vez ("texto nao visto"); repetir a MESMA escrita funciona.

## Ambiente de trabalho (pode sumir se a maquina de trabalho for reiniciada)
- Python 3 (so biblioteca padrao no app). Testes de pagina: Playwright + Chrome em /usr/bin/google-chrome; ffmpeg gera imagens de teste.
- Pouca CPU (2 nucleos): nao rodar baterias pesadas ao mesmo tempo (portas colidem). MUT_PAR=2.
- Nao ha docker de verdade nem xz na VM de testes: o bloco e testado com docker/curl falsos (tests/test_bloco.py).
- Playwright ja vem instalado na maquina de trabalho; capturas de tela: `python3 tests/test_ui.py /pasta`.
- Para reinstalar Playwright se faltar: `pip install playwright` e usar o Chrome do sistema (`executable_path`).

## Publicar uma versao nova
1. Mexer (pagina = pasta `pagina/`, depois `python3 build_html.py`), rodar `tests/test_app.py`, `tests/test_ui.py`.
2. `python3 make_block.py pacote` (gera `pacote/midias.tar.xz`); `git add -A && git commit && git push`.
3. `python3 make_block.py bloco <sha do commit>` gera `midias-bloco.txt` (aponta para esse commit; confere o hash).
4. `python3 tests/test_bloco.py midias-bloco.txt` (~3 min). Mexeu no instalar.sh ou no involucro? Rodar tambem `tests/mutar_bloco.py` (~15 min, MUT_PAR=2).
5. Enviar `midias-bloco.txt` ao Igor com: o que faz, como usar (abrir, copiar tudo, colar, Enter; Ctrl+Shift+R; no celular aba anonima), o que NAO faz, e "me conta o que apareceu no fim".
6. Salvar copia no Projeto SERVIDOR (pasta midias/) e atualizar ESTE arquivo.

## Regras do bloco (Igor)
ASCII; nunca `!`; sem TAB/CR; linhas <= 200 colunas; `< /dev/null` em docker/curl; mensagem de falha termina com "Deixei tudo como estava."; servicos so no IP Tailscale 100.80.17.50; nao mexer nos cartoes do Homer.
