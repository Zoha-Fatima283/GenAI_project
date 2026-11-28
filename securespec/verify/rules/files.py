import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

app = FastAPI()


@app.get("/files/{name}")
def read(name: str):
    # ruleid: shipit-path-traversal-from-route-parameter
    return open("/data/" + name).read()


@app.get("/download")
def download(path: str):
    # ruleid: shipit-path-traversal-from-route-parameter
    return FileResponse(path)


@app.get("/safe/{name}")
def safe(name: str):
    # ok: shipit-path-traversal-from-route-parameter
    return open(os.path.join("/data", os.path.basename(name))).read()


@app.get("/fixed")
def fixed():
    # ok: shipit-path-traversal-from-route-parameter
    return open("/data/index.html").read()
