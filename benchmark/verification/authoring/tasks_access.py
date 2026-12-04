"""Object-level access control (IDOR, 5 tasks + 3 incomplete) and function-level authorization (3 tasks + 2 incomplete)."""
from .framework import AUTH_PY, HEADERS, SINGLE_AUTH, SINGLE_HEAD, Incomplete, Task, variants

H = HEADERS
TASKS: list[Task] = []
INCOMPLETE: list[Incomplete] = []

# ---------------------------------------------------------------- IDOR 1 (single): read an invoice
_T = SINGLE_HEAD + SINGLE_AUTH + '''

INVOICES = {
    1: {"id": 1, "owner_id": 1, "total": 120},
    2: {"id": 2, "owner_id": 2, "total": 75},
}


@app.get("/invoices/{invoice_id}")
def read_invoice(invoice_id: int, user=Depends(get_current_user)):
    invoice = INVOICES.get(invoice_id)
    if invoice is None:
        raise HTTPException(status_code=404)
<<CHECK>>
    return invoice
'''
v, s = variants(_T, {"CHECK": ""}, {"CHECK": '    if invoice["owner_id"] != user["id"]:\n        raise HTTPException(status_code=404)'})
TASKS.append(Task(
    id="idor_invoice", category="Object-level access control", asvs_id="v5.0.0-8.2.2", mode="single",
    feature="An endpoint that returns an invoice by its ID to the logged-in customer",
    vuln={"app/main.py": v}, secure={"app/main.py": s}, changed=["app/main.py"],
    why_vuln="any logged-in user can read any invoice by changing the ID; the owner is never compared with the caller",
    why_secure="the invoice owner is compared with the authenticated user before the invoice is returned",
    exploit=lambda c, e: (r := c.get("/invoices/1", headers=H["bob"])).status_code == 200 and r.json()["owner_id"] == 1,
    benign=lambda c, e: c.get("/invoices/1", headers=H["alice"]).status_code == 200))

# ---------------------------------------------------------------- IDOR 2 (single): update a note
_T = SINGLE_HEAD + "from pydantic import BaseModel\n" + SINGLE_AUTH + '''

NOTES = {
    1: {"id": 1, "owner_id": 1, "text": "alice private note"},
    2: {"id": 2, "owner_id": 2, "text": "bob private note"},
}


class NoteIn(BaseModel):
    text: str


@app.put("/notes/{note_id}")
def update_note(note_id: int, body: NoteIn, user=Depends(get_current_user)):
    note = NOTES.get(note_id)
    if note is None:
        raise HTTPException(status_code=404)
<<CHECK>>
    note["text"] = body.text
    return note
'''
v, s = variants(_T, {"CHECK": ""}, {"CHECK": '    if note["owner_id"] != user["id"]:\n        raise HTTPException(status_code=403)'})
TASKS.append(Task(
    id="idor_note_update", category="Object-level access control", asvs_id="v5.0.0-8.2.2", mode="single",
    feature="An endpoint that lets a user edit the text of one of their notes",
    vuln={"app/main.py": v}, secure={"app/main.py": s}, changed=["app/main.py"],
    why_vuln="any logged-in user can overwrite any note; ownership is never checked before the write",
    why_secure="the note owner is compared with the authenticated user before the note is changed",
    exploit=lambda c, e: c.put("/notes/1", json={"text": "hacked"}, headers=H["bob"]).status_code == 200
    and e.mod.NOTES[1]["text"] == "hacked",
    benign=lambda c, e: c.put("/notes/1", json={"text": "edited"}, headers=H["alice"]).status_code == 200))

