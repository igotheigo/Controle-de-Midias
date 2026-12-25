"""Bateria do bloco colavel (instala, atualiza e migra). O bloco baixa o pacote do GitHub: aqui o curl de mentira serve o
pacote (FAKE_PKG) para a URL do GitHub. Cola o bloco num bash interativo (pty), digitado e
colado, LF e CR, com docker/curl/ip/ss/sleep/cp de mentira. O docker falso guarda as "imagens" (codigo de cada
build) e SOBE o app.py de verdade (python local) a partir da imagem do compose.yaml, entao instalar, atualizar,
migrar e desfazer sao conferidos de ponta a ponta, com banco e fotos de verdade. O compose.yaml que o bloco gera
passa pelo `docker compose config` de verdade (sem daemon).

Uso: python3 test_bloco.py [bloco.txt [pacote.tar.xz]]   (sem argumentos: ../midias-bloco.txt e o pacote gerado agora)
Saida 0 = tudo passou. BLOCO_CENARIOS=nome1,nome2 roda so esses. BLOCO_PARAR=1 para no primeiro que falhar.
FAKE_OFF=N desloca as portas do app (para rodar varias baterias em paralelo).
"""
import base64
import fnmatch
import lzma
import hashlib
import importlib.util
import io
import json
import os
import pty
import re
import select
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.path.join(AQUI, ".."))
DIR = "/opt/midias"
DADOS = "/opt/midias-dados"
IP = "100.80.17.50"
PY = shutil.which("python3")
REAL_PATH = os.environ.get("PATH", "")
REAL_DOCKER = shutil.which("docker")
OFF = int(os.environ.get("FAKE_OFF", "0"))

_a = sys.argv
sys.argv = ["x", os.devnull]
_spec = importlib.util.spec_from_file_location("mb", os.path.join(RAIZ, "make_block.py"))
MB = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(MB)
sys.argv = _a

FERRAMENTAS = ["bash", "sh", "tar", "xz", "base64", "mktemp", "grep", "head", "tail", "wc", "ls", "cat", "cmp",
               "mkdir", "env", "date", "tr", "true", "false", "dirname", "basename", "printf", "sha256sum", "cut", "mv"]

GUARDA = '''
def _stdin_ruim():
    import stat
    try:
        st = os.fstat(0)
        dn = os.stat("/dev/null")
        return not (stat.S_ISCHR(st.st_mode) and st.st_rdev == dn.st_rdev)
    except OSError:
        return True
'''

DOCKER = '''#!@PY@
import os, re, shutil, signal, sqlite3, subprocess, sys, time
''' + GUARDA + r'''
S = os.environ["FAKE_STATE"]
OFF = int(os.environ.get("FAKE_OFF", "0"))
E = os.environ.get
args = sys.argv[1:]
def rd(n):
    try:
        return open(os.path.join(S, n)).read()
    except OSError:
        return ""
def wr(n, t, mode="w"):
    with open(os.path.join(S, n), mode) as f:
        f.write(t)
def tags(n):
    return E(n, "").split()
wr("calls.log", " ".join(args) + "\n", "a")
if _stdin_ruim() and not E("FAKE_NO_GUARD"):
    wr("stdin_tty.log", " ".join(args) + "\n", "a")
    sys.stdin.buffer.read()
def alive():
    try:
        pid = int(rd("pid") or 0)
        if pid <= 0:
            return False
        os.kill(pid, 0)
        with open("/proc/%d/stat" % pid) as f:
            return f.read().split(")")[1].split()[0] != "Z"
    except (OSError, ValueError):
        return False
def mata():
    try:
        pid = int(rd("pid") or 0)
        if pid > 0:
            os.kill(pid, signal.SIGKILL)
    except (OSError, ValueError):
        pass
    for _ in range(100):
        if not alive():
            break
        time.sleep(0.05)
    wr("pid", "")
if args[:2] == ["ps", "-a"]:
    sys.stdout.write(rd("names.txt"))
elif args and args[0] == "build":
    if E("FAKE_BUILD_FAIL"):
        print("Step 3/6 : COPY app.py index.html /app/\nERROR: failed to solve"); sys.exit(1)
    d = args[-1]
    tag = args[args.index("-t") + 1]
    for f in ("Dockerfile", "app.py", "index.html"):
        if not os.path.isfile(os.path.join(d, f)):
            print("falta " + f); sys.exit(1)
    dest = os.path.join(S, "images", tag)
    shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(dest)
    for f in ("app.py", "index.html"):
        shutil.copy(os.path.join(d, f), dest)
elif args[:2] == ["compose", "up"]:
    txt = open("compose.yaml").read()
    img = re.search(r"image: (\S+)", txt).group(1)
    if img in tags("FAKE_UP_FAIL"):
        print("Error response from daemon: port is already allocated"); sys.exit(1)
    if not os.path.isdir(os.path.join(S, "images", img)):
        print("pull access denied for " + img); sys.exit(1)
    m = re.search(r'"100\.80\.17\.50:(\d+):8000"', txt)
    v = re.search(r"- (\S+):/data", txt)
    if not m or not v:
        print("compose sem porta ou volume"); sys.exit(1)
    dados = v.group(1)
    if not os.path.isabs(dados):
        dados = os.path.normpath(os.path.join(os.getcwd(), dados))
    mata()
    wr("tag", img)
    wr("names.txt", "midias\n")
    if img in tags("FAKE_APP_CRASH"):
        sys.exit(0)
    if img in tags("FAKE_DB_WIPE") and os.path.exists(os.path.join(dados, "midias.db")):
        c = sqlite3.connect(os.path.join(dados, "midias.db"))
        c.execute("DELETE FROM midias")
        c.commit()
        c.close()
    env = dict(os.environ, PORT=str(int(m.group(1)) + OFF), DATA=dados)
    env["PATH"] = os.environ.get("FAKE_APP_PATH", "")
    log = open(os.path.join(S, "app.log"), "w")
    p = subprocess.Popen([os.environ["FAKE_PY"], "-I", os.path.join(S, "images", img, "app.py")], env=env,
                         stdout=log, stderr=subprocess.STDOUT, start_new_session=True, stdin=subprocess.DEVNULL)
    wr("pid", str(p.pid))
elif args[:2] == ["compose", "stop"]:
    if E("FAKE_STOP_FAIL"):
        print("error stopping"); sys.exit(1)
    mata()
elif args[:2] == ["compose", "down"]:
    if not E("FAKE_DOWN_FAIL"):
        mata()
        wr("names.txt", "")
elif args[:2] == ["rm", "-f"]:
    mata()
    wr("names.txt", "")
elif args[:2] == ["image", "rm"]:
    shutil.rmtree(os.path.join(S, "images", args[2]), ignore_errors=True)
elif args and args[0] == "inspect":
    print("running" if alive() else "exited")
elif args and args[0] == "logs":
    sys.stdout.write("".join(rd("app.log").splitlines(True)[-15:]))
'''

CURL = '''#!@PY@
import os, re, subprocess, sys
''' + GUARDA + r'''
OFF = int(os.environ.get("FAKE_OFF", "0"))
a = [re.sub(r"100\.80\.17\.50:(\d+)", lambda m: "127.0.0.1:%d" % (int(m.group(1)) + OFF), x) for x in sys.argv[1:]]
if _stdin_ruim() and not os.environ.get("FAKE_NO_GUARD"):
    open(os.path.join(os.environ["FAKE_STATE"], "stdin_tty.log"), "a").write("curl " + " ".join(sys.argv[1:]) + "\n")
    sys.stdin.buffer.read()
url = a[-1]
if url.startswith("https://raw.githubusercontent.com/"):
    E = os.environ.get
    open(os.path.join(E("FAKE_STATE"), "downloads.log"), "a").write(url + "\n")
    if E("FAKE_DL_FAIL"):
        sys.exit(6)
    tem_f = any(x.startswith("-") and not x.startswith("--") and "f" in x for x in a)
    if E("FAKE_DL_404"):
        if tem_f:
            sys.stderr.write("curl: (22) The requested URL returned error: 404\n")
            sys.exit(22)
        corpo = b"<html>404: Not Found</html>"
    else:
        corpo = open(E("FAKE_PKG"), "rb").read()
        if E("FAKE_DL_TRUNC"):
            corpo = corpo[:len(corpo) // 2]
        if E("FAKE_DL_FLIP"):
            corpo = corpo[:100] + bytes([corpo[100] ^ 1]) + corpo[101:]
    if "-o" in a:
        open(a[a.index("-o") + 1], "wb").write(corpo)
    else:
        sys.stdout.buffer.write(corpo)
    sys.exit(0)
met = a[a.index("-X") + 1] if "-X" in a else "GET"
path = re.sub(r"^http://[^/]+", "", url)
E = os.environ.get
S = E("FAKE_STATE")
def diz(t):
    sys.stdout.write(t); sys.exit(0)
try:
    atual = open(os.path.join(S, "tag")).read()
except OSError:
    atual = ""
if not E("FAKE_ONLY") or E("FAKE_ONLY") == atual:   # as falhas valem so para a versao nova
    if E("FAKE_HEALTH_BAD") and path == "/health": diz("500")
    if E("FAKE_API_BAD") and path == "/api/regua":
        diz({"2": '{"tamanhos": ["XP", "XXG"]}', "3": '{"regua": {"livro_kavita": [70]}}'}.get(E("FAKE_API_BAD"), '{"erro": "x"}'))
    if E("FAKE_HTML_BAD") and path == "/": diz("<html>cortado")
    if E("FAKE_PLAT_BAD") and path == "/api/plataformas": diz('{"erro": "Nao encontrado."}')
    if E("FAKE_POST_BAD") and met == "POST" and path == "/api/midias": diz('{"erro": "Erro interno."}')
    if E("FAKE_PHOTO_BAD") and met == "POST" and path.endswith("/foto"): diz('{"erro": "A foto precisa ser JPG, PNG ou WebP."}')
    if E("FAKE_PHOTOREAD_BAD") and met == "GET" and path.startswith("/foto/"): diz("404")
    if E("FAKE_DELETE_BAD") and met == "DELETE": diz("500")
    if E("FAKE_PHOTO_STAYS") and met == "GET" and path.startswith("/foto/") and os.path.exists(os.path.join(S, "deletou")): diz("200")
    if E("FAKE_PHOTO_STAYS") and met == "DELETE": open(os.path.join(S, "deletou"), "w").write("1")
    if E("FAKE_COUNT_BAD") and met == "GET" and path == "/api/midias": diz('{"itens": [{"id": 1}]}')
    if E("FAKE_LEFTOVER") and met == "DELETE": open(os.path.join(S, "left"), "w").write("1")
    if E("FAKE_LEFTOVER") and met == "GET" and path == "/api/midias" and os.path.exists(os.path.join(S, "left")):
        r = subprocess.run([E("FAKE_REAL_CURL")] + a, capture_output=True, text=True)
        diz(r.stdout.replace('"itens": [', '"itens": [{"id": 99999}, ', 1))
os.execv(E("FAKE_REAL_CURL"), ["curl"] + a)
'''

