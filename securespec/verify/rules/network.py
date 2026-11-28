import ssl

import httpx
import requests


def calls(url, ctx):
    # ruleid: shipit-tls-verification-disabled
    requests.get(url, verify=False)
    # ruleid: shipit-tls-verification-disabled
    httpx.post(url, verify=False)
    # ruleid: shipit-tls-verification-disabled
    httpx.AsyncClient(verify=False)
    # ruleid: shipit-tls-verification-disabled
    ssl._create_unverified_context()
    # ruleid: shipit-tls-verification-disabled
    ctx.verify_mode = ssl.CERT_NONE
    # ruleid: shipit-tls-verification-disabled
    ctx.check_hostname = False
    # ok: shipit-tls-verification-disabled
    requests.get(url, timeout=5)
    # ok: shipit-tls-verification-disabled
    requests.get(url, verify="/etc/ssl/internal-ca.pem")
    # ok: shipit-tls-verification-disabled
    ctx.check_hostname = True


def redirects(url):
    # ruleid: shipit-outgoing-requests-follow-redirects
    requests.get(url, allow_redirects=True)
    # ruleid: shipit-outgoing-requests-follow-redirects
    httpx.get(url, follow_redirects=True)
    # ruleid: shipit-outgoing-requests-follow-redirects
    httpx.AsyncClient(follow_redirects=True)
    # ok: shipit-outgoing-requests-follow-redirects
    requests.get(url, allow_redirects=False)
    # ok: shipit-outgoing-requests-follow-redirects
    httpx.get(url, follow_redirects=False)
