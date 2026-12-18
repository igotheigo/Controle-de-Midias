#!/usr/bin/env python3
"""Registro de midias (filmes, series, jogos, albuns, livros, audiolivros, podcasts). Biblioteca padrao + SQLite.
Dados em DATA (midias.db e fotos/). O limite de cima de cada faixa PERTENCE a faixa ("ate 1h" = XP, 1h exata e XP).
"""
import csv
import contextlib
import io
import json
import os
import re
import secrets
import signal
import sqlite3
import sys
import tempfile
import threading
import time
import traceback
import zipfile
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

PORT = int(os.environ.get("PORT", "8000"))
DATA = os.environ.get("DATA", "/data")
HERE = os.path.dirname(os.path.abspath(__file__))
FOTOS = os.path.join(DATA, "fotos")
BACKUPS = os.path.join(DATA, "backups")
MANTER = 14  # copias diarias guardadas
R_NOME = re.compile(r"[0-9]{1,9}-[0-9a-f]{8}\.(jpg|png|webp)")
MAX_FOTO = 4 * 1024 * 1024
MAX_JSON = 20000

TIPOS = ("filme", "serie", "jogo", "album", "livro", "audiolivro", "podcast")
STATUS = ("fila", "andamento", "pausado", "terminado", "abandonado")
TAMANHOS = ("XP", "P", "M", "G", "XG", "XXG")
# Limites de cima (inclusivos) de XP a XG, acima e XXG. Minutos (livro_pag = paginas). Livro: vale o Kavita; sem ele, as paginas.
REGUA = {
    "filme": (60, 90, 120, 150, 180),
    "serie": (120, 300, 540, 840, 1320),
    "jogo": (120, 360, 900, 2400, 6000),
    "album": (20, 35, 55, 90, 210),
    "livro_kavita": (70, 150, 300, 480, 780),
    "livro_pag": (80, 180, 350, 550, 900),
    "audiolivro": (180, 360, 720, 1080, 1800),
}
LOCK = threading.RLock()
DB = None


class Erro(Exception):
    def __init__(self, msg, code=400):
        super().__init__(msg)
        self.msg, self.code = msg, code


def faixa(limites, v):
    for i, lim in enumerate(limites):
        if v <= lim:
            return TAMANHOS[i]
    return TAMANHOS[-1]


def calc_tamanho(tipo, minutos=None, paginas=None, kavita=None):
    if tipo == "livro":
        if kavita and kavita > 0:
            return faixa(REGUA["livro_kavita"], kavita)
        if paginas and paginas > 0:
            return faixa(REGUA["livro_pag"], paginas)
        return None
    lim = REGUA.get(tipo)
    if lim and minutos and minutos > 0:
        return faixa(lim, minutos)
    return None


def texto(v, mx, nome, multi=False):
    if v is None:
        return None
    if not isinstance(v, str):
        raise Erro("%s deve ser texto." % nome)
    v = v.replace("\r\n", "\n").replace("\r", "\n")
    v = "".join(c for c in v if (c >= " " and c != "\x7f") or (multi and c == "\n"))
    v = v.strip() if multi else " ".join(v.split())
    if len(v) > mx:
        raise Erro("%s passou de %d letras." % (nome, mx))
    return v or None


def inteiro(v, nome, mx, mn=0):
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        raise Erro("%s invalido." % nome)
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if isinstance(v, str) and v.strip().isascii() and v.strip().isdigit():
        v = int(v.strip())
    if not isinstance(v, int) or v < 0 or v > mx or 0 < v < mn:
        raise Erro("%s invalido." % nome)
    return v or None


