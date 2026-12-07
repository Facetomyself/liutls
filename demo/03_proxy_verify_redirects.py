"""Demo 03: 常用工程配置 —— 代理、证书校验、重定向、请求头原位融合与 Cookie。

运行方式:
    python3 demo/03_proxy_verify_redirects.py
"""

import os
import liutls
from liutls import exceptions


def main() -> None:
    # 1. 请求头原位融合 + 传 None 剔除默认头 + Cookie 持久化
    with liutls.Session(
        impersonate="safari_26_macos",
        verify=True,         # True=内置根证书; False=跳过校验; "/path/to/ca.pem"=自定义 CA
        trust_env=False,     # 忽略系统环境变量代理（HTTP_PROXY / HTTPS_PROXY）
        timeout=(5.0, 15.0),
    ) as s:
        s.cookies.set("demo_cookie", "hello_liutls", domain="httpbin.org")

        r = s.get(
            "https://httpbin.org/headers",
            headers={
                "Accept-Language": "zh-CN,zh-Hans;q=0.9",  # 原位替换，不破坏 Safari 头序
                "X-Custom-Token": "demo-123",              # 插入标准浏览器头之后、cookie 之前
                "Sec-Fetch-Site": None,                    # 显式剔除默认头
            },
        )
        r.raise_for_status()
        print("服务端收到的请求头:", list(r.json().get("headers", {}).keys()))

        # 2. 禁止重定向检查 Location
        r_no_redir = s.get("https://httpbin.org/redirect/1", allow_redirects=False)
        print(
            "禁止重定向:",
            r_no_redir.status_code,
            "is_redirect=",
            r_no_redir.is_redirect,
            "location=",
            r_no_redir.headers.get("location"),
        )

        # 3. HTTP 代理零 UDP 泄漏守卫演示（HTTP 代理下强制 h3_only 会立即拦截抛 ProxyError）
        try:
            s.get(
                "https://httpbin.org/ip",
                proxies={"https": "http://127.0.0.1:8080"},
                http_version="h3_only",
            )
        except exceptions.ProxyError as exc:
            print("HTTP 代理零泄漏守卫触发 ProxyError:", exc)

    # 4. 可选：如果设置了环境变量 DEMO_PROXY（如 socks5h://127.0.0.1:1080），演示走代理请求
    demo_proxy = os.environ.get("DEMO_PROXY")
    if demo_proxy:
        with liutls.Session(
            proxy=demo_proxy,  # 支持 http://, https://, socks5://, socks5h://
            verify=False,      # 演示跳过证书校验（仅限受信任抓包/测试环境）
            timeout=(5.0, 15.0),
        ) as s:
            resp = s.get("https://httpbin.org/ip")
            print("通过代理获取 IP:", resp.json())


if __name__ == "__main__":
    main()