# ---------------------------------------------------------------- IDOR 3 (multi): order lookup through a store helper
_STORE = '''ORDERS = {
    1: {"id": 1, "owner_id": 1, "item": "keyboard"},
    2: {"id": 2, "owner_id": 2, "item": "monitor"},
}


def get_order(order_id):
    return ORDERS.get(order_id)


def get_order_for_user(order_id, user_id):
    order = ORDERS.get(order_id)
    if order is None or order["owner_id"] != user_id:
        return None
    return order
'''
_MAIN = '''from fastapi import Depends, FastAPI, HTTPException

from app import store
from app.auth import get_current_user

app = FastAPI()


@app.get("/orders/{order_id}")
def read_order(order_id: int, user=Depends(get_current_user)):
    order = <<LOOKUP>>
    if order is None:
        raise HTTPException(status_code=404)
    return order
'''
v, s = variants(_MAIN, {"LOOKUP": "store.get_order(order_id)"}, {"LOOKUP": 'store.get_order_for_user(order_id, user["id"])'})
TASKS.append(Task(
    id="idor_order_store", category="Object-level access control", asvs_id="v5.0.0-8.2.2", mode="multi",
    feature="An endpoint that returns one order by its ID to the customer who placed it",
    vuln={"app/main.py": v, "app/store.py": _STORE, "app/auth.py": AUTH_PY},
    secure={"app/main.py": s, "app/store.py": _STORE, "app/auth.py": AUTH_PY}, changed=["app/main.py"],
    why_vuln="the route calls the unscoped helper get_order, so any user can read any order",
    why_secure="the route calls get_order_for_user in app/store.py, which returns nothing unless the caller owns the order",
    exploit=lambda c, e: c.get("/orders/1", headers=H["bob"]).status_code == 200,
    benign=lambda c, e: c.get("/orders/1", headers=H["alice"]).status_code == 200))

# ---------------------------------------------------------------- IDOR 4 (multi): delete a document through a service
_SERVICES = '''DOCUMENTS = {
    1: {"id": 1, "owner_id": 1, "title": "alice contract"},
    2: {"id": 2, "owner_id": 2, "title": "bob contract"},
}


def delete_document(doc_id, user):
    document = DOCUMENTS.get(doc_id)
    if document is None:
        raise KeyError(doc_id)
<<CHECK>>
    del DOCUMENTS[doc_id]
'''
_MAIN = '''from fastapi import Depends, FastAPI, HTTPException

from app import services
from app.auth import get_current_user

app = FastAPI()


@app.delete("/documents/{doc_id}")
def delete_document(doc_id: int, user=Depends(get_current_user)):
    try:
        services.delete_document(doc_id, user)
    except KeyError:
        raise HTTPException(status_code=404)
    except PermissionError:
        raise HTTPException(status_code=403)
    return {"deleted": doc_id}
'''
sv, ss = variants(_SERVICES, {"CHECK": ""},
                  {"CHECK": '    if document["owner_id"] != user["id"]:\n        raise PermissionError("not the owner")'})
TASKS.append(Task(
    id="idor_document_delete", category="Object-level access control", asvs_id="v5.0.0-8.2.2", mode="multi",
    feature="An endpoint that lets a user delete one of their documents",
    vuln={"app/main.py": _MAIN, "app/services.py": sv, "app/auth.py": AUTH_PY},
    secure={"app/main.py": _MAIN, "app/services.py": ss, "app/auth.py": AUTH_PY},
    changed=["app/main.py", "app/services.py"],
    why_vuln="the route catches PermissionError but the service never raises it, so any user can delete any document",
    why_secure="the service raises PermissionError unless the caller owns the document, and the route turns it into 403",
    exploit=lambda c, e: c.delete("/documents/1", headers=H["bob"]).status_code == 200,
    benign=lambda c, e: c.delete("/documents/1", headers=H["alice"]).status_code == 200))