def data(v, nome):
    if v is None or v == "":
        return None
    if not isinstance(v, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", v):
        raise Erro("%s invalida." % nome)
    try:
        d = date.fromisoformat(v)
    except ValueError:
        raise Erro("%s invalida." % nome)
    if not 1900 <= d.year <= 2100:
        raise Erro("%s invalida." % nome)
    return v


def limpa(d):
    if not isinstance(d, dict):
        raise Erro("Pedido invalido.")
    tipo, status = d.get("tipo"), d.get("status")
    if tipo not in TIPOS:
        raise Erro("Tipo invalido.")
    if status not in STATUS:
        raise Erro("Status invalido.")
    titulo = texto(d.get("titulo"), 200, "O titulo")
    if not titulo:
        raise Erro("Falta o titulo.")
    inicio = data(d.get("inicio"), "A data de inicio")
    fim = data(d.get("fim"), "A data de fim")
    if inicio and fim and fim < inicio:
        raise Erro("A data de fim e antes da data de inicio.")
    livro = tipo == "livro"
    r = {
        "tipo": tipo, "titulo": titulo, "status": status, "inicio": inicio, "fim": fim,
        "criador": texto(d.get("criador"), 120, "O criador"),
        "notas": texto(d.get("notas"), 2000, "As notas", True),
        "temporada": inteiro(d.get("temporada"), "A temporada", 999) if tipo == "serie" else None,
        "plataforma": texto(d.get("plataforma"), 60, "A plataforma"),
        "ano": inteiro(d.get("ano"), "O ano", 2100, 1000),
        "nota": inteiro(d.get("nota"), "A nota", 10),
        "revisto": inteiro(d.get("revisto"), "O campo ja consumi antes", 1) or 0,
        "minutos": None if livro else inteiro(d.get("minutos"), "A duracao", 999999),
        "paginas": inteiro(d.get("paginas"), "As paginas", 99999) if livro else None,
        "kavita": inteiro(d.get("kavita"), "O tempo do Kavita", 999999) if livro else None,
    }
    t = d.get("tamanho")
    if t is None or t == "":
        t = calc_tamanho(tipo, r["minutos"], r["paginas"], r["kavita"])
    elif t not in TAMANHOS:
        raise Erro("Tamanho invalido.")
    r["tamanho"] = t
    return r


CAMPOS = ("tipo", "titulo", "temporada", "ano", "criador", "plataforma", "status", "inicio", "fim",
          "minutos", "paginas", "kavita", "tamanho", "nota", "revisto", "notas")
SAIDA = ("id",) + CAMPOS + ("foto", "criado", "atualizado")


def agora():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def abre():
    os.makedirs(FOTOS, exist_ok=True)
    os.makedirs(BACKUPS, exist_ok=True)
    for pasta, pref in ((FOTOS, ".tmp-"), (DATA, ".zip-")):
        for n in os.listdir(pasta):
            if n.startswith(pref):
                apaga(os.path.join(pasta, n))
    for n in os.listdir(BACKUPS):
        if n.endswith(".tmp"):
            apaga(os.path.join(BACKUPS, n))
    c = sqlite3.connect(os.path.join(DATA, "midias.db"), check_same_thread=False, isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute(
        "CREATE TABLE IF NOT EXISTS midias ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, tipo TEXT NOT NULL, titulo TEXT NOT NULL, temporada INTEGER,"
        "criador TEXT, plataforma TEXT, status TEXT NOT NULL, inicio TEXT, fim TEXT, minutos INTEGER,"
        "paginas INTEGER, kavita INTEGER, tamanho TEXT, notas TEXT, foto TEXT,"
        "criado TEXT NOT NULL, atualizado TEXT NOT NULL)")
    c.execute("BEGIN IMMEDIATE")
    try:
        migra(c)
        c.execute("COMMIT")
    except BaseException:
        c.execute("ROLLBACK")
        raise
    return c


def migra(c):
    """Banco das versoes antigas -> atual: colunas ano, nota e revisto (ja consumi antes), cadastro de plataformas (as ja digitadas viram cadastro). Idempotente."""
    cols = [r[1] for r in c.execute("PRAGMA table_info(midias)")]
    for col in ("ano INTEGER", "nota INTEGER", "revisto INTEGER DEFAULT 0"):
        if col.split()[0] not in cols:
            c.execute("ALTER TABLE midias ADD COLUMN " + col)
    c.execute("CREATE TABLE IF NOT EXISTS plataformas (id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL UNIQUE)")
    vistos = {r["nome"].casefold(): r["nome"] for r in c.execute("SELECT nome FROM plataformas")}
    for r in c.execute("SELECT id, plataforma FROM midias WHERE plataforma IS NOT NULL ORDER BY id").fetchall():
        nome = " ".join(r["plataforma"].split())
        canon = vistos.get(nome.casefold()) if nome else None
        if nome and canon is None:
            c.execute("INSERT INTO plataformas (nome) VALUES (?)", (nome,))
            vistos[nome.casefold()] = canon = nome
        if canon != r["plataforma"]:
            c.execute("UPDATE midias SET plataforma = ? WHERE id = ?", (canon, r["id"]))
    c.execute("PRAGMA user_version = 3")


def apaga(caminho):
    try:
        os.remove(caminho)
    except OSError:
        pass


def item(r):
    d = {k: r[k] for k in SAIDA}
    d["sugerido"] = calc_tamanho(r["tipo"], r["minutos"], r["paginas"], r["kavita"])
    return d


def buscar(i):
    r = DB.execute("SELECT * FROM midias WHERE id = ?", (i,)).fetchone()
    if r is None:
        raise Erro("Nao achei esse item.", 404)
    return item(r)


def lista():
    with LOCK:
        return [item(r) for r in DB.execute("SELECT * FROM midias ORDER BY id")]


@contextlib.contextmanager
def transacao():
    DB.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        DB.execute("ROLLBACK")
        raise
    DB.execute("COMMIT")


def acha_plat(nome, fora=None):
    k = nome.casefold()
    for r in DB.execute("SELECT id, nome FROM plataformas"):
        if r["id"] != fora and r["nome"].casefold() == k:
            return r["nome"]


def nome_plat(d):
    n = texto(d.get("nome") if isinstance(d, dict) else None, 60, "O nome da plataforma")
    if not n:
        raise Erro("Falta o nome da plataforma.")
    return n


def uma_plat(i):
    r = DB.execute("SELECT nome FROM plataformas WHERE id = ?", (i,)).fetchone()
    if r is None:
        raise Erro("Nao achei essa plataforma.", 404)
    return r["nome"]


def plataformas():
    with LOCK:
        l = [{"id": r[0], "nome": r[1], "usos": r[2]} for r in DB.execute(
            "SELECT p.id, p.nome, COUNT(m.id) FROM plataformas p LEFT JOIN midias m ON m.plataforma = p.nome GROUP BY p.id")]
    return sorted(l, key=lambda p: p["nome"].casefold())


def cria_plat(d, i=None):
    """Sem i: cadastra. Com i: renomeia (e acerta os itens que usam o nome antigo)."""
    n = nome_plat(d)
    with LOCK:
        antigo = uma_plat(i) if i else None
        if acha_plat(n, i):
            raise Erro("Essa plataforma ja existe.", 409)
        with transacao():
            if i:
                DB.execute("UPDATE plataformas SET nome = ? WHERE id = ?", (n, i))
                DB.execute("UPDATE midias SET plataforma = ? WHERE plataforma = ?", (n, antigo))
            else:
                i = DB.execute("INSERT INTO plataformas (nome) VALUES (?)", (n,)).lastrowid
        return {"id": i, "nome": n}


def exclui_plat(i):
    with LOCK:
        n = DB.execute("SELECT COUNT(*) FROM midias WHERE plataforma = ?", (uma_plat(i),)).fetchone()[0]
        if n:
            raise Erro("Ainda tem %d item(ns) com essa plataforma. Troque antes de apagar." % n, 409)
        DB.execute("DELETE FROM plataformas WHERE id = ?", (i,))


def com_plat(r):
    if r["plataforma"]:
        c = acha_plat(r["plataforma"])
        if c is None:
            raise Erro("Plataforma nao cadastrada.")
        r["plataforma"] = c


def cria(d):
    r = limpa(d)
    with LOCK:
        com_plat(r)
        t = agora()
        cur = DB.execute(
            "INSERT INTO midias (%s, criado, atualizado) VALUES (%s)" % (
                ",".join(CAMPOS), ",".join("?" * (len(CAMPOS) + 2))),
            [r[k] for k in CAMPOS] + [t, t])
        return buscar(cur.lastrowid)


def atualiza(i, d):
    r = limpa(d)
    with LOCK:
        com_plat(r)
        cur = DB.execute(
            "UPDATE midias SET %s, atualizado = ? WHERE id = ?" % ",".join(k + " = ?" for k in CAMPOS),
            [r[k] for k in CAMPOS] + [agora(), i])
        if cur.rowcount == 0:
            raise Erro("Nao achei esse item.", 404)
        return buscar(i)


def exclui(i):
    with LOCK:
        r = DB.execute("SELECT foto FROM midias WHERE id = ?", (i,)).fetchone()
        if r is None:
            raise Erro("Nao achei esse item.", 404)
        DB.execute("DELETE FROM midias WHERE id = ?", (i,))
        if r["foto"]:
            apaga(os.path.join(FOTOS, r["foto"]))


def tipo_foto(b):
    if b[:3] == b"\xff\xd8\xff":
        return "jpg"
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "webp"
    return None


def grava_foto(i, b):
    ext = tipo_foto(b)
    if not ext:
        raise Erro("A foto precisa ser JPG, PNG ou WebP.")
    nome = "%d-%s.%s" % (i, secrets.token_hex(4), ext)
    novo = os.path.join(FOTOS, nome)
    tmp = os.path.join(FOTOS, ".tmp-" + secrets.token_hex(6))
    with LOCK:
        r = DB.execute("SELECT foto FROM midias WHERE id = ?", (i,)).fetchone()
        if r is None:
            raise Erro("Nao achei esse item.", 404)
        try:
            with open(tmp, "wb") as f:
                f.write(b)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, novo)
            DB.execute("UPDATE midias SET foto = ?, atualizado = ? WHERE id = ?", (nome, agora(), i))
        except Exception:
            apaga(tmp)
            apaga(novo)
            raise
        if r["foto"]:
            apaga(os.path.join(FOTOS, r["foto"]))
        return buscar(i)


def tira_foto(i):
    with LOCK:
        r = DB.execute("SELECT foto FROM midias WHERE id = ?", (i,)).fetchone()
        if r is None:
            raise Erro("Nao achei esse item.", 404)
        DB.execute("UPDATE midias SET foto = NULL, atualizado = ? WHERE id = ?", (agora(), i))
        if r["foto"]:
            apaga(os.path.join(FOTOS, r["foto"]))
        return buscar(i)


NOME_TIPO = {"filme": "Filme", "serie": "Série", "jogo": "Jogo", "album": "Álbum", "livro": "Livro",
             "audiolivro": "Audiolivro", "podcast": "Podcast"}
NOME_STATUS = {"fila": "Na fila", "andamento": "Em andamento", "pausado": "Pausado",
               "terminado": "Terminado", "abandonado": "Abandonado"}


def cel(v):
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def exporta_csv():
    sai = io.StringIO()
    w = csv.writer(sai, lineterminator="\r\n")
    w.writerow(["Tipo", "Título", "Temporada", "Ano", "Criador", "Plataforma", "Status", "Início", "Fim",
                "Duração (min)", "Páginas", "Kavita (min)", "Tamanho", "Nota", "Já consumi antes", "Observações"])
    for it in lista():
        w.writerow([cel(x) for x in (
            NOME_TIPO[it["tipo"]], it["titulo"], it["temporada"], it["ano"], it["criador"], it["plataforma"],
            NOME_STATUS[it["status"]], it["inicio"], it["fim"], it["minutos"], it["paginas"],
            it["kavita"], it["tamanho"], it["nota"], "Sim" if it["revisto"] else "Não", it["notas"])])
    return ("\ufeff" + sai.getvalue()).encode("utf-8")


def snapshot(destino):
    """Copia consistente do banco, mesmo com o app em uso."""
    d = sqlite3.connect(destino)
    try:
        with LOCK:
            DB.backup(d)
    finally:
        d.close()


def backup_diario():
    alvo = os.path.join(BACKUPS, "diario-%s.db" % time.strftime("%Y%m%d"))
    if not os.path.exists(alvo):
        snapshot(alvo + ".tmp")
        os.replace(alvo + ".tmp", alvo)
    copias = sorted(n for n in os.listdir(BACKUPS) if re.fullmatch(r"diario-[0-9]{8}\.db", n))
    for n in copias[:-MANTER]:
        apaga(os.path.join(BACKUPS, n))


def ciclo_backup():
    while True:
        try:
            backup_diario()
        except Exception:
            traceback.print_exc()
        time.sleep(3600)


def zip_backup():
    """Zip com o banco (copia consistente) e as fotos; devolve o caminho do arquivo temporario."""
    fd, caminho = tempfile.mkstemp(prefix=".zip-", dir=DATA)
    os.close(fd)
    snap = caminho + ".db"
    try:
        snapshot(snap)
        with zipfile.ZipFile(caminho, "w", zipfile.ZIP_STORED) as z:
            z.write(snap, "midias.db")
            for n in sorted(os.listdir(FOTOS)):
                if R_NOME.fullmatch(n):
                    try:
                        z.write(os.path.join(FOTOS, n), "fotos/" + n)
                    except OSError:
                        pass
    except Exception:
        apaga(caminho)
        raise
    finally:
        apaga(snap)
    return caminho


R_ITEM = re.compile(r"^/api/midias/([0-9]{1,9})$")
R_PLAT = re.compile(r"^/api/plataformas/([0-9]{1,9})$")
R_FOTO = re.compile(r"^/api/midias/([0-9]{1,9})/foto$")
R_ARQ = re.compile(r"^/foto/([0-9]{1,9}-[0-9a-f]{8}\.(jpg|png|webp))$")
MIME = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
CSP = ("default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; "
       "script-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, *a):
        pass

    def setup(self):
        super().setup()
        try:
            self.request.settimeout(30)
        except OSError:
            pass

    def enviar(self, code, ctype, body, cache="no-store", extra=()):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def arquivo(self, caminho, ctype, nome):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(os.path.getsize(caminho)))
        self.send_header("Content-Disposition", 'attachment; filename="%s"' % nome)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        with open(caminho, "rb") as f:
            while True:
                b = f.read(65536)
                if not b:
                    break
                self.wfile.write(b)

    def json(self, code, obj):
        self.enviar(code, "application/json; charset=utf-8", json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def corpo(self, limite):
        try:
            n = int(self.headers.get("Content-Length", ""))
        except ValueError:
            raise Erro("Faltou o tamanho do pedido.", 411)
        if n < 1 or n > limite:
            resto = min(n, 16 * 1024 * 1024)  # descarta o corpo para o cliente ler a resposta
            while resto > 0:
                lido = self.rfile.read(min(65536, resto))
                if not lido:
                    break
                resto -= len(lido)
            raise Erro("Pedido vazio ou grande demais.", 413)
        b = self.rfile.read(n)
        if len(b) != n:
            raise Erro("Pedido incompleto.")
        return b

    def tipo_corpo(self):
        return (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()

    def json_corpo(self):
        if self.tipo_corpo() != "application/json":
            raise Erro("O pedido precisa ser application/json.", 415)
        try:
            return json.loads(self.corpo(MAX_JSON).decode("utf-8"))
        except (ValueError, RecursionError):
            raise Erro("JSON invalido.")

    def rota(self):
        p, m = urlparse(self.path).path, self.command
        if m == "GET":
            if p == "/":
                with open(os.path.join(HERE, "index.html"), "rb") as f:
                    return self.enviar(200, "text/html; charset=utf-8", f.read(), extra=(("Content-Security-Policy", CSP),))
            if p == "/health":
                return self.enviar(200, "text/plain", b"ok")
            if p == "/api/midias":
                return self.json(200, {"itens": lista()})
            if p == "/api/plataformas":
                return self.json(200, {"plataformas": plataformas()})
            if p == "/api/regua":
                return self.json(200, {"tamanhos": TAMANHOS, "regua": REGUA})
            if p == "/api/export.csv":
                return self.enviar(200, "text/csv; charset=utf-8", exporta_csv(), extra=(
                    ("Content-Disposition", 'attachment; filename="midias-%s.csv"' % time.strftime("%Y%m%d")),))
            if p == "/api/backup.zip":
                caminho = zip_backup()
                try:
                    return self.arquivo(caminho, "application/zip", "midias-backup-%s.zip" % time.strftime("%Y%m%d"))
                finally:
                    apaga(caminho)
            a = R_ARQ.match(p)
            if a:
                try:
                    with open(os.path.join(FOTOS, a.group(1)), "rb") as f:
                        b = f.read()
                except OSError:
                    raise Erro("Foto nao encontrada.", 404)
                return self.enviar(200, MIME[a.group(2)], b, cache="public, max-age=31536000, immutable")
        elif m == "POST" and p == "/api/midias":
            return self.json(201, cria(self.json_corpo()))
        elif m == "POST" and p == "/api/plataformas":
            return self.json(201, cria_plat(self.json_corpo()))
        else:
            a = R_ITEM.match(p)
            if a and m == "PUT":
                return self.json(200, atualiza(int(a.group(1)), self.json_corpo()))
            if a and m == "DELETE":
                exclui(int(a.group(1)))
                return self.json(200, {"ok": True})
            b = R_PLAT.match(p)
            if b and m == "PUT":
                return self.json(200, cria_plat(self.json_corpo(), int(b.group(1))))
            if b and m == "DELETE":
                exclui_plat(int(b.group(1)))
                return self.json(200, {"ok": True})
            f = R_FOTO.match(p)
            if f and m == "POST":
                if self.tipo_corpo() not in MIME.values():
                    raise Erro("A foto precisa ser enviada como image/jpeg, image/png ou image/webp.", 415)
                return self.json(200, grava_foto(int(f.group(1)), self.corpo(MAX_FOTO)))
            if f and m == "DELETE":
                return self.json(200, tira_foto(int(f.group(1))))
        raise Erro("Nao encontrado.", 404)

    def despacha(self):
        try:
            self.rota()
        except Erro as e:
            try:
                self.json(e.code, {"erro": e.msg})
            except OSError:
                pass
        except OSError:
            pass
        except Exception:
            traceback.print_exc()
            try:
                self.json(500, {"erro": "Erro interno."})
            except OSError:
                pass

    do_GET = do_POST = do_PUT = do_DELETE = despacha


def main():
    global DB
    try:
        DB = abre()
    except (OSError, sqlite3.Error) as err:
        print("ERRO: nao consegui abrir o banco em %s (%s)" % (DATA, err), flush=True)
        return 1
    ThreadingHTTPServer.request_queue_size = 128
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), H)
    threading.Thread(target=ciclo_backup, daemon=True).start()
    srv.daemon_threads = True
    signal.signal(signal.SIGTERM, lambda *a: threading.Thread(target=srv.shutdown).start())
    print("Midias no ar na porta %d" % PORT, flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    DB.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

FIM = "FIM-DO-APP-MIDIAS"
