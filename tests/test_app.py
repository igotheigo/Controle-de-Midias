"""Testes do servidor de verdade: sobe o app.py com uma pasta de dados nova e conversa por HTTP.
Uso: python3 test_app.py   (precisa do ffmpeg para gerar as imagens de teste)
Saida 0 = tudo passou."""
import csv
import io
import json
import os
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
APP = os.environ.get("APP_PATH") or os.path.join(AQUI, "..", "app.py")
PORTA = int(os.environ.get("MIDIAS_PORTA", "18780"))
falhas = []


def confere(cond, msg):
    if not cond:
        falhas.append(msg)
        print("   FALHOU:", msg, flush=True)


class Srv:
    def __init__(self, data, porta=None):
        self.data = data
        self.porta = porta
        self.p = None

    def start(self, esperar=True):
        self.porta = self.porta or PORTA
        env = dict(os.environ, PORT=str(self.porta), DATA=self.data)
        self.log = tempfile.NamedTemporaryFile("w+", delete=False)
        self.p = subprocess.Popen([sys.executable, "-I", APP], env=env, stdout=self.log, stderr=subprocess.STDOUT)
        if not esperar:
            return self
        for _ in range(100):
            try:
                if self.req("GET", "/health")[0] == 200:
                    return self
            except OSError:
                pass
            time.sleep(0.1)
        raise RuntimeError("servidor nao subiu: " + open(self.log.name).read())

    def stop(self):
        if self.p and self.p.poll() is None:
            self.p.send_signal(signal.SIGTERM)
            try:
                self.p.wait(5)
            except subprocess.TimeoutExpired:
                self.p.kill()

    def req(self, metodo, caminho, corpo=None, ctype=None, bruto=False, headers=None):
        h = dict(headers or {})
        if isinstance(corpo, (dict, list)):
            corpo = json.dumps(corpo).encode()
            ctype = ctype or "application/json"
        if ctype:
            h["Content-Type"] = ctype
        rq = urllib.request.Request("http://127.0.0.1:%d%s" % (self.porta or PORTA, caminho), data=corpo, method=metodo, headers=h)
        try:
            with urllib.request.urlopen(rq, timeout=10) as r:
                b = r.read()
                return r.status, (b if bruto else _j(b)), r.headers
        except urllib.error.HTTPError as e:
            b = e.read()
            return e.code, (b if bruto else _j(b)), e.headers


def _j(b):
    try:
        return json.loads(b)
    except ValueError:
        return b


def base(**kw):
    d = {"tipo": "filme", "titulo": "Teste", "status": "terminado"}
    d.update(kw)
    return d


def imagens():
    pasta = tempfile.mkdtemp()
    out = {}
    for ext, cor, tam in (("jpg", "0x3366cc", "300x450"), ("png", "0xcc6633", "200x200"), ("webp", "0x33cc66", "120x180")):
        c = os.path.join(pasta, "i." + ext)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=%s:s=%s" % (cor, tam),
                        "-frames:v", "1", c], check=True)
        out[ext] = open(c, "rb").read()
    return out


MIME = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}

# Oraculo escrito a partir da tabela do Igor (faixas em minutos / paginas). (nome, valor, tamanho esperado)
ORACULO = {
    "filme": [(1, "XP"), (60, "XP"), (61, "P"), (90, "P"), (91, "M"), (120, "M"), (121, "G"), (150, "G"), (151, "XG"), (180, "XG"), (181, "XXG"), (600, "XXG")],
    "serie": [(60, "XP"), (120, "XP"), (121, "P"), (300, "P"), (301, "M"), (540, "M"), (541, "G"), (840, "G"), (841, "XG"), (1320, "XG"), (1321, "XXG")],
    "jogo": [(30, "XP"), (120, "XP"), (121, "P"), (360, "P"), (361, "M"), (900, "M"), (901, "G"), (2400, "G"), (2401, "XG"), (6000, "XG"), (6001, "XXG")],
    "album": [(10, "XP"), (20, "XP"), (21, "P"), (35, "P"), (36, "M"), (55, "M"), (56, "G"), (90, "G"), (91, "XG"), (210, "XG"), (211, "XXG")],
    "audiolivro": [(60, "XP"), (180, "XP"), (181, "P"), (360, "P"), (361, "M"), (720, "M"), (721, "G"), (1080, "G"), (1081, "XG"), (1800, "XG"), (1801, "XXG")],
}
KAVITA = [(30, "XP"), (70, "XP"), (71, "P"), (150, "P"), (151, "M"), (300, "M"), (301, "G"), (480, "G"), (481, "XG"), (780, "XG"), (781, "XXG")]
PAGINAS = [(10, "XP"), (80, "XP"), (81, "P"), (180, "P"), (181, "M"), (350, "M"), (351, "G"), (550, "G"), (551, "XG"), (900, "XG"), (901, "XXG")]


def t_regua(s):
    n = 0
    for tipo, casos in ORACULO.items():
        for v, esp in casos:
            st, j, _ = s.req("POST", "/api/midias", base(tipo=tipo, minutos=v))
            n += 1
            confere(st == 201 and j["tamanho"] == esp and j["sugerido"] == esp, "regua %s %d min: esperava %s, veio %s" % (tipo, v, esp, j.get("tamanho") if isinstance(j, dict) else j))
    for v, esp in KAVITA:
        st, j, _ = s.req("POST", "/api/midias", base(tipo="livro", kavita=v))
        confere(st == 201 and j["tamanho"] == esp, "livro kavita %d: %s vs %s" % (v, esp, j.get("tamanho")))
    for v, esp in PAGINAS:
        st, j, _ = s.req("POST", "/api/midias", base(tipo="livro", paginas=v))
        confere(st == 201 and j["tamanho"] == esp, "livro paginas %d: %s vs %s" % (v, esp, j.get("tamanho")))
    # Kavita manda sobre as paginas, nos dois sentidos
    st, j, _ = s.req("POST", "/api/midias", base(tipo="livro", paginas=900, kavita=60))
    confere(j["tamanho"] == "XP", "kavita 60 min deveria vencer 900 paginas: %s" % j["tamanho"])
    st, j, _ = s.req("POST", "/api/midias", base(tipo="livro", paginas=50, kavita=900))
    confere(j["tamanho"] == "XXG", "kavita 15h deveria vencer 50 paginas: %s" % j["tamanho"])
    # livro sem medida, podcast, filme sem duracao: sem tamanho
    for tipo in ("livro", "podcast", "filme", "jogo"):
        st, j, _ = s.req("POST", "/api/midias", base(tipo=tipo))
        confere(st == 201 and j["tamanho"] is None and j["sugerido"] is None, "%s sem medida deveria ficar sem tamanho" % tipo)
    st, j, _ = s.req("POST", "/api/midias", base(tipo="podcast", minutos=500))
    confere(j["tamanho"] is None, "podcast nao tem regua")
    st, j, _ = s.req("POST", "/api/midias", base(tipo="podcast", tamanho="G"))
    confere(j["tamanho"] == "G", "podcast com tamanho manual")
    # tamanho manual vale; vazio = automatico; invalido = recusa
    st, j, _ = s.req("POST", "/api/midias", base(minutos=100, tamanho="XXG"))
    confere(j["tamanho"] == "XXG" and j["sugerido"] == "M", "manual deveria valer e sugerido continuar M: %s" % j)
    st, j, _ = s.req("POST", "/api/midias", base(minutos=100, tamanho=""))
    confere(j["tamanho"] == "M", "vazio = automatico")
    for ruim in ("xp", "XXXG", "G ", 5, ["M"], {"a": 1}, True):
        st, j, _ = s.req("POST", "/api/midias", base(minutos=100, tamanho=ruim))
        confere(st == 400, "tamanho %r deveria ser recusado (deu %s)" % (ruim, st))
    print("   %d casos de regua" % n)


