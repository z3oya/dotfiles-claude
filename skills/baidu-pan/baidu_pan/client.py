import hashlib
import json
import urllib.parse
import urllib.request

from .config import XPAN_BASE, USER_AGENT


def fmt_size(n):
    for unit, threshold in [("GB", 1 << 30), ("MB", 1 << 20), ("KB", 1 << 10)]:
        if n >= threshold:
            return f"{n / threshold:.1f}{unit}"
    return f"{n}B"


def fmt_entry(f, path_width=60):
    kind = "DIR " if f.get("isdir") else "FILE"
    name = f.get("path", f["server_filename"])
    return f"[{kind}] {name:{path_width}s} {fmt_size(f.get('size', 0)):>8s}"


def check_errno(data, label="API"):
    from .auth import die
    errno = data.get("errno", 0)
    if errno != 0:
        die(f"{label}: errno={errno} {data.get('errmsg', '')}")


def api_get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def api_post(url, form=None, timeout=30):
    data = None
    headers = {"User-Agent": USER_AGENT}
    if form:
        data = urllib.parse.urlencode(form).encode("utf-8")
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def xpan(token, method, **params):
    params["method"] = method
    params["access_token"] = token
    qs = urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
    return api_get(f"{XPAN_BASE}/file?{qs}")


def xpan_list(token, directory, order="time", limit=200):
    data = xpan(token, "list", dir=directory, order=order, start=0, limit=limit,
                web=1, folder=0, desc=1)
    errno = data.get("errno", 0)
    if errno != 0:
        return None, errno
    return data.get("list", []), 0


def xpan_post(token, method, opera=None, **form_params):
    path = f"{XPAN_BASE}/file?method={method}&access_token={token}"
    if opera:
        path += f"&opera={opera}"
    return api_post(path, form=form_params)


def md5_hex(data):
    return hashlib.md5(data).hexdigest()
