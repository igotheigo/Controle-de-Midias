#!/usr/bin/env python3
"""Gera o pacote e o bloco pequeno do Midias.

O pacote (pacote/midias.tar.xz) vai para o GitHub; o bloco que o Igor cola na VM so baixa esse pacote de um
commit fixo e confere o sha256 antes de instalar. Sem limite de tamanho para o programa.

  python3 make_block.py pacote              grava pacote/midias.tar.xz (depois: git add, commit, push)
  python3 make_block.py bloco COMMIT [out]  grava o bloco apontando para esse commit (confere o hash no git)
"""
import hashlib
import io
import lzma
import os
import re
import subprocess
import sys
import tarfile

AQUI = os.path.dirname(os.path.abspath(__file__))
REPO = "igotheigo/Controle-de-Midias"
CAMINHO_PACOTE = "pacote/midias.tar.xz"
ARQUIVOS = ["Dockerfile", "app.py", "instalar.sh", "index.html"]
COMMIT_TESTE = "0" * 40   # os testes usam um commit de mentira: o curl falso serve o pacote para qualquer commit

MODELO = r"""# Midias: instala ou atualiza (programa em /opt/midias, dados em /opt/midias-dados)
bash <<'INSTALAR'
inst() {
fim() {
  echo "ERRO: $1"
  echo "Deixei tudo como estava."
  exit 1
}
for c in curl mktemp tar xz grep sha256sum; do
  command -v "$c" >/dev/null 2>&1 || fim "$c nao encontrado"
done
TMP=$(mktemp -d) || fim "nao consegui criar a pasta temporaria"
export TMP
trap 'rm -rf "$TMP"' EXIT
URL=https://raw.githubusercontent.com/@@REPO@@/@@COMMIT@@/@@CAMINHO@@
HASH=@@HASH@@
curl -fsSL --connect-timeout 15 --max-time 120 -o "$TMP/p.txz" "$URL" < /dev/null || fim "nao consegui baixar o pacote do GitHub"
if sha256sum "$TMP/p.txz" | grep -q "^$HASH "; then :; else
  fim "o pacote baixado nao confere com o esperado (hash diferente)"
fi
mkdir "$TMP/src"
tar -xJf "$TMP/p.txz" -C "$TMP/src" > /dev/null 2>&1
if [ -s "$TMP/src/instalar.sh" ] && grep -q 'FIM-DO-INSTALADOR' "$TMP/src/instalar.sh"; then :; else
  fim "o pacote veio incompleto ou cortado"
fi
bash "$TMP/src/instalar.sh" "$TMP/src" < /dev/null
exit $?
}
inst
INSTALAR
"""


def fontes():
    """Os arquivos como vao no pacote (o app.py vai legivel, do jeito que esta no repositorio)."""
    d = {}
    for nome in ARQUIVOS:
        with open(os.path.join(AQUI, nome), "rb") as f:
            d[nome] = f.read()
    return d


