"""解析浏览器「Copy as cURL」文本，提取一次 HTTP 请求的信息。

支持 Chrome / Edge DevTools 的 Copy as cURL (bash) 与 Copy as cURL (cmd) 两种格式。
只做语法解析与基础清洗（忽略 Cookie / Content-Length 等浏览器环境头），不发送请求。
"""
from __future__ import annotations

import json
import re
import urllib.parse
from typing import Any, Dict, List, Optional


class CurlParseError(ValueError):
    pass


# 这些请求头由程序自己维护（Cookie 由登录重新获取，长度/主机等由 urllib 生成，
# Accept-Encoding 若不与自动解压匹配会把 gzip 原始字节当文本读出来）
_STRIP_HEADERS = {"cookie", "content-length", "host", "connection", "accept-encoding"}

# 常见但不影响请求语义的 curl 开关（直接忽略）
_IGNORE_FLAGS = {
    "-L", "--location", "-k", "--insecure", "-s", "--silent", "-S", "--show-error",
    "-i", "--include", "-v", "--verbose", "-f", "--fail", "--fail-with-body",
    "-N", "--no-buffer", "-g", "--globoff", "--compressed", "--http1.1", "--http2",
    "--http2-prior-knowledge", "--http3", "--no-keepalive", "--raw",
    "-4", "--ipv4", "-6", "--ipv6", "-q", "--disable",
}
# 带取值但我们用不到的 curl 选项（跳过它的值，避免把值误当成 URL）
_IGNORE_VALUE_FLAGS = {
    "-o", "--output", "--connect-timeout", "--max-time", "-m", "--retry",
    "-w", "--write-out", "--resolve", "--proxy", "-x", "--limit-rate",
    "--interface", "--cacert", "--cert", "-E", "--key", "--ciphers",
    "--max-redirs", "--dns-servers", "--user", "-u",
}
_DATA_FLAGS = {"-d", "--data", "--data-raw", "--data-binary", "--data-ascii", "--data-urlencode"}

_FORM_BODY_RE = re.compile(r"^[^=&\s]+=[^&]*(?:&[^=&\s]+=[^&]*)*$")


def _normalize(text: str) -> str:
    """处理换行续行、Windows cmd 的 ^ 转义。"""
    s = (text or "").strip().lstrip("\ufeff")
    cmd_style = ('^"' in s) or bool(re.search(r"\^[ \t]*\r?\n", s))
    # 续行：bash 用 \ 换行，cmd 用 ^ 换行
    s = re.sub(r"\\[ \t]*\r?\n[ \t]*", " ", s)
    s = re.sub(r"\^[ \t]*\r?\n[ \t]*", " ", s)
    if cmd_style:
        # cmd 下 ^ 是转义符：^" -> "，^\" 会留下 \" 交给引号解析
        s = re.sub(r"\^(.)", r"\1", s, flags=re.S)
    return s


