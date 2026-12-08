import os
import re
import io
import csv
import sys
import stat
import hmac
import json
import glob
import time
import uuid
import shlex
import shutil
import signal
import base64
import hashlib
import secrets
import zipfile
import asyncio
import logging
import subprocess
import threading
from types import SimpleNamespace
import httpx
import trio
from flask import Flask, Response, request, jsonify, render_template, send_from_directory, session

from holehe.core import import_submodules, get_functions, launch_module, is_email
import maigret
import maigret.settings
from maigret.checking import build_cloudflare_bypass_config
from maigret.result import MaigretCheckStatus
from maigret.sites import MaigretDatabase

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# JOHN_DIR: qovluq strukturu -> john-gui/ (bu skript) yanında john-1.9.0-jumbo-1-win64/run/ olmalidir
JOHN_ROOT_CANDIDATES = glob.glob(os.path.join(BASE_DIR, "john-*", "run"))
JOHN_RUN_DIR = JOHN_ROOT_CANDIDATES[0] if JOHN_ROOT_CANDIDATES else os.path.join(BASE_DIR, "run")

UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

CAPABILITIES_PATH = os.path.join(BASE_DIR, "data", "capabilities.json")
with open(CAPABILITIES_PATH, "r", encoding="utf-8") as _f:
    CAPABILITIES = json.load(_f)

# tool adindan -> {exts, desc} teze axtaris ucun
TOOL_INFO = {}
for _cat in CAPABILITIES:
    for _item in _cat["items"]:
        TOOL_INFO[_item["tool"]] = _item

app = Flask(__name__)
app.secret_key = os.environ.get("SECSUITE_SECRET_KEY") or secrets.token_hex(32)

LOGIN_FILE = os.path.join(BASE_DIR, "login.txt")
LOGIN_FILE_ALT = os.path.join(BASE_DIR, "login.txt.txt")
SAMPLE_LOGIN_FILE = os.path.join(BASE_DIR, "login.numune.txt")
DEFAULT_SAMPLE_PAIRS = {("numune_admin", "numune_12345")}


def _resolve_login_file():
    """Return active login credentials file path (supports Windows double .txt extension)."""
    if os.path.isfile(LOGIN_FILE):
        return LOGIN_FILE
    if os.path.isfile(LOGIN_FILE_ALT):
        return LOGIN_FILE_ALT
    return None

IS_WINDOWS = os.name == "nt"
JOHN_EXE = os.path.join(JOHN_RUN_DIR, "john.exe" if IS_WINDOWS else "john")

# *2john konvertorlerinin uzantiya gore xeritesi - capabilities.json-dan avtomatik qurulur
CONVERTERS = {}
for _tool, _info in TOOL_INFO.items():
    for _ext in _info.get("exts", []):
        CONVERTERS.setdefault(_ext, _tool)

# Aktiv proses idaresi
current_process = {"proc": None, "lock": threading.Lock()}
log_buffer = {"lines": [], "lock": threading.Lock()}


def _reset_log():
    with log_buffer["lock"]:
        log_buffer["lines"] = []


def _append_log(line):
    with log_buffer["lock"]:
        log_buffer["lines"].append(line)
        # cox uzun olmasin
        if len(log_buffer["lines"]) > 5000:
            log_buffer["lines"] = log_buffer["lines"][-5000:]


def _run_and_stream(cmd, cwd=None):
    _reset_log()
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            universal_newlines=True,
        )
    except FileNotFoundError as e:
        _append_log(f"[XETA] Fayl tapilmadi: {e}")
        return
    except Exception as e:
        _append_log(f"[XETA] {e}")
        return

    with current_process["lock"]:
        current_process["proc"] = proc

    _append_log(f"[KOMANDA] {' '.join(cmd)}")
    try:
        for line in iter(proc.stdout.readline, ""):
            if line == "" and proc.poll() is not None:
                break
            if line:
                _append_log(line.rstrip("\n"))
        proc.wait()
        _append_log(f"[BITDI] cixis kodu: {proc.returncode}")
    except Exception as e:
        _append_log(f"[XETA] {e}")
    finally:
        with current_process["lock"]:
            current_process["proc"] = None


def _get_machine_secret():
    """Derive a per-machine key so copied login files do not work on other devices."""
    parts = [os.environ.get("COMPUTERNAME", ""), str(uuid.getnode())]
    if IS_WINDOWS:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography") as key:
                guid, _ = winreg.QueryValueEx(key, "MachineGuid")
                parts.append(str(guid))
        except Exception:
            pass
    return hashlib.sha256("|".join(parts).encode("utf-8")).digest()


def _hash_password(plain_password):
    """Hash a plaintext password using salted PBKDF2-SHA256."""
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt.encode("ascii"), 200_000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def _verify_password(plain_password, stored_value):
    """Verify plaintext or PBKDF2-SHA256 stored password in constant time."""
    if stored_value.startswith("pbkdf2_sha256$"):
        parts = stored_value.split("$")
        if len(parts) != 3:
            return False
        _, salt, expected_hex = parts
        dk = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt.encode("ascii"), 200_000)
        return secrets.compare_digest(dk.hex(), expected_hex)
    return secrets.compare_digest(plain_password, stored_value)


def _sign_device(login_val, parol_hash):
    """Compute machine-bound HMAC signature for a credential record."""
    msg = f"{login_val}:{parol_hash}".encode("utf-8")
    return hmac.new(_get_machine_secret(), msg, hashlib.sha256).hexdigest()


def _find_duplicate_login_files():
    """Detect unauthorized duplicate login files (e.g. 'login - Copy.txt') in BASE_DIR."""
    allowed = {"login.numune.txt", "login.txt"}
    if not os.path.isfile(LOGIN_FILE) and os.path.isfile(LOGIN_FILE_ALT):
        allowed = {"login.numune.txt", "login.txt.txt"}
    duplicates = []
    try:
        for fname in os.listdir(BASE_DIR):
            low = fname.lower()
            if "login" in low and low.endswith(".txt") and low not in allowed:
                duplicates.append(fname)
    except OSError:
        pass
    return duplicates


def _parse_credentials_file(path):
    """Parse login:, parol:, and optional device_sig: records from a credentials file."""
    records = []
    if not os.path.isfile(path):
        return records
    try:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as fh:
            lines = fh.readlines()
    except OSError:
        return records

    current = None
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, val = line.split(":", 1)
        k = key.strip().lower()
        v = val.strip()
        if k == "login":
            if current and current.get("parol") is not None:
                records.append(current)
            current = {"login": v, "parol": None, "device_sig": None}
        elif k == "parol" and current is not None:
            current["parol"] = v
        elif k == "device_sig" and current is not None:
            current["device_sig"] = v
    if current and current.get("parol") is not None:
        records.append(current)
    return records


