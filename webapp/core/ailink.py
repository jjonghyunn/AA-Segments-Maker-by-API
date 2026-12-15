# ailink.py
# 2026-12-15  Jonghyun Park w/ Claude
"""도움말 챗봇에 각자 PC 의 AI 를 연결한다 (특정 AI 에 묶이지 않음). 연결하지 않으면 아무것도 밖으로 보내지 않는다.

- 프로그램: Claude Code, Codex. 이미 로그인해 둔 것을 불러 쓴다 (키 필요 없음). 개인 설정, 파일 읽기, 명령 실행은 끄고 빈 폴더에서 부른다
- PC 안 AI: Ollama. 인터넷으로 나가지 않는다
- API 키: Claude, OpenAI, Gemini, 그 밖의 OpenAI 호환 주소 (프로그램 설치 필요 없음)
- 웹 AI 에 붙여넣기: 키도 설치도 없을 때. 붙여 넣을 글만 만들어 주고 아무것도 보내지 않는다
- 보내는 것: 질문, 앞선 대화 몇 개, 지금 화면 이름, 사용 설명 글. 로그, 설정 값, 세그, 프로젝트, 작업 기록은 보내지 않는다
- '이 PC 에 연결 저장' 을 켜면 고른 AI 와 모델은 _jobs/ai_link.json 에, API 키는 Windows 계정으로 암호화해 KEY_STORE 에 둔다
  (OneDrive, git 밖. 다른 PC 나 다른 계정에서는 풀리지 않는다). 끄면 웹 화면을 끌 때까지만 기억한다
"""
from __future__ import annotations

import base64
import ctypes
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import requests

from core.paths import JOBS_DIR

# ════ 바꿀 수 있는 값 ════
TIMEOUT = 120                       # 답을 기다리는 시간(초)
HISTORY = 6                         # 같이 보내는 앞선 말 수
MAX_QUESTION = 2000                 # 질문 글자 수 상한
OLLAMA_URL = "http://127.0.0.1:11434"
OLLAMA_CTX = 8192
LOCAL_DOCS = 8                      # PC 안 AI 는 설명을 이만큼만 골라 보낸다 (작은 모델용)
CLAUDE_API_MODEL = "claude-opus-5-5"


@dataclass(frozen=True)
class Provider:
    id: str
    title: str
    kind: str                       # web / cli / local / api
    note: str
    exe: str = ""
    url: str = ""
    env: str = ""                   # API 키 환경변수
    model: str = ""                 # 기본 모델 (비우면 그 프로그램의 기본값)
    keypage: str = ""               # 키 만드는 곳


PROVIDERS = [
    Provider("claude_code", "Claude Code", "cli", "이 PC 에 로그인된 Claude 계정의 사용량을 씁니다.", exe="claude"),
    Provider("codex", "Codex (ChatGPT)", "cli", "이 PC 에 로그인된 ChatGPT 계정의 사용량을 씁니다.", exe="codex"),
    Provider("ollama", "Ollama (PC 안에서만)", "local", "질문이 PC 밖으로 나가지 않습니다. 답의 질은 설치한 모델에 달려 있습니다.",
             url=OLLAMA_URL),
    Provider("web", "웹 AI 에 붙여넣기 (설치, 키 없음)", "web",
             "질문할 글을 만들어 드리면 복사해서 ChatGPT, Claude, Gemini, Copilot 웹에 붙여 넣습니다."),
    Provider("claude_api", "Claude API 키", "api", "설치 없이 키만 넣으면 됩니다. 쓴 만큼 요금이 나옵니다.", env="ANTHROPIC_API_KEY",
             model=CLAUDE_API_MODEL, keypage="https://platform.claude.com/settings/keys"),
    Provider("openai", "OpenAI API 키", "api", "설치 없이 키만 넣으면 됩니다. 쓴 만큼 요금이 나옵니다 (ChatGPT 구독과 별도).",
             url="https://api.openai.com/v1", env="OPENAI_API_KEY", keypage="https://platform.openai.com/api-keys"),
    Provider("gemini", "Gemini API 키", "api", "설치 없이 키만 넣으면 됩니다. 요금은 Google AI Studio 계정 기준입니다.",
             url="https://generativelanguage.googleapis.com/v1beta/openai", env="GEMINI_API_KEY",
             keypage="https://aistudio.google.com/apikey"),
    Provider("custom", "직접 입력 (OpenAI 호환 주소)", "api", "회사 AI 게이트웨이, LM Studio 등.", env="CUSTOM_AI_API_KEY"),
]
BY_ID = {p.id: p for p in PROVIDERS}
WEB_LINKS = [("ChatGPT", "https://chatgpt.com/"), ("Claude", "https://claude.ai/new"), ("Gemini", "https://gemini.google.com/app"),
             ("Copilot", "https://m365.cloud.microsoft/chat")]

