#!/usr/bin/env python3
"""Detector de secretos sin dependencias (kit de seguridad de Katherine).

Modos:  --staged  (lo que va a entrar en el commit)
        --history (todos los commits de todas las ramas)
        --tree    (archivos actuales)
Nunca imprime el valor encontrado: solo archivo, linea, regla y largo.
Sale con codigo 1 si encuentra algo. Falsos positivos: security/allowlist.txt
con lineas "ruta|regla|motivo" (el motivo es obligatorio).
"""
import fnmatch, os, re, subprocess, sys

RULES = {
    "aws-key": r"AKIA[0-9A-Z]{16}",
    "stripe-live": r"[rs]k_live_[0-9A-Za-z]{10,}",
    "openai-anthropic": r"sk-(?:ant-|proj-)?[A-Za-z0-9_\-]{20,}",
    "github-token": r"gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}",
    "slack-token": r"xox[baprs]-[A-Za-z0-9-]{10,}",
    "google-api-key": r"AIza[0-9A-Za-z_\-]{35}",
    "groq-key": r"gsk_[A-Za-z0-9]{20,}",
    "cloudflare-token": r"(?i)cf[_-]?api[_-]?token\s*[:=]\s*['\"][A-Za-z0-9_\-]{30,}['\"]",
    "private-key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "db-url-with-password": r"(?i)(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis)://[^:\s/]+:[^@\s]{4,}@",
    "generic-secret": r"(?i)(?:passw(?:or)?d|pwd|secret|api[_-]?key|token|smtp_pass)[\"']?\s*[:=]\s*[\"'][^\"'\s]{8,}[\"']",
}
GENERIC = {"generic-secret"}
SAFE = re.compile(r"(?i)example|fake|dummy|changeme|placeholder|your[_-]|xxx|<|\$\{|getenv|environ|process\.env")
FORBIDDEN = [".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "id_rsa", "id_ed25519",
             "credentials.json", "*.sqlite", "*.sqlite3", "*.db", "*.sql", "glaw-secreto.php"]
ALLOWED_NAMES = {".env.example"}
SKIP = re.compile(r"\.(png|jpe?g|gif|webp|ico|woff2?|ttf|otf|mp4|mp3|pdf|zip|gz)$|package-lock\.json$")


def git(*a, binary=False):
    r = subprocess.run(["git", *a], capture_output=True)
    return r.stdout if binary else r.stdout.decode("utf-8", "replace")


def allowlist():
    entries = set()
    if os.path.exists("security/allowlist.txt"):
        for n, line in enumerate(open("security/allowlist.txt", encoding="utf-8"), 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = [p.strip() for p in line.split("|")]
            if len(parts) != 3 or not parts[2]:
                print(f"allowlist.txt:{n}: falta el motivo; la entrada no cuenta")
                continue
            if parts[1] not in GENERIC:
                print(f"allowlist.txt:{n}: la regla '{parts[1]}' no se puede silenciar (solo generic-secret)")
                continue
            entries.add((parts[0], parts[1]))
    return entries


def forbidden(path):
    name = os.path.basename(path)
    if name in ALLOWED_NAMES:
        return False
    return any(fnmatch.fnmatch(name, p) for p in FORBIDDEN)


def scan_text(path, text, allow, where, out):
    for rule, rx in RULES.items():
        if (path, rule) in allow:
            continue
        for m in re.finditer(rx, text):
            if rule in GENERIC and SAFE.search(m.group(0)):
                continue
            line = text.count("\n", 0, m.start()) + 1
            out.add(f"{where}{path}:{line} regla={rule} largo={len(m.group(0))}")


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "--staged"
    allow, out = allowlist(), set()
    if mode == "--staged":
        files = git("diff", "--cached", "--name-only", "--diff-filter=ACMR").split()
        for p in files:
            if forbidden(p):
                out.add(f"{p} regla=archivo-prohibido")
                continue
            if not SKIP.search(p):
                scan_text(p, git("show", f":{p}"), allow, "", out)
    elif mode == "--tree":
        for p in git("ls-files").split("\n"):
            if not p:
                continue
            if forbidden(p):
                out.add(f"{p} regla=archivo-prohibido")
            elif not SKIP.search(p) and os.path.isfile(p):
                scan_text(p, open(p, encoding="utf-8", errors="replace").read(), allow, "", out)
    elif mode == "--history":
        seen = {}
        for line in git("rev-list", "--all", "--objects").split("\n"):
            parts = line.split(" ", 1)
            if len(parts) == 2:
                seen.setdefault(parts[0], parts[1])
        # Un solo proceso de git para todo el historial (rapido en repos grandes).
        check = subprocess.run(["git", "cat-file", "--batch-check=%(objectname) %(objecttype) %(objectsize)"],
                               input="\n".join(seen) + "\n", capture_output=True, text=True).stdout.split("\n")
        blobs = []
        for line in check:
            f = line.split()
            if len(f) == 3 and f[1] == "blob":
                p = seen[f[0]]
                if forbidden(p):
                    out.add(f"historial:{p} regla=archivo-prohibido")
                elif not SKIP.search(p) and int(f[2]) <= 2_000_000:
                    blobs.append(f[0])
        proc = subprocess.Popen(["git", "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        for sha in blobs:
            proc.stdin.write((sha + "\n").encode()); proc.stdin.flush()
            header = proc.stdout.readline().split()
            size = int(header[2])
            data = proc.stdout.read(size); proc.stdout.read(1)
            scan_text(seen[sha], data.decode("utf-8", "replace"), allow, f"historial(blob {sha[:7]}):", out)
        proc.stdin.close(); proc.wait()
    else:
        print("uso: scan_secrets.py --staged | --tree | --history")
        return 2
    for f in sorted(out):
        print("SECRETO:", f)
    if out:
        print(f"\n{len(out)} hallazgo(s). No se muestra ningun valor. Si es real: rotar la llave primero.")
        return 1
    print(f"scan_secrets {mode}: sin hallazgos")
    return 0


if __name__ == "__main__":
    sys.exit(main())