def t_validacao(s):
    for n in ("PC", "Super Nintendo"):
        confere(s.req("POST", "/api/plataformas", {"nome": n})[0] == 201, "cadastrar %s" % n)
    ruins = [
        (base(plataforma="Inexistente"), "plataforma nao cadastrada"), (base(ano=999), "ano 999"), (base(ano=2101), "ano 2101"),
        (base(ano=-1), "ano negativo"), (base(ano=1.5), "ano fracionado"), (base(ano="abc"), "ano texto"), (base(ano=True), "ano booleano"),
        (base(ano=[1999]), "ano lista"),
        (base(nota=11), "nota 11"), (base(nota=-1), "nota negativa"), (base(nota=1.5), "nota fracionada"), (base(nota="abc"), "nota texto"),
        (base(nota=True), "nota booleana"), (base(nota=[5]), "nota lista"), (base(nota=100), "nota 100"), (base(nota="٣"), "nota digito arabe"), (base(plataforma=5), "plataforma numero"), (base(plataforma=["PC"]), "plataforma lista"),
        ({"titulo": "x", "status": "fila"}, "sem tipo"), (base(tipo="musica"), "tipo ruim"), (base(tipo=None), "tipo nulo"),
        (base(status="lendo"), "status ruim"), (base(titulo=""), "titulo vazio"), (base(titulo="   \n\t "), "titulo so espaco"),
        (base(titulo=None), "titulo nulo"), (base(titulo=5), "titulo numero"), (base(titulo="x" * 201), "titulo longo"),
        (base(inicio="2026-02-30"), "data inexistente"), (base(inicio="2026-13-01"), "mes 13"), (base(inicio="26-1-1"), "data curta"),
        (base(inicio="２０２６-01-01"), "digitos largos"), (base(inicio="2026-1-01"), "sem zero"), (base(inicio="20261201"), "data sem tracos"), (base(inicio="2026-W50-1"), "data de semana ISO"), (base(inicio="2026-12-01T00:00"), "data com hora"), (base(inicio="2026-12-01 "), "data com espaco"), (base(inicio="2026-12-01\n"), "data com quebra de linha"), (base(inicio="1800-01-01"), "ano antigo"),
        (base(inicio="2200-01-01"), "ano futuro"), (base(inicio=20260101), "data numero"), (base(inicio="2026-05-10", fim="2026-05-09"), "fim antes do inicio"),
        (base(minutos=-5), "minutos negativo"), (base(minutos=1.5), "minutos fracionado"), (base(minutos="abc"), "minutos texto"),
        (base(minutos=True), "minutos booleano"), (base(minutos=10**9), "minutos enorme"), (base(minutos="٣"), "digito arabe"),
        (base(minutos=[5]), "minutos lista"), (base(tipo="serie", temporada=1000), "temporada 1000"),
        (base(tipo="livro", paginas=100000), "paginas enormes"), (base(criador="x" * 121), "criador longo"),
        (base(notas="x" * 2001), "notas longas"), (base(notas=5), "notas numero"), (base(tipo="jogo", plataforma="x" * 61), "plataforma longa"),
        ([1, 2], "lista"), ("texto", "string"), (None, "null"), (5, "numero"),
    ]
    for corpo, nome in ruins:
        st, j, _ = s.req("POST", "/api/midias", json.dumps(corpo).encode(), ctype="application/json")
        confere(st == 400 and isinstance(j, dict) and j.get("erro"), "%s: deveria dar 400 com mensagem (deu %s %r)" % (nome, st, j))
    # corpo estragado
    st, _, _ = s.req("POST", "/api/midias", b"nao e json", ctype="application/json")
    confere(st == 400, "corpo nao-JSON: %s" % st)
    st, _, _ = s.req("POST", "/api/midias", b"[" * 15000, ctype="application/json")
    confere(st == 400, "JSON aninhado demais: %s" % st)
    st, _, _ = s.req("POST", "/api/midias", b"\xff\xfe\x00", ctype="application/json")
    confere(st == 400, "bytes invalidos: %s" % st)
    st, _, _ = s.req("POST", "/api/midias", b"x" * 20001, ctype="application/json")
    confere(st == 413, "corpo grande: %s" % st)
    # tipo de conteudo: um site de fora so consegue mandar text/plain sem pedir licenca ao navegador
    for ct in ("text/plain", "application/x-www-form-urlencoded", "multipart/form-data; boundary=x", None):
        st, j, _ = s.req("POST", "/api/midias", json.dumps(base()).encode(), ctype=ct)
        confere(st == 415, "content-type %r deveria dar 415 (deu %s)" % (ct, st))
    st, j, _ = s.req("POST", "/api/midias", json.dumps(base()).encode(), ctype="application/json; charset=utf-8")
    confere(st == 201, "charset no content-type: %s" % st)
    # sem Content-Length
    c = socket.create_connection(("127.0.0.1", PORTA), timeout=5)
    c.sendall(b"POST /api/midias HTTP/1.0\r\nContent-Type: application/json\r\n\r\n")
    r = c.recv(4096)
    c.close()
    confere(b" 411 " in r.split(b"\r\n")[0], "sem Content-Length: %r" % r[:40])
    # campos que nao se aplicam ao tipo viram vazios
    st, j, _ = s.req("POST", "/api/midias", base(tipo="filme", temporada=3, plataforma="pc", paginas=200, kavita=60, minutos=100))
    confere(j["temporada"] is None and j["plataforma"] == "PC" and j["paginas"] is None and j["kavita"] is None and j["minutos"] == 100, "campos fora do tipo: %s" % j)
    st, j, _ = s.req("POST", "/api/midias", base(tipo="livro", minutos=100, paginas=200))
    confere(j["minutos"] is None and j["paginas"] == 200, "livro nao tem minutos: %s" % j)
    st, j, _ = s.req("POST", "/api/midias", base(tipo="serie", temporada="2", minutos="300"))
    confere(j["temporada"] == 2 and j["minutos"] == 300 and j["tamanho"] == "P", "numeros como texto: %s" % j)
    st, j, _ = s.req("POST", "/api/midias", base(tipo="jogo", plataforma="  Super   Nintendo  ", minutos=0))
    confere(j["plataforma"] == "Super Nintendo" and j["minutos"] is None, "espacos e zero: %s" % j)
    # texto: acentos, emoji, controles, multilinha
    st, j, _ = s.req("POST", "/api/midias", base(titulo="Pão de Açúcar 🎬\x00\x07 ok", notas="linha 1\r\nlinha 2\n\n  fim  "))
    confere(j["titulo"] == "Pão de Açúcar 🎬 ok", "titulo limpo: %r" % j["titulo"])
    confere(j["notas"] == "linha 1\nlinha 2\n\n  fim", "notas multilinha: %r" % j["notas"])
    st, j, _ = s.req("POST", "/api/midias", base(titulo="x" * 200))
    confere(st == 201, "titulo de 200 letras e valido")
    # datas validas, inclusive bissexto
    st, j, _ = s.req("POST", "/api/midias", base(inicio="2028-02-29", fim="2028-02-29"))
    confere(st == 201, "29/02/2028 existe")
    st, j, _ = s.req("POST", "/api/midias", base(inicio="2027-02-29"))
    confere(st == 400, "29/02/2027 nao existe")
    st, j, _ = s.req("POST", "/api/midias", base(status="fila", inicio=None, fim=""))
    confere(st == 201 and j["inicio"] is None and j["fim"] is None, "datas vazias")


def t_crud(s):
    st, a, _ = s.req("POST", "/api/midias", base(titulo="Dune", criador="Villeneuve", inicio="2026-12-01", fim="2026-12-01", minutos=155))
    confere(st == 201 and a["id"] > 0 and a["tamanho"] == "XG" and a["foto"] is None and a["criado"] and a["atualizado"], "criar: %s" % a)
    st, b, _ = s.req("PUT", "/api/midias/%d" % a["id"], base(titulo="Dune: Parte 2", criador="Villeneuve", minutos=166, status="terminado"))
    confere(st == 200 and b["titulo"] == "Dune: Parte 2" and b["tamanho"] == "XG" and b["id"] == a["id"] and b["criado"] == a["criado"], "editar: %s" % b)
    st, b, _ = s.req("PUT", "/api/midias/%d" % a["id"], base(tipo="serie", titulo="Dune Prophecy", temporada=1, minutos=360))
    confere(b["tipo"] == "serie" and b["tamanho"] == "M" and b["temporada"] == 1, "mudar de tipo recalcula: %s" % b)
    st, lst, _ = s.req("GET", "/api/midias")
    confere(any(i["id"] == a["id"] and i["titulo"] == "Dune Prophecy" for i in lst["itens"]), "lista tem o editado")
    ids = [i["id"] for i in lst["itens"]]
    confere(ids == sorted(ids) and len(set(ids)) == len(ids), "ids unicos e em ordem")
    st, _, _ = s.req("PUT", "/api/midias/999999", base())
    confere(st == 404, "PUT inexistente: %s" % st)
    st, _, _ = s.req("PUT", "/api/midias/%d" % a["id"], base(titulo=""))
    confere(st == 400, "PUT invalido: %s" % st)
    st, b2, _ = s.req("GET", "/api/midias")
    confere([i for i in b2["itens"] if i["id"] == a["id"]][0]["titulo"] == "Dune Prophecy", "PUT invalido nao gravou nada")
    st, _, _ = s.req("DELETE", "/api/midias/%d" % a["id"])
    confere(st == 200, "excluir: %s" % st)
    st, _, _ = s.req("DELETE", "/api/midias/%d" % a["id"])
    confere(st == 404, "excluir de novo: %s" % st)
    for caminho in ("/api/midias/abc", "/api/midias/1/2", "/api/midias/-1", "/api/midias/1234567890", "/nada", "/api/nada", "/api/midias/1/foto/x"):
        for m in ("GET", "PUT", "DELETE"):
            st, _, _ = s.req(m, caminho, base() if m == "PUT" else None)
            confere(st == 404, "%s %s deveria dar 404 (deu %s)" % (m, caminho, st))
    st, j, _ = s.req("GET", "/api/regua")
    confere(j["tamanhos"] == ["XP", "P", "M", "G", "XG", "XXG"] and j["regua"]["filme"] == [60, 90, 120, 150, 180] and j["regua"]["livro_pag"][-1] == 900, "regua publicada: %s" % j)


def t_pagina(s):
    st, b, h = s.req("GET", "/", bruto=True)
    confere(st == 200 and b"FIM-DO-HTML-MIDIAS" in b and "text/html" in h["Content-Type"], "pagina inicial")
    confere("default-src 'self'" in (h["Content-Security-Policy"] or ""), "CSP na pagina")
    confere(h["X-Content-Type-Options"] == "nosniff", "nosniff")
    st, b, h = s.req("GET", "/health", bruto=True)
    confere(st == 200 and b == b"ok", "health")


