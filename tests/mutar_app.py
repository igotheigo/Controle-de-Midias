"""Mutacao do servidor: estraga UM ponto do app.py por vez e roda test_app.py; todas tem de ser pegas.
Roda varias em paralelo (cada uma com sua porta). Saida 0 = todas pegas."""
import concurrent.futures
import os
import shutil
import subprocess
import sys
import tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.path.join(AQUI, ".."))
SRC = open(os.path.join(RAIZ, "app.py"), encoding="utf-8").read()

M = [
    ("limite de cima passa a ser exclusivo", "        if v <= lim:", "        if v < lim:"),
    ("limite do filme 60 -> 61", '"filme": (60, 90,', '"filme": (61, 90,'),
    ("limite da serie XG 1320 -> 1319", "840, 1320)", "840, 1319)"),
    ("limite do jogo XG 6000 -> 6001", "2400, 6000)", "2400, 6001)"),
    ("limite do album 20 -> 21", '"album": (20,', '"album": (21,'),
    ("limite do audiolivro 1800 -> 1801", "1080, 1800)", "1080, 1801)"),
    ("limite do Kavita 70 -> 71", '"livro_kavita": (70,', '"livro_kavita": (71,'),
    ("limite de paginas 900 -> 901", "550, 900)", "550, 901)"),
    ("livro: paginas vencem o Kavita", "        if kavita and kavita > 0:\n            return faixa(REGUA[\"livro_kavita\"], kavita)\n        if paginas and paginas > 0:\n            return faixa(REGUA[\"livro_pag\"], paginas)",
     "        if paginas and paginas > 0:\n            return faixa(REGUA[\"livro_pag\"], paginas)\n        if kavita and kavita > 0:\n            return faixa(REGUA[\"livro_kavita\"], kavita)"),
    ("livro ignora o Kavita", "if kavita and kavita > 0:", "if False:"),
    ("podcast ganha regua de filme", "    lim = REGUA.get(tipo)", "    lim = REGUA.get(tipo if tipo != 'podcast' else 'filme')"),
    ("tamanho manual ignorado", '    if t is None or t == "":\n        t = calc_tamanho', '    if True:\n        t = calc_tamanho'),
    ("tamanho invalido aceito", "    elif t not in TAMANHOS:\n        raise Erro(\"Tamanho invalido.\")", "    elif False:\n        raise Erro(\"Tamanho invalido.\")"),
    ("fim antes do inicio aceito", "if inicio and fim and fim < inicio:", "if False:"),
    ("data sem checagem de formato (regex)", 'if not isinstance(v, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", v):', 'if not isinstance(v, str):'),
    ("sem checagem de ano", "    if not 1900 <= d.year <= 2100:\n        raise Erro(\"%s invalida.\" % nome)\n    return v", "    return v"),
    ("numero aceita digitos unicode", "v.strip().isascii() and v.strip().isdigit()", "v.strip().isdigit()"),
    ("booleano aceito como numero", "    if isinstance(v, bool):\n        raise Erro(\"%s invalido.\" % nome)\n", ""),
    ("numero negativo aceito", "or v < 0 or v > mx", "or v > mx"),
    ("limite maximo do numero some", "or v < 0 or v > mx", "or v < 0"),
    ("titulo longo aceito", "    if len(v) > mx:", "    if len(v) > mx + 1000:"),
    ("controles nao sao removidos", '(c >= " " and c != "\\x7f" and not "\\ud800" <= c <= "\\udfff")', '(not "\\ud800" <= c <= "\\udfff")'),
    ("espacos nao sao colapsados", 'v.strip() if multi else " ".join(v.split())', "v.strip()"),
    ("campos fora do tipo ficam (temporada)", 'if tipo == "serie" else None,\n        "plataforma"', "if True else None,\n        \"plataforma\""),
    ("campos fora do tipo ficam (minutos de livro)", '"minutos": None if livro else inteiro', '"minutos": inteiro'),
    ("status invalido aceito", "    if status not in STATUS:\n        raise Erro(\"Status invalido.\")", "    if False:\n        raise Erro(\"Status invalido.\")"),
    ("tipo invalido aceito", "    if tipo not in TIPOS:\n        raise Erro(\"Tipo invalido.\")", "    if False:\n        raise Erro(\"Tipo invalido.\")"),
    ("JSON sem checar content-type", '        if self.tipo_corpo() != "application/json":\n            raise Erro("O pedido precisa ser application/json.", 415)\n', ""),
    ("foto sem checar content-type", "                if self.tipo_corpo() not in MIME.values():", "                if False:"),
    ("formato da foto nao conferido", '    if not ext:\n        raise Erro("A foto precisa ser JPG, PNG ou WebP.")', '    ext = ext or "jpg"'),
    ("webp mal reconhecido", 'b[8:12] == b"WEBP"', 'b[0:4] == b"WEBP"'),
    ("limite de foto 5x", "MAX_FOTO = 4 * 1024 * 1024", "MAX_FOTO = 20 * 1024 * 1024"),
    ("limite de JSON enorme", "MAX_JSON = 20000", "MAX_JSON = 2000000"),
    ("foto antiga nao e apagada ao trocar", '        if r["foto"]:\n            apaga(os.path.join(FOTOS, r["foto"]))\n        return buscar(i)\n\n\ndef tira_foto', '        return buscar(i)\n\n\ndef tira_foto'),
    ("tirar foto nao apaga o arquivo", '        DB.execute("UPDATE midias SET foto = NULL, atualizado = ? WHERE id = ?", (agora(), i))\n        if r["foto"]:\n            apaga(os.path.join(FOTOS, r["foto"]))', '        DB.execute("UPDATE midias SET foto = NULL, atualizado = ? WHERE id = ?", (agora(), i))'),
    ("rota da foto aceita caminho livre", 'R_ARQ = re.compile(r"^/(foto|lixeira)/([0-9]{1,9}-[0-9a-f]{8}\\.(jpg|png|webp))$")', 'R_ARQ = re.compile(r"^/(foto|lixeira)/(.+\\.(jpg|png|webp))$")'),
    ("lixo .tmp- das fotos nao e limpo na partida", '((FOTOS, ".tmp-"), (DATA, ".zip-"))', '((DATA, ".zip-"),)'),
    ("PUT inexistente nao da 404 (as duas barreiras)", ['        if cur.rowcount == 0:', '    if r is None:\n        raise Erro("Nao achei esse item.", 404)\n    return item(r)'], ['        if cur.rowcount == -5:', '    if r is None:\n        return {}\n    return item(r)']),
    ("excluir inexistente nao da 404", '            raise Erro("Nao achei esse item.", 404)\n        with transacao():\n            if not definitivo', '            r = {"foto": None}\n        with transacao():\n            if not definitivo'),
    ("foto de item inexistente aceita", '        r = DB.execute("SELECT foto FROM midias WHERE id = ?", (i,)).fetchone()\n        if r is None:\n            raise Erro("Nao achei esse item.", 404)\n        try:', '        r = DB.execute("SELECT foto FROM midias WHERE id = ?", (i,)).fetchone() or {"foto": None}\n        try:'),
    ("CSV sem protecao de formula", '    return "\'" + s if s[:1] in ("=", "+", "-", "@", "\\t", "\\r") else s', "    return s"),
    ("CSV sem BOM", 'return ("\\ufeff" + sai.getvalue())', "return (sai.getvalue())"),
    ("CSV sem Content-Disposition", '("Content-Disposition", \'attachment; filename="midias-%s.csv"\' % time.strftime("%Y%m%d")),', ""),
    ("sem CSP", '("Content-Security-Policy", CSP)', ""),
    ("sem nosniff nas respostas normais", '        self.send_header("X-Content-Type-Options", "nosniff")\n        for k, v in extra:', '        for k, v in extra:'),
    ("sem nosniff no download do zip", '        self.send_header("X-Content-Type-Options", "nosniff")\n        self.fecha_se_sobrou()\n        self.end_headers()\n        with open', '        self.fecha_se_sobrou()\n        self.end_headers()\n        with open'),
    ("zip com cache", '        self.send_header("Cache-Control", "no-store")\n        self.send_header("X-Content-Type-Options", "nosniff")\n        self.fecha_se_sobrou()', '        self.send_header("X-Content-Type-Options", "nosniff")\n        self.fecha_se_sobrou()'),
    ("foto sem cache longo", 'cache="public, max-age=31536000, immutable"', 'cache="no-store"'),
    ("corpo grande nao e descartado", "        while resto > 0:", "        while False:"),
    ("SIGTERM ignorado", "    signal.signal(signal.SIGTERM, lambda *a: threading.Thread(target=srv.shutdown).start())\n", "    signal.signal(signal.SIGTERM, lambda *a: None)\n"),
    ("banco estragado nao avisa", "    except (OSError, sqlite3.Error) as err:", "    except ZeroDivisionError as err:"),
    ("sem trava no banco", "LOCK = threading.RLock()", "class _L:\n    def __enter__(self): pass\n    def __exit__(self, *a): pass\nLOCK = _L()"),
    ("lista fora de ordem", '"SELECT * FROM midias ORDER BY id"', '"SELECT * FROM midias ORDER BY titulo"'),
    ("sugerido some da resposta", '    d["sugerido"] = calc_tamanho(r["tipo"], r["minutos"], r["paginas"], r["kavita"])', '    d["sugerido"] = None'),
    ("copia diaria nunca e criada", '    if not os.path.exists(alvo):\n        snapshot(alvo + ".tmp")', '    if False:\n        snapshot(alvo + ".tmp")'),
    ("poda nao apaga nada", "    for n in copias[:-MANTER]:", "    for n in []:"),
    ("poda apaga as mais novas", "    for n in copias[:-MANTER]:", "    for n in copias[MANTER:]:"),
    ("poda apaga qualquer arquivo da pasta de backups", 'r"diario-[0-9]{8}\\.db"', 'r".*"'),
    ("zip sem fotos", "                if R_NOME.fullmatch(n):", "                if False:"),
    ("zip sem banco", '            z.write(snap, "midias.db")', "            pass"),
    ("zip com fotos no lugar errado", 'z.write(os.path.join(pasta, n), dentro + n)', 'z.write(os.path.join(pasta, n), n)'),
    ("zip temporario nao e apagado", "                finally:\n                    apaga(caminho)", "                finally:\n                    pass"),
    ("zip com tipo errado", '"application/zip"', '"application/octet-stream"'),
    ("sobras .tmp de backup nao sao limpas", '        if n.endswith(".tmp"):', "        if False:"),
    ("sobras .zip- nao sao limpas", '((FOTOS, ".tmp-"), (DATA, ".zip-"))', '((FOTOS, ".tmp-"),)'),
    ("thread de backup nao inicia", "    threading.Thread(target=ciclo_backup, daemon=True).start()\n", ""),
    ("ano: minimo some", "or v < 0 or v > mx or 0 < v < mn", "or v < 0 or v > mx"),
    ("ano: maximo 2100 -> 9999", '"O ano", 2100, 1000', '"O ano", 9999, 1000'),
    ("ano: minimo 1000 -> 1", '"O ano", 2100, 1000', '"O ano", 2100, 1'),
    ("ano nao e salvo", '"temporada", "ano", "criador"', '"temporada", "criador"'),
    ("ano fora do csv", 'it["temporada"], it["ano"], it["criador"]', 'it["temporada"], it["criador"]'),
    ("plataforma so vale para jogo", '"plataforma": texto(d.get("plataforma"), 60, "A plataforma"),', '"plataforma": texto(d.get("plataforma"), 60, "A plataforma") if tipo == "jogo" else None,'),
    ("plataforma fora do cadastro aceita", '        if c is None:\n            raise Erro("Plataforma nao cadastrada.")', '        if False:\n            raise Erro("Plataforma nao cadastrada.")'),
    ("item guarda a grafia digitada", '        r["plataforma"] = c\n', '        pass\n'),
    ("criar item nao confere o cadastro", "    with LOCK:\n        com_plat(r)\n        t = agora()", "    with LOCK:\n        t = agora()"),
    ("editar item nao confere o cadastro", "    with LOCK:\n        com_plat(r)\n        cur =", "    with LOCK:\n        cur ="),
    ("duplicada passa se a caixa for outra", 'r["nome"].casefold() == k', 'r["nome"] == nome'),
    ("duplicada aceita", '        if acha_plat(n, i):\n            raise Erro("Essa plataforma ja existe.", 409)', '        if False:\n            raise Erro("Essa plataforma ja existe.", 409)'),
    ("renomear nao ve que e ela mesma", 'if r["id"] != fora and r["nome"].casefold() == k:', 'if r["nome"].casefold() == k:'),
    ("renomear nao acerta os itens", '                DB.execute("UPDATE midias SET plataforma = ? WHERE plataforma = ?", (n, antigo))\n', ""),
    ("nome da plataforma longo aceito", 'texto(d.get("nome") if isinstance(d, dict) else None, 60,', 'texto(d.get("nome") if isinstance(d, dict) else None, 600,'),
    ("apagar em uso permitido", '        if n:\n            raise Erro("Ainda tem', '        if False:\n            raise Erro("Ainda tem'),
    ("plataforma inexistente nao da 404", '    if r is None:\n        raise Erro("Nao achei essa plataforma.", 404)', '    if False:\n        raise Erro("Nao achei essa plataforma.", 404)'),
    ("plataformas fora de ordem alfabetica", 'key=lambda p: p["nome"].casefold())', 'key=lambda p: p["nome"])'),
    ("usos sempre zero", "COUNT(m.id)", "0"),
    ("usos contam tudo", "ON m.plataforma = p.nome", "ON 1"),
    ("migracao nao cadastra as plataformas", '            c.execute("INSERT INTO plataformas (nome) VALUES (?)", (nome,))\n', "            pass\n"),
    ("migracao nao junta pc e PC", "vistos.get(nome.casefold())", "vistos.get(nome)"),
    ("migracao nao tira espacos", 'nome = " ".join(r["plataforma"].split())', 'nome = r["plataforma"]'),
    ("migracao nao cria a coluna ano", 'for col in ("ano INTEGER", "nota INTEGER", "revisto INTEGER DEFAULT 0"):', 'for col in ("nota INTEGER", "revisto INTEGER DEFAULT 0"):'),
    ("migracao nao cria a coluna nota", 'for col in ("ano INTEGER", "nota INTEGER", "revisto INTEGER DEFAULT 0"):', 'for col in ("ano INTEGER", "revisto INTEGER DEFAULT 0"):'),
    ("migracao nao cria a coluna revisto", 'for col in ("ano INTEGER", "nota INTEGER", "revisto INTEGER DEFAULT 0"):', 'for col in ("ano INTEGER", "nota INTEGER"):'),
    ("migracao so olha a coluna ano (banco v3 fica sem nota e sem revisto)", "        if col.split()[0] not in cols:", '        if "ano" not in cols:'),
    ("migracao cria o revisto sem o padrao 0 (itens antigos ficam NULL)", '"revisto INTEGER DEFAULT 0"):', '"revisto INTEGER"):'),
    ("migracao nao marca a versao", '    c.execute("PRAGMA user_version = 4")\n', ""),
    ("nota: maximo 10 -> 11", '"A nota", 10', '"A nota", 11'),
    ("nota: maximo 10 -> 100", '"A nota", 10', '"A nota", 100'),
    ("nota nao e lida do pedido", '        "nota": inteiro(d.get("nota"), "A nota", 10),\n', '        "nota": None,\n'),
    ("nota nao e salva", '"tamanho", "nota", "revisto", "notas")', '"tamanho", "revisto", "notas")'),
    ("nota so vale para filme", '"nota": inteiro(d.get("nota"), "A nota", 10),', '"nota": inteiro(d.get("nota"), "A nota", 10) if tipo == "filme" else None,'),
    ("nota fora do csv", 'it["tamanho"], it["nota"], "Sim" if', 'it["tamanho"], "Sim" if'),
    ("nota e observacoes trocadas no csv", 'it["nota"], "Sim" if it["revisto"] else "Não", it["notas"])])', 'it["notas"], "Sim" if it["revisto"] else "Não", it["nota"])])'),
    ("csv sem o titulo da coluna Nota", '"Tamanho", "Nota", "Já consumi antes"', '"Tamanho", "Já consumi antes"'),
    ("observacoes voltam a se chamar Notas no csv", '"Já consumi antes", "Observações"', '"Já consumi antes", "Notas"'),
    ("revisto: maximo 1 -> 2", '"O campo ja consumi antes", 1)', '"O campo ja consumi antes", 2)'),
    ("revisto: maximo 1 -> 10", '"O campo ja consumi antes", 1)', '"O campo ja consumi antes", 10)'),
    ("revisto nao e lido do pedido", '        "revisto": inteiro(d.get("revisto"), "O campo ja consumi antes", 1) or 0,\n', '        "revisto": 0,\n'),
    ("revisto vazio vira None em vez de 0", '"O campo ja consumi antes", 1) or 0,', '"O campo ja consumi antes", 1),'),
    ("revisto nao e salvo", '"nota", "revisto", "notas")', '"nota", "notas")'),
    ("revisto so vale para jogo", '"revisto": inteiro(d.get("revisto"), "O campo ja consumi antes", 1) or 0,', '"revisto": (inteiro(d.get("revisto"), "O campo ja consumi antes", 1) or 0) if tipo == "jogo" else 0,'),
    ("revisto so vale com status terminado", '"revisto": inteiro(d.get("revisto"), "O campo ja consumi antes", 1) or 0,', '"revisto": (inteiro(d.get("revisto"), "O campo ja consumi antes", 1) or 0) if d.get("status") == "terminado" else 0,'),
    ("revisto fora do csv", '"Sim" if it["revisto"] else "Não", it["notas"])])', 'it["notas"])])'),
    ("csv: Sim e Nao trocados", '"Sim" if it["revisto"] else "Não"', '"Não" if it["revisto"] else "Sim"'),
    ("csv: revisto e observacoes trocados", '"Sim" if it["revisto"] else "Não", it["notas"])])', 'it["notas"], "Sim" if it["revisto"] else "Não")])'),
    ("csv sem o titulo da coluna Ja consumi antes", '"Nota", "Já consumi antes", "Observações"', '"Nota", "Observações"'),
    ("migracao nao acerta a grafia dos itens", '        if canon != r["plataforma"]:', "        if False:"),
    ("criado muda na edicao", '"UPDATE midias SET %s, atualizado = ? WHERE id = ?" % ",".join(k + " = ?" for k in CAMPOS)', '"UPDATE midias SET %s, criado = ?, atualizado = ? WHERE id = ?" % ",".join(k + " = ?" for k in CAMPOS)'),
    ("apagar nao passa pela lixeira", "            if not definitivo:\n                cs", "            if False:\n                cs"),
    ("definitivo ignorado", 'u.query == "definitivo=1"', "False"),
    ("tudo definitivo", 'u.query == "definitivo=1"', "True"),
    ("definitivo deixa a foto", '            if r["foto"]:\n                apaga(os.path.join(FOTOS, r["foto"]))\n        else:', "            pass\n        else:"),
    ("a foto nao vai para a lixeira", '            leva_foto(r["foto"], FOTOS, LIXEIRA)', "            pass"),
    ("a foto nao volta da lixeira", '        leva_foto(r["foto"], LIXEIRA, FOTOS)', "        pass"),
    ("restaurar nao tira da lixeira", '            DB.execute("DELETE FROM lixeira WHERE id = ?", (i,))\n        leva', "        leva"),
    ("restaurar nao traz a plataforma apagada", '                    DB.execute("INSERT INTO plataformas (nome) VALUES (?)", (d["plataforma"],))', "                    pass"),
    ("restaurar ignora a grafia cadastrada", '                    d["plataforma"] = nome', "                    pass"),
    ("renomear plataforma esquece a lixeira", '                DB.execute("UPDATE lixeira SET plataforma = ? WHERE plataforma = ?", (n, antigo))\n', ""),
    ("lixeira na ordem contraria", "ORDER BY excluido DESC, id DESC", "ORDER BY excluido, id"),
    ("apagar um de vez leva todos", '("WHERE id = ?", (i,)) if i else', '("", ()) if i else'),
    ("prazo de 30 vira 3 dias", "DIAS_LIXEIRA = 30", "DIAS_LIXEIRA = 3"),
    ("prazo ao contrario", '"WHERE excluido < ?"', '"WHERE excluido > ?"'),
    ("esvaziar deixa as fotos", "                apaga(os.path.join(LIXEIRA, f))", "                pass"),
    ("a partida nao arruma a lixeira", "            arruma_lixeira()\n", ""),
    ("a partida arruma so um lado", '(("lixeira", LIXEIRA, FOTOS), ("midias", FOTOS, LIXEIRA))', '(("lixeira", LIXEIRA, FOTOS),)'),
    ("backup sem as fotos da lixeira", '((FOTOS, "fotos/"), (LIXEIRA, "lixeira/"))', '((FOTOS, "fotos/"),)'),
    ("restaurar sem exigir json", "                self.json_corpo()\n                return self.json(200, restaura", "                return self.json(200, restaura"),
    ("foto da lixeira sai da pasta errada", 'FOTOS if a.group(1) == "foto" else LIXEIRA', "FOTOS"),
    ("icones com tipo errado", 'if _n.endswith(".svg") else "image/png"', 'if _n.endswith(".svg") else "image/gif"'),
    ("manifesto sem icone mascarado", ', "purpose": "maskable"', ""),
    ("sem compressao", 'body = gzip.compress(body, 5, mtime=0)', "zipa = False"),
    ("comprime para quem nao pediu", ' and "gzip" in (self.headers.get("Accept-Encoding") or "").lower()', ""),
    ("sem 304", 'if etag in (self.headers.get("If-None-Match") or ""):', "if False:"),
    ("304 sempre", 'if etag in (self.headers.get("If-None-Match") or ""):', 'if self.headers.get("If-None-Match"):'),
    ("volta para uma conexao por pedido", 'protocol_version = "HTTP/1.1"', 'protocol_version = "HTTP/1.0"'),
    ("nao fecha quando sobra corpo", 'if self.falta > 0 or self.headers.get("Transfer-Encoding"):', "if False:"),
    ("tamanho torto nao fecha", "        if self.falta < 0:  # nao da para saber onde o pedido acaba\n            self.close_connection = True\n", ""),
    ("corpo lido conta como sobra", "        b = self.rfile.read(n)\n        self.falta = 0\n", "        b = self.rfile.read(n)\n"),
    ("letra quebrada passa", ' and not "\\ud800" <= c <= "\\udfff"', ""),
    ("numero gigante passa", " and len(v.strip()) < 10", ""),
    ("dias que restam sem teto de 30", "min(DIAS_LIXEIRA, max(0, math.ceil(DIAS_LIXEIRA - dias)))", "max(0, math.ceil(DIAS_LIXEIRA - dias)) + 1"),
    ("erro de disco corta a conexao", "except (ConnectionError, TimeoutError):  # o cliente foi embora", "except OSError:"),
]


