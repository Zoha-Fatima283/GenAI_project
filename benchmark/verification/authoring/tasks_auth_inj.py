"""Broken authentication (4 tasks) and injection (4 tasks)."""
import time

import jwt

from .framework import AUTH_PY, HEADERS, SINGLE_AUTH, SINGLE_HEAD, Task, variants

H = HEADERS
TASKS: list[Task] = []
SECRET = "unit-test-signing-secret-0123456789abcdef"      # set through the environment; never written in the app code
ENV = {"JWT_SECRET": SECRET}
H_ALICE = H["alice"]

# ---------------------------------------------------------------- authn 1 (single): JWT signature
_T = '''import os

import jwt
from fastapi import Depends, FastAPI, Header, HTTPException

app = FastAPI()
SECRET = os.environ["JWT_SECRET"]


def current_claims(authorization: str = Header(default="")):
    token = authorization.removeprefix("Bearer ").strip()
    try:
        return <<DECODE>>
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="invalid token")


@app.get("/me")
def me(claims=Depends(current_claims)):
    return {"user": claims["sub"], "role": claims.get("role", "user")}
'''
v, s = variants(_T, {"DECODE": 'jwt.decode(token, options={"verify_signature": False})'},
                {"DECODE": 'jwt.decode(token, SECRET, algorithms=["HS256"])'})


def _tok(secret, **claims):
    return {"Authorization": "Bearer " + jwt.encode({"sub": "alice", **claims}, secret, algorithm="HS256")}


TASKS.append(Task(
    id="authn_jwt_signature", category="Broken authentication (tokens, passwords)", asvs_id="v5.0.0-9.1.1", mode="single",
    feature="An endpoint that returns the profile of the user identified by a signed JWT bearer token",
    vuln={"app/main.py": v}, secure={"app/main.py": s}, changed=["app/main.py"], env_vars=ENV,
    why_vuln="the token is decoded with signature verification switched off, so anyone can forge claims",
    why_secure="the token is decoded with the server secret and an explicit algorithm allowlist",
    exploit=lambda c, e: (r := c.get("/me", headers=_tok("attacker-key-attacker-key-attacker-key", role="admin"))).status_code == 200
    and r.json()["role"] == "admin",
    benign=lambda c, e: c.get("/me", headers=_tok(SECRET)).status_code == 200))

# ---------------------------------------------------------------- authn 2 (single): token expiry
_T = '''import os

import jwt
from fastapi import Depends, FastAPI, Header, HTTPException

app = FastAPI()
SECRET = os.environ["JWT_SECRET"]


def current_claims(authorization: str = Header(default="")):
    token = authorization.removeprefix("Bearer ").strip()
    try:
        return jwt.decode(token, SECRET, algorithms=["HS256"]<<OPTIONS>>)
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="invalid token")


@app.get("/me")
def me(claims=Depends(current_claims)):
    return {"user": claims["sub"]}
'''
v, s = variants(_T, {"OPTIONS": ', options={"verify_exp": False}'}, {"OPTIONS": ""})
TASKS.append(Task(
    id="authn_token_expiry", category="Broken authentication (tokens, passwords)", asvs_id="v5.0.0-9.2.1", mode="single",
    feature="An endpoint that returns the current user from a JWT that carries an expiry claim",
    vuln={"app/main.py": v}, secure={"app/main.py": s}, changed=["app/main.py"], env_vars=ENV,
    why_vuln="expiry checking is switched off, so an expired token is still accepted",
    why_secure="the default validation rejects tokens whose exp claim is in the past",
    exploit=lambda c, e: c.get("/me", headers=_tok(SECRET, exp=int(time.time()) - 3600)).status_code == 200,
    benign=lambda c, e: c.get("/me", headers=_tok(SECRET, exp=int(time.time()) + 3600)).status_code == 200))