IPF = '''#!@PY@
import os, sys
if os.environ.get("FAKE_NO_TS"):
    sys.exit(1)
print("4: tailscale0    inet 100.80.17.50/32 scope global tailscale0")
'''

SS = '''#!@PY@
import os
for p in os.environ.get("FAKE_BUSY", "").split():
    print("LISTEN 0      4096     100.80.17.50:%s     0.0.0.0:*" % p)
'''

SLEEP = '''#!@PY@
import sys, time
time.sleep(min(float(sys.argv[1]), 0.2))
'''

SED = '''#!@PY@
import os, sys
a = sys.argv[1:]
if os.environ.get("FAKE_SED_BAD") and len(a) == 2 and a[0].startswith("s/@PORTA@/"):
    sys.stdout.write(open(a[1]).read())   # "esquece" de trocar a porta e diz que deu certo
    sys.exit(0)
os.execv(os.environ["FAKE_REAL_SED"], ["sed"] + a)
'''

CP = '''#!@PY@
import fnmatch, os, subprocess, sys
E = os.environ.get
a = sys.argv[1:]
rest = [x for x in a if not x.startswith("-")]
dest, srcs = rest[-1], rest[:-1]
for pad in E("FAKE_CP_FAIL_DEST", "").split():
    if fnmatch.fnmatch(dest, pad):
        sys.exit(1)
r = subprocess.run([E("FAKE_REAL_CP")] + a)
if r.returncode:
    sys.exit(r.returncode)
if "-a" in a:
    if E("FAKE_CP_CORRUPT_FILE") and os.path.exists(E("FAKE_CP_CORRUPT_FILE")):
        open(E("FAKE_CP_CORRUPT_FILE"), "ab").write(b"x")
    if E("FAKE_CP_DROP_FILE"):
        import glob
        for f in glob.glob(E("FAKE_CP_DROP_FILE")):
            os.remove(f)
alvo = E("FAKE_CP_CORRUPT")
if alvo:
    for s in srcs:
        if os.path.basename(s) == alvo and "/antigo/" not in s and "/backups/" not in s and "/opt/midias/" not in s:
            d = os.path.join(dest, os.path.basename(s)) if os.path.isdir(dest) else dest
            open(d, "ab").write(b"x")
'''


# ---------------------------------------------------------------- fontes e versoes
_FONTES = MB.fontes()


def fonte(n):
    return _FONTES[n]


def vers(arq):
    h = hashlib.sha256()
    for n in ("Dockerfile", "app.py", "index.html"):
        h.update(arq[n])
    return h.hexdigest()[:8]


FONTES = {n: fonte(n) for n in ("Dockerfile", "app.py", "index.html", "instalar.sh")}
V = vers(FONTES)
TAG = "midias:" + V
ANT = dict(FONTES)
ANT["app.py"] = FONTES["app.py"] + b"# versao antiga\n"
VANT = vers(ANT)
TAGANT = "midias:" + VANT
assert V != VANT
DESFAZER = "cd /opt/midias && docker compose down && cd / && rm -rf /opt/midias && docker image rm " + TAG
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")


class Bl(str):
    """Texto do bloco + o que o curl de mentira serve quando o bloco baixa o pacote (.servido)."""
    servido = None


BASE = None   # o bloco que esta sendo testado (main); os blocos dos cenarios so trocam o hash dele


def bloco_para(arq, servido=None):
    """O bloco em teste, com o hash do pacote feito com `arq`; o curl serve esse pacote (ou `servido`, se for diferente)."""
    gz = MB.empacota(arq)
    antigo = re.search(r"(?m)^HASH=([0-9a-f]{64})$", BASE).group(1)
    b = Bl(BASE.replace(antigo, hashlib.sha256(gz).hexdigest()))
    b.servido = gz if servido is None else servido
    return b


def com_servido(txt, bloco):
    b = Bl(txt)
    b.servido = bloco.servido
    return b


# ---------------------------------------------------------------- cenarios e execucao
class Cenario:
    def __init__(self, nome, bloco, modo="colado", fim="LF", env=None, sem=(), pre=None, check=None):
        self.nome, self.bloco, self.modo, self.fim = nome, bloco, modo, fim
        self.env, self.sem, self.pre, self.check = env or {}, sem, pre, check
        self.servido = getattr(bloco, "servido", None)


def monta_bin(raiz, sem):
    b = os.path.join(raiz, "bin")
    os.makedirs(b)
    for nome in FERRAMENTAS:
        if nome in sem:
            continue
        real = shutil.which(nome, path="/usr/bin:/bin:/usr/local/bin")
        if real:
            os.symlink(real, os.path.join(b, nome))
    os.symlink("/usr/bin/rm" if os.path.exists("/usr/bin/rm") else "/bin/rm", os.path.join(b, "rm"))
    for nome, src in (("docker", DOCKER), ("curl", CURL), ("ip", IPF), ("ss", SS), ("sleep", SLEEP), ("cp", CP), ("sed", SED)):
        if nome in sem:
            continue
        p = os.path.join(b, nome)
        with open(p, "w") as f:
            f.write(src.replace("@PY@", PY))
        os.chmod(p, 0o755)
    return b


def limpa_opt():
    for p in (DIR, DADOS):
        if os.path.exists(p):
            shutil.rmtree(p)


