"""Walk one artwork version through the five approval steps, for demos and smoke tests.

Logs in through the API as each seeded reviewer in turn and approves while it is that role's turn.
The demo password is read from SEED_USER_PASSWORD in the environment, or asked for without echo.
It is never printed and never taken as a command-line argument.

    python scripts/approve_chain.py                      # A02, latest version, live app
    python scripts/approve_chain.py --code A05 --base-url http://127.0.0.1:8000
"""

from __future__ import annotations

import argparse
import getpass
import os
import sys

import httpx

LIVE_URL = "https://pack-artwork-checker.onrender.com"
CHAIN = [
    ("design_lead", "design.lead@example.com"),
    ("brand_manager", "brand@example.com"),
    ("regulatory", "regulatory@example.com"),
    ("quality", "quality@example.com"),
    ("print_vendor", "print.vendor@example.com"),
]


def detail(response: httpx.Response) -> str:
    try:
        return str(response.json().get("detail", response.text))
    except ValueError:
        return response.text[:200]


def latest_version(client: httpx.Client, token: str, code: str, version_no: int | None) -> dict:
    r = client.get(f"/api/artworks/{code}", headers={"Authorization": f"Bearer {token}"})
    if r.status_code != 200:
        sys.exit(f"Could not read artwork {code}: {r.status_code} {detail(r)}")
    versions = r.json()["versions"]
    if version_no is not None:
        versions = [v for v in versions if v["version_no"] == version_no]
    if not versions:
        sys.exit(f"Artwork {code} has no such version")
    return max(versions, key=lambda v: v["version_no"])


def login(client: httpx.Client, email: str, password: str) -> str:
    r = client.post("/api/login", json={"email": email, "password": password})
    if r.status_code != 200:
        sys.exit(f"Login failed for {email}: {r.status_code} {detail(r)}")
    return r.json()["token"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-url", default=LIVE_URL)
    parser.add_argument("--code", default="A02", help="artwork code (default A02)")
    parser.add_argument("--version", type=int, default=None, help="version number (default: latest)")
    parser.add_argument("--comment", default=None, help="comment saved with every approval")
    args = parser.parse_args(argv)

    password = os.environ.get("SEED_USER_PASSWORD") or getpass.getpass("Demo users' password: ")
    with httpx.Client(base_url=args.base_url.rstrip("/"), timeout=httpx.Timeout(120, connect=30)) as client:
        for role, email in CHAIN:
            token = login(client, email, password)
            version = latest_version(client, token, args.code, args.version)
            label = f"{args.code} v{version['version_no']}"
            if version["status"] == "READY_TO_PRINT":
                print(f"{label} is already ready to print.")
                return 0
            if version["waiting_on"] != role:
                print(f"{label}: skipping {role}, it is {version['waiting_on'] or 'nobody'}'s turn")
                continue
            comment = args.comment
            if comment is None:
                findings = [f for f in (version.get("check") or {}).get("findings", []) if f["severity"] == "ERROR"]
                comment = "Reviewed. Open findings: " + (
                    "; ".join(f"rule {f['rule_id']} {f['error_type']}" for f in findings) if findings else "none"
                )
            r = client.post(
                f"/api/versions/{version['id']}/approve",
                json={"comment": comment},
                headers={"Authorization": f"Bearer {token}"},
            )
            if r.status_code != 200:
                print(f"{label}: {role} could not approve: {r.status_code} {detail(r)}")
                return 1
            print(f"{label}: approved as {role}, now {r.json()['status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