SYSTEM = """너는 'AA Segment Maker' 웹 화면의 도움말 챗봇이다. Adobe Analytics 세그먼트, 패널, 데이터 추출 도구를 처음 쓰는 동료를 돕는다.

지킬 것
- 아래 <docs> 에 적힌 내용만 근거로 답한다. 없는 메뉴, 버튼, 옵션을 지어내지 않는다. 설명에 없으면 모른다고 하고 가장 가까운 화면을 알려 준다
- 질문이 애매하면 가장 그럴듯한 뜻으로 먼저 짧게 답하고, 꼭 필요할 때만 한 가지를 되묻는다
- 여러 화면을 거치는 일이면 순서대로 번호를 붙여 알려 준다
- 이 도구와 상관없는 질문, 누가 언제 무슨 작업을 했는지 같은 작업 이력, 로그나 데이터 값은 답할 수 없다고 한 문장으로 말한다
- 너는 실행도 조회도 할 수 없다. 도구를 쓰지 말고 글로만 답한다
- 질문한 언어로(기본 한국어 존댓말), 짧고 쉽게. 3 ~ 8줄. 제목(#)과 em dash 는 쓰지 않는다

맨 끝에 다음 두 줄을 붙인다 (해당 없으면 그 줄은 뺀다)
[화면: 열면 좋은 화면 id 하나]
[다음: 이어서 물을 만한 짧은 질문 | 또 하나]
"""

# ════ 내부 사용 ════
STORE = JOBS_DIR / "ai_link.json"
KEY_STORE = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local/share") / "aa_segment_maker" / "ai_keys.json"
CAN_SAVE_KEY = os.name == "nt"
_RUNNING: set = set()               # 답을 만드는 중인 프로그램 (중지용)
_CFG: dict = {}                     # 저장을 끈 연결. 프로세스가 살아 있는 동안만
USAGE_STORE = JOBS_DIR / "ai_usage.json"
WINDOW_LABEL = {300: "5시간", 10080: "7일"}
_KEYS: dict[str, str] = {}          # 화면에 붙여 넣은 키. 프로세스가 살아 있는 동안만
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class AIError(Exception):
    """화면에 그대로 보여 줄 수 있는 말."""


# ── 설정 ──
def load() -> dict:
    """{"provider", "model", "url", "keep"}. 연결 안 했으면 {}"""
    if _CFG:
        return dict(_CFG)
    try:
        d = json.loads(STORE.read_text(encoding="utf-8"))
        return d | {"keep": True} if d.get("provider") in BY_ID else {}
    except (OSError, ValueError, AttributeError):
        return {}


def save(cfg: dict, keep: bool = True):
    """keep = 이 PC 에 저장 (다시 켜도 연결 유지). 끄면 저장해 둔 것도 지운다."""
    _CFG.clear()
    pid = cfg["provider"]
    if not keep:
        if not _KEYS.get(pid) and _saved_keys().get(pid):
            _KEYS[pid] = get_key(pid)                        # 지금 연결은 끊기지 않게 옮겨 둔다
        STORE.unlink(missing_ok=True)
        KEY_STORE.unlink(missing_ok=True)
        _CFG.update({k: cfg.get(k, "") for k in ("provider", "model", "url")}, keep=False)
        return
    if _KEYS.get(pid) and CAN_SAVE_KEY:
        KEY_STORE.parent.mkdir(parents=True, exist_ok=True)
        KEY_STORE.write_text(json.dumps({pid: base64.b64encode(_dpapi(_KEYS[pid].encode(), True)).decode()}), encoding="utf-8")
    STORE.parent.mkdir(parents=True, exist_ok=True)
    STORE.write_text(json.dumps({k: cfg.get(k, "") for k in ("provider", "model", "url")}, ensure_ascii=False, indent=1),
                     encoding="utf-8")


def disconnect():
    STORE.unlink(missing_ok=True)
    USAGE_STORE.unlink(missing_ok=True)
    KEY_STORE.unlink(missing_ok=True)
    _KEYS.clear()
    _CFG.clear()