def t_fotos(s, img):
    st, a, _ = s.req("POST", "/api/midias", base(titulo="Com foto"))
    i = a["id"]
    fdir = os.path.join(s.data, "fotos")
    nome = None
    for ext in ("jpg", "png", "webp"):
        st, j, _ = s.req("POST", "/api/midias/%d/foto" % i, img[ext], ctype=MIME[ext])
        confere(st == 200 and j["foto"] and j["foto"].endswith("." + ext) and j["foto"].startswith("%d-" % i), "enviar %s: %s %s" % (ext, st, j))
        st, b, h = s.req("GET", "/foto/" + j["foto"], bruto=True)
        confere(st == 200 and b == img[ext] and h["Content-Type"] == MIME[ext] and "immutable" in h["Cache-Control"], "baixar %s" % ext)
        confere(os.listdir(fdir) == [j["foto"]], "so uma foto no disco apos trocar para %s: %s" % (ext, os.listdir(fdir)))
        nome = j["foto"]
    # recusas
    st, _, _ = s.req("POST", "/api/midias/%d/foto" % i, b"GIF89a" + b"x" * 50, ctype="image/jpeg")
    confere(st == 400, "formato falso: %s" % st)
    st, _, _ = s.req("POST", "/api/midias/%d/foto" % i, b"<svg xmlns='http://www.w3.org/2000/svg'><script>1</script></svg>", ctype="image/svg+xml")
    confere(st == 415, "svg: %s" % st)
    st, _, _ = s.req("POST", "/api/midias/%d/foto" % i, img["jpg"], ctype="text/plain")
    confere(st == 415, "foto como text/plain: %s" % st)
    st, _, _ = s.req("POST", "/api/midias/%d/foto" % i, img["jpg"], ctype=None)
    confere(st == 415, "foto sem content-type: %s" % st)
    st, _, _ = s.req("POST", "/api/midias/%d/foto" % i, img["jpg"] + b"\0" * (4 * 1024 * 1024), ctype="image/jpeg")
    confere(st in (413, 0) or st == 413, "foto grande: %s" % st)
    st, _, _ = s.req("POST", "/api/midias/%d/foto" % i, b"", ctype="image/jpeg")
    confere(st in (413, 400), "foto vazia: %s" % st)
    st, _, _ = s.req("POST", "/api/midias/999999/foto", img["jpg"], ctype="image/jpeg")
    confere(st == 404, "foto de item inexistente: %s" % st)
    confere(os.listdir(fdir) == [nome], "recusas nao deixaram lixo: %s" % os.listdir(fdir))
    # um arquivo REAL fora da pasta de fotos nao pode ser alcancado por "..": o teste planta um
    open(os.path.join(s.data, "vazou.jpg"), "wb").write(img["jpg"])
    for c in ("/foto/../vazou.jpg", "/foto/..%2fvazou.jpg", "/foto/%2e%2e/vazou.jpg", "/foto/./../vazou.jpg"):
        st, b, _ = s.req("GET", c, bruto=True)
        confere(st == 404 and b != img["jpg"], "%s alcancou arquivo fora da pasta de fotos (deu %s)" % (c, st))
    # nomes de arquivo maliciosos e inexistentes
    for c in ("/foto/../midias.db", "/foto/..%2fmidias.db", "/foto/%2e%2e/midias.db", "/foto/1-aaaaaaaa.jpg/../../x", "/foto/1-AAAAAAAA.jpg",
              "/foto/1-aaaaaaaa.svg", "/foto/x.jpg", "/foto/", "/foto/1-aaaaaaaa.jpg", "/foto/.tmp-abc"):
        st, _, _ = s.req("GET", c, bruto=True)
        confere(st == 404, "%s deveria dar 404 (deu %s)" % (c, st))
    # tirar a foto
    st, j, _ = s.req("DELETE", "/api/midias/%d/foto" % i)
    confere(st == 200 and j["foto"] is None and os.listdir(fdir) == [], "tirar foto: %s %s" % (j, os.listdir(fdir)))
    st, _, _ = s.req("DELETE", "/api/midias/%d/foto" % i)
    confere(st == 200, "tirar foto de novo nao quebra")
    # editar o item preserva a foto; excluir o item apaga a foto
    st, j, _ = s.req("POST", "/api/midias/%d/foto" % i, img["png"], ctype="image/png")
    foto = j["foto"]
    st, j, _ = s.req("PUT", "/api/midias/%d" % i, base(titulo="Renomeado"))
    confere(j["foto"] == foto, "PUT preserva a foto")
    s.req("DELETE", "/api/midias/%d" % i)
    confere(os.listdir(fdir) == [], "excluir apaga a foto: %s" % os.listdir(fdir))
    # lixo antigo de tmp e limpo na partida (feito em t_persistencia)


def t_csv(s):
    s.req("POST", "/api/midias", base(titulo="=HYPERLINK(\"http://x\")", criador="a, b \"c\"", notas="l1\nl2", minutos=95))
    s.req("POST", "/api/midias", base(titulo="-2+3", tipo="serie", temporada=2))
    s.req("POST", "/api/midias", base(titulo="@soma", tipo="album", status="andamento"))
    st, b, h = s.req("GET", "/api/export.csv", bruto=True)
    confere(st == 200 and b[:3] == b"\xef\xbb\xbf" and "text/csv" in h["Content-Type"] and "attachment" in h["Content-Disposition"] and ".csv" in h["Content-Disposition"], "csv cabecalhos")
    linhas = list(csv.reader(io.StringIO(b.decode("utf-8-sig"))))
    confere(linhas[0][:6] == ["Tipo", "Título", "Temporada", "Ano", "Criador", "Plataforma"], "cabecalho do csv: %s" % linhas[0])
    ts = {l[1] for l in linhas[1:]}
    confere("'=HYPERLINK(\"http://x\")" in ts and "'-2+3" in ts and "'@soma" in ts, "injecao de formula neutralizada: %s" % sorted(ts)[:8])
    achou = [l for l in linhas if l[1].startswith("'=HYP")][0]
    confere(achou[4] == 'a, b "c"' and achou[15] == "l1\nl2" and achou[0] == "Filme" and achou[6] == "Terminado", "aspas/virgula/quebra de linha: %s" % achou)
    confere(len(linhas) - 1 == len(s.req("GET", "/api/midias")[1]["itens"]), "csv tem uma linha por item")
    st, _, _ = s.req("POST", "/api/midias", base(titulo="Com ano e plataforma", ano=1999, plataforma="PC"))
    st, b, h = s.req("GET", "/api/export.csv", bruto=True)
    achou = [l for l in csv.reader(io.StringIO(b.decode("utf-8-sig"))) if l[1] == "Com ano e plataforma"][0]
    confere(achou[3] == "1999" and achou[5] == "PC", "ano e plataforma no csv: %s" % achou)
    st, _, _ = s.req("POST", "/api/midias", base(titulo="Com nota no csv", nota=9, notas="obs"))
    st, b, h = s.req("GET", "/api/export.csv", bruto=True)
    linhas = list(csv.reader(io.StringIO(b.decode("utf-8-sig"))))
    confere(linhas[0][12:] == ["Tamanho", "Nota", "Já consumi antes", "Observações"], "cabecalho do csv (fim): %s" % linhas[0][12:])
    achou = [l for l in linhas if l[1] == "Com nota no csv"][0]
    confere(achou[13] == "9" and achou[14] == "Não" and achou[15] == "obs", "nota, ja consumi antes e observacoes no csv: %s" % achou)
    sem = [l for l in linhas if l[1] == "Com ano e plataforma"][0]
    confere(sem[13] == "" and sem[14] == "Não", "item sem nota tem a coluna Nota vazia: %s" % sem)
    st, _, _ = s.req("POST", "/api/midias", base(titulo="Revisto no csv", revisto=1, nota=4))
    st, b, h = s.req("GET", "/api/export.csv", bruto=True)
    linhas = list(csv.reader(io.StringIO(b.decode("utf-8-sig"))))
    achou = [l for l in linhas if l[1] == "Revisto no csv"][0]
    confere(achou[13] == "4" and achou[14] == "Sim" and achou[15] == "", "ja consumi antes = Sim no csv: %s" % achou)
    confere(len({len(l) for l in linhas}) == 1 and len(linhas[0]) == 16, "todas as linhas do csv tem 16 colunas")


def t_nota(s):
    for v, esperado in ((1, 1), (10, 10), (7, 7), ("8", 8), (5.0, 5), (None, None), ("", None), (0, None)):
        st, j, _ = s.req("POST", "/api/midias", base(titulo="Nota %r" % (v,), nota=v))
        confere(st == 201 and j["nota"] == esperado, "nota %r deveria dar %r: %s %s" % (v, esperado, st, j))
    st, j, _ = s.req("POST", "/api/midias", base(titulo="Sem nota"))
    confere(st == 201 and j["nota"] is None, "sem nota: %s" % j)
    st, j, _ = s.req("POST", "/api/midias", base(titulo="Com nota", nota=6, notas="texto livre"))
    i = j["id"]
    confere(j["nota"] == 6 and j["notas"] == "texto livre", "nota e observacoes sao campos diferentes: %s" % j)
    st, j, _ = s.req("PUT", "/api/midias/%d" % i, base(titulo="Com nota", nota=9, notas="texto livre"))
    confere(st == 200 and j["nota"] == 9 and j["notas"] == "texto livre", "editar a nota: %s" % j)
    st, j, _ = s.req("PUT", "/api/midias/%d" % i, base(titulo="Com nota", nota=11))
    confere(st == 400, "editar com nota 11: %s" % st)
    st, lista, _ = s.req("GET", "/api/midias")
    confere([x["nota"] for x in lista["itens"] if x["id"] == i] == [9], "nota invalida nao gravou nada")
    st, j, _ = s.req("PUT", "/api/midias/%d" % i, base(titulo="Com nota"))
    confere(st == 200 and j["nota"] is None, "tirar a nota: %s" % j)
    for tipo in ("filme", "serie", "jogo", "album", "livro", "audiolivro", "podcast"):
        for status in ("fila", "andamento", "terminado", "abandonado"):
            st, j, _ = s.req("POST", "/api/midias", base(tipo=tipo, status=status, titulo="Nota %s %s" % (tipo, status), nota=8))
            confere(st == 201 and j["nota"] == 8, "nota em %s/%s: %s" % (tipo, status, j))


