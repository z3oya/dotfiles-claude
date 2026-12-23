import concurrent.futures
import json
import os
import subprocess
import sys
import time
import urllib.request

from .auth import get_access_token
from .client import api_get, check_errno, fmt_size, xpan_list
from .config import DOWNLOAD_DIR, JOBS_DIR, USER_AGENT, XPAN_BASE


def cmd_download(filepath, threads=1):
    if not filepath:
        from .auth import die
        die("Usage: baidu-pan.py dl <filepath> [threads]")

    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    token = get_access_token()

    directory = os.path.dirname(filepath) or "/"
    filename = os.path.basename(filepath)

    entries, errno = xpan_list(token, directory, order="name")
    if errno != 0:
        from .auth import die
        die(f"list: errno={errno}")

    fs_id = next((f["fs_id"] for f in entries if f["server_filename"] == filename), None)
    if fs_id is None:
        from .auth import die
        die(f"File not found: {filepath}")

    import urllib.parse
    enc_fsids = urllib.parse.quote(json.dumps([fs_id]))
    meta = api_get(f"{XPAN_BASE}/multimedia?method=filemetas"
                   f"&fsids={enc_fsids}&dlink=1&access_token={token}")
    check_errno(meta, "filemetas")

    items = meta.get("list", [])
    if not items or not items[0].get("dlink"):
        from .auth import die
        die("No download link returned")

    dlink = items[0]["dlink"]
    total = items[0].get("size", 0)
    dl_url = f"{dlink}&access_token={token}"

    outfile = os.path.join(DOWNLOAD_DIR, filename)
    part_file = outfile + ".part"
    progress_file = part_file + ".progress"

    if threads > 1 and total > 0:
        _download_parallel(dl_url, total, outfile, part_file, progress_file, filename, threads)
    else:
        _download_single(dl_url, total, outfile, part_file, progress_file, filename)


def _download_single(dl_url, total, outfile, part_file, progress_file, filename):
    resume_from = 0

    if os.path.isfile(part_file):
        resume_from = os.path.getsize(part_file)
        if total > 0 and resume_from >= total:
            os.remove(part_file)
            resume_from = 0

    if resume_from > 0:
        print(f"Resuming from {fmt_size(resume_from)} ({resume_from * 100 // total}%)")
    else:
        print(f"Downloading: {filename} ({fmt_size(total)})")

    headers = {"User-Agent": USER_AGENT}
    if resume_from > 0:
        headers["Range"] = f"bytes={resume_from}-"

    req = urllib.request.Request(dl_url, headers=headers)
    mode = "ab" if resume_from > 0 else "wb"
    last_progress = 0
    with urllib.request.urlopen(req, timeout=60) as resp:
        with open(part_file, mode) as out:
            done = resume_from
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                out.write(chunk)
                done += len(chunk)
                now = time.monotonic()
                if now - last_progress >= 2:
                    last_progress = now
                    _write_progress(progress_file, done, total)

    _finalize(outfile, part_file, progress_file)


def _download_parallel(dl_url, total, outfile, part_file, progress_file, filename, threads):
    for f in (part_file, progress_file):
        if os.path.isfile(f):
            try:
                os.remove(f)
            except OSError:
                pass

    print(f"Downloading: {filename} ({fmt_size(total)}, {threads} threads)")

    chunk = total // threads
    ranges = []
    for i in range(threads):
        start = i * chunk
        end = (i + 1) * chunk - 1 if i < threads - 1 else total - 1
        ranges.append((i, start, end))

    seg_files = [f"{part_file}.seg{i}" for i in range(threads)]
    progress = {"done": 0}
    last_progress = [0.0]

    def download_seg(seg_id, start, end):
        seg_file = seg_files[seg_id]
        headers = {"User-Agent": USER_AGENT, "Range": f"bytes={start}-{end}"}
        req = urllib.request.Request(dl_url, headers=headers)
        with urllib.request.urlopen(req, timeout=120) as resp:
            with open(seg_file, "wb") as f:
                while True:
                    data = resp.read(65536)
                    if not data:
                        break
                    f.write(data)
                    progress["done"] += len(data)
                    now = time.monotonic()
                    if now - last_progress[0] >= 2:
                        last_progress[0] = now
                        _write_progress(progress_file, progress["done"], total)

    t0 = time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=threads) as pool:
        futures = [pool.submit(download_seg, sid, s, e) for sid, s, e in ranges]
        for fut in futures:
            fut.result()

    elapsed = time.time() - t0
    print(f"All segments done ({elapsed:.1f}s, {fmt_size(int(total / elapsed))}/s)")

    with open(part_file, "wb") as out:
        for seg_file in seg_files:
            with open(seg_file, "rb") as sf:
                while True:
                    data = sf.read(65536)
                    if not data:
                        break
                    out.write(data)
            try:
                os.remove(seg_file)
            except OSError:
                pass

    _finalize(outfile, part_file, progress_file)