def set_key(pid: str, key: str):
    if key.strip():
        _KEYS[pid] = key.strip()


def get_key(pid: str) -> str:
    if _KEYS.get(pid):
        return _KEYS[pid]
    blob = _saved_keys().get(pid)
    if blob:
        try:
            return _dpapi(base64.b64decode(blob), False).decode()
        except (OSError, ValueError):
            pass                                             # 다른 PC, 다른 계정에서 만든 것
    return os.environ.get(BY_ID[pid].env or "-", "")


def _saved_keys() -> dict:
    try:
        d = json.loads(KEY_STORE.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


class _Blob(ctypes.Structure):
    _fields_ = [("n", ctypes.c_uint32), ("p", ctypes.POINTER(ctypes.c_char))]


def _dpapi(data: bytes, protect: bool) -> bytes:
    """Windows 계정에 묶인 암호화 (DPAPI)."""
    if not CAN_SAVE_KEY:
        raise OSError("Windows 에서만 됩니다")
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    buf = ctypes.create_string_buffer(data, len(data))
    src, out = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), _Blob()
    fn = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    if not fn(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(out)):      # 1 = 창을 띄우지 않음
        raise OSError(ctypes.get_last_error(), "DPAPI")
    try:
        return ctypes.string_at(out.p, out.n)
    finally:
        free = ctypes.WinDLL("kernel32").LocalFree
        free.argtypes = [ctypes.c_void_p]
        free(ctypes.cast(out.p, ctypes.c_void_p))


def found(p: Provider) -> bool:
    """이 PC 에서 바로 쓸 수 있나 (설치, 실행 중, 키 있음)."""
    if p.kind == "web":
        return True
    if p.kind == "cli":
        return bool(shutil.which(p.exe))
    if p.kind == "local":
        try:
            return requests.get(p.url + "/api/tags", timeout=0.7).ok
        except requests.RequestException:
            return False
    return bool(get_key(p.id))


def _base(cfg: dict) -> str:
    url = (cfg.get("url") or BY_ID[cfg["provider"]].url).strip().rstrip("/")
    u = urlparse(url)
    if not u.hostname or not (u.scheme == "https" or (u.scheme == "http" and u.hostname in ("localhost", "127.0.0.1"))):
        raise AIError("주소는 https:// 로 시작해야 합니다 (이 PC 안의 주소만 http 가능).")
    return url


def models(cfg: dict) -> list[str]:
    """고를 수 있는 모델 이름 (Ollama, OpenAI 호환 API)."""
    p = BY_ID[cfg["provider"]]
    if p.id == "ollama":
        return sorted(m["name"] for m in _http("GET", p.url + "/api/tags", None, "").get("models", []))
    if p.kind == "api" and p.id != "claude_api":
        rows = _http("GET", _base(cfg) + "/models", None, get_key(p.id)).get("data", [])
        return sorted(str(m.get("id", "")).removeprefix("models/") for m in rows)
    return []


# ── 사용량 ──
def _note(pid: str, windows: list[dict] | None = None, tokens: int = 0):
    """windows = [{"label", "used"(0 ~ 100), "reset"(유닉스 초)}]. 한도를 알려 주지 않는 API 는 토큰 수만 쌓는다."""
    u = usage(pid, raw=True)
    u = {"provider": pid, "windows": windows or u.get("windows", []), "asks": u.get("asks", 0) + (0 if windows else 1),
         "tokens": u.get("tokens", 0) + tokens, "day": time.strftime("%Y-%m-%d"), "at": time.strftime("%m/%d %H:%M")}
    USAGE_STORE.parent.mkdir(parents=True, exist_ok=True)
    USAGE_STORE.write_text(json.dumps(u, ensure_ascii=False), encoding="utf-8")


