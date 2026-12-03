"""Per-portal credentials in Windows Credential Manager (never in files).

  python pipeline/creds.py new <portal-domain>   -> creates + prints a unique strong password
  python pipeline/creds.py get <portal-domain>   -> prints stored password (exit 1 if none)
  python pipeline/creds.py list                  -> portals with accounts
"""
import json, secrets, string, sys
import keyring
from browser import ROOT

SERVICE = "job-pipeline"
INDEX = ROOT / "data" / "accounts.json"  # portal names + username only, no passwords


def _index():
    return json.loads(INDEX.read_text()) if INDEX.exists() else {}


def new(portal):
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*-_"
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(18))
        if any(c.islower() for c in pw) and any(c.isupper() for c in pw) and any(c.isdigit() for c in pw) and any(c in "!@#$%^&*-_" for c in pw):
            break
    keyring.set_password(SERVICE, portal, pw)
    idx = _index(); idx[portal] = {"username": json.loads((ROOT / "data" / "answers.json").read_text(encoding="utf-8"))["email"]}
    INDEX.write_text(json.dumps(idx, indent=2))
    return pw


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "list":
        print(json.dumps(_index(), indent=2))
    elif cmd == "get":
        pw = keyring.get_password(SERVICE, sys.argv[2])
        print(pw) if pw else sys.exit(1)
    elif cmd == "new":
        print(new(sys.argv[2]))
