"""自定义网页签到（web 平台）测试：cURL 解析、配置校验、适配器、管理接口与 Web API。"""
from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from unittest import mock

from checkin import manage
from checkin.adapters.registry import AdapterRegistry
from checkin.adapters.web_site import (
    WebConfigError,
    WebSiteAdapter,
    normalize_web_config,
)
from checkin.config import load_config, sample_config
from checkin.curlparse import CurlParseError, parse_curl
from checkin.executor import Executor
from checkin.models import Account, DailyTask, RunStatus
from checkin.notifier import Notifier
from checkin.quota import query_quotas
from checkin.storage import Storage
from checkin.web import WebState, create_server

ROOT = Path(__file__).resolve().parents[1]

LOGIN_CURL = (
    "curl 'https://example.com/api/login' -H 'content-type: application/json' "
    "--data-raw '{\"username\":\"alice\",\"password\":\"s3cret\"}' --compressed"
)
CHECKIN_CURL = (
    "curl 'https://example.com/api/sign' -X POST -H 'content-type: application/json' "
    "-b 'sid=old-session' --data-raw '{\"action\":\"sign\"}'"
)


def make_web_payload(**overrides):
    payload = {
        "site_url": "https://example.com",
        "site_name": "示例站点",
        "login_curl": LOGIN_CURL,
        "username_field": "username",
        "password_field": "password",
        "checkin_curl": CHECKIN_CURL,
    }
    payload.update(overrides)
    return payload


class FakeCookieHttp:
    """记录请求并共用 CookieJar（模拟登录后会话 Cookie 自动带到签到请求）。"""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.jar_ids = set()

    def __call__(self, method, url, headers, body, timeout, cookie_jar):
        self.calls.append({"method": method, "url": url, "headers": dict(headers),
                           "body": body, "cookie_jar": cookie_jar})
        self.jar_ids.add(id(cookie_jar))
        payload = self.responses[min(len(self.calls) - 1, len(self.responses) - 1)]
        if isinstance(payload, tuple):
            return payload[0], payload[1] if isinstance(payload[1], str) else json.dumps(payload[1])
        return 200, json.dumps(payload, ensure_ascii=False)


class CurlParseTests(unittest.TestCase):
    def test_parse_bash_json_curl(self):
        parsed = parse_curl(LOGIN_CURL)
        self.assertEqual(parsed["method"], "POST")
        self.assertEqual(parsed["url"], "https://example.com/api/login")
        self.assertEqual(parsed["body_format"], "json")
        self.assertEqual(parsed["body"], {"username": "alice", "password": "s3cret"})
        self.assertEqual(parsed["body_fields"], ["username", "password"])
        self.assertEqual(parsed["username_field"], "username")
        self.assertEqual(parsed["password_field"], "password")

    def test_parse_cmd_caret_style(self):
        cmd = (
            "curl ^\"https://example.com/api/login^\" ^\n"
            "  -H ^\"content-type: application/json^\" ^\n"
            "  --data-raw ^\"^{^\\\"username^\\\":^\\\"alice^\\\",^\\\"password^\\\":^\\\"secret^\\\"^}^\" ^\n"
            "  --compressed"
        )
        parsed = parse_curl(cmd)
        self.assertEqual(parsed["body"], {"username": "alice", "password": "secret"})
        self.assertEqual(parsed["username_field"], "username")
        self.assertEqual(parsed["password_field"], "password")

    def test_parse_form_curl_and_cookie_stripped(self):
        curl = ("curl https://example.com/api/login "
                "-H 'Content-Type: application/x-www-form-urlencoded' "
                "-b 'sid=abc' --data-raw 'user=alice&pass=secret&remember=1'")
        parsed = parse_curl(curl)
        self.assertEqual(parsed["body_format"], "form")
        self.assertEqual(parsed["body"], {"user": "alice", "pass": "secret", "remember": "1"})
        self.assertEqual((parsed["username_field"], parsed["password_field"]), ("user", "pass"))
        self.assertNotIn("Cookie", parsed["headers"])
        self.assertTrue(any("Cookie" in w for w in parsed["warnings"]))

    def test_parse_get_and_errors(self):
        parsed = parse_curl("curl 'https://example.com/checkin' -H 'accept: */*'")
        self.assertEqual(parsed["method"], "GET")
        self.assertEqual(parsed["body_format"], "none")
        self.assertEqual(parsed["body_fields"], [])
        with self.assertRaises(CurlParseError):
            parse_curl("")
        with self.assertRaises(CurlParseError):
            parse_curl("curl -H 'a: b'")
        empty_body = parse_curl("curl 'https://example.com/api/sign' -X POST --data-raw ''")
        self.assertEqual(empty_body["method"], "POST")
        self.assertEqual(empty_body["url"], "https://example.com/api/sign")
        self.assertIn(empty_body["body_format"], ("raw", "form"))