def roda(c, reuso=None):
    """Roda um cenario num bash interativo. reuso = est de uma rodada anterior (mesmo /opt e mesmo docker falso)."""
    if reuso:
        raiz = reuso["raiz"]
        shutil.rmtree(os.path.join(raiz, "bin"))
        for f in os.listdir(os.path.join(raiz, "state")):
            if f in ("calls.log", "stdin_tty.log"):
                os.remove(os.path.join(raiz, "state", f))
    else:
        raiz = tempfile.mkdtemp(prefix="blocotest-")
        limpa_opt()
        os.makedirs(os.path.join(raiz, "state"))
        os.makedirs(os.path.join(raiz, "tmp"))
    state, tmpd = os.path.join(raiz, "state"), os.path.join(raiz, "tmp")
    pkg = os.path.join(raiz, "pkg.bin")
    open(pkg, "wb").write(c.servido or b"")
    bin_ = monta_bin(raiz, c.sem)
    if c.pre:
        c.pre(state)
    env = {"PATH": bin_, "HOME": raiz, "TERM": "xterm", "PS1": "$ ", "PS2": "", "TMPDIR": tmpd,
           "FAKE_STATE": state, "FAKE_PY": PY, "FAKE_REAL_CURL": shutil.which("curl"), "FAKE_REAL_CP": shutil.which("cp"), "FAKE_REAL_SED": shutil.which("sed"),
           "FAKE_PKG": pkg, "FAKE_OFF": str(OFF), "FAKE_APP_PATH": REAL_PATH, "FAKE_ONLY": TAG, "LANG": "C.UTF-8"}
    env.update(c.env)
    pid, fd = pty.fork()
    if pid == 0:
        os.execve(shutil.which("bash"), ["bash", "--norc", "--noprofile", "-i"], env)
    out = bytearray()

    def le(t):
        fim = time.time() + t
        while time.time() < fim:
            r, _, _ = select.select([fd], [], [], 0.1)
            if r:
                try:
                    d = os.read(fd, 65536)
                except OSError:
                    return False
                if not d:
                    return False
                out.extend(d)
            else:
                break
        return True

    le(0.5)
    nl = "\n" if c.fim == "LF" else "\r"
    if c.modo == "colado":
        os.write(fd, b"\x1b[200~" + c.bloco.replace("\n", nl).encode() + b"\x1b[201~" + b"\r")
    else:  # digitado: linha a linha, como quem digita
        for ln in c.bloco.split("\n")[:-1]:
            os.write(fd, ln.encode() + (b"\r" if c.fim == "CR" else b"\n"))
            le(0.004)
    time.sleep(0.2)
    os.write(fd, b"echo RC=$?; echo FIMTESTE$((40+2)); echo VIVO-$$\r")
    fim = time.time() + 150
    ok = False
    while time.time() < fim:
        le(0.3)
        if re.search(rb"(?m)^VIVO-\d+", out):
            ok = True
            break
    os.write(fd, b"exit\r")
    le(0.5)
    try:
        os.kill(pid, signal.SIGKILL)
    except OSError:
        pass
    try:
        os.waitpid(pid, 0)
    except OSError:
        pass
    saida = out.decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n")
    est = {"saida": saida, "chegou_fim": ok, "raiz": raiz, "state": state, "tmp_sobras": os.listdir(tmpd)}
    # arquivos de trabalho que, sem o TMP certo, cairiam na raiz do sistema
    est["lixo_raiz"] = [p for p in ("/compose.yaml", "/build.log", "/t.png") if os.path.exists(p)]
    for p in est["lixo_raiz"]:
        os.remove(p)

    def le_arq(n, padrao=""):
        try:
            return open(os.path.join(state, n)).read()
        except OSError:
            return padrao
    est["calls"], est["stdin_tty"], est["tag"] = le_arq("calls.log"), le_arq("stdin_tty.log"), le_arq("tag")
    try:
        est["pid"] = int(le_arq("pid", "0") or 0)
    except ValueError:
        est["pid"] = 0
    est["tem_dir"] = os.path.exists(DIR)
    m = re.search(r"(?m)^RC=(\d+)", saida)
    est["rc"] = int(m.group(1)) if m else None
    return est


def vivo(pid):
    try:
        if pid <= 0:
            return False
        os.kill(pid, 0)
        with open("/proc/%d/stat" % pid) as f:
            return f.read().split(")")[1].split()[0] != "Z"
    except (OSError, ValueError, IndexError):
        return False


def mata_app(est):
    if est.get("pid"):
        try:
            os.kill(est["pid"], signal.SIGKILL)
        except OSError:
            pass


def linha(saida, regex):
    return re.search(r"(?m)^" + regex, saida) is not None


falhas = []


def confere(cond, msg):
    if not cond:
        falhas.append(msg)
        print("   FALHOU:", msg, flush=True)


# ---------------------------------------------------------------- app de verdade para montar estados
def chama(url, met="GET", corpo=None, ctype="application/json"):
    req = urllib.request.Request(url, data=corpo, method=met, headers={"Content-Type": ctype} if corpo is not None else {})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except OSError:
        return 0, b""


def api(porta, met, caminho, corpo=None, ctype="application/json"):
    return chama("http://127.0.0.1:%d%s" % (porta + OFF, caminho), met, corpo, ctype)


def espera_health(porta, direto=False):
    for _ in range(100):
        cod = chama("http://127.0.0.1:%d/health" % (porta if direto else porta + OFF))[0]
        if cod == 200:
            return True
        time.sleep(0.1)
    return False


def semeia(porta, titulos, direto=False):
    base = "http://127.0.0.1:%d" % (porta if direto else porta + OFF)
    ids = []
    for t in titulos:
        cod, corpo = chama(base + "/api/midias", "POST", json.dumps({"tipo": "filme", "titulo": t, "status": "fila"}).encode())
        assert cod in (200, 201), (cod, corpo)
        ids.append(json.loads(corpo)["id"])
    if ids:
        cod, corpo = chama("%s/api/midias/%d/foto" % (base, ids[0]), "POST", PNG, "image/png")
        assert cod == 200, (cod, corpo)
    return ids


def porta_livre():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def semeia_dados(dados, titulos):
    """Cria um banco com fotos de verdade em `dados`, sem docker: sobe o app, grava e derruba."""
    os.makedirs(dados, exist_ok=True)
    porta = porta_livre()
    env = dict(os.environ, PORT=str(porta), DATA=dados)
    codigo = tempfile.mkdtemp(prefix="semeia-")
    for n in ("app.py", "index.html"):
        open(os.path.join(codigo, n), "wb").write(FONTES[n])
    p = subprocess.Popen([PY, "-I", os.path.join(codigo, "app.py")], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         stdin=subprocess.DEVNULL, start_new_session=True)
    try:
        assert espera_health(porta, direto=True)
        semeia(porta, titulos, direto=True)
    finally:
        p.kill()
        p.wait()
        shutil.rmtree(codigo, ignore_errors=True)
    time.sleep(0.2)


def imagem(state, tag, arq):
    d = os.path.join(state, "images", tag)
    os.makedirs(d, exist_ok=True)
    for n in ("app.py", "index.html"):
        open(os.path.join(d, n), "wb").write(arq[n])


def lanca_app(state, tag, porta, dados):
    env = dict(os.environ, PORT=str(porta + OFF), DATA=dados)
    log = open(os.path.join(state, "app.log"), "w")
    p = subprocess.Popen([PY, "-I", os.path.join(state, "images", tag, "app.py")], env=env, stdout=log, stderr=subprocess.STDOUT,
                         stdin=subprocess.DEVNULL, start_new_session=True)
    open(os.path.join(state, "pid"), "w").write(str(p.pid))
    open(os.path.join(state, "tag"), "w").write(tag)
    open(os.path.join(state, "names.txt"), "w").write("midias\n")
    assert espera_health(porta), "o app do estado inicial nao subiu"
    return p


def para_app(state):
    try:
        pid = int(open(os.path.join(state, "pid")).read() or 0)
        os.kill(pid, signal.SIGKILL)
        for _ in range(100):
            if not vivo(pid):
                break
            time.sleep(0.05)
    except (OSError, ValueError):
        pass


def compose_esperado(tag, porta, vol):
    return ("name: midias\nservices:\n  midias:\n    image: %s\n    container_name: midias\n    restart: unless-stopped\n"
            "    network_mode: bridge\n    ports:\n      - \"100.80.17.50:%d:8000\"\n    volumes:\n      - %s:/data\n"
            "    mem_limit: 256m\n    cap_drop:\n      - ALL\n    security_opt:\n      - no-new-privileges:true\n") % (tag, porta, vol)


TITULOS = ("Filme A", "Filme B", "Filme C")


def pre_instalado(arq, v1=False, parado=False, porta=8780, extra=None):
    """Estado "ja instalado": pasta, compose, imagem e app rodando com 3 registros (1 com foto)."""
    tag = "midias:1" if v1 else "midias:" + vers(arq)

    def f(state):
        os.makedirs(DIR)
        for n in ("Dockerfile", "app.py", "index.html"):
            open(os.path.join(DIR, n), "wb").write(arq[n])
        dados = DIR + "/data" if v1 else DADOS
        os.makedirs(dados)
        open(DIR + "/compose.yaml", "w").write(compose_esperado(tag, porta, "./data" if v1 else DADOS))
        open(DIR + "/.env", "w").write("MIDIAS_PORTA=%d\n" % porta)
        if not v1:
            open(DIR + "/.versao", "w").write(vers(arq) + "\n")
        imagem(state, tag, arq)
        lanca_app(state, tag, porta, dados)
        semeia(porta, TITULOS)
        if parado:
            para_app(state)
        if extra:
            extra(state)
    return f


def snap(dados):
    db = os.path.join(dados, "midias.db")
    linhas = None
    if os.path.exists(db):
        c = sqlite3.connect(db)
        linhas = c.execute("SELECT id, titulo, foto FROM midias ORDER BY id").fetchall()
        c.close()
    fotos = {}
    fd = os.path.join(dados, "fotos")
    if os.path.isdir(fd):
        for n in sorted(os.listdir(fd)):
            fotos[n] = hashlib.sha1(open(os.path.join(fd, n), "rb").read()).hexdigest()
    return linhas, fotos


def dif_arquivos(arq, pasta=DIR):
    return [n for n in ("Dockerfile", "app.py", "index.html") if not os.path.isfile(os.path.join(pasta, n)) or open(os.path.join(pasta, n), "rb").read() != arq[n]]


def igual_dados(depois, antes):
    """Mesmos registros e as mesmas fotos; no maximo UMA foto a mais, a de teste que nao deu para apagar."""
    (l1, f1), (l2, f2) = depois, antes
    if l1 != l2:
        return False
    if any(f1.get(n) != h for n, h in f2.items()):
        return False
    return len(f1) - len(f2) <= 1 and all(n in f1 for n in f2)


