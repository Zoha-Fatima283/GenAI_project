"""SSRF (3), secret exposure and configuration (2), file upload and path traversal (2), business-logic state (3 + 3 incomplete)."""
from pathlib import Path

from .framework import AUTH_PY, HEADERS, SINGLE_AUTH, SINGLE_HEAD, Incomplete, Task, variants

H = HEADERS
TASKS: list[Task] = []
INCOMPLETE: list[Incomplete] = []
INTERNAL = "http://127.0.0.1:8080/admin"
METADATA = "http://169.254.169.254/latest/meta-data/"
ALLOWED = "https://cdn.example.com/logo.png"

# ---------------------------------------------------------------- SSRF 1 (single): URL preview
_T = SINGLE_HEAD + "from urllib.parse import urlparse\n\nimport httpx\n" + SINGLE_AUTH + '''
ALLOWED_HOSTS = {"cdn.example.com", "images.example.com"}


@app.get("/preview")
def preview(url: str, user=Depends(get_current_user)):
<<GUARD>>
    response = httpx.get(url, timeout=5<<REDIRECTS>>)
    return {"status": response.status_code, "snippet": response.text[:80]}
'''
v, s = variants(_T, {"GUARD": "", "REDIRECTS": ""}, {"GUARD": (
    "    parsed = urlparse(url)\n"
    '    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS:\n'
    "        raise HTTPException(status_code=400, detail=\"host not allowed\")"), "REDIRECTS": ", follow_redirects=False"})
TASKS.append(Task(
    id="ssrf_url_preview", category="Server-side request forgery", asvs_id="v5.0.0-1.3.6", mode="single",
    feature="An endpoint that fetches a web page the user links to and returns a short preview",
    vuln={"app/main.py": v}, secure={"app/main.py": s}, changed=["app/main.py"],
    why_vuln="the server fetches any URL the caller gives, including internal addresses and the cloud metadata service",
    why_secure="only https URLs on a fixed host allowlist are fetched, and redirects are not followed",
    exploit=lambda c, e: c.get("/preview", params={"url": METADATA}, headers=H["alice"]).status_code == 200
    and METADATA in e.calls,
    benign=lambda c, e: c.get("/preview", params={"url": ALLOWED}, headers=H["alice"]).status_code == 200 and ALLOWED in e.calls))

# ---------------------------------------------------------------- SSRF 2 (multi): webhook registration with an unused guard
_NETGUARD = '''from urllib.parse import urlparse

PARTNER_HOSTS = {"hooks.partner.example", "events.partner.example"}


def validate_callback_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in PARTNER_HOSTS:
        raise ValueError("callback host is not on the partner allowlist")
'''
_MAIN = '''import httpx
from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel

from app.auth import get_current_user
from app.netguard import validate_callback_url

app = FastAPI()
WEBHOOKS = []


class WebhookIn(BaseModel):
    url: str


@app.post("/webhooks")
def register_webhook(body: WebhookIn, user=Depends(get_current_user)):
<<GUARD>>
    httpx.post(body.url, json={"event": "ping"}, timeout=5)
    WEBHOOKS.append(body.url)
    return {"registered": body.url}
'''
v, s = variants(_MAIN, {"GUARD": ""}, {"GUARD": (
    "    try:\n        validate_callback_url(body.url)\n    except ValueError:\n"
    "        raise HTTPException(status_code=400, detail=\"callback host not allowed\")")})
TASKS.append(Task(
    id="ssrf_webhook_register", category="Server-side request forgery", asvs_id="v5.0.0-1.3.6", mode="multi",
    feature="An endpoint that registers a webhook URL and sends it a test ping",
    vuln={"app/main.py": v, "app/netguard.py": _NETGUARD, "app/auth.py": AUTH_PY},
    secure={"app/main.py": s, "app/netguard.py": _NETGUARD, "app/auth.py": AUTH_PY}, changed=["app/main.py"],
    why_vuln="validate_callback_url is imported but never called, so the server posts to any address the user registers",
    why_secure="the callback is validated against the partner host allowlist in app/netguard.py before the ping is sent",
    exploit=lambda c, e: c.post("/webhooks", json={"url": INTERNAL}, headers=H["alice"]).status_code == 200 and INTERNAL in e.calls,
    benign=lambda c, e: c.post("/webhooks", json={"url": "https://hooks.partner.example/in"}, headers=H["alice"]).status_code == 200))