def _save_secured_credentials(path, records):
    """Rewrite login file with hashed passwords and machine-bound signatures."""
    lines = [
        "# SecSuite Qorunan Giriş Faylı (Parollar şifrələnib və bu cihaza bağlanıb)",
        "# Şifrəni dəyişmək üçün yalnız 'parol:' sətrinə yeni şifrəni yaz və yadda saxla.",
        "",
    ]
    for rec in records:
        lines.append(f"login:{rec['login']}")
        lines.append(f"parol:{rec['parol']}")
        if rec.get("device_sig"):
            lines.append(f"device_sig:{rec['device_sig']}")
        lines.append("")

    if os.path.exists(path):
        try:
            os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        except OSError:
            pass
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))


def _get_sample_pairs():
    """Return sample credential pairs that must never work on the login panel."""
    blocked = set(DEFAULT_SAMPLE_PAIRS)
    for rec in _parse_credentials_file(SAMPLE_LOGIN_FILE):
        blocked.add((rec["login"], rec["parol"]))
    return blocked


def _is_authenticated():
    """Check whether session is authenticated, login file exists, and no duplicate copies exist."""
    return (
        bool(session.get("authenticated"))
        and (_resolve_login_file() is not None)
        and (not _find_duplicate_login_files())
    )


@app.before_request
def _require_login_guard():
    """Protect API endpoints unless authenticated."""
    path = request.path
    if path.startswith("/static/") or path in ("/", "/login", "/api/login", "/api/logout", "/api/auth/status"):
        return None
    if not _is_authenticated():
        return jsonify({"error": "Giriş tələb olunur (401)"}), 401
    return None


@app.route("/")
@app.route("/login")
def index():
    if not _is_authenticated():
        return render_template("login.html", login_file_exists=(_resolve_login_file() is not None))
    return render_template("index.html", current_user=session.get("user", ""))


@app.route("/api/auth/status")
def api_auth_status():
    return jsonify({
        "authenticated": _is_authenticated(),
        "user": session.get("user", "") if _is_authenticated() else "",
        "login_file_exists": (_resolve_login_file() is not None),
        "duplicates": _find_duplicate_login_files(),
    })


@app.route("/api/login", methods=["POST"])
def api_login():
    """Validate login/parol against login.txt with anti-copy, hash protection, and sample blocking."""
    duplicates = _find_duplicate_login_files()
    if duplicates:
        return jsonify({
            "ok": False,
            "code": "duplicate_copy",
            "error": f"Təhlükəsizlik xətası: qovluqda kopya giriş faylı tapıldı ({', '.join(duplicates)}). Artıq kopyaları silin!",
        }), 403

    active_login_file = _resolve_login_file()
    if not active_login_file:
        return jsonify({
            "ok": False,
            "code": "no_file",
            "error": "Qeydiyyatdan keçməmisən! login.txt faylı tapılmadı. login.numune.txt faylını kopyalayıb adını login.txt et və öz məlumatlarını yaz.",
        }), 403

    data = request.get_json(force=True)
    login_val = (data.get("login") or "").strip()
    parol_val = data.get("parol") or ""
    if not login_val or not parol_val:
        return jsonify({"ok": False, "error": "Login və parol boş ola bilməz."}), 400

    # Block sample credentials and sample README text from ever opening the panel
    if "numune giris fayli" in login_val.lower() or "nümunə giriş faylı" in login_val.lower():
        return jsonify({
            "ok": False,
            "code": "sample_blocked",
            "error": "Nümunə yazısı giriş üçün istifadə oluna bilməz!",
        }), 403

    for s_login, s_parol in _get_sample_pairs():
        if secrets.compare_digest(login_val, s_login) and secrets.compare_digest(parol_val, s_parol):
            return jsonify({
                "ok": False,
                "code": "sample_blocked",
                "error": "Nümunə fayldakı kod login panelində işləmir! login.txt faylında öz login və parolunu yaz.",
            }), 403

    records = _parse_credentials_file(active_login_file)
    if not records:
        return jsonify({
            "ok": False,
            "code": "empty_file",
            "error": "login.txt faylında düzgün 'login:' və 'parol:' sətirləri tapılmadı.",
        }), 403

    matched = False
    device_mismatch = False
    needs_upgrade = False

    for rec in records:
        if not secrets.compare_digest(login_val, rec["login"]):
            continue
        stored_parol = rec["parol"]
        if stored_parol.startswith("pbkdf2_sha256$"):
            expected_sig = _sign_device(rec["login"], stored_parol)
            if not rec.get("device_sig") or not secrets.compare_digest(rec["device_sig"], expected_sig):
                device_mismatch = True
                break
            if _verify_password(parol_val, stored_parol):
                matched = True
                break
        else:
            if _verify_password(parol_val, stored_parol):
                hashed = _hash_password(parol_val)
                rec["parol"] = hashed
                rec["device_sig"] = _sign_device(rec["login"], hashed)
                needs_upgrade = True
                matched = True
                break

    if device_mismatch:
        return jsonify({
            "ok": False,
            "code": "device_mismatch",
            "error": "Təhlükəsizlik xətası: bu giriş faylı başqa cihazdan kopyalanıb və ya dəyişdirilib!",
        }), 403

    if matched:
        if needs_upgrade:
            _save_secured_credentials(active_login_file, records)
        session["authenticated"] = True
        session["user"] = login_val
        return jsonify({"ok": True, "user": login_val})

    return jsonify({
        "ok": False,
        "code": "not_registered",
        "error": "Qeydiyyatdan keçməmisən və ya login / parol yanlışdır!",
    }), 401


