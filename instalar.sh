# Instala, atualiza ou migra o Midias. Rodado pelo bloco.
SRC=$1
IP=100.80.17.50
DIR=/opt/midias
DADOS=/opt/midias-dados
TS=$(date +%Y%m%d-%H%M%S)
MODO=""
FEZ=0
NOVO_DADOS=0
PARADO=0
TROCOU=0
ANTIGO=0
NOVA_IMG=""
BKP=""
N_ANTES=""
NO_AR=0
cod() {
  curl -s -o /dev/null -w '%{http_code}' --max-time 8 "$@" < /dev/null 2>/dev/null
}
logs() {
  docker logs --tail 15 midias < /dev/null 2>&1
}
contagem() {
  curl -s --max-time 20 "http://$IP:$PORTA/api/midias" < /dev/null 2>/dev/null | grep -o '{"id": ' | wc -l
}
sobe_e_espera() {
  OK=0
  i=0
  while [ "$i" -lt 30 ]; do
    if [ "$(cod "http://$IP:$PORTA/health")" = "200" ]; then OK=1; break; fi
    i=$((i+1))
    sleep 2
  done
}
volta_db() {
  if [ -n "$BKP" ] && [ -f "$BKP" ]; then cp -p "$BKP" "$DADOS/midias.db"; fi
}
desfaz() {
  if [ "$MODO" = "instalar" ] && [ "$FEZ" = "1" ]; then
    if [ -f "$DIR/compose.yaml" ]; then
      (cd "$DIR" && docker compose down < /dev/null >/dev/null 2>&1)
    fi
    docker rm -f midias < /dev/null >/dev/null 2>&1
    docker image rm "$NOVA_IMG" < /dev/null >/dev/null 2>&1
    volta_db
    rm -rf "$DIR"
    if [ "$NOVO_DADOS" = "1" ]; then rm -rf "$DADOS"; fi
  fi
  if [ "$MODO" = "atualizar" ]; then
    if [ "$PARADO" = "1" ] || [ "$TROCOU" = "1" ]; then
      (cd "$DIR" && docker compose down < /dev/null >/dev/null 2>&1)
      docker rm -f midias < /dev/null >/dev/null 2>&1
      if [ "$TROCOU" = "1" ]; then
        for f in Dockerfile app.py index.html compose.yaml .env .versao; do
          if [ -f "$DIR/antigo/$f" ]; then cp -p "$DIR/antigo/$f" "$DIR/$f"; else rm -f "$DIR/$f"; fi
        done
      fi
      volta_db
      if [ "$NOVO_DADOS" = "1" ]; then rm -rf "$DADOS"; fi
      if [ "$NO_AR" = "1" ]; then
        (cd "$DIR" && docker compose up -d < /dev/null >/dev/null 2>&1)
        sobe_e_espera
        if [ "$OK" = "1" ]; then :; else
          echo "ATENCAO: nao consegui religar a versao anterior. Seus dados estao em $ORIGEM"
          if [ -n "$BKP" ]; then echo "Copia do banco: $BKP"; fi
          exit 1
        fi
      fi
    fi
    if [ "$ANTIGO" = "1" ] && [ "$TROCOU" = "0" ]; then rm -rf "$DIR/antigo"; fi
    if [ -n "$NOVA_IMG" ]; then
      if [ "$NOVA_IMG" = "$ANTIGA_IMG" ]; then :; else docker image rm "$NOVA_IMG" < /dev/null >/dev/null 2>&1; fi
    fi
  fi
  echo "Deixei tudo como estava."
}
dica() {
  echo "Para desfazer (so o programa; os dados ficam):"
  echo "  cd /opt/midias && docker compose down && cd / && rm -rf /opt/midias && docker image rm $IMG"
  echo "Para apagar tambem os dados (sem volta): rm -rf $DADOS"
}
falha() {
  echo "ERRO: $1"
  desfaz
  exit 1
}
for c in docker curl base64 mktemp ip ss sed grep cp cmp cut date sha256sum wc mkdir rm mv; do
  command -v "$c" >/dev/null 2>&1 || falha "$c nao encontrado"
done
ip -4 addr show tailscale0 2>/dev/null | grep -q "inet $IP/" || falha "Tailscale $IP nao encontrado"
N=$(ls "$SRC" 2>/dev/null | wc -l)
if [ "$N" = "4" ] && [ -s "$SRC/Dockerfile" ] && [ -s "$SRC/app.py" ] && [ -s "$SRC/index.html" ] && [ -s "$SRC/instalar.sh" ]; then :; else
  falha "o pacote veio incompleto na colagem"
fi
if grep -q 'FIM-DO-APP-MIDIAS' "$SRC/app.py" && grep -q 'FIM-DO-HTML-MIDIAS' "$SRC/index.html"; then :; else
  falha "o pacote veio cortado na colagem"
fi
V=$(cat "$SRC/Dockerfile" "$SRC/app.py" "$SRC/index.html" | sha256sum | cut -c1-8)
IMG=midias:$V
HAS_DIR=0
if [ -e "$DIR" ]; then HAS_DIR=1; fi
HAS_CT=0
if docker ps -a --format '{{.Names}}' < /dev/null 2>/dev/null | grep -qx midias; then HAS_CT=1; fi
if [ "$HAS_DIR" = "0" ] && [ "$HAS_CT" = "0" ]; then
  MODO=instalar
elif [ -f "$DIR/compose.yaml" ] && [ -f "$DIR/.env" ]; then
  MODO=atualizar
else
  echo "Nada a fazer: ja existe uma pasta ou container Midias que nao reconheco. Nao mexi em nada."
  exit 0
fi
cat > "$TMP/compose.yaml" <<COMPOSE
name: midias
services:
  midias:
    image: $IMG
    container_name: midias
    restart: unless-stopped
    network_mode: bridge
    ports:
      - "$IP:@PORTA@:8000"
    volumes:
      - $DADOS:/data
    mem_limit: 256m
    cap_drop:
      - ALL
    security_opt:
      - no-new-privileges:true
COMPOSE
grava_codigo() {
  TROCOU=1
  cp "$SRC/Dockerfile" "$SRC/app.py" "$SRC/index.html" "$DIR/" || falha "nao consegui copiar os arquivos"
  for f in Dockerfile app.py index.html; do
    cmp -s "$SRC/$f" "$DIR/$f" || falha "a copia de $f nao confere"
  done
  printf '%s\n' "$V" > "$DIR/.versao" || falha "nao consegui gravar o .versao"
  sed "s/@PORTA@/$PORTA/" "$TMP/compose.yaml" > "$DIR/compose.yaml" || falha "nao consegui gravar compose.yaml"
  grep -q "$IP:$PORTA:8000" "$DIR/compose.yaml" || falha "compose.yaml gravado incompleto"
}
monta() {
  echo "Montando a imagem (1 minuto)..."
  NOVA_IMG=$IMG
  if docker build -t "$IMG" "$SRC" < /dev/null > "$TMP/build.log" 2>&1; then :; else
    tail -15 "$TMP/build.log"
    falha "o docker nao conseguiu montar a imagem"
  fi
}
backup_db() {
  if [ -f "$DADOS/midias.db" ]; then
    mkdir -p "$DADOS/backups" || falha "nao consegui criar $DADOS/backups"
    B="$DADOS/backups/$1-$TS.db"
    cp -p "$DADOS/midias.db" "$B" || falha "nao consegui copiar o banco"
    cmp -s "$DADOS/midias.db" "$B" || falha "o backup do banco nao confere"
    BKP=$B
  fi
}
verifica() {
  sobe_e_espera
  ST=$(docker inspect -f '{{.State.Status}}' midias < /dev/null 2>/dev/null)
  if [ "$ST" = "running" ]; then :; else
    logs
    falha "o container nao ficou rodando ($ST)"
  fi
  if [ "$OK" = "1" ]; then :; else
    logs
    falha "o servico nao respondeu em 1 minuto"
  fi
  V1=$(curl -s --max-time 8 "http://$IP:$PORTA/api/regua" < /dev/null 2>/dev/null)
  if printf '%s' "$V1" | grep -q '"XXG"' && printf '%s' "$V1" | grep -q '"livro_kavita"'; then :; else
    logs
    falha "a regua nao veio certa (resposta: $V1)"
  fi
  if curl -s --max-time 8 "http://$IP:$PORTA/api/plataformas" < /dev/null 2>/dev/null | grep -q '"plataformas"'; then :; else
    logs
    falha "o cadastro de plataformas nao respondeu"
  fi
  if curl -s --max-time 8 "http://$IP:$PORTA/" < /dev/null 2>/dev/null | grep -q 'FIM-DO-HTML-MIDIAS'; then :; else
    falha "a pagina inicial nao carregou inteira"
  fi
  N1=$(contagem)
  if [ -n "$N_ANTES" ]; then
    if [ "$N1" = "$N_ANTES" ]; then :; else falha "registros mudaram: $N_ANTES antes, $N1 depois"; fi
  fi
  J=$(curl -s --max-time 8 -X POST -H 'Content-Type: application/json' -d '{"tipo":"filme","titulo":"teste de instalacao","status":"fila"}' "http://$IP:$PORTA/api/midias" < /dev/null 2>/dev/null)
  ID=$(printf '%s' "$J" | sed -n 's/.*"id": \([0-9][0-9]*\),.*/\1/p')
  if [ -z "$ID" ]; then
    logs
    falha "nao gravou no banco (resposta: $J)"
  fi
  printf '%s' 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==' | base64 -d > "$TMP/t.png"
  FJ=$(curl -s --max-time 8 -X POST -H 'Content-Type: image/png' --data-binary @"$TMP/t.png" "http://$IP:$PORTA/api/midias/$ID/foto" < /dev/null 2>/dev/null)
  FN=$(printf '%s' "$FJ" | sed -n 's/.*"foto": "\([^"]*\)".*/\1/p')
  if [ -z "$FN" ]; then
    logs
    falha "nao guardou a foto de teste (resposta: $FJ)"
  fi
  CF=$(cod "http://$IP:$PORTA/foto/$FN")
  if [ "$CF" = "200" ]; then :; else falha "nao leu a foto de teste de volta (codigo $CF)"; fi
  CD=$(cod -X DELETE "http://$IP:$PORTA/api/midias/$ID?definitivo=1")
  CG=$(cod "http://$IP:$PORTA/foto/$FN")
  if [ "$CD" = "200" ] && [ "$CG" = "404" ]; then :; else falha "nao apagou o registro de teste (apagar=$CD, foto=$CG)"; fi
  N2=$(contagem)
  if [ "$N2" = "$N1" ]; then :; else falha "sobrou o registro de teste ($N1 antes, $N2 depois)"; fi
}
if [ "$MODO" = "instalar" ]; then
  PORTA=""
  for P in 8780 8781 8782; do
    if [ -z "$PORTA" ]; then
      if ss -ltnH 2>/dev/null | grep -q ":$P "; then :; else PORTA=$P; fi
    fi
  done
  if [ -z "$PORTA" ]; then falha "as portas 8780, 8781 e 8782 ja estao em uso"; fi
  FEZ=1
  mkdir -p "$DIR" || falha "nao consegui criar $DIR"
  if [ -e "$DADOS" ]; then
    echo "Achei dados de uma instalacao anterior em $DADOS: vou usar sem apagar nada."
  else
    NOVO_DADOS=1
  fi
  mkdir -p "$DADOS/fotos" "$DADOS/backups" || falha "nao consegui criar $DADOS"
  backup_db antes-de-instalar
  printf 'MIDIAS_PORTA=%s\n' "$PORTA" > "$DIR/.env" || falha "nao consegui gravar o .env"
  grava_codigo
  monta
  (cd "$DIR" && docker compose up -d < /dev/null) || falha "docker compose up falhou"
  verifica
  echo "PRONTO - Midias no ar em http://$IP:$PORTA"
  echo "Conferido: pagina, regua, gravar, ler e apagar (teste ja apagado)."
  echo "Dados em $DADOS (banco, fotos, backups): o desfazer e as atualizacoes nao apagam. Copia diaria do banco e botao de backup na pagina."
  echo "Para atualizar: cole o bloco novo. Nao criei cartao no Homer."
  dica
  exit 0
fi
PORTA=$(sed -n 's/^MIDIAS_PORTA=//p' "$DIR/.env" 2>/dev/null | head -1)
if [ -z "$PORTA" ]; then PORTA=8780; fi
C=$(cod "http://$IP:$PORTA/health")
if [ "$C" = "200" ]; then NO_AR=1; fi
VATUAL=$(cat "$DIR/.versao" 2>/dev/null)
MIGRA=0
if grep -q '\./data:/data' "$DIR/compose.yaml"; then MIGRA=1; fi
if [ "$VATUAL" = "$V" ] && [ "$MIGRA" = "0" ]; then
  echo "Nada a fazer: o Midias ja esta na versao mais nova ($V). Resposta em http://$IP:$PORTA = $C"
  exit 0
fi
ANTIGA_IMG=$(sed -n 's/^    image: //p' "$DIR/compose.yaml" | head -1)
ORIGEM=$DADOS
if [ "$MIGRA" = "1" ]; then
  ORIGEM="$DIR/data"
  if [ -e "$DADOS" ]; then falha "$DADOS e $DIR/data existem os dois; nao sei qual vale"; fi
fi
if [ "$NO_AR" = "1" ]; then N_ANTES=$(contagem); fi
rm -rf "$DIR/antigo"
mkdir "$DIR/antigo" || falha "nao consegui criar $DIR/antigo"
ANTIGO=1
for f in Dockerfile app.py index.html compose.yaml .env .versao; do
  if [ -f "$DIR/$f" ]; then cp -p "$DIR/$f" "$DIR/antigo/$f" || falha "nao consegui guardar a versao atual"; fi
done
monta
(cd "$DIR" && docker compose stop < /dev/null >/dev/null 2>&1) || falha "nao consegui parar o servico atual"
PARADO=1
if [ "$MIGRA" = "1" ]; then
  NOVO_DADOS=1
  mkdir "$DADOS" || falha "nao consegui criar $DADOS"
  cp -a "$DIR/data/." "$DADOS/" || falha "nao consegui copiar os dados para $DADOS"
  mkdir -p "$DADOS/fotos" "$DADOS/backups" || falha "nao consegui criar as pastas em $DADOS"
  if [ -f "$DIR/data/midias.db" ]; then
    cmp -s "$DIR/data/midias.db" "$DADOS/midias.db" || falha "a copia do banco para $DADOS nao confere"
  fi
  if [ -d "$DIR/data/fotos" ]; then
    if [ "$(ls "$DIR/data/fotos" | wc -l)" = "$(ls "$DADOS/fotos" | wc -l)" ]; then :; else falha "a copia das fotos para $DADOS nao confere"; fi
  fi
fi
backup_db antes-de-atualizar
grava_codigo
(cd "$DIR" && docker compose up -d < /dev/null) || falha "docker compose up falhou"
verifica
if [ -n "$ANTIGA_IMG" ]; then
  if [ "$ANTIGA_IMG" = "$IMG" ]; then :; else docker image rm "$ANTIGA_IMG" < /dev/null >/dev/null 2>&1; fi
fi
echo "ATUALIZADO - Midias na versao $V em http://$IP:$PORTA"
if [ -n "$N_ANTES" ]; then
  echo "Conferido: pagina, regua, gravar e apagar; $N_ANTES registros antes e depois."
else
  echo "Conferido: pagina, regua, gravar e apagar (servico parado antes: registros nao contados)."
fi
if [ -n "$BKP" ]; then echo "Copia do banco feita antes de atualizar: $BKP"; fi
if [ "$MIGRA" = "1" ]; then
  mv "$DIR/data" "$DIR/data-antigo-migrado" 2>/dev/null
  echo "Dados agora em $DADOS. A pasta antiga ficou em $DIR/data-antigo-migrado: apague depois de conferir."
fi
dica
exit 0
# FIM-DO-INSTALADOR