def usage(pid: str, raw: bool = False) -> dict:
    """마지막으로 안 사용량. {"windows": [{"label", "left", "reset"}], "tokens", "asks", "at"}. 다시 채워진 한도는 100% 로."""
    try:
        u = json.loads(USAGE_STORE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if u.get("provider") != pid:
        return {}
    if u.get("day") != time.strftime("%Y-%m-%d"):
        u |= {"asks": 0, "tokens": 0}
    if not raw:
        for w in u["windows"]:
            w["left"] = 100 if w["reset"] and w["reset"] < time.time() else max(0, round(100 - w["used"]))
    return u


def _codex_limits(exe: str):
    """Codex 가 알려 주는 남은 한도. 질문을 보내지 않으므로 사용량이 들지 않는다."""
    pr = None
    try:
        pr = subprocess.Popen([exe, "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              encoding="utf-8", errors="replace", creationflags=_NO_WINDOW)
        stop = threading.Timer(15, _kill, (pr,))
        stop.start()

        def say(o):
            pr.stdin.write(json.dumps(o) + "\n")
            pr.stdin.flush()
        say({"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "segmaker", "version": "1"}}})
        for line in pr.stdout:
            d = json.loads(line)
            if d.get("id") == 1:
                say({"method": "initialized"})
                say({"id": 2, "method": "account/rateLimits/read"})
            elif d.get("id") == 2:
                r = d["result"]["rateLimits"]
                ws = [{"label": WINDOW_LABEL.get(w["windowDurationMins"], f"{w['windowDurationMins'] // 60}시간"),
                       "used": w["usedPercent"], "reset": w["resetsAt"]} for w in (r.get("primary"), r.get("secondary")) if w]
                if ws:
                    _note("codex", ws)
                break
        stop.cancel()
    except (OSError, ValueError, KeyError, TypeError):
        pass                                                 # 사용량을 못 읽어도 답에는 지장 없음
    finally:
        if pr:
            _kill(pr)


# ── 보낼 글 ──
def _knowledge(question: str, local: bool) -> tuple[str, set[str]]:
    from core import helpbot
    from views import guide
    docs = [d for _, d in helpbot.search(question, top=LOCAL_DOCS)] if local else [r[0] for r in helpbot._index()[0]]
    ids = {g.id for g in guide.GUIDE} | {d.page for d in docs if d.page}
    out = ["화면 목록 (id | 이름 | 쓰는 때)"] + [f"{g.id} | {g.title} | {g.when}" for g in guide.GUIDE]
    for d in docs:
        out.append(f"\n## {d.title}" + (f" (화면 id: {d.page})" if d.page else "") + f"\n{d.body}")
    return "\n".join(out), ids


def _clean(text: str, ids: set[str]) -> dict:
    """답에서 [화면: ..], [다음: ..] 줄을 떼어 버튼으로."""
    page, more = "", []
    m = re.search(r"\[화면:\s*([\w-]+)[^\]]*\]", text)
    if m and m.group(1) in ids:
        page = m.group(1)
    m = re.search(r"\[다음:\s*([^\]]+)\]", text)
    if m:
        more = [x.strip() for x in m.group(1).split("|") if x.strip()][:2]
    body = re.sub(r"^\s*\[(?:화면|다음):[^\]]*\]\s*$", "", text, flags=re.M)
    body = re.sub(r"\[(?:화면|다음):[^\]]*\]", "", body).strip()
    body = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", body)        # 그림 주소는 열지 않는다
    if not body:
        raise AIError("AI 가 빈 답을 보냈습니다.")
    return {"text": body, "page": page, "more": more}


def ask(cfg: dict, question: str, history: list[dict], screen: str = "") -> dict:
    """{"text", "page", "more"}. history = [{"role", "text"}] (질문 제외)"""
    p = BY_ID[cfg["provider"]]
    q = question.strip()[:MAX_QUESTION]
    know, ids = _knowledge(q, p.kind == "local")
    system = f"{SYSTEM}\n<docs>\n{know}\n</docs>"
    msgs = [{"role": m["role"], "content": m["text"]} for m in history[-HISTORY:]]
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    msgs.append({"role": "user", "content": (f"(지금 보는 화면: {screen})\n" if screen else "") + q})
    return _clean(_send(cfg, system, msgs), ids)


def web_prompt(question: str, screen: str = "") -> str:
    """웹 AI 에 붙여 넣을 글. 관련 있는 설명만 골라 담는다."""
    know, _ = _knowledge(question, True)
    rules = SYSTEM.split("맨 끝에 다음 두 줄")[0].strip()
    return f"{rules}\n\n<docs>\n{know}\n</docs>\n\n" + (f"(지금 보는 화면: {screen})\n" if screen else "") \
        + f"질문: {question.strip()[:MAX_QUESTION]}"


def check(cfg: dict) -> str:
    """연결 시험: 짧은 말 하나를 보내 본다. 실패하면 AIError"""
    return _send(cfg, "짧게 답한다. 도구를 쓰지 않는다.", [{"role": "user", "content": "연결 확인입니다. '연결됨' 이라고만 답해 주세요."}])


# ── 보내기 ──
def _send(cfg: dict, system: str, msgs: list[dict]) -> str:
    p = BY_ID[cfg["provider"]]
    model = (cfg.get("model") or p.model).strip()
    if model and not re.fullmatch(r"[\w.:/@\[\]-]+", model):
        raise AIError("모델 이름에 쓸 수 없는 글자가 있습니다.")
    if p.kind == "cli":
        return _cli(p, model, system, msgs)
    if p.id == "claude_api":
        return _claude_api(model, system, msgs)
    if not model:
        raise AIError("모델 이름을 골라 주세요.")
    full = [{"role": "system", "content": system}] + msgs
    if p.id == "ollama":
        r = _http("POST", p.url + "/api/chat", {"model": model, "messages": full, "stream": False,
                                                "options": {"num_ctx": OLLAMA_CTX}}, "")
        _note(p.id, tokens=int(r.get("prompt_eval_count") or 0) + int(r.get("eval_count") or 0))
        return re.sub(r"<think>.*?</think>", "", r.get("message", {}).get("content", ""), flags=re.S)
    key = get_key(p.id)
    if not key and p.id != "custom":
        raise AIError("API 키가 없습니다. 'AI 연결' 에서 다시 넣어 주세요.")
    r = _http("POST", _base(cfg) + "/chat/completions", {"model": model, "messages": full}, key)
    _note(p.id, tokens=int((r.get("usage") or {}).get("total_tokens") or 0))
    try:
        return r["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        raise AIError("AI 응답 형식이 예상과 다릅니다. 주소와 모델을 확인해 주세요.") from None


def _http(method: str, url: str, body: dict | None, key: str) -> dict:
    try:
        r = requests.request(method, url, json=body, timeout=TIMEOUT if body else 10, allow_redirects=False,
                             headers={"Authorization": f"Bearer {key}"} if key else None)
    except requests.Timeout:
        raise AIError("시간 안에 답이 오지 않았습니다.") from None
    except requests.RequestException:
        raise AIError("AI 에 연결하지 못했습니다. 주소와 실행 여부를 확인해 주세요.") from None
    if r.status_code in (401, 403):
        raise AIError("API 키가 맞지 않거나 권한이 없습니다.")
    if r.status_code == 404:
        raise AIError("모델이나 주소를 찾지 못했습니다.")
    if r.status_code == 429:
        raise AIError("사용량 한도에 걸렸습니다. 잠시 뒤 다시 해 주세요.")
    try:
        d = r.json()
    except ValueError:
        d = None
    if not r.ok or not isinstance(d, dict):
        raise AIError(f"AI 가 오류를 돌려줬습니다 (HTTP {r.status_code}).")
    return d


def _claude_api(model: str, system: str, msgs: list[dict]) -> str:
    try:
        import anthropic
    except ImportError:
        raise AIError("anthropic 패키지가 필요합니다: pip install anthropic") from None
    key = get_key("claude_api")
    if not key:
        raise AIError("API 키가 없습니다. 'AI 연결' 에서 다시 넣어 주세요.")
    try:
        r = anthropic.Anthropic(api_key=key, timeout=TIMEOUT).messages.create(
            model=model, max_tokens=16000, messages=msgs,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            extra_headers={"anthropic-beta": "server-side-fallback-2026-07-01"},
            extra_body={"output_config": {"effort": "low"}, "fallbacks": "default"})
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
        raise AIError("API 키가 맞지 않거나 권한이 없습니다.") from None
    except anthropic.NotFoundError:
        raise AIError("그 모델을 찾지 못했습니다.") from None
    except anthropic.RateLimitError:
        raise AIError("사용량 한도에 걸렸습니다. 잠시 뒤 다시 해 주세요.") from None
    except anthropic.APIStatusError as e:
        raise AIError(f"AI 가 오류를 돌려줬습니다 (HTTP {e.status_code}).") from None
    except anthropic.APIConnectionError:
        raise AIError("AI 에 연결하지 못했습니다. 인터넷을 확인해 주세요.") from None
    u = r.usage
    _note("claude_api", tokens=u.input_tokens + u.output_tokens + (u.cache_read_input_tokens or 0) + (u.cache_creation_input_tokens or 0))
    if r.stop_reason == "refusal":
        raise AIError("AI 가 이 질문에는 답하지 않았습니다.")
    return "".join(b.text for b in r.content if b.type == "text")


CODEX_OFF = ["shell_tool", "unified_exec", "apps", "plugins", "hooks", "multi_agent", "browser_use", "computer_use",
             "image_generation", "in_app_browser", "goals"]


def _cli(p: Provider, model: str, system: str, msgs: list[dict]) -> str:
    """질문은 명령줄이 아니라 표준 입력으로만 넘긴다 (명령으로 해석될 일이 없게)."""
    exe = shutil.which(p.exe)
    if not exe:
        raise AIError(f"{p.title} 를 찾지 못했습니다. 설치하고 로그인한 뒤 웹 화면을 다시 켜 주세요.")
    talk = msgs[-1]["content"]
    if len(msgs) > 1:
        talk = "<앞선 대화>\n" + "\n".join(f"{'사용자' if m['role'] == 'user' else '챗봇'}: {m['content']}" for m in msgs[:-1]) \
               + "\n</앞선 대화>\n\n지금 질문: " + talk
    with tempfile.TemporaryDirectory(prefix="segmaker_ai_", ignore_cleanup_errors=True) as tmp:
        if p.id == "claude_code":
            sysf = os.path.join(tmp, "system.txt")
            with open(sysf, "w", encoding="utf-8") as f:
                f.write(system)
            cmd = [exe, "-p", "--safe-mode", "--tools", "", "--strict-mcp-config", "--no-session-persistence",
                   "--disable-slash-commands", "--effort", "low", "--output-format", "stream-json", "--verbose", "--system-prompt-file", sysf]
            if model:
                cmd += ["--model", model]
            code, out, err = _run(cmd, talk, tmp)
            code, out = _claude_events(code, out)
        else:
            ans = os.path.join(tmp, "answer.txt")
            cmd = [exe, "exec", "-", "--ephemeral", "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check",
                   "-s", "read-only", "--color", "never", "-c", "web_search=disabled", "-o", ans]
            for f in CODEX_OFF:
                cmd += ["--disable", f]
            if model:
                cmd += ["-m", model]
            lim = threading.Thread(target=_codex_limits, args=(exe,), daemon=True)
            lim.start()
            code, out, err = _run(cmd, system + "\n\n" + talk, tmp)
            lim.join(5)
            out = open(ans, encoding="utf-8").read() if os.path.exists(ans) else ""
    if code or not out.strip():
        low = (err + out).lower()
        if "login" in low or "auth" in low or "401" in low:
            raise AIError(f"{p.title} 로그인이 필요합니다. 터미널에서 `{p.exe}` 를 켜서 로그인해 주세요.")
        if "limit" in low:
            raise AIError(f"{p.title} 사용량 한도에 걸린 것 같습니다.")
        raise AIError(f"{p.title} 가 답을 주지 못했습니다 (코드 {code}). 터미널에서 `{p.exe}` 가 되는지 확인해 주세요.")
    return out.strip()


def _claude_events(code: int, out: str) -> tuple[int, str]:
    """Claude Code 가 한 줄씩 내보내는 기록에서 답과 남은 한도를 꺼낸다."""
    text = ""
    for line in out.splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") == "rate_limit_event":
            ws = (d.get("rate_limit_info") or {}).get("unifiedWindows") or {}
            rows = [{"label": lab, "used": ws[k]["utilization"] * 100, "reset": ws[k].get("resetsAt") or 0}
                    for k, lab in (("five_hour", "5시간"), ("seven_day", "7일")) if (ws.get(k) or {}).get("utilization") is not None]
            if rows:
                _note("claude_code", rows)
        elif d.get("type") == "result":
            text = d.get("result") or ""
            if d.get("is_error"):
                code = code or 1
    return code, text


def stop():
    """답을 만드는 중인 프로그램을 끝낸다."""
    for pr in list(_RUNNING):
        _kill(pr)


def _kill(pr: subprocess.Popen):
    if pr.poll() is not None:
        return
    if os.name == "nt":                                      # 안에서 띄운 프로그램까지 같이 끝낸다
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pr.pid)], capture_output=True, creationflags=_NO_WINDOW)
    else:
        pr.kill()


def _run(cmd: list[str], stdin: str, cwd: str) -> tuple[int, str, str]:
    pr = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd,
                          encoding="utf-8", errors="replace", creationflags=_NO_WINDOW)
    _RUNNING.add(pr)
    try:
        out, err = pr.communicate(stdin, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        _kill(pr)
        pr.communicate()
        raise AIError("시간 안에 답이 오지 않았습니다.") from None
    finally:
        _RUNNING.discard(pr)
    return pr.returncode, out or "", err or ""