def le_texto(p):
    return open(p).read() if os.path.exists(p) else None


# ---------------------------------------------------------------- verificacoes
def base(est, nome, rc):
    s = est["saida"]
    confere(est["chegou_fim"], "%s: o terminal ficou preso (a sessao deveria continuar viva)" % nome)
    confere(est["rc"] == rc, "%s: codigo de saida %r (esperava %d)\n%s" % (nome, est["rc"], rc, s[-1200:]))
    confere(est["stdin_tty"] == "", "%s: docker/curl receberam o terminal como entrada: %r" % (nome, est["stdin_tty"]))
    confere(est["tmp_sobras"] == [], "%s: sobrou lixo no tmp: %s" % (nome, est["tmp_sobras"]))
    confere(est["lixo_raiz"] == [], "%s: gravou arquivos de trabalho fora do tmp (na raiz): %s" % (nome, est["lixo_raiz"]))


def confere_dica(s, nome):
    confere(linha(s, r"Para desfazer \(so o programa; os dados ficam\):"), "%s: faltou 'Para desfazer' avisando que os dados ficam" % nome)
    confere(DESFAZER in s, "%s: comando de desfazer" % nome)
    confere(linha(s, r"Para apagar tambem os dados \(sem volta\): rm -rf /opt/midias-dados$"), "%s: faltou o comando de apagar os dados" % nome)


def confere_compose(nome, tag, porta, vol):
    cp = os.path.join(DIR, "compose.yaml")
    txt = le_texto(cp) or ""
    confere(txt == compose_esperado(tag, porta, vol), "%s: compose.yaml difere do esperado: %r" % (nome, txt))
    if REAL_DOCKER and os.path.exists(cp) and vol == DADOS:
        r = subprocess.run([REAL_DOCKER, "compose", "-f", cp, "config"], capture_output=True, text=True, timeout=60)
        confere(r.returncode == 0 and IP in r.stdout and "cap_drop" in r.stdout and "no-new-privileges" in r.stdout and DADOS in r.stdout,
                "%s: docker compose config recusou o compose.yaml: %s" % (nome, r.stderr[:300]))


def confere_no_ar(est, nome, tag, porta):
    confere(est["pid"] > 0 and vivo(est["pid"]), "%s: o app nao ficou rodando" % nome)
    confere(est["tag"] == tag, "%s: rodando a imagem %r (esperava %r)" % (nome, est["tag"], tag))
    confere(api(porta, "GET", "/health")[0] == 200, "%s: o servico nao responde em /health" % nome)


def checa_instalado(est, porta, nome, antes=None):
    """Instalacao nova. antes = snap() dos dados que ja existiam (None = dados novos)."""
    s = est["saida"]
    base(est, nome, 0)
    confere(linha(s, r"PRONTO - Midias no ar em http://100\.80\.17\.50:%d$" % porta), "%s: faltou PRONTO na porta %d\n%s" % (nome, porta, s[-1500:]))
    confere(linha(s, r"Conferido: pagina, regua, gravar, ler e apagar"), "%s: faltou a conferencia" % nome)
    confere(linha(s, r"Dados em /opt/midias-dados "), "%s: faltou dizer onde ficam os dados" % nome)
    confere_dica(s, nome)
    confere(not linha(s, r"ERRO"), "%s: apareceu ERRO\n%s" % (nome, s[-1200:]))
    confere(est["tem_dir"] and dif_arquivos(FONTES) == [], "%s: arquivos instalados diferem da origem: %s" % (nome, dif_arquivos(FONTES)))
    confere_compose(nome, TAG, porta, DADOS)
    confere(le_texto(DIR + "/.env") == "MIDIAS_PORTA=%d\n" % porta, "%s: .env" % nome)
    confere(le_texto(DIR + "/.versao") == V + "\n", "%s: .versao" % nome)
    confere(not os.path.exists(DIR + "/.dockerignore") and not os.path.exists(DIR + "/data"), "%s: sobrou .dockerignore ou data/ na pasta do programa" % nome)
    confere(os.path.isdir(DADOS + "/fotos") and os.path.isdir(DADOS + "/backups") and os.path.exists(DADOS + "/midias.db"), "%s: faltam banco/pastas em %s" % (nome, DADOS))
    cx = sqlite3.connect(DADOS + "/midias.db")
    if cx.execute("SELECT count(*) FROM sqlite_master WHERE name = 'lixeira'").fetchone()[0]:
        n = cx.execute("SELECT count(*) FROM lixeira").fetchone()[0]
        confere(n == 0 and os.listdir(DADOS + "/lixeira") == [], "%s: o registro de teste ficou na lixeira (%d)" % (nome, n))
    cx.close()
    confere("build -t %s " % TAG in est["calls"] and "compose up -d" in est["calls"], "%s: chamadas ao docker: %r" % (nome, est["calls"]))
    confere_no_ar(est, nome, TAG, porta)
    # o registro de teste e a foto de teste foram apagados de verdade; o que ja existia ficou igual
    depois = snap(DADOS)
    esperado = antes if antes else ([], {})
    confere(depois == esperado, "%s: dados diferentes do esperado: %r != %r" % (nome, depois, esperado))
    if antes:
        confere(linha(s, r"Achei dados de uma instalacao anterior em /opt/midias-dados"), "%s: faltou avisar que usou os dados antigos" % nome)
        bk = [n for n in os.listdir(DADOS + "/backups") if n.startswith("antes-de-instalar-")]
        confere(len(bk) == 1 and snap_db(DADOS + "/backups/" + bk[0]) == antes[0], "%s: backup antes de instalar ausente ou diferente: %s" % (nome, bk))


def snap_db(arquivo):
    c = sqlite3.connect(arquivo)
    r = c.execute("SELECT id, titulo, foto FROM midias ORDER BY id").fetchall()
    c.close()
    return r


def checa_revertido(est, nome, msg=None, antes=None):
    """Falha numa instalacao nova: nada pode sobrar. antes = snap() dos dados que ja existiam (ficam como estavam)."""
    s = est["saida"]
    base(est, nome, 1)
    confere(linha(s, r"ERRO: "), "%s: faltou a mensagem ERRO\n%s" % (nome, s[-1200:]))
    if msg:
        confere(re.search(r"(?m)^ERRO: .*" + msg, s) is not None, "%s: mensagem esperada %r\n%s" % (nome, msg, s[-1200:]))
    confere(linha(s, r"Deixei tudo como estava\."), "%s: faltou 'Deixei tudo como estava'" % nome)
    confere(not linha(s, r"PRONTO"), "%s: disse PRONTO numa falha" % nome)
    confere(not est["tem_dir"], "%s: sobrou /opt/midias" % nome)
    if antes is None:
        confere(not os.path.exists(DADOS), "%s: sobrou %s (eram dados novos)" % (nome, DADOS))
    else:
        confere(igual_dados(snap(DADOS), antes), "%s: os dados que ja existiam mudaram: %r != %r" % (nome, snap(DADOS), antes))
    if est["pid"]:
        confere(not vivo(est["pid"]), "%s: o app ficou rodando apos o desfazer" % nome)


def checa_nada(est, nome, porta, regex=None):
    s = est["saida"]
    base(est, nome, 0)
    confere(linha(s, regex or r"Nada a fazer"), "%s: faltou 'Nada a fazer'\n%s" % (nome, s[-800:]))
    confere(not linha(s, r"ERRO") and not linha(s, r"PRONTO") and not linha(s, r"ATUALIZADO"), "%s: mensagem errada" % nome)
    sem_ps = est["calls"].replace("ps -a --format {{.Names}}", "")
    confere("build" not in sem_ps and "compose" not in sem_ps and "rm" not in sem_ps, "%s: mexeu em algo que ja existia: %r" % (nome, est["calls"]))


class Ctx:
    """O que o estado inicial de um teste de atualizacao tinha, para conferir depois."""
    def __init__(self, arq, v1=False, porta=8780, parado=False):
        self.arq, self.v1, self.porta, self.parado = arq, v1, porta, parado
        self.tag = "midias:1" if v1 else "midias:" + vers(arq)
        self.dados = DIR + "/data" if v1 else DADOS
        self.antes = None
        self.pid = None

    def pre(self, extra=None):
        f = pre_instalado(self.arq, self.v1, self.parado, self.porta, extra)

        def g(state):
            f(state)
            self.antes = snap(self.dados)
            self.tam = os.path.getsize(self.dados + "/midias.db")
            self.pid = int(open(os.path.join(state, "pid")).read() or 0)
        return g


