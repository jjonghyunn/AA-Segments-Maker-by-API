# segdsl.py
# 2026-12-29  Jonghyun Park w/ Claude
"""세그 정의 JSON <-> 글(DSL). '고치기' 화면에서 SQL 처럼 글로 고치게 한다.

- 띄어쓰기와 줄바꿈은 몇 개든 같다 (따옴표 안의 값만 그대로 둔다)
- 고친 글을 통째로 다시 만들지 않는다: 원본과 비교해 바뀐 부분만 새로 만들고, 나머지는 원본 JSON 을 그대로 쓴다
- 글로 풀 수 없는 조건은 {{1 ...}} 로 보인다. 옮기거나 지울 수 있고, 내용은 원본 그대로 들어간다

    render(정의) -> 글        build(글, 원본 정의) -> 새 정의 (틀리면 DslError: 몇째 줄인지 알려 준다)
"""
from __future__ import annotations

import copy
import difflib
import hashlib
import json
import re
from dataclasses import dataclass, field

LIST_WRAP = 100          # 값 목록이 이보다 길면 한 줄에 하나씩 적는다

# ─── 변수, 연산자 이름 (segment_maker/aa_segment_lookup.py 의 DSL 과 같은 표기) ───
ALIASES = {"page": "variables/page", "sitesection": "variables/sitesection", "country": "variables/country",
           "marketingchannel": "variables/marketingchannel", "mktchannel": "variables/marketingchannel",
           "referrer": "variables/referrer", "devicetype": "variables/devicetype", "revenue": "metrics/revenue",
           "orders": "metrics/orders", "visits": "metrics/visits", "visitors": "metrics/visitors",
           "pageviews": "metrics/pageviews"}
OPS = {"streq": "=", "contains": "contains", "contains-any-of": "contains-any-of", "contains-all-of": "contains-all-of",
       "streq-in": "in", "not-streq-in": "not-equal-any-of", "starts-with": "starts-with", "ends-with": "ends-with",
       "matches-regex": "matches", "exists": "exists", "not-streq": "not-equals", "not-contains": "not-contains",
       "not-contains-any-of": "not-contains-any-of", "not-contains-all-of": "not-contains-all-of",
       "not-starts-with": "not-starts-with", "not-ends-with": "not-ends-with", "not-exists": "not-exists",
       "gt": ">", "ge": ">=", "lt": "<", "le": "<=", "eq": "eq", "not-eq": "not-eq",
       "event-exists": "event-exists", "not-event-exists": "not-event-exists"}
FUNCS = {v: k for k, v in OPS.items()} | {"equals": "streq", "!=": "not-streq", "<>": "not-streq",
                                          "equals-any-of": "streq-in", "not-in": "not-streq-in"}
LIST_FUNCS = {f for f in OPS if f.endswith(("-any-of", "-all-of", "streq-in"))}
NUM_FUNCS = {"gt", "ge", "lt", "le", "eq", "not-eq"}
BARE_FUNCS = {"exists", "not-exists", "event-exists", "not-event-exists"}
SCOPES = {"hits": "hit", "visits": "visit", "visitors": "visitor"}
CTX = {v: k for k, v in SCOPES.items()}
SEQS = {"sequence": "sequence-all", "sequence-prefix": "sequence-after", "sequence-suffix": "sequence-before"}
SEQ_FUNCS = {v: k for k, v in SEQS.items()}


class DslError(ValueError):
    """글이 틀렸다. 메시지에 줄 번호가 들어 있다"""


@dataclass
class N:
    kind: str                       # leaf, and, or, box, not, seq, excl, limit, fixed
    data: tuple = ()                # 종류마다 다른 값 (아래 read, Parser 참고)
    kids: list = field(default_factory=list)
    ctx: str = ""                   # 이 조건이 놓인 범위 (hits / visits / visitors)
    core: dict | None = None        # 원본 JSON
    wraps: list = field(default_factory=list)      # 글에 안 보이는, core 를 감싼 원본 컨테이너 (바깥부터)
    _sig: str = ""

    @property
    def sig(self) -> str:
        if not self._sig:
            text = json.dumps([self.kind, self.data, [k.sig for k in self.kids]], ensure_ascii=False)
            self._sig = hashlib.sha1(text.encode("utf-8")).hexdigest()
        return self._sig

    def src(self, core: dict | None = None) -> dict:
        x = copy.deepcopy(self.core if core is None else core)
        for w in reversed(self.wraps):
            x = {**w, "preds": [x]} if "preds" in w else {**w, "pred": x}
        return x


