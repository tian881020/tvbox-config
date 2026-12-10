#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
戏剧多多（站点真名：戏曲多多）—— OK影视 / FongMi 通用爬虫
严格按「模板3.py / base.spider」结构编写。

把用户给的两份材料合成并修正：
  1) 戏曲多多.json : TVBox 自定义采集规则（分类 / 搜索 / 直链规则）
  2) 戏剧多多.py   : 别人按该规则改写的旧式源

============ 本次修正（都是「能显示但播不了 / 显示不对」的坑）============
  * 旧式 class Spider(object) + 各方法返回 json.dumps 字符串
    -> 改为继承 base.spider.Spider、返回 dict（模板3 规范，能不能播的关键）。
  * init() 不再返回分类 JSON；分类交给 homeContent，另加 homeVideoContent。
  * playerContent 零网络请求，只拆 "$"；直链在详情阶段就已是现成 mp4。
  * 【核心】分集信息内嵌进 vod_id（zlib + base64），不再只存实例内存缓存：
    实测站点没有「按 id 取详情」接口（12 种 type 全空），旧版一旦壳重启 /
    清缓存 / 换设备，多集戏曲就只剩一集。内嵌后任何情况都有完整选集。
  * 所有 http:// 直链与图片升级为 https://（实测 200 可用），规避 Android 9+
    默认禁止明文导致封面不显示、视频加载失败。
  * filters 改成模板规范 {tid:[{key,name,value:[{n,v}]}]}，排序筛选真正可用。
  * 卡片 style 用竖版 3:4 (ratio 0.75) -> 手机一行 3 个（即「三行显示」），
    与上一版羊羊影视 / 模板3 保持一致；改顶部 CARD_STYLE 即可全局切换。
  * 选集名自动精简：去掉冗长主标题前缀，只留「1-5集」这类短名。

接口（实测）：
  分类 type=getcollabellist&collid={cateId}&label={label}&pg={pg}&ps=30   pg 从 0 开始
  搜索 type=ddsearch&keyword={wd}&pg={pg}&ps=30&album=true&allbz=true&origin=true
  返回 {list:[...], hasmore:0/1}；ddurl / m3u8url 为 mp4 直链，episodes[] 为分集