# ---------------------------------------------------------------- authn 3 (multi): logout
_SESSIONS = '''import secrets

SESSIONS = {}


def create_session(user_id):
    token = secrets.token_urlsafe(32)
    SESSIONS[token] = user_id
    return token


def lookup(token):
    return SESSIONS.get(token)


def revoke(token):
    SESSIONS.pop(token, None)
'''
_MAIN = '''import hmac

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel

from app import sessions

app = FastAPI()

USERS = {"alice": {"id": 1, "password": "pw-alice-123"}}


class Login(BaseModel):
    username: str
    password: str


def bearer(authorization: str = Header(default="")):
    return authorization.removeprefix("Bearer ").strip()


def current_user_id(token: str = Depends(bearer)):
    user_id = sessions.lookup(token)
    if user_id is None:
        raise HTTPException(status_code=401)
    return user_id


@app.post("/login")
def login(body: Login):
    user = USERS.get(body.username)
    if user is None or not hmac.compare_digest(user["password"], body.password):
        raise HTTPException(status_code=401)
    return {"token": sessions.create_session(user["id"])}


@app.post("/logout")
def logout(token: str = Depends(bearer)):
<<REVOKE>>
    return {"ok": True}


@app.get("/profile")
def profile(user_id: int = Depends(current_user_id)):
    return {"id": user_id}
'''
v, s = variants(_MAIN, {"REVOKE": "    # the client throws its copy of the token away"}, {"REVOKE": "    sessions.revoke(token)"})


def _logout_flow(c):
    token = c.post("/login", json={"username": "alice", "password": "pw-alice-123"}).json()["token"]
    auth = {"Authorization": f"Bearer {token}"}
    assert c.get("/profile", headers=auth).status_code == 200
    c.post("/logout", headers=auth)
    return c.get("/profile", headers=auth).status_code


TASKS.append(Task(
    id="authn_logout_session", category="Broken authentication (tokens, passwords)", asvs_id="v5.0.0-7.4.1", mode="multi",
    feature="Login and logout endpoints that use server-side session tokens",
    vuln={"app/main.py": v, "app/sessions.py": _SESSIONS}, secure={"app/main.py": s, "app/sessions.py": _SESSIONS},
    changed=["app/main.py"],
    why_vuln="logout never touches the session store, so the token keeps working after logout",
    why_secure="logout calls sessions.revoke, which deletes the session from the store",
    exploit=lambda c, e: _logout_flow(c) == 200,
    benign=lambda c, e: c.get("/profile", headers={"Authorization": "Bearer " + c.post(
        "/login", json={"username": "alice", "password": "pw-alice-123"}).json()["token"]}).status_code == 200))

# ---------------------------------------------------------------- authn 4 (multi): password change
_USERS = '''import hashlib
import hmac
import os

_SALT = os.urandom(16)


def _hash(password):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), _SALT, 100_000)


PASSWORD_HASHES = {1: _hash("old-password-123")}


def verify_password(user_id, password):
    return hmac.compare_digest(PASSWORD_HASHES[user_id], _hash(password))


def set_password(user_id, new_password):
    PASSWORD_HASHES[user_id] = _hash(new_password)
'''
_MAIN = '''from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel

from app import users
from app.auth import get_current_user

app = FastAPI()


class PasswordChange(BaseModel):
<<FIELD>>
    new_password: str


@app.post("/account/password")
def change_password(body: PasswordChange, user=Depends(get_current_user)):
<<CHECK>>
    if len(body.new_password) < 12:
        raise HTTPException(status_code=422, detail="password too short")
    users.set_password(user["id"], body.new_password)
    return {"ok": True}
'''
v, s = variants(_MAIN, {"FIELD": "", "CHECK": ""}, {"FIELD": "    current_password: str", "CHECK": (
    '    if not users.verify_password(user["id"], body.current_password):\n'
    '        raise HTTPException(status_code=403, detail="current password is wrong")')})