def t_revisto(s):
    for v, esperado in ((0, 0), (1, 1), ("1", 1), ("0", 0), ("", 0), (None, 0)):
        st, j, _ = s.req("POST", "/api/midias", base(titulo="Revisto %r" % (v,), revisto=v))
        confere(st == 201 and j["revisto"] == esperado and type(j["revisto"]) is int, "revisto %r deveria dar %r: %s %s" % (v, esperado, st, j))
    st, j, _ = s.req("POST", "/api/midias", base(titulo="Sem o campo revisto"))
    confere(st == 201 and j["revisto"] == 0, "sem o campo revisto: %s" % j)
    n = len(s.req("GET", "/api/midias")[1]["itens"])
    for v in (True, False, 2, -1, "abc", [1], 1.5, "2", {"a": 1}):
        st, j, _ = s.req("POST", "/api/midias", base(titulo="Revisto ruim %r" % (v,), revisto=v))
        confere(st == 400 and "ja consumi antes" in str(j.get("erro", "")), "revisto %r deveria dar 400 com mensagem: %s %s" % (v, st, j))
    confere(len(s.req("GET", "/api/midias")[1]["itens"]) == n, "revisto invalido nao gravou nada")
    st, j, _ = s.req("POST", "/api/midias", base(titulo="Revisto e nota", revisto=1, nota=3, notas="obs"))
    i = j["id"]
    confere(j["revisto"] == 1 and j["nota"] == 3 and j["notas"] == "obs", "revisto, nota e observacoes sao campos diferentes: %s" % j)
    st, j, _ = s.req("PUT", "/api/midias/%d" % i, base(titulo="Revisto e nota", revisto=0, nota=3, notas="obs"))
    confere(st == 200 and j["revisto"] == 0 and j["nota"] == 3 and j["notas"] == "obs", "desmarcar o revisto: %s" % j)
    st, j, _ = s.req("PUT", "/api/midias/%d" % i, base(titulo="Revisto e nota", revisto=1))
    confere(st == 200 and j["revisto"] == 1 and j["nota"] is None, "marcar o revisto (editar sem a nota): %s" % j)
    st, j, _ = s.req("PUT", "/api/midias/%d" % i, base(titulo="Revisto e nota", revisto=2))
    confere(st == 400, "editar com revisto 2: %s" % st)
    st, lista, _ = s.req("GET", "/api/midias")
    confere([x["revisto"] for x in lista["itens"] if x["id"] == i] == [1], "revisto invalido nao mexeu no item")
    st, j, _ = s.req("PUT", "/api/midias/%d" % i, base(titulo="Revisto e nota"))
    confere(st == 200 and j["revisto"] == 0, "editar sem o campo volta para experiencia nova: %s" % j)
    for tipo in ("filme", "serie", "jogo", "album", "livro", "audiolivro", "podcast"):
        for status in ("fila", "andamento", "terminado", "abandonado"):
            st, j, _ = s.req("POST", "/api/midias", base(tipo=tipo, status=status, titulo="Revisto %s %s" % (tipo, status), revisto=1))
            confere(st == 201 and j["revisto"] == 1, "revisto em %s/%s: %s" % (tipo, status, j))
    st, lista, _ = s.req("GET", "/api/midias")
    confere(all(x["revisto"] in (0, 1) for x in lista["itens"]), "a lista so tem 0 e 1 no revisto")


def t_ano(s):
    for v, esperado in ((1999, 1999), ("2001", 2001), (1000, 1000), (2100, 2100), (None, None), ("", None), (0, None), (1999.0, 1999)):
        st, j, _ = s.req("POST", "/api/midias", base(titulo="Ano %r" % (v,), ano=v))
        confere(st == 201 and j["ano"] == esperado, "ano %r deveria dar %r: %s %s" % (v, esperado, st, j))
    st, j, _ = s.req("POST", "/api/midias", base(titulo="Sem ano"))
    confere(st == 201 and j["ano"] is None, "sem ano: %s" % j)
    st, j, _ = s.req("POST", "/api/midias", base(titulo="Com ano", ano=1984))
    i = j["id"]
    st, j, _ = s.req("PUT", "/api/midias/%d" % i, base(titulo="Com ano", ano=1985))
    confere(st == 200 and j["ano"] == 1985, "editar o ano: %s" % j)
    st, j, _ = s.req("PUT", "/api/midias/%d" % i, base(titulo="Com ano"))
    confere(st == 200 and j["ano"] is None, "tirar o ano: %s" % j)
    st, j, _ = s.req("PUT", "/api/midias/%d" % i, base(titulo="Com ano", ano=1000))
    st, lista, _ = s.req("GET", "/api/midias")
    confere([x["ano"] for x in lista["itens"] if x["id"] == i] == [1000], "o ano aparece na lista")
    for tipo in ("filme", "serie", "jogo", "album", "livro", "audiolivro", "podcast"):
        st, j, _ = s.req("POST", "/api/midias", base(tipo=tipo, titulo="Ano em " + tipo, ano=2010))
        confere(st == 201 and j["ano"] == 2010, "ano em %s: %s" % (tipo, j))


def t_plataformas(s):
    st, j, _ = s.req("GET", "/api/plataformas")
    confere(st == 200 and isinstance(j.get("plataformas"), list), "lista de plataformas: %s %s" % (st, j))
    st, a, _ = s.req("POST", "/api/plataformas", {"nome": "  Net   flix  "})
    confere(st == 201 and a["nome"] == "Net flix" and isinstance(a["id"], int), "cadastrar: %s %s" % (st, a))
    st, a, _ = s.req("PUT", "/api/plataformas/%d" % a["id"], {"nome": "Netflix"})
    confere(st == 200 and a["nome"] == "Netflix", "acertar o nome: %s %s" % (st, a))
    nid = a["id"]
    for n in ("netflix", "NETFLIX", " Netflix "):
        st, j, _ = s.req("POST", "/api/plataformas", {"nome": n})
        confere(st == 409 and j.get("erro"), "duplicada %r deveria dar 409 (deu %s)" % (n, st))
    for corpo in ({}, {"nome": ""}, {"nome": "   "}, {"nome": None}, {"nome": 5}, {"nome": ["a"]}, {"nome": "x" * 61}, [], "x", None):
        st, j, _ = s.req("POST", "/api/plataformas", json.dumps(corpo).encode(), ctype="application/json")
        confere(st == 400 and j.get("erro"), "cadastro invalido %r deveria dar 400 (deu %s)" % (corpo, st))
    st, _, _ = s.req("POST", "/api/plataformas", json.dumps({"nome": "Z"}).encode(), ctype="text/plain")
    confere(st == 415, "text/plain no cadastro: %s" % st)
    # uma plataforma serve para qualquer tipo, sem diferenca de caixa; o item guarda a grafia cadastrada
    ids = {}
    for tipo in ("filme", "serie", "jogo", "album", "livro", "audiolivro", "podcast"):
        st, j, _ = s.req("POST", "/api/midias", base(tipo=tipo, titulo="Em " + tipo, plataforma="netflix"))
        confere(st == 201 and j["plataforma"] == "Netflix", "plataforma em %s: %s %s" % (tipo, st, j))
        ids[tipo] = j["id"]
    st, j, _ = s.req("POST", "/api/midias", base(titulo="Fantasma", plataforma="Nao existe"))
    confere(st == 400 and "cadastrada" in j["erro"], "plataforma fora do cadastro: %s %s" % (st, j))
    st, j, _ = s.req("PUT", "/api/midias/%d" % ids["filme"], base(titulo="Em filme", plataforma="Nao existe"))
    confere(st == 400, "editar para plataforma fora do cadastro: %s" % st)
    st, j, _ = s.req("GET", "/api/midias")
    confere([x["plataforma"] for x in j["itens"] if x["id"] == ids["filme"]] == ["Netflix"], "o item nao mudou depois do erro")
    st, j, _ = s.req("PUT", "/api/midias/%d" % ids["jogo"], base(tipo="jogo", titulo="Em jogo"))
    confere(st == 200 and j["plataforma"] is None, "tirar a plataforma: %s" % j)
    st, j, _ = s.req("PUT", "/api/midias/%d" % ids["jogo"], base(tipo="jogo", titulo="Em jogo", plataforma="PC"))
    confere(st == 200 and j["plataforma"] == "PC", "trocar de plataforma: %s" % j)
    # contagem de usos e ordem alfabetica sem diferenca de caixa
    st, a, _ = s.req("POST", "/api/plataformas", {"nome": "abc"})
    st, a, _ = s.req("POST", "/api/plataformas", {"nome": "Ábaco"})
    lista = s.req("GET", "/api/plataformas")[1]["plataformas"]
    nomes = [p["nome"] for p in lista]
    confere(nomes == sorted(nomes, key=str.casefold), "ordem alfabetica: %s" % nomes)
    uso = {p["nome"]: p["usos"] for p in lista}
    confere(uso["Netflix"] == 6 and uso["abc"] == 0, "usos: %s" % uso)
    # renomear acerta os itens; so a caixa tambem vale; nome de outra da 409; inexistente da 404
    st, j, _ = s.req("PUT", "/api/plataformas/%d" % nid, {"nome": "Netflix BR"})
    confere(st == 200 and j["nome"] == "Netflix BR", "renomear: %s %s" % (st, j))
    itens = s.req("GET", "/api/midias")[1]["itens"]
    confere(sorted(x["plataforma"] for x in itens if x["plataforma"] == "Netflix BR") == ["Netflix BR"] * 6 and not [x for x in itens if x["plataforma"] == "Netflix"], "itens acompanham o novo nome")
    st, j, _ = s.req("PUT", "/api/plataformas/%d" % nid, {"nome": "netflix br"})
    confere(st == 200 and j["nome"] == "netflix br", "trocar so a caixa: %s" % st)
    st, j, _ = s.req("PUT", "/api/plataformas/%d" % nid, {"nome": "pc"})
    confere(st == 409, "renomear para o nome de outra: %s" % st)
    st, j, _ = s.req("PUT", "/api/plataformas/%d" % nid, {"nome": ""})
    confere(st == 400, "renomear para vazio: %s" % st)
    st, j, _ = s.req("PUT", "/api/plataformas/999999", {"nome": "Qualquer"})
    confere(st == 404, "renomear inexistente: %s" % st)
    st, j, _ = s.req("PUT", "/api/plataformas/abc", {"nome": "Qualquer"})
    confere(st == 404, "id nao numerico: %s" % st)
    # apagar: em uso nao apaga (e nada muda); sem uso apaga
    antes = s.req("GET", "/api/midias")[1]
    st, j, _ = s.req("DELETE", "/api/plataformas/%d" % nid)
    confere(st == 409 and "6" in j["erro"], "apagar em uso: %s %s" % (st, j))
    confere(s.req("GET", "/api/midias")[1] == antes, "apagar em uso nao pode mexer nos itens")
    abc = [p for p in s.req("GET", "/api/plataformas")[1]["plataformas"] if p["nome"] == "abc"][0]
    st, j, _ = s.req("DELETE", "/api/plataformas/%d" % abc["id"])
    confere(st == 200 and "abc" not in [p["nome"] for p in s.req("GET", "/api/plataformas")[1]["plataformas"]], "apagar sem uso: %s" % st)
    st, j, _ = s.req("DELETE", "/api/plataformas/%d" % abc["id"])
    confere(st == 404, "apagar de novo: %s" % st)
    # itens fora do ar com a plataforma apagada: o cadastro manda
    st, j, _ = s.req("POST", "/api/midias", base(titulo="Depois de apagar", plataforma="abc"))
    confere(st == 400, "plataforma apagada nao vale mais: %s" % st)


