#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""双上游 -> Clash 订阅（GitHub Actions 版）
上游 1: 盒喵 Hako（HTTPS 代理，会话接口下发）
上游 2: FanVPN（HTTPS 代理，RSA+AES 加密配置）
跑一次就写 hako_clash.yaml，交给 Actions 定时刷新。"""
import base64
import json
import re
import socket
import ssl
import sys
import urllib.parse
import urllib.request
from pathlib import Path

API_PATH = "/chrome/v3"
VER = "1.1.0"
DOH = ["https://223.5.5.5/resolve", "https://223.6.6.6/resolve"]
DOH_DOMAIN = "v1.boxcat.uk"
FALLBACK = ["https://47.106.228.226:2025", "https://110.41.156.114:2025"]
UA = "okhttp/3.12.0"
CITY = {
    "la": "US-LA", "par": "FR-Paris", "tko": "JP-Tokyo",
    "nbg": "DE-Nuremberg", "hel": "FI-Helsinki", "ldn": "UK-London",
    "sgp": "SG-Singapore", "ams": "NL-Amsterdam", "fra": "DE-Frankfurt",
    "sjc": "US-SanJose", "snt": "US-SanJose",
}

# ---- FanVPN ----
FV_URLS = [
    "https://gitlab.com/zhifan999/fq/-/raw/main/config.json",
    "https://d23lye95wfkvbk.cloudfront.net/config.json",
    "https://www.githubip.xyz/config.json",
]
FV_PEM = """-----BEGIN PRIVATE KEY-----
MIIEvgIBADANBgkqhkiG9w0BAQEFAASCBKgwggSkAgEAAoIBAQCUHMdMJFSzOnuO
OIRY3UZcWTXfCexZ15UOXjZB8fvgLxyvTN5gTh+Wo6SNb48ojuIw/p3fltMom3ZW
eyeKD5QB/sL+LgWHs10GrCE73TYwsmhdXUCyZhZX7VK8meqsFBBf7SDTPcJ6lfup
XsFstxQWV9nq2FQAQLSzUVU46KGjADKV7cEwamQ+C+0ix74EfDYvaZohfUtHEMie
MB5xYePJnxPS1qqP4Ftsgco5/hZfscsf9lR4+LSDAj+krNRo2j6Kto030Kxrwymi
7KbfVvlXujYsoh+LlhEXEAxHYUTbllKvcKRWvEiMNkW64+lFMclVIkHs0KjRPrOY
0nfy0iVJAgMBAAECggEAQdrP5HOM84nv0OshMW/lbn89/Dcpz0KTJGnQXx7seqAH
9YvMnm5uDikhq79sHED3oog7guRJbBc/lTE6AeFuUjrH0YN98vnVxXc4aakwhJN2
4vhpIUlR6vN7I5+eH7fmFfjV7QbbV20jkgmvIBsBA/Q40Pox01Dx538k0OJiqBnr
h+jdL99lURPYkG3/mfT3R2pG+vIP2PYydW0pi87f6AK4pxFZnAF82MuGcCM+Byr0
ga8/pSV4wmkU+kezK4P6RfbSi4tuUszvaBWcczAgqEN3yltYwN0v/JSk2oHcBSx4
phJV/RGGGg/IRHt4d0zi3PRfTrx2YI7AEgc1TCVSxwKBgQDMTdr6j64IMtWM45TG
QMcwtZLDutdCpvkVBGtpzdj3DWP2ZYAWQoO1ko1T2IOKkNWIXO3PEmX2fnTvyERk
XPQeiLf085TNnfnzKvCG8DrQwHZqdb2Wt1M2FJkYvxd14CALK2l6yHUEAyNveUoD
VcmtOapYvCndo9d7JpmoiCzelwKBgQC5lwKqyhwLEvbKegMMSZKrL5AsdKbp/r/r
Vovgw2wBhtmj7Gr8bnkS9nAmI3mETCFolxmbDHPK2Yt6D/+LtIcOdalI6Ox93nHx
IV2kPQff5czWa78IiiGPeJYrp/ZBZK33egWJWPAsQsZAms0GXAQ9vSomUUBi8rUT
Lkc03c13HwKBgQCsSqv0yd5WA6ib3ADHADH7HeTbM2H9T5qW4tdCrtnd3mkCja5r
F0TDhwewQdMMs/+fs97I1hcuvI4Y+KbUjJ9CcMHRzOkcTbFQJFIbOdQf3279cLWl
uIxv+wbxG5XJTm03fjDB3vLvo0Xq6DpGfb5KW2sQ0f3scBN0Q6Upv003mQKBgFPk
oG8Fx6F15BtpBiGyzFsXuAtwe9dAsg6246opjJQwGgfQohgT9CUPQ2jqFk8oft2h
mBCPk3Q53KPDwZesdnSh2XE84VKQkF8Y3xSUBhA+99ZhhExe7IbHUtLPLTEoSr+Y
6BHLI15OnQGtOErMo5oo/XmutvVDk3jlLYkHTo6vAoGBAKaT2qIDOStdCrwRbvD1
SF/pcEytM0rQhiJYmBXKeayUsICTxnSdixb42BSRDTL14F6Jzv2GcGRh80Jx1DVL
6Dmv27MEXx3OnCiHmTCHi3CxqKXhOvJGQCbtLLjluP6pAvQCZ7s3KB6/zS4v/fIv
zygLJrETnjWa1iAMPLnIB9lB
-----END PRIVATE KEY-----"""

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def log(m):
    print("[gen] " + m, flush=True)


def opener():
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        urllib.request.HTTPSHandler(context=CTX),
    )


# ---------------- 上游 1: 盒喵 ----------------
def doh_origins():
    out = []
    for srv in DOH:
        try:
            url = f"{srv}?type=16&name={urllib.parse.quote(DOH_DOMAIN)}"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            d = json.loads(opener().open(req, timeout=8).read().decode("utf-8", "replace"))
            for a in d.get("Answer") or []:
                v = str(a.get("data", "")).replace('"', "").strip()
                if v.startswith("http"):
                    out.append(v.rstrip("/"))
        except Exception as e:
            log(f"DoH {srv} 失败: {e}")
    return out


def hako_hosts():
    origins = []
    for o in doh_origins() + FALLBACK:
        o = o.rstrip("/")
        if o not in origins and "*" not in o:
            origins.append(o)
    errs = []
    for base in origins:
        url = f"{base}{API_PATH}/session?version={VER}&lang=zh-CN"
        for method in ("POST", "GET"):
            try:
                h = {"User-Agent": UA}
                body = None
                if method == "POST":
                    h["Content-Type"] = "application/json"
                    body = b'{"tester":{}}'
                req = urllib.request.Request(url, data=body, headers=h, method=method)
                d = json.loads(opener().open(req, timeout=20).read().decode("utf-8"))
                pac = d["session"]["proxy"]["pac"]["value"]["pacScript"]["data"]
                hosts = list(dict.fromkeys(re.findall(r"HTTPS\s+([^;\s\"]+)", pac)))
                if hosts:
                    log(f"盒喵 来源 {base} ({method}) -> {len(hosts)} 条")
                    return hosts
            except Exception as e:
                errs.append(f"{base} {method}: {e}")
    log("盒喵全部失效: " + " | ".join(errs[-2:]))
    return []


def name_of(host):
    labels = host.split(".")
    for lab in reversed(labels[:-2] if len(labels) > 2 else labels):
        if lab in CITY:
            return CITY[lab]
    code = labels[-3] if len(labels) >= 3 else labels[0][-6:]
    return code.upper() if code else host.split(".")[0][-6:]


# ---------------- 上游 2: FanVPN ----------------
def fanvpn_nodes():
    try:
        from cryptography.hazmat.primitives import serialization, hashes
        from cryptography.hazmat.primitives.asymmetric import padding
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    except Exception as e:
        log(f"缺少 cryptography，跳过 FanVPN: {e}")
        return []
    priv = serialization.load_pem_private_key(FV_PEM.encode(), password=None)
    env = None
    for u in FV_URLS:
        try:
            req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
            env = json.loads(opener().open(req, timeout=15).read().decode("utf-8"))
            log(f"FanVPN 配置来源 {u.split('/')[2]}")
            break
        except Exception as e:
            log(f"FanVPN 源失败 {u.split('/')[2]}: {e}")
    if not env:
        return []
    try:
        aes = priv.decrypt(
            base64.b64decode(env["key"]),
            padding.OAEP(mgf=padding.MGF1(hashes.SHA1()), algorithm=hashes.SHA1(), label=None),
        )
        dec = Cipher(algorithms.AES(aes), modes.CBC(base64.b64decode(env["iv"]))).decryptor()
        pt = dec.update(base64.b64decode(env["data"])) + dec.finalize()
        pt = pt[: -pt[-1]]
        cfg = json.loads(pt.decode())
    except Exception as e:
        log(f"FanVPN 解密失败: {e}")
        return []
    out = []
    for n in cfg.get("nodes") or []:
        s, p = n.get("server"), int(n.get("port") or 443)
        if s:
            out.append((n.get("name") or s, s, p))
    log(f"FanVPN -> {len(out)} 条 (v{cfg.get('version')})")
    return out


# ---------------- 探活 ----------------
def alive(host, port=443, timeout=8):
    try:
        ip = socket.gethostbyname(host)
        s = socket.create_connection((ip, port), timeout=timeout)
        t = CTX.wrap_socket(s, server_hostname=host)
        t.settimeout(timeout)
        t.sendall(b"CONNECT www.google.com:443 HTTP/1.1\r\nHost: www.google.com:443\r\n\r\n")
        ok = b"200" in t.recv(200)
        t.close()
        return ok
    except Exception:
        return False


# ---------------- 生成 ----------------
def build(proxies):
    names = [p[0] for p in proxies]
    q = lambda xs: "[" + ", ".join(f'"{x}"' for x in xs) + "]"
    L = [
        "# 自动生成（盒喵 + FanVPN 双上游），请勿手改",
        "mixed-port: 7890",
        "allow-lan: false",
        "mode: rule",
        "log-level: warning",
        "dns:",
        "  enable: true",
        "  nameserver:",
        '    - "223.5.5.5"',
        '    - "119.29.29.29"',
        "  proxy-server-nameserver:",
        '    - "223.5.5.5"',
        '    - "119.29.29.29"',
        "proxies:",
    ]
    for nm, host, port in proxies:
        L += [
            f'  - name: "{nm}"',
            "    type: http",
            f"    server: {host}",
            f"    port: {port}",
            "    tls: true",
        ]
    L += [
        "proxy-groups:",
        '  - name: "节点选择"',
        "    type: select",
        f"    proxies: {q(names)}",
        '  - name: "自动测速"',
        "    type: url-test",
        '    url: "http://cp.cloudflare.com/generate_204"',
        "    interval: 300",
        "    tolerance: 50",
        f"    proxies: {q(names)}",
        "rules:",
        '  - "DOMAIN-SUFFIX,lan,DIRECT"',
        '  - "GEOIP,CN,DIRECT"',
        '  - "MATCH,节点选择"',
    ]
    return "\n".join(L) + "\n"


def main():
    proxies, seen = [], {}

    def add(nm, host, port):
        seen[nm] = seen.get(nm, 0) + 1
        nm2 = nm if seen[nm] == 1 else f"{nm} #{seen[nm]}"
        proxies.append((nm2, host, port))

    for hp in hako_hosts():
        host, _, port = hp.partition(":")
        port = int(port or 443)
        if alive(host, port):
            add(name_of(host), host, port)
            log(f"盒喵 存活 {host}:{port}")
        else:
            log(f"盒喵 剔除 {host}:{port}")

    for nm, host, port in fanvpn_nodes():
        if alive(host, port):
            add("FV-" + nm, host, port)
            log(f"FanVPN 存活 {host}:{port}")
        else:
            log(f"FanVPN 剔除 {host}:{port}")

    if not proxies:
        raise SystemExit("没有可用节点，保留上次配置")
    out = Path("hako_clash.yaml")
    out.write_text(build(proxies), encoding="utf-8")
    log(f"写入 {out}，{len(proxies)} 个节点: {', '.join(p[0] for p in proxies)}")


if __name__ == "__main__":
    main()
