"""HTTPS entry point for a local Proxmox VE node."""
import os
from pathlib import Path

import uvicorn
from dotenv import load_dotenv


def certificate(directory=Path("/etc/pve/local")):
    cert = os.getenv("DASHBOARD_CERT")
    key = os.getenv("DASHBOARD_KEY")
    if cert or key:
        if not (cert and key):
            raise ValueError("DASHBOARD_CERT und DASHBOARD_KEY gemeinsam setzen")
        pair = Path(cert), Path(key)
    else:
        pair = directory / "pveproxy-ssl.pem", directory / "pveproxy-ssl.key"
        if not any(path.exists() for path in pair):
            pair = directory / "pve-ssl.pem", directory / "pve-ssl.key"
    for path in pair:
        if not path.is_file():
            raise FileNotFoundError(f"HTTPS benötigt {path}. Zertifikat und Schlüssel prüfen.")
    return pair


if __name__ == "__main__":
    load_dotenv(interpolate=False)
    cert, key = certificate()
    uvicorn.run("main:app", host=os.getenv("DASHBOARD_HOST", "127.0.0.1"),
                port=int(os.getenv("DASHBOARD_PORT", "8000")),
                ssl_certfile=str(cert), ssl_keyfile=str(key), proxy_headers=False)