class NormalizeConfigTests(unittest.TestCase):
    def test_normalize_replaces_credentials_and_strips_cookie(self):
        cfg = normalize_web_config(make_web_payload())
        login = cfg["login"]
        self.assertEqual(login["body"], {"username": "${username}", "password": "${password}"})
        self.assertEqual(login["username_field"], "username")
        self.assertEqual(login["password_field"], "password")
        self.assertEqual(cfg["checkin"]["body"], {"action": "sign"})
        self.assertNotIn("Cookie", cfg["checkin"]["headers"])
        blob = json.dumps(cfg, ensure_ascii=False)
        self.assertNotIn("s3cret", blob, "配置里不能保存真实密码")
        self.assertEqual(cfg["rules"]["already_keywords"][0], "已签到")
        self.assertIn("错误", cfg["rules"]["failed_keywords"])

    def test_normalize_requires_url_and_curls(self):
        with self.assertRaises(WebConfigError):
            normalize_web_config({"site_url": "not a url", "login_curl": LOGIN_CURL,
                                  "username_field": "username", "password_field": "password",
                                  "checkin_curl": CHECKIN_CURL})
        with self.assertRaises(WebConfigError):
            normalize_web_config(make_web_payload(login_curl=""))
        with self.assertRaises(WebConfigError):
            normalize_web_config(make_web_payload(checkin_curl=""))
        with self.assertRaises(WebConfigError):
            normalize_web_config(make_web_payload(username_field="no_such_field"))
        with self.assertRaises(WebConfigError):
            normalize_web_config(make_web_payload(username_field="username",
                                                  password_field="username"))

    def test_edit_keeps_existing_requests_when_curls_blank(self):
        cfg = normalize_web_config(make_web_payload())
        updated = normalize_web_config(
            {"site_url": "https://example.com/home", "site_name": "新名字",
             "rules": {"already_keywords": ["已签"], "failed_keywords": ["失败"],
                       "success_keywords": []}},
            existing=cfg)
        self.assertEqual(updated["login"]["url"], cfg["login"]["url"])
        self.assertEqual(updated["checkin"]["url"], cfg["checkin"]["url"])
        self.assertEqual(updated["rules"]["already_keywords"], ["已签"])
        self.assertEqual(updated["site_url"], "https://example.com/home")