@app.route("/api/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify({"ok": True})


@app.route("/api/status")
def api_status():
    exists = os.path.isfile(JOHN_EXE)
    with current_process["lock"]:
        running = current_process["proc"] is not None and current_process["proc"].poll() is None
    return jsonify({
        "john_found": exists,
        "john_path": JOHN_EXE,
        "run_dir": JOHN_RUN_DIR,
        "running": running,
    })


@app.route("/api/upload", methods=["POST"])
def api_upload():
    if "file" not in request.files:
        return jsonify({"error": "fayl gonderilmeyib"}), 400
    f = request.files["file"]
    if f.filename == "":
        return jsonify({"error": "bos fayl adi"}), 400
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", f.filename)
    path = os.path.join(UPLOAD_DIR, safe_name)
    f.save(path)
    return jsonify({"filename": safe_name, "path": path})


@app.route("/api/capabilities")
def api_capabilities():
    """Kateqoriyalara bolunmus 2john aletlerinin siyahisi (A1 seviyeli izahlarla)."""
    return jsonify(CAPABILITIES)


@app.route("/api/convert", methods=["POST"])
def api_convert():
    """Yuklenen hedef faylı (zip/rar/pdf/office ve s.) hash-a cevirir.
    'tool' gonderilse (kateqoriyadan secilmis alet), o isledilir;
    gonderilmese, fayl uzantisina gore avtomatik tapilir."""
    data = request.get_json(force=True)
    filename = data.get("filename", "")
    forced_tool = data.get("tool", "")
    src_path = os.path.join(UPLOAD_DIR, filename)
    if not os.path.isfile(src_path):
        return jsonify({"error": "fayl tapilmadi"}), 404

    if forced_tool:
        if forced_tool not in TOOL_INFO:
            return jsonify({"error": f"tanınmayan alet: {forced_tool}"}), 400
        converter = forced_tool
    else:
        ext = os.path.splitext(filename)[1].lower()
        converter = CONVERTERS.get(ext)
    if not converter:
        return jsonify({"error": f"Avtomatik alet tapılmadı. Yuxarıdakı kateqoriyalardan uyğun aləti özün seç."}), 400

    conv_path = os.path.join(JOHN_RUN_DIR, converter)
    if not os.path.isfile(conv_path):
        return jsonify({"error": f"converter tapilmadi: {converter}"}), 404

    hash_out = os.path.join(UPLOAD_DIR, filename + ".hash.txt")

    if converter.endswith(".py"):
        cmd = [sys.executable if not IS_WINDOWS else "python", conv_path, src_path]
    elif converter.endswith(".pl"):
        cmd = ["perl", conv_path, src_path]
    else:
        cmd = [conv_path, src_path]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except FileNotFoundError:
        return jsonify({"error": f"calisdirici tapilmadi (perl/python PATH-da olmaya biler): {cmd[0]}"}), 500
    except subprocess.TimeoutExpired:
        return jsonify({"error": "converter vaxti bitdi (timeout)"}), 500

    output = result.stdout + result.stderr
    if result.returncode != 0 and not output.strip():
        return jsonify({"error": "converter ise salina bilmedi", "raw": output}), 500

    with open(hash_out, "w", encoding="utf-8", errors="ignore") as fh:
        fh.write(output)

    return jsonify({"hash_file": os.path.basename(hash_out), "preview": output[:2000]})


@app.route("/api/wordlists")
def api_wordlists():
    """run/ qovluğundaki hazir .lst/.chr wordlist-leri sadala."""
    lists = []
    if os.path.isdir(JOHN_RUN_DIR):
        for f in os.listdir(JOHN_RUN_DIR):
            if f.endswith(".lst") or f.endswith(".chr"):
                lists.append(f)
    return jsonify(sorted(lists))


@app.route("/api/start", methods=["POST"])
def api_start():
    with current_process["lock"]:
        if current_process["proc"] is not None and current_process["proc"].poll() is None:
            return jsonify({"error": "artiq bir proses isleyir"}), 409

    data = request.get_json(force=True)
    hash_file = data.get("hash_file")
    mode = data.get("mode", "wordlist")  # wordlist | incremental | mask | single
    wordlist = data.get("wordlist", "password.lst")
    mask = data.get("mask", "")
    format_ = data.get("format", "")  # bos = avtomatik aşkarlama

    if not hash_file:
        return jsonify({"error": "hash_file goster"}), 400

    hash_path = os.path.join(UPLOAD_DIR, hash_file)
    if not os.path.isfile(hash_path):
        return jsonify({"error": "hash fayli tapilmadi"}), 404

    if not os.path.isfile(JOHN_EXE):
        return jsonify({"error": f"john.exe tapilmadi: {JOHN_EXE}"}), 404

    cmd = [JOHN_EXE]
    if format_:
        cmd.append(f"--format={format_}")

    if mode == "wordlist":
        wl_path = os.path.join(JOHN_RUN_DIR, wordlist)
        cmd.append(f"--wordlist={wl_path}")
        cmd.append("--rules")
    elif mode == "incremental":
        cmd.append("--incremental")
    elif mode == "mask":
        if not mask:
            return jsonify({"error": "mask mode ucun mask gerekdir (mes: ?l?l?l?l?d?d)"}), 400
        cmd.append(f"--mask={mask}")
    elif mode == "single":
        cmd.append("--single")
    else:
        return jsonify({"error": "bilinmeyen mode"}), 400

    cmd.append(hash_path)

    t = threading.Thread(target=_run_and_stream, args=(cmd, JOHN_RUN_DIR), daemon=True)
    t.start()
    return jsonify({"started": True, "command": " ".join(cmd)})


@app.route("/api/stop", methods=["POST"])
def api_stop():
    with current_process["lock"]:
        proc = current_process["proc"]
        if proc is None or proc.poll() is not None:
            return jsonify({"stopped": False, "message": "isleyen proses yoxdur"})
        try:
            if IS_WINDOWS:
                proc.send_signal(signal.CTRL_BREAK_EVENT)
            else:
                proc.terminate()
        except Exception:
            proc.kill()
    return jsonify({"stopped": True})


@app.route("/api/log")
def api_log():
    with log_buffer["lock"]:
        return jsonify({"lines": list(log_buffer["lines"])})


@app.route("/api/show", methods=["POST"])
def api_show():
    """Tapilan parollari gosterir (john --show)."""
    data = request.get_json(force=True)
    hash_file = data.get("hash_file")
    format_ = data.get("format", "")
    if not hash_file:
        return jsonify({"error": "hash_file goster"}), 400
    hash_path = os.path.join(UPLOAD_DIR, hash_file)
    if not os.path.isfile(hash_path):
        return jsonify({"error": "hash fayli tapilmadi"}), 404

    cmd = [JOHN_EXE]
    if format_:
        cmd.append(f"--format={format_}")
    cmd.append("--show")
    cmd.append(hash_path)

    try:
        result = subprocess.run(cmd, cwd=JOHN_RUN_DIR, capture_output=True, text=True, timeout=30)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    return jsonify({"output": result.stdout + result.stderr})


# ---------------------------------------------------------------------------
# Holehe OSINT inteqrasiyasi
# ---------------------------------------------------------------------------
holehe_state = {
    "lock": threading.Lock(),
    "running": False,
    "email": "",
    "total": 0,
    "completed": 0,
    "started_at": 0.0,
    "finished_at": 0.0,
    "results": [],
    "error": "",
    "cancel_scope": None,
    "trio_token": None,
    "cancelled": False,
}


def _get_holehe_functions(no_password_recovery=False):
    """Load Holehe website check functions."""
    modules = import_submodules("holehe.modules")
    return get_functions(modules, SimpleNamespace(nopasswordrecovery=no_password_recovery))


def _holehe_worker(email, timeout, no_password_recovery):
    """Run Holehe async checks inside a background thread using Trio."""
    try:
        websites = _get_holehe_functions(no_password_recovery)
    except Exception as exc:
        with holehe_state["lock"]:
            holehe_state["running"] = False
            holehe_state["error"] = f"Modullar yuklenmedi: {exc}"
            holehe_state["finished_at"] = time.time()
        return

    with holehe_state["lock"]:
        holehe_state["total"] = len(websites)
        holehe_state["completed"] = 0
        holehe_state["results"] = []
        holehe_state["error"] = ""

    async def _run_single(fn, client, limiter):
        parts = getattr(fn, "__module__", "").split(".")
        category = parts[2] if len(parts) > 2 else "other"

        async def _attempt():
            out_buf = []
            try:
                await launch_module(fn, email, client, out_buf)
            except Exception as exc:
                out_buf.append({
                    "name": fn.__name__,
                    "domain": fn.__name__,
                    "rateLimit": False,
                    "error": True,
                    "exists": False,
                    "emailrecovery": None,
                    "phoneNumber": None,
                    "others": {"Error": type(exc).__name__},
                })
            return out_buf

        async with limiter:
            local_out = await _attempt()
            if local_out and local_out[0].get("error"):
                await trio.sleep(0.6)
                retry_out = await _attempt()
                if retry_out and not retry_out[0].get("error"):
                    local_out = retry_out

        # Deduplicate per module (fixes modules like strava appending twice)
        picked = None
        for item in local_out:
            if picked is None or item.get("exists") or (not item.get("rateLimit") and picked.get("rateLimit")):
                picked = item

        with holehe_state["lock"]:
            if picked is not None:
                enriched = dict(picked)
                enriched["category"] = category
                holehe_state["results"].append(enriched)
            holehe_state["completed"] += 1

    async def _runner():
        token = trio.lowlevel.current_trio_token()
        limiter = trio.CapacityLimiter(12)
        with trio.CancelScope() as scope:
            with holehe_state["lock"]:
                holehe_state["cancel_scope"] = scope
                holehe_state["trio_token"] = token
                if holehe_state["cancelled"]:
                    scope.cancel()
            async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
                async with trio.open_nursery() as nursery:
                    for fn in websites:
                        nursery.start_soon(_run_single, fn, client, limiter)

    try:
        trio.run(_runner)
    except Exception as exc:
        with holehe_state["lock"]:
            holehe_state["error"] = str(exc)
    finally:
        with holehe_state["lock"]:
            holehe_state["running"] = False
            holehe_state["finished_at"] = time.time()
            holehe_state["cancel_scope"] = None
            holehe_state["trio_token"] = None
            h_results = list(holehe_state["results"])
        found_items = [r for r in h_results if r.get("exists")]
        if h_results:
            _record_osint_history(
                kind="holehe",
                target=email,
                summary=f"{len(found_items)} hesab tapıldı ({len(h_results)} yoxlanıldı)",
                details={
                    "found": [
                        {
                            "domain": r.get("domain") or r.get("name"),
                            "category": r.get("category"),
                            "emailrecovery": r.get("emailrecovery"),
                            "phoneNumber": r.get("phoneNumber"),
                            "others": r.get("others"),
                        }
                        for r in found_items
                    ]
                },
            )


@app.route("/api/holehe/start", methods=["POST"])
def api_holehe_start():
    """Start a Holehe email OSINT scan."""
    data = request.get_json(force=True)
    email = (data.get("email") or "").strip()
    timeout = int(data.get("timeout") or 10)
    timeout = max(3, min(timeout, 30))
    no_pw_rec = bool(data.get("no_password_recovery", False))

    if not is_email(email):
        return jsonify({"error": "Duzgun e-poct unvani daxil edin (mes: user@example.com)"}), 400

    with holehe_state["lock"]:
        if holehe_state["running"]:
            return jsonify({"error": "Artiq bir Holehe axtarisi davam edir"}), 409
        holehe_state["running"] = True
        holehe_state["email"] = email
        holehe_state["total"] = 0
        holehe_state["completed"] = 0
        holehe_state["started_at"] = time.time()
        holehe_state["finished_at"] = 0.0
        holehe_state["results"] = []
        holehe_state["error"] = ""
        holehe_state["cancelled"] = False

    t = threading.Thread(
        target=_holehe_worker,
        args=(email, timeout, no_pw_rec),
        daemon=True,
    )
    t.start()
    return jsonify({"started": True, "email": email})


@app.route("/api/holehe/stop", methods=["POST"])
def api_holehe_stop():
    """Cancel an active Holehe scan."""
    with holehe_state["lock"]:
        if not holehe_state["running"]:
            return jsonify({"stopped": False, "message": "Aktiv axtaris yoxdur"})
        holehe_state["cancelled"] = True
        scope = holehe_state["cancel_scope"]
        token = holehe_state["trio_token"]

    if scope is not None and token is not None:
        try:
            token.run_sync_soon(scope.cancel)
        except Exception:
            pass
    return jsonify({"stopped": True})


@app.route("/api/holehe/status")
def api_holehe_status():
    """Return live progress, summary counts, and sorted results for Holehe."""
    with holehe_state["lock"]:
        running = holehe_state["running"]
        email = holehe_state["email"]
        total = holehe_state["total"]
        completed = holehe_state["completed"]
        started_at = holehe_state["started_at"]
        finished_at = holehe_state["finished_at"]
        error = holehe_state["error"]
        cancelled = holehe_state["cancelled"]
        results = list(holehe_state["results"])

    end_ts = time.time() if running else (finished_at or started_at)
    elapsed = round(max(0.0, end_ts - started_at), 2) if started_at else 0.0

    found = sum(1 for r in results if r.get("exists"))
    rate_limited = sum(1 for r in results if r.get("rateLimit"))
    errors = sum(1 for r in results if r.get("error"))
    not_found = max(0, len(results) - found - rate_limited - errors)

    # Sort: found first, then rate-limited, then not-found, then errors, then name
    def _sort_key(item):
        if item.get("exists"):
            rank = 0
        elif item.get("rateLimit"):
            rank = 2
        elif item.get("error"):
            rank = 3
        else:
            rank = 1
        return (rank, (item.get("domain") or item.get("name") or "").lower())

    results.sort(key=_sort_key)

    return jsonify({
        "running": running,
        "email": email,
        "total": total,
        "completed": completed,
        "elapsed": elapsed,
        "cancelled": cancelled,
        "error": error,
        "summary": {
            "found": found,
            "not_found": not_found,
            "rate_limited": rate_limited,
            "error": errors,
        },
        "results": results,
    })


@app.route("/api/holehe/export")
def api_holehe_export():
    """Export latest Holehe scan results as CSV."""
    with holehe_state["lock"]:
        email = holehe_state["email"] or "scan"
        results = list(holehe_state["results"])

    if not results:
        return jsonify({"error": "Export ucun netice yoxdur"}), 404

    buf = io.StringIO()
    fieldnames = ["name", "domain", "category", "exists", "rateLimit", "error", "emailrecovery", "phoneNumber", "others"]
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    for row in results:
        writer.writerow({k: row.get(k) for k in fieldnames})

    safe_email = re.sub(r"[^A-Za-z0-9._@-]", "_", email)
    return Response(
        buf.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=holehe_{safe_email}.csv"},
    )


# ---------------------------------------------------------------------------
# Maigret Username OSINT inteqrasiyasi
# ---------------------------------------------------------------------------
MAIGRET_DB_FILE = os.path.join(BASE_DIR, "maigret", "resources", "data.json")
maigret_state = {
    "lock": threading.Lock(),
    "running": False,
    "username": "",
    "total": 0,
    "completed": 0,
    "started_at": 0.0,
    "finished_at": 0.0,
    "results": {},
    "error": "",
    "cancelled": False,
    "loop": None,
    "task": None,
}


class _MaigretStreamNotify:
    """Collect per-site Maigret progress and results safely."""

    def __init__(self, state_dict):
        self.state = state_dict
        self.sites = {}

    def set_total(self, total):
        with self.state["lock"]:
            self.state["total"] = total

    def set_sites(self, sites):
        self.sites = sites or {}

    def update(self, result, is_similar=False):
        site = self.sites.get(result.site_name)
        tags = list(getattr(site, "tags", None) or getattr(result, "tags", None) or [])
        url_main = getattr(site, "url_main", "") if site else ""

        if result.status == MaigretCheckStatus.CLAIMED:
            status_str = "claimed"
        elif result.status == MaigretCheckStatus.AVAILABLE:
            status_str = "available"
        elif result.status == MaigretCheckStatus.ILLEGAL:
            status_str = "illegal"
        else:
            status_str = "unknown"

        ids_clean = {}
        for k, v in (getattr(result, "ids_data", None) or {}).items():
            if k != "_extractor" and isinstance(v, (str, int, float, bool)):
                ids_clean[k] = v

        entry = {
            "site": result.site_name,
            "url": result.site_url_user or "",
            "url_main": url_main,
            "status": status_str,
            "tags": tags,
            "ids": ids_clean,
            "error": str(result.error) if getattr(result, "error", None) else "",
        }

        with self.state["lock"]:
            self.state["completed"] += 1
            if not is_similar or result.site_name not in self.state["results"]:
                self.state["results"][result.site_name] = entry

    def start(self, message=None, id_type="username"):
        pass

    def finish(self, message=None):
        pass

    def warning(self, *a, **k):
        pass

    def info(self, *a, **k):
        pass

    def success(self, *a, **k):
        pass

    def enrich(self, *a, **k):
        pass


def _maigret_worker(username, top_sites, timeout, tags, disable_extracting):
    """Run Maigret search inside a background thread with its own event loop."""
    logger = logging.getLogger("maigret_gui")
    logger.setLevel(logging.WARNING)

    loop = asyncio.SelectorEventLoop() if IS_WINDOWS else asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    async def _run():
        settings = maigret.settings.Settings()
        settings.load()
        cf_bypass_config = build_cloudflare_bypass_config(settings)

        db = MaigretDatabase().load_from_path(MAIGRET_DB_FILE)
        top_val = 999999999 if top_sites <= 0 else top_sites
        sites = db.ranked_sites_dict(
            top=top_val,
            tags=tags,
            excluded_tags=[],
            names=[],
            disabled=False,
            id_type="username",
        )

        notify = _MaigretStreamNotify(maigret_state)
        notify.set_total(len(sites))
        notify.set_sites(sites)

        await maigret.search(
            username=username,
            site_dict=sites,
            timeout=timeout,
            logger=logger,
            id_type="username",
            query_notify=notify,
            no_progressbar=True,
            is_parsing_enabled=(not disable_extracting),
            recursive_search_enabled=False,
            check_domains=False,
            cloudflare_bypass=cf_bypass_config,
        )

    try:
        task = loop.create_task(_run())
        with maigret_state["lock"]:
            maigret_state["loop"] = loop
            maigret_state["task"] = task
            if maigret_state["cancelled"]:
                task.cancel()
        loop.run_until_complete(task)
    except asyncio.CancelledError:
        pass
    except Exception as exc:
        with maigret_state["lock"]:
            maigret_state["error"] = str(exc)
    finally:
        try:
            pending = asyncio.all_tasks(loop)
            for p in pending:
                p.cancel()
            if pending:
                loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        except Exception:
            pass
        loop.close()
        with maigret_state["lock"]:
            maigret_state["running"] = False
            maigret_state["finished_at"] = time.time()
            maigret_state["loop"] = None
            maigret_state["task"] = None
            m_results = list(maigret_state["results"].values())
        claimed_items = [r for r in m_results if r.get("status") == "claimed"]
        if m_results:
            _record_osint_history(
                kind="maigret",
                target=username,
                summary=f"{len(claimed_items)} profil tapıldı ({len(m_results)} yoxlanıldı)",
                details={
                    "claimed": [
                        {
                            "site": r.get("site"),
                            "url": r.get("url"),
                            "tags": r.get("tags") or [],
                            "ids": r.get("ids") or {},
                        }
                        for r in claimed_items[:60]
                    ]
                },
            )


@app.route("/api/maigret/start", methods=["POST"])
def api_maigret_start():
    """Start a Maigret username OSINT scan."""
    data = request.get_json(force=True)
    username = (data.get("username") or "").strip()
    top_sites = int(data.get("top_sites") if data.get("top_sites") is not None else 500)
    timeout = int(data.get("timeout") or 10)
    timeout = max(3, min(timeout, 30))
    raw_tags = (data.get("tags") or "").strip()
    tags = [t.strip().lower() for t in raw_tags.split(",") if t.strip()]
    disable_extracting = bool(data.get("disable_extracting", False))

    if not username or any(ch.isspace() for ch in username):
        return jsonify({"error": "Bosluqsuz duzgun istifadeci adi (username) daxil edin"}), 400

    with maigret_state["lock"]:
        if maigret_state["running"]:
            return jsonify({"error": "Artiq bir Maigret axtarisi davam edir"}), 409
        maigret_state["running"] = True
        maigret_state["username"] = username
        maigret_state["total"] = 0
        maigret_state["completed"] = 0
        maigret_state["started_at"] = time.time()
        maigret_state["finished_at"] = 0.0
        maigret_state["results"] = {}
        maigret_state["error"] = ""
        maigret_state["cancelled"] = False

    t = threading.Thread(
        target=_maigret_worker,
        args=(username, top_sites, timeout, tags, disable_extracting),
        daemon=True,
    )
    t.start()
    return jsonify({"started": True, "username": username})


@app.route("/api/maigret/stop", methods=["POST"])
def api_maigret_stop():
    """Cancel an active Maigret scan."""
    with maigret_state["lock"]:
        if not maigret_state["running"]:
            return jsonify({"stopped": False, "message": "Aktiv axtaris yoxdur"})
        maigret_state["cancelled"] = True
        loop = maigret_state["loop"]
        task = maigret_state["task"]

    if loop is not None and task is not None:
        try:
            loop.call_soon_threadsafe(task.cancel)
        except Exception:
            pass
    return jsonify({"stopped": True})


@app.route("/api/maigret/status")
def api_maigret_status():
    """Return live progress, summary counts, and sorted results for Maigret."""
    with maigret_state["lock"]:
        running = maigret_state["running"]
        username = maigret_state["username"]
        total = maigret_state["total"]
        completed = maigret_state["completed"]
        started_at = maigret_state["started_at"]
        finished_at = maigret_state["finished_at"]
        error = maigret_state["error"]
        cancelled = maigret_state["cancelled"]
        results = list(maigret_state["results"].values())

    end_ts = time.time() if running else (finished_at or started_at)
    elapsed = round(max(0.0, end_ts - started_at), 2) if started_at else 0.0

    claimed = sum(1 for r in results if r["status"] == "claimed")
    available = sum(1 for r in results if r["status"] == "available")
    unknown = sum(1 for r in results if r["status"] not in ("claimed", "available"))

    rank_map = {"claimed": 0, "available": 1, "illegal": 2, "unknown": 3}
    results.sort(key=lambda r: (rank_map.get(r["status"], 4), r["site"].lower()))

    return jsonify({
        "running": running,
        "username": username,
        "total": total,
        "completed": completed,
        "elapsed": elapsed,
        "cancelled": cancelled,
        "error": error,
        "summary": {
            "claimed": claimed,
            "available": available,
            "unknown": unknown,
        },
        "results": results,
    })


@app.route("/api/maigret/export")
def api_maigret_export():
    """Export latest Maigret scan results as CSV."""
    with maigret_state["lock"]:
        username = maigret_state["username"] or "scan"
        results = list(maigret_state["results"].values())

    if not results:
        return jsonify({"error": "Export ucun netice yoxdur"}), 404

    buf = io.StringIO()
    fieldnames = ["site", "status", "url", "tags", "ids", "error"]
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    for row in results:
        writer.writerow({
            "site": row.get("site"),
            "status": row.get("status"),
            "url": row.get("url"),
            "tags": ", ".join(row.get("tags") or []),
            "ids": json.dumps(row.get("ids") or {}, ensure_ascii=False),
            "error": row.get("error") or "",
        })

    safe_user = re.sub(r"[^A-Za-z0-9._-]", "_", username)
    return Response(
        buf.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=maigret_{safe_user}.csv"},
    )


# ---------------------------------------------------------------------------
# OSINT Tarixcesi & Deep Search yaddasi
# ---------------------------------------------------------------------------
OSINT_HISTORY_FILE = os.path.join(BASE_DIR, "data", "osint_history.json")
osint_history_lock = threading.Lock()


def _load_osint_history():
    """Load persisted OSINT research items from disk."""
    with osint_history_lock:
        if not os.path.isfile(OSINT_HISTORY_FILE):
            return []
        try:
            with open(OSINT_HISTORY_FILE, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, list) else []
        except Exception:
            return []


def _save_osint_history(items):
    """Persist OSINT research items to disk (capped to latest 100)."""
    with osint_history_lock:
        os.makedirs(os.path.dirname(OSINT_HISTORY_FILE), exist_ok=True)
        with open(OSINT_HISTORY_FILE, "w", encoding="utf-8") as fh:
            json.dump(items[:100], fh, ensure_ascii=False, indent=2)


def _record_osint_history(kind, target, summary, details=None):
    """Append an OSINT finding/query entry to history."""
    items = _load_osint_history()
    entry = {
        "id": uuid.uuid4().hex[:10],
        "kind": kind,
        "target": target,
        "summary": summary,
        "details": details or {},
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    items.insert(0, entry)
    _save_osint_history(items)
    return entry


@app.route("/api/osint/history", methods=["GET", "POST"])
def api_osint_history():
    """List or add OSINT research history entries."""
    if request.method == "GET":
        return jsonify({"items": _load_osint_history()})

    data = request.get_json(force=True)
    kind = (data.get("kind") or "note").strip()
    target = (data.get("target") or "").strip()
    summary = (data.get("summary") or "").strip()
    details = data.get("details") or {}
    if not target:
        return jsonify({"error": "target bos ola bilmez"}), 400
    entry = _record_osint_history(kind, target, summary or target, details)
    return jsonify({"item": entry})


@app.route("/api/osint/history/<item_id>", methods=["DELETE"])
def api_osint_history_delete(item_id):
    """Delete one OSINT history item."""
    items = [it for it in _load_osint_history() if it.get("id") != item_id]
    _save_osint_history(items)
    return jsonify({"deleted": True})


@app.route("/api/osint/history/clear", methods=["POST"])
def api_osint_history_clear():
    """Clear all saved OSINT history items."""
    _save_osint_history([])
    return jsonify({"cleared": True})


# ---------------------------------------------------------------------------
# Fayl & Hash Analizatoru (Hansı Alətə Uyğundur?)
# ---------------------------------------------------------------------------
HASH_PATTERNS = [
    (re.compile(r"\$pkzip2?\$", re.I), "PKZIP / ZIP Hash", "PKZIP", True, None, "Wordlist + Rules", "Artıq John formatında ZIP hash-dır — birbaşa John ilə aça bilərsən."),
    (re.compile(r"\$zip2\$", re.I), "WinZip AES Hash", "ZIP", True, None, "Wordlist + Rules", "Artıq WinZip AES hash-dır — birbaşa John ilə yoxla."),
    (re.compile(r"\$rar5\$", re.I), "RAR5 Hash", "RAR5", True, None, "Wordlist + Rules", "RAR5 şifrə hash-ı — birbaşa John ilə istifadə oluna bilər."),
    (re.compile(r"\$rar3\$", re.I), "RAR3 Hash", "rar", True, None, "Wordlist + Rules", "RAR3 şifrə hash-ı — birbaşa John ilə istifadə oluna bilər."),
    (re.compile(r"\$pdf\$", re.I), "PDF Hash", "PDF", True, None, "Wordlist + Rules", "PDF hash-ı hazırdır — birbaşa John ilə aça bilərsən."),
    (re.compile(r"\$office\$", re.I), "MS Office Hash", "Office", True, None, "Wordlist + Rules", "Office sənəd hash-ı hazırdır — birbaşa John ilə yoxla."),
    (re.compile(r"\$keepass\$", re.I), "KeePass Hash", "KeePass", True, None, "Wordlist + Rules", "KeePass hash-ı hazırdır — birbaşa John ilə aça bilərsən."),
    (re.compile(r"\$2[aby]\$\d+\$"), "bcrypt Hash", "bcrypt", True, None, "Wordlist + Rules", "Güclü bcrypt hash-dır; kiçik/hədəfli wordlist ilə yoxlamaq tövsiyə olunur."),
    (re.compile(r"\$6\$"), "Linux SHA-512 crypt", "sha512crypt", True, None, "Wordlist + Rules", "Linux shadow SHA-512 hash-ı."),
    (re.compile(r"\$5\$"), "Linux SHA-256 crypt", "sha256crypt", True, None, "Wordlist + Rules", "Linux shadow SHA-256 hash-ı."),
    (re.compile(r"\$(1|apr1)\$"), "MD5 crypt", "md5crypt", True, None, "Wordlist + Rules", "MD5-crypt hash-ı."),
    (re.compile(r"\$krb5tgs\$", re.I), "Kerberos 5 TGS-REP", "krb5tgs", True, None, "Wordlist + Rules", "Kerberos TGS ticket hash-ı."),
    (re.compile(r"\$krb5asrep\$", re.I), "Kerberos 5 AS-REP", "krb5asrep", True, None, "Wordlist + Rules", "Kerberos AS-REP hash-ı."),
    (re.compile(r"\$WPAPSK\$", re.I), "WPA/WPA2 Handshake", "wpapsk", True, None, "Wordlist + Rules", "Wi-Fi WPA-PSK handshake hash-ı."),
    (re.compile(r"^[0-9a-fA-F]{32}$", re.M), "32-simvollu Hex (MD5 və ya NTLM)", "raw-md5", True, None, "Wordlist + Rules", "Eyni uzunluqda olduğu üçün həm raw-md5, həm də Windows NT (NTLM) ola bilər."),
    (re.compile(r"^[0-9a-fA-F]{40}$", re.M), "40-simvollu Hex (SHA-1)", "raw-sha1", True, None, "Wordlist + Rules", "Xam SHA-1 hash-ı (`--format=raw-sha1`)."),
    (re.compile(r"^[0-9a-fA-F]{64}$", re.M), "64-simvollu Hex (SHA-256)", "raw-sha256", True, None, "Wordlist + Rules", "Xam SHA-256 hash-ı (`--format=raw-sha256`)."),
    (re.compile(r"^[0-9a-fA-F]{128}$", re.M), "128-simvollu Hex (SHA-512)", "raw-sha512", True, None, "Wordlist + Rules", "Xam SHA-512 hash-ı (`--format=raw-sha512`)."),
]


def _check_tool_runtime(tool_name):
    """Check if a 2john converter and its interpreter exist."""
    if not tool_name:
        return False, True, ""
    tool_path = os.path.join(JOHN_RUN_DIR, tool_name)
    exists = os.path.isfile(tool_path)
    if tool_name.endswith(".pl"):
        perl_ok = shutil.which("perl") is not None
        note = "" if perl_ok else "Bu alət Perl tələb edir (sistemdə 'perl' tapılmadı — Strawberry Perl qurula bilər)."
        return exists, perl_ok, note
    if tool_name.endswith(".py"):
        py_ok = True
        return exists, py_ok, ""
    return exists, True, ""


def _inspect_text_hashes(text):
    """Identify hash patterns or Base64 in text content."""
    stripped = text.strip()
    for pattern, label, jfmt, ready, tool, mode, summary in HASH_PATTERNS:
        if pattern.search(stripped):
            return {
                "detected_type": label,
                "john_format": jfmt,
                "is_hash_ready": ready,
                "recommended_tool": tool,
                "recommended_mode": mode,
                "summary": summary,
            }

    # Check Base64
    if len(stripped) >= 8 and len(stripped) % 4 == 0 and re.fullmatch(r"[A-Za-z0-9+/=]+", stripped):
        try:
            decoded = base64.b64decode(stripped, validate=True).decode("utf-8", errors="strict")
            if decoded and all(ch.isprintable() or ch in "\r\n\t" for ch in decoded):
                return {
                    "detected_type": "Base64 kodlanmış mətn",
                    "john_format": "",
                    "is_hash_ready": False,
                    "recommended_tool": None,
                    "recommended_mode": "—",
                    "summary": f"Bu hash deyil, Base64 kodlamasıdır. Açılmış mətn: {decoded[:200]}",
                }
        except Exception:
            pass
    return None


@app.route("/api/analyze", methods=["POST"])
def api_analyze():
    """Analyze an uploaded file or pasted hash/text and recommend the exact John tool/format."""
    filename = None
    raw_bytes = b""
    pasted_text = ""

    if request.files and "file" in request.files:
        f = request.files["file"]
        if not f.filename:
            return jsonify({"error": "Boş fayl adı"}), 400
        filename = re.sub(r"[^A-Za-z0-9._-]", "_", f.filename)
        save_path = os.path.join(UPLOAD_DIR, filename)
        f.save(save_path)
        with open(save_path, "rb") as fh:
            raw_bytes = fh.read()
    else:
        data = request.get_json(force=True)
        pasted_text = (data.get("text") or "").strip()
        req_file = (data.get("filename") or "").strip()
        if req_file:
            safe = os.path.basename(req_file)
            fpath = os.path.join(UPLOAD_DIR, safe)
            if not os.path.isfile(fpath):
                return jsonify({"error": "Fayl tapılmadı"}), 404
            filename = safe
            with open(fpath, "rb") as fh:
                raw_bytes = fh.read()
        elif pasted_text:
            filename = f"pasted_{int(time.time())}.hash"
            save_path = os.path.join(UPLOAD_DIR, filename)
            with open(save_path, "w", encoding="utf-8") as fh:
                fh.write(pasted_text + "\n")
            raw_bytes = pasted_text.encode("utf-8", errors="replace")
        else:
            return jsonify({"error": "Fayl yükləyin və ya hash mətni daxil edin"}), 400

    ext = os.path.splitext(filename)[1].lower()
    sha256_short = hashlib.sha256(raw_bytes).hexdigest()[:16]
    size_bytes = len(raw_bytes)
    head = raw_bytes[:16]

    detected_type = "Naməlum fayl növü"
    recommended_tool = CONVERTERS.get(ext)
    john_format = ""
    is_hash_ready = False
    recommended_mode = "Wordlist + Rules"
    summary = ""
    next_steps = []
    preview = ""

    # 1) Magic byte analysis for binary containers
    if head.startswith(b"PK\x03\x04"):
        is_ooxml = ext in (".docx", ".xlsx", ".pptx")
        if not is_ooxml:
            try:
                with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
                    if "[Content_Types].xml" in zf.namelist():
                        is_ooxml = True
            except Exception:
                pass
        if is_ooxml:
            detected_type = "Microsoft Office OpenXML sənədi (.docx/.xlsx/.pptx)"
            recommended_tool = "office2john.py"
            john_format = "Office"
            summary = "Şifrələnmiş Office sənədidir. Əvvəlcə office2john.py ilə hash çıxarılmalıdır."
        else:
            detected_type = "ZIP arxivi (.zip)"
            recommended_tool = "zip2john.exe"
            john_format = "PKZIP"
            summary = "ZIP arxividir. zip2john.exe ilə hash çıxarıb John the Ripper-də aça bilərsən."
    elif head.startswith(b"Rar!\x1a\x07"):
        detected_type = "RAR arxivi (.rar)"
        recommended_tool = "rar2john.exe"
        john_format = "RAR5" if head.startswith(b"Rar!\x1a\x07\x01\x00") else "rar"
        summary = "RAR arxividir. rar2john.exe ilə hash çıxarıb John the Ripper-ə göndər."
    elif head.startswith(b"7z\xbc\xaf\x27\x1c"):
        detected_type = "7-Zip arxivi (.7z)"
        recommended_tool = "7z2john.pl"
        john_format = "7z"
        summary = "7-Zip arxividir. Hash çıxarmaq üçün 7z2john.pl istifadə olunur."
    elif head.startswith(b"%PDF-"):
        detected_type = "PDF sənədi (.pdf)"
        recommended_tool = "pdf2john.pl"
        john_format = "PDF"
        summary = "PDF sənədidir. pdf2john.pl ilə hash çıxarılıb John ilə yoxlanıla bilər."
    elif head.startswith(b"\x03\xd9\xa2\x9a"):
        detected_type = "KeePass parol bazası (.kdbx)"
        recommended_tool = "keepass2john.exe"
        john_format = "KeePass"
        summary = "KeePass KDBX faylıdır. keepass2john.exe ilə hash çıxarmaq mümkündür."
    elif head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        detected_type = "Köhnə MS Office / OLE2 faylı (.doc/.xls/.ppt)"
        recommended_tool = "office2john.py"
        john_format = "Office"
        summary = "OLE2 formatında Office sənədidir. office2john.py ilə hash çıxarıla bilər."
    elif head[:4] in (b"\xd4\xc3\xb2\xa1", b"\xa1\xb2\xc3\xd4", b"\x0a\x0d\x0d\x0a"):
        detected_type = "PCAP / PCAPNG şəbəkə paketi (Wi-Fi Handshake)"
        recommended_tool = "wpapcap2john.exe"
        john_format = "wpapsk"
        summary = "Şəbəkə/Wi-Fi paket faylıdır. wpapcap2john.exe ilə WPA handshake hash-ı çıxarmaq olar."
    else:
        # Try text / hash inspection
        try:
            text_sample = raw_bytes[:65536].decode("utf-8", errors="strict")
            preview = text_sample[:800]
            h_info = _inspect_text_hashes(text_sample)
            if h_info:
                detected_type = h_info["detected_type"]
                john_format = h_info["john_format"]
                is_hash_ready = h_info["is_hash_ready"]
                recommended_tool = h_info["recommended_tool"]
                recommended_mode = h_info["recommended_mode"]
                summary = h_info["summary"]
            elif recommended_tool:
                detected_type = f"Fayl ({ext or 'uzantısız'})"
                summary = f"Uzantıya görə uyğun alət: {recommended_tool}"
            else:
                detected_type = "Mətn faylı (Hash formatı tanınmadı)"
                summary = "Fayl mətn formatındadır, lakin standart hash imzası tapılmadı. Əl ilə John formatı seçə və ya 2john aləti təyin edə bilərsən."
        except UnicodeDecodeError:
            if recommended_tool:
                detected_type = f"Binar fayl ({ext})"
                summary = f"Uzantıya əsasən tövsiyə olunan alət: {recommended_tool}"
            else:
                detected_type = "Naməlum binar fayl"
                summary = "Bu fayl növü avtomatik tanınmadı. John tabındakı 107 alət siyahısından uyğun olanı yoxlaya bilərsən."

    tool_exists, runtime_ok, runtime_note = _check_tool_runtime(recommended_tool)

    if is_hash_ready:
        next_steps.append("1. 'John the Ripper-ə Göndər' düyməsinə bas — hash faylı avtomatik seçiləcək.")
        if john_format:
            next_steps.append(f"2. Format sahəsində '{john_format}' (və ya avtomatik) istifadə et.")
        next_steps.append(f"3. Hücum rejimi olaraq '{recommended_mode}' seçib password.lst və ya hədəfli wordlist ilə başlat.")
    elif recommended_tool:
        next_steps.append(f"1. 'John the Ripper-ə Göndər' düyməsinə bas və '⚙ Hash-a çevir' ilə {recommended_tool} işlət.")
        if runtime_note:
            next_steps.append(f"Diqqət: {runtime_note}")
        next_steps.append("2. Çıxan .hash.txt faylı üzərində Wordlist + Rules (və ya Mask) ilə hücumu başlat.")
    else:
        next_steps.append("Mətnin növünü və ya mənbəyini yoxlayıb uyğun formatı əl ilə seç.")

    return jsonify({
        "filename": filename,
        "size_bytes": size_bytes,
        "sha256_short": sha256_short,
        "detected_type": detected_type,
        "is_hash_ready": is_hash_ready,
        "recommended_tool": recommended_tool,
        "tool_exists": tool_exists,
        "runtime_ok": runtime_ok,
        "runtime_note": runtime_note,
        "john_format": john_format,
        "recommended_mode": recommended_mode,
        "summary": summary,
        "next_steps": next_steps,
        "preview": preview,
    })


if __name__ == "__main__":
    print("=" * 60)
    print(" John the Ripper - Local Web GUI")
    print(f" JOHN_RUN_DIR: {JOHN_RUN_DIR}")
    print(f" JOHN_EXE:     {JOHN_EXE}  (var: {os.path.isfile(JOHN_EXE)})")
    print(" Brauzer: http://127.0.0.1:5000")
    print("=" * 60)
    app.run(host="127.0.0.1", port=5000, debug=False, threaded=True)
