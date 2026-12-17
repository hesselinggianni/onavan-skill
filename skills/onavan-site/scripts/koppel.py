#!/usr/bin/env python3
"""Koppel Onavan-websites aan Claude Code en Codex (één MCP-verbinding per website).

  koppel.py add              website toevoegen (vraagt de sleutel verborgen)
      --voor claude|codex|beide   alleen nodig als je niet gevraagd wilt worden
  koppel.py list             gekoppelde websites tonen
  koppel.py remove <naam>    koppeling verwijderen

Alleen de standaardbibliotheek. ONAVAN_API wijkt af van de productie-API (testen).
"""
import getpass
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

API = os.environ.get("ONAVAN_API", "https://api.onavan.com/api").rstrip("/")
PREFIX = "onavan-"


def stop(message):
    print(message, file=sys.stderr)
    sys.exit(1)


def claude():
    path = shutil.which("claude")
    if not path:
        stop("Claude Code (het commando 'claude') is niet gevonden.\n"
             "Installeer het met: npm install -g @anthropic-ai/claude-code")
    return path


# ── Codex: de verbinding staat als tabel in config.toml ─────────────────────
# `codex mcp add` kent geen vaste header, dus schrijven we de tabel zelf.

def codex_home():
    return os.environ.get("CODEX_HOME") or os.path.expanduser("~/.codex")


def codex_config():
    return os.path.realpath(os.path.join(codex_home(), "config.toml"))


def codex_read():
    try:
        with open(codex_config(), encoding="utf-8") as handle:
            return handle.read()
    except FileNotFoundError:
        return ""


def codex_save(text):
    path = codex_config()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    mode = os.stat(path).st_mode & 0o777 if os.path.exists(path) else 0o600
    temporary = path + ".onavan-tmp"
    with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode), "w", encoding="utf-8") as handle:
        handle.write(text)
    os.chmod(temporary, mode)
    os.replace(temporary, path)


def codex_without(text, server):
    """De TOML-tekst zonder [mcp_servers.<server>] en zijn subtabellen; de rest blijft letterlijk staan."""
    ours = re.compile(r'^mcp_servers\.(?:"%s"|%s)(\..*)?$' % (re.escape(server), re.escape(server)))
    keep, skipping = [], False
    for line in text.splitlines(True):
        header = re.match(r"^\[\[?\s*([^\]]+?)\s*\]\]?\s*(#.*)?$", line.rstrip("\r\n"))
        if header:
            skipping = bool(ours.match(header.group(1)))
        if not skipping:
            keep.append(line)
    return "".join(keep)


def codex_add(server, url, key):
    rest = codex_without(codex_read(), server).rstrip("\n")
    block = '[mcp_servers.%s]\nurl = "%s"\nhttp_headers = { "Authorization" = "Bearer %s" }\n' % (server, url, key)
    codex_save((rest + "\n\n" if rest else "") + block)


def codex_sites():
    return re.findall(r'^\[mcp_servers\."?(%s[a-z0-9-]+)"?\]' % PREFIX, codex_read(), re.MULTILINE)


def installed():
    """Welke programma's staan er op deze computer?"""
    found = []
    if shutil.which("claude"):
        found.append("claude")
    if shutil.which("codex") or os.path.isdir(codex_home()):
        found.append("codex")
    return found


def choose(wanted):
    if wanted in ("claude", "codex"):
        return [wanted]
    if wanted == "beide":
        return ["claude", "codex"]
    found = installed()
    if not found:
        stop("Geen Claude Code of Codex gevonden. Installeer er een, of kies met --voor claude|codex.")
    if len(found) == 1:
        return found
    answer = input("Koppelen aan Claude Code, Codex of beide? [beide]: ").strip().lower() or "beide"
    if answer not in ("claude", "codex", "beide"):
        stop("Kies claude, codex of beide. Niets opgeslagen.")
    return choose(answer)


def clean_domain(value):
    """'https://Bakkerij.onavan.com/contact' wordt 'bakkerij.onavan.com'."""
    domain = re.sub(r"^[a-z]+://", "", value.strip().lower()).split("/")[0].split("?")[0]
    domain = domain.split(":")[0]
    if not re.match(r"^[a-z0-9.-]+$", domain):
        stop("Dit is geen geldig webadres: %r" % value)
    return domain


def clean_name(value):
    name = re.sub(r"[^a-z0-9-]+", "-", value.strip().lower()).strip("-")
    if name.startswith(PREFIX):
        name = name[len(PREFIX):]
    if not name:
        stop("Geef een korte naam, bijvoorbeeld: bakkerij")
    return name[:40]


def rpc(url, key, method, params=None, number=1):
    body = json.dumps({"jsonrpc": "2.0", "id": number, "method": method, "params": params or {}}).encode()
    request = urllib.request.Request(url, data=body, headers={
        "Authorization": "Bearer " + key,
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "User-Agent": "onavan-koppel/1.0",
    })
    with urllib.request.urlopen(request, timeout=30) as response:
        reply = json.loads(response.read().decode())
    if "error" in reply:
        raise ValueError(reply["error"].get("message", "onbekende fout"))
    return reply.get("result", {})