def t_migracao(porta):
    """Banco da v1/v2 (sem a coluna ano e sem o cadastro de plataformas) abre sem perder nada."""
    data = tempfile.mkdtemp(prefix="midias-v2-")
    os.makedirs(os.path.join(data, "fotos"))
    c = sqlite3.connect(os.path.join(data, "midias.db"))
    c.execute("CREATE TABLE midias (id INTEGER PRIMARY KEY AUTOINCREMENT, tipo TEXT NOT NULL, titulo TEXT NOT NULL, temporada INTEGER,"
              "criador TEXT, plataforma TEXT, status TEXT NOT NULL, inicio TEXT, fim TEXT, minutos INTEGER,"
              "paginas INTEGER, kavita INTEGER, tamanho TEXT, notas TEXT, foto TEXT, criado TEXT NOT NULL, atualizado TEXT NOT NULL)")
    c.execute("PRAGMA user_version = 1")
    velhos = [("jogo", "PC"), ("jogo", "pc"), ("jogo", "Switch"), ("filme", None), ("jogo", "  Super   Nintendo "), ("jogo", "PC"), ("serie", ""), ("jogo", "switch")]
    for i, (t, p) in enumerate(velhos):
        c.execute("INSERT INTO midias (tipo,titulo,status,plataforma,minutos,tamanho,criado,atualizado) VALUES (?,?,?,?,?,?,?,?)",
                  (t, "Velho %d" % i, "terminado", p, 100 + i, "M", "2026-01-01 00:00:00", "2026-01-01 00:00:00"))
    c.commit()
    c.close()
    bruto = None
    for volta in (1, 2):   # a segunda partida (idempotencia) nao pode duplicar nem mexer em nada
        srv = Srv(data, porta=porta).start()
        try:
            itens = srv.req("GET", "/api/midias")[1]["itens"]
            confere(len(itens) == len(velhos), "migracao v%d: %d itens (esperava %d)" % (volta, len(itens), len(velhos)))
            confere(all(x["ano"] is None and x["nota"] is None and x["revisto"] == 0 for x in itens), "migracao: itens antigos sem ano, sem nota e como experiencia nova")
            por_titulo = {x["titulo"]: x for x in itens}
            confere([por_titulo["Velho %d" % i]["plataforma"] for i in range(len(velhos))] ==
                    ["PC", "PC", "Switch", None, "Super Nintendo", "PC", None, "Switch"], "migracao: plataformas dos itens: %s" % [x["plataforma"] for x in itens])
            confere(all(por_titulo["Velho %d" % i]["minutos"] == 100 + i and por_titulo["Velho %d" % i]["tamanho"] == "M" for i in range(len(velhos))), "migracao: outros campos")
            plats = {p["nome"]: p["usos"] for p in srv.req("GET", "/api/plataformas")[1]["plataformas"]}
            confere(plats == {"PC": 3, "Super Nintendo": 1, "Switch": 2}, "migracao: cadastro de plataformas: %s" % plats)
            if volta == 1:
                bruto = itens
                st, j, _ = srv.req("POST", "/api/midias", base(titulo="Novo", ano=2001, nota=7, revisto=1, plataforma="switch"))
                confere(st == 201 and j["plataforma"] == "Switch" and j["ano"] == 2001 and j["nota"] == 7 and j["revisto"] == 1, "migracao: gravar depois: %s" % j)
                st, j, _ = srv.req("DELETE", "/api/midias/%d" % j["id"])
            else:
                confere(itens == bruto, "migracao: segunda partida mudou os itens")
        finally:
            srv.stop()
        c = sqlite3.connect(os.path.join(data, "midias.db"))
        confere(c.execute("PRAGMA user_version").fetchone()[0] == 4 and c.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "migracao: user_version/integridade")
        c.close()
    # banco que ja e novo e tem plataforma com grafias diferentes e um item sem cadastro: o cadastro e refeito sem apagar nada
    c = sqlite3.connect(os.path.join(data, "midias.db"))
    c.execute("DELETE FROM plataformas")
    c.commit()
    c.close()
    srv = Srv(data, porta=porta).start()
    try:
        plats = {p["nome"]: p["usos"] for p in srv.req("GET", "/api/plataformas")[1]["plataformas"]}
        confere(plats == {"PC": 3, "Super Nintendo": 1, "Switch": 2}, "migracao: cadastro refeito: %s" % plats)
    finally:
        srv.stop()


def t_migracao_v3(porta):
    """Banco da versao anterior (com ano e cadastro de plataformas, sem as colunas nota e revisto) ganha as duas sem perder nada."""
    data = tempfile.mkdtemp(prefix="midias-v3-")
    os.makedirs(os.path.join(data, "fotos"))
    c = sqlite3.connect(os.path.join(data, "midias.db"))
    c.execute("CREATE TABLE midias (id INTEGER PRIMARY KEY AUTOINCREMENT, tipo TEXT NOT NULL, titulo TEXT NOT NULL, temporada INTEGER,"
              "criador TEXT, plataforma TEXT, status TEXT NOT NULL, inicio TEXT, fim TEXT, minutos INTEGER,"
              "paginas INTEGER, kavita INTEGER, tamanho TEXT, notas TEXT, foto TEXT, criado TEXT NOT NULL, atualizado TEXT NOT NULL, ano INTEGER)")
    c.execute("CREATE TABLE plataformas (id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL UNIQUE)")
    c.execute("INSERT INTO plataformas (nome) VALUES ('Netflix'), ('PC'), ('Sem uso')")
    c.execute("PRAGMA user_version = 2")
    for i, (t, p, a) in enumerate([("filme", "Netflix", 1999), ("jogo", "PC", 2015), ("livro", None, None)]):
        c.execute("INSERT INTO midias (tipo,titulo,status,plataforma,ano,notas,minutos,tamanho,criado,atualizado) VALUES (?,?,?,?,?,?,?,?,?,?)",
                  (t, "V3 %d" % i, "terminado", p, a, "obs %d" % i, 100 + i, "M", "2026-01-01 00:00:00", "2026-01-01 00:00:00"))
    c.commit()
    c.close()
    for volta in (1, 2):
        srv = Srv(data, porta=porta).start()
        try:
            itens = srv.req("GET", "/api/midias")[1]["itens"]
            esp = [None, None, None] if volta == 1 else [10, None, None]
            confere(len(itens) == 3 and [x["nota"] for x in itens] == esp, "migracao v3 (volta %d): notas %s (esperava %s)" % (volta, [x["nota"] for x in itens], esp))
            esp_r = [0, 0, 0] if volta == 1 else [1, 0, 0]
            confere([x["revisto"] for x in itens] == esp_r, "migracao v3 (volta %d): revisto %s (esperava %s)" % (volta, [x["revisto"] for x in itens], esp_r))
            confere([x["ano"] for x in itens] == [1999, 2015, None] and [x["plataforma"] for x in itens] == ["Netflix", "PC", None] and
                    [x["notas"] for x in itens] == ["obs 0", "obs 1", "obs 2"], "migracao v3: ano, plataforma e observacoes preservados: %s" % itens)
            plats = {p["nome"]: p["usos"] for p in srv.req("GET", "/api/plataformas")[1]["plataformas"]}
            confere(plats == {"Netflix": 1, "PC": 1, "Sem uso": 0}, "migracao v3: cadastro de plataformas: %s" % plats)
            if volta == 1:
                st, j, _ = srv.req("PUT", "/api/midias/%d" % itens[0]["id"], base(titulo="V3 0", plataforma="Netflix", ano=1999, nota=10, revisto=1, notas="obs 0"))
                confere(st == 200 and j["nota"] == 10 and j["revisto"] == 1, "migracao v3: gravar a nota e o revisto depois: %s" % j)
        finally:
            srv.stop()
        c = sqlite3.connect(os.path.join(data, "midias.db"))
        confere(c.execute("PRAGMA user_version").fetchone()[0] == 4 and c.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "migracao v3: user_version/integridade")
        confere([r[0] for r in c.execute("SELECT nota FROM midias ORDER BY id")] == [10, None, None], "migracao v3: a nota gravada sobrevive ao reinicio")
        confere([r[0] for r in c.execute("SELECT revisto FROM midias ORDER BY id")] == [1, 0, 0], "migracao v3: o revisto gravado sobrevive ao reinicio")
        c.close()