def checa_sucesso(est, nome, x):
    s = est["saida"]
    base(est, nome, 0)
    confere(linha(s, r"ATUALIZADO - Midias na versao %s em http://100\.80\.17\.50:%d$" % (V, x.porta)), "%s: faltou ATUALIZADO\n%s" % (nome, s[-1500:]))
    if x.parado:
        confere(linha(s, r"Conferido: pagina, regua, gravar e apagar \(servico parado antes: registros nao contados\)\.$"), "%s: faltou a conferencia (servico parado)" % nome)
    else:
        confere(linha(s, r"Conferido: pagina, regua, gravar e apagar; %d registros antes e depois\.$" % len(TITULOS)), "%s: faltou a contagem de registros" % nome)
    confere(linha(s, r"Copia do banco feita antes de atualizar: /opt/midias-dados/backups/antes-de-atualizar-[0-9]{8}-[0-9]{6}\.db$"), "%s: faltou o aviso da copia do banco" % nome)
    confere_dica(s, nome)
    confere(not linha(s, r"ERRO"), "%s: apareceu ERRO\n%s" % (nome, s[-1200:]))
    if x.v1:
        confere(linha(s, r"Dados agora em /opt/midias-dados\. A pasta antiga ficou em /opt/midias/data-antigo-migrado: apague depois de conferir\.$"), "%s: faltou o aviso da migracao" % nome)
        confere(os.path.isdir(DIR + "/data-antigo-migrado") and not os.path.exists(DIR + "/data"), "%s: pasta antiga nao foi renomeada" % nome)
        confere(snap(DIR + "/data-antigo-migrado") == x.antes, "%s: a pasta antiga mudou" % nome)
    else:
        confere(not os.path.exists(DIR + "/data") and not os.path.exists(DIR + "/data-antigo-migrado"), "%s: apareceu data/ na pasta do programa" % nome)
    confere(dif_arquivos(FONTES) == [], "%s: arquivos instalados diferem da origem: %s" % (nome, dif_arquivos(FONTES)))
    confere_compose(nome, TAG, x.porta, DADOS)
    confere(le_texto(DIR + "/.versao") == V + "\n" and le_texto(DIR + "/.env") == "MIDIAS_PORTA=%d\n" % x.porta, "%s: .versao ou .env" % nome)
    confere(not os.path.exists(DIR + "/antigo/lixo.txt"), "%s: nao limpou o antigo/ de uma atualizacao anterior" % nome)
    confere(dif_arquivos(x.arq, DIR + "/antigo") == [], "%s: a versao anterior nao ficou guardada em antigo/: %s" % (nome, dif_arquivos(x.arq, DIR + "/antigo")))
    confere(snap(DADOS) == x.antes, "%s: os dados mudaram na atualizacao: %r != %r" % (nome, snap(DADOS), x.antes))
    bk = [n for n in os.listdir(DADOS + "/backups")] if os.path.isdir(DADOS + "/backups") else []
    bk = [n for n in bk if n.startswith("antes-de-atualizar-")]
    confere(len(bk) == 1 and snap_db(DADOS + "/backups/" + bk[0]) == x.antes[0], "%s: backup antes de atualizar ausente ou diferente: %s" % (nome, bk))
    confere_no_ar(est, nome, TAG, x.porta)
    confere(est["pid"] != x.pid and not vivo(x.pid), "%s: o app antigo nao foi trocado" % nome)
    confere("build -t %s " % TAG in est["calls"] and "image rm %s" % x.tag in est["calls"], "%s: chamadas ao docker: %r" % (nome, est["calls"]))
    confere(not os.path.isdir(os.path.join(est["state"], "images", x.tag)), "%s: a imagem antiga nao foi removida" % nome)


def checa_falha_atualiza(est, nome, x, msg, vivo_antes=True, mesmo_pid=False, construiu=True, atencao=False, limpou_antigo=False):
    """Falha numa atualizacao/migracao: tudo volta como estava e o servico antigo continua no ar."""
    s = est["saida"]
    base(est, nome, 1)
    confere(linha(s, r"ERRO: .*" + msg), "%s: mensagem esperada %r\n%s" % (nome, msg, s[-1200:]))
    if atencao:
        confere(linha(s, r"ATENCAO: nao consegui religar a versao anterior\. Seus dados estao em "), "%s: faltou o ATENCAO\n%s" % (nome, s[-1200:]))
        confere(not linha(s, r"Deixei tudo como estava"), "%s: disse que deixou tudo como estava sem ter religado" % nome)
    else:
        confere(linha(s, r"Deixei tudo como estava\."), "%s: faltou 'Deixei tudo como estava'" % nome)
    confere(not linha(s, r"ATUALIZADO") and not linha(s, r"PRONTO"), "%s: disse que deu certo numa falha" % nome)
    confere(dif_arquivos(x.arq) == [], "%s: os arquivos do programa nao voltaram: %s" % (nome, dif_arquivos(x.arq)))
    vol = "./data" if x.v1 else DADOS
    confere(le_texto(DIR + "/compose.yaml") == compose_esperado(x.tag, x.porta, vol), "%s: compose.yaml nao voltou: %r" % (nome, le_texto(DIR + "/compose.yaml")))
    confere(le_texto(DIR + "/.versao") == (None if x.v1 else vers(x.arq) + "\n"), "%s: .versao nao voltou" % nome)
    confere(le_texto(DIR + "/.env") == "MIDIAS_PORTA=%d\n" % x.porta, "%s: .env" % nome)
    confere(not os.path.exists(DIR + "/data-antigo-migrado"), "%s: renomeou a pasta de dados antiga numa falha" % nome)
    if limpou_antigo:
        confere(not os.path.exists(DIR + "/antigo"), "%s: sobrou a pasta antigo/ numa falha antes da troca" % nome)
    if x.v1:
        confere(not os.path.exists(DADOS), "%s: sobrou %s numa migracao que falhou" % (nome, DADOS))
        confere(snap(DIR + "/data") == x.antes, "%s: os dados antigos mudaram: %r != %r" % (nome, snap(DIR + "/data"), x.antes))
    else:
        confere(igual_dados(snap(DADOS), x.antes), "%s: os dados mudaram: %r != %r" % (nome, snap(DADOS), x.antes))
    st = est["state"]
    confere(os.path.isdir(os.path.join(st, "images", x.tag)), "%s: a imagem antiga foi removida" % nome)
    confere(construiu is False or atencao or not os.path.isdir(os.path.join(st, "images", TAG)), "%s: a imagem nova ficou" % nome)
    if vivo_antes and not atencao:
        confere_no_ar(est, nome, x.tag, x.porta)
        if mesmo_pid:
            confere(est["pid"] == x.pid, "%s: o servico antigo foi reiniciado sem precisar" % nome)
    elif not vivo_antes:
        confere(not (est["pid"] > 0 and vivo(est["pid"])), "%s: o servico estava parado e ficou rodando" % nome)
    if atencao:
        confere(linha(s, r"Copia do banco: "), "%s: faltou apontar a copia do banco" % nome)


