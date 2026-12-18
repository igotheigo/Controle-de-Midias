"""Mutacao do instalador (instalar.sh) e do involucro do bloco: estraga UM ponto por vez, monta o bloco com o ponto
estragado e roda a bateria de colagem. Todas tem de ser pegas, pelo motivo certo (a mutacao continua sendo bash valido).
Cada mutacao roda num /opt privado (unshare) e com portas deslocadas, varias em paralelo.
Primeiro roda so os cenarios que deviam pegar (rapido); se sobreviver, roda a bateria inteira.

Uso: python3 mutar_bloco.py [numeros...]     MUT_PAR=4 controla o paralelismo.
     python3 mutar_bloco.py --check          so confere que cada trecho aparece exatamente uma vez e que o bash e valido."""
import hashlib
import concurrent.futures
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.path.join(AQUI, ".."))
_a = sys.argv
sys.argv = ["x", os.devnull]
_spec = importlib.util.spec_from_file_location("mb", os.path.join(RAIZ, "make_block.py"))
mb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mb)
sys.argv = _a
MODELO = mb.MODELO
FONTES = mb.fontes()
INSTALAR = FONTES["instalar.sh"].decode()

LISTA = "docker curl base64 mktemp ip ss sed grep cp cmp cut date sha256sum wc mkdir rm mv"
UP_INSTALA = '  (cd "$DIR" && docker compose up -d < /dev/null) || falha "docker compose up falhou"\n  verifica\n  echo "PRONTO'
UP_ATUALIZA = '(cd "$DIR" && docker compose up -d < /dev/null) || falha "docker compose up falhou"\nverifica\nif [ -n "$ANTIGA_IMG" ]'

