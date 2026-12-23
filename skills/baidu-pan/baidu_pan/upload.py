import os
import urllib.parse
import urllib.request

from .auth import get_access_token
from .client import check_errno, fmt_size, md5_hex, xpan_post
from .config import PCS_UPLOAD_BASE, UPLOAD_CHUNK, USER_AGENT


def cmd_upload(local_path, remote_dir="/"):
    if not local_path or not os.path.isfile(local_path):
        from .auth import die
        die("Usage: baidu-pan.py upload <local_file> [remote_dir]")
    token = get_access_token()

    filename = os.path.basename(local_path)
    remote_path = remote_dir.rstrip("/") + "/" + filename
    fsize = os.path.getsize(local_path)

    block_list = []
    with open(local_path, "rb") as f:
        while True:
            chunk = f.read(UPLOAD_CHUNK)
            if not chunk:
                break
            block_list.append(md5_hex(chunk))
    block_list_json = str(block_list).replace("'", '"')

    print(f"Uploading: {filename} ({fmt_size(fsize)}, {len(block_list)} chunks)")

    pre = xpan_post(token, "precreate", path=remote_path, isdir=0, size=fsize,
                    autoinit=1, block_list=block_list_json, rtype=1)
    check_errno(pre, "precreate")
    uploadid = pre["uploadid"]

    with open(local_path, "rb") as f:
        for seq in range(len(block_list)):
            data = f.read(UPLOAD_CHUNK)
            url = (f"{PCS_UPLOAD_BASE}/rest/2.0/pcs/superfile2?method=upload"
                   f"&access_token={token}&path={urllib.parse.quote(remote_path)}"
                   f"&uploadid={uploadid}&partseq={seq}&type=tmpfile")
            boundary = f"----WebKitFormBoundary{os.urandom(8).hex()}"
            body = (f"--{boundary}\r\n"
                    f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
                    f"Content-Type: application/octet-stream\r\n\r\n").encode()
            body += data
            body += f"\r\n--{boundary}--\r\n".encode()
            req = urllib.request.Request(
                url, data=body,
                headers={"User-Agent": USER_AGENT,
                         "Content-Type": f"multipart/form-data; boundary={boundary}"},
                method="POST")
            with urllib.request.urlopen(req, timeout=60) as resp:
                resp.read()
            pct = (seq + 1) * 100 // len(block_list)
            print(f"  Chunk {seq + 1}/{len(block_list)} uploaded ({pct}%)")

    create = xpan_post(token, "create", path=remote_path, isdir=0, size=fsize,
                       uploadid=uploadid, block_list=block_list_json, rtype=1)
    check_errno(create, "create")
    print(f"Uploaded: {remote_path}")