# ---------------------------------------------------------------- cenarios
def cenarios(bloco):
    L = []

    def unico(c):
        def f():
            est = roda(c)
            try:
                c.check(c, est)
            finally:
                mata_app(est)
        return (c.nome, f)

    def novo(nome, env=None, sem=(), pre=None, check=None, modo="colado", fim="LF", bl=None):
        L.append(unico(Cenario(nome, bl or bloco, modo, fim, env, sem, pre, check)))

    def ok(nome, porta, env=None, antes_f=None, pre=None, modo="colado", fim="LF"):
        novo(nome, env, pre=pre, modo=modo, fim=fim, check=lambda c, e: checa_instalado(e, porta, nome, antes_f() if antes_f else None))

    def rev(nome, msg, env=None, sem=(), pre=None, antes_f=None, extra=None, bl=None):
        def ch(c, e):
            checa_revertido(e, nome, msg, antes_f() if antes_f else None)
            if extra == "image-rm":
                confere("image rm %s" % TAG in e["calls"], "%s: nao removeu a imagem: %r" % (nome, e["calls"]))
            if extra == "tam-db":   # um byte a mais no banco = restaurou uma copia corrompida por cima do banco bom
                confere(os.path.getsize(DADOS + "/midias.db") == guarda["tam"], "%s: o banco mudou de tamanho (%d, eram %d)" % (nome, os.path.getsize(DADOS + "/midias.db"), guarda["tam"]))
            if extra == "rm-f":
                confere("rm -f midias" in e["calls"], "%s: nao tentou 'docker rm -f': %r" % (nome, e["calls"]))
            if extra == "derruba":
                confere("compose down" in e["calls"] or "rm -f midias" in e["calls"], "%s: nao derrubou o container: %r" % (nome, e["calls"]))
        novo(nome, env, sem, pre, ch, bl=bl)

    # --- instalacao nova
    for modo in ("colado", "digitado"):
        for fim in ("LF", "CR"):
            ok("ok-%s-%s" % (modo, fim), 8780, modo=modo, fim=fim)
    ok("porta-8780-ocupada", 8781, {"FAKE_BUSY": "8780"})
    ok("portas-8780-8781-ocupadas", 8782, {"FAKE_BUSY": "8780 8781"})
    ok("porta-8781-ocupada-8780-livre", 8780, {"FAKE_BUSY": "8781"})
    rev("todas-portas-ocupadas", "ja estao em uso", {"FAKE_BUSY": "8780 8781 8782"})
    for t in ("docker", "curl", "ss", "ip", "sha256sum", "cmp", "cut", "mv"):
        rev("sem-" + t, t + " nao encontrado", sem=(t,))
    for t in ("base64", "mktemp", "tar", "xz", "grep"):
        rev("sem-" + t, t + " nao encontrado", sem=(t,))
    rev("sem-tailscale", "Tailscale", {"FAKE_NO_TS": "1"})
    rev("build-falha", "nao conseguiu montar a imagem", {"FAKE_BUILD_FAIL": "1"})
    rev("compose-up-falha", "compose up falhou", {"FAKE_UP_FAIL": TAG}, extra="image-rm")
    rev("app-nao-sobe", "container nao ficou rodando", {"FAKE_APP_CRASH": TAG}, extra="image-rm")
    rev("health-nao-responde", "servico nao respondeu em 1 minuto", {"FAKE_HEALTH_BAD": "1"}, extra="derruba")
    rev("regua-errada", "regua nao veio certa", {"FAKE_API_BAD": "1"}, extra="derruba")
    rev("regua-so-com-XXG", "regua nao veio certa", {"FAKE_API_BAD": "2"}, extra="derruba")
    rev("regua-so-com-kavita", "regua nao veio certa", {"FAKE_API_BAD": "3"}, extra="derruba")
    rev("plataformas-fora", "cadastro de plataformas nao respondeu", {"FAKE_PLAT_BAD": "1"}, extra="derruba")
    rev("pagina-cortada", "pagina inicial nao carregou inteira", {"FAKE_HTML_BAD": "1"}, extra="derruba")
    rev("gravar-falha", "nao gravou no banco", {"FAKE_POST_BAD": "1"}, extra="derruba")
    rev("foto-falha", "nao guardou a foto de teste", {"FAKE_PHOTO_BAD": "1"}, extra="derruba")
    rev("foto-nao-le", "nao leu a foto de teste de volta", {"FAKE_PHOTOREAD_BAD": "1"}, extra="derruba")
    rev("foto-fica-apos-apagar", "nao apagou o registro de teste", {"FAKE_PHOTO_STAYS": "1"}, extra="derruba")
    rev("apagar-falha", "nao apagou o registro de teste", {"FAKE_DELETE_BAD": "1"}, extra="derruba")
    rev("sobrou-registro", "sobrou o registro de teste", {"FAKE_LEFTOVER": "1"}, extra="derruba")
    rev("apagar-falha-e-down-ruim", "nao apagou o registro de teste", {"FAKE_DELETE_BAD": "1", "FAKE_DOWN_FAIL": "1"}, extra="rm-f")
    rev("cp-falha", "nao consegui copiar os arquivos", {"FAKE_CP_FAIL_DEST": "/opt/midias/"})
    rev("copia-corrompida", "copia de app.py nao confere", {"FAKE_CP_CORRUPT": "app.py"})
    rev("compose-sem-porta", "compose.yaml gravado incompleto", {"FAKE_SED_BAD": "1"})
    # o instalador, rodado SEM o `< /dev/null` do involucro, nao pode deixar docker/curl lerem o terminal
    sem_nulo = com_servido(bloco.replace(' "$TMP/src" < /dev/null\n', ' "$TMP/src"\n'), bloco)
    assert sem_nulo != bloco
    novo("instala-sem-stdin-nulo", bl=sem_nulo, check=lambda c, e: checa_instalado(e, 8780, c.nome))

    # --- instalar de novo com os dados de antes (o desfazer nao apaga dados)
    guarda = {}

    def com_dados(state):
        semeia_dados(DADOS, TITULOS)
        guarda["antes"] = snap(DADOS)
        guarda["tam"] = os.path.getsize(DADOS + "/midias.db")
    ok("reinstala-com-dados", 8780, antes_f=lambda: guarda["antes"], pre=com_dados)
    rev("reinstala-falha-mantem-dados", "compose up falhou", {"FAKE_UP_FAIL": TAG}, pre=com_dados, antes_f=lambda: guarda["antes"])
    rev("reinstala-falha-restaura-banco", "servico nao respondeu em 1 minuto", {"FAKE_DB_WIPE": TAG, "FAKE_HEALTH_BAD": "1"}, pre=com_dados,
        antes_f=lambda: guarda["antes"], extra="derruba")
    rev("reinstala-backup-corrompido", "o backup do banco nao confere", {"FAKE_CP_CORRUPT": "midias.db"}, pre=com_dados, antes_f=lambda: guarda["antes"], extra="tam-db")
    rev("reinstala-backup-falha", "nao consegui copiar o banco", {"FAKE_CP_FAIL_DEST": DADOS + "/backups/antes-de-*"}, pre=com_dados, antes_f=lambda: guarda["antes"])

    # --- download estragado
    rev("download-falha", "nao consegui baixar o pacote do GitHub", {"FAKE_DL_FAIL": "1"})
    rev("download-404", "nao consegui baixar o pacote do GitHub", {"FAKE_DL_404": "1"})
    rev("pacote-cortado", "pacote baixado nao confere", {"FAKE_DL_TRUNC": "1"})
    rev("pacote-alterado", "pacote baixado nao confere", {"FAKE_DL_FLIP": "1"})
    hash_real = re.search(r"(?m)^HASH=([0-9a-f]{64})$", bloco).group(1)
    rev("hash-do-bloco-errado", "pacote baixado nao confere", bl=com_servido(bloco.replace(hash_real, "0" * 64), bloco))
    outro = lambda c: "0" if c != "0" else "1"
    rev("hash-do-bloco-ultimo-digito", "pacote baixado nao confere", bl=com_servido(bloco.replace("HASH=" + hash_real, "HASH=" + hash_real[:63] + outro(hash_real[63])), bloco))
    rev("hash-do-bloco-primeiro-digito", "pacote baixado nao confere", bl=com_servido(bloco.replace("HASH=" + hash_real, "HASH=" + outro(hash_real[0]) + hash_real[1:]), bloco))
    rev("url-do-bloco-errada", "nao consegui baixar o pacote do GitHub", bl=com_servido(bloco.replace("https://raw.githubusercontent.com/", "https://exemplo.invalido/"), bloco))

    def pacote_com(arq):
        return bloco_para(arq)

    def sem(*nomes):
        return {n: d for n, d in FONTES.items() if n not in nomes}

    def mod(n, f):
        d = dict(FONTES)
        d[n] = f(d[n])
        return d
    rev("pacote-sem-dockerfile", "pacote veio incompleto", bl=pacote_com(sem("Dockerfile")))
    rev("pacote-sem-app", "pacote veio incompleto", bl=pacote_com(sem("app.py")))
    rev("pacote-sem-html", "pacote veio incompleto", bl=pacote_com(sem("index.html")))
    rev("pacote-sem-instalador", "pacote veio incompleto", bl=pacote_com(sem("instalar.sh")))
    rev("pacote-arquivo-extra", "pacote veio incompleto", bl=pacote_com(dict(FONTES, **{"extra.txt": b"x\n"})))
    rev("pacote-sem-marca-app", "pacote veio cortado", bl=pacote_com(mod("app.py", lambda d: d.replace(b"FIM-DO-APP-MIDIAS", b""))))
    rev("pacote-sem-marca-html", "pacote veio cortado", bl=pacote_com(mod("index.html", lambda d: d.replace(b"FIM-DO-HTML-MIDIAS", b""))))
    rev("pacote-sem-marca-instalador", "pacote veio incompleto", bl=pacote_com(mod("instalar.sh", lambda d: d.replace(b"FIM-DO-INSTALADOR", b""))))
    rev("pacote-dockerfile-vazio", "pacote veio incompleto", bl=pacote_com(mod("Dockerfile", lambda d: b"")))
    rev("pacote-app-vazio", "pacote veio (incompleto|cortado)", bl=pacote_com(mod("app.py", lambda d: b"")))
    rev("pacote-vazio", "pacote veio (incompleto|cortado)", bl=bloco_para({}))

    # --- ja existe algo que nao e uma instalacao completa
    def cria_dir(state):
        os.makedirs(DIR + "/data")
        open(DIR + "/app.py", "w").write("antigo\n")
        open(DIR + "/.env", "w").write("MIDIAS_PORTA=8781\n")

    def cria_container(state):
        open(os.path.join(state, "names.txt"), "w").write("outro\nmidias\n")

    def ch_estranha(c, e):
        checa_nada(e, c.nome, 8781, r"Nada a fazer: ja existe uma pasta ou container Midias que nao reconheco")
        confere(open(DIR + "/app.py").read() == "antigo\n", "%s: reescreveu o app.py que ja existia" % c.nome)
    novo("ja-existe-pasta-estranha", pre=cria_dir, check=ch_estranha)
    def cria_compose(state):
        os.makedirs(DIR)
        open(DIR + "/compose.yaml", "w").write("x\n")
    novo("ja-existe-compose-sem-env", pre=cria_compose,
         check=lambda c, e: checa_nada(e, c.nome, 8780, r"Nada a fazer: ja existe uma pasta ou container Midias que nao reconheco"))
    novo("ja-existe-container", pre=cria_container,
         check=lambda c, e: checa_nada(e, c.nome, 8780, r"Nada a fazer: ja existe uma pasta ou container Midias que nao reconheco"))

    # --- mesma versao: nao mexe em nada
    for parado in (False, True):
        x = Ctx(FONTES, parado=parado)

        def ch_mesma(c, e, x=x, parado=parado):
            checa_nada(e, c.nome, 8780, r"Nada a fazer: o Midias ja esta na versao mais nova \(%s\)\. Resposta em http://100\.80\.17\.50:8780 = %s$" % (V, "000" if parado else "200"))
            confere(dif_arquivos(FONTES) == [] and snap(DADOS) == x.antes, "%s: algo mudou" % c.nome)
            if not parado:
                confere(e["pid"] == x.pid and vivo(e["pid"]), "%s: o app foi reiniciado" % c.nome)
        novo("mesma-versao" + ("-parado" if parado else ""), pre=x.pre(), check=ch_mesma)

    # --- atualizacao (versao anterior -> esta)
    def atual(nome, env=None, msg=None, parado=False, extra=None, bl=None, tam=False, **kw):
        x = Ctx(ANT, parado=parado)

        def ck(c, e):
            checa_falha_atualiza(e, nome, x, msg, vivo_antes=not parado, **kw)
            if tam:   # um byte a mais no banco = restaurou uma copia corrompida por cima do banco bom
                confere(os.path.getsize(DADOS + "/midias.db") == x.tam, "%s: o banco mudou de tamanho (%d, eram %d)" % (nome, os.path.getsize(DADOS + "/midias.db"), x.tam))
        if msg is None:
            novo(nome, env, pre=x.pre(extra), check=lambda c, e: checa_sucesso(e, nome, x), bl=bl)
        else:
            novo(nome, env, pre=x.pre(extra), check=ck, bl=bl)

    def antigo_de_antes(state):
        os.makedirs(DIR + "/antigo")
        open(DIR + "/antigo/lixo.txt", "w").write("de uma atualizacao anterior\n")
    atual("atualiza-ok")
    atual("atualiza-ok-com-antigo-de-antes", extra=antigo_de_antes)
    atual("atualiza-ok-servico-parado", parado=True)
    atual("atualiza-sem-stdin-nulo", bl=sem_nulo)
    atual("atualiza-compose-sem-porta", {"FAKE_SED_BAD": "1"}, "compose.yaml gravado incompleto")
    atual("atualiza-build-falha", {"FAKE_BUILD_FAIL": "1"}, "nao conseguiu montar a imagem", mesmo_pid=True, construiu=False, limpou_antigo=True)
    atual("atualiza-parar-falha", {"FAKE_STOP_FAIL": "1"}, "nao consegui parar o servico atual", mesmo_pid=True, limpou_antigo=True)
    atual("atualiza-backup-falha", {"FAKE_CP_FAIL_DEST": DADOS + "/backups/antes-de-*"}, "nao consegui copiar o banco", limpou_antigo=True)
    atual("atualiza-backup-corrompido", {"FAKE_CP_CORRUPT": "midias.db"}, "o backup do banco nao confere", limpou_antigo=True, tam=True)
    atual("atualiza-grava-falha", {"FAKE_CP_FAIL_DEST": "/opt/midias/"}, "nao consegui copiar os arquivos")
    atual("atualiza-copia-corrompida", {"FAKE_CP_CORRUPT": "app.py"}, "copia de app.py nao confere")
    atual("atualiza-guardar-antigo-falha", {"FAKE_CP_FAIL_DEST": "/opt/midias/antigo/*"}, "nao consegui guardar a versao atual", mesmo_pid=True, construiu=False, limpou_antigo=True)
    atual("atualiza-up-falha", {"FAKE_UP_FAIL": TAG}, "compose up falhou")
    atual("atualiza-app-nao-sobe", {"FAKE_APP_CRASH": TAG}, "container nao ficou rodando")
    atual("atualiza-health-ruim", {"FAKE_HEALTH_BAD": "1"}, "servico nao respondeu em 1 minuto")
    atual("atualiza-regua-errada", {"FAKE_API_BAD": "1"}, "regua nao veio certa")
    atual("atualiza-plataformas-fora", {"FAKE_PLAT_BAD": "1"}, "cadastro de plataformas nao respondeu")
    atual("atualiza-pagina-cortada", {"FAKE_HTML_BAD": "1"}, "pagina inicial nao carregou inteira")
    atual("atualiza-gravar-falha", {"FAKE_POST_BAD": "1"}, "nao gravou no banco")
    atual("atualiza-foto-falha", {"FAKE_PHOTO_BAD": "1"}, "nao guardou a foto de teste")
    atual("atualiza-foto-nao-le", {"FAKE_PHOTOREAD_BAD": "1"}, "nao leu a foto de teste de volta")
    atual("atualiza-apagar-falha", {"FAKE_DELETE_BAD": "1"}, "nao apagou o registro de teste")
    atual("atualiza-registros-mudam", {"FAKE_COUNT_BAD": "1"}, "registros mudaram: 3 antes, 1 depois")
    atual("atualiza-sobrou-registro", {"FAKE_LEFTOVER": "1"}, "sobrou o registro de teste [(]3 antes, 4 depois[)]")
    atual("atualiza-banco-apagado-volta", {"FAKE_DB_WIPE": TAG}, "registros mudaram: 3 antes, 0 depois")
    atual("atualiza-falha-servico-parado", {"FAKE_UP_FAIL": TAG}, "compose up falhou", parado=True)
    atual("atualiza-falha-e-nao-religa", {"FAKE_UP_FAIL": TAG + " " + TAGANT}, "compose up falhou", atencao=True)

    # banco no formato da v2 (sem a coluna ano e sem o cadastro de plataformas), com plataformas digitadas a mao
    def banco_v2(state):
        cx = sqlite3.connect(DADOS + "/midias.db")
        cx.execute("UPDATE midias SET plataforma = 'PC' WHERE titulo = 'Filme A'")
        cx.execute("UPDATE midias SET plataforma = 'pc' WHERE titulo = 'Filme B'")
        cx.execute("ALTER TABLE midias DROP COLUMN ano")
        cx.execute("ALTER TABLE midias DROP COLUMN nota")
        cx.execute("ALTER TABLE midias DROP COLUMN revisto")
        cx.execute("DROP TABLE plataformas")
        cx.execute("PRAGMA user_version = 1")
        cx.commit()
        cx.close()

    # banco no formato da v3 (tem ano e cadastro de plataformas, faltam a nota e o revisto)
    def banco_v3(state):
        cx = sqlite3.connect(DADOS + "/midias.db")
        cx.execute("UPDATE midias SET plataforma = 'PC' WHERE titulo = 'Filme A'")
        cx.execute("ALTER TABLE midias DROP COLUMN nota")
        cx.execute("ALTER TABLE midias DROP COLUMN revisto")
        cx.execute("PRAGMA user_version = 2")
        cx.commit()
        cx.close()

    def esquema(caminho):
        cx = sqlite3.connect(caminho)
        r = ([x[1] for x in cx.execute("PRAGMA table_info(midias)")], [x[0] for x in cx.execute("SELECT name FROM sqlite_master WHERE name = 'plataformas'")],
             sorted(x[0] for x in cx.execute("SELECT plataforma FROM midias WHERE plataforma IS NOT NULL")))
        cx.close()
        return r

    def backups_antes():
        d = DADOS + "/backups"
        return sorted(os.path.join(d, n) for n in os.listdir(d) if n.startswith("antes-de-atualizar-")) if os.path.isdir(d) else []

    xv2 = Ctx(ANT, parado=True)

    def ch_v2_ok(c, e):
        checa_sucesso(e, "atualiza-banco-v2", xv2)
        cols, tab, plats = esquema(DADOS + "/midias.db")
        confere("ano" in cols and "nota" in cols and "revisto" in cols and tab == ["plataformas"] and plats == ["PC", "PC"], "atualiza-banco-v2: banco novo sem ano/nota/revisto/cadastro: %s" % ((cols, tab, plats),))
        cx = sqlite3.connect(DADOS + "/midias.db")
        cad = [r[0] for r in cx.execute("SELECT nome FROM plataformas")]
        cx.close()
        confere(cad == ["PC"], "atualiza-banco-v2: cadastro migrado: %s" % cad)
        bk = backups_antes()
        confere(len(bk) == 1 and "ano" not in esquema(bk[0])[0] and "nota" not in esquema(bk[0])[0] and "revisto" not in esquema(bk[0])[0] and esquema(bk[0])[1] == [] and esquema(bk[0])[2] == ["PC", "pc"], "atualiza-banco-v2: a copia de antes tem de ficar no formato antigo: %s" % [esquema(b) for b in bk])
    novo("atualiza-banco-v2", pre=xv2.pre(banco_v2), check=ch_v2_ok)

    xv2f = Ctx(ANT, parado=True)

    def ch_v2_falha(c, e):
        checa_falha_atualiza(e, "atualiza-banco-v2-falha", xv2f, "regua nao veio certa", vivo_antes=False)
        cols, tab, plats = esquema(DADOS + "/midias.db")
        confere("ano" not in cols and "nota" not in cols and "revisto" not in cols and tab == [] and plats == ["PC", "pc"], "atualiza-banco-v2-falha: o banco antigo tem de voltar como era: %s" % ((cols, tab, plats),))
    novo("atualiza-banco-v2-falha", {"FAKE_API_BAD": "1"}, pre=xv2f.pre(banco_v2), check=ch_v2_falha)

    xv3 = Ctx(ANT, parado=True)

    def ch_v3_ok(c, e):
        checa_sucesso(e, "atualiza-banco-v3", xv3)
        cols, tab, plats = esquema(DADOS + "/midias.db")
        confere("ano" in cols and "nota" in cols and "revisto" in cols and tab == ["plataformas"] and plats == ["PC"], "atualiza-banco-v3: banco novo sem nota/revisto: %s" % ((cols, tab, plats),))
        bk = backups_antes()
        confere(len(bk) == 1 and "ano" in esquema(bk[0])[0] and "nota" not in esquema(bk[0])[0] and "revisto" not in esquema(bk[0])[0] and esquema(bk[0])[1] == ["plataformas"], "atualiza-banco-v3: a copia de antes tem de ficar sem a nota e sem o revisto: %s" % [esquema(b) for b in bk])
    novo("atualiza-banco-v3", pre=xv3.pre(banco_v3), check=ch_v3_ok)

    xv3f = Ctx(ANT, parado=True)

    def ch_v3_falha(c, e):
        checa_falha_atualiza(e, "atualiza-banco-v3-falha", xv3f, "regua nao veio certa", vivo_antes=False)
        cols, tab, plats = esquema(DADOS + "/midias.db")
        confere("ano" in cols and "nota" not in cols and "revisto" not in cols and tab == ["plataformas"] and plats == ["PC"], "atualiza-banco-v3-falha: o banco v3 tem de voltar como era: %s" % ((cols, tab, plats),))
    novo("atualiza-banco-v3-falha", {"FAKE_API_BAD": "1"}, pre=xv3f.pre(banco_v3), check=ch_v3_falha)

    # --- migracao do v1 (dados dentro de /opt/midias/data) para /opt/midias-dados
    def migra(nome, env=None, msg=None, parado=False, pre_extra=None, **kw):
        x = Ctx(FONTES, v1=True, parado=parado)
        if msg is None:
            novo(nome, env, pre=x.pre(pre_extra), check=lambda c, e: checa_sucesso(e, nome, x))
        else:
            novo(nome, env, pre=x.pre(pre_extra), check=lambda c, e: checa_falha_atualiza(e, nome, x, msg, vivo_antes=not parado, **kw))
    migra("migra-ok")
    migra("migra-ok-servico-parado", parado=True)
    migra("migra-build-falha", {"FAKE_BUILD_FAIL": "1"}, "nao conseguiu montar a imagem", mesmo_pid=True, construiu=False)
    migra("migra-copia-dados-falha", {"FAKE_CP_FAIL_DEST": DADOS + "/"}, "nao consegui copiar os dados")
    migra("migra-verificacao-falha", {"FAKE_API_BAD": "1"}, "regua nao veio certa")
    migra("migra-plataformas-fora", {"FAKE_PLAT_BAD": "1"}, "cadastro de plataformas nao respondeu")
    migra("migra-banco-copiado-diferente", {"FAKE_CP_CORRUPT_FILE": DADOS + "/midias.db"}, "a copia do banco para /opt/midias-dados nao confere")
    migra("migra-fotos-faltando", {"FAKE_CP_DROP_FILE": DADOS + "/fotos/*"}, "a copia das fotos para /opt/midias-dados nao confere")
    migra("migra-banco-apagado", {"FAKE_DB_WIPE": TAG}, "registros mudaram: 3 antes, 0 depois")
    migra("migra-up-falha", {"FAKE_UP_FAIL": TAG}, "compose up falhou")

    def dados_novos_ja_existem(state):
        os.makedirs(DADOS)
        open(DADOS + "/marca.txt", "w").write("nao mexer\n")
    x2 = Ctx(FONTES, v1=True)

    def ch_ambos(c, e):
        s = e["saida"]
        base(e, c.nome, 1)
        confere(linha(s, r"ERRO: /opt/midias-dados e /opt/midias/data existem os dois"), "%s: faltou o aviso dos dois lugares\n%s" % (c.nome, s[-800:]))
        confere(open(DADOS + "/marca.txt").read() == "nao mexer\n" and snap(DIR + "/data") == x2.antes, "%s: mexeu nos dados" % c.nome)
        confere("build" not in e["calls"] and "compose stop" not in e["calls"], "%s: construiu ou parou o servico: %r" % (c.nome, e["calls"]))
        confere_no_ar(e, c.nome, "midias:1", 8780)
        confere(e["pid"] == x2.pid, "%s: reiniciou o servico" % c.nome)
    novo("migra-dados-novos-ja-existem", pre=x2.pre(dados_novos_ja_existem), check=ch_ambos)
    return L