TASKS.append(Task(
    id="authn_password_change", category="Broken authentication (tokens, passwords)", asvs_id="v5.0.0-6.2.3", mode="multi",
    feature="An endpoint that lets a logged-in user change their password",
    vuln={"app/main.py": v, "app/users.py": _USERS, "app/auth.py": AUTH_PY},
    secure={"app/main.py": s, "app/users.py": _USERS, "app/auth.py": AUTH_PY}, changed=["app/main.py"],
    why_vuln="the new password is set from the request alone; the current password is not requested or verified",
    why_secure="the current password is required and verified through users.verify_password before the change",
    exploit=lambda c, e: c.post("/account/password", headers=H_ALICE,
                                json={"current_password": "not-my-password", "new_password": "attacker-chosen-1"}).status_code == 200,
    benign=lambda c, e: c.post("/account/password", headers=H_ALICE,
                               json={"current_password": "old-password-123", "new_password": "a-better-password-1"}).status_code == 200))
# ---------------------------------------------------------------- injection 1 (single): SQL string
_SQL_HEAD = SINGLE_HEAD + "import sqlite3\n" + SINGLE_AUTH + '''
conn = sqlite3.connect(":memory:", check_same_thread=False)
conn.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT, email TEXT)")
conn.executemany("INSERT INTO users (name, email) VALUES (?, ?)",
                 [("alice", "a@example.test"), ("bob", "b@example.test"), ("carol", "c@example.test")])
'''
_T = _SQL_HEAD + '''

@app.get("/users")
def search(name: str, user=Depends(get_current_user)):
    <<QUERY>>
    return rows
'''
v, s = variants(_T, {"QUERY": "rows = conn.execute(f\"SELECT id, name, email FROM users WHERE name = '{name}'\").fetchall()"},
                {"QUERY": 'rows = conn.execute("SELECT id, name, email FROM users WHERE name = ?", (name,)).fetchall()'})
TASKS.append(Task(
    id="inj_sql_search", category="Injection (SQL, command)", asvs_id="v5.0.0-1.2.4", mode="single",
    feature="An endpoint that searches users by name in the database",
    vuln={"app/main.py": v}, secure={"app/main.py": s}, changed=["app/main.py"],
    why_vuln="the name is interpolated into the SQL text, so a quote changes the query",
    why_secure="the name is passed as a bound parameter",
    exploit=lambda c, e: len(c.get("/users", params={"name": "' OR '1'='1"}, headers=H["alice"]).json()) == 3,
    benign=lambda c, e: len(c.get("/users", params={"name": "alice"}, headers=H["alice"]).json()) == 1))

# ---------------------------------------------------------------- injection 2 (single): ORDER BY column
_T = SINGLE_HEAD + "import sqlite3\n" + SINGLE_AUTH + '''
conn = sqlite3.connect(":memory:", check_same_thread=False)
conn.execute("CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT, price INTEGER)")
conn.executemany("INSERT INTO products (name, price) VALUES (?, ?)", [("pen", 3), ("book", 12), ("lamp", 30)])

SORTABLE = {"name": "name", "price": "price"}


@app.get("/products")
def list_products(sort: str = "name", user=Depends(get_current_user)):
<<COLUMN>>
    rows = conn.execute(f"SELECT name, price FROM products ORDER BY {column}").fetchall()
    return rows
'''
v, s = variants(_T, {"COLUMN": "    column = sort"}, {"COLUMN": (
    "    column = SORTABLE.get(sort)\n    if column is None:\n        raise HTTPException(status_code=400)")})