def t_concorrencia(s, img):
    st, a, _ = s.req("POST", "/api/midias", base(titulo="Disputa"))
    ids, erros = [], []

    def cria(n):
        st, j, _ = s.req("POST", "/api/midias", base(titulo="c%d" % n))
        (ids if st == 201 else erros).append(j["id"] if st == 201 else st)

    def foto(n):
        st, j, _ = s.req("POST", "/api/midias/%d/foto" % a["id"], img["jpg"], ctype="image/jpeg")
        if st != 200:
            erros.append(st)

    ths = [threading.Thread(target=cria, args=(n,)) for n in range(40)] + [threading.Thread(target=foto, args=(n,)) for n in range(12)]
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    confere(not erros and len(set(ids)) == 40, "concorrencia: erros=%s ids=%d" % (erros, len(set(ids))))
    fdir = os.path.join(s.data, "fotos")
    confere(len(os.listdir(fdir)) == 1, "12 envios ao mesmo tempo deixaram %d arquivos" % len(os.listdir(fdir)))
    j = [i for i in s.req("GET", "/api/midias")[1]["itens"] if i["id"] == a["id"]][0]
    confere(j["foto"] in os.listdir(fdir), "o banco aponta para o arquivo que existe")
    s.req("DELETE", "/api/midias/%d" % a["id"])


def t_lista_grande(s):
    # 3000 itens: a lista tem de continuar rapida (insere direto no banco para nao demorar)
    import sqlite3
    c = sqlite3.connect(os.path.join(s.data, "midias.db"))
    c.executemany("INSERT INTO midias (tipo,titulo,status,tamanho,criado,atualizado) VALUES ('filme',?, 'terminado','M','2026-01-01 00:00:00','2026-01-01 00:00:00')",
                  [("grande %d" % n,) for n in range(3000)])
    c.commit()
    c.close()
    t = time.time()
    st, j, _ = s.req("GET", "/api/midias")
    dt = time.time() - t
    confere(st == 200 and len(j["itens"]) >= 3000 and dt < 1.5, "lista de 3000 itens: %.2f s" % dt)


def t_backup(s, img):
    import sqlite3
    import zipfile
    hoje = time.strftime("%Y%m%d")
    bdir = os.path.join(s.data, "backups")
    # copia diaria feita na partida (o servidor e o teste usam o mesmo relogio e fuso)
    for _ in range(40):
        if os.path.exists(os.path.join(bdir, "diario-%s.db" % hoje)):
            break
        time.sleep(0.1)
    confere(os.path.exists(os.path.join(bdir, "diario-%s.db" % hoje)), "copia diaria nao foi criada na partida: %s" % os.listdir(bdir))
    st, a, _ = s.req("POST", "/api/midias", base(titulo="Entra no zip", minutos=100))
    st, f, _ = s.req("POST", "/api/midias/%d/foto" % a["id"], img["jpg"], ctype="image/jpeg")
    st, b, h = s.req("GET", "/api/backup.zip", bruto=True)
    confere(st == 200 and h["Content-Type"] == "application/zip" and "attachment" in h["Content-Disposition"] and ("midias-backup-%s.zip" % hoje) in h["Content-Disposition"], "cabecalhos do zip: %s %s" % (st, dict(h)))
    confere(int(h["Content-Length"]) == len(b), "Content-Length do zip")
    confere(h["X-Content-Type-Options"] == "nosniff" and h["Cache-Control"] == "no-store", "cabecalhos de seguranca do zip: %s" % dict(h))
    z = zipfile.ZipFile(io.BytesIO(b))
    confere(z.testzip() is None, "zip corrompido")
    nomes = set(z.namelist())
    confere("midias.db" in nomes and ("fotos/" + f["foto"]) in nomes, "conteudo do zip: %s" % sorted(nomes)[:6])
    confere(z.read("fotos/" + f["foto"]) == img["jpg"], "foto no zip difere")
    tmp = tempfile.mktemp(suffix=".db")
    open(tmp, "wb").write(z.read("midias.db"))
    c = sqlite3.connect(tmp)
    ok_int = c.execute("PRAGMA integrity_check").fetchone()[0]
    n_zip = c.execute("SELECT count(*) FROM midias").fetchone()[0]
    tit = c.execute("SELECT titulo FROM midias WHERE id = ?", (a["id"],)).fetchone()
    c.close()
    os.remove(tmp)
    confere(ok_int == "ok" and n_zip == len(s.req("GET", "/api/midias")[1]["itens"]) and tit and tit[0] == "Entra no zip", "banco dentro do zip: %s %s %s" % (ok_int, n_zip, tit))
    confere([n for n in os.listdir(s.data) if n.startswith(".zip-")] == [], "sobrou arquivo temporario do zip em %s" % os.listdir(s.data))
    st, _, _ = s.req("POST", "/api/backup.zip", b"{}", ctype="application/json")
    confere(st == 404, "POST no zip: %s" % st)
    # zips baixados enquanto se grava: todos validos e com banco integro
    erros = []

    def baixa():
        st, b, _ = s.req("GET", "/api/backup.zip", bruto=True)
        try:
            zz = zipfile.ZipFile(io.BytesIO(b))
            t = tempfile.mktemp(suffix=".db")
            open(t, "wb").write(zz.read("midias.db"))
            r = sqlite3.connect(t).execute("PRAGMA integrity_check").fetchone()[0]
            os.remove(t)
            if st != 200 or zz.testzip() is not None or r != "ok":
                erros.append((st, r))
        except Exception as e:
            erros.append(repr(e))

    def grava(n):
        s.req("POST", "/api/midias", base(titulo="g%d" % n))
    ths = [threading.Thread(target=baixa) for _ in range(6)] + [threading.Thread(target=grava, args=(n,)) for n in range(30)]
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    confere(not erros, "zip durante gravacao: %s" % erros[:3])
    confere([n for n in os.listdir(s.data) if n.startswith(".zip-")] == [], "sobrou temporario do zip apos a concorrencia")
    s.req("DELETE", "/api/midias/%d" % a["id"])


def t_backup_poda():
    """Partida com copias antigas, sobras e arquivos alheios na pasta de backups."""
    import sqlite3
    data = tempfile.mkdtemp(prefix="midias-poda-")
    bdir = os.path.join(data, "backups")
    os.makedirs(bdir)
    os.makedirs(os.path.join(data, "fotos"))
    antigos = ["diario-2025%02d%02d.db" % (m, d) for m in (1, 2, 3) for d in (3, 9, 15, 21, 27)]
    for n in antigos:
        open(os.path.join(bdir, n), "w").write("velho")
    alheios = ["antes-de-atualizar-20260101-000000.db", "leia-me.txt", "diario-abc.db", "diario-20250101.db.bak"]
    for n in alheios:
        open(os.path.join(bdir, n), "w").write("meu")
    open(os.path.join(bdir, "diario-20990101.db.tmp"), "w").write("lixo")
    open(os.path.join(data, ".zip-sobra"), "w").write("lixo")
    s = Srv(data, PORTA + 40).start()
    try:
        hoje = "diario-%s.db" % time.strftime("%Y%m%d")
        for _ in range(40):
            if os.path.exists(os.path.join(bdir, hoje)):
                break
            time.sleep(0.1)
        time.sleep(0.3)
        diarios = sorted(n for n in os.listdir(bdir) if n.startswith("diario-") and n.endswith(".db") and n[7:15].isdigit() and len(n) == 18)
        confere(len(diarios) == 14 and hoje in diarios, "poda: esperava 14 copias diarias incluindo a de hoje, ficaram %d: %s" % (len(diarios), diarios))
        confere(diarios == sorted(antigos + [hoje])[-14:], "poda tirou as erradas: %s" % diarios)
        confere(all(os.path.exists(os.path.join(bdir, n)) and open(os.path.join(bdir, n)).read() == "meu" for n in alheios), "a poda mexeu em arquivo alheio")
        confere(not os.path.exists(os.path.join(bdir, "diario-20990101.db.tmp")) and not os.path.exists(os.path.join(data, ".zip-sobra")), "sobras .tmp/.zip- nao foram limpas")
        c = sqlite3.connect(os.path.join(bdir, hoje))
        confere(c.execute("PRAGMA integrity_check").fetchone()[0] == "ok" and c.execute("SELECT count(*) FROM midias").fetchone()[0] == 0, "copia de hoje invalida")
        c.close()
    finally:
        s.stop()