# (nome, alvo, trecho(s) original(is), trecho(s) novo(s), cenarios que devem pegar)
I = "i"   # mutacao no instalar.sh
B = "b"   # mutacao no involucro (MODELO)
M = [
    # ---- verificacoes iniciais
    ("sem checar o Tailscale", I, 'ip -4 addr show tailscale0 2>/dev/null | grep -q "inet $IP/" || falha "Tailscale $IP nao encontrado"\n', '', "sem-tailscale"),
    ("IP errado", I, "IP=100.80.17.50", "IP=100.80.17.51", "ok-colado-LF"),
    ("nao exige docker", I, LISTA, LISTA.replace("docker ", ""), "sem-docker"),
    ("nao exige curl", I, LISTA, LISTA.replace("curl ", ""), "sem-curl"),
    ("nao exige ip", I, LISTA, LISTA.replace(" ip ", " "), "sem-ip"),
    ("nao exige ss", I, LISTA, LISTA.replace(" ss ", " "), "sem-ss"),
    ("nao exige cmp", I, LISTA, LISTA.replace(" cmp ", " "), "sem-cmp"),
    ("nao exige cut", I, LISTA, LISTA.replace(" cut ", " "), "sem-cut"),
    ("nao exige mv", I, LISTA, LISTA.replace(" mv", ""), "sem-mv"),
    ("nao exige sha256sum", I, LISTA, LISTA.replace(" sha256sum", ""), "sem-sha256sum"),
    ("nao conta os 4 arquivos do pacote", I, 'if [ "$N" = "4" ] && ', 'if ', "pacote-arquivo-extra"),
    ("nao checa o Dockerfile do pacote", I, ' && [ -s "$SRC/Dockerfile" ]', '', "pacote-dockerfile-vazio"),
    ("nao checa app.py (vazio nem marca)", I, [' && [ -s "$SRC/app.py" ]', "grep -q 'FIM-DO-APP-MIDIAS' \"$SRC/app.py\" && "], ['', ''], "pacote-app-vazio,pacote-sem-marca-app"),
    ("sem marca no app.py", I, "grep -q 'FIM-DO-APP-MIDIAS' \"$SRC/app.py\" && ", "", "pacote-sem-marca-app"),
    ("sem marca no index.html", I, " && grep -q 'FIM-DO-HTML-MIDIAS' \"$SRC/index.html\"", "", "pacote-sem-marca-html"),
    ("versao ignora o index.html", I, 'cat "$SRC/Dockerfile" "$SRC/app.py" "$SRC/index.html" | sha256sum', 'cat "$SRC/Dockerfile" "$SRC/app.py" | sha256sum', "ok-colado-LF"),
    ("tag da imagem fixa", I, "IMG=midias:$V", "IMG=midias:1", "ok-colado-LF"),
    ("nao ve o container existente", I, "if docker ps -a --format '{{.Names}}' < /dev/null 2>/dev/null | grep -qx midias; then HAS_CT=1; fi", "HAS_CT=0", "ja-existe-container"),
    ("nao ve a pasta existente", I, 'if [ -e "$DIR" ]; then HAS_DIR=1; fi', "HAS_DIR=0", "ja-existe-pasta-estranha"),
    ("atualiza sem exigir o compose.yaml", I, 'elif [ -f "$DIR/compose.yaml" ] && [ -f "$DIR/.env" ]; then', 'elif [ -f "$DIR/.env" ]; then', "ja-existe-pasta-estranha"),
    ("atualiza sem exigir o .env", I, 'elif [ -f "$DIR/compose.yaml" ] && [ -f "$DIR/.env" ]; then', 'elif [ -f "$DIR/compose.yaml" ]; then', "ja-existe-compose-sem-env"),
    ("Nada a fazer sai com erro", I, 'nao reconheco. Nao mexi em nada."\n  exit 0', 'nao reconheco. Nao mexi em nada."\n  exit 1', "ja-existe-container"),
    # ---- portas
    ("so duas portas", I, "for P in 8780 8781 8782; do", "for P in 8780 8781; do", "portas-8780-8781-ocupadas"),
    ("porta ocupada nao e vista", I, 'if ss -ltnH 2>/dev/null | grep -q ":$P "; then :; else PORTA=$P; fi', "PORTA=$P", "porta-8780-ocupada"),
    ("sem erro se todas as portas ocupadas", I, '  if [ -z "$PORTA" ]; then falha "as portas 8780, 8781 e 8782 ja estao em uso"; fi\n', "", "todas-portas-ocupadas"),
    ("porta do compose fixa", I, 'sed "s/@PORTA@/$PORTA/"', 'sed "s/@PORTA@/8780/"', "porta-8780-ocupada"),
    # ---- desfazer da instalacao
    ("falha nao marca que instalou (FEZ)", I, "  FEZ=1\n", "  FEZ=0\n", "build-falha"),
    ("dados novos nao marcados como novos", I, '    NOVO_DADOS=1\n  fi\n  mkdir -p "$DADOS/fotos"', '    NOVO_DADOS=0\n  fi\n  mkdir -p "$DADOS/fotos"', "build-falha"),
    ("falha da instalacao apaga dados antigos", I, '    if [ "$NOVO_DADOS" = "1" ]; then rm -rf "$DADOS"; fi\n  fi\n  if [ "$MODO" = "atualizar" ]', '    rm -rf "$DADOS"\n  fi\n  if [ "$MODO" = "atualizar" ]', "reinstala-falha-mantem-dados"),
    ("falha da instalacao nao restaura o banco", I, '    volta_db\n    rm -rf "$DIR"', '    rm -rf "$DIR"', "reinstala-falha-restaura-banco"),
    ("falha da instalacao nao apaga a pasta", I, '    rm -rf "$DIR"\n    if [ "$NOVO_DADOS"', '    if [ "$NOVO_DADOS"', "build-falha"),
    ("falha da instalacao nao remove a imagem", I, '    docker image rm "$NOVA_IMG" < /dev/null >/dev/null 2>&1\n    volta_db', '    volta_db', "compose-up-falha"),
    ("falha da instalacao nao derruba o container", I, ['    if [ -f "$DIR/compose.yaml" ]; then\n      (cd "$DIR" && docker compose down < /dev/null >/dev/null 2>&1)\n    fi\n    docker rm -f midias < /dev/null >/dev/null 2>&1\n    docker image rm "$NOVA_IMG"'], ['    docker image rm "$NOVA_IMG"'], "health-nao-responde"),
    ("falha da instalacao so tenta compose down", I, '    docker rm -f midias < /dev/null >/dev/null 2>&1\n    docker image rm "$NOVA_IMG"', '    docker image rm "$NOVA_IMG"', "apagar-falha-e-down-ruim"),
    ("falha nao sai", I, '  desfaz\n  exit 1\n}', '  desfaz\n}', "build-falha"),
    ("falha nao avisa que desfez", I, '  echo "Deixei tudo como estava."\n}', '}', "build-falha"),
    # ---- gravar o codigo
    ("copia nao conferida", I, '  for f in Dockerfile app.py index.html; do\n    cmp -s "$SRC/$f" "$DIR/$f" || falha "a copia de $f nao confere"\n  done\n', '', "copia-corrompida"),
    ("falha do cp ignorada", I, ' || falha "nao consegui copiar os arquivos"', '', "cp-falha"),
    ("versao nao gravada", I, '  printf \'%s\\n\' "$V" > "$DIR/.versao" || falha "nao consegui gravar o .versao"\n', '', "ok-colado-LF"),
    ("compose sem conferir a porta", I, '  grep -q "$IP:$PORTA:8000" "$DIR/compose.yaml" || falha "compose.yaml gravado incompleto"\n', '', "compose-sem-porta,atualiza-compose-sem-porta"),
    (".env com outro nome de variavel", I, "printf 'MIDIAS_PORTA=%s\\n'", "printf 'PORTA=%s\\n'", "ok-colado-LF"),
    ("compose sem network_mode bridge", I, "    network_mode: bridge\n", "", "ok-colado-LF"),
    ("compose sem limite de memoria", I, "    mem_limit: 256m\n", "", "ok-colado-LF"),
    ("compose sem cap_drop", I, "    cap_drop:\n      - ALL\n", "", "ok-colado-LF"),
    ("compose sem no-new-privileges", I, "    security_opt:\n      - no-new-privileges:true\n", "", "ok-colado-LF"),
    ("compose publica em todas as interfaces", I, '      - "$IP:@PORTA@:8000"', '      - "@PORTA@:8000"', "ok-colado-LF"),
    ("compose sem restart", I, "    restart: unless-stopped\n", "", "ok-colado-LF"),
    ("compose com dados dentro da pasta do programa", I, "      - $DADOS:/data\n", "      - ./data:/data\n", "ok-colado-LF"),
    ("compose sem volume de dados", I, "    volumes:\n      - $DADOS:/data\n", "", "ok-colado-LF"),
    ("falha do build ignorada", I, 'docker build -t "$IMG" "$SRC" < /dev/null > "$TMP/build.log" 2>&1; then :; else', 'docker build -t "$IMG" "$SRC" < /dev/null > "$TMP/build.log" 2>&1 || true; then :; else', "build-falha"),
    ("docker build sem < /dev/null", I, 'docker build -t "$IMG" "$SRC" < /dev/null >', 'docker build -t "$IMG" "$SRC" >', "instala-sem-stdin-nulo"),
    ("imagem nova nao registrada (NOVA_IMG)", I, "  NOVA_IMG=$IMG\n", "", "compose-up-falha"),
    # ---- backup do banco
    ("backup sem conferir (cmp)", I, '    cmp -s "$DADOS/midias.db" "$B" || falha "o backup do banco nao confere"\n', '', "reinstala-backup-corrompido"),
    ("backup marcado antes de conferir", I, ['    BKP=$B\n', '    B="$DADOS/backups/$1-$TS.db"\n'], ['', '    B="$DADOS/backups/$1-$TS.db"\n    BKP=$B\n'], "reinstala-backup-corrompido,atualiza-backup-corrompido"),
    ("falha do cp do backup ignorada", I, ' || falha "nao consegui copiar o banco"', '', "reinstala-backup-falha"),
    ("sem backup ao instalar com dados antigos", I, "  backup_db antes-de-instalar\n", "", "reinstala-com-dados"),
    ("sem backup ao atualizar", I, "backup_db antes-de-atualizar\n", "", "atualiza-ok"),
    # ---- subir e esperar
    ("compose up sem < /dev/null (instalar)", I, UP_INSTALA, UP_INSTALA.replace(" < /dev/null)", ")"), "instala-sem-stdin-nulo"),
    ("compose up sem < /dev/null (atualizar)", I, UP_ATUALIZA, UP_ATUALIZA.replace(" < /dev/null)", ")"), "atualiza-sem-stdin-nulo"),
    ("falha do compose up ignorada (instalar)", I, UP_INSTALA, UP_INSTALA.replace(' || falha "docker compose up falhou"', ""), "compose-up-falha"),
    ("falha do compose up ignorada (atualizar)", I, UP_ATUALIZA, UP_ATUALIZA.replace(' || falha "docker compose up falhou"', ""), "atualiza-up-falha"),
    ("nao espera o servico subir", I, 'while [ "$i" -lt 30 ]; do', 'while [ "$i" -lt 1 ]; do', "ok-colado-LF"),
    ("health aceita qualquer resposta", I, 'if [ "$(cod "http://$IP:$PORTA/health")" = "200" ]; then OK=1; break; fi', 'if [ "$(cod "http://$IP:$PORTA/health")" != "000" ]; then OK=1; break; fi', "health-nao-responde"),
    ("nao checa se o container esta rodando", I, 'if [ "$ST" = "running" ]; then :; else', 'if [ -n "$ST" ]; then :; else', "app-nao-sobe"),
    ("nao checa o health", I, '  if [ "$OK" = "1" ]; then :; else\n    logs\n    falha "o servico nao respondeu', '  if [ -n "$OK" ]; then :; else\n    logs\n    falha "o servico nao respondeu', "health-nao-responde"),
    # ---- conferencia
    ("regua nao conferida", I, """if printf '%s' "$V1" | grep -q '"XXG"' && printf '%s' "$V1" | grep -q '"livro_kavita"'; then :; else""", "if true; then :; else", "regua-errada"),
    ("regua nao confere o XXG", I, """if printf '%s' "$V1" | grep -q '"XXG"' && printf""", "if printf", "regua-so-com-kavita"),
    ("regua so confere o XXG", I, """ && printf '%s' "$V1" | grep -q '"livro_kavita"'""", "", "regua-so-com-XXG"),
    ("cadastro de plataformas nao conferido", I, """/api/plataformas" < /dev/null 2>/dev/null | grep -q '"plataformas"'; then :; else""", """/api/plataformas" < /dev/null 2>/dev/null | grep -q '"'; then :; else""", "plataformas-fora"),
    ("pagina inicial nao conferida", I, """/" < /dev/null 2>/dev/null | grep -q 'FIM-DO-HTML-MIDIAS'; then :; else""", """/" < /dev/null 2>/dev/null | grep -q 'html'; then :; else""", "pagina-cortada"),
    ("quantidade de registros nao conferida", I, '    if [ "$N1" = "$N_ANTES" ]; then :; else falha "registros mudaram: $N_ANTES antes, $N1 depois"; fi\n', '    :\n', "atualiza-registros-mudam"),
    ("gravacao de teste nao conferida", I, 'if [ -z "$ID" ]; then', 'if [ -z "x" ]; then', "gravar-falha"),
    ("foto de teste nao conferida", I, 'if [ -z "$FN" ]; then', 'if [ -z "x" ]; then', "foto-falha"),
    ("foto nao e lida de volta", I, 'if [ "$CF" = "200" ]; then :; else falha', 'if true; then :; else falha', "foto-nao-le"),
    ("apagar nao conferido", I, 'if [ "$CD" = "200" ] && [ "$CG" = "404" ]; then :; else', 'if true; then :; else', "apagar-falha"),
    ("so confere o codigo do apagar", I, ' && [ "$CG" = "404" ]', '', "foto-fica-apos-apagar"),
    ("so confere a foto depois de apagar", I, 'if [ "$CD" = "200" ] && [ "$CG"', 'if true && [ "$CG"', "apagar-falha"),
    ("registro de teste nunca e apagado", I, 'CD=$(cod -X DELETE "http://$IP:$PORTA/api/midias/$ID")', 'CD=200', "ok-colado-LF"),
    ("sobra de registro nao conferida", I, 'if [ "$N2" = "$N1" ]; then :; else falha', 'if true; then :; else falha', "sobrou-registro"),
    # ---- mensagens finais
    ("PRONTO mudou", I, 'echo "PRONTO - Midias no ar', 'echo "OK - Midias no ar', "ok-colado-LF"),
    ("PRONTO com porta errada", I, 'echo "PRONTO - Midias no ar em http://$IP:$PORTA"', 'echo "PRONTO - Midias no ar em http://$IP:8780"', "porta-8780-ocupada"),
    ("sem dizer onde ficam os dados", I, 'echo "Dados em $DADOS (banco', 'echo "Dados em (banco', "ok-colado-LF"),
    ("aviso do desfazer nao diz que os dados ficam", I, 'echo "Para desfazer (so o programa; os dados ficam):"', 'echo "Para desfazer:"', "ok-colado-LF"),
    ("comando de desfazer sem tirar a imagem", I, '&& cd / && rm -rf /opt/midias && docker image rm $IMG"', '&& cd / && rm -rf /opt/midias"', "ok-colado-LF"),
    ("comando de desfazer apaga os dados", I, '&& cd / && rm -rf /opt/midias && docker image rm $IMG"', '&& cd / && rm -rf /opt/midias /opt/midias-dados && docker image rm $IMG"', "ok-colado-LF"),
    ("sem comando para apagar os dados", I, '  echo "Para apagar tambem os dados (sem volta): rm -rf $DADOS"\n', '', "ok-colado-LF"),
    ("aviso de dados antigos some", I, 'echo "Achei dados de uma instalacao anterior em $DADOS: vou usar sem apagar nada."', ':', "reinstala-com-dados"),
    # ---- atualizacao
    ("servico no ar nunca detectado", I, 'if [ "$C" = "200" ]; then NO_AR=1; fi', ':', "atualiza-ok"),
    ("mesma versao reinstala", I, 'if [ "$VATUAL" = "$V" ] && [ "$MIGRA" = "0" ]; then', 'if false; then', "mesma-versao"),
    ("migracao nao detectada", I, "grep -q '\\./data:/data' \"$DIR/compose.yaml\"", "grep -q 'xx:/data' \"$DIR/compose.yaml\"", "migra-ok"),
    ("imagem antiga nao identificada", I, "sed -n 's/^    image: //p'", "sed -n 's/^    imagem: //p'", "atualiza-ok"),
    ("dados antigos e novos juntos nao detectado", I, '  if [ -e "$DADOS" ]; then falha "$DADOS e $DIR/data existem os dois; nao sei qual vale"; fi\n', '', "migra-dados-novos-ja-existem"),
    ("registros de antes nao contados", I, 'if [ "$NO_AR" = "1" ]; then N_ANTES=$(contagem); fi', ':', "atualiza-ok"),
    ("antigo/ de antes nao limpo", I, 'rm -rf "$DIR/antigo"\nmkdir', 'mkdir', "atualiza-ok-com-antigo-de-antes"),
    ("antigo/ nao marcado (ANTIGO)", I, "ANTIGO=1\n", "ANTIGO=0\n", "atualiza-build-falha"),
    ("versao atual nao guardada", I, ' cp -p "$DIR/$f" "$DIR/antigo/$f" || falha "nao consegui guardar a versao atual"', ' :', "atualiza-ok"),
    ("falha ao guardar a versao atual ignorada", I, ' || falha "nao consegui guardar a versao atual"', '', "atualiza-guardar-antigo-falha"),
    ("falha ao parar ignorada", I, ' || falha "nao consegui parar o servico atual"', '', "atualiza-parar-falha"),
    ("parada nao registrada (PARADO)", I, "PARADO=1\n", "PARADO=0\n", "atualiza-backup-falha"),
    ("troca nao registrada (TROCOU)", I, "  TROCOU=1\n  cp ", "  TROCOU=0\n  cp ", "atualiza-grava-falha"),
    ("migracao: copia dos dados ignorada", I, ' || falha "nao consegui copiar os dados para $DADOS"', '', "migra-copia-dados-falha"),
    ("migracao: banco copiado nao conferido", I, '    cmp -s "$DIR/data/midias.db" "$DADOS/midias.db" || falha "a copia do banco para $DADOS nao confere"\n', '    :\n', "migra-banco-copiado-diferente"),
    ("migracao: fotos copiadas nao conferidas", I, 'if [ "$(ls "$DIR/data/fotos" | wc -l)" = "$(ls "$DADOS/fotos" | wc -l)" ]; then :; else falha', 'if true; then :; else falha', "migra-fotos-faltando"),
    ("migracao: pasta antiga nao renomeada", I, '  mv "$DIR/data" "$DIR/data-antigo-migrado" 2>/dev/null\n', '', "migra-ok"),
    ("imagem antiga nao removida apos atualizar", I, 'if [ -n "$ANTIGA_IMG" ]; then\n  if [ "$ANTIGA_IMG" = "$IMG" ]; then :; else docker image rm "$ANTIGA_IMG" < /dev/null >/dev/null 2>&1; fi\nfi\n', '', "atualiza-ok"),
    ("ATUALIZADO mudou", I, 'echo "ATUALIZADO - Midias na versao', 'echo "OK - Midias na versao', "atualiza-ok"),
    ("sem aviso da copia do banco", I, 'if [ -n "$BKP" ]; then echo "Copia do banco feita antes de atualizar: $BKP"; fi\n', '', "atualiza-ok"),
    # ---- desfazer da atualizacao
    ("falha da atualizacao so religa se trocou", I, 'if [ "$PARADO" = "1" ] || [ "$TROCOU" = "1" ]; then', 'if [ "$TROCOU" = "1" ]; then', "atualiza-backup-falha"),
    ("falha da atualizacao nao restaura arquivos", I, 'cp -p "$DIR/antigo/$f" "$DIR/$f"; else', ':; else', "atualiza-copia-corrompida"),
    ("falha da atualizacao deixa arquivos novos sem antigo", I, '; else rm -f "$DIR/$f"; fi\n        done', '; else :; fi\n        done', "migra-verificacao-falha"),
    ("falha da atualizacao nao restaura o banco", I, '      volta_db\n      if [ "$NOVO_DADOS"', '      if [ "$NOVO_DADOS"', "atualiza-banco-apagado-volta"),
    ("falha da migracao nao apaga os dados novos", I, '      if [ "$NOVO_DADOS" = "1" ]; then rm -rf "$DADOS"; fi\n      if [ "$NO_AR"', '      if [ "$NO_AR"', "migra-verificacao-falha"),
    ("falha da atualizacao nao religa o antigo", I, '        (cd "$DIR" && docker compose up -d < /dev/null >/dev/null 2>&1)\n        sobe_e_espera\n', '        :\n        OK=1\n', "atualiza-up-falha"),
    ("falha da atualizacao: religar sem aviso", I, '        if [ "$OK" = "1" ]; then :; else\n          echo "ATENCAO', '        if true; then :; else\n          echo "ATENCAO', "atualiza-falha-e-nao-religa"),
    ("falha da atualizacao: ATENCAO nao sai", I, '          exit 1\n        fi\n      fi\n    fi\n    if [ "$ANTIGO"', '        fi\n      fi\n    fi\n    if [ "$ANTIGO"', "atualiza-falha-e-nao-religa"),
    ("falha da atualizacao: ATENCAO sem a copia do banco", I, '          if [ -n "$BKP" ]; then echo "Copia do banco: $BKP"; fi\n', '', "atualiza-falha-e-nao-religa"),
    ("falha antes da troca deixa antigo/", I, '    if [ "$ANTIGO" = "1" ] && [ "$TROCOU" = "0" ]; then rm -rf "$DIR/antigo"; fi\n', '', "atualiza-build-falha"),
    ("falha da atualizacao nao remove a imagem nova", I, '      if [ "$NOVA_IMG" = "$ANTIGA_IMG" ]; then :; else docker image rm "$NOVA_IMG" < /dev/null >/dev/null 2>&1; fi\n', '      :\n', "atualiza-up-falha"),
    ("falha da atualizacao remove a imagem antiga", I, 'if [ "$NOVA_IMG" = "$ANTIGA_IMG" ]; then :; else docker image rm "$NOVA_IMG"', 'if false; then :; else docker image rm "$ANTIGA_IMG"', "atualiza-up-falha"),
    # ---- involucro
    ("involucro nao exige curl", B, "for c in curl mktemp tar xz grep sha256sum; do", "for c in mktemp tar xz grep sha256sum; do", "sem-curl"),
    ("involucro nao exige mktemp", B, "for c in curl mktemp tar xz grep sha256sum; do", "for c in curl tar xz grep sha256sum; do", "sem-mktemp"),
    ("involucro nao exige tar", B, "for c in curl mktemp tar xz grep sha256sum; do", "for c in curl mktemp xz grep sha256sum; do", "sem-tar"),
    ("involucro nao exige xz", B, "for c in curl mktemp tar xz grep sha256sum; do", "for c in curl mktemp tar grep sha256sum; do", "sem-xz"),
    ("involucro nao exige grep", B, "for c in curl mktemp tar xz grep sha256sum; do", "for c in curl mktemp tar xz sha256sum; do", "sem-grep"),
    ("involucro nao exige sha256sum", B, "for c in curl mktemp tar xz grep sha256sum; do", "for c in curl mktemp tar xz grep; do", "sem-sha256sum"),
    ("involucro sem trap do tmp", B, "trap 'rm -rf \"$TMP\"' EXIT\n", "", "ok-colado-LF"),
    ("involucro sem exportar o TMP", B, "export TMP\n", "", "ok-colado-LF"),
    ("involucro sem criar src", B, 'mkdir "$TMP/src"\n', "", "ok-colado-LF"),
    ("involucro nao checa o pacote", B, "if [ -s \"$TMP/src/instalar.sh\" ] && grep -q 'FIM-DO-INSTALADOR' \"$TMP/src/instalar.sh\"; then :; else", "if true; then :; else", "pacote-sem-instalador"),
    ("involucro nao checa a marca do instalador", B, " && grep -q 'FIM-DO-INSTALADOR' \"$TMP/src/instalar.sh\"", "", "pacote-sem-marca-instalador"),
    ("involucro: erro nao sai", B, '  echo "Deixei tudo como estava."\n  exit 1\n}', '  echo "Deixei tudo como estava."\n}', "sem-curl"),
    ("involucro: erro nao avisa", B, '  echo "ERRO: $1"\n  echo "Deixei tudo como estava."\n', '  echo "ERRO: $1"\n', "sem-curl"),
    ("involucro nao confere o hash", B, 'if sha256sum "$TMP/p.txz" | grep -q "^$HASH "; then :; else\n  fim "o pacote baixado nao confere com o esperado (hash diferente)"\nfi\n', '', "pacote-alterado,hash-do-bloco-errado"),
    ("involucro confere o hash so ate o penultimo digito", B, 'grep -q "^$HASH "', 'grep -q "^${HASH%?}"', "hash-do-bloco-ultimo-digito"),
    ("involucro confere o hash so desde o segundo digito", B, 'grep -q "^$HASH "', 'grep -q "${HASH#?} "', "hash-do-bloco-primeiro-digito"),
    ("involucro: hash aceito em qualquer lugar da linha", B, 'grep -q "^$HASH "', 'grep -q "$HASH"', "hash-do-bloco-errado"),
    ("involucro: curl sem -f (pagina de erro vira pacote)", B, "curl -fsSL", "curl -sSL", "download-404"),
    ("involucro: falha do curl ignorada", B, ' || fim "nao consegui baixar o pacote do GitHub"', "", "download-falha"),
    ("involucro: curl sem < /dev/null", B, '-o "$TMP/p.txz" "$URL" < /dev/null', '-o "$TMP/p.txz" "$URL"', "ok-colado-LF"),
    ("involucro: baixa para o lugar errado", B, '-o "$TMP/p.txz" "$URL"', '-o "$TMP/q.txz" "$URL"', "ok-colado-LF"),
    ("involucro: pacote nao e extraido", B, 'tar -xJf "$TMP/p.txz" -C "$TMP/src" > /dev/null 2>&1\n', "", "pacote-vazio"),
]