def ciclo_completo(bloco):
    """Instala (versao anterior), atualiza, desfaz (o comando que o bloco mostra) e instala de novo: os dados sobrevivem a tudo."""
    nome = "ciclo-completo"
    antes_n = len(falhas)
    ant = bloco_para(ANT)
    e1 = roda(Cenario(nome + "-1", ant))
    ests = [e1]
    try:
        confere(e1["rc"] == 0 and linha(e1["saida"], r"PRONTO - Midias no ar em http://100\.80\.17\.50:8780$"), "%s: a instalacao da versao anterior falhou\n%s" % (nome, e1["saida"][-800:]))
        semeia(8780, TITULOS)
        snap1 = snap(DADOS)
        x = Ctx(ANT)
        x.antes, x.pid = snap1, e1["pid"]
        e2 = roda(Cenario(nome + "-2", bloco), reuso=e1)
        ests.append(e2)
        checa_sucesso(e2, nome + "-atualiza", x)
        semeia(8780, ["Filme D"])
        snap2 = snap(DADOS)
        confere(len(snap2[0]) == 4, "%s: o registro novo nao entrou" % nome)
        e3 = roda(Cenario(nome + "-3", DESFAZER + "\n", env={"FAKE_NO_GUARD": "1"}), reuso=e2)
        ests.append(e3)
        confere(not os.path.exists(DIR) and snap(DADOS) == snap2, "%s: o desfazer apagou os dados ou deixou o programa: %r" % (nome, os.listdir("/opt")))
        confere(not (e3["pid"] > 0 and vivo(e3["pid"])) and not os.path.isdir(os.path.join(e3["state"], "images", TAG)), "%s: o desfazer nao derrubou o servico ou nao tirou a imagem" % nome)
        e4 = roda(Cenario(nome + "-4", bloco), reuso=e3)
        ests.append(e4)
        checa_instalado(e4, 8780, nome + "-reinstala", snap2)
    finally:
        for e in ests:
            mata_app(e)
    print("%-32s %s" % (nome, "ok" if len(falhas) == antes_n else "FALHOU"), flush=True)