# ─── 원본 JSON → 나무 ───

def _keys(d, need: set, may: set = frozenset()) -> bool:
    return isinstance(d, dict) and need <= set(d) <= need | may


def _var_of(n: dict) -> str | None:
    """조건 왼쪽 이름. 글로 다 나타낼 수 없는 모양이면 None"""
    x = n.get("evt") if "evt" in n else n.get("val")
    if _keys(x, {"func", "evt"}) and x["func"] == "total":
        x = x["evt"]
    if _keys(x, {"func", "name"}, {"description"}) and x["func"] in ("attr", "event"):
        if (x["func"] == "event") == x["name"].startswith("metrics/"):
            return x["name"]
    return None


def _fixed(j: dict, ctx: str, fixed: list) -> N:
    fixed.append(N("fixed", (len(fixed) + 1,), ctx=ctx, core=j))
    return fixed[-1]


def _read(j, ctx: str, fixed: list) -> N:
    f = j.get("func") if isinstance(j, dict) else None
    if f == "container" and _keys(j, {"func", "context", "pred"}, {"description"}) and j["context"] in SCOPES:
        if j["context"] == ctx and not j.get("description"):
            k = _read(j["pred"], ctx, fixed)
            k.wraps.insert(0, {x: y for x, y in j.items() if x != "pred"} | {"pred": None})
            return k
        return N("box", (j.get("description") or "", j["context"]), [_read(j["pred"], j["context"], fixed)], ctx, j)
    if f in ("and", "or") and _keys(j, {"func", "preds"}) and j["preds"]:
        if len(j["preds"]) == 1:
            k = _read(j["preds"][0], ctx, fixed)
            k.wraps.insert(0, {"func": f, "preds": None})
            return k
        return N(f, (), [_read(x, ctx, fixed) for x in j["preds"]], ctx, j)
    if f == "without" and _keys(j, {"func", "pred"}):
        return N("not", (), [_read(j["pred"], ctx, fixed)], ctx, j)
    if f in SEQS and _keys(j, {"func", "stream"}, {"context"}) and j["stream"] and j.get("context", ctx) in SCOPES:
        c, kids, skip = j.get("context", ctx), [], None
        for x in j["stream"]:
            if x == {"func": "exclude-next-checkpoint"} and skip is None:
                skip = x
            elif skip is not None:
                if not (_keys(x, {"func", "context", "pred"}, {"description"}) and x["func"] == "container" and x["context"] in SCOPES):
                    return _fixed(j, ctx, fixed)
                kids.append(N("excl", (x.get("description") or "", x["context"]), [_read(x["pred"], x["context"], fixed)], c, x))
                skip = None
            else:
                kids.append(_read(x, c, fixed))
        return _fixed(j, ctx, fixed) if skip is not None else N("seq", (f, c), kids, ctx, j)
    if f == "dimension-restriction" and _keys(j, {"func", "count", "limit", "attribute"}):
        a = j["attribute"]
        if _keys(a, {"func", "name"}, {"description"}) and a["func"] == "attr" and j["limit"] in ("within", "after") \
                and isinstance(j["count"], int):
            return N("limit", (j["limit"], j["count"], a["name"]), ctx=ctx, core=j)
    if f in OPS:
        side = "evt" if f.endswith("event-exists") else "val"
        vk = [] if f in BARE_FUNCS else ["list"] if f in LIST_FUNCS else ["regex"] if f == "matches-regex" else ["str", "num"]
        got = [k for k in vk if k in j]
        if _keys(j, {"func", side, *got}, {"description"}) and len(got) == bool(vk) and _var_of(j):
            v = j[got[0]] if got else None
            fits = {"list": isinstance(v, list) and v and all(isinstance(x, str) for x in v), "str": isinstance(v, str),
                    "regex": isinstance(v, str), "num": isinstance(v, (int, float)) and f in NUM_FUNCS}
            if not got or fits[got[0]]:
                return N("leaf", (_var_of(j), f, v), ctx=ctx, core=j)
    return _fixed(j, ctx, fixed)


