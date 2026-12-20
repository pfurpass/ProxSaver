import time
import threading
from fastapi import Request, Response
import os
import secrets
from contextlib import asynccontextmanager
from ipaddress import ip_address
from pathlib import Path
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

import requests
from apscheduler.schedulers.background import BackgroundScheduler
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, ConfigDict, Field, model_validator

from database import Database
from monitor import Monitor, diagnostic
from proxmox_client import Client, flag

load_dotenv(interpolate=False)
password = os.getenv("DASHBOARD_PASSWORD")
if (not password and os.getenv("DASHBOARD_AUTH") != "pam") or not os.getenv("PROXMOX_TOKEN_VALUE"):
    raise RuntimeError("DASHBOARD_PASSWORD und PROXMOX_TOKEN_VALUE in .env setzen")
db = Database()


def notify(message):
    url = os.getenv("WEBHOOK_URL")
    if not url:
        return
    try:
        body = {"discord": {"content": message}, "json": {"message": message},
                "telegram": {"chat_id": os.getenv("TELEGRAM_CHAT_ID"), "text": message}}
        requests.post(url, json=body[os.getenv("WEBHOOK_KIND", "json")], timeout=5,
                      allow_redirects=False).raise_for_status()
    except Exception as exc:
        db.log("Webhook-Fehler · " + type(exc).__name__)


interval = int(os.getenv("CHECK_SECONDS", "60"))
if interval < 5:
    raise ValueError("CHECK_SECONDS mindestens 5")
monitor = Monitor(db, Client(), flag("DRY_RUN", "true"), interval,
                  ZoneInfo(os.getenv("TZ", "Europe/Vienna")), notify)


@asynccontextmanager
async def lifespan(app):
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(monitor.tick, "interval", seconds=interval, coalesce=True, max_instances=1)
    scheduler.add_job(monitor.tick)
    scheduler.start()
    try:
        yield
    finally:
        scheduler.shutdown()


pam = os.getenv("DASHBOARD_AUTH", "basic") == "pam"
allowed = set(os.getenv("PAM_USERS", "root@pam").replace(" ", "").split(","))
cookie = "__Host-proxsaver"
sessions = {}
attempts = []
lock = threading.Lock()


def auth(request: Request):
    if not pam:
        return
    if request.scope["scheme"] != "https":
        raise HTTPException(403, "PAM requires HTTPS")
    if request.url.path == "/login":
        return
    with lock:
        if sessions.get(request.cookies.get(cookie), 0) <= time.monotonic():
            raise HTTPException(401, "Session expired")


def basic(credentials: HTTPBasicCredentials = Depends(HTTPBasic())):
    if credentials.username != "admin" or not secrets.compare_digest(
            credentials.password.encode(), password.encode()):
        raise HTTPException(401, headers={"WWW-Authenticate": "Basic"})


app = FastAPI(lifespan=lifespan, dependencies=[Depends(auth if pam else basic)], docs_url=None,
              redoc_url=None, openapi_url=None)


@app.post("/login")
def login(request: Request, response: Response, body: dict):
    if not pam or request.headers.get("x-proxsaver") != "1":
        raise HTTPException(403)
    now = time.monotonic()
    with lock:
        attempts[:] = [t for t in attempts if t > now-60]
        if len(attempts) >= 10:
            raise HTTPException(429)
        attempts.append(now)
    user = str(body.get("user", "")).strip()
    if "@" not in user:
        user += "@pam"
    if user not in allowed or not user.endswith("@pam") or not body.get("password"):
        raise HTTPException(401)
    host = os.environ["PROXMOX_HOST"]
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    url = f"https://{host}:{int(os.getenv('PROXMOX_PORT','8006'))}/api2/json/access/ticket"
    payload = {"username": user, "password": str(body["password"])}
    if body.get("otp"):
        payload["otp"] = str(body["otp"])
    try:
        result = requests.post(url, data=payload, timeout=10, allow_redirects=False,
                               verify=os.getenv("PROXMOX_CA_FILE") or True)
        if result.status_code != 200:
            raise HTTPException(401 if result.status_code < 500 else 502)
        info = result.json().get("data") or {}
    except (requests.RequestException, ValueError):
        raise HTTPException(502) from None
    if (info.get("username") != user or info.get("NeedTFA")
            or not str(info.get("ticket", "")).startswith(f"PVE:{user}:")):
        raise HTTPException(401)
    sid = secrets.token_urlsafe(32)
    with lock:
        for old in list(sessions):
            if sessions[old] <= now:
                sessions.pop(old)
        sessions[sid] = now + 1800
    response.set_cookie(cookie, sid, max_age=1800, secure=True, httponly=True, samesite="strict")
    return {"ok": True}