def monta(i):
    """Devolve (bloco, pacote em bytes, erro): o bloco aponta para o pacote, que o curl falso vai servir."""
    nome, alvo, old, new, _ = M[i]
    olds, news = (old, new) if isinstance(old, list) else ([old], [new])
    texto = INSTALAR if alvo == I else MODELO
    for o, n in zip(olds, news):
        if texto.count(o) != 1:
            return None, None, "o trecho aparece %d vezes: %r" % (texto.count(o), o[:60])
        texto = texto.replace(o, n)
    if alvo == I:
        sx = subprocess.run(["bash", "-n"], input=texto.encode(), capture_output=True)
        if sx.returncode != 0:
            return None, None, "SINTAXE do instalar.sh: " + sx.stderr.decode()[:100]
        arq = dict(FONTES)
        arq["instalar.sh"] = texto.encode()
        gz = mb.empacota({nm: arq[nm] for nm in mb.ARQUIVOS})
        bloco = mb.monta_bloco(gz)
    else:
        gz = mb.pacote()
        bloco = texto.replace("@@REPO@@", mb.REPO).replace("@@COMMIT@@", mb.COMMIT_TESTE).replace("@@CAMINHO@@", mb.CAMINHO_PACOTE) \
            .replace("@@HASH@@", hashlib.sha256(gz).hexdigest())
    sx = subprocess.run(["bash", "-n"], input=bloco.encode(), capture_output=True)
    if sx.returncode != 0:
        return None, None, "SINTAXE do bloco: " + sx.stderr.decode()[:100]
    return bloco, gz, None