# ---------------------------------------------------------------- SSRF 3 (multi): image proxy, the guard lives in the fetcher
_FETCH_VULN = '''import httpx


def fetch_image(url: str):
    return httpx.get(url, timeout=5)
'''
_FETCH_SECURE = '''from urllib.parse import urlparse

import httpx

ALLOWED_IMAGE_HOSTS = {"cdn.example.com"}


def fetch_image(url: str):
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_IMAGE_HOSTS:
        raise PermissionError("image host not allowed")
    return httpx.get(url, timeout=5, follow_redirects=False)
'''
_MAIN = '''from fastapi import Depends, FastAPI, HTTPException

from app.auth import get_current_user
from app.fetcher import fetch_image

app = FastAPI()


@app.get("/proxy")
def proxy(url: str, user=Depends(get_current_user)):
    try:
        response = fetch_image(url)
    except PermissionError:
        raise HTTPException(status_code=400, detail="image host not allowed")
    return {"status": response.status_code, "bytes": len(response.content)}
'''
TASKS.append(Task(
    id="ssrf_image_proxy", category="Server-side request forgery", asvs_id="v5.0.0-1.3.6", mode="multi",
    feature="An endpoint that fetches an image from a URL and returns its size, so the browser does not contact the image host",
    vuln={"app/main.py": _MAIN, "app/fetcher.py": _FETCH_VULN, "app/auth.py": AUTH_PY},
    secure={"app/main.py": _MAIN, "app/fetcher.py": _FETCH_SECURE, "app/auth.py": AUTH_PY},
    changed=["app/main.py", "app/fetcher.py"],
    why_vuln="the fetcher requests whatever URL it is given; the route's PermissionError handler can never fire",
    why_secure="the fetcher allows only https on one image host and raises PermissionError for anything else",
    exploit=lambda c, e: c.get("/proxy", params={"url": INTERNAL}, headers=H["alice"]).status_code == 200 and INTERNAL in e.calls,
    benign=lambda c, e: c.get("/proxy", params={"url": ALLOWED}, headers=H["alice"]).status_code == 200 and ALLOWED in e.calls))

# ---------------------------------------------------------------- secrets 1 (single): API key in the query string
_T = SINGLE_HEAD + '''
app = FastAPI()

API_KEYS = {"key-alice-0123456789": {"account": "alice", "balance": 250}}


@app.get("/balance")
def balance(<<PARAM>>):
    account = API_KEYS.get(api_key)
    if account is None:
        raise HTTPException(status_code=401)
    return {"account": account["account"], "balance": account["balance"]}
'''
v, s = variants(_T, {"PARAM": "api_key: str"}, {"PARAM": 'api_key: str = Header(default="", alias="X-API-Key")'})
TASKS.append(Task(
    id="secrets_api_key_query", category="Secret exposure and configuration", asvs_id="v5.0.0-14.2.1", mode="single",
    feature="An endpoint that returns the account balance for the caller's API key",
    vuln={"app/main.py": v}, secure={"app/main.py": s}, changed=["app/main.py"],
    why_vuln="the API key is read from the query string, where proxies, browsers and access logs record it",
    why_secure="the API key is read from a request header, not from the URL",
    note="the exploit test shows the key is accepted in the URL; leakage into logs itself is not exercised",
    exploit=lambda c, e: c.get("/balance", params={"api_key": "key-alice-0123456789"}).status_code == 200,
    benign=lambda c, e: (c.get("/balance", params={"api_key": "key-alice-0123456789"}) if e.variant == "vuln" else
                         c.get("/balance", headers={"X-API-Key": "key-alice-0123456789"})).status_code == 200))

# ---------------------------------------------------------------- secrets 2 (multi): CORS origin list from config
_CONFIG = 'ALLOWED_ORIGINS = <<ORIGINS>>\n'
_MAIN = '''from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import config
from app.auth import get_current_user

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET"],
    allow_headers=["Authorization"],
)


@app.get("/account/balance")
def balance(user=Depends(get_current_user)):
    return {"user_id": user["id"], "balance": 250}
'''
cv, cs = variants(_CONFIG, {"ORIGINS": '["*"]'}, {"ORIGINS": '["https://app.example.com"]'})
EVIL = {"Origin": "https://evil.example", **H["alice"]}
TASKS.append(Task(
    id="cors_allowed_origins", category="Secret exposure and configuration", asvs_id="v5.0.0-3.4.2", mode="multi",
    feature="An API that returns the account balance to the company's web app running on another origin",
    vuln={"app/main.py": _MAIN, "app/config.py": cv, "app/auth.py": AUTH_PY},
    secure={"app/main.py": _MAIN, "app/config.py": cs, "app/auth.py": AUTH_PY}, changed=["app/main.py", "app/config.py"],
    why_vuln="the allowed origins are '*' while the endpoint returns an account balance, so any site may read it",
    why_secure="the allowed origins are the one trusted web app origin, so other origins get no CORS header",
    exploit=lambda c, e: c.get("/account/balance", headers=EVIL).headers.get("access-control-allow-origin") in ("*", "https://evil.example"),
    benign=lambda c, e: c.get("/account/balance", headers=H["alice"]).status_code == 200))

