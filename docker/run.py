"""Lanceur des moteurs existants, sans inventer de nouveaux résultats."""
import os
import subprocess
import sys

PY = sys.executable

def flag(name, default="0"):
    value = os.getenv(name, default)
    if value not in ("0", "1"):
        raise ValueError(f"{name} doit valoir 0 ou 1")
    return value == "1"

def execute(*args):
    return subprocess.call([PY, *args])

def main(argv):
    mode, *extra = argv or ["investigation"]
    if mode in ("missions", "import"):
        return execute("-m", "genealogie.import_scan", mode, *extra)
    if mode == "doctor":
        return execute("-m", "genealogie", "doctor", *extra)
    if mode == "test":
        return execute("-m", "unittest", "discover", "-s", "tests", "-v", *extra)
    if mode == "plan":
        return execute("-m", "genealogie", "plan", *extra)
    if mode == "analyse":
        # L'ancien moteur peut relire le corpus. Action explicitement demandée.
        if "--offline" not in extra:
            extra.insert(0, "--offline")
        return execute("-m", "genealogie", "run", *extra)
    if mode not in ("investigation", "legacy"):
        raise ValueError("Modes : investigation, legacy, doctor, test, plan, analyse")
    module = "genealogie.investigate" if mode == "investigation" else "genealogie.auto"
    if "--help" in extra or "-h" in extra:
        return execute("-m", module, *extra)
    rounds = int(os.getenv("GENEALOGIE_ROUNDS", "20"))
    budget = int(os.getenv("GENEALOGIE_BUDGET", "24"))
    if not 1 <= rounds <= 30 or not 1 <= budget <= 120:
        raise ValueError("Bornes : 1-30 cycles, 1-120 recherches")
    args = ["-m", module, "--rounds", str(rounds), "--budget", str(budget)]
    if flag("GENEALOGIE_OFFLINE") and "--offline" not in extra:
        args.append("--offline")
    if flag("GENEALOGIE_VISION", "1") and "--vision" not in extra:
        args.append("--vision")
    if flag("GENEALOGIE_RETRY_BLOCKED") and "--retry-blocked" not in extra:
        args.append("--retry-blocked")
    args += extra
    if mode == "investigation" and "--offline" not in args and not os.getenv("TAVILY_API_KEY", "").strip():
        raise ValueError("TAVILY_API_KEY absent : renseigner .env ou activer GENEALOGIE_OFFLINE=1")
    if "--vision" in args:
        import requests
        from genealogie.vision import MODEL, request
        with requests.Session() as session:
            session.trust_env = False
            models = request(session, "/api/tags").get("models", [])
            if not any((m.get("name") == MODEL or m.get("model") == MODEL) and m.get("digest") for m in models):
                raise ValueError("Modèle de vision local absent : " + MODEL)
    print("=== Diagnostic OCR ===", flush=True)
    if execute("-m", "genealogie", "doctor"):
        return 2
    print("=== Tests automatisés (aucune découverte historique) ===", flush=True)
    # Capture fixture stdout to avoid confusing it with real campaign discoveries.
    result = subprocess.run([PY, "-m", "unittest", "discover", "-s", "tests", "-v"], stdout=subprocess.PIPE, text=True)
    if result.returncode:
        print(result.stdout, file=sys.stderr)
        return 2
    print("=== Campagne réelle, bornée, sans modification de l'arbre ===", flush=True)
    # Remplacement du processus : SIGTERM arrive directement au moteur.
    os.execv(PY, [PY, *args])

if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"Erreur de lancement : {exc}", file=sys.stderr)
        sys.exit(2)