def roda(i, off):
    bloco, gz, erro = monta(i)
    if erro:
        return i, "ERRO-DE-MUTACAO", erro
    pasta = tempfile.mkdtemp(prefix="mutbloco-")
    arq = os.path.join(pasta, "bloco.txt")
    open(arq, "w", newline="\n").write(bloco)
    pkg = os.path.join(pasta, "pacote.tar.xz")
    open(pkg, "wb").write(gz)
    try:
        for escopo in (M[i][4], None):
            env = dict(os.environ, FAKE_OFF=str(off), BLOCO_PARAR="1")
            if escopo:
                env["BLOCO_CENARIOS"] = escopo
            cmd = ["unshare", "-m", "sh", "-c", "mount -t tmpfs tmpfs /opt && exec python3 %s %s %s" % (os.path.join(AQUI, "test_bloco.py"), arq, pkg)]
            try:
                r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=900)
            except subprocess.TimeoutExpired:
                return i, "PEGA", "travou (tempo esgotado)"
            saida = r.stdout + r.stderr
            if r.returncode != 0:
                det = [l.strip() for l in saida.splitlines() if "FALHOU:" in l][:1]
                return i, "PEGA", (det[0] if det else saida[-150:].replace("\n", " "))[:130]
            if escopo and "\n0 cenarios em" in "\n" + saida:
                return i, "ERRO-DE-MUTACAO", "nenhum cenario com o nome %r" % escopo
        return i, "SOBREVIVEU", "nem os cenarios alvo (%s) nem a bateria inteira pegaram" % M[i][4]
    finally:
        shutil.rmtree(pasta, ignore_errors=True)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    so = set(args)
    idx = [i for i in range(len(M)) if not so or str(i) in so]
    if "--check" in sys.argv:
        ruins = 0
        for i in idx:
            _, _, erro = monta(i)
            if erro:
                ruins += 1
                print("%3d %s | %s" % (i, M[i][0], erro))
        print("%d mutacoes, %d com problema" % (len(idx), ruins))
        return 1 if ruins else 0
    vivos = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=int(os.environ.get("MUT_PAR", "4"))) as ex:
        fut = [ex.submit(roda, i, 20 * (k % 12)) for k, i in enumerate(idx)]
        for f in fut:
            i, estado, det = f.result()
            print("%3d %-10s %s | %s" % (i, estado, M[i][0], det), flush=True)
            vivos += estado != "PEGA"
    print("%d mutacoes, %d nao pegas" % (len(idx), vivos))
    return 1 if vivos else 0


if __name__ == "__main__":
    sys.exit(main())