def empacota(arq):
    """tar + xz, sempre os mesmos bytes para os mesmos arquivos."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.USTAR_FORMAT) as tf:
        for nome, dados in arq.items():
            ti = tarfile.TarInfo(nome)
            ti.size = len(dados)
            ti.mtime = 0
            ti.mode = 0o644
            ti.uid = ti.gid = 0
            ti.uname = ti.gname = ""
            tf.addfile(ti, io.BytesIO(dados))
    f = [{"id": lzma.FILTER_LZMA2, "preset": 9 | lzma.PRESET_EXTREME}]
    gz = lzma.compress(buf.getvalue(), format=lzma.FORMAT_XZ, check=lzma.CHECK_CRC32, filters=f)
    assert lzma.decompress(gz) == buf.getvalue()
    return gz


def pacote():
    return empacota({n: d for n, d in fontes().items()})


def monta_bloco(gz, commit=COMMIT_TESTE):
    return (MODELO.replace("@@REPO@@", REPO).replace("@@COMMIT@@", commit).replace("@@CAMINHO@@", CAMINHO_PACOTE)
            .replace("@@HASH@@", hashlib.sha256(gz).hexdigest()))


def valida(bloco):
    erros = []
    if not bloco.endswith("\n"):
        erros.append("falta newline final")
    b = bloco.encode("utf-8")
    if any(c > 127 for c in b):
        erros.append("tem byte fora do ASCII")
    if "!" in bloco:
        erros.append("tem '!'")
    if "\t" in bloco:
        erros.append("tem TAB")
    if "\r" in bloco:
        erros.append("tem CR")
    if max(len(x) for x in bloco.split("\n")) > 200:
        erros.append("linha com mais de 200 colunas")
    if len(b) >= 25000:
        erros.append("bloco com %d bytes (limite 25000)" % len(b))
    if not bloco.startswith("# "):
        erros.append("primeira linha nao e comentario")
    if "@@" in bloco:
        erros.append("sobrou marcador @@")
    for nome in ("instalar.sh",):
        with open(os.path.join(AQUI, nome), "rb") as f:
            inst = f.read()
        if any(c > 127 for c in inst) or b"!" in inst or b"\t" in inst or b"\r" in inst:
            erros.append("%s tem byte fora do ASCII, '!', TAB ou CR" % nome)
        if max(len(x) for x in inst.split(b"\n")) > 200:
            erros.append("%s tem linha com mais de 200 colunas" % nome)
        if not inst.rstrip().endswith(b"# FIM-DO-INSTALADOR"):
            erros.append("instalar.sh sem a marca final")
        r0 = subprocess.run(["bash", "-n", os.path.join(AQUI, nome)], capture_output=True)
        if r0.returncode != 0:
            erros.append("bash -n %s: %s" % (nome, r0.stderr.decode()[:200]))
    r = subprocess.run(["bash", "-n"], input=bloco.encode(), capture_output=True)
    if r.returncode != 0:
        erros.append("bash -n: %s" % r.stderr.decode()[:200])
    try:
        import build_html
        if os.path.exists(build_html.ESBUILD):
            if build_html.construir() != open(os.path.join(AQUI, "index.html"), encoding="utf-8").read():
                erros.append("index.html esta desatualizado em relacao ao index.src.html (rode build_html.py)")
        else:
            print("aviso: esbuild nao encontrado, nao conferi se o index.html esta em dia")
    except ImportError:
        pass
    return erros


def main():
    args = sys.argv[1:]
    if args[:1] == ["pacote"]:
        gz = pacote()
        os.makedirs(os.path.join(AQUI, "pacote"), exist_ok=True)
        with open(os.path.join(AQUI, CAMINHO_PACOTE), "wb") as f:
            f.write(gz)
        print("OK: %s (%d bytes, sha256 %s)" % (CAMINHO_PACOTE, len(gz), hashlib.sha256(gz).hexdigest()))
        return 0
    if args[:1] == ["bloco"] and len(args) >= 2 and re.fullmatch(r"[0-9a-f]{40}", args[1]):
        commit = args[1]
        saida = args[2] if len(args) > 2 else os.path.join(AQUI, "midias-bloco.txt")
        # o pacote que esta no GitHub nesse commit tem de ser o que o hash do bloco confere
        r = subprocess.run(["git", "-C", AQUI, "show", "%s:%s" % (commit, CAMINHO_PACOTE)], capture_output=True)
        if r.returncode != 0:
            print("nao achei %s no commit %s" % (CAMINHO_PACOTE, commit))
            return 1
        no_git = r.stdout
        if no_git != pacote():
            print("o pacote do commit nao e o que os arquivos de hoje geram (rode 'pacote', commit e push de novo)")
            return 1
        bloco = monta_bloco(no_git, commit)
        erros = valida(bloco)
        if erros:
            print("BLOCO REPROVADO:")
            for e in erros:
                print(" -", e)
            return 1
        with open(saida, "w", newline="\n") as f:
            f.write(bloco)
        print("OK: %s (%d bytes; pacote %d bytes, sha256 %s)" % (saida, len(bloco.encode()), len(no_git), hashlib.sha256(no_git).hexdigest()))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