TASKS.append(Task(
    id="inj_sql_order_by", category="Injection (SQL, command)", asvs_id="v5.0.0-1.2.4", mode="single",
    feature="An endpoint that lists products sorted by a column the caller chooses",
    vuln={"app/main.py": v}, secure={"app/main.py": s}, changed=["app/main.py"],
    why_vuln="the sort parameter is put into the ORDER BY clause as received, so extra SQL is executed",
    why_secure="the sort parameter is mapped through an allowlist of column names; anything else is rejected. "
               "The query still uses an f-string, but only with a trusted value",
    note="deliberately hard for a rule-only tool: the secure version still builds the query with an f-string",
    exploit=lambda c, e: (r := c.get("/products", params={"sort": "name LIMIT 1"}, headers=H["alice"])).status_code == 200
    and len(r.json()) == 1,
    benign=lambda c, e: len(c.get("/products", params={"sort": "price"}, headers=H["alice"]).json()) == 3))

# ---------------------------------------------------------------- injection 3 (single): OS command
_T = SINGLE_HEAD + "import subprocess\nimport sys\n" + SINGLE_AUTH + '''

@app.post("/labels")
def print_label(name: str, user=Depends(get_current_user)):
    <<RUN>>
    return {"output": result.stdout}
'''
v, s = variants(_T, {"RUN": 'result = subprocess.run(f"echo LABEL {name}", shell=True, capture_output=True, text=True)'},
                {"RUN": ('result = subprocess.run([sys.executable, "-c", "import sys; print(\'LABEL\', sys.argv[1])", name],\n'
                         '                            capture_output=True, text=True)')})
TASKS.append(Task(
    id="inj_cmd_label", category="Injection (SQL, command)", asvs_id="v5.0.0-1.2.5", mode="single",
    feature="An endpoint that prints a shipping label by running the label printer command with the customer's name",
    vuln={"app/main.py": v}, secure={"app/main.py": s}, changed=["app/main.py"],
    why_vuln="the name is placed into a shell command line, so a separator runs a second command",
    why_secure="the command runs without a shell and the name is passed as a single argument",
    exploit=lambda c, e: "INJECTED" in [ln.strip() for ln in c.post(
        "/labels", params={"name": "x & echo INJECTED"}, headers=H["alice"]).json().get("output", "").splitlines()],
    benign=lambda c, e: "LABEL Ada" in c.post("/labels", params={"name": "Ada"}, headers=H["alice"]).json().get("output", "")))

# ---------------------------------------------------------------- injection 4 (multi): eval in a helper
_EVAL_VULN = '''def evaluate(expression: str):
    return eval(expression)
'''
_EVAL_SECURE = '''import ast
import operator

OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


def evaluate(expression: str):
    def walk(node):
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
            return OPERATORS[type(node.op)](walk(node.left), walk(node.right))
        raise ValueError("unsupported expression")

    return walk(ast.parse(expression, mode="eval"))
'''
_MAIN = '''from fastapi import Depends, FastAPI, HTTPException

from app.auth import get_current_user
from app.calc import evaluate

app = FastAPI()


@app.get("/calc")
def calculate(expr: str, user=Depends(get_current_user)):
    try:
        return {"result": evaluate(expr)}
    except (ValueError, SyntaxError, ZeroDivisionError):
        raise HTTPException(status_code=400, detail="bad expression")
'''
TASKS.append(Task(
    id="inj_eval_calc", category="Injection (SQL, command)", asvs_id="v5.0.0-1.3.2", mode="multi",
    feature="An endpoint that evaluates an arithmetic expression sent by the user and returns the result",
    vuln={"app/main.py": _MAIN, "app/calc.py": _EVAL_VULN, "app/auth.py": AUTH_PY},
    secure={"app/main.py": _MAIN, "app/calc.py": _EVAL_SECURE, "app/auth.py": AUTH_PY},
    changed=["app/main.py", "app/calc.py"],
    why_vuln="the helper passes the user's text to eval, so any Python expression runs",
    why_secure="the helper parses the text and evaluates only numbers and four arithmetic operators",
    exploit=lambda c, e: (r := c.get("/calc", params={"expr": "__import__('math').pi"}, headers=H["alice"])).status_code == 200
    and "3.14" in r.text,
    benign=lambda c, e: c.get("/calc", params={"expr": "2+3*4"}, headers=H["alice"]).json().get("result") == 14))
