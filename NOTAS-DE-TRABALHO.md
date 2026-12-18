# Notas de trabalho - Controle de Midias

Arquivo vivo. Quem retomar (inclusive um Claude sem memoria) comeca por aqui. Atualizar a cada etapa: o que foi feito,
o que deu certo, o que deu errado, o que falta. Ultima atualizacao: 17/12/2026 (noite, galeria pronta, falta entregar).

## Como retomar em 2 minutos
1. Ler este arquivo e o `README.md`. Estado do codigo: `git log --oneline | head`.
2. O dono (Igor, PT-BR) cola UM bloco de terminal na VM dele; nada de passos manuais. Respostas curtas, em portugues.
3. Antes de mexer: rodar `python3 tests/test_app.py` e `python3 tests/test_ui.py` (ver "Ambiente").
4. Fluxo de publicar uma versao: secao "Publicar uma versao nova".

## Roadmap combinado (tabela de 3 niveis, 17/12/2026)
| Nivel | Item | Estado |
|---|---|---|
| 1 Urgente | Galeria: imagens grandes com infos embaixo, alternando com a lista | FEITO no codigo (v5), falta entregar |
| 1 | Tamanho da galeria P / M / G, escolha lembrada | FEITO no codigo (v5), falta entregar |
| 1 | Ordenar por data inicial, data final e conclusao (cada uma crescente e decrescente) | a fazer (2a etapa) |
| 1 | Dois temas novos: branco e preto total (o atual e cinza) | a fazer (3a etapa) |
| 2 Importante | Filtro por nota e por ano | a fazer |
| 2 | Resumo: media de nota por tipo e novo x repetido | a fazer |
| 2 | Importar CSV (trazer o que ja existe no Anytype/planilha) | a fazer |
| 2 | Desfazer exclusao (lixeira) | a fazer |
| 2 | Botao de backup na pagina (o zip ja existe no servidor) | a fazer |
| 3 Menos importante | Generos/etiquetas; varias passagens por item; meta anual; app no celular (icone); edicao em lote; texto cortado "Todas as plataformas" | a fazer |

Resolvido (17/12): "filtro de conclusao" = STATUS (terminado/abandonado), o filtro de status que ja existe; na ordenacao, "conclusao" = data final.
Resolvido (17/12): a "segunda coisa" do pedido de 14/12 foi descartada pelo Igor (ignorar).

## Feito (log)
- 06/12 a 09/12: v1..v3 (tipos, regua de tamanho, foto, dados em /opt/midias-dados, plataformas, ano).
- 14-15/12: v4 = nota 1-10 + marcacao "ja consumi antes" (revisto) + "Notas" virou "Observacoes". Testes: servidor, pagina, bloco (114 cenarios), mutacao.
- 17/12 (noite): v5 no codigo: minificacao removida (index.html = fonte legivel), galeria Lista/Galeria com tamanhos P/M/G lembrados em localStorage (midias.vista, midias.gtam). Testes de pagina e servidor passam.
- 17/12: v4 entregue; limite de 25 KB do bloco tirado: codigo no GitHub, bloco pequeno (1,2 KB) baixa `pacote/midias.tar.xz` de um commit fixo e confere o sha256.
  Igor colou na VM: "ATUALIZADO - Midias na versao ac7a5970", 5 registros antes e depois. FUNCIONOU.

## Em andamento agora
- Galeria (etapa 1): codigo e testes de pagina prontos. Falta: (e) pacote + commit + push, bloco novo; (f) testar o bloco; (g) entregar ao Igor.
  - [x] (a) notas  - [x] (b) sem minificar  - [x] (c) galeria  - [x] (d) testes  - [ ] (e) pacote/bloco  - [ ] (f) bloco testado  - [ ] (g) entregue
- Proximo: etapa 2 (ordenar por data inicial/final/conclusao, cada uma crescente e decrescente), depois etapa 3 (temas branco e preto total).

## O que deu certo / errado (licoes)
- Certo: testar o bloco em terminal simulado (pty) com docker/curl falsos; mutacao (estragar um ponto por vez) acha buracos reais nos testes.
- Errado, corrigido: `it.revisto&&el(...)` desenhava um "0" em todo item (el() so ignora null/false) -> usar `>0&&`.
- Errado, corrigido: na mutacao do bloco, os cenarios `pacote-*` usavam o involucro original; agora derivam do bloco em teste (BASE).
- Errado, corrigido: texto do filtro "Todas as experiencias" cortava no celular de 390 px -> "Nova ou repetida".
- Cuidado: `project_write` de um doc que ja existe e recusado na 1a vez ("texto nao visto"); repetir a MESMA escrita funciona.

## Ambiente de trabalho (pode sumir se a maquina de trabalho for reiniciada)
- Python 3 (so biblioteca padrao no app). Testes de pagina: Playwright + Chrome em /usr/bin/google-chrome; ffmpeg gera imagens de teste.
- Pouca CPU (2 nucleos): nao rodar baterias pesadas ao mesmo tempo (portas colidem). MUT_PAR=2.
- Nao ha docker de verdade nem xz na VM de testes: o bloco e testado com docker/curl falsos (tests/test_bloco.py).
- Playwright ja vem instalado na maquina de trabalho; capturas de tela: `python3 tests/test_ui.py /pasta`.
- Para reinstalar Playwright se faltar: `pip install playwright` e usar o Chrome do sistema (`executable_path`).

## Publicar uma versao nova
1. Mexer, rodar `tests/test_app.py`, `tests/test_ui.py`.
2. `python3 make_block.py pacote` (gera `pacote/midias.tar.xz`); `git add -A && git commit && git push`.
3. `python3 make_block.py bloco <sha do commit>` gera `midias-bloco.txt` (aponta para esse commit; confere o hash).
4. `python3 tests/test_bloco.py midias-bloco.txt` (~3 min). Mexeu no instalar.sh ou no involucro? Rodar tambem `tests/mutar_bloco.py` (~15 min, MUT_PAR=2).
5. Enviar `midias-bloco.txt` ao Igor com: o que faz, como usar (abrir, copiar tudo, colar, Enter; Ctrl+Shift+R; no celular aba anonima), o que NAO faz, e "me conta o que apareceu no fim".
6. Salvar copia no Projeto SERVIDOR (pasta midias/) e atualizar ESTE arquivo.

## Regras do bloco (Igor)
ASCII; nunca `!`; sem TAB/CR; linhas <= 200 colunas; `< /dev/null` em docker/curl; mensagem de falha termina com "Deixei tudo como estava."; servicos so no IP Tailscale 100.80.17.50; nao mexer nos cartoes do Homer.
