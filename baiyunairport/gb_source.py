#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
广州白云机场官方航班动态（到达）数据源
接口: POST https://www.gbiac.net/byairport-flight/flight/list
凭证: 官网前端内嵌 RSA 私钥 -> data/gbiac_key.pem, 签名 SHA256withRSA
无积分消耗, 单次可拉全天(day=-1 昨日 / 0 今日 / 1 明日)
"""
import json, time, uuid, base64, os, csv, datetime
import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "..", "data")
OUT = os.path.join(DATA, "out")
RAWDIR = os.path.join(DATA, "raw_gb")
KEYFILE = os.path.join(DATA, "gbiac_key.pem")
TZ = datetime.timezone(datetime.timedelta(hours=8))
URL = "/byairport-flight/flight/list"
PAGE_SIZE = 200

# GitHub Actions: 从 repository secret 注入 PEM；本地开发才回退到 data/gbiac_key.pem。
_key_pem = os.environ.get("GBIAC_PRIVATE_KEY")
if _key_pem:
    KEY = serialization.load_pem_private_key(_key_pem.encode("utf-8"), None)
else:
    with open(KEYFILE, "rb") as _kf:
        KEY = serialization.load_pem_private_key(_kf.read(), None)

CARGO_MODELS = ("B77F", "B76F", "B74F", "B75F", "B73F", "A30F", "A33F", "A32F", "A31F", "IL76", "AN12", "AN26", "A124",
                "747F", "777F", "77F", "76F", "75F", "73F", "33F", "30F", "MD11")
CARGO_AIRLINES = ("FEDEX", "UPS", "DHL", "CARGO", "FREIGHT", "EXPRESS", "顺丰", "邮政", "圆通", "货运", "SF")
CARGO_PREFIX = ("FX", "5X", "CK", "8Y", "YG", "CF", "CV", "RU", "K4", "5Y", "KD", "GI")

COLS = ["日期", "方向", "航班号", "航司", "起降机场", "起降机场名", "计划起飞", "实际起飞",
        "计划到达", "实际到达", "状态", "航站楼", "机型", "飞机类型", "共享航班"]

AIRLINE_CACHE = os.path.join(DATA, "airline_names.json")


def _load_airline_cache():
    if os.path.exists(AIRLINE_CACHE):
        try:
            with open(AIRLINE_CACHE, encoding="utf-8") as f:
                j = json.load(f)
            if isinstance(j, dict) and isinstance(j.get("names"), dict):
                return j
        except Exception:
            pass
    return {"names": {}, "ts": 0}


def refresh_airlines(max_age=3 * 86400):
    """航司二字码 -> 中文名。缓存 3 天，过期时拉官方 airline/list 刷新。"""
    c = _load_airline_cache()
    names = dict(c["names"])
    if names and time.time() - int(c.get("ts") or 0) < max_age:
        return names
    global URL
    old = URL
    try:
        URL = "/byairport-flight/airline/list"
        d = call({}) or {}
        for a in d.get("list") or []:
            code = (a.get("airlineCode") or "").strip().upper()
            cn = (a.get("nameCn") or "").strip()
            if code and cn:
                names[code] = cn
        if names:
            with open(AIRLINE_CACHE, "w", encoding="utf-8") as f:
                json.dump({"names": names, "ts": int(time.time())}, f, ensure_ascii=False)
    except Exception:
        pass
    finally:
        URL = old
    return names


def airline_of(r, names):
    """优先用记录自带中文名；缺失时按航司二字码，再按航班号前缀反查。"""
    cn = (r.get("airlineCn") or "").strip()
    if cn:
        return cn
    code = (r.get("airline") or "").strip().upper()
    if code and code in names:
        return names[code]
    fno = (r.get("flightNo") or "").strip().upper()
    best = ""
    for c in names:
        if c and fno.startswith(c) and len(c) > len(best):
            best = c
    return names.get(best, "") if best else ""


def share_of(r):
    """代码共享伙伴航班号；明日视图无该字段，留空不臆造。"""
    own = (r.get("flightNo") or "").strip().upper()
    parts = []
    for s in r.get("shareFlight") or []:
        if isinstance(s, str):
            p = s.strip().upper()
            if p and p != own:
                parts.append(p)
    if not parts and r.get("isShare") == 1:
        for c in r.get("carouselFLights") or []:
            p = (c or {}).get("flightNo", "").strip().upper() if isinstance(c, dict) else ""
            if p and p != own:
                parts.append(p)
    return "、".join(sorted(set(parts)))


def canon(d):
    if d is None:
        return ""
    return json.dumps({k: d[k] for k in sorted(d) if d[k] is not None},
                      ensure_ascii=False, separators=(",", ":"))


def call(body, retries=3):
    for i in range(retries):
        try:
            ts = int(time.time() * 1000)
            nonce = str(uuid.uuid4())
            msg = "Timestamp&%d&%s&%s&%s" % (ts, URL, nonce, canon(body))
            sig = KEY.sign(msg.encode(), padding.PKCS1v15(), hashes.SHA256())
            h = {"Signature": base64.b64encode(sig).decode(), "Timestamp": str(ts),
                 "Nonce": nonce, "Content-Type": "application/json;charset=utf-8",
                 "locale": "zh_CN", "Referer": "https://www.gbiac.net/flight/arr",
                 "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                               "AppleWebKit/537.36 Chrome/120 Safari/537.36"}
            r = requests.post("https://www.gbiac.net" + URL, json=body, headers=h, timeout=25)
            j = r.json()
            # 接口说明样例为 code=0；旧版脚本按字符串 "200" 判断。
            # 两种成功码均兼容，实际返回结构由独立测试 workflow 记录。
            if str(j.get("code")) in ("0", "200"):
                return j.get("data") or {}
            print("[官方接口] HTTP %s, response code=%r, message=%r" %
                  (r.status_code, j.get("code"), j.get("message") or j.get("msg")))
        except Exception:
            pass
        time.sleep(2 + i * 2)
    return None


WEATHER_PATH = "/byairport-cms/weather/queryTodayWeather"


def signed_get(path, params=None, retries=2):
    """CMS 类 GET 接口：签名串末尾放查询参数的紧凑 JSON，无参时放空串（不是 {}）。"""
    payload = canon(params) if params else ""
    for i in range(retries):
        try:
            ts = int(time.time() * 1000)
            nonce = str(uuid.uuid4())
            msg = "Timestamp&%d&%s&%s&%s" % (ts, path, nonce, payload)
            sig = KEY.sign(msg.encode(), padding.PKCS1v15(), hashes.SHA256())
            h = {"Signature": base64.b64encode(sig).decode(), "Timestamp": str(ts),
                 "Nonce": nonce, "locale": "zh_CN",
                 "Referer": "https://www.gbiac.net/",
                 "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                               "AppleWebKit/537.36 Chrome/120 Safari/537.36"}
            r = requests.get("https://www.gbiac.net" + path, params=params, headers=h, timeout=25)
            j = r.json()
            if str(j.get("code")) == "200":
                return j.get("data") or {}
        except Exception:
            pass
        time.sleep(1 + i * 2)
    return None


def save_weather(today):
    """机场天气（CAN），写入 data/out/weather_<today>.json；失败则保留前一版缓存。"""
    d = signed_get(WEATHER_PATH, {"code": "CAN"})
    if not d:
        print("  [天气] 官方天气接口获取失败，沿用缓存")
        return None
    p = os.path.join(OUT, "weather_%s.json" % today)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    print("  [天气] %s %s %s~%s℃ 能见度%skm" % (d.get("fxDate"), d.get("textDay"),
          d.get("tempMin"), d.get("tempMax"), d.get("vis")))
    return d


def fetch_day(day, page_size=PAGE_SIZE, aircraft_type="1"):
    out, page, total = [], 1, None
    while True:
        d = call({"keyword": "", "type": aircraft_type, "terminal": "", "day": day,
                  "depOrArr": "2", "pageNum": page, "pageSize": page_size})
        if d is None:
            raise RuntimeError("官方接口 day=%s type=%s 第 %d 页请求失败" % (day, aircraft_type, page))
        lst = d.get("list") or []
        if total is None:
            total = d.get("total") or 0
        out.extend(lst)
        if len(lst) < page_size or len(out) >= total or page > 20:
            break
        page += 1
        time.sleep(0.5)
    return out, total


def hhmm(s):
    if not s or len(s) < 16:
        return ""
    return s[11:16]


def plane_type(model, airline, fno, is_cargo=False):
    if is_cargo:          # 官方"货机"视图(type=2)直接给出的记录, 优先采信
        return "货机"
    raw_model = (model or "").upper()
    m = "".join(c for c in raw_model if c.isalnum())
    if any(c in m for c in CARGO_MODELS):
        return "货机"
    # 机型以 F 结尾(全货机常见写法, 如 7673S2F), 但排除空客 ACF 构型
    if m.endswith("F") and not m.endswith("ACF") and len(m) <= 10:
        return "货机"
    a = (airline or "").upper()
    if any(k in a for k in CARGO_AIRLINES):
        return "货机"
    if len(fno) >= 2 and fno[:2] in CARGO_PREFIX:
        return "货机"
    if model or airline or fno:
        return "客机"
    return "其他"


def run_arr_only(today=None):
    """抓昨日/今日/明日到港, 生成主表与昨日实际表, 返回统计字典"""
    if today is None:
        today = datetime.datetime.now(TZ).strftime("%Y-%m-%d")
    dt = datetime.datetime.strptime(today, "%Y-%m-%d")
    yest = (dt - datetime.timedelta(days=1)).strftime("%Y-%m-%d")
    tom = (dt + datetime.timedelta(days=1)).strftime("%Y-%m-%d")

    os.makedirs(OUT, exist_ok=True)
    os.makedirs(RAWDIR, exist_ok=True)

    save_weather(today)

    raw = {}
    totals = {}
    for tag, day in (("-1", -1), ("0", 0), ("1", 1)):
        lst, total = fetch_day(day)
        raw[tag] = lst
        totals[tag] = total
        print("  day=%d total=%s got=%d" % (day, total, len(lst)))
    # 官方大屏的"货机"是独立视图(type=2), type=1 只有客机, 必须另抓一遍再合并
    rawc = {}
    for tag, day in (("-1", -1), ("0", 0), ("1", 1)):
        lstc, totalc = fetch_day(day, aircraft_type="2")
        for r in lstc:
            r["_cargo"] = True
        rawc[tag] = lstc
        print("  [货机] day=%d total=%s got=%d" % (day, totalc, len(lstc)))
    for tag in raw:
        merged, seen = [], set()
        key = lambda r: (r.get("flightNo"), (r.get("arriTimePlan") or "")[:16], r.get("orgCity"))
        for r in list(rawc.get(tag) or []) + list(raw[tag]):
            k = key(r)
            if k in seen:
                continue
            seen.add(k)
            merged.append(r)
        raw[tag] = merged
    # 与当日已有快照合并: 大屏只向前滚动, 早班落地后会滚出窗口, 故历史快照需累积保留
    snap = os.path.join(RAWDIR, "gb_%s.json" % today)
    if os.path.exists(snap):
        try:
            old = json.load(open(snap, encoding="utf-8"))
        except Exception:
            old = {}
        for tag in raw:
            key = lambda r: (r.get("flightNo"), (r.get("arriTimePlan") or "")[:16],
                             r.get("orgCity"))
            merged = list(raw[tag])
            idx = {key(r): r for r in merged}
            for r in old.get(tag) or []:
                k = key(r)
                if k not in idx:
                    idx[k] = r
                    merged.append(r)
                elif r.get("_cargo") and not idx[k].get("_cargo"):
                    # 官方货机视图(type=2)可能暂时返回空(如深夜窗口将空), 已确认过的货机标记不许丢
                    idx[k]["_cargo"] = True
            raw[tag] = merged
            totals[tag] = max(totals.get(tag) or 0, len(merged))
        print("  合并历史快照: " + " ".join("%s=%d" % (t, len(raw[t])) for t in raw))
    json.dump(raw, open(snap, "w"), ensure_ascii=False)

    # 历史快照: day=1 视图含"次日全天到港", 前一日快照即可覆盖今日凌晨已滚出的班次
    pool = list(raw["0"]) + list(raw["1"])
    index = {(r.get("flightNo"), r.get("arriTimePlan"), r.get("orgCity")): r for r in pool}
    seen = set(index)
    # day=-1 视图里也有"次日凌晨到达"的跨夜班(货机尤其常见), 到达日期落在今日/明日的需并入
    night = 0
    for r in raw["-1"]:
        if (r.get("arriTimePlan") or "")[:10] not in (today, tom):
            continue
        k = (r.get("flightNo"), r.get("arriTimePlan"), r.get("orgCity"))
        if k in seen:
            if r.get("_cargo") and not index[k].get("_cargo"):
                index[k]["_cargo"] = True
            continue
        seen.add(k)
        pool.append(r)
        index[k] = r
        night += 1
    if night:
        print("  昨日视图补入跨夜到达 %d 条" % night)
    extra = 0
    srcs = []
    for f in sorted(os.listdir(RAWDIR)):
        if f.startswith("gb_") and f.endswith(".json") and f[3:13] < today:
            srcs.append(os.path.join(RAWDIR, f))
    pf = os.path.join(DATA, "probe", "gb_%s.json" % yest)
    if os.path.exists(pf):
        srcs.append(pf)
    for f in srcs:
        try:
            d = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        for tag in d:
            for r in d[tag] or []:
                if (r.get("arriTimePlan") or "")[:10] not in (today, tom):
                    continue
                k = (r.get("flightNo"), r.get("arriTimePlan"), r.get("orgCity"))
                if k in seen:
                    if r.get("_cargo") and not index[k].get("_cargo"):
                        index[k]["_cargo"] = True
                    continue
                seen.add(k)
                pool.append(r)
                index[k] = r
                extra += 1
    if extra:
        print("  历史快照补入 %d 条(覆盖今日凌晨等已滚出窗口的班次)" % extra)

    # 按"到达日期"归属, 跨夜航班算到达当日到港
    rows = [r for r in pool if (r.get("arriTimePlan") or "")[:10] in (today, tom)]
    # 兜底去重: 同一航班号+计划到达+起降机场只留一条(取最新抓到的状态)
    uniq, ukeys = [], set()
    for r in rows:
        k = (r.get("flightNo"), r.get("arriTimePlan"), r.get("orgCity"))
        if k in ukeys:
            continue
        ukeys.add(k)
        uniq.append(r)
    rows = uniq

    # 航司名称字典：官方 airline/list + 已抓记录反查（明日视图 airline/airlineCn 均为空）
    names = refresh_airlines()
    for r in pool:
        code = (r.get("airline") or "").strip().upper()
        cn = (r.get("airlineCn") or "").strip()
        if code and cn:
            names.setdefault(code, cn)

    p1 = os.path.join(OUT, "白云机场航班_%s.csv" % today)
    with open(p1, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        for r in sorted(rows, key=lambda x: ((x.get("arriTimePlan") or "")[:10], hhmm(x.get("arriTimePlan")))):
            model = (r.get("planeModle") or "").strip()
            al = airline_of(r, names)
            fno = (r.get("flightNo") or "").strip()
            adate = (r.get("arriTimePlan") or r.get("flightDate") or "")[:10]
            # 明日到港航班不可能有实际到达/实际起飞，官方 day=1 视图里的 Act 实为预估值，一律留空
            tomorrow_row = adate == tom
            cancelled = "取消" in (r.get("flightStatusCn") or "")
            w.writerow({
                "日期": adate,
                "方向": "到港",
                "航班号": fno,
                "航司": al,
                "起降机场": r.get("orgCity"),
                "起降机场名": (r.get("orgCityCn") or "").strip(),
                "计划起飞": hhmm(r.get("setoffTimePlan")),
                "实际起飞": "" if (tomorrow_row or cancelled) else hhmm(r.get("setoffTimeAct")),
                "计划到达": hhmm(r.get("arriTimePlan")),
                "实际到达": "" if (tomorrow_row or cancelled) else hhmm(r.get("arriTimeAct")),
                "状态": (r.get("flightStatusCn") or "").strip(),
                "航站楼": (r.get("arrTerminal") or "").strip(),
                "机型": model,
                "飞机类型": plane_type(model, al, fno, bool(r.get("_cargo"))),
                "共享航班": share_of(r),
            })

    act = []
    for r in raw["-1"]:
        if r.get("flightDate") != yest or not r.get("arriTimeAct"):
            continue
        if "取消" in (r.get("flightStatusCn") or ""):
            continue
        act.append({"航班号": (r.get("flightNo") or "").strip(),
                    "机型": (r.get("planeModle") or "").strip(),
                    "航司": airline_of(r, names),
                    "实际到达": hhmm(r.get("arriTimeAct"))})
    act.sort(key=lambda x: x["实际到达"])
    p2 = os.path.join(OUT, "白云机场到港实际_%s.csv" % yest)
    with open(p2, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["航班号", "机型", "航司", "实际到达"])
        w.writeheader()
        w.writerows(act)

    t_rows = [r for r in rows if (r.get("arriTimePlan") or "")[:10] == today]
    m_rows = [r for r in rows if (r.get("arriTimePlan") or "")[:10] == tom]
    stat = {
        "date": today, "today": len(t_rows), "tomorrow": len(m_rows),
        "today_cancelled": sum(1 for r in t_rows if "取消" in (r.get("flightStatusCn") or "")),
        "today_model": sum(1 for r in t_rows if (r.get("planeModle") or "").strip()),
        "tomorrow_cancelled": sum(1 for r in m_rows if "取消" in (r.get("flightStatusCn") or "")),
        "today_cargo": sum(1 for r in t_rows if r.get("_cargo")),
        "tomorrow_cargo": sum(1 for r in m_rows if r.get("_cargo")),
        "tomorrow_last": max([hhmm(r.get("arriTimePlan")) for r in m_rows
                              if hhmm(r.get("arriTimePlan"))] or [""]),
        "yesterday_planned": sum(1 for r in raw["-1"] if r.get("flightDate") == yest),
        "yesterday_actual": len(act),
        "yesterday_model": sum(1 for r in act if r["机型"]),
        "main_csv": p1, "actual_csv": p2,
    }
    print(json.dumps(stat, ensure_ascii=False))
    return stat


if __name__ == "__main__":
    run_arr_only()
