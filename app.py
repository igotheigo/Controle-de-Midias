#!/usr/bin/env python3
"""Registro de midias (filmes, series, jogos, albuns, livros, audiolivros, podcasts). Biblioteca padrao + SQLite.
Dados em DATA (midias.db e fotos/). O limite de cima de cada faixa PERTENCE a faixa ("ate 1h" = XP, 1h exata e XP).
"""
import base64
import csv
import contextlib
import gzip
import hashlib
import io
import json
import math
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
LIXEIRA = os.path.join(DATA, "lixeira")  # fotos do que esta na lixeira
DIAS_LIXEIRA = 30  # depois disso sai de vez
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
    v = "".join(c for c in v if (c >= " " and c != "\x7f" and not "\ud800" <= c <= "\udfff") or (multi and c == "\n"))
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
    if isinstance(v, str) and v.strip().isascii() and v.strip().isdigit() and len(v.strip()) < 10:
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
SAIDA = COLUNAS = ("id",) + CAMPOS + ("foto", "criado", "atualizado")


def agora():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def abre():
    os.makedirs(FOTOS, exist_ok=True)
    os.makedirs(BACKUPS, exist_ok=True)
    os.makedirs(LIXEIRA, exist_ok=True)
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
    """Banco das versoes antigas -> atual: colunas ano, nota e revisto (ja consumi antes), cadastro de plataformas
    (as ja digitadas viram cadastro) e lixeira. Idempotente."""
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
    c.execute("CREATE TABLE IF NOT EXISTS lixeira (id INTEGER PRIMARY KEY, %s, excluido TEXT NOT NULL)" % ", ".join(COLUNAS[1:]))
    c.execute("PRAGMA user_version = 4")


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
                DB.execute("UPDATE lixeira SET plataforma = ? WHERE plataforma = ?", (n, antigo))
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


def leva_foto(nome, de, para):
    """Muda a foto de pasta. Sem a foto nao ha o que fazer: o registro vale mais que ela."""
    if nome:
        try:
            os.replace(os.path.join(de, nome), os.path.join(para, nome))
        except OSError:
            pass


def exclui(i, definitivo=False):
    """Manda para a lixeira (registro e foto). Com definitivo, apaga de vez."""
    with LOCK:
        r = DB.execute("SELECT foto FROM midias WHERE id = ?", (i,)).fetchone()
        if r is None:
            raise Erro("Nao achei esse item.", 404)
        with transacao():
            if not definitivo:
                cs = ",".join(COLUNAS)
                DB.execute("INSERT OR REPLACE INTO lixeira (%s, excluido) SELECT %s, ? FROM midias WHERE id = ?" % (cs, cs),
                           (agora(), i))
            DB.execute("DELETE FROM midias WHERE id = ?", (i,))
        if definitivo:
            if r["foto"]:
                apaga(os.path.join(FOTOS, r["foto"]))
        else:
            leva_foto(r["foto"], FOTOS, LIXEIRA)


def restam(excluido):
    """Dias ate sair de vez. Conta feita aqui: o relogio do container (UTC) nao e o do celular."""
    dias = (time.time() - time.mktime(time.strptime(excluido, "%Y-%m-%d %H:%M:%S"))) / 86400
    return min(DIAS_LIXEIRA, max(0, math.ceil(DIAS_LIXEIRA - dias)))


def lixeira():
    with LOCK:
        return [dict(item(r), excluido=r["excluido"], restam=restam(r["excluido"]))
                for r in DB.execute("SELECT * FROM lixeira ORDER BY excluido DESC, id DESC")]


