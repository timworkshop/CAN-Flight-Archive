#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""抓取 can-arrivals 页面（timchen8406/can-arrivals）里已整理好的 ZGGG NOTAM。

页面由外部项目每天 08:00 汇总 FAA NOTAM Search 生成，含 NOTAM 编号、中文释义、
北京时间有效期、对到达航班的影响评估与 ICAO 原文，比 Notamify 免费页信息完整。
GitHub Pages 是静态站点，可直接用 HTTP 抓取（无需 Cloudflare 绕过）。

用法: python3 notam_gh.py [YYYY-MM-DD]
输出: data/out/notam_zggg_rt_<date>.json
"""
import html as htmlmod
import json
import os
import re
import subprocess
import sys
from datetime import datetime

import requests

URL = "https://timchen8406.github.io/can-arrivals/"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "out")

TAG_RE = re.compile(r"<[^>]+>")


def txt(s):
    s = re.sub(r"<br\s*/?>", "\n", s or "")
    s = TAG_RE.sub("", s)
    return htmlmod.unescape(s).strip()


def fetch():
    # 优先用 curl（实测 requests 直连本机偶发 Errno 101 网络不可达，curl 稳定 200）
    try:
        p = subprocess.run(["curl", "-sS", "--max-time", "40", "-A", UA, URL],
                           capture_output=True, text=True, timeout=60)
        if p.returncode == 0 and len(p.stdout) > 50000:
            return p.stdout
    except Exception:
        pass
    s = requests.Session()
    s.trust_env = False
    r = s.get(URL, headers={"User-Agent": UA}, timeout=40)
    r.raise_for_status()
    return r.text


def parse(h):
    doc = {}
    m = re.search(r"获取：(\d{4}-\d{2}-\d{2} \d{2}:\d{2})", h)
    doc["upstream_fetched"] = m.group(1) if m else ""
    sumseg = re.search(r'<div class="nt-sum">(.*?)</div>', h, flags=re.S)
    chips = [txt(x) for x in re.findall(r'<span class="nt-chip[^"]*">(.*?)</span>', sumseg.group(1), flags=re.S)] if sumseg else []
    nums = {}
    for c in chips:
        mm = re.search(r"(共|生效中|未来生效|关键类|滑行道|鸟击/鸟情|导航设施|灯光|机坪/机位|障碍物|飞行程序)\s*(\d+)", c)
        if mm:
            nums[mm.group(1)] = int(mm.group(2))
    doc["total"] = nums.get("共")
    doc["active"] = nums.get("生效中")
    doc["future"] = nums.get("未来生效")
    doc["key"] = nums.get("关键类")

    items = []
    for mm in re.finditer(r'<article class="nt-card([^"]*)">(.*?)</article>', h, flags=re.S):
        cls, body = mm.group(1), mm.group(2)
        nid = txt(re.search(r'<span class="nt-id">(.*?)</span>', body, flags=re.S).group(1)) if re.search(r'<span class="nt-id">', body) else ""
        badges = [txt(x) for x in re.findall(r'<span class="nt-b[^"]*">(.*?)</span>', body, flags=re.S)]
        valid = txt(re.search(r'<div class="nt-valid">(.*?)</div>', body, flags=re.S).group(1)) if re.search(r'<div class="nt-valid">', body) else ""
        valid = re.sub(r"^有效期[:：]\s*", "", valid)
        valid = re.sub(r"[（(]北京时间[)）]", "", valid).strip()
        frm, to = "", ""
        pm = re.match(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2})\s*至\s*(\d{4}-\d{2}-\d{2} \d{2}:\d{2})", valid)
        if pm:
            frm, to = pm.group(1), pm.group(2)
        zh = txt(re.search(r'<div class="nt-zh">(.*?)</div>', body, flags=re.S).group(1)) if re.search(r'<div class="nt-zh">', body) else ""
        imp = txt(re.search(r'<div class="nt-imp">(.*?)</div>', body, flags=re.S).group(1)) if re.search(r'<div class="nt-imp">', body) else ""
        imp = re.sub(r"^对到达航班的影响[:：]\s*", "", imp)
        raw = txt(re.search(r'<pre class="nt-pre">(.*?)</pre>', body, flags=re.S).group(1)) if re.search(r'<pre class="nt-pre">', body) else ""
        # 英文原文的 E) 段
        em = re.search(r"E\)\s*(.+)", raw, flags=re.S)
        en = re.sub(r"\s+", " ", em.group(1)).strip() if em else ""
        fut = " fut" in cls or "未来生效" in "".join(badges)
        sev = 2 if "sev-red" in cls else (1 if "sev-orange" in cls else 0)
        items.append({
            "id": nid, "c": badges[0] if badges else "", "s": "未来生效" if fut else "生效中",
            "fut": 1 if fut else 0, "f": frm, "to": to, "zh": zh, "imp": imp,
            "t": en, "raw": raw, "w": sev, "sev": cls.strip(),
        })
    doc["items"] = items
    return doc


def refresh(date=None):
    """抓一次并落盘，返回摘要 dict（供 daily_run 等调用）。"""
    date = date or datetime.now().strftime("%Y-%m-%d")
    try:
        h = fetch()
    except Exception as e:
        return {"ok": False, "error": "fetch failed: %s" % e}
    doc = parse(h)
    if not doc.get("items"):
        return {"ok": False, "error": "parse got 0 items"}
    doc.update({"date": date, "fetched": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "icao": "ZGGG", "source": "FAA NOTAM Search（can-arrivals 汇总）"})
    os.makedirs(OUT, exist_ok=True)
    dst = os.path.join(OUT, f"notam_zggg_rt_{date}.json")
    with open(dst, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    return {"ok": True, "out": dst, "total": doc.get("total"), "active": doc.get("active"),
            "future": doc.get("future"), "key": doc.get("key"),
            "items": len(doc["items"]), "upstream": doc.get("upstream_fetched")}


def main():
    date = sys.argv[1] if len(sys.argv) > 1 else datetime.now().strftime("%Y-%m-%d")
    res = refresh(date)
    print(json.dumps(res, ensure_ascii=False))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