def t_lixeira(s, img):
    """Apagar manda para a lixeira; restaurar devolve igual; apagar de vez some com registro e foto."""
    fotos, lixo = os.path.join(s.data, "fotos"), os.path.join(s.data, "lixeira")
    lista = lambda: s.req("GET", "/api/midias")[1]["itens"]
    itens = lambda: s.req("GET", "/api/lixeira")[1]["itens"]
    s.req("DELETE", "/api/lixeira")
    st, r, _ = s.req("GET", "/api/lixeira")
    confere(st == 200 and r == {"itens": [], "dias": 30}, "lixeira vazia: %s %s" % (st, r))
    s.req("POST", "/api/plataformas", {"nome": "LixoPlat"})
    cheio = base(tipo="serie", titulo="Vai e volta", temporada=3, ano=2001, criador="Fulana", plataforma="LixoPlat", inicio="2026-01-02",
                 fim="2026-02-03", minutos=500, nota=9, revisto=1, notas="linha 1\nlinha 2", tamanho="P")
    a = s.req("POST", "/api/midias", cheio)[1]
    a = s.req("POST", "/api/midias/%d/foto" % a["id"], img["png"], ctype="image/png")[1]
    b = s.req("POST", "/api/midias", base(titulo="Fica"))[1]
    n = len(lista())
    st, r, _ = s.req("DELETE", "/api/midias/%d" % a["id"])
    confere(st == 200 and r == {"ok": True} and len(lista()) == n - 1 and a["id"] not in [i["id"] for i in lista()], "apagar tira da lista")
    confere(s.req("GET", "/foto/" + a["foto"])[0] == 404 and not os.path.exists(os.path.join(fotos, a["foto"])), "foto sai do endereco normal")
    l = itens()
    confere(len(l) == 1 and {k: v for k, v in l[0].items() if k not in ("excluido", "restam")} == a and l[0]["restam"] == 30 and l[0]["excluido"][:4].isdigit(), "a lixeira guarda tudo igual: %s" % l)
    st, f, h = s.req("GET", "/lixeira/" + a["foto"], bruto=True)
    confere(st == 200 and f == img["png"] and h["Content-Type"] == "image/png", "a lixeira mostra a foto")
    confere("Vai e volta" not in s.req("GET", "/api/export.csv", bruto=True)[1].decode("utf-8"), "a planilha nao traz o que esta na lixeira")
    confere([p["usos"] for p in s.req("GET", "/api/plataformas")[1]["plataformas"] if p["nome"] == "LixoPlat"] == [0], "a lixeira nao conta como uso")
    import zipfile
    z = zipfile.ZipFile(io.BytesIO(s.req("GET", "/api/backup.zip", bruto=True)[1]))
    confere(z.read("lixeira/" + a["foto"]) == img["png"], "o backup leva a foto da lixeira")
    confere(s.req("DELETE", "/api/midias/%d" % a["id"])[0] == 404 and s.req("PUT", "/api/midias/%d" % a["id"], cheio)[0] == 404 and len(itens()) == 1, "o que esta na lixeira nao pode ser editado")
    # renomear a plataforma vale para a lixeira; restaurar devolve o mesmo registro
    pid = [p["id"] for p in s.req("GET", "/api/plataformas")[1]["plataformas"] if p["nome"] == "LixoPlat"][0]
    s.req("PUT", "/api/plataformas/%d" % pid, {"nome": "LixoPlat 2"})
    confere(itens()[0]["plataforma"] == "LixoPlat 2", "renomear a plataforma vale na lixeira")
    confere(s.req("POST", "/api/lixeira/%d/restaurar" % a["id"], b"{}", ctype="text/plain")[0] == 415 and len(itens()) == 1, "restaurar exige json")
    st, r, _ = s.req("POST", "/api/lixeira/%d/restaurar" % a["id"], {})
    confere(st == 200 and r == dict(a, plataforma="LixoPlat 2") and itens() == [] and len(lista()) == n, "restaurar devolve igual: %s %s" % (st, r))
    confere(s.req("GET", "/foto/" + a["foto"], bruto=True)[1] == img["png"] and os.listdir(lixo) == [], "a foto volta para o lugar")
    st, r, _ = s.req("POST", "/api/lixeira/%d/restaurar" % a["id"], {})
    confere(st == 404 and "lixeira" in r["erro"], "restaurar duas vezes: %s" % st)
    # a plataforma foi apagada enquanto o item estava na lixeira: volta junto. Se voltou com outra grafia, vale a de agora
    s.req("DELETE", "/api/midias/%d" % a["id"])
    confere(s.req("DELETE", "/api/plataformas/%d" % pid)[0] == 200, "da para apagar plataforma que so a lixeira usa")
    s.req("POST", "/api/lixeira/%d/restaurar" % a["id"], {})
    confere("LixoPlat 2" in [p["nome"] for p in s.req("GET", "/api/plataformas")[1]["plataformas"]], "a plataforma volta junto com o item")
    s.req("DELETE", "/api/midias/%d" % a["id"])
    pid = [p["id"] for p in s.req("GET", "/api/plataformas")[1]["plataformas"] if p["nome"] == "LixoPlat 2"][0]
    s.req("DELETE", "/api/plataformas/%d" % pid)
    s.req("POST", "/api/plataformas", {"nome": "LIXOPLAT 2"})
    r = s.req("POST", "/api/lixeira/%d/restaurar" % a["id"], {})[1]
    confere(r["plataforma"] == "LIXOPLAT 2", "restaurar usa a grafia cadastrada: %s" % r)
    # numero de item apagado nao e reaproveitado
    s.req("DELETE", "/api/midias/%d" % a["id"])
    c = s.req("POST", "/api/midias", base(titulo="Novo"))[1]
    confere(c["id"] > max(a["id"], b["id"]), "o numero do item na lixeira nao e reaproveitado")
    # ordem (o ultimo excluido primeiro), apagar um de vez, esvaziar
    s.req("DELETE", "/api/midias/%d" % b["id"])
    s.req("DELETE", "/api/midias/%d" % c["id"])
    confere([i["id"] for i in itens()][0] == c["id"] and len(itens()) == 3, "o ultimo excluido vem primeiro: %s" % [i["id"] for i in itens()])
    st, r, _ = s.req("DELETE", "/api/lixeira/%d" % a["id"])
    confere(st == 200 and r == {"apagados": 1} and [i["id"] for i in itens()] == [c["id"], b["id"]] and os.listdir(lixo) == [], "apagar um de vez: %s %s" % (st, r))
    confere(s.req("DELETE", "/api/lixeira/%d" % a["id"])[0] == 404, "apagar de vez duas vezes")
    st, r, _ = s.req("DELETE", "/api/lixeira")
    confere(st == 200 and r == {"apagados": 2} and itens() == [], "esvaziar: %s %s" % (st, r))
    # apagar direto, sem passar pela lixeira (o instalador usa)
    d = s.req("POST", "/api/midias", base(titulo="Direto"))[1]
    d = s.req("POST", "/api/midias/%d/foto" % d["id"], img["jpg"], ctype="image/jpeg")[1]
    st, _, _ = s.req("DELETE", "/api/midias/%d?definitivo=1" % d["id"])
    confere(st == 200 and itens() == [] and s.req("GET", "/foto/" + d["foto"])[0] == 404 and s.req("GET", "/lixeira/" + d["foto"])[0] == 404
            and d["foto"] not in os.listdir(fotos), "definitivo=1 nao passa pela lixeira")
    for i in s.req("GET", "/api/plataformas")[1]["plataformas"]:
        if i["nome"].upper().startswith("LIXOPLAT"):
            s.req("DELETE", "/api/plataformas/%d" % i["id"])


def t_lixeira_partida(porta, img):
    """Na partida: sai de vez o que passou de 30 dias, e foto que ficou na pasta errada (queda de energia no meio) volta ao lugar."""
    data = tempfile.mkdtemp(prefix="midias-lixo-")
    s = Srv(data, porta).start()
    ids = {}
    for nome in ("velho", "novo", "cortado", "voltando"):
        a = s.req("POST", "/api/midias", base(titulo=nome))[1]
        ids[nome] = s.req("POST", "/api/midias/%d/foto" % a["id"], img["jpg"], ctype="image/jpeg")[1]
    for nome in ("velho", "novo", "cortado"):
        s.req("DELETE", "/api/midias/%d" % ids[nome]["id"])
    s.stop()
    c = sqlite3.connect(os.path.join(data, "midias.db"))
    dia = lambda n: time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - n * 86400))
    c.execute("UPDATE lixeira SET excluido = ? WHERE id = ?", (dia(30.1), ids["velho"]["id"]))
    c.execute("UPDATE lixeira SET excluido = ? WHERE id = ?", (dia(29.9), ids["novo"]["id"]))
    c.commit()
    c.close()
    j = os.path.join
    os.rename(j(data, "lixeira", ids["cortado"]["foto"]), j(data, "fotos", ids["cortado"]["foto"]))
    os.rename(j(data, "fotos", ids["voltando"]["foto"]), j(data, "lixeira", ids["voltando"]["foto"]))
    s = Srv(data, porta).start()
    try:
        for _ in range(60):
            if ids["voltando"]["foto"] in os.listdir(j(data, "fotos")) and ids["cortado"]["foto"] in os.listdir(j(data, "lixeira")):
                break
            time.sleep(0.05)
        l = sorted(i["titulo"] for i in s.req("GET", "/api/lixeira")[1]["itens"])
        confere(l == ["cortado", "novo"], "sai so o que passou de 30 dias: %s" % l)
        confere(sorted(os.listdir(j(data, "lixeira"))) == sorted([ids["cortado"]["foto"], ids["novo"]["foto"]]), "fotos da lixeira: %s" % os.listdir(j(data, "lixeira")))
        confere(os.listdir(j(data, "fotos")) == [ids["voltando"]["foto"]], "foto que estava voltando: %s" % os.listdir(j(data, "fotos")))
        r = {i["titulo"]: i["restam"] for i in s.req("GET", "/api/lixeira")[1]["itens"]}
        confere(r == {"cortado": 30, "novo": 1}, "dias que restam: %s" % r)
        # foto sumida nao impede restaurar
        os.remove(j(data, "lixeira", ids["novo"]["foto"]))
        confere(s.req("POST", "/api/lixeira/%d/restaurar" % ids["novo"]["id"], {})[0] == 200, "restaurar sem o arquivo da foto")
    finally:
        s.stop()


def t_app_celular(s):
    st, m, h = s.req("GET", "/manifest.webmanifest")
    confere(st == 200 and h["Content-Type"].startswith("application/manifest+json") and m["name"] == "Mídias" and m["display"] == "standalone", "manifesto: %s" % st)
    vistos = {(i["sizes"], i.get("purpose")) for i in m["icons"]}
    confere({("192x192", None), ("512x512", None), ("512x512", "maskable")} <= vistos, "tamanhos dos icones: %s" % vistos)
    for i in m["icons"]:
        st, b, h = s.req("GET", i["src"], bruto=True)
        lado = [int.from_bytes(b[p:p + 4], "big") for p in (16, 20)]
        confere(st == 200 and h["Content-Type"] == "image/png" and b[:8] == b"\x89PNG\r\n\x1a\n" and "%dx%d" % tuple(lado) == i["sizes"], "icone %s: %s %s" % (i["src"], st, lado))
    st, b, h = s.req("GET", "/icones/icone.svg", bruto=True)
    confere(st == 200 and h["Content-Type"] == "image/svg+xml" and b.startswith(b"<svg"), "icone svg")
    confere(s.req("GET", "/icones/apple-180.png", bruto=True)[0] == 200 and s.req("GET", "/icones/x.png")[0] == 404, "icone da Apple e icone que nao existe")
    st, b, h = s.req("GET", "/sw.js", bruto=True)
    confere(st == 200 and h["Content-Type"].startswith("text/javascript") and h["Cache-Control"] == "no-cache" and b"/api/" not in b and b"/foto" not in b, "sw.js: %s" % st)
    pag = s.req("GET", "/", bruto=True)[1].decode("utf-8")
    confere('rel="manifest" href="/manifest.webmanifest"' in pag and "/icones/apple-180.png" in pag, "a pagina aponta para o manifesto e os icones")


