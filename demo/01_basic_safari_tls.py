"""Demo 01: 零改动替换 requests + 检查 Safari TLS / HTTP/2 指纹。

运行方式:
    python3 demo/01_basic_safari_tls.py
"""

import liutls as requests


def main() -> None:
    print(f"liutls version: {requests.__version__}")

    # 1. 顶层快捷函数，与标准 requests 用法完全一致
    resp = requests.get(
        "https://tls.peet.ws/api/all",
        impersonate="safari_26_macos",
        timeout=(5.0, 15.0),
    )
    resp.raise_for_status()

    print("\n=== 连接与协议诊断 ===")
    print("Status Code :", resp.status_code, resp.reason)
    print("HTTP Version:", resp.http_version)
    print("TLS Info    :", resp.tls_info)
    print("Elapsed     :", resp.elapsed)

    data = resp.json()
    tls = data.get("tls", {})
    http2 = data.get("http2", {})

    print("\n=== 远端实测 Safari 指纹 (tls.peet.ws) ===")
    print("JA3 Hash :", tls.get("ja3_hash"))
    print("JA4      :", tls.get("ja4"))
    print("JA4_r    :", tls.get("ja4_r"))
    print("Akamai H2:", http2.get("akamai_fingerprint"))


if __name__ == "__main__":
    main()
