"""自定义「网页签到」适配器：账号密码登录（Cookie 会话）+ 用户配置的签到请求。

每个网页签到账号的站点配置保存在 ``Account.metadata["web"]``，由面板「添加网页签到」生成：
- 密码不写进配置：登录请求体里账号/密码字段用占位符 ${username} / ${password}，
  运行时由凭据保险库里的账号密码替换。
- 登录响应里的 Set-Cookie 进入同一个 CookieJar，签到请求自动带上会话 Cookie。
- 结果判定：优先看「已签关键词 / 失败关键词」，未命中时 HTTP 2xx 即算成功
  （若填了「成功关键词」则必须命中其一）。
"""
from __future__ import annotations

import copy
import http.cookiejar
import json
import re
import urllib.parse
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from ..curlparse import CurlParseError, parse_curl
from ..models import Account
from .base import BaseAdapter, CheckinOutcome, ContractDriftError, apply_placeholders, build_mapping
from .http import default_cookie_http, default_http

WEB_PLATFORM = "web"
WEB_VERSION = "cn"
WEB_NAME = "网页签到"

DEFAULT_ALREADY_KEYWORDS = ["已签到", "已领取", "已打卡", "今日已签", "已经签到", "重复签到"]
DEFAULT_FAILED_KEYWORDS = ["失败", "错误", "未登录", "请登录", "请先登录", "验证码"]
# 这些头由程序维护：Cookie 来自登录会话，长度/主机由 urllib 生成
FORBIDDEN_HEADERS = {"cookie", "content-length", "host", "connection", "accept-encoding"}


class WebConfigError(ValueError):
    pass


# ---------- 配置校验与规范化 ----------

def _norm_url(raw: str, label: str) -> str:
    value = str(raw or "").strip()
    if value.startswith("//"):
        value = "https:" + value
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", value):
        if "." in value and " " not in value:
            value = "https://" + value
    parsed = urllib.parse.urlparse(value)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise WebConfigError(f"{label}格式不正确，应形如 https://example.com/...")
    return value


def _clean_headers(headers: Any) -> Dict[str, str]:
    out: Dict[str, str] = {}
    if not isinstance(headers, dict):
        return out
    for k, v in headers.items():
        ks, vs = str(k).strip(), str(v).strip()
        if not ks or not vs:
            continue
        if ks.lower() in FORBIDDEN_HEADERS:
            continue
        if any(ch in ks or ch in vs for ch in ("\r", "\n")):
            continue
        out[ks] = vs
    return out


def _keyword_list(value: Any) -> List[str]:
    if isinstance(value, str):
        items = re.split(r"[,，\n;；]+", value)
    elif isinstance(value, (list, tuple)):
        items = [str(x) for x in value]
    else:
        items = []
    seen, out = set(), []
    for item in items:
        s = item.strip()
        if s and s.lower() not in seen:
            seen.add(s.lower())
            out.append(s)
    return out


def _normalize_rules(raw: Any, existing: Any = None) -> Dict[str, List[str]]:
    if raw is not None and not isinstance(raw, dict):
        raise WebConfigError("判定关键词格式不正确")
    raw = raw or {}
    existing = existing if isinstance(existing, dict) else {}
    defaults = {
        "already_keywords": DEFAULT_ALREADY_KEYWORDS,
        "failed_keywords": DEFAULT_FAILED_KEYWORDS,
        "success_keywords": [],
    }
    out: Dict[str, List[str]] = {}
    for key, default in defaults.items():
        if key in raw:
            out[key] = _keyword_list(raw.get(key))
        elif key in existing:
            out[key] = _keyword_list(existing.get(key))
        else:
            out[key] = list(default)
    return out


def _sanitize_request(req: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "method": str(req.get("method") or "POST").upper(),
        "url": str(req.get("url") or ""),
        "headers": _clean_headers(req.get("headers")),
        "body_format": str(req.get("body_format") or "none").lower(),
        "body": copy.deepcopy(req.get("body")),
    }


