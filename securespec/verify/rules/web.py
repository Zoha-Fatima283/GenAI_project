import html
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from jinja2 import Environment

app = FastAPI()
# ruleid: shipit-cors-allow-all-origins
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True)
# ok: shipit-cors-allow-all-origins
app.add_middleware(CORSMiddleware, allow_origins=["https://app.example.com"])


# ruleid: shipit-secret-in-get-parameters
@app.get("/login")
def login(username: str, password: str):
    return {}


# ok: shipit-secret-in-get-parameters
@app.post("/login2")
def login2(username: str, password: str):
    return {}


# ok: shipit-secret-in-get-parameters
@app.get("/items")
def items(q: str):
    return {}


@app.get("/hello")
def hello(name: str):
    # ruleid: shipit-html-response-from-string-building
    return HTMLResponse(f"<h1>Hello {name}</h1>")


@app.get("/static-page")
def page():
    # ok: shipit-html-response-from-string-building
    return HTMLResponse("<h1>Hello</h1>")


@app.get("/hi/{name}", response_class=HTMLResponse)
def hi(name: str):
    # ruleid: shipit-html-response-from-string-building
    return f"<h1>Hi {name}</h1>"


@app.get("/hi2/{name}", response_class=HTMLResponse)
def hi2(name: str):
    # ok: shipit-html-response-from-string-building
    return "<h1>Hi</h1>"


@app.get("/hi3/{name}", response_class=HTMLResponse)
def hi3(name: str):
    # ok: shipit-html-response-from-string-building
    return f"<h1>Hi {html.escape(name)}</h1>"


# ruleid: shipit-jinja-autoescape-off
env = Environment(autoescape=False)
# ok: shipit-jinja-autoescape-off
env2 = Environment(autoescape=True)


def debug_flags():
    # ruleid: shipit-debug-mode-enabled
    a = FastAPI(debug=True)
    # ruleid: shipit-debug-mode-enabled
    a.debug = True
    # ok: shipit-debug-mode-enabled
    b = FastAPI(debug=False)
    # ok: shipit-debug-mode-enabled
    c = FastAPI()
    return a, b, c