def restaura(i):
    """Volta da lixeira com o mesmo numero, as mesmas datas e a mesma foto."""
    with LOCK:
        r = DB.execute("SELECT * FROM lixeira WHERE id = ?", (i,)).fetchone()
        if r is None:
            raise Erro("Esse item nao esta mais na lixeira.", 404)
        d = {k: r[k] for k in COLUNAS}
        with transacao():
            if d["plataforma"]:
                nome = acha_plat(d["plataforma"])
                if nome is None:  # a plataforma foi apagada enquanto isso: volta junto
                    DB.execute("INSERT INTO plataformas (nome) VALUES (?)", (d["plataforma"],))
                else:
                    d["plataforma"] = nome
            DB.execute("INSERT INTO midias (%s) VALUES (%s)" % (",".join(COLUNAS), ",".join("?" * len(COLUNAS))),
                       [d[k] for k in COLUNAS])
            DB.execute("DELETE FROM lixeira WHERE id = ?", (i,))
        leva_foto(r["foto"], LIXEIRA, FOTOS)
        return buscar(i)


def esvazia(i=None, antes=None):
    """Apaga de vez: um item (i), o que foi excluido antes de uma data (antes) ou a lixeira toda."""
    onde, v = ("WHERE id = ?", (i,)) if i else ("WHERE excluido < ?", (antes,)) if antes else ("", ())
    with LOCK:
        fotos = [r["foto"] for r in DB.execute("SELECT foto FROM lixeira " + onde, v)]
        if i and not fotos:
            raise Erro("Esse item nao esta mais na lixeira.", 404)
        DB.execute("DELETE FROM lixeira " + onde, v)
        for f in fotos:
            if f:
                apaga(os.path.join(LIXEIRA, f))
    return len(fotos)