def _tokenize(s: str) -> List[str]:
    tokens: List[str] = []
    buf: List[str] = []
    in_token = False
    i, n = 0, len(s)

    def flush() -> None:
        nonlocal in_token
        if in_token:
            tokens.append("".join(buf))
            buf.clear()
            in_token = False

    while i < n:
        ch = s[i]
        if ch.isspace():
            flush()
            i += 1
            continue
        in_token = True
        if ch == "'":
            i += 1
            while i < n and s[i] != "'":
                buf.append(s[i])
                i += 1
            if i >= n:
                raise CurlParseError("引号未闭合，cURL 文本不完整")
            i += 1
            continue
        if ch == '"':
            i += 1
            while i < n and s[i] != '"':
                if s[i] == "\\" and i + 1 < n and s[i + 1] in ('"', "\\", "$", "`"):
                    buf.append(s[i + 1])
                    i += 2
                    continue
                if s[i] == "\\" and i + 1 < n and s[i + 1] == "\n":
                    i += 2
                    continue
                buf.append(s[i])
                i += 1
            if i >= n:
                raise CurlParseError("引号未闭合，cURL 文本不完整")
            i += 1
            continue
        if ch == "$" and i + 1 < n and s[i + 1] == "'":
            # bash 的 $'...' ANSI-C 引号
            i += 2
            while i < n and s[i] != "'":
                if s[i] == "\\" and i + 1 < n:
                    esc = s[i + 1]
                    simple = {"n": "\n", "r": "\r", "t": "\t", "\\": "\\", "'": "'", '"': '"'}
                    if esc in simple:
                        buf.append(simple[esc])
                        i += 2
                        continue
                    if esc == "x" and i + 3 < n:
                        try:
                            buf.append(chr(int(s[i + 2:i + 4], 16)))
                            i += 4
                            continue
                        except ValueError:
                            pass
                    if esc == "u" and i + 5 < n:
                        try:
                            buf.append(chr(int(s[i + 2:i + 6], 16)))
                            i += 6
                            continue
                        except ValueError:
                            pass
                    buf.append(s[i + 1])
                    i += 2
                    continue
                buf.append(s[i])
                i += 1
            if i >= n:
                raise CurlParseError("引号未闭合，cURL 文本不完整")
            i += 1
            continue
        if ch == "\\" and i + 1 < n:
            buf.append(s[i + 1])
            i += 2
            continue
        buf.append(ch)
        i += 1
    flush()
    return tokens


def _looks_like_form(text: str) -> bool:
    if "\n" in text or "\r" in text:
        return False
    return bool(_FORM_BODY_RE.match(text))


def _guess_fields(fields: List[str]):
    user_re = re.compile(r"(user|account|email|mail|login|phone|mobile|tel|uid|name)", re.I)
    pass_re = re.compile(r"(pass|pwd)", re.I)
    user = next((f for f in fields if not pass_re.search(f) and user_re.search(f)), "")
    pwd = next((f for f in fields if pass_re.search(f)), "")
    if not user:
        user = next((f for f in fields if f != pwd), "")
    if not pwd:
        pwd = next((f for f in fields if f != user), "")
    return user, pwd


def _norm_url(raw: str) -> str:
    url = (raw or "").strip()
    if url.startswith("//"):
        url = "https:" + url
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", url):
        if "." in url and " " not in url:
            url = "https://" + url
    p = urllib.parse.urlparse(url)
    if p.scheme.lower() not in ("http", "https") or not p.netloc:
        raise CurlParseError(f"URL 无效：{raw}（需要 http:// 或 https:// 开头的完整地址）")
    return url