def check(url, key):
    """Controleert adres en sleutel en geeft de site-informatie terug."""
    try:
        rpc(url, key, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                     "clientInfo": {"name": "onavan-koppel", "version": "1.0"}})
        result = rpc(url, key, "tools/call", {"name": "site_info", "arguments": {}}, 2)
    except urllib.error.HTTPError as error:
        if error.code == 401:
            stop("De sleutel klopt niet, is ingetrokken of is verlopen.")
        if error.code == 404:
            stop("Niet gevonden. Klopt het webadres, en staat de koppeling al aan op de server?")
        stop("De server gaf fout %s. Probeer het later opnieuw." % error.code)
    except (urllib.error.URLError, OSError) as error:
        stop("Geen verbinding met %s: %s" % (url, error))
    except ValueError as error:
        stop("Onverwacht antwoord van de server: %s" % error)

    text = "".join(part.get("text", "") for part in result.get("content", []))
    if result.get("isError"):
        stop("De sleutel werkt, maar de site kon niet gelezen worden: %s" % text)
    try:
        return json.loads(text)
    except ValueError:
        return {}


def add(wanted=None):
    targets = choose(wanted)
    cli = claude() if "claude" in targets else None
    domain = clean_domain(input("Webadres van de website (bv. bakkerij.onavan.com): "))
    parts = domain.split(".")
    suggestion = clean_name(parts[1] if parts[0] == "www" and len(parts) > 1 else parts[0])
    name = clean_name(input("Korte naam voor deze website [%s]: " % suggestion) or suggestion)
    key = getpass.getpass("Sleutel (begint met onv_, wordt niet getoond): ").strip()
    if not re.match(r"^onv_[A-Za-z0-9]+$", key):
        stop("Een sleutel begint met onv_ en heeft alleen letters en cijfers. Niets opgeslagen.")

    url = "%s/public/%s/mcp" % (API, domain)
    info = check(url, key)

    print("\nVerbonden met: %s" % (info.get("site_name") or domain))
    rights = info.get("this_key", {})
    if rights:
        print("Rechten: %s" % ", ".join(rights.get("rights", [])))
        if rights.get("expires_at"):
            print("Sleutel verloopt op: %s" % rights["expires_at"][:10])

    server = PREFIX + name
    exists_claude = cli and subprocess.run([cli, "mcp", "get", server], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    if exists_claude or ("codex" in targets and server in codex_sites()):
        if input("\n'%s' bestaat al. Vervangen? [j/N] " % server).strip().lower() not in ("j", "ja"):
            stop("Niets gewijzigd.")

    if cli:
        if exists_claude:
            subprocess.run([cli, "mcp", "remove", "--scope", "user", server], stdout=subprocess.DEVNULL)
        # Uitvoer niet tonen: die kan de sleutel herhalen.
        done = subprocess.run(
            [cli, "mcp", "add", "--scope", "user", "--transport", "http", server, url,
             "--header", "Authorization: Bearer " + key],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, universal_newlines=True)
        if done.returncode != 0:
            stop("Opslaan in Claude Code is mislukt: %s" % done.stderr.replace(key, "onv_…").strip())
        print("Opgeslagen in Claude Code.")
    if "codex" in targets:
        codex_add(server, url, key)
        print("Opgeslagen in Codex (%s)." % codex_config())

    print("\nKlaar. Start een nieuwe sessie en vraag bijvoorbeeld:")
    print('  "Laat de pagina\'s van %s zien"' % (info.get("site_name") or name))


def list_sites():
    lines = []
    if shutil.which("claude"):
        done = subprocess.run([claude(), "mcp", "list"], stdout=subprocess.PIPE, universal_newlines=True)
        lines += ["Claude Code  " + line for line in done.stdout.splitlines() if line.startswith(PREFIX)]
    lines += ["Codex        " + server for server in codex_sites()]
    print("\n".join(lines) if lines else "Nog geen websites gekoppeld. Voeg er een toe met: koppel.py add")


def remove(name):
    server = PREFIX + clean_name(name)
    gone = []
    if shutil.which("claude"):
        done = subprocess.run([claude(), "mcp", "remove", "--scope", "user", server],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if done.returncode == 0:
            gone.append("Claude Code")
    if server in codex_sites():
        codex_save(codex_without(codex_read(), server))
        gone.append("Codex")
    if not gone:
        stop("'%s' is niet gevonden. Bekijk de namen met: koppel.py list" % server)
    print("Verwijderd uit %s: %s. De sleutel zelf blijft geldig tot de eigenaar hem intrekt." % (" en ".join(gone), server))


def main(args):
    if args == ["add"]:
        add()
    elif len(args) == 3 and args[:2] == ["add", "--voor"] and args[2] in ("claude", "codex", "beide"):
        add(args[2])
    elif args[:1] == ["list"] and len(args) == 1:
        list_sites()
    elif args[:1] == ["remove"] and len(args) == 2:
        remove(args[1])
    else:
        stop(__doc__)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (KeyboardInterrupt, EOFError):
        stop("\nAfgebroken. Niets gewijzigd.")