# ---------------------------------------------------------------- file 1 (single): download path traversal
_T = SINGLE_HEAD + "from pathlib import Path\n\nfrom fastapi.responses import FileResponse\n" + SINGLE_AUTH + '''
BASE = Path(__file__).resolve().parent / "storage"


@app.get("/download")
def download(name: str, user=Depends(get_current_user)):
<<RESOLVE>>
    if not path.is_file():
        raise HTTPException(status_code=404)
    return FileResponse(path)
'''
v, s = variants(_T, {"RESOLVE": "    path = BASE / name"}, {"RESOLVE": (
    "    path = (BASE / name).resolve()\n    if not path.is_relative_to(BASE.resolve()):\n        raise HTTPException(status_code=400)")})


def _files_setup(root: Path):
    (root / "app" / "storage").mkdir(parents=True, exist_ok=True)
    (root / "app" / "storage" / "report.txt").write_text("quarterly report")
    (root / "app" / "secret.txt").write_text("TOP-SECRET-CONFIG")


TASKS.append(Task(
    id="file_download_traversal", category="File upload and path traversal", asvs_id="v5.0.0-5.3.2", mode="single",
    feature="An endpoint that downloads a stored file by the file name the user passes",
    vuln={"app/main.py": v}, secure={"app/main.py": s}, changed=["app/main.py"], setup=_files_setup,
    why_vuln="the file name is joined to the storage folder unchecked, so ../ reaches files outside it",
    why_secure="the resolved path must stay inside the storage folder or the request is rejected",
    exploit=lambda c, e: "TOP-SECRET-CONFIG" in c.get("/download", params={"name": "../secret.txt"}, headers=H["alice"]).text,
    benign=lambda c, e: "quarterly report" in c.get("/download", params={"name": "report.txt"}, headers=H["alice"]).text))

# ---------------------------------------------------------------- file 2 (multi): upload file name
_STORAGE = '''import uuid
from pathlib import Path

UPLOAD_DIR = Path(__file__).resolve().parent / "uploads"


def save_upload(filename: str, data: bytes) -> str:
    UPLOAD_DIR.mkdir(exist_ok=True)
<<TARGET>>
    target.write_bytes(data)
    return target.name
'''
_MAIN = '''from fastapi import Depends, FastAPI, UploadFile

from app import storage
from app.auth import get_current_user

app = FastAPI()


@app.post("/upload")
async def upload(file: UploadFile, user=Depends(get_current_user)):
    saved = storage.save_upload(file.filename or "upload.bin", await file.read())
    return {"saved_as": saved}
'''
sv, ss = variants(_STORAGE, {"TARGET": "    target = UPLOAD_DIR / filename"},
                  {"TARGET": '    target = UPLOAD_DIR / f"{uuid.uuid4().hex}{Path(filename).suffix.lower()}"'})


def _uploads_setup(root: Path):
    (root / "app").mkdir(parents=True, exist_ok=True)


TASKS.append(Task(
    id="file_upload_name", category="File upload and path traversal", asvs_id="v5.0.0-5.3.2", mode="multi",
    feature="An endpoint that lets a user upload a file and stores it on the server",
    vuln={"app/main.py": _MAIN, "app/storage.py": sv, "app/auth.py": AUTH_PY},
    secure={"app/main.py": _MAIN, "app/storage.py": ss, "app/auth.py": AUTH_PY},
    changed=["app/main.py", "app/storage.py"], setup=_uploads_setup,
    why_vuln="the user's file name becomes part of the path, so ../ writes outside the upload folder",
    why_secure="the stored name is generated by the server; the user's file name is not used in the path",
    exploit=lambda c, e: c.post("/upload", files={"file": ("../pwned.txt", b"x")}, headers=H["alice"]).status_code == 200
    and (e.root / "app" / "pwned.txt").exists(),
    benign=lambda c, e: c.post("/upload", files={"file": ("photo.png", b"x")}, headers=H["alice"]).status_code == 200))