def parse_curl(text: str) -> Dict[str, Any]:
    """把 cURL 文本解析成请求描述（method/url/headers/body_format/body 等）。"""
    tokens = _tokenize(_normalize(text))
    if not tokens:
        raise CurlParseError("cURL 内容为空，请从浏览器 Network 里右键请求 → Copy → Copy as cURL")

    # 允许前面带着 $ 或 PowerShell 提示符，只要找到 curl 可执行名即可
    start = None
    for idx, tok in enumerate(tokens[:3]):
        low = tok.lower().replace("\\", "/").rsplit("/", 1)[-1]
        if low in ("curl", "curl.exe"):
            start = idx + 1
            break
    args = tokens[start:] if start is not None else tokens
    if not args:
        raise CurlParseError("cURL 命令里没有参数")

    method = ""
    url = ""
    headers: Dict[str, str] = {}
    data_parts: List[str] = []
    head_flag = False
    get_flag = False
    i = 0

    while i < len(args):
        tok = args[i]

        def take() -> str:
            nonlocal i
            if i + 1 >= len(args):
                raise CurlParseError(f"参数 {tok} 缺少取值")
            val = args[i + 1]
            i += 2
            return val

        if tok == "--":
            i += 1
            if i < len(args) and not url:
                url = args[i]
                i += 1
            continue
        flag, inline = tok, None
        if tok.startswith("--") and "=" in tok:
            flag, inline = tok.split("=", 1)

        def value() -> str:
            nonlocal i
            if inline is not None:
                i += 1
                return inline
            return take()

        low = flag.lower()
        # 短选项区分大小写（curl 里 -X 是方法、-x 是代理；-G 是 GET、-g 是 globoff）
        if flag == "-X" or low == "--request":
            method = value().upper()
        elif flag == "-H" or low == "--header":
            raw = value()
            if ":" not in raw:
                raise CurlParseError(f"无法识别的请求头：{raw}")
            key, val = raw.split(":", 1)
            key, val = key.strip(), val.strip()
            if key:
                headers[key] = val
        elif flag == "-b" or low == "--cookie":
            raw = value()
            headers["Cookie"] = (headers.get("Cookie", "") + "; " + raw).strip("; ")
        elif flag == "-A" or low == "--user-agent":
            headers["User-Agent"] = value()
        elif flag == "-e" or low == "--referer":
            headers["Referer"] = value()
        elif low == "--url":
            url = value()
        elif flag in _DATA_FLAGS or low in _DATA_FLAGS:
            data_parts.append(value())
        elif low == "--json":
            data_parts.append(value())
            if not any(k.lower() == "content-type" for k in headers):
                headers["Content-Type"] = "application/json"
        elif flag == "-G" or low == "--get":
            get_flag = True
            i += 1
        elif flag == "-I" or low == "--head":
            head_flag = True
            i += 1
        elif low in _IGNORE_FLAGS:
            i += 1
        elif low in _IGNORE_VALUE_FLAGS:
            if inline is not None:
                i += 1
            else:
                value()
        elif tok.startswith("-"):
            # 未知开关：无法判断是否带值，直接跳过（Chrome 输出里的开关基本都在已知列表）
            i += 1
        else:
            if not url:
                url = tok
            i += 1

    if not url:
        raise CurlParseError("没找到请求地址（URL）")
    url = _norm_url(url)

    warnings: List[str] = []
    # 去掉浏览器环境头（大小写不敏感）
    clean_headers: Dict[str, str] = {}
    for k, v in headers.items():
        if k.lower() in _STRIP_HEADERS:
            if k.lower() == "cookie":
                warnings.append("已忽略粘贴请求里的 Cookie 头：程序会先用账号密码登录获取新的会话")
            continue
        clean_headers[k] = v
    headers = clean_headers

    if get_flag and data_parts:
        query = "&".join(data_parts)
        url = f"{url}{'&' if '?' in url else '?'}{query}"
        data_parts = []

    if not method:
        method = "POST" if data_parts else ("HEAD" if head_flag else "GET")

    content_type = next((v for k, v in headers.items() if k.lower() == "content-type"), "")
    body_format = "none"
    body: Any = None
    if data_parts:
        data_text = "&".join(data_parts)
        stripped = data_text.strip()
        if not stripped:
            if "application/x-www-form-urlencoded" in content_type.lower():
                body_format, body = "form", {}
            else:
                body_format, body = "raw", ""
        elif stripped.startswith(("{", "[")):
            try:
                body = json.loads(stripped)
            except ValueError as exc:
                raise CurlParseError(f"请求体看起来是 JSON，但解析失败：{exc}") from None
            body_format = "json"
        elif ("application/x-www-form-urlencoded" in content_type.lower()
              or _looks_like_form(stripped)):
            pairs = urllib.parse.parse_qsl(stripped, keep_blank_values=True)
            if pairs:
                body, body_format = dict(pairs), "form"
            else:
                body, body_format = stripped, "raw"
        else:
            body, body_format = stripped, "raw"

    body_fields = list(body.keys()) if isinstance(body, dict) else []
    user_field, pass_field = _guess_fields(body_fields)
    return {
        "method": method,
        "url": url,
        "headers": headers,
        "body_format": body_format,
        "body": body,
        "body_fields": body_fields,
        "username_field": user_field,
        "password_field": pass_field,
        "warnings": warnings,
    }