def arruma_lixeira():
    """Tira o que passou do prazo e termina mudancas de foto que uma queda de energia cortou no meio."""
    esvazia(antes=time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - DIAS_LIXEIRA * 86400)))
    with LOCK:
        for tabela, certa, outra in (("lixeira", LIXEIRA, FOTOS), ("midias", FOTOS, LIXEIRA)):
            for r in DB.execute("SELECT foto FROM %s WHERE foto IS NOT NULL" % tabela).fetchall():
                if not os.path.exists(os.path.join(certa, r["foto"])):
                    leva_foto(r["foto"], outra, certa)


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
            arruma_lixeira()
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
            for pasta, dentro in ((FOTOS, "fotos/"), (LIXEIRA, "lixeira/")):
                for n in sorted(os.listdir(pasta)):
                    if R_NOME.fullmatch(n):
                        try:
                            z.write(os.path.join(pasta, n), dentro + n)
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
R_LIXO = re.compile(r"^/api/lixeira/([0-9]{1,9})$")
R_VOLTA = re.compile(r"^/api/lixeira/([0-9]{1,9})/restaurar$")
R_ARQ = re.compile(r"^/(foto|lixeira)/([0-9]{1,9}-[0-9a-f]{8}\.(jpg|png|webp))$")
TEXTOS = ("text/", "application/json", "application/manifest+json", "image/svg+xml")  # valem a pena comprimir
MIME = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
CSP = ("default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; "
       "script-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


# ---- app no celular: manifesto, icones e a copia da pagina para abrir sem rede
MANIFESTO = {
    "name": "Mídias", "short_name": "Mídias", "description": "Filmes, séries, jogos, álbuns, livros e podcasts que passaram por aqui.",
    "lang": "pt-BR", "id": "/", "start_url": "/", "scope": "/", "display": "standalone",
    "background_color": "#17171a", "theme_color": "#17171a",
    "icons": [{"src": "/icones/icone-192.png", "sizes": "192x192", "type": "image/png"},
              {"src": "/icones/icone-512.png", "sizes": "512x512", "type": "image/png"},
              {"src": "/icones/mascara-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}],
    "shortcuts": [{"name": "Novo registro", "url": "/#novo"}, {"name": "Resumo", "url": "/#resumo"}],
}
# Rede primeiro; sem rede (ou com ela pendurada), a ultima copia da pagina. Registros e fotos nunca ficam guardados aqui.
SW = """const CASCA = 'midias-casca-1';
const ARQ = ['/', '/manifest.webmanifest', '/icones/icone.svg', '/icones/icone-192.png'];
self.addEventListener('install', (e) => { e.waitUntil(caches.open(CASCA).then((c) => c.addAll(ARQ))); self.skipWaiting(); });
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((k) => Promise.all(k.filter((x) => x !== CASCA).map((x) => caches.delete(x)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', (e) => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin || !ARQ.includes(u.pathname)) return;
  const rede = fetch(e.request).then((r) => {
    if (!r.ok) return r;
    const c = r.clone();
    return caches.open(CASCA).then((k) => k.put(u.pathname, c)).then(() => r, () => r);
  });
  const guardada = () => caches.match(u.pathname);
  // com o Tailscale desligado o pedido nao falha, fica pendurado: depois de 2,5 s vale a copia
  const demora = new Promise((ok) => setTimeout(ok, 2500)).then(guardada).then((r) => r || rede);
  e.waitUntil(rede.catch(() => {}));
  e.respondWith(Promise.race([rede, demora]).catch(() => guardada().then((r) => r || Response.error())));
});
"""
# ICONES: gerados por icones/gerar.py (nao editar a mao)
ICONES = {
    "icone.svg":
        "PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCA1MTIgNTEyIj48cmVjdCB3aWR0aD0iNTEyIiBoZW"
        "lnaHQ9IjUxMiIgcng9IjExMiIgZmlsbD0iIzE3MTcxYSIvPjxnIHRyYW5zZm9ybT0idHJhbnNsYXRlKDI1NiAyNjIpIHNjYWxlKDEuMTIpIj48"
        "cmVjdCB4PSItODgiIHk9Ii0xMzIiIHdpZHRoPSIxNzYiIGhlaWdodD0iMjU2IiByeD0iMjIiIGZpbGw9IiNlMjYwM2EiIHRyYW5zZm9ybT0icm"
        "90YXRlKC0xNyAwIDE1MCkiLz48cmVjdCB4PSItODgiIHk9Ii0xMzIiIHdpZHRoPSIxNzYiIGhlaWdodD0iMjU2IiByeD0iMjIiIGZpbGw9IiMy"
        "Zjg2YzkiIHRyYW5zZm9ybT0icm90YXRlKDE3IDAgMTUwKSIvPjxyZWN0IHg9Ii05OCIgeT0iLTE0NiIgd2lkdGg9IjE5NiIgaGVpZ2h0PSIyOD"
        "QiIHJ4PSIyNCIgZmlsbD0iI2Y2ZjRlZiIvPjxwYXRoIGQ9Ik0wLTYyIDE4LjUwMC0yMS41MDAgNjIuNTAwLTE2LjUwMCAzMCAxMy41MDAgMzgu"
        "NTAwIDU3IDAgMzUuNTAwLTM4LjUwMCA1Ny0zMCAxMy41MDAtNjIuNTAwLTE2LjUwMC0xOC41MDAtMjEuNTAwWiIgZmlsbD0iIzE3MTcxYSIgc3"
        "Ryb2tlPSIjMTcxNzFhIiBzdHJva2Utd2lkdGg9IjEwIiBzdHJva2UtbGluZWpvaW49InJvdW5kIi8+PC9nPjwvc3ZnPg==",
    "icone-192.png":
        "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",
    "icone-512.png":
        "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"
        "AABJRU5ErkJggg==",
    "mascara-512.png":
        "iVBORw0KGgoAAAANSUhEUgAAAgAAAAIACAMAAADDpiTIAAAAkFBMVEX29O/19O/z8evt7Ojn4t3U19fSzMbJurOzs7Gbq7aYk5JOmM9BkMyHho"
        "Uvhsnmfl/leFfleFZ+dnM0f7kreLMoap7iYTviYDrYXDi2UDKLSjhyNyhYV1hPTk9OTk5NNC8lWoQpRV0vOkQmMDs0IyEoJCUhHiAZISoZGRwZ"
        "FxkXFxoXFxkWFxoXFhkWFhoWFhlCvHF4AAAQ0klEQVR42u3da3vauBaGYcopDh5SD4VJgglgm4OrpPD//93OoTvBYIgPMtKyn/fL7uxOM1z1jZ"
        "a8JMstRRqdFn8FACAAIAAgACAAIAAgACAAIAAgACAAIAAgACAAIAAgACAAIAAgACAAIAAgACAAIAAgACAAIAAgACAAIAAgACAAIAAgACAAIAAg"
        "ACAAIAAgACAAIAAgACAAIAAgACAAIAAgACAAIAAgACAAIAAgACAAIAAgACAAIAAgACAAIAAgACAAIAAgACAAIAAgACAAIAAgACAAIAAgACAAIA"
        "AgACAAIAAgACAAIAAgAAAAfwUAIAAgACAAIAAgACAAIAAgACAAIAAgACAAIAAgACAAIAAgACAAIAAgACAAIAAgACAAIAAgACAAIAAgACAAIAAg"
        "ACAAIAAgACAAIAAgACAAKJ/1/MmSzNcAuG7mQ6fXaVmUTs8ZzgFwpavvtCyNMwdA5QmtvfzvBEIAVJtRu2V12iMAVJh40LI+gxgAlc37nZaAOG"
        "sAVFT++y0R6UcAqGT8d1pC4sQAqCDDlpgMAaA/s5agzACgfQLYlQSguwaA5gxaojIAgN5EHVkAOhEAmjwAyBkCpADoSwPQB4DWHlBLXEIANLMH"
        "IKwXIASAIw+AA4AmTwHETAKEAOjKA9ADgL7EbXkA2jEA9LWBWgITAaDJd4FS7gMBAAAAAAAAAAAAAAAAACvzZzWVCGAZvQBAQw9oMX249yQCcO"
        "/GyzAGQJls/MeH+9cIBfCWSbAFQLGs/Mf7vxEMwHYDlgL4vZh+Xn3xAF4ztnZCYCOAzVvZT0Q8gNf8WgYxALKX/doBsLQYtGwt+7UE8G4gAsC5"
        "sv9wfyY1AmDbhKBla9mvMQCrJgQtiwf+GgOwZ0LQMt7m/fbq1xXARzFoNID48sBffwDvBsy2i1t23e81D8BHMYgbB2A1zXz16w/gNcZqgRkAq8"
        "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"
        "AJRpBsoHsAVAmRogHsBYAaBMM1A8gCUASjUDxQOIAKDK7A6XDsDShSC7ARzWAOkA7K0ANgNY1AdAAIByzUDpAGIAlLsRFA5gogBQrhkoHEAAAF"
        "XuuCDhALYAKFkDZAOwuQLYDcCvB4AAAGUXhGQDiACgSh4XJBrAWAGgbDNQNIAlAEo3A0UDiABQekFINIAXAJSuAZIB2F0BbAfgywcQAKD8gpBk"
        "ADEAyjcDBQOYKACUrwGCAQQA0NAMFAxgCwANNUAugLECgIYaIBfAEgA6aoBcABEAlIbjgsQC+KUAoKMZ+K9UAEsAaFkQ+k/g9W9bfDCQKADvxw"
        "V15AHoCGgDigDwfiPYlQegJ6ANKAPA243gjUwAAQCUngWhnzLngFsAaKoB/7XFzQH/EVEBRAB4qwF9KkBzAawk1oBbGRVABID33eFdeQPAWAFA"
        "XzPwJ23A5gJ43x3elzYA2L8QJAbA++7wfwV1Azuu3QcDSQPwsTtcThH4IWMrgCAAH08I3Ui6A5BxEygFwMcTQv/1BU0A7sYvAND+gIiEMeDH7Z"
        "2gAUAKgP+fGPazI2L+dyekCyQHwOeD4v/aPQj86P0j4qFweQDir/OCLJ4J9D5PBRnHAKjs3NCfN1b2hbu3roTToaUCSL5L0vt50+9as0Tc6fV6"
        "t+6diOPh5QL4M73PkIfp4neFhShY/rrLEDnXXxCADAIe/dWfqj/FS7Qc1+j6SwLw2g14uHz1r/U5tsHk0vUPFAAqyurx3MDvb677Sc4bmGwVAK"
        "46CLyWfTOfJUyZEIwDYX+h0gCo34vHa5f97BOCSfiiAFB5Ngt/+viW6fXK/qVisJy8ZRlEscC/TIkACAAIAAgACAAIAAgACAAIAAgACAAIAAgA"
        "CAAIAAgACAAIAAgACAAIAAgACAAIAAgACAAIAABAAEAAQABAAEAAQABAAEAAQABAAEAAQABAAEAAQABAAEAAQABAAEAAQABAAEAAQABAAEAAQA"
        "BAAEAAQABAAEAAQABAAEAAQABAAEAAQABAAEAAQABAAEAAQABAAEAAQABAAEAAQABAAEAAQABAAEAAQABAAEAAQABAAEAAQABAAEAAQABAAEAA"
        "QABAAEAAQABAAEAAQABAAEAAQABAAEAAQABAAEAAQABAAAAAAgACANLM/A8mJ2ZjL9+wZQAAAABJRU5ErkJggg==",
    "apple-180.png":
        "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"
        "rkJggg==",
}
# FIM-ICONES
APP = {"/manifest.webmanifest": ("application/manifest+json; charset=utf-8", json.dumps(MANIFESTO, ensure_ascii=False).encode("utf-8")),
       "/sw.js": ("text/javascript; charset=utf-8", SW.encode("utf-8"))}
for _n, _b in ICONES.items():
    APP["/icones/" + _n] = ("image/svg+xml" if _n.endswith(".svg") else "image/png", base64.b64decode(_b))


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"  # a mesma conexao serve varios pedidos: cada capa deixa de custar uma ida e volta a mais
    disable_nagle_algorithm = True
    wbufsize = 65536  # cabecalho e corpo saem juntos (o servidor esvazia no fim de cada pedido)
    falta = 0  # bytes do pedido que ainda nao li

    def log_message(self, *a):
        pass

    def setup(self):
        super().setup()
        try:
            self.request.settimeout(30)
        except OSError:
            pass

    def descarta(self):
        """Le e joga fora o resto do pedido, para o cliente conseguir ler a resposta. Depois disso a conexao fecha."""
        resto = min(self.falta, 16 * 1024 * 1024)
        while resto > 0:
            lido = self.rfile.read(min(65536, resto))
            if not lido:
                break
            resto -= len(lido)
        self.falta = 0

    def fecha_se_sobrou(self):
        if self.falta > 0 or self.headers.get("Transfer-Encoding"):
            self.descarta()
            self.send_header("Connection", "close")  # tambem faz o servidor encerrar esta conexao

    def enviar(self, code, ctype, body, cache="no-store", extra=()):
        """Texto vai comprimido se o cliente aceita. Com cache no-cache vai um ETag: se nada mudou, a resposta e um 304 vazio."""
        etag = None
        if code == 200 and cache == "no-cache":
            etag = 'W/"%s"' % hashlib.sha256(body).hexdigest()[:20]
            if etag in (self.headers.get("If-None-Match") or ""):
                code, body = 304, b""
        zipa = len(body) > 1000 and ctype.startswith(TEXTOS) and "gzip" in (self.headers.get("Accept-Encoding") or "").lower()
        if zipa:
            body = gzip.compress(body, 5, mtime=0)
        self.respondeu = True
        self.send_response(code)
        self.fecha_se_sobrou()
        if code != 304:
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
        if zipa:
            self.send_header("Content-Encoding", "gzip")
        if ctype.startswith(TEXTOS):
            self.send_header("Vary", "Accept-Encoding")
        if etag:
            self.send_header("ETag", etag)
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def arquivo(self, caminho, ctype, nome):
        self.respondeu = True
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(os.path.getsize(caminho)))
        self.send_header("Content-Disposition", 'attachment; filename="%s"' % nome)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.fecha_se_sobrou()
        self.end_headers()
        with open(caminho, "rb") as f:
            while True:
                b = f.read(65536)
                if not b:
                    break
                self.wfile.write(b)

    def json(self, code, obj, cache="no-store"):
        self.enviar(code, "application/json; charset=utf-8", json.dumps(obj, ensure_ascii=False).encode("utf-8"), cache)

    def corpo(self, limite):
        try:
            n = int(self.headers.get("Content-Length", ""))
        except ValueError:
            raise Erro("Faltou o tamanho do pedido.", 411)
        if n < 1 or n > limite:
            raise Erro("Pedido vazio ou grande demais.", 413)
        b = self.rfile.read(n)
        self.falta = 0
        if len(b) != n:
            self.close_connection = True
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
        u, m = urlparse(self.path), self.command
        p = u.path
        if m == "GET":
            if p == "/":
                with open(os.path.join(HERE, "index.html"), "rb") as f:
                    return self.enviar(200, "text/html; charset=utf-8", f.read(), "no-cache", (("Content-Security-Policy", CSP),))
            if p == "/health":
                return self.enviar(200, "text/plain", b"ok")
            if p == "/api/midias":
                return self.json(200, {"itens": lista()}, "no-cache")
            if p == "/api/plataformas":
                return self.json(200, {"plataformas": plataformas()}, "no-cache")
            if p == "/api/regua":
                return self.json(200, {"tamanhos": TAMANHOS, "regua": REGUA}, "no-cache")
            if p == "/api/lixeira":
                return self.json(200, {"itens": lixeira(), "dias": DIAS_LIXEIRA})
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
                    with open(os.path.join(FOTOS if a.group(1) == "foto" else LIXEIRA, a.group(2)), "rb") as f:
                        b = f.read()
                except OSError:
                    raise Erro("Foto nao encontrada.", 404)
                return self.enviar(200, MIME[a.group(3)], b, cache="public, max-age=31536000, immutable")
            if p in APP:
                tipo, b = APP[p]
                return self.enviar(200, tipo, b, cache="no-cache")
        elif m == "POST" and p == "/api/midias":
            return self.json(201, cria(self.json_corpo()))
        elif m == "POST" and p == "/api/plataformas":
            return self.json(201, cria_plat(self.json_corpo()))
        elif m == "DELETE" and p == "/api/lixeira":
            return self.json(200, {"apagados": esvazia()})
        else:
            a = R_ITEM.match(p)
            if a and m == "PUT":
                return self.json(200, atualiza(int(a.group(1)), self.json_corpo()))
            if a and m == "DELETE":
                exclui(int(a.group(1)), u.query == "definitivo=1")
                return self.json(200, {"ok": True})
            v = R_VOLTA.match(p)
            if v and m == "POST":
                self.json_corpo()
                return self.json(200, restaura(int(v.group(1))))
            x = R_LIXO.match(p)
            if x and m == "DELETE":
                return self.json(200, {"apagados": esvazia(int(x.group(1)))})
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
        self.respondeu = False
        try:
            self.falta = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self.falta = -1
        if self.falta < 0:  # nao da para saber onde o pedido acaba
            self.close_connection = True
        try:
            self.rota()
        except Erro as e:
            try:
                self.json(e.code, {"erro": e.msg})
            except OSError:
                pass
        except (ConnectionError, TimeoutError):  # o cliente foi embora
            self.close_connection = True
        except Exception:
            traceback.print_exc()
            if self.respondeu:  # caiu no meio da resposta: so resta cortar
                self.close_connection = True
                return
            try:
                self.json(500, {"erro": "Erro interno."})
            except OSError:
                pass

    do_GET = do_POST = do_PUT = do_DELETE = despacha


class Servidor(ThreadingHTTPServer):
    request_queue_size = 128
    daemon_threads = True

    def handle_error(self, request, client_address):
        """Celular que troca de rede ou fecha a pagina derruba a conexao: isso nao e erro, nao vai para o log."""
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, client_address)


def main():
    global DB
    try:
        DB = abre()
    except (OSError, sqlite3.Error) as err:
        print("ERRO: nao consegui abrir o banco em %s (%s)" % (DATA, err), flush=True)
        return 1
    srv = Servidor(("0.0.0.0", PORT), H)
    threading.Thread(target=ciclo_backup, daemon=True).start()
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