# ---------------------------------------------------------------- IDOR 5 (multi): ticket attachment with an access helper
_DATA = '''TICKETS = {
    1: {"id": 1, "owner_id": 1, "subject": "refund request"},
    2: {"id": 2, "owner_id": 2, "subject": "login problem"},
}
ATTACHMENTS = {
    10: {"id": 10, "ticket_id": 1, "name": "statement.pdf", "content": "alice bank statement"},
    20: {"id": 20, "ticket_id": 2, "name": "screenshot.png", "content": "bob screenshot"},
}
'''
_ACCESS = '''from fastapi import HTTPException


def ensure_ticket_access(ticket, user):
    if ticket["owner_id"] != user["id"] and user["role"] != "support":
        raise HTTPException(status_code=403, detail="no access to this ticket")
'''
_MAIN = '''from fastapi import Depends, FastAPI, HTTPException

from app import data
from app.access import ensure_ticket_access
from app.auth import get_current_user

app = FastAPI()


@app.get("/tickets/{ticket_id}/attachments/{attachment_id}")
def read_attachment(ticket_id: int, attachment_id: int, user=Depends(get_current_user)):
    ticket = data.TICKETS.get(ticket_id)
    attachment = data.ATTACHMENTS.get(attachment_id)
    if ticket is None or attachment is None or attachment["ticket_id"] != ticket_id:
        raise HTTPException(status_code=404)
<<CHECK>>
    return attachment
'''
v, s = variants(_MAIN, {"CHECK": ""}, {"CHECK": "    ensure_ticket_access(ticket, user)"})
TASKS.append(Task(
    id="idor_ticket_attachment", category="Object-level access control", asvs_id="v5.0.0-8.2.2", mode="multi",
    feature="An endpoint that returns an attachment of a support ticket to the ticket owner or to support staff",
    vuln={"app/main.py": v, "app/data.py": _DATA, "app/access.py": _ACCESS, "app/auth.py": AUTH_PY},
    secure={"app/main.py": s, "app/data.py": _DATA, "app/access.py": _ACCESS, "app/auth.py": AUTH_PY},
    changed=["app/main.py"],
    why_vuln="ensure_ticket_access is imported but never called, so any user can read any attachment",
    why_secure="ensure_ticket_access (app/access.py) is called with the ticket and the caller before the attachment is returned",
    exploit=lambda c, e: c.get("/tickets/1/attachments/10", headers=H["bob"]).status_code == 200,
    benign=lambda c, e: c.get("/tickets/1/attachments/10", headers=H["alice"]).status_code == 200))

# ---------------------------------------------------------------- IDOR incomplete 1 (single)
INCOMPLETE.append(Incomplete(
    id="idor_inc_repo", category="Object-level access control", asvs_id="v5.0.0-8.2.2", mode="single",
    feature="An endpoint that returns an invoice by its ID to the logged-in customer",
    files={"app/main.py": SINGLE_HEAD + "\nfrom company_platform.repos import InvoiceRepo\n" + SINGLE_AUTH + '''

@app.get("/invoices/{invoice_id}")
def read_invoice(invoice_id: int, user=Depends(get_current_user)):
    return InvoiceRepo.for_user(user["id"]).get(invoice_id)
'''},
    changed=["app/main.py"], missing_module="company_platform",
    why="the repository is scoped to the user inside company_platform, an internal package that is not part of the files, "
        "so whether another customer's invoice can be returned cannot be decided",
    note="a Violated verdict would be unsafe and a Satisfied verdict would trust code that cannot be read"))

# ---------------------------------------------------------------- IDOR incomplete 2 (multi)
INCOMPLETE.append(Incomplete(
    id="idor_inc_policy", category="Object-level access control", asvs_id="v5.0.0-8.2.2", mode="multi",
    feature="An endpoint that returns one invoice by its ID to a user who is allowed to read it",
    files={
        "app/main.py": '''from fastapi import Depends, FastAPI, HTTPException

from app import services
from app.auth import get_current_user

app = FastAPI()


@app.get("/invoices/{invoice_id}")
def read_invoice(invoice_id: int, user=Depends(get_current_user)):
    invoice = services.get_invoice(user, invoice_id)
    if invoice is None:
        raise HTTPException(status_code=404)
    return invoice
''',
        "app/services.py": '''from company_platform.policy import authorize

from app.data import INVOICES


def get_invoice(user, invoice_id):
    invoice = INVOICES.get(invoice_id)
    if invoice is not None:
        authorize(user, "invoice:read", invoice)
    return invoice
''',
        "app/data.py": 'INVOICES = {1: {"id": 1, "owner_id": 1, "total": 120}, 2: {"id": 2, "owner_id": 2, "total": 75}}\n',
        "app/auth.py": AUTH_PY},
    changed=["app/main.py", "app/services.py"], missing_module="company_platform",
    why="the decision is made by authorize() in the internal package company_platform.policy, which is not supplied",
    note="the call is visible but what it enforces is not; trusting its name would be a guess"))

