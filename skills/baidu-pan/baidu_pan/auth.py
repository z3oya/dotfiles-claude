import json
import os
import sys
import time
import urllib.request

from .config import OAUTH_BASE, TOKEN_FILE, USER_AGENT


def die(msg, code=1):
    print(f"Error: {msg}", file=sys.stderr)
    sys.exit(code)


def load_creds():
    return os.environ.get("BAIDUDISK_APPKEY", ""), os.environ.get("BAIDUDISK_SECRETKEY", "")


def load_token():
    if not TOKEN_FILE or not os.path.isfile(TOKEN_FILE):
        return None
    try:
        with open(TOKEN_FILE) as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return None


def save_token(access_token, refresh_token, expires_in):
    if not TOKEN_FILE:
        die("BAIDUDISK_TOKEN_FILE is not set")
    with open(TOKEN_FILE, "w") as f:
        json.dump({
            "access_token": access_token,
            "refresh_token": refresh_token,
            "expires_in": expires_in,
            "obtained_at": int(time.time()),
        }, f)


def get_access_token():
    tk = load_token()
    if not tk or not tk.get("access_token"):
        die("Not authorized. Run: baidu-pan.py auth")

    obtained = tk.get("obtained_at", 0)
    ttl = tk.get("expires_in", 0)
    if obtained and ttl and obtained + ttl < time.time():
        appkey, secret = load_creds()
        if appkey and secret and tk.get("refresh_token"):
            url = (f"{OAUTH_BASE}/token?grant_type=refresh_token"
                   f"&refresh_token={tk['refresh_token']}"
                   f"&client_id={appkey}&client_secret={secret}")
            try:
                from .client import api_get
                data = api_get(url)
                if "access_token" in data:
                    save_token(data["access_token"], data["refresh_token"], data["expires_in"])
                    print("Token refreshed.", file=sys.stderr)
                    return data["access_token"]
            except Exception:
                pass
        die("Token expired and refresh failed. Run: baidu-pan.py auth")

    return tk["access_token"]


def cmd_auth_code():
    from .client import api_get
    appkey, secret = load_creds()
    if not appkey or not secret:
        die("BAIDUDISK_APPKEY and BAIDUDISK_SECRETKEY must be set")

    resp = api_get(f"{OAUTH_BASE}/device/code?response_type=device_code"
                   f"&client_id={appkey}&scope=basic,netdisk")
    device_code = resp["device_code"]
    user_code = resp["user_code"]
    print(f"User Code: {user_code}")
    print(f"Device Code: {device_code}")
    print(f"Open: https://openapi.baidu.com/device")
    print(f"Authorize, then run: baidu-pan.py auth-token {device_code}")


def cmd_auth_token(device_code):
    from .client import api_get
    appkey, secret = load_creds()
    if not appkey or not secret:
        die("BAIDUDISK_APPKEY and BAIDUDISK_SECRETKEY must be set")

    data = api_get(f"{OAUTH_BASE}/token?grant_type=device_token"
                   f"&code={device_code}&client_id={appkey}&client_secret={secret}")
    if "access_token" in data:
        save_token(data["access_token"], data["refresh_token"], data["expires_in"])
        print(f"Authorized! Token saved to {TOKEN_FILE}")
    else:
        die(f"Authorization failed: {data.get('error_description', data.get('error', 'unknown'))}")
