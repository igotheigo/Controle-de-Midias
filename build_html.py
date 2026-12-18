#!/usr/bin/env python3
"""Gera index.html (o que vai para a VM) a partir de index.src.html (o legivel).

Minifica o CSS (esbuild), o JS (terser, dentro de uma funcao para encurtar os nomes) e o HTML (html-minifier-terser)
so para caber no bloco de 25 KB; nada muda no comportamento. Os testes usam calc e carrega: o fonte os expoe em window.
Uso: python3 build_html.py [--check]   (--check: so confere se index.html esta em dia)
"""
import os
import re
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
BIN = os.environ.get("MINI_BIN") or "/tmp/claude-0/-home-claude/a739eb99-c8be-5090-8363-39c46bf38d18/scratchpad/tools/node_modules/.bin"
ESBUILD = os.environ.get("ESBUILD") or BIN + "/esbuild"
TERSER = BIN + "/terser"
HTMLMIN = BIN + "/html-minifier-terser"


def mini(codigo, tipo):
    r = subprocess.run([ESBUILD, "--minify", "--charset=utf8", "--loader=" + tipo, "--log-level=warning"],
                       input=codigo.encode("utf-8"), capture_output=True)
    if r.returncode != 0:
        raise SystemExit("esbuild falhou: " + r.stderr.decode()[:500])
    return r.stdout.decode("utf-8").strip()


def rodar(cmd, codigo):
    r = subprocess.run(cmd, input=codigo.encode("utf-8"), capture_output=True)
    if r.returncode != 0:
        raise SystemExit("%s falhou: %s" % (os.path.basename(cmd[0]), r.stderr.decode()[:500]))
    return r.stdout.decode("utf-8").strip()


def construir():
    s = open(os.path.join(AQUI, "index.src.html"), encoding="utf-8").read()
    m = re.search(r"<style>\n(.*?)\n</style>", s, re.S)
    css = mini(m.group(1), "css")
    s = s[:m.start()] + "<style>" + css + "</style>" + s[m.end():]
    m = re.search(r"<script>\n(.*?)\n</script>", s, re.S)
    js = rodar([TERSER, "--compress", "passes=3,unsafe=true,unsafe_arrows=true", "--mangle"], "(()=>{" + m.group(1) + "\n})()")
    if "</script" in js.lower():
        raise SystemExit("o JS tem </script")
    s = s[:m.start()] + "<script>" + js + "</script>" + s[m.end():]
    marca = "<!-- FIM-DO-HTML-MIDIAS -->"
    s = s.replace(marca, "").rstrip()
    ini, fim = s.index("<script>"), s.index("</script>")
    js = s[ini:fim + 9]
    s = rodar([HTMLMIN, "--collapse-whitespace", "--remove-attribute-quotes", "--remove-redundant-attributes",
               "--collapse-boolean-attributes"], s[:ini] + "@@JS@@" + s[fim + 9:])
    if s.count("@@JS@@") != 1:
        raise SystemExit("o minificador de HTML mexeu no marcador do script")
    s = s.replace("@@JS@@", js)
    return s + "\n" + marca + "\n"


if __name__ == "__main__":
    novo = construir()
    alvo = os.path.join(AQUI, "index.html")
    if "--check" in sys.argv:
        atual = open(alvo, encoding="utf-8").read() if os.path.exists(alvo) else ""
        print("index.html em dia" if atual == novo else "index.html DESATUALIZADO")
        sys.exit(0 if atual == novo else 1)
    open(alvo, "w", encoding="utf-8", newline="\n").write(novo)
    print("index.html: %d bytes (fonte: %d)" % (len(novo.encode()), os.path.getsize(os.path.join(AQUI, "index.src.html"))))
