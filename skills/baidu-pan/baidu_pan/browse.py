from .auth import get_access_token
from .client import fmt_entry, fmt_size, xpan, xpan_list, check_errno
from .config import PAN_BASE


def cmd_list(directory="/"):
    token = get_access_token()
    entries, errno = xpan_list(token, directory)
    if errno != 0:
        from .auth import die
        die(f"list: errno={errno}")
    print(f"==> {directory}")
    for f in entries:
        print(fmt_entry(f))


def cmd_find(directory="/", max_depth=5):
    token = get_access_token()

    def recurse(path, depth):
        if depth > max_depth:
            return
        entries, errno = xpan_list(token, path, order="name")
        if errno != 0 or not entries:
            return
        indent = "  " * depth
        for f in entries:
            name = f["server_filename"]
            if f.get("isdir"):
                print(f"{indent}[DIR ] {name}/")
                recurse(path.rstrip("/") + "/" + name, depth + 1)
            else:
                print(f"{indent}[FILE] {name}  {fmt_size(f.get('size', 0))}")

    print(f"==> {directory} (recursive, max_depth={max_depth})")
    recurse(directory.rstrip("/"), 0)


def cmd_search(keyword, directory="/"):
    if not keyword:
        from .auth import die
        die("Usage: baidu-pan.py search <keyword> [directory]")

    token = get_access_token()
    all_results = []
    start = 0
    page_size = 200

    while True:
        data = xpan(token, "search", key=keyword, dir=directory,
                    recursion=1, start=start, num=page_size, order="time")
        check_errno(data, "search")
        results = data.get("list", [])
        if not results:
            break
        all_results.extend(results)
        if len(results) < page_size:
            break
        start += page_size

    print(f"==> search '{keyword}' in {directory}: {len(all_results)} results")
    for f in all_results:
        print(fmt_entry(f))


def cmd_info():
    from .client import api_get
    token = get_access_token()
    uinfo = api_get(f"{PAN_BASE}/rest/2.0/xpan/nas?method=uinfo&access_token={token}")
    check_errno(uinfo, "uinfo")
    baidu_name = uinfo.get("baidu_name", "")
    vip_type = uinfo.get("vip_type", 0)
    vip_map = {0: "Free", 1: "VIP", 2: "SVIP"}
    uk = uinfo.get("uk", "")
    print(f"User: {baidu_name}  (uk={uk}, {vip_map.get(vip_type, vip_type)})")

    quota = api_get(f"{PAN_BASE}/api/quota?access_token={token}&checkfree=1")
    check_errno(quota, "quota")
    total = quota.get("total", 0)
    used = quota.get("used", 0)
    free = quota.get("free", quota.get("free_space", 0))
    print(f"Quota: {fmt_size(used)} / {fmt_size(total)}  (free: {fmt_size(free)})")