def normalize_web_config(payload: Any, existing: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """把面板提交的配置（可含新的 cURL 文本）规范化为入库格式。

    payload 字段：site_url, site_name, login_curl?, username_field?, password_field?,
                checkin_curl?, rules?；编辑时 login_curl / checkin_curl 留空表示沿用已有配置。
    """
    if not isinstance(payload, dict):
        raise WebConfigError("缺少网页签到配置")
    old = copy.deepcopy(existing) if isinstance(existing, dict) else {}

    site_url = _norm_url(payload.get("site_url") or old.get("site_url") or "",
                         "网站地址")
    site_name = (str(payload.get("site_name") or old.get("site_name") or "").strip()
                 or urllib.parse.urlparse(site_url).netloc)

    login_curl = str(payload.get("login_curl") or "").strip()
    if login_curl:
        try:
            parsed = parse_curl(login_curl)
        except CurlParseError as exc:
            raise WebConfigError(f"登录接口 cURL 解析失败：{exc}") from None
        body = parsed.get("body")
        if parsed.get("body_format") not in ("form", "json") or not isinstance(body, dict) or not body:
            raise WebConfigError("登录接口的请求体需要是表单或 JSON 键值，才能定位账号、密码字段")
        user_field = str(payload.get("username_field") or parsed.get("username_field") or "").strip()
        pass_field = str(payload.get("password_field") or parsed.get("password_field") or "").strip()
        if user_field not in body:
            raise WebConfigError("请选择登录接口里代表「用户名 / 账号」的字段")
        if pass_field not in body:
            raise WebConfigError("请选择登录接口里代表「密码」的字段")
        if user_field == pass_field:
            raise WebConfigError("用户名和密码不能对应同一个字段")
        body = dict(body)
        body[user_field] = "${username}"
        body[pass_field] = "${password}"
        login = _sanitize_request({
            "method": parsed.get("method"),
            "url": parsed.get("url"),
            "headers": parsed.get("headers"),
            "body_format": parsed.get("body_format"),
            "body": body,
        })
        login["username_field"] = user_field
        login["password_field"] = pass_field
    elif isinstance(old.get("login"), dict):
        login = copy.deepcopy(old["login"])
    else:
        raise WebConfigError("请粘贴「登录接口」的 cURL 并解析（浏览器里提交账号密码的那个请求）")

    checkin_curl = str(payload.get("checkin_curl") or "").strip()
    if checkin_curl:
        try:
            parsed = parse_curl(checkin_curl)
        except CurlParseError as exc:
            raise WebConfigError(f"签到接口 cURL 解析失败：{exc}") from None
        checkin = _sanitize_request({
            "method": parsed.get("method"),
            "url": parsed.get("url"),
            "headers": parsed.get("headers"),
            "body_format": parsed.get("body_format"),
            "body": parsed.get("body"),
        })
    elif isinstance(old.get("checkin"), dict):
        checkin = copy.deepcopy(old["checkin"])
    else:
        raise WebConfigError("请粘贴「签到接口」的 cURL 并解析（网页上点签到按钮触发的那个请求）")

    rules = _normalize_rules(payload.get("rules") if "rules" in payload else None,
                             old.get("rules"))
    return {
        "site_url": site_url,
        "site_name": site_name,
        "login": login,
        "checkin": checkin,
        "rules": rules,
    }


def web_config_of(account: Account) -> Optional[Dict[str, Any]]:
    web = (account.metadata or {}).get("web")
    return web if isinstance(web, dict) else None


def web_config_summary(web: Any) -> Optional[Dict[str, Any]]:
    """给面板「编辑网站」弹窗用的摘要（不含请求体与请求头，避免回显敏感信息）。"""
    if not isinstance(web, dict):
        return None
    login = web.get("login") if isinstance(web.get("login"), dict) else {}
    checkin = web.get("checkin") if isinstance(web.get("checkin"), dict) else {}
    rules = web.get("rules") if isinstance(web.get("rules"), dict) else {}
    return {
        "site_url": str(web.get("site_url") or ""),
        "site_name": str(web.get("site_name") or ""),
        "login": {
            "method": str(login.get("method") or ""),
            "url": str(login.get("url") or ""),
            "body_format": str(login.get("body_format") or ""),
            "username_field": str(login.get("username_field") or ""),
            "password_field": str(login.get("password_field") or ""),
        },
        "checkin": {
            "method": str(checkin.get("method") or ""),
            "url": str(checkin.get("url") or ""),
            "body_format": str(checkin.get("body_format") or ""),
        },
        "rules": {
            "already_keywords": list(rules.get("already_keywords") or []),
            "failed_keywords": list(rules.get("failed_keywords") or []),
            "success_keywords": list(rules.get("success_keywords") or []),
        },
    }


# ---------- 响应辅助 ----------

def _safe_response(raw: str) -> Dict[str, Any]:
    text = raw or ""
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return {"raw": text[:1000]}
    if isinstance(data, dict):
        return data
    return {"raw": text[:1000]}


def _extract_message(raw: str) -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            for key in ("msg", "message", "error", "verify"):
                value = data.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()[:160]
            for container in ("data", "result"):
                sub = data.get(container)
                if isinstance(sub, dict):
                    for key in ("msg", "message", "error"):
                        value = sub.get(key)
                        if isinstance(value, str) and value.strip():
                            return value.strip()[:160]
    except (ValueError, TypeError):
        pass
    return re.sub(r"\s+", " ", text)[:160]


def _hit_keyword(text_lower: str, keywords: Any) -> str:
    for kw in keywords or []:
        k = str(kw).strip().lower()
        if k and k in text_lower:
            return str(kw)
    return ""


def _with_msg(base: str, msg: str) -> str:
    """拼提示文案，避免出现「签到成功：签到成功」这种重复。"""
    if not msg:
        return base
    if base in msg:
        return msg
    if msg in base:
        return base
    return f"{base}：{msg}"


class WebSiteAdapter(BaseAdapter):
    platform = WEB_PLATFORM
    version = WEB_VERSION
    name = WEB_NAME

    def __init__(self, *, http_fn=None, cookie_http_fn=None, simulate: bool = False):
        self.http_fn = http_fn or default_http
        self.simulate = bool(simulate)
        if cookie_http_fn is not None:
            self.cookie_http_fn = cookie_http_fn
        elif http_fn is not None:
            # 测试里只注入了 http_fn 时也复用同一替身（忽略 CookieJar 参数）
            self.cookie_http_fn = (
                lambda method, url, headers, body, timeout, jar:
                http_fn(method, url, headers, body, timeout)
            )
        else:
            self.cookie_http_fn = default_cookie_http
        self.timeout = 20

    # ---------- 公开接口 ----------
    def check_status(self, account: Account, *, credential: Optional[Dict[str, Any]] = None,
                     target_date: Optional[date] = None) -> Dict[str, Any]:
        """只执行登录步骤，验证账号密码是否可用；不会触发签到。"""
        try:
            out = self.checkin(account, credential=credential,
                               target_date=target_date, claim=False)
        except ContractDriftError as exc:
            return {"ok": False, "health": "drift", "message": exc.reason[:200]}
        except Exception as exc:
            return {"ok": False, "health": "error", "message": f"验证失败：{exc}"[:200]}
        if out.status == "skipped":
            return {"ok": False, "health": "no_credential", "message": out.message}
        if out.status == "failed":
            return {"ok": False, "health": "auth_dead", "message": out.message or "登录失败"}
        return {"ok": True, "health": "valid", "message": out.message or "登录成功",
                "simulated": bool(out.simulated)}

    def checkin(self, account: Account, *, simulate: bool = False,
                target_date: Optional[date] = None,
                credential: Optional[Dict[str, Any]] = None,
                claim: bool = True) -> CheckinOutcome:
        use_sim = bool(simulate or self.simulate)
        web = web_config_of(account)
        if (not isinstance(web, dict) or not isinstance(web.get("login"), dict)
                or not isinstance(web.get("checkin"), dict)):
            return CheckinOutcome("failed", retryable=False,
                                  message="网页签到配置不完整，请点「编辑网站」重新配置")

        cred = dict(credential or {})
        fields = dict(cred.get("fields") or {})
        username = str(fields.get("username") or fields.get("account_name") or "").strip()
        password = str(cred.get("token") or account.token() or "")
        if not use_sim and (not username or not password):
            return CheckinOutcome(
                "skipped",
                message="缺少网站账号或密码：请点「配置凭据」填写该网站的登录账号和密码",
            )

        if use_sim:
            steps = [{"id": "login", "simulated": True}]
            if claim:
                steps.append({"id": "checkin", "simulated": True})
            return CheckinOutcome(
                "success",
                message="网页登录成功" if not claim else "网页签到成功",
                simulated=True,
                response={"simulated": True, "site_url": str(web.get("site_url") or "")},
                steps=steps,
            )

        rules = web.get("rules") if isinstance(web.get("rules"), dict) else {}
        already_kws = rules.get("already_keywords") or []
        failed_kws = rules.get("failed_keywords") or []
        success_kws = rules.get("success_keywords") or []

        d = (target_date or date.today()).isoformat()
        mapping = build_mapping(account, password, d, {})
        mapping["username"] = username
        mapping["password"] = password
        jar = http.cookiejar.CookieJar()
        steps_log: List[Dict[str, Any]] = []

        # ---- 1) 登录：拿 Cookie 会话 ----
        method, url, headers, data = self._prepare(web["login"], account, mapping)
        status, raw = self._send(method, url, headers, data, jar)
        login_msg = _extract_message(raw)
        steps_log.append({"id": "login", "http_status": status, "response": _safe_response(raw)})
        if not 200 <= status < 300:
            hint = "，请检查账号或密码是否正确" if status in (401, 403) else ""
            text = f"登录失败（HTTP {status}）{hint}"
            text = _with_msg(text, login_msg)
            return CheckinOutcome("failed", message=text, response=_safe_response(raw),
                                  steps=steps_log, retryable=status >= 500)
        hit = _hit_keyword((raw or "").lower(), failed_kws)
        if hit:
            return CheckinOutcome(
                "failed", retryable=False,
                message=_with_msg(f"登录失败（命中失败关键词「{hit}」）", login_msg),
                response=_safe_response(raw), steps=steps_log,
            )
        if not claim:
            return CheckinOutcome(
                "success", message=_with_msg("登录成功", login_msg),
                response=_safe_response(raw), steps=steps_log,
            )

        # ---- 2) 签到：沿用同一 CookieJar ----
        method, url, headers, data = self._prepare(web["checkin"], account, mapping)
        status2, raw2 = self._send(method, url, headers, data, jar)
        msg2 = _extract_message(raw2)
        steps_log.append({"id": "checkin", "http_status": status2, "response": _safe_response(raw2)})
        if not 200 <= status2 < 300:
            hint = "（登录状态可能已失效）" if status2 in (401, 403) else ""
            text = _with_msg(f"签到失败（HTTP {status2}）{hint}", msg2)
            return CheckinOutcome("failed", message=text, response=_safe_response(raw2),
                                  steps=steps_log, retryable=status2 >= 500)
        low = (raw2 or "").lower()
        hit = _hit_keyword(low, already_kws)
        if hit:
            return CheckinOutcome(
                "already",
                message=_with_msg("今日已签到", msg2),
                response=_safe_response(raw2), steps=steps_log,
            )
        hit = _hit_keyword(low, failed_kws)
        if hit:
            return CheckinOutcome(
                "failed", retryable=False,
                message=_with_msg(f"签到失败（命中失败关键词「{hit}」）", msg2),
                response=_safe_response(raw2), steps=steps_log,
            )
        if success_kws and not _hit_keyword(low, success_kws):
            return CheckinOutcome(
                "failed", retryable=False,
                message=("签到响应未命中成功关键词，请点「编辑网站」调整判定关键词："
                         + (msg2 or (raw2 or "")[:120])),
                response=_safe_response(raw2), steps=steps_log,
            )
        return CheckinOutcome(
            "success", message=_with_msg("签到成功", msg2),
            response=_safe_response(raw2), steps=steps_log,
        )

    # ---------- 内部 ----------
    def _prepare(self, req: Dict[str, Any], account: Account,
                 mapping: Dict[str, Any]) -> Tuple[str, str, Dict[str, str], Optional[bytes]]:
        method = str(req.get("method") or "POST").upper()
        url = str(apply_placeholders(req.get("url") or "", account, "", "", mapping=mapping)).strip()
        if not url:
            raise RuntimeError("接口地址为空，请点「编辑网站」重新配置")
        headers: Dict[str, str] = {}
        for k, v in (req.get("headers") or {}).items():
            key = str(k).strip()
            if not key or key.lower() in FORBIDDEN_HEADERS:
                continue
            val = str(apply_placeholders(str(v), account, "", "", mapping=mapping))
            if val.strip():
                headers[key] = val

        fmt = str(req.get("body_format") or "none").lower()
        body_tpl = req.get("body")
        body_obj = (apply_placeholders(body_tpl, account, "", "", mapping=mapping)
                    if body_tpl is not None else None)
        data: Optional[bytes] = None
        if fmt == "form":
            if not any(k.lower() == "content-type" for k in headers):
                headers["Content-Type"] = "application/x-www-form-urlencoded"
            if isinstance(body_obj, dict):
                data = urllib.parse.urlencode(body_obj).encode("utf-8")
            elif body_obj is None:
                data = b""
            else:
                data = str(body_obj).encode("utf-8")
        elif fmt == "json":
            if not any(k.lower() == "content-type" for k in headers):
                headers["Content-Type"] = "application/json"
            if body_obj is not None:
                data = json.dumps(body_obj, ensure_ascii=False).encode("utf-8")
        elif fmt == "raw":
            if body_obj is not None:
                data = (body_obj.encode("utf-8") if isinstance(body_obj, str)
                        else json.dumps(body_obj, ensure_ascii=False).encode("utf-8"))
        if data is None and method in ("POST", "PUT", "PATCH"):
            data = b""
        return method, url, headers, data

    def _send(self, method: str, url: str, headers: Dict[str, str],
              data: Optional[bytes], jar: http.cookiejar.CookieJar) -> Tuple[int, str]:
        try:
            return self.cookie_http_fn(method, url, headers, data, self.timeout, jar)
        except OSError as exc:
            raise RuntimeError("网络连接失败，请检查网络后重试") from exc