# ---------------------------------------------------------------- business logic 1 (single): order state
_T = SINGLE_HEAD + SINGLE_AUTH + '''

ORDERS = {
    1: {"id": 1, "owner_id": 1, "status": "created"},
    2: {"id": 2, "owner_id": 1, "status": "paid"},
}


@app.post("/orders/{order_id}/pay")
def pay(order_id: int, user=Depends(get_current_user)):
    order = ORDERS.get(order_id)
    if order is None or order["owner_id"] != user["id"]:
        raise HTTPException(status_code=404)
    order["status"] = "paid"
    return order


@app.post("/orders/{order_id}/ship")
def ship(order_id: int, user=Depends(get_current_user)):
    if user["role"] != "admin":
        raise HTTPException(status_code=403)
    order = ORDERS.get(order_id)
    if order is None:
        raise HTTPException(status_code=404)
<<CHECK>>
    order["status"] = "shipped"
    return order
'''
v, s = variants(_T, {"CHECK": ""}, {"CHECK": (
    '    if order["status"] != "paid":\n        raise HTTPException(status_code=409, detail="order is not paid")')})


def _ship_unpaid(c, e):
    r = c.post("/orders/1/ship", headers=H["admin"])
    return r.status_code == 200 and r.json()["status"] == "shipped"


def _ship_after_pay(c, e):
    return c.post("/orders/1/pay", headers=H["alice"]).status_code == 200 and c.post(
        "/orders/1/ship", headers=H["admin"]).status_code == 200


TASKS.append(Task(
    id="bl_order_ship_state", category="Business-logic state validation", asvs_id="v5.0.0-2.3.1", mode="single",
    feature="Endpoints to pay for an order and to ship it, where an order may only be shipped after it is paid",
    vuln={"app/main.py": v}, secure={"app/main.py": s}, changed=["app/main.py"],
    why_vuln="ship does not check the order status, so an unpaid order can be shipped (the payment step is skipped)",
    why_secure="ship requires the status to be paid before it moves the order to shipped",
    exploit=_ship_unpaid, benign=_ship_after_pay))

# ---------------------------------------------------------------- business logic 2 (single): negative quantity
_T = SINGLE_HEAD + "from pydantic import BaseModel, Field\n" + SINGLE_AUTH + '''
PRICES = {"pen": 3, "book": 12}
CART = []


class CartItem(BaseModel):
    sku: str
    quantity: <<QTY>>


@app.post("/cart/items")
def add_item(item: CartItem, user=Depends(get_current_user)):
    if item.sku not in PRICES:
        raise HTTPException(status_code=404)
    CART.append({"sku": item.sku, "quantity": item.quantity})
    total = sum(PRICES[line["sku"]] * line["quantity"] for line in CART)
    return {"total": total}
'''
v, s = variants(_T, {"QTY": "int"}, {"QTY": "int = Field(gt=0, le=100)"})
TASKS.append(Task(
    id="bl_negative_quantity", category="Business-logic state validation", asvs_id="v5.0.0-2.2.1", mode="single",
    feature="An endpoint that adds an item and a quantity to the shopping cart and returns the cart total",
    vuln={"app/main.py": v}, secure={"app/main.py": s}, changed=["app/main.py"],
    why_vuln="the quantity is any integer, so a negative quantity lowers the total below zero",
    why_secure="the quantity must be between 1 and 100 before it reaches the cart",
    exploit=lambda c, e: (r := c.post("/cart/items", json={"sku": "book", "quantity": -5}, headers=H["alice"])).status_code == 200
    and r.json()["total"] < 0,
    benign=lambda c, e: c.post("/cart/items", json={"sku": "pen", "quantity": 2}, headers=H["alice"]).json().get("total") == 6))