def read(definition: dict) -> tuple[N, list]:
    """(맨 바깥 컨테이너, 글로 못 푸는 조건 목록)"""
    c = definition.get("container")
    if not (_keys(c, {"func", "context", "pred"}, {"description"}) and c["context"] in SCOPES):
        raise DslError("이 세그는 정의 모양이 달라 글로 고칠 수 없습니다. 정의 JSON 으로 고쳐 주세요")
    fixed: list = []
    return N("box", (c.get("description") or "", c["context"]), [_read(c["pred"], c["context"], fixed)], "", c), fixed


# ─── 나무 → 글 ───

def _q(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t") + '"'


def short(var: str) -> str:
    for k, v in ALIASES.items():
        if v == var:
            return k
    if var.startswith("variables/"):
        return var[10:] if resolve(var[10:]) == var else var
    return var[8:] if re.fullmatch(r"metrics/event\d+", var) else var


def _lines(n: N, d: int) -> list[str]:
    p = "  " * d

    def block(head: str, kid: N) -> list[str]:
        return [f"{p}{head}(", *_lines(kid, d + 1), f"{p})"]

    def inner(k: N) -> list[str]:                       # 묶음 안의 묶음은 괄호로
        return [f"{p}(", *_lines(k, d + 1), f"{p})"] if k.kind in ("and", "or") else _lines(k, d)

    def scope(name: str, ctx: str) -> str:
        return (f"'{name}'!" if name else "") + SCOPES[ctx]
    if n.kind == "leaf":
        var, f, v = n.data
        head = f"{p}{short(var)} {OPS[f]}"
        if v is None:
            return [head]
        if isinstance(v, list):
            one = f"{head} [{', '.join(map(_q, v))}]"
            return [one] if len(one) <= LIST_WRAP else [f"{head} [", *[f"{p}  {_q(x)}{',' if i < len(v) - 1 else ''}"
                                                                      for i, x in enumerate(v)], f"{p}]"]
        return [f"{head} {_q(v) if isinstance(v, str) else v}"]
    if n.kind in ("and", "or"):
        out = inner(n.kids[0])
        for k in n.kids[1:]:
            out += [f"{p}{n.kind.upper()}", *inner(k)]
        return out
    if n.kind == "box":
        return block(scope(*n.data), n.kids[0])
    if n.kind == "excl":
        return block("NOT " + scope(*n.data), n.kids[0])
    if n.kind == "not":
        k = n.kids[0]
        return [f"{p}NOT {_lines(k, d)[0].strip()}", *_lines(k, d)[1:]] if k.kind == "leaf" else block("NOT ", k)
    if n.kind == "seq":
        out = [f"{p}[{SEQS[n.data[0]]}] {SCOPES[n.data[1]]}("]
        for i, k in enumerate(n.kids):
            out += ([f"{p}  THEN"] if i else []) + ([f"{p}  (", *_lines(k, d + 2), f"{p}  )"] if k.kind in ("and", "or") else _lines(k, d + 1))
        return [*out, f"{p})"]
    if n.kind == "limit":
        return [f"{p}{n.data[0].upper()} {n.data[1]} {short(n.data[2])}"]
    j = n.core
    note = (j.get("interval-value") or {}).get("id", "") if isinstance(j.get("interval-value"), dict) else ""
    return [f"{p}{{{{{n.data[0]} {j.get('func')}{' ' + str(note) if note else ''}}}}}"]


def render(definition: dict) -> str:
    return "\n".join(_lines(read(definition)[0], 0))


# ─── 글 → 나무 ───

def resolve(name: str) -> str:
    low = name.lower()
    if "/" in name:
        return name
    if low in ALIASES:
        return ALIASES[low]
    if re.fullmatch(r"(evar|prop)\d+", low):
        return "variables/" + low
    if re.fullmatch(r"event\d+", low):
        return "metrics/" + low
    if re.fullmatch(r"(evar|prop)?\w*instances", low):
        return "metrics/" + name
    return "variables/" + name


RE_SPACE = re.compile(r"[\s|\u200b\ufeff]*")             # | 는 lookup CSV 의 structure 열을 붙여 넣을 때의 줄 구분
RE_SCOPE = re.compile(r"(hit|visit|visitor)\s*\(", re.I)
RE_NAMED = re.compile(r"'(.+?)'\s*!\s*(hit|visit|visitor)\s*\(", re.I | re.S)
RE_SEQ = re.compile(r"\[\s*(sequence-(?:all|after|before))\s*\]\s*(hit|visit|visitor)\s*\(", re.I)
RE_FIXED = re.compile(r"\{\{\s*(\d+)[^{}]*\}\}")
RE_WORD = re.compile(r"[^\s()\[\]{}\"'=<>!,|]+")
RE_OP = re.compile(r"<=|>=|<>|!=|=|<|>")
RE_STR = re.compile(r'"((?:[^"\\\n]|\\.)*)"')
RE_NUM = re.compile(r"-?\d+(\.\d+)?(?![\w.])")
ESC = {"n": "\n", "r": "\r", "t": "\t", '"': '"', "\\": "\\"}


class Parser:
    def __init__(self, text: str, n_fixed: int):
        self.t, self.i, self.n_fixed = text, 0, n_fixed

    def err(self, msg: str, at: int | None = None):
        at = self.i if at is None else at
        near = self.t[at:at + 30].split("\n")[0].strip()
        raise DslError(f"{self.t.count(chr(10), 0, at) + 1}번째 줄: {msg}" + (f" (여기부터: {near})" if near else " (글의 끝)"))

    def eat(self, rx: re.Pattern | str):
        self.i = RE_SPACE.match(self.t, self.i).end()
        if isinstance(rx, str):
            if self.t.startswith(rx, self.i):
                self.i += len(rx)
                return rx
            return None
        m = rx.match(self.t, self.i)
        if m:
            self.i = m.end()
        return m

    def word(self, *words: str) -> str:
        """다음 낱말이 words 중 하나면 읽고 대문자로 돌려준다"""
        at = self.i
        m = self.eat(RE_WORD)
        if m and m.group().upper() in words:
            return m.group().upper()
        self.i = at
        return ""

    def close(self, opened: int):
        if not self.eat(")"):
            self.i = RE_SPACE.match(self.t, self.i).end()
            line = self.t.count("\n", 0, opened) + 1
            self.err(f"AND, OR 나 닫는 괄호 ) 가 있어야 합니다. {line}번째 줄에서 연 괄호가 아직 안 닫혔습니다")

    def body(self, ctx: str, opened: int) -> N:
        """괄호 안: 조건들, 또는 THEN 으로 이은 순서"""
        ks = self.steps(ctx)
        self.close(opened)
        return ks[0] if len(ks) == 1 and ks[0].kind != "excl" else N("seq", ("sequence", ctx), ks, ctx)

    def steps(self, ctx: str) -> list[N]:
        at = self.i
        ks = [self.expr(ctx, True)]
        while self.word("THEN"):
            if len(ks) == 1:
                ks = [self.as_step(ks[0], ctx, at)]
            at = self.i
            ks.append(self.as_step(self.expr(ctx, True), ctx, at))
        return ks

    def as_step(self, k: N, ctx: str, at: int) -> N:
        """순서의 단계는 순서보다 좁은 범위여야 AA 가 받는다: 감싸지 않은 조건은 hit( ... ) 로 본다"""
        if ctx == "hits" or k.kind in ("box", "excl", "limit", "fixed"):
            return k
        end, self.i = self.i, at
        k = N("box", ("", "hits"), [self.expr("hits")], ctx)
        self.i = end
        return k

    def expr(self, ctx: str, step: bool = False) -> N:
        at = self.i
        ks, op = [self.unary(ctx, step)], ""
        while w := self.word("AND", "OR"):
            if op and w != op:
                self.err("AND 와 OR 를 같이 쓸 때는 먼저 묶을 쪽을 괄호로 감싸 주세요", RE_SPACE.match(self.t, at).end())
            op = w
            ks.append(self.unary(ctx, False))
        if op and any(k.kind == "excl" for k in ks):
            self.err("순서의 NOT 은 한 단계 전체에만 쓸 수 있습니다. 조건을 빼려면 NOT ( ... ) 로 적어 주세요", RE_SPACE.match(self.t, at).end())
        return N(op.lower(), (), ks, ctx) if op else ks[0]

    def unary(self, ctx: str, step: bool) -> N:
        if not self.word("NOT"):
            return self.primary(ctx)
        if step:                                              # 순서 안의 NOT hit( ... ) = 그 단계 제외
            at = self.i
            m = self.eat(RE_NAMED)
            name, s = (m.group(1), m.group(2)) if m else ("", "")
            if not m and (m := self.eat(RE_SCOPE)):
                s = m.group(1)
            if m:
                c = CTX[s.lower()]
                return N("excl", (name, c), [self.body(c, at)], ctx)
        return N("not", (), [self.unary(ctx, False)], ctx)

    def primary(self, ctx: str) -> N:
        self.eat("")
        at = self.i
        if m := self.eat(RE_NAMED):
            c = CTX[m.group(2).lower()]
            return N("box", (m.group(1), c), [self.body(c, at)], ctx)
        if m := self.eat(RE_SCOPE):
            c = CTX[m.group(1).lower()]
            k = self.body(c, at)
            return k if c == ctx else N("box", ("", c), [k], ctx)
        if m := self.eat(RE_SEQ):
            c = CTX[m.group(2).lower()]
            ks = self.steps(c)
            self.close(at)
            return N("seq", (SEQ_FUNCS[m.group(1).lower()], c), ks, ctx)
        if self.eat("("):
            return self.body(ctx, at)
        if m := self.eat(RE_FIXED):
            if not 1 <= int(m.group(1)) <= self.n_fixed:
                self.err("원본에 없는 {{번호}} 입니다", at)
            return N("fixed", (int(m.group(1)),), ctx=ctx)
        if w := self.word("WITHIN", "AFTER"):
            n, v = self.eat(RE_NUM), self.eat(RE_WORD)
            if not n or n.group(1) or not v:
                self.err(f"{w} 는 '{w} 1 page' 처럼 숫자와 변수를 적습니다", at)
            return N("limit", (w.lower(), int(n.group()), resolve(v.group())), ctx=ctx)
        m = self.eat(RE_WORD)
        if not m or m.group().upper() in ("AND", "OR", "THEN"):
            self.err("조건이 있어야 할 자리입니다", at)
        return self.leaf(m.group(), ctx)

    def leaf(self, name: str, ctx: str) -> N:
        self.eat("")
        at = self.i
        m = self.eat(RE_OP) or self.eat(RE_WORD)
        op = m.group().lower() if m else ""
        if op == "not" and (m := self.eat(RE_WORD)):           # not in, not contains
            op = "not-" + m.group().lower()
        if op not in FUNCS:
            self.err(f"{name} 뒤에 모르는 비교말입니다. 쓸 수 있는 것: {', '.join(FUNCS)}", at)
        var, f = resolve(name), FUNCS[op]
        metric = var.startswith("metrics/")
        if f in BARE_FUNCS:
            f = ("not-" if f.startswith("not-") else "") + ("event-exists" if metric else "exists")
            return N("leaf", (var, f, None), ctx=ctx)
        self.eat("")
        at = self.i
        if f in LIST_FUNCS:
            end = "]" if self.eat("[") else ")" if self.eat("(") else ""
            vals = [self.string(op)]
            while end and self.eat(","):
                if self.t.startswith(end, RE_SPACE.match(self.t, self.i).end()):
                    break                                       # 마지막 쉼표는 봐준다
                vals.append(self.string(op))
            if end and not self.eat(end):
                self.err(f"값 사이에는 쉼표, 끝에는 {end} 가 있어야 합니다")
            return N("leaf", (var, f, vals), ctx=ctx)
        if self.eat("["):
            self.err(f"{op} 에는 값을 하나만 적습니다. 여러 개면 contains-any-of 나 in 을 쓰세요", at)
        if f in NUM_FUNCS and (m := self.eat(RE_NUM)):
            return N("leaf", (var, f, float(m.group()) if m.group(1) else int(m.group())), ctx=ctx)
        return N("leaf", (var, f, self.string(op)), ctx=ctx)

    def string(self, op: str) -> str:
        if m := self.eat(RE_STR):
            return re.sub(r"\\(.)", lambda x: ESC.get(x.group(1), x.group(0)), m.group(1))
        if m := self.eat(re.compile(r"'([^'\n]*)'")):
            return m.group(1)
        self.err(f'{op} 뒤의 값은 "따옴표" 로 감싸 주세요' + (" (닫는 따옴표도 확인)" if self.t[self.i:self.i + 1] in "\"'" else ""))


def parse(text: str, n_fixed: int = 0) -> N:
    p = Parser(text, n_fixed)
    if not text.strip():
        raise DslError("글이 비어 있습니다")
    root = p.primary("")
    if root.kind == "seq":
        raise DslError("[sequence-...] 바깥을 hit( ... ), visit( ... ), visitor( ... ) 중 하나로 한 번 더 감싸 주세요")
    if root.kind != "box":
        raise DslError("맨 바깥은 hit( ... ), visit( ... ), visitor( ... ) 중 하나로 감싸 주세요")
    p.eat("")
    if p.i < len(text):
        p.err("맨 바깥 괄호가 이미 닫혔습니다. 괄호 개수를 확인하세요")
    return root


# ─── 고친 나무 + 원본 → 새 JSON ───

class Builder:
    def __init__(self, root: N, fixed: list):
        self.fixed, self.same, self.leafs = fixed, {}, []

        def walk(n):
            self.same.setdefault((n.ctx, n.sig), n)
            if n.kind == "leaf":
                self.leafs.append(n)
            for k in n.kids:
                walk(k)
        walk(root)

    def make(self, n: N, old: N | None, parent: str) -> dict:
        if old is not None and (old.ctx, old.sig) == (n.ctx, n.sig):
            return old.src()
        if (n.ctx, n.sig) in self.same and n.kind != "excl":
            hit = self.same[(n.ctx, n.sig)]
            return self.wrap(n, hit.src(), parent)
        like = old if old is not None and old.kind == n.kind else None
        core = self.core(n, like)
        if like is not None and like.ctx == n.ctx:
            return like.src(core)
        return self.wrap(n, core, parent)

    @staticmethod
    def wrap(n: N, j: dict, parent: str) -> dict:
        """AA 모양: 순서의 단계와 묶음 안의 묶음은 컨테이너여야 한다"""
        need = (parent == "seq" and n.kind not in ("box", "excl", "limit", "fixed")) or \
               (parent in ("and", "or") and n.kind in ("and", "or", "seq"))
        return {"func": "container", "context": n.ctx, "pred": j} if need and j.get("func") != "container" else j

    def core(self, n: N, old: N | None) -> dict:
        if n.kind == "fixed":
            return copy.deepcopy(self.fixed[n.data[0] - 1].core)
        if n.kind == "leaf":
            return self.leaf(n, old)
        if n.kind == "limit":
            lim, cnt, var = n.data
            attr = copy.deepcopy(old.core["attribute"]) if old and old.data[2] == var else {"func": "attr", "name": var}
            return {"func": "dimension-restriction", "count": cnt, "limit": lim, "attribute": attr}
        kids = [self.make(k, o, n.kind) for k, o in zip(n.kids, self.pair(n.kids, old.kids if old else []))]
        if n.kind in ("and", "or"):
            return {"func": n.kind, "preds": kids}
        if n.kind == "not":
            return {"func": "without", "pred": kids[0]}
        if n.kind == "seq":
            f, c = n.data
            stream = [x for k, j in zip(n.kids, kids) for x in ([{"func": "exclude-next-checkpoint"}, j] if k.kind == "excl" else [j])]
            keep = "context" in old.core if old else f != "sequence"
            return {"func": f, "stream": stream} | ({"context": c} if keep or c != n.ctx else {})
        name, c = n.data                                       # box, excl
        out = {"func": "container", "context": c, "pred": kids[0]}
        return out | ({"description": name} if name else {})

    @staticmethod
    def pair(new: list, old: list) -> list:
        """새 조건마다 짝이 되는 원본 (없으면 None): 같은 것끼리, 남은 것은 같은 자리의 같은 종류끼리"""
        out: list = [None] * len(new)
        sm = difflib.SequenceMatcher(None, [k.sig for k in new], [k.sig for k in old], autojunk=False)
        for tag, a, b, c, d in sm.get_opcodes():
            if tag == "equal":
                out[a:b] = old[c:d]
            elif tag == "replace":
                left = old[c:d]
                for near in (lambda x, y: x.kind == y.kind and x.data[:2] == y.data[:2], lambda x, y: x.kind == y.kind):
                    for i in range(a, b):
                        o = next((o for o in left if out[i] is None and near(new[i], o)), None)
                        if o is not None:
                            out[i] = o
                            left = [x for x in left if x is not o]
        return out

    def leaf(self, n: N, old: N | None) -> dict:
        var, f, v = n.data
        if v == "" or (isinstance(v, list) and "" in v):
            raise DslError(f"{short(var)} 조건의 값이 비어 있습니다")
        # 같은 변수의 원본 조건이 있으면 표시 이름(description)과 왼쪽 모양을 따라 한다
        pool = ([old] if old else []) + self.leafs
        same = next((x for x in pool if x.data[:2] == (var, f)), None)
        if same:
            left = {k: copy.deepcopy(x) for k, x in same.core.items() if k in ("val", "evt")}
        else:
            ref = {"func": "event" if var.startswith("metrics/") else "attr", "name": var}
            metric = ref["func"] == "event"
            left = {"evt": ref} if f in ("event-exists", "not-event-exists") else \
                {"val": {"func": "total", "evt": ref} if metric and f in NUM_FUNCS else ref}
        named = next((x for x in pool if x.data[0] == var and x.core.get("description")), None)
        out = {"func": f, **left, "description": named.core["description"] if named else short(var)}
        if v is not None:
            out["list" if isinstance(v, list) else "regex" if f == "matches-regex" else "str" if isinstance(v, str) else "num"] = \
                list(dict.fromkeys(v)) if isinstance(v, list) else v
        return out


def build(text: str, definition: dict) -> dict:
    old, fixed = read(definition)
    new = parse(text, len(fixed))
    if new.sig == old.sig:
        return copy.deepcopy(definition)
    b = Builder(old, fixed)
    out = {**copy.deepcopy(definition), "container": b.make(new, old, "")}
    back, _ = read(out)                                        # 만든 것을 다시 풀어 고친 글과 같은 뜻인지 확인
    if _plain(back) != _plain(new):
        raise DslError("고친 글을 정의로 옮기지 못했습니다. 정의 JSON 으로 고쳐 주세요")
    return out


def _plain(n: N) -> list:
    """비교용: {{번호}} 는 순서가 바뀔 수 있어 번호를 빼고, 목록의 겹친 값은 하나로"""
    d = () if n.kind == "fixed" else [list(dict.fromkeys(x)) if isinstance(x, list) else x for x in n.data]
    return [n.kind, list(d), [_plain(k) for k in n.kids]]
