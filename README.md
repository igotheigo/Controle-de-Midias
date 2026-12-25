# Controle de Midias

Registro pessoal de midias (filmes, series por temporada, jogos, albuns, livros, audiolivros, podcasts) com datas,
status, tamanho (XP a XXG), nota de 1 a 10, marcacao "ja consumi antes", plataforma, ano e foto.

- Roda na VM em Docker, so no IP do Tailscale. Programa em /opt/midias, dados em /opt/midias-dados (fora deste repositorio).
- Python puro (servidor + SQLite) e uma pagina unica. Sem dependencias.

## Como instala

O Igor cola um bloco pequeno no terminal da VM. O bloco baixa `pacote/midias.tar.xz` deste repositorio, de um commit
fixo, confere o sha256 e roda o `instalar.sh` (instala, atualiza ou migra, com copia do banco e volta atras se falhar).

## Arquivos

- `app.py`, `pagina/` -> `index.html` (build_html.py), `Dockerfile`, `instalar.sh`: o programa.
- `APPLE.md`: o padrao visual. `CLAUDE.md`: as regras do projeto. `icones/gerar.py`: icones do app no celular.
- `make_block.py`: `pacote` gera `pacote/midias.tar.xz`; `bloco COMMIT` gera o bloco apontando para esse commit.
- `tests/`: servidor, pagina (Chrome sem tela), bloco colado em terminal simulado e testes de mutacao.

## Fluxo de uma versao nova

1. Mexer no codigo e rodar os testes.
2. `python3 build_html.py` (se mexeu na pagina) e `python3 make_block.py pacote`.
3. Commit e push (o pacote precisa estar no commit).
4. `python3 make_block.py bloco <sha-do-commit>` gera `midias-bloco.txt` para colar na VM.
