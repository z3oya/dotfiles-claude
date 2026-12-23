import sys

from .auth import cmd_auth_code, cmd_auth_token
from .browse import cmd_find, cmd_info, cmd_list, cmd_search
from .download import cmd_bg, cmd_download, cmd_jobs
from .manage import cmd_copy, cmd_delete, cmd_mkdir, cmd_move, cmd_rename
from .upload import cmd_upload


COMMANDS = {
    "auth":       (cmd_auth_code,  0, "Get user code for OAuth"),
    "auth-token": (cmd_auth_token, 1, "Exchange device code for token"),
    "info":       (cmd_info,       0, "Show user info and quota"),
    "list":   (cmd_list,   1, "List directory (default /)"),
    "find":   (cmd_find,   1, "Recursive directory listing"),
    "search": (cmd_search, 2, "Search files by keyword"),
    "dl":     (cmd_download, 1, "Download file (supports resume) [threads]"),
    "bg":     (cmd_bg,     1, "Background download [threads]"),
    "jobs":   (cmd_jobs,   0, "Show background download status"),
    "mkdir":  (cmd_mkdir,  1, "Create directory"),
    "cp":     (cmd_copy,   2, "Copy file <src> <dest>"),
    "mv":     (cmd_move,   2, "Move file <src> <dest>"),
    "rename": (cmd_rename, 2, "Rename file <path> <new_name>"),
    "rm":     (cmd_delete, 1, "Delete file or directory"),
    "upload": (cmd_upload, 1, "Upload local file [remote_dir]"),
}


def print_usage():
    print(f"Usage: {sys.argv[0]} <command> [args]\n")
    print("Commands:")
    for name, (_, _, desc) in COMMANDS.items():
        print(f"  {name:10s} {desc}")


def main():
    if len(sys.argv) < 2:
        print_usage()
        sys.exit(1)

    cmd = sys.argv[1]
    if cmd not in COMMANDS:
        print_usage()
        sys.exit(1)

    args = sys.argv[2:]
    if cmd == "auth":
        cmd_auth_code()
    elif cmd == "auth-token":
        cmd_auth_token(args[0] if args else "")
    elif cmd == "info":
        cmd_info()
    elif cmd == "list":
        cmd_list(args[0] if args else "/")
    elif cmd == "find":
        cmd_find(args[0] if args else "/")
    elif cmd == "search":
        cmd_search(args[0] if args else "", args[1] if len(args) > 1 else "/")
    elif cmd == "dl":
        cmd_download(args[0] if args else "", int(args[1]) if len(args) > 1 else 1)
    elif cmd == "bg":
        cmd_bg(args[0] if args else "", int(args[1]) if len(args) > 1 else 4)
    elif cmd == "jobs":
        cmd_jobs()
    elif cmd == "mkdir":
        cmd_mkdir(args[0] if args else "")
    elif cmd == "cp":
        cmd_copy(args[0] if args else "", args[1] if len(args) > 1 else "")
    elif cmd == "mv":
        cmd_move(args[0] if args else "", args[1] if len(args) > 1 else "")
    elif cmd == "rename":
        cmd_rename(args[0] if args else "", args[1] if len(args) > 1 else "")
    elif cmd == "rm":
        cmd_delete(args[0] if args else "")
    elif cmd == "upload":
        cmd_upload(args[0] if args else "", args[1] if len(args) > 1 else "/")