def _write_progress(progress_file, done, total):
    try:
        with open(progress_file, "w") as pf:
            json.dump({"done": done, "total": total,
                       "pct": done * 100 // total if total else 0}, pf)
    except OSError:
        pass


def _finalize(outfile, part_file, progress_file):
    if os.path.isfile(progress_file):
        try:
            os.remove(progress_file)
        except OSError:
            pass
    try:
        os.rename(part_file, outfile)
    except OSError:
        from .auth import die
        die(f"Failed to rename {part_file} -> {outfile}")
    print(f"Done: {outfile} ({fmt_size(os.path.getsize(outfile))})")


def cmd_bg(filepath, threads=4):
    if not filepath:
        from .auth import die
        die("Usage: baidu-pan.py bg <filepath> [threads]")

    os.makedirs(JOBS_DIR, exist_ok=True)

    script = os.path.abspath(sys.argv[0])
    env = os.environ.copy()
    env["BAIDUDISK_DOWNLOAD_DIR"] = DOWNLOAD_DIR
    env["BAIDUDISK_TOKEN_FILE"] = os.environ.get("BAIDUDISK_TOKEN_FILE", "")

    log_file = os.path.join(JOBS_DIR, f"bg-{int(time.time())}.log")
    log_fh = open(log_file, "w")
    try:
        proc = subprocess.Popen(
            [sys.executable, "-u", script, "dl", filepath, str(threads)],
            env=env, stdout=log_fh, stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    except Exception as e:
        log_fh.close()
        from .auth import die
        die(f"Failed to start background download: {e}")
    log_fh.close()

    job = {"pid": proc.pid, "filepath": filepath, "log": log_file,
           "started": int(time.time()), "threads": threads}
    job_file = os.path.join(JOBS_DIR, f"{proc.pid}.json")
    with open(job_file, "w") as f:
        json.dump(job, f)

    print(f"Background download started (PID {proc.pid}, {threads} threads)")
    print(f"  Log: {log_file}")
    print(f"  Track: baidu-pan.py jobs")


def cmd_jobs():
    if not os.path.isdir(JOBS_DIR):
        print("No background downloads.")
        return

    found = False
    for name in sorted(os.listdir(JOBS_DIR)):
        if not name.endswith(".json"):
            continue
        job_file = os.path.join(JOBS_DIR, name)
        try:
            with open(job_file) as f:
                job = json.load(f)
        except Exception:
            continue

        pid = job["pid"]
        filepath = job["filepath"]
        filename = os.path.basename(filepath)
        started = time.strftime("%H:%M:%S", time.localtime(job["started"]))
        elapsed = int(time.time()) - job["started"]

        alive = False
        try:
            os.kill(pid, 0)
            alive = True
        except (ProcessLookupError, PermissionError):
            pass

        part_file = os.path.join(DOWNLOAD_DIR, filename + ".part")
        progress_file = part_file + ".progress"

        if not alive:
            status = "DONE" if not os.path.isfile(part_file) else "FAILED"
            try:
                os.remove(job_file)
            except OSError:
                pass
        elif os.path.isfile(progress_file):
            try:
                with open(progress_file) as pf:
                    prog = json.load(pf)
                status = f"{prog['pct']}%  {fmt_size(prog['done'])}/{fmt_size(prog['total'])}"
            except Exception:
                status = "downloading..."
        else:
            status = "starting..."

        found = True
        print(f"[{pid:>6}] {status:30s} {filename}  ({started}, {elapsed}s)")

    if not found:
        print("No background downloads.")
