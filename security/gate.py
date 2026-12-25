#!/usr/bin/env python3
"""Puerta de seguridad automatica (kit de seguridad de Katherine).

python3 security/gate.py --local   (antes de cada push, desde el hook)
python3 security/gate.py --ci      (en GitHub Actions)
Sale con codigo 1 si cualquier control falla. Nada se aprueba a mano aqui.
"""
import datetime, json, os, re, subprocess, sys

ROOT_FILES_GITIGNORE = [".env", "*.pem", "*.key", "secrets/"]
fails, oks = [], []


def check(ok, label, detail=""):
    (oks if ok else fails).append(label + (f" -> {detail}" if detail and not ok else ""))


def git(*a):
    return subprocess.run(["git", *a], capture_output=True, text=True).stdout.strip()


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "--local"
    today = datetime.date.today()

    # 1. Excepciones: todas con motivo, riesgo, aprobacion y fecha; ninguna vencida.
    path = "security/exceptions.json"
    if os.path.exists(path):
        try:
            data = json.load(open(path, encoding="utf-8"))
            bad = []
            for i, e in enumerate(data):
                miss = [k for k in ("regla", "motivo", "riesgo", "aprobo", "vence") if not str(e.get(k, "")).strip()]
                if miss:
                    bad.append(f"#{i} sin {','.join(miss)}")
                    continue
                try:
                    if datetime.date.fromisoformat(e["vence"]) < today:
                        bad.append(f"#{i} '{e['regla']}' vencio el {e['vence']}")
                except ValueError:
                    bad.append(f"#{i} fecha invalida")
            check(not bad, "excepciones vigentes y completas", "; ".join(bad))
        except (ValueError, TypeError) as err:
            check(False, "excepciones legibles", str(err))
    else:
        check(False, "security/exceptions.json existe (puede ser [])")

    # 2. El proyecto declara su bitacora de seguridad privada, sin enlaces ni identificadores de Notion.
    sec = next((p for p in ("docs/SECURITY.md", "SECURITY.md") if os.path.exists(p)), None)
    text = open(sec, encoding="utf-8").read() if sec else ""
    check(bool(re.search(r"Bit[aá]cora de seguridad:\s*privada", text)), "SECURITY.md declara 'Bitacora de seguridad: privada'")
    check(not re.search(r"(?i)notion\.(so|com|site)/|notion-sha256:|(?<![0-9a-f])[0-9a-f]{32}(?![0-9a-f])", text),
          "SECURITY.md sin enlaces ni identificadores de Notion")

    # 3. .gitignore minimo.
    gi = open(".gitignore", encoding="utf-8").read().split("\n") if os.path.exists(".gitignore") else []
    missing = [x for x in ROOT_FILES_GITIGNORE if x not in [l.strip() for l in gi]]
    check(not missing, ".gitignore minimo", "faltan " + ", ".join(missing))

    # 4. .env.example: las variables de secretos van vacias (la configuracion publica puede tener valor).
    if os.path.exists(".env.example"):
        secret_name = re.compile(r"(?i)key|secret|token|passw|pwd|pass$|salt|private|credential|dsn|database_url|_url_with")
        filled = [l.split("=")[0].strip() for l in open(".env.example", encoding="utf-8")
                  if "=" in l and not l.lstrip().startswith("#") and l.split("=", 1)[1].strip()
                  and secret_name.search(l.split("=")[0])
                  and not re.fullmatch(r"\d+|true|false", l.split("=", 1)[1].strip(), re.I)]
        check(not filled, ".env.example sin valores en variables de secretos", "con valor: " + ", ".join(filled))

    # 5. Secretos y archivos prohibidos en todo el historial.
    r = subprocess.run([sys.executable, "-I", "security/scan_secrets.py", "--history"], capture_output=True, text=True)
    check(r.returncode == 0, "historial sin secretos ni archivos prohibidos", r.stdout.strip().split("\n")[0])

    # 6. CI: permisos minimos y acciones fijadas por SHA completo.
    wf_dir = ".github/workflows"
    wfs = [os.path.join(wf_dir, f) for f in os.listdir(wf_dir)] if os.path.isdir(wf_dir) else []
    check(bool(wfs), "hay workflows de CI")
    for wf in wfs:
        t = open(wf, encoding="utf-8").read()
        unpinned = [u for u in re.findall(r"uses:\s*([^\s#]+)", t) if not re.search(r"@[0-9a-f]{40}$", u) and not u.startswith("./")]
        check(not unpinned, f"{wf}: acciones fijadas por SHA", ", ".join(unpinned))
        check(bool(re.search(r"permissions:\s*\n\s*contents:\s*read", t)), f"{wf}: permissions contents: read")
        check("pull_request_target" not in t, f"{wf}: sin pull_request_target")
        top = t.split("\njobs:")[0]
        check(not re.search(r"write-all|contents:\s*write", top), f"{wf}: sin permisos de escritura globales (solo por job)")

    # 7. Solo local: el hook esta activo en este clon.
    if mode == "--local":
        check(git("config", "core.hooksPath") == ".githooks", "hooks activos (core.hooksPath=.githooks)",
              "corre: bash scripts/install-hooks.sh")

    for o in oks:
        print("OK   ", o)
    for f in fails:
        print("FALLA", f)
    print(f"\nPuerta: {'BLOQUEADO' if fails else 'APROBADO'} ({len(oks)} ok, {len(fails)} fallas)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
