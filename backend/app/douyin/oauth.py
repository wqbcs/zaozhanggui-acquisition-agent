"""Fixed-host Douyin merchant OAuth client.

Wire format follows the published open-platform flow. Passing local tests does
not prove production authorization: readiness additionally requires real
credentials, merchant consent and the transport verification flag.
"""

import json
import urllib.error
import urllib.parse
import urllib.request

from .contracts import DouyinError
from .transport import _NoRedirect

MAX_RESPONSE = 64 * 1024


class DouyinOAuth:
    def __init__(self, client_key, client_secret, *, base="https://open.douyin.com", opener=None, timeout=10.0):
        self.client_key, self.client_secret = client_key, client_secret
        self.base = base.rstrip("/")
        self.timeout = timeout
        self._opener = opener or urllib.request.build_opener(_NoRedirect())

    def authorize_url(self, state, redirect_uri, scope):
        if not state or not redirect_uri or not scope:
            raise DouyinError("OAUTH_CONFIG_INCOMPLETE", "授权参数不完整，请检查回调地址与授权范围")
        query = urllib.parse.urlencode({"client_key": self.client_key, "response_type": "code",
                                        "scope": scope, "redirect_uri": redirect_uri, "state": state})
        return f"{self.base}/platform/oauth/connect/?{query}"

    def exchange(self, code):
        if not code:
            raise DouyinError("OAUTH_DENIED", "授权回调缺少 code，请重新发起授权")
        return self._token({"client_key": self.client_key, "client_secret": self.client_secret,
                            "code": code, "grant_type": "authorization_code"}, "/oauth/access_token/")

    def refresh(self, refresh_token):
        if not refresh_token:
            raise DouyinError("OAUTH_EXPIRED", "商家授权已失效，请重新授权")
        return self._token({"client_key": self.client_key, "grant_type": "refresh_token",
                            "refresh_token": refresh_token}, "/oauth/refresh_token/")

    def _token(self, body, path):
        request = urllib.request.Request(self.base + path, data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"}, method="POST")
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                raw = response.read(MAX_RESPONSE + 1)
                status = response.status
        except urllib.error.HTTPError as exc:
            raw, status = exc.read(MAX_RESPONSE + 1), exc.code
        except (TimeoutError, OSError) as exc:
            raise DouyinError("OAUTH_NETWORK_ERROR", "暂时无法连接抖音授权服务，请稍后重试") from exc
        if len(raw) > MAX_RESPONSE:
            raise DouyinError("OAUTH_INVALID_RESPONSE", "授权服务响应过大")
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise DouyinError("OAUTH_INVALID_RESPONSE", "授权服务返回了无法解析的响应") from exc
        data = payload.get("data") if isinstance(payload, dict) else None
        if status >= 400 or not isinstance(data, dict):
            raise DouyinError("OAUTH_REQUEST_FAILED", "抖音授权服务拒绝了本次请求", code=status)
        code = data.get("error_code", 0)
        if code not in (0, None):
            description = str(data.get("description") or "")[:160]
            raise DouyinError("OAUTH_DENIED", description or "商家未完成授权或授权已被拒绝", code=code)
        token, refresh = data.get("access_token"), data.get("refresh_token")
        expires, refresh_expires = data.get("expires_in"), data.get("refresh_expires_in")
        if not isinstance(token, str) or not token or not isinstance(refresh, str) or not refresh:
            raise DouyinError("OAUTH_INVALID_RESPONSE", "授权结果缺少 access_token 或 refresh_token")
        if type(expires) is not int or expires <= 0:
            raise DouyinError("OAUTH_INVALID_RESPONSE", "授权结果缺少有效期限")
        if refresh_expires is not None and (type(refresh_expires) is not int or refresh_expires <= 0):
            raise DouyinError("OAUTH_INVALID_RESPONSE", "授权结果刷新期限不合法")
        open_id, scope = data.get("open_id"), data.get("scope")
        return {"access_token": token, "refresh_token": refresh, "expires_in": expires,
                "refresh_expires_in": refresh_expires,
                "open_id": open_id if isinstance(open_id, str) and open_id else None,
                "scope": scope if isinstance(scope, str) else ""}