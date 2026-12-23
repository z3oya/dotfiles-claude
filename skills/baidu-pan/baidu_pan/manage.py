import json
import os

from .auth import get_access_token
from .client import check_errno, xpan_post


def cmd_mkdir(dirpath):
    if not dirpath:
        from .auth import die
        die("Usage: baidu-pan.py mkdir <path>")
    token = get_access_token()
    data = xpan_post(token, "create", path=dirpath, isdir=1, size=0,
                     block_list="[]", rtype=1)
    check_errno(data, "mkdir")
    print(f"Created: {dirpath}")


def cmd_copy(src, dest):
    if not src or not dest:
        from .auth import die
        die("Usage: baidu-pan.py cp <src> <dest_dir_or_path>")
    token = get_access_token()
    filename = os.path.basename(src)
    dest_dir = dest if not os.path.basename(dest) else os.path.dirname(dest)
    newname = os.path.basename(dest) if os.path.basename(dest) and os.path.basename(dest) != filename else filename
    if os.path.basename(dest) and os.path.basename(dest) != filename:
        newname = os.path.basename(dest)
    filelist = json.dumps([{"path": src, "dest": dest_dir, "newname": newname}])
    data = xpan_post(token, "filemanager", opera="copy", async_=0, filelist=filelist)
    check_errno(data, "copy")
    print(f"Copied: {src} -> {dest_dir}/{newname}")


def cmd_move(src, dest):
    if not src or not dest:
        from .auth import die
        die("Usage: baidu-pan.py mv <src> <dest_dir_or_path>")
    token = get_access_token()
    filename = os.path.basename(src)
    dest_dir = dest if not os.path.basename(dest) else os.path.dirname(dest)
    newname = os.path.basename(dest) if os.path.basename(dest) and os.path.basename(dest) != filename else filename
    if os.path.basename(dest) and os.path.basename(dest) != filename:
        newname = os.path.basename(dest)
    filelist = json.dumps([{"path": src, "dest": dest_dir, "newname": newname}])
    data = xpan_post(token, "filemanager", opera="move", async_=0, filelist=filelist)
    check_errno(data, "move")
    print(f"Moved: {src} -> {dest_dir}/{newname}")


def cmd_rename(filepath, newname):
    if not filepath or not newname:
        from .auth import die
        die("Usage: baidu-pan.py rename <path> <new_name>")
    token = get_access_token()
    filelist = json.dumps([{"path": filepath, "newname": newname}])
    data = xpan_post(token, "filemanager", opera="rename", async_=0, filelist=filelist)
    check_errno(data, "rename")
    print(f"Renamed: {filepath} -> {newname}")


def cmd_delete(filepath):
    if not filepath:
        from .auth import die
        die("Usage: baidu-pan.py rm <path>")
    token = get_access_token()
    filelist = json.dumps([filepath])
    data = xpan_post(token, "filemanager", opera="delete", async_=0, filelist=filelist)
    check_errno(data, "delete")
    print(f"Deleted: {filepath}")