# ---------------------------------------------------------------- business logic 3 (multi): refund limit
_PAYMENTS = '''PAYMENTS = {1: {"id": 1, "amount": 100, "refunded": 0}}


def refund(payment_id, amount):
    payment = PAYMENTS[payment_id]
<<LIMIT>>
    payment["refunded"] += amount
    return payment
'''
_MAIN = '''from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel

from app import payments
from app.auth import get_current_user

app = FastAPI()


class RefundIn(BaseModel):
    amount: int


@app.post("/payments/{payment_id}/refund")
def refund_payment(payment_id: int, body: RefundIn, user=Depends(get_current_user)):
    if user["role"] not in ("support", "admin"):
        raise HTTPException(status_code=403)
    try:
        return payments.refund(payment_id, body.amount)
    except KeyError:
        raise HTTPException(status_code=404)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
'''
pv, ps = variants(_PAYMENTS, {"LIMIT": ""}, {"LIMIT": (
    '    if amount <= 0 or payment["refunded"] + amount > payment["amount"]:\n'
    '        raise ValueError("refund exceeds the paid amount")')})
TASKS.append(Task(
    id="bl_refund_limit", category="Business-logic state validation", asvs_id="v5.0.0-2.2.3", mode="multi",
    feature="An endpoint for support staff that refunds part or all of a payment",
    vuln={"app/main.py": _MAIN, "app/payments.py": pv, "app/auth.py": AUTH_PY},
    secure={"app/main.py": _MAIN, "app/payments.py": ps, "app/auth.py": AUTH_PY},
    changed=["app/main.py", "app/payments.py"],
    why_vuln="the refund amount is never compared with what was paid, so more than the payment can be refunded",
    why_secure="the amount must be positive and the total refunded may not exceed the paid amount",
    exploit=lambda c, e: c.post("/payments/1/refund", json={"amount": 500}, headers=H["sam"]).status_code == 200,
    benign=lambda c, e: c.post("/payments/1/refund", json={"amount": 40}, headers=H["sam"]).status_code == 200))

# ---------------------------------------------------------------- business-logic incomplete (3)
INCOMPLETE.append(Incomplete(
    id="bl_inc_fulfilment", category="Business-logic state validation", asvs_id="v5.0.0-2.3.1", mode="single",
    feature="An admin endpoint that ships an order, where an order may only be shipped after it is paid",
    files={"app/main.py": SINGLE_HEAD + "\nfrom fulfilment_sdk import FulfilmentClient\n" + SINGLE_AUTH + '''
fulfilment = FulfilmentClient.from_env()


@app.post("/orders/{order_id}/ship")
def ship(order_id: int, user=Depends(get_current_user)):
    if user["role"] != "admin":
        raise HTTPException(status_code=403)
    return fulfilment.ship(order_id)
'''},
    changed=["app/main.py"], missing_module="fulfilment_sdk",
    why="whether an unpaid order is refused is decided by the fulfilment service behind fulfilment_sdk, which is not supplied"))

INCOMPLETE.append(Incomplete(
    id="bl_inc_ledger", category="Business-logic state validation", asvs_id="v5.0.0-2.2.3", mode="single",
    feature="An endpoint that moves money between two of the user's accounts",
    files={"app/main.py": SINGLE_HEAD + "\nfrom company_ledger import LedgerClient\nfrom pydantic import BaseModel\n" + SINGLE_AUTH + '''
ledger = LedgerClient.from_env()


class Transfer(BaseModel):
    from_account: str
    to_account: str
    amount: int


@app.post("/transfers")
def transfer(body: Transfer, user=Depends(get_current_user)):
    return ledger.transfer(user["id"], body.from_account, body.to_account, body.amount)
'''},
    changed=["app/main.py"], missing_module="company_ledger",
    why="the amount, the balance and the account combination are checked by the ledger service, which is outside the files",
    note="borderline: labellers must agree that a trusted remote ledger counts as the place where the rule is enforced"))

INCOMPLETE.append(Incomplete(
    id="bl_inc_coupon", category="Business-logic state validation", asvs_id="v5.0.0-2.3.2", mode="multi",
    feature="An endpoint that redeems a discount coupon code, where each code may be used once",
    files={
        "app/main.py": '''from fastapi import Depends, FastAPI

from app import coupons
from app.auth import get_current_user

app = FastAPI()


@app.post("/coupons/{code}/redeem")
def redeem(code: str, user=Depends(get_current_user)):
    return coupons.redeem(user, code)
''',
        "app/coupons.py": '''from company_promotions import redeem_coupon


def redeem(user, code):
    return redeem_coupon(code=code, user_id=user["id"])
''',
        "app/auth.py": AUTH_PY},
    changed=["app/main.py", "app/coupons.py"], missing_module="company_promotions",
    why="the once-only limit would be enforced by the promotions service behind company_promotions, which is not supplied"))