@app.post("/logout")
def logout(request: Request, response: Response):
    if request.headers.get("x-proxsaver") != "1":
        raise HTTPException(403)
    with lock:
        sessions.pop(request.cookies.get(cookie), None)
    response.delete_cookie(cookie, secure=True, httponly=True, samesite="strict")
    return {"ok": True}


Clock = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    name: str
    enabled: bool = False
    action: Literal["shutdown", "suspend"] = "shutdown"
    minutes: int = Field(30, ge=1, le=1440)
    grace: int = Field(15, ge=0, le=10080)
    cpu: float | None = Field(5, gt=0, le=100)
    traffic: float | None = Field(10, gt=0)
    ip: str = ""
    port: int | None = Field(None, ge=1, le=65535)
    night: bool = False
    begin: Clock = "00:00"
    end: Clock = "06:00"
    wake: bool = False

    @model_validator(mode="after")
    def validate_checks(self):
        if self.ip:
            self.ip = str(ip_address(self.ip))
        elif self.port or (self.cpu is None and self.traffic is None):
            raise ValueError("IP oder Messwert fehlt")
        if self.night and self.begin == self.end:
            raise ValueError("Ungültiges Zeitfenster")
        return self


@app.middleware("http")
async def headers(request, call_next):
    if pam and request.url.path == "/" and request.scope["scheme"] == "https" and sessions.get(
            request.cookies.get(cookie), 0) <= time.monotonic():
        response = FileResponse(Path(__file__).parent / "templates/login.html")
    else:
        response = await call_next(request)
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/")
def index():
    return FileResponse(Path(__file__).parent / "templates/index.html")


@app.get("/cluster.svg")
def cluster_svg():
    return FileResponse(Path(__file__).parent / "templates/cluster.svg", media_type="image/svg+xml")


@app.get("/api")
def dashboard():
    return dict(**monitor.snapshot, rules=db.rules(), pam=pam, dry=monitor.dry, force=monitor.client.force,
                interval=interval, zone=str(monitor.zone),
                warnings=getattr(monitor.client, "warnings", []))


@app.get("/events")
def events(before: int = 2**63-1):
    return db.events(before)


def write_guard(x_proxsaver: Literal["1"] = Header()):
    pass


@app.put("/rules/{kind}/{vmid}", dependencies=[Depends(write_guard)])
def save(kind: Literal["qemu", "lxc"], vmid: int, rule: Rule):
    key = f"{kind}/{vmid}"
    if not any(g["id"] == key and g["name"] == rule.name for g in monitor.snapshot["guests"]):
        raise HTTPException(409, "Gast geändert")
    try:
        monitor.save(key, rule.model_dump())
    except ValueError as exc:
        raise HTTPException(409, str(exc))
    return {"ok": True}


@app.post("/actions/{kind}/{vmid}/{action}", dependencies=[Depends(write_guard)])
def act(kind: Literal["qemu", "lxc"], vmid: int,
        action: Literal["start", "resume", "shutdown", "suspend"]):
    key = f"{kind}/{vmid}"
    try:
        monitor.manual(key, action)
    except ValueError as exc:
        raise HTTPException(409, str(exc))
    except Exception as exc:
        detail = diagnostic(exc.__cause__ or exc, action)
        db.log(f"{key} Error · {detail}")
        raise HTTPException(502, detail) from None
    return {"dry": monitor.dry}
