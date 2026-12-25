# Controle de Midias - regras (leia antes de mexer)

1. **Tudo que for visual segue o `APPLE.md`** (vidro so no que flutua, molas interrompiveis, resposta no toque, letra do sistema, reduzir movimento/transparencia/contraste). Releia antes de mudar tela, botao, animacao ou tema.
2. **Sem cor propria.** O app e branco ou preto; a cor vem da capa (`corDaCapa`, em OKLab) e so status e nota tem cor. Contraste minimo 4,5, conferido por teste.
3. Icones de linha proprios (`ICO`, em `pagina/js/2-base.js`), nunca emoji nem marca de terceiros.
4. **Apagar tem desfazer.** Item apagado vai para a lixeira por 30 dias. Pergunta antes so quando nao tem volta (esvaziar a lixeira, descartar edicao).
5. A pagina se edita na pasta `pagina/` (html, css, js em ordem de numero); `python3 build_html.py` junta tudo em `index.html`. Nunca editar o `index.html` direto.
6. O pacote tem 4 arquivos (Dockerfile, app.py, instalar.sh, index.html). Icones do app ficam dentro do `app.py`, gerados por `icones/gerar.py`.
7. Coluna nova em `midias` precisa entrar tambem na tabela `lixeira` (funcao `migra`).
8. O repositorio e **publico**: nada de senha, endereco da rede, banco ou foto pessoal.
9. Responder ao Igor em portugues. Na VM: UM bloco colavel, testado, com desfazer (skill `bloco-colavel-vm`). Servico so pelo Tailscale (100.80.17.50).
10. Antes de publicar: `tests/test_app.py`, `tests/test_ui.py`, `tests/test_bloco.py`. Atualizar `NOTAS-DE-TRABALHO.md` a cada etapa.