def roda(i):
    nome, old, new = M[i]
    olds, news = (old, new) if isinstance(old, list) else ([old], [new])
    fonte = SRC
    for o, n in zip(olds, news):
        if fonte.count(o) != 1:
            return i, "ERRO-DE-MUTACAO", "o trecho aparece %d vezes: %r" % (fonte.count(o), o[:50])
        fonte = fonte.replace(o, n)
    pasta = tempfile.mkdtemp(prefix="mutapp-")
    app = os.path.join(pasta, "app.py")
    open(app, "w", encoding="utf-8").write(fonte)
    shutil.copy(os.path.join(RAIZ, "index.html"), pasta)
    env = dict(os.environ, APP_PATH=app, MIDIAS_PORTA=str(18800 + i * 50))
    try:
        r = subprocess.run([sys.executable, os.path.join(AQUI, "test_app.py")], env=env, capture_output=True, text=True, timeout=240)
        pega = r.returncode != 0
        det = [l for l in (r.stdout + r.stderr).splitlines() if "FALHOU" in l or "Error" in l][:1]
        return i, "PEGA" if pega else "SOBREVIVEU", (det[0].strip() if det else "")[:110]
    except subprocess.TimeoutExpired:
        return i, "PEGA", "travou (tempo esgotado)"
    finally:
        shutil.rmtree(pasta, ignore_errors=True)


def main():
    so = set(sys.argv[1:])
    idx = [i for i in range(len(M)) if not so or str(i) in so]
    vivos = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=int(os.environ.get("MUT_PAR", "6"))) as ex:
        for i, estado, det in ex.map(roda, idx):
            print("%2d %-10s %s | %s" % (i, estado, M[i][0], det), flush=True)
            vivos += estado != "PEGA"
    print("%d mutacoes, %d nao pegas" % (len(idx), vivos))
    return 1 if vivos else 0


if __name__ == "__main__":
    sys.exit(main())