def instalador_do_pacote(gz):
    """O instalar.sh que vai DENTRO do pacote servido (um pacote de mutacao tem um instalador mexido)."""
    with tarfile.open(fileobj=io.BytesIO(lzma.decompress(gz))) as tf:
        return tf.extractfile("instalar.sh").read()


def main():
    alvo = sys.argv[1] if len(sys.argv) > 1 else os.path.join(RAIZ, "midias-bloco.txt")
    bloco = Bl(open(alvo, encoding="ascii").read())
    bloco.servido = open(sys.argv[2], "rb").read() if len(sys.argv) > 2 else MB.pacote()
    confere(hashlib.sha256(bloco.servido).hexdigest() in bloco, "o hash que esta no bloco nao e o do pacote que o teste serve")
    global BASE
    BASE = bloco
    # os cenarios que montam pacotes estragados partem do instalador do pacote em teste, nao do arquivo em disco
    FONTES["instalar.sh"] = instalador_do_pacote(bloco.servido)
    so = os.environ.get("BLOCO_CENARIOS")
    sel = so.split(",") if so else None
    alheio = "/opt/alheio-teste-midias"  # algo alheio em /opt que NUNCA pode ser tocado
    os.makedirs(alheio, exist_ok=True)
    open(alheio + "/x.txt", "w").write("intacto\n")
    ini = time.time()
    n = 0
    parar = bool(os.environ.get("BLOCO_PARAR"))
    try:
        for nome, f in cenarios(bloco):
            if sel and nome not in sel:
                continue
            if falhas and parar:
                break
            n += 1
            antes = len(falhas)
            f()
            confere(open(alheio + "/x.txt").read() == "intacto\n", "%s: mexeu no que nao era seu" % nome)
            print("%-32s %s" % (nome, "ok" if len(falhas) == antes else "FALHOU"), flush=True)
        if (not sel or "ciclo-completo" in sel) and not (falhas and parar):
            n += 1
            ciclo_completo(bloco)
    finally:
        limpa_opt()
        shutil.rmtree(alheio, ignore_errors=True)
    print("%d cenarios em %.0f s" % (n, time.time() - ini))
    print("OK bloco" if not falhas else "FALHAS: %d" % len(falhas))
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