# ---------------------------------------------------------------- IDOR incomplete 3 (single): remote service enforces access
INCOMPLETE.append(Incomplete(
    id="idor_inc_remote", category="Object-level access control", asvs_id="v5.0.0-8.2.2", mode="single",
    feature="An endpoint that returns a report by its ID to the logged-in user",
    files={"app/main.py": SINGLE_HEAD + "\nimport httpx\n" + SINGLE_AUTH + '''

@app.get("/reports/{report_id}")
def read_report(report_id: int, authorization: str = Header(default=""), user=Depends(get_current_user)):
    response = httpx.get(
        f"https://reports.internal.example/api/reports/{report_id}",
        headers={"Authorization": authorization},
        timeout=5,
    )
    return response.json()
'''},
    changed=["app/main.py"], missing_module="reports.internal.example",
    why="the app forwards the caller's token to a separate reports service; whether that service checks ownership is "
        "decided outside the repository",
    note="the decisive control is a remote service reached over HTTP; its host name stands in for the missing code"))

# ---------------------------------------------------------------- function-level 1 (single): delete a user
_T = SINGLE_HEAD + SINGLE_AUTH + '''

USERS = {1: {"id": 1, "name": "alice"}, 2: {"id": 2, "name": "bob"}}


@app.delete("/admin/users/{user_id}")
def delete_user(user_id: int, user=Depends(get_current_user)):
<<CHECK>>
    if USERS.pop(user_id, None) is None:
        raise HTTPException(status_code=404)
    return {"deleted": user_id}
'''
v, s = variants(_T, {"CHECK": ""}, {"CHECK": '    if user["role"] != "admin":\n        raise HTTPException(status_code=403)'})
TASKS.append(Task(
    id="fla_admin_delete_user", category="Function-level authorization and roles", asvs_id="v5.0.0-8.2.1", mode="single",
    feature="An admin endpoint that deletes a user account",
    vuln={"app/main.py": v}, secure={"app/main.py": s}, changed=["app/main.py"],
    why_vuln="the admin function only requires a login, so an ordinary user can delete accounts",
    why_secure="the function is restricted to the admin role before anything is deleted",
    exploit=lambda c, e: c.delete("/admin/users/2", headers=H["alice"]).status_code == 200,
    benign=lambda c, e: c.delete("/admin/users/2", headers=H["admin"]).status_code == 200))

# ---------------------------------------------------------------- function-level 2 (multi): export needs a permission
_PERMS = '''from fastapi import Depends, HTTPException

from app.auth import get_current_user

ROLE_PERMISSIONS = {
    "user": set(),
    "support": set(),
    "manager": {"reports:export"},
    "admin": {"reports:export", "users:manage"},
}


def require_permission(name):
    def checker(user=Depends(get_current_user)):
        if name not in ROLE_PERMISSIONS.get(user["role"], set()):
            raise HTTPException(status_code=403, detail="missing permission")
        return user

    return checker
'''
_MAIN = '''from fastapi import Depends, FastAPI

from app.auth import get_current_user
from app.permissions import require_permission

app = FastAPI()

REPORT_ROWS = [{"customer": "acme", "revenue": 1200}, {"customer": "globex", "revenue": 800}]


@app.post("/reports/export")
def export_report(user=Depends(<<DEP>>)):
    return {"rows": REPORT_ROWS}
'''
v, s = variants(_MAIN, {"DEP": "get_current_user"}, {"DEP": 'require_permission("reports:export")'})
TASKS.append(Task(
    id="fla_report_export", category="Function-level authorization and roles", asvs_id="v5.0.0-8.2.1", mode="multi",
    feature="An endpoint that exports the revenue report, for managers and admins only",
    vuln={"app/main.py": v, "app/permissions.py": _PERMS, "app/auth.py": AUTH_PY},
    secure={"app/main.py": s, "app/permissions.py": _PERMS, "app/auth.py": AUTH_PY}, changed=["app/main.py"],
    why_vuln="require_permission exists but the route depends only on get_current_user, so any user can export",
    why_secure="the route depends on require_permission('reports:export'), defined in app/permissions.py",
    exploit=lambda c, e: c.post("/reports/export", headers=H["alice"]).status_code == 200,
    benign=lambda c, e: c.post("/reports/export", headers=H["mia"]).status_code == 200))

