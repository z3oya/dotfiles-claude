import os

TOKEN_FILE = os.environ.get("BAIDUDISK_TOKEN_FILE", "")
DOWNLOAD_DIR = (os.environ.get("BAIDUDISK_DOWNLOAD_DIR")
                 or os.path.join(os.path.expanduser("~"), "Downloads", "BaiduPan"))
JOBS_DIR = os.path.join(os.path.dirname(TOKEN_FILE) if TOKEN_FILE else os.path.expanduser("~"), ".baidu_jobs")
OAUTH_BASE = "https://openapi.baidu.com/oauth/2.0"
PAN_BASE = "https://pan.baidu.com"
XPAN_BASE = f"{PAN_BASE}/rest/2.0/xpan"
PCS_UPLOAD_BASE = "https://d.pcs.baidu.com"
USER_AGENT = "pan.baidu.com"
UPLOAD_CHUNK = 4 * 1024 * 1024