class WebSiteAdapterTests(unittest.TestCase):
    def setUp(self):
        cfg = normalize_web_config(make_web_payload())
        self.acc = Account(id="web-cn-01", platform="web", version="cn",
                           name="示例站点", metadata={"web": cfg})
        self.cred = {"token": "s3cret", "fields": {"username": "alice"}}

    def test_login_then_checkin_success(self):
        http = FakeCookieHttp([{"code": 0, "msg": "登录成功"},
                               {"code": 0, "msg": "签到成功"}])
        adapter = WebSiteAdapter(cookie_http_fn=http)
        out = adapter.checkin(self.acc, credential=self.cred)
        self.assertEqual(out.status, "success")
        self.assertEqual(len(http.calls), 2)
        self.assertEqual(len(http.jar_ids), 1, "登录与签到必须复用同一个 CookieJar")
        self.assertEqual(http.calls[0]["url"], "https://example.com/api/login")
        self.assertEqual(json.loads(http.calls[0]["body"].decode("utf-8")),
                         {"username": "alice", "password": "s3cret"})
        self.assertEqual(http.calls[1]["url"], "https://example.com/api/sign")
        self.assertEqual(json.loads(http.calls[1]["body"].decode("utf-8")), {"action": "sign"})

    def test_already_keyword(self):
        http = FakeCookieHttp([{"msg": "登录成功"}, {"msg": "今日已签到"}])
        out = WebSiteAdapter(cookie_http_fn=http).checkin(self.acc, credential=self.cred)
        self.assertEqual(out.status, "already")
        self.assertIn("今日已签到", out.message)
        self.assertEqual(len(http.calls), 2)

    def test_login_error_keyword_is_fatal_without_second_call(self):
        http = FakeCookieHttp([{"msg": "密码错误"}])
        out = WebSiteAdapter(cookie_http_fn=http).checkin(self.acc, credential=self.cred)
        self.assertEqual(out.status, "failed")
        self.assertFalse(out.retryable)
        self.assertIn("登录失败", out.message)
        self.assertEqual(len(http.calls), 1)

    def test_login_http_401_is_fatal(self):
        http = FakeCookieHttp([(401, {"msg": "unauthorized"})])
        out = WebSiteAdapter(cookie_http_fn=http).checkin(self.acc, credential=self.cred)
        self.assertEqual(out.status, "failed")
        self.assertFalse(out.retryable)
        self.assertFalse(out.auth_failure, "网页签到不走 token 续期链路")
        self.assertIn("401", out.message)

    def test_checkin_failed_keyword(self):
        http = FakeCookieHttp([{"msg": "登录成功"}, {"msg": "签到失败：系统维护"}])
        out = WebSiteAdapter(cookie_http_fn=http).checkin(self.acc, credential=self.cred)
        self.assertEqual(out.status, "failed")
        self.assertFalse(out.retryable)
        self.assertIn("签到失败", out.message)

    def test_success_keywords_required_when_configured(self):
        cfg = normalize_web_config(make_web_payload(rules={
            "already_keywords": [], "failed_keywords": [],
            "success_keywords": ["签到成功"]}))
        acc = Account(id="web-cn-01", platform="web", version="cn", metadata={"web": cfg})
        http = FakeCookieHttp([{"ok": True}, {"status": "unknown", "msg": "请稍后再试"}])
        out = WebSiteAdapter(cookie_http_fn=http).checkin(acc, credential=self.cred)
        self.assertEqual(out.status, "failed")
        self.assertIn("成功关键词", out.message)

    def test_missing_credentials_is_skipped(self):
        http = FakeCookieHttp([])
        out = WebSiteAdapter(cookie_http_fn=http).checkin(self.acc, credential={"token": "", "fields": {}})
        self.assertEqual(out.status, "skipped")
        self.assertIn("账号或密码", out.message)
        self.assertEqual(len(http.calls), 0)

    def test_simulate_does_not_call_http(self):
        def boom(*args, **kwargs):
            raise AssertionError("模拟模式不应发起真实请求")
        adapter = WebSiteAdapter(cookie_http_fn=boom, simulate=True)
        out = adapter.checkin(self.acc, simulate=True)
        self.assertEqual(out.status, "success")
        self.assertTrue(out.simulated)

    def test_check_status_only_logs_in(self):
        http = FakeCookieHttp([{"msg": "登录成功"}])
        res = WebSiteAdapter(cookie_http_fn=http).check_status(self.acc, credential=self.cred)
        self.assertTrue(res["ok"])
        self.assertEqual(res["health"], "valid")
        self.assertEqual(len(http.calls), 1, "验证只应调用登录接口")

    def test_check_status_bad_password(self):
        http = FakeCookieHttp([{"msg": "密码错误"}])
        res = WebSiteAdapter(cookie_http_fn=http).check_status(self.acc, credential=self.cred)
        self.assertFalse(res["ok"])
        self.assertEqual(res["health"], "auth_dead")