"""
import re
import json
import zlib
import base64
from urllib.parse import quote

import requests
from requests.adapters import HTTPAdapter
requests.packages.urllib3.disable_warnings()
try:
    from requests.packages.urllib3.util.retry import Retry
    _HAS_RETRY = True
except Exception:
    _HAS_RETRY = False

# 核心：继承内置 base.spider.Spider（真实环境生效；本地自测时退化为 object）
try:
    from base.spider import Spider as _BaseSpider
except Exception:
    _BaseSpider = object


# ============================ 常量 ============================
SITE = "https://main.xiquduoduo.com"
API = SITE + "/bama/service/s.php"
UA = "okhttp/3.12.6"
PS = 30

# 卡片显示样式（决定「一行显示几个」）
#   ratio 0.75 = 直式 3:4 竖版海报 -> 手机一行 3 个  ★当前
#   ratio 1.33 = 横式 4:3 宽卡     -> 手机一行 2 个（旧模板默认值）
# 想换布局只改这一行，全站列表同步生效。
CARD_STYLE = {"type": "rect", "ratio": 0.75}

HOME_ROWS = 3
HOME_COLS = 3

LABELS = ["默认", "最新", "高清", "全本"]

CATS = [
    ("花鼓戏", "80000084"), ("黄梅戏", "80000018"), ("京剧", "80000013"),
    ("老电影", "80000221"), ("小品相声", "80000083"), ("儿歌多多", "80000069"),
    ("越剧", "80000086"), ("车载歌曲", "80000214"), ("采茶戏", "80000103"),
    ("豫剧", "80000017"), ("晋剧", "80000020"), ("经典歌曲", "80000219"),
    ("祁剧", "80000100"), ("桂剧", "80000102"), ("民间小调", "80000224"),
    ("二人转", "80000014"), ("河南坠子", "80000023"), ("评剧", "80000091"),
    ("歌仔戏", "80000087"), ("曲剧", "80000022"), ("湘剧", "80000096"),
    ("川剧", "80000088"), ("秦腔", "80000019"), ("婺剧", "80000216"),
    ("大平调", "80000217"), ("越调", "80000218"), ("莲花落", "80000136"),
    ("淮剧", "80000095"), ("赣剧", "80000099"), ("春晚戏曲", "80000015"),
    ("昆曲", "80000090"), ("锡剧", "80000097"), ("二人台", "80000021"),
    ("上党梆子", "80000025"), ("河北梆子", "80000027"), ("眉户戏", "80000110"),
    ("扬剧", "80000048"), ("皮影戏", "80000092"), ("绍兴莲花落", "80000137"),
    ("北路梆子", "80000024"), ("泗州戏", "80000220"), ("楚剧", "80000098"),
    ("庐剧", "80000101"), ("蒲剧", "80000093"), ("潮剧", "80000026"),
    ("评书", "80000223"), ("沪剧", "80000089"), ("粤剧", "80000085"),
    ("莆仙戏", "80000215"), ("琼剧", "80000104"), ("藏剧", "80000112"),
    ("布袋戏", "80000114"), ("吕剧", "80000094"), ("闽剧", "80000105"),
    ("黔剧", "80000106"), ("滇剧", "80000107"), ("新疆曲子戏", "80000108"),
    ("陇剧", "80000109"), ("漫瀚剧", "80000113"),
]

# 模块级缓存：仅作为 vod_id 解码失败时的兜底，不作为唯一数据来源
_CACHE = {}


# ============================ 工具函数 ============================
def _https(u):
    """http -> https（实测同域 200），规避 Android 明文限制"""
    u = str(u or "").strip().replace("\\/", "/")
    if u.startswith("http://"):
        return "https://" + u[7:]
    if u.startswith("//"):
        return "https:" + u
    return u


def _short_ep(name, title, idx):
    """把冗长的分集名精简成「1-5集 / 第N集」这类短名"""
    name = str(name or "").strip()
    title = str(title or "").strip()
    m = re.search(r"(\d+\s*[-~至—]\s*\d+\s*集|第\s*\d+\s*集|\d+\s*集)", name)
    if m:
        return m.group(1).replace(" ", "")
    for pre in (title, re.sub(r"[（(].*?[)）]", "", title)):
        if pre and name.startswith(pre) and len(name) > len(pre):
            name = name[len(pre):].strip(" 　-_:：")
            break
    return (name[:18] or ("第%d集" % (idx + 1)))


def _slim(it):
    """精简条目：只留详情/播放必需的字段，压缩后内嵌进 vod_id"""
    eps = []
    for e in (it.get("episodes") or []):
        if not isinstance(e, dict):
            continue
        u = _https(e.get("ddurl") or e.get("m3u8url") or "")
        if u:
            eps.append([str(e.get("name") or ""), u])
    return {
        "i": str(it.get("id") or ""),
        "n": str(it.get("name") or ""),
        "p": _https(it.get("pic")),
        "u": _https(it.get("ddurl") or it.get("m3u8url") or ""),
        "d": str(it.get("createdate") or ""),
        "a": str(it.get("artist") or ""),
        "up": str((it.get("uploader") or {}).get("name") or "") if isinstance(it.get("uploader"), dict) else "",
        "en": str(it.get("episodes_name") or ""),
        "e": eps,
    }


def _pack(it):
    """把整条数据（含分集）压进 vod_id，彻底不依赖内存缓存。
    形如: 10479046@Z<base64>   —— @Z 为压缩标记，base64 为 urlsafe 字符集，不含 @ $ #。"""
    s = _slim(it)
    raw = json.dumps(s, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    enc = base64.urlsafe_b64encode(zlib.compress(raw, 9)).decode("ascii")
    vid = "%s@Z%s" % (s["i"], enc)
    _CACHE[s["i"]] = s          # 顺手留一份兜底
    return vid


def _unpack(vid):
    """从 vod_id 还原条目；兼容旧版 id@@直链 与纯数字 id"""
    vid = str(vid or "")
    if "@Z" in vid:
        i, _, enc = vid.partition("@Z")
        try:
            raw = zlib.decompress(base64.urlsafe_b64decode(enc))
            s = json.loads(raw.decode("utf-8"))
            if isinstance(s, dict):
                return s
        except Exception:
            pass
        return _CACHE.get(i) or {"i": i, "n": "", "p": "", "u": "", "d": "", "a": "", "up": "", "en": "", "e": []}
    if "@@" in vid:                       # 兼容旧版缓存的 id@@直链
        i, _, u = vid.partition("@@")
        s = _CACHE.get(i) or {"i": i, "n": "", "p": "", "u": "", "d": "", "a": "", "up": "", "en": "", "e": []}
        s = dict(s)
        s["u"] = _https(u)
        return s
    return _CACHE.get(vid) or {}


def _remarks(s):
    if s.get("en"):
        return s["en"]
    n = len(s.get("e") or [])
    if n > 1:
        return "全%d集" % n
    return (s.get("d") or "")[:10] or "HD"


def _item(s, vid):
    return {
        "vod_id": vid,
        "vod_name": s.get("n") or "",
        "vod_pic": _https(s.get("p")),
        "vod_year": (s.get("d") or "")[:4],
        "vod_area": "大陆",
        "vod_remarks": _remarks(s),
        "vod_actor": s.get("a") or "",
        "vod_director": s.get("up") or "",
        "vod_content": s.get("n") or "",
        "style": dict(CARD_STYLE),
    }


# ============================ Spider 主类 ============================
class Spider(_BaseSpider):

    # ---------- 基础配置 ----------
    def getName(self):
        return "戏剧多多"

    def init(self, extend=""):
        try:
            super().init(extend)
        except Exception:
            pass
        self.site_url = SITE
        self.headers = {"User-Agent": UA, "Accept": "*/*"}
        self.sess = requests.Session()
        if _HAS_RETRY:
            adapter = HTTPAdapter(max_retries=Retry(
                total=2, backoff_factor=0.3, status_forcelist=[500, 502, 503, 504]))
            self.sess.mount("https://", adapter)
            self.sess.mount("http://", adapter)
        self.page_size = PS
        self.total = 9999
        self.last_plain = []
        cfg = {}
        try:
            if isinstance(extend, dict):
                cfg = extend
            elif isinstance(extend, str) and extend.strip():
                t = extend.strip()
                if t.startswith("{"):
                    cfg = json.loads(t)
                elif t.startswith("http"):
                    cfg = {"api": t}
                else:
                    cfg = dict(x.split("=", 1) for x in t.split("&") if "=" in x)
            if isinstance(cfg, dict) and cfg.get("api"):
                self.api_url = str(cfg["api"]).strip()
            else:
                self.api_url = API
        except Exception:
            self.api_url = API
        try:
            self.home_rows = max(1, min(6, int(cfg.get("rows", HOME_ROWS))))
            self.home_cols = max(1, min(8, int(cfg.get("cols", HOME_COLS))))
        except Exception:
            self.home_rows, self.home_cols = HOME_ROWS, HOME_COLS

    # ---------- 通用请求（模板3 的 fetch）----------
    def fetch(self, url, params=None, timeout=15):
        try:
            return self.sess.get(url, params=params, headers=self.headers,
                                 timeout=timeout, verify=False)
        except Exception:
            return None

    def api(self, params, timeout=15):
        """请求站点接口，返回 dict"""
        for i in range(2):
            r = self.fetch(self.api_url, params, timeout)
            if r is None or r.status_code != 200:
                continue
            try:
                return r.json()
            except Exception:
                try:
                    return json.loads(r.text.strip())
                except Exception:
                    return {}
        return {}

    def _list(self, params):
        """统一把接口返回转成 (卡片列表, hasmore)"""
        d = self.api(params)
        out = []
        for it in (d.get("list") or []):
            if not isinstance(it, dict):
                continue
            s = _slim(it)
            if not s["u"] and not s["e"]:
                continue
            out.append(_item(s, _pack(it)))
        return out, str(d.get("hasmore", "0")) in ("1", "true", "True")

    # ---------- 首页分类 ----------
    def homeContent(self, filter=True):
        filters = {}
        for name, tid in CATS:
            filters[tid] = [{
                "key": "label", "name": "排序",
                "value": [{"n": lab, "v": lab} for lab in LABELS],
            }]
        # 顶层 style 双保险：有些壳只认全局，有些只认单卡
        return {"class": [{"type_name": n, "type_id": i} for n, i in CATS],
                "filters": filters, "style": dict(CARD_STYLE)}

    def homeVideoContent(self):
        """首页推荐：3 行 x 3 列 = 9 张，按 id 去重"""
        need = getattr(self, "home_rows", HOME_ROWS) * getattr(self, "home_cols", HOME_COLS)
        out, seen = [], set()
        for name, tid in CATS:
            if len(out) >= need:
                break
            d = self.api({"type": "getcollabellist", "collid": tid,
                          "label": "默认", "pg": 0, "ps": PS}, timeout=10)
            picked = 0
            for it in (d.get("list") or []):
                if not isinstance(it, dict):
                    continue
                s = _slim(it)
                if not s["u"] and not s["e"]:
                    continue
                k = s["i"] or s["n"]
                if k in seen:
                    continue
                seen.add(k)
                out.append(_item(s, _pack(it)))
                picked += 1
                if picked >= getattr(self, "home_cols", HOME_COLS) or len(out) >= need:
                    break
        return {"list": out[:need], "style": dict(CARD_STYLE)}

    # ---------- 分类列表 ----------
    def categoryContent(self, tid, pg, filter=True, extend=None):
        pg = int(pg) if str(pg).isdigit() else 1
        ext = extend if isinstance(extend, dict) else {}
        label = ext.get("label") or "默认"
        if label not in LABELS:
            label = "默认"
        # 壳传 1 基，站点接口 pg 从 0 开始
        lst, hasmore = self._list({
            "type": "getcollabellist", "collid": tid, "label": label,
            "pg": max(0, pg - 1), "ps": PS,
        })
        return {
            "list": lst,
            "page": pg,
            "pagecount": pg + 1 if hasmore and lst else pg,
            "limit": PS,
            "total": pg * PS + len(lst) if hasmore else (pg - 1) * PS + len(lst),
        }

    # ---------- 详情（零网络请求，数据全在 vod_id 里）----------
    def detailContent(self, ids):
        vid = str(ids[0]) if ids else ""
        s = _unpack(vid)
        if not s:
            return {"list": []}
        play = []
        for idx, pair in enumerate(s.get("e") or []):
            nm, u = pair[0], pair[1]
            if u:
                play.append("%s$%s" % (_short_ep(nm, s.get("n"), idx), u))
        if not play and s.get("u"):
            play.append("正片$%s" % s["u"])
        info = _item(s, vid)
        info["vod_play_from"] = "戏剧多多"
        info["vod_play_url"] = "#".join(play)
        self.last_plain = [p.split("$", 1)[1] for p in play if "$" in p]
        return {"list": [info]}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick=False, pg="1"):
        pg = int(pg) if str(pg).isdigit() else 1
        lst, hasmore = self._list({
            "type": "ddsearch", "keyword": key or "",
            "pg": max(0, pg - 1), "ps": PS,
            "album": "true", "allbz": "true", "origin": "true",
        })
        return {
            "list": lst, "page": pg,
            "pagecount": pg + 1 if hasmore and lst else pg,
            "limit": PS,
            "total": pg * PS + len(lst) if hasmore else (pg - 1) * PS + len(lst),
        }

    # ---------- 播放（严格按模板3：零网络请求）----------
    def playerContent(self, flag, id, vipFlags=False):
        u = str(id).split("$")[-1].strip()
        if not u.startswith(("http://", "https://")):
            pool = getattr(self, "last_plain", []) or []
            u = pool[0] if pool else ""
        return {"parse": 0, "url": u, "header": self.headers}

    # 直播：本源无直播，保留空实现避免壳调用报方法缺失
    def liveContent(self, url=""):
        return {"lives": [], "epg": "", "logo": ""}

    def destroy(self):
        try:
            self.sess.close()
        except Exception:
            pass

    def close(self):
        self.destroy()