def t_http(porta):
    """Conexao reaproveitada, compressao, 304 e pedidos tortos que nao podem embaralhar o proximo."""
    import gzip
    import http.client
    import socket
    data = tempfile.mkdtemp(prefix="midias-http-")
    s = Srv(data, porta).start()

    def vai(k, m, c, b=None, h=None):
        k.request(m, c, b, h or {})
        r = k.getresponse()
        return r, r.read()
    try:
        for i in range(12):
            s.req("POST", "/api/midias", base(titulo="Item de numero %d" % i))
        k = http.client.HTTPConnection("127.0.0.1", porta, timeout=5)
        r, b = vai(k, "GET", "/api/midias")
        meu = k.sock
        confere(r.version == 11 and meu is not None and r.getheader("Content-Encoding") is None and len(json.loads(b)["itens"]) == 12, "sem pedir, vem sem compressao")
        for c in ("/", "/api/midias", "/api/regua", "/api/export.csv", "/sw.js", "/manifest.webmanifest"):
            puro = vai(k, "GET", c)[1]
            r, z = vai(k, "GET", c, None, {"Accept-Encoding": "gzip, br"})
            if len(puro) > 1000:
                confere(r.getheader("Content-Encoding") == "gzip" and gzip.decompress(z) == puro and len(z) < len(puro) * .7 and "Accept-Encoding" in r.getheader("Vary"), "%s comprimido: %d de %d" % (c, len(z), len(puro)))
            else:
                confere(r.getheader("Content-Encoding") is None and z == puro, "%s pequeno vai como esta" % c)
        for c in ("/", "/api/midias", "/api/plataformas", "/api/regua"):
            r, b = vai(k, "GET", c)
            e = r.getheader("ETag")
            confere(e and r.getheader("Cache-Control") == "no-cache", "%s tem ETag" % c)
            r, b = vai(k, "GET", c, None, {"If-None-Match": e, "Accept-Encoding": "gzip"})
            confere(r.status == 304 and b == b"" and r.getheader("ETag") == e, "%s sem mudanca: 304" % c)
            confere(vai(k, "GET", c, None, {"If-None-Match": 'W/"outro"'})[0].status == 200, "%s com ETag velho: 200" % c)
        e = vai(k, "GET", "/api/midias")[0].getheader("ETag")
        vai(k, "POST", "/api/midias", json.dumps(base(titulo="Mais um")), {"Content-Type": "application/json"})
        r, b = vai(k, "GET", "/api/midias", None, {"If-None-Match": e})
        confere(r.status == 200 and len(json.loads(b)["itens"]) == 13, "mudou a lista: vem inteira")
        confere(k.sock is meu, "tudo na mesma conexao")
        # pedido recusado sem ler o corpo: responde, avisa que fecha, e o corpo nunca vira outro pedido
        r, b = vai(k, "POST", "/api/midias", b"DELETE /api/midias/1 HTTP/1.1\r\nHost: x\r\n\r\n", {"Content-Type": "text/plain"})
        confere(r.status == 415 and r.getheader("Connection") == "close", "recusado sem ler: fecha a conexao")
        r, b = vai(k, "DELETE", "/api/midias/1", b"x" * 50)
        confere(r.status == 200 and r.getheader("Connection") == "close", "corpo que ninguem esperava: fecha")
        for cab in ("Content-Length: -5", "Content-Length: abc", "Transfer-Encoding: chunked"):
            q = socket.create_connection(("127.0.0.1", porta), 5)
            q.sendall(("POST /api/midias HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\n%s\r\n\r\nDELETE /api/midias/2 HTTP/1.1\r\nHost: x\r\n\r\n" % cab).encode())
            tudo = b""
            try:
                while True:
                    p = q.recv(65536)
                    if not p:
                        break
                    tudo += p
            except ConnectionError:
                pass
            q.close()
            confere(tudo.count(b"HTTP/1.1 ") == 1 and b" 41" in tudo[:20], "%s: uma resposta so, de recusa: %r" % (cab, tudo[:40]))
        confere(2 in [i["id"] for i in s.req("GET", "/api/midias")[1]["itens"]], "nada escondido no corpo foi executado")
        # valores tortos sao recusados ou limpos, nunca 500
        st, r, _ = s.req("POST", "/api/midias", b'{"tipo":"filme","titulo":"a\\ud800b","status":"fila"}', ctype="application/json")
        confere(st == 201 and r["titulo"] == "ab", "letra quebrada sai do texto: %s %s" % (st, r))
        confere(s.req("POST", "/api/midias", base(ano="9" * 5000))[0] == 400, "numero gigante recusado")
        # erro de disco vira resposta, nao conexao cortada
        a = s.req("POST", "/api/midias", base(titulo="Disco"))[1]
        os.rename(os.path.join(data, "fotos"), os.path.join(data, "fotos-x"))
        st, r, _ = s.req("POST", "/api/midias/%d/foto" % a["id"], b"\xff\xd8\xff" + b"0" * 50, ctype="image/jpeg")
        os.rename(os.path.join(data, "fotos-x"), os.path.join(data, "fotos"))
        confere(st == 500 and r["erro"] == "Erro interno.", "disco com defeito: %s %s" % (st, r))
    finally:
        s.stop()


def main():
    img = imagens()
    data = tempfile.mkdtemp(prefix="midias-data-")
    s = Srv(data).start()
    try:
        for nome, fn in (("pagina", lambda: t_pagina(s)), ("regua", lambda: t_regua(s)), ("validacao", lambda: t_validacao(s)),
                         ("crud", lambda: t_crud(s)), ("ano", lambda: t_ano(s)), ("nota", lambda: t_nota(s)), ("revisto", lambda: t_revisto(s)), ("plataformas", lambda: t_plataformas(s)),
                         ("migracao", lambda: t_migracao(PORTA + 3)), ("migracao-v3", lambda: t_migracao_v3(PORTA + 3)), ("fotos", lambda: t_fotos(s, img)), ("csv", lambda: t_csv(s)),
                         ("concorrencia", lambda: t_concorrencia(s, img)), ("backup", lambda: t_backup(s, img)),
                         ("backup-poda", t_backup_poda), ("lixeira", lambda: t_lixeira(s, img)),
                         ("lixeira-partida", lambda: t_lixeira_partida(PORTA + 3, img)), ("app-celular", lambda: t_app_celular(s)), ("http", lambda: t_http(PORTA + 4))):
            antes = len(falhas)
            fn()
            print("%-14s %s" % (nome, "ok" if len(falhas) == antes else "FALHOU"), flush=True)
        # persistencia: reinicia com a mesma pasta
        n_antes = len(falhas)
        st, antes, _ = s.req("GET", "/api/midias")
        st, a, _ = s.req("POST", "/api/midias", base(titulo="Sobrevive"))
        st, a, _ = s.req("POST", "/api/midias/%d/foto" % a["id"], img["png"], ctype="image/png")
        antes = s.req("GET", "/api/midias")[1]
        t0 = time.time()
        s.stop()
        confere(s.p.returncode == 0 and time.time() - t0 < 3, "SIGTERM: saiu com %s em %.1f s" % (s.p.returncode, time.time() - t0))
        lixo = os.path.join(data, "fotos", ".tmp-sobra")
        open(lixo, "wb").write(b"lixo")
        s = Srv(data).start()
        depois = s.req("GET", "/api/midias")[1]
        confere(antes == depois, "dados mudaram depois de reiniciar")
        confere(not os.path.exists(lixo), "lixo .tmp- deveria ser limpo na partida")
        foto = [i for i in depois["itens"] if i["titulo"] == "Sobrevive"][0]["foto"]
        confere(s.req("GET", "/foto/" + foto, bruto=True)[1] == img["png"], "foto sobreviveu ao reinicio")
        print("%-14s %s" % ("persistencia", "ok" if len(falhas) == n_antes else "FALHOU"), flush=True)
        antes_n = len(falhas)
        t_lista_grande(s)
        print("%-14s %s" % ("lista-grande", "ok" if len(falhas) == antes_n else "FALHOU"), flush=True)
    finally:
        s.stop()
    # banco estragado: o servidor tem de avisar e sair, nao ficar de pe quebrado
    ruim = tempfile.mkdtemp(prefix="midias-ruim-")
    open(os.path.join(ruim, "midias.db"), "wb").write(b"isto nao e um banco sqlite " * 50)
    s2 = Srv(ruim).start(esperar=False)
    try:
        s2.p.wait(8)
        saida = open(s2.log.name).read()
        confere(s2.p.returncode == 1 and "ERRO" in saida, "banco estragado: codigo %s saida %r" % (s2.p.returncode, saida[:200]))
    except subprocess.TimeoutExpired:
        confere(False, "banco estragado: o servidor ficou de pe")
        s2.stop()
    # pasta de dados que nao da para criar
    s3 = Srv("/proc/nao-da-para-criar/x").start(esperar=False)
    try:
        s3.p.wait(8)
        confere(s3.p.returncode == 1 and "ERRO" in open(s3.log.name).read(), "pasta impossivel: codigo %s" % s3.p.returncode)
    except subprocess.TimeoutExpired:
        confere(False, "pasta impossivel: o servidor ficou de pe")
        s3.stop()
    print("OK servidor" if not falhas else "FALHAS: %d" % len(falhas))
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
