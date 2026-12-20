#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""盒喵节点 -> Clash 订阅（GitHub Actions 版，纯标准库）"""
import json
import re
import socket
import ssl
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


def fetch_hosts():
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
                    log(f"来源 {base} ({method}) -> {len(hosts)} 条")
                    return hosts
            except Exception as e:
                errs.append(f"{base} {method}: {e}")
    raise SystemExit("所有上游都失败: " + " | ".join(errs[-3:]))


def alive(hp, timeout=8):
    host, _, port = hp.partition(":")
    port = int(port or 443)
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


def name_of(host):
    labels = host.split(".")
    for lab in reversed(labels[:-2] if len(labels) > 2 else labels):
        if lab in CITY:
            return CITY[lab]
    code = labels[-3] if len(labels) >= 3 else labels[0][-6:]
    return code.upper() if code else host.split(".")[0][-6:]


def build(hosts):
    proxies, seen = [], {}
    for hp in hosts:
        host, _, port = hp.partition(":")
        base = name_of(host)
        seen[base] = seen.get(base, 0) + 1
        nm = base if seen[base] == 1 else f"{base}-{seen[base]}"
        proxies.append((nm, host, int(port or 443)))
    names = [p[0] for p in proxies]
    q = lambda xs: "[" + ", ".join(f'"{x}"' for x in xs) + "]"
    L = [
        "# 由 gen.py 自动生成，请勿手改",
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
    return "\n".join(L) + "\n", names


def main():
    out = Path("hako_clash.yaml")
    good = []
    hosts = fetch_hosts()
    for hp in hosts:
        if alive(hp):
            good.append(hp)
            log(f"存活 {hp}")
        else:
            log(f"剔除 {hp}")
    if not good:
        raise SystemExit("没有可用节点，保留上次配置")
    text, names = build(good)
    out.write_text(text, encoding="utf-8")
    log(f"写入 {out}，{len(names)} 个节点: {', '.join(names)}")


if __name__ == "__main__":
    main()