# ============================ 本地自测（壳内不会执行）============================
if __name__ == "__main__":
    sp = Spider()
    sp.init()
    print("接口:", sp.api_url)
    h = sp.homeContent()
    print("分类:", len(h["class"]), "| style:", h["style"],
          "| filters:", len(h["filters"]))
    hv = sp.homeVideoContent()
    print("首页:", len(hv["list"]), "张 = %d 行 x %d 列" % (sp.home_rows, sp.home_cols),
          "| style:", hv.get("style"))

    cat = sp.categoryContent("80000084", 1, True, {"label": "默认"})
    print("分类页:", len(cat["list"]), "pagecount:", cat["pagecount"],
          "| 首条:", cat["list"][0]["vod_name"][:22] if cat["list"] else "无")
    print("筛选(高清):", len(sp.categoryContent("80000084", 1, True, {"label": "高清"})["list"]), "张")

    # 找一个多集合集验证分集还原
    multi = None
    for x in cat["list"]:
        d = sp.detailContent([x["vod_id"]])["list"][0]
        if d["vod_play_url"].count("#") >= 1:
            multi = (x, d)
            break
    if multi:
        x, d = multi
        eps = [p.split("$")[0] for p in d["vod_play_url"].split("#")]
        print("多集详情:", x["vod_name"][:20], "| 选集:", eps[:6], "共", len(eps), "集")
        vid_test = x["vod_id"]
    else:
        vid_test = cat["list"][0]["vod_id"]
        d = sp.detailContent([vid_test])["list"][0]
        print("单集详情:", d["vod_name"][:20], "|", d["vod_play_url"][:90])

    # 模拟壳重启：清空模块级缓存后仍能拿到完整分集
    _CACHE.clear()
    sp2 = Spider()
    sp2.init()
    d2 = sp2.detailContent([vid_test])["list"][0]
    print("清缓存后详情:", d2["vod_name"][:20], "| 集数:",
          d2["vod_play_url"].count("#") + 1)

    sea = sp.searchContent("孟丽君")
    print("搜索:", len(sea["list"]), "张 | 首条:",
          sea["list"][0]["vod_name"][:22] if sea["list"] else "无")

    first = d2["vod_play_url"].split("#")[0]
    out = sp2.playerContent("", first)
    print("播放:", (out.get("url") or "空(失败)")[:95], "| parse:", out["parse"])
