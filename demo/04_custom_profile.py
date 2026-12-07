"""Demo 04: 切换不同 Safari 预设及使用 SafariProfile.override() 微调指纹。

运行方式:
    python3 demo/04_custom_profile.py
"""

from liutls import (
    Http2Spec,
    Http3Spec,
    SafariPreset,
    SafariProfile,
    Session,
    TlsSpec,
)


def main() -> None:
    presets = [
        SafariPreset.SAFARI_17_5_MACOS,
        SafariPreset.SAFARI_18_4_IOS,
        SafariPreset.SAFARI_26_MACOS,
    ]

    with Session(timeout=(5.0, 15.0)) as s:
        # 1. 单次请求动态切换不同版本的 Safari 预设
        for preset in presets:
            r = s.get("https://tls.peet.ws/api/all", impersonate=preset)
            r.raise_for_status()
            data = r.json()
            print(
                f"[{preset.value}] "
                f"http={r.http_version} "
                f"ja4={data['tls']['ja4']} "
                f"akamai_h2={data['http2']['akamai_fingerprint']}"
            )

        # 2. 基于预设细粒度覆写 TLS / HTTP/2 / HTTP/3 参数
        custom = SafariProfile.from_preset("safari_26_macos").override(
            tls=TlsSpec(
                enable_post_quantum=False,  # 关闭后量子 X25519MLKEM768，仅发送 X25519
                cert_compression=["zlib"],
            ),
            http2=Http2Spec(
                settings=[(2, 0), (3, 100), (4, 2097152), (9, 1)],
                initial_window_update=10420225,
                pseudo_header_order=["method", "scheme", "authority", "path"],
                coalesce_preface=True,
            ),
            http3=Http3Spec(
                initial_max_data=8388608,
                qpack_max_table_capacity=16383,
            ),
        )
        r_custom = s.get("https://tls.peet.ws/api/all", impersonate=custom)
        r_custom.raise_for_status()
        data = r_custom.json()
        print(
            f"[custom non-PQ] "
            f"ja4={data['tls']['ja4']} "
            f"akamai_h2={data['http2']['akamai_fingerprint']}"
        )


if __name__ == "__main__":
    main()