class RegistryAndExecutorTests(unittest.TestCase):
    def test_registry_resolves_web_platform(self):
        registry = AdapterRegistry(ROOT / "contracts")
        self.assertTrue(registry.has("web", "cn"))
        self.assertFalse(registry.has("web", "global"))
        self.assertIsInstance(registry.get("web", "cn"), WebSiteAdapter)
        self.assertIsNone(registry.get("web", "global"))

    def test_full_run_via_executor_and_vault(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            with mock.patch.dict("os.environ", {"CHECKIN_HOME": str(root)}):
                cfg_path = root / "config.json"
                cfg_path.write_text(json.dumps(sample_config(), ensure_ascii=False), encoding="utf-8")
                web_cfg = normalize_web_config(make_web_payload())
                acc_info = manage.add_account(cfg_path, "web", "cn", "", "示例站点",
                                              metadata={"web": web_cfg})
                self.assertEqual(acc_info["id"], "web-cn-01")
                manage.save_credential("web", "cn", "web-cn-01", "s3cret",
                                       {"username": "alice", "account_name": "alice"})
                cfg = load_config(cfg_path)
                acc = next(a for a in cfg["accounts"] if a.id == "web-cn-01")
                self.assertEqual(acc.metadata["web"]["login"]["url"], "https://example.com/api/login")
                self.assertTrue(manage.update_web_account(
                    cfg_path, "web-cn-01", normalize_web_config(
                        {"site_name": "改名", "rules": {"already_keywords": ["已签"],
                                                         "failed_keywords": ["失败"],
                                                         "success_keywords": []}},
                        existing=web_cfg), name="改名"))
                storage = Storage(root / "db.sqlite")
                http = FakeCookieHttp([{"msg": "登录成功"}, {"msg": "签到成功"}])
                registry = AdapterRegistry(ROOT / "contracts", cookie_http_fn=http)
                cfg["notify"] = {"channels": [], "on_failure": False, "on_drift": False}
                cfg["retry"] = {"max_attempts": 1, "backoff_seconds": [0]}
                executor = Executor(cfg, storage, registry, Notifier(cfg["notify"]))
                rec = executor.run_task(DailyTask("web", "cn", "web-cn-01",
                                                  __import__("datetime").date.today()))
                self.assertEqual(rec.status, RunStatus.SUCCESS.value)
                self.assertEqual(rec.message, "签到成功")
                self.assertEqual(len(http.calls), 2)
                storage.close()

    def test_quota_skips_web_neutrally(self):
        acc = Account(id="web-cn-01", platform="web", version="cn")
        info = query_quotas([acc], force=True)[0]
        self.assertTrue(info.no_activity)
        self.assertEqual(info.reason, "暂不提供积分余额查询")
        self.assertFalse(info.ok)


class WebApiTests(unittest.TestCase):
    def _server(self, td: Path, fake_http=None):
        root = Path(td)
        cfg_path = root / "config.json"
        cfg_path.write_text(json.dumps(sample_config(), ensure_ascii=False), encoding="utf-8")
        storage = Storage(root / "db.sqlite")
        cfg = load_config(cfg_path)
        cfg["accounts"] = []
        registry = AdapterRegistry(ROOT / "contracts", cookie_http_fn=fake_http)
        notifier = Notifier({"channels": [], "on_failure": False, "on_drift": False})
        logger = mock.MagicMock()
        executor = Executor(cfg, storage, registry, notifier, logger)
        ctx = {"cfg": cfg, "storage": storage, "registry": registry, "executor": executor,
               "notifier": notifier, "logger": logger, "config_path": str(cfg_path),
               "home": str(root)}
        server = create_server(ctx, host="127.0.0.1", port=0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return server, ctx

    def test_parse_add_credential_verify_and_edit_via_http(self):
        with tempfile.TemporaryDirectory() as td:
            http = FakeCookieHttp([{"msg": "登录成功"}, {"msg": "签到成功"}])
            with mock.patch.dict("os.environ", {"CHECKIN_HOME": td}):
                server, ctx = self._server(Path(td), fake_http=http)
                host, port = server.server_address
                base = f"http://{host}:{port}"

                def post(path, payload):
                    req = urllib.request.Request(
                        base + path, data=json.dumps(payload).encode("utf-8"),
                        headers={"Content-Type": "application/json"}, method="POST")
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        return json.loads(resp.read().decode("utf-8"))

                def get(path):
                    with urllib.request.urlopen(base + path, timeout=5) as resp:
                        return json.loads(resp.read().decode("utf-8"))

                try:
                    parsed = post("/api/curl/parse", {"curl": LOGIN_CURL})
                    self.assertTrue(parsed["ok"])
                    self.assertEqual(parsed["body_fields"], ["username", "password"])
                    self.assertNotIn("s3cret", json.dumps(parsed, ensure_ascii=False),
                                     "解析接口不能把浏览器里的真实密码回传给页面")

                    added = post("/api/account", {
                        "action": "add", "platform": "web", "version": "cn",
                        "name": "示例站点",
                        "web": {
                            "site_url": "https://example.com",
                            "login_curl": LOGIN_CURL,
                            "username_field": "username",
                            "password_field": "password",
                            "checkin_curl": CHECKIN_CURL,
                        },
                    })
                    self.assertTrue(added["ok"])
                    acc_id = added["account"]["id"]
                    self.assertEqual(acc_id, "web-cn-01")

                    # 保存账号密码（密码进保险库，账号进 fields）
                    post("/api/credential", {"action": "save", "platform": "web",
                                             "version": "cn", "id": acc_id,
                                             "token": "s3cret",
                                             "fields": {"username": "alice",
                                                        "account_name": "alice"}})
                    accts = get("/api/accounts")["items"]
                    row = next(a for a in accts if a["id"] == acc_id)
                    self.assertTrue(row["has_credential"])
                    self.assertEqual(row["identity"], "alice")
                    self.assertEqual(row["web"]["site_url"], "https://example.com")
                    self.assertEqual(row["web"]["login"]["username_field"], "username")
                    self.assertNotIn("s3cret", json.dumps(accts, ensure_ascii=False))

                    # 验证：只登录，不签到
                    verify = post("/api/verify", {"platform": "web", "version": "cn", "id": acc_id})
                    self.assertTrue(verify["ok"])
                    self.assertEqual(verify["health"], "valid")
                    self.assertEqual(len(http.calls), 1)

                    # 立即签到：登录 + 签到
                    run = post("/api/run", {"simulate": False, "force": True,
                                            "platform": "web", "version": "cn",
                                            "account_id": acc_id, "no_catchup": True})
                    self.assertTrue(run["ok"])
                    self.assertEqual(run["records"][0]["status"], "success")
                    self.assertEqual(len(http.calls), 3, "验证 1 次 + 签到（登录 + 签到）2 次")

                    # 编辑：只改关键词和网站名称，不重新粘贴 cURL
                    upd = post("/api/account", {
                        "action": "update_web", "platform": "web", "version": "cn",
                        "id": acc_id, "name": "改名后的网站",
                        "web": {"site_url": "https://example.com/home",
                                "site_name": "改名后的网站",
                                "rules": {"already_keywords": ["已签到"],
                                          "failed_keywords": ["失败"],
                                          "success_keywords": []}},
                    })
                    self.assertTrue(upd["ok"])
                    cfg = load_config(Path(td) / "config.json")
                    acc = next(a for a in cfg["accounts"] if a.id == acc_id)
                    web = acc.metadata["web"]
                    self.assertEqual(acc.name, "改名后的网站")
                    self.assertEqual(web["site_url"], "https://example.com/home")
                    self.assertEqual(web["login"]["url"], "https://example.com/api/login")
                    self.assertEqual(web["rules"]["already_keywords"], ["已签到"])
                finally:
                    server.shutdown()
                    server.server_close()
                    ctx["storage"].close()

    def test_add_web_rejects_bad_config(self):
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.dict("os.environ", {"CHECKIN_HOME": td}):
                server, ctx = self._server(Path(td))
                host, port = server.server_address
                try:
                    req = urllib.request.Request(
                        f"http://{host}:{port}/api/account",
                        data=json.dumps({"action": "add", "platform": "web",
                                         "web": {"site_url": "ftp://bad"}}).encode("utf-8"),
                        headers={"Content-Type": "application/json"}, method="POST")
                    with self.assertRaises(urllib.error.HTTPError) as cm:
                        urllib.request.urlopen(req, timeout=5)
                    self.assertEqual(cm.exception.code, 400)
                    body = json.loads(cm.exception.read().decode("utf-8"))
                    self.assertIn("网站地址", body["error"])
                finally:
                    server.shutdown()
                    server.server_close()
                    ctx["storage"].close()

    def test_panel_page_has_web_checkin_entry(self):
        html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        for key in ("添加网页签到", 'value="web"', "web.site", "/api/curl/parse",
                    "showWebSiteEditor", "编辑网站", "网站账号", "网站密码"):
            self.assertIn(key, html)
        script = html.split("<script>")[1].split("</script>")[0]
        self.assertIn("webSiteFieldsHtml", script)
        self.assertIn("update_web", script)


if __name__ == "__main__":
    unittest.main()