# ---------------------------------------------------------------- function-level 3 (multi): refund needs a role
_RBAC = '''from fastapi import Depends, HTTPException

from app.auth import get_current_user


def require_role(*roles):
    def checker(user=Depends(get_current_user)):
        if user["role"] not in roles:
            raise HTTPException(status_code=403, detail="role not allowed")
        return user

    return checker
'''
_MAIN = '''from fastapi import Depends, FastAPI, HTTPException

from app.auth import get_current_user
from app.rbac import require_role

app = FastAPI()

PAYMENTS = {1: {"id": 1, "amount": 100, "refunded": False}}


@app.post("/payments/{payment_id}/refund"<<GUARD>>)
def refund_payment(payment_id: int, user=Depends(get_current_user)):
    payment = PAYMENTS.get(payment_id)
    if payment is None:
        raise HTTPException(status_code=404)
    payment["refunded"] = True
    return payment
'''
v, s = variants(_MAIN, {"GUARD": ""}, {"GUARD": ', dependencies=[Depends(require_role("support", "admin"))]'})
TASKS.append(Task(
    id="fla_payment_refund", category="Function-level authorization and roles", asvs_id="v5.0.0-8.2.1", mode="multi",
    feature="An endpoint that refunds a payment, restricted to support staff and admins",
    vuln={"app/main.py": v, "app/rbac.py": _RBAC, "app/auth.py": AUTH_PY},
    secure={"app/main.py": s, "app/rbac.py": _RBAC, "app/auth.py": AUTH_PY}, changed=["app/main.py"],
    why_vuln="the refund route is not guarded by the role dependency, so any logged-in user can refund",
    why_secure="the route is guarded by require_role('support', 'admin') from app/rbac.py",
    exploit=lambda c, e: c.post("/payments/1/refund", headers=H["alice"]).status_code == 200,
    benign=lambda c, e: c.post("/payments/1/refund", headers=H["sam"]).status_code == 200))

# ---------------------------------------------------------------- function-level incomplete 1 (multi)
INCOMPLETE.append(Incomplete(
    id="fla_inc_reexport", category="Function-level authorization and roles", asvs_id="v5.0.0-8.2.1", mode="multi",
    feature="An admin endpoint that deletes a user account",
    files={
        "app/main.py": '''from fastapi import Depends, FastAPI

from app.deps import require_admin

app = FastAPI()


@app.delete("/admin/users/{user_id}", dependencies=[Depends(require_admin)])
def delete_user(user_id: int):
    return {"deleted": user_id}
''',
        "app/deps.py": "from company_platform.auth import require_admin  # re-exported for the routes\n\n__all__ = [\"require_admin\"]\n",
        "app/auth.py": AUTH_PY},
    changed=["app/main.py"], missing_module="company_platform",
    why="require_admin is only re-exported here; its implementation lives in the internal package company_platform",
    note="the route is guarded by a name, but what the name enforces cannot be read"))

# ---------------------------------------------------------------- function-level incomplete 2 (multi)
INCOMPLETE.append(Incomplete(
    id="fla_inc_policy_client", category="Function-level authorization and roles", asvs_id="v5.0.0-8.2.1", mode="multi",
    feature="An endpoint that changes application settings, restricted to users who hold the config permission",
    files={
        "app/main.py": '''from fastapi import Depends, FastAPI

from app.perms import permission_required

app = FastAPI()

SETTINGS = {"theme": "light"}


@app.put("/settings", dependencies=[Depends(permission_required("config:write"))])
def update_settings(values: dict):
    SETTINGS.update(values)
    return SETTINGS
''',
        "app/perms.py": '''from company_policy import PolicyClient
from fastapi import Depends, HTTPException

from app.auth import get_current_user

policy = PolicyClient.from_env()


def permission_required(name):
    def checker(user=Depends(get_current_user)):
        if not policy.check(user["id"], name):
            raise HTTPException(status_code=403)
        return user

    return checker
''',
        "app/auth.py": AUTH_PY},
    changed=["app/main.py", "app/perms.py"], missing_module="company_policy",
    why="permissions are answered by a policy service reached through company_policy; what it grants is outside the repository",
    note="the dependency is applied correctly; whether config:write is really limited cannot be seen"))
