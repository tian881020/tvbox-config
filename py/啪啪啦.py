# -*- coding: utf-8 -*-
# 啪啪啦（papalah.com）源，OK影视/Py影视 type=3
# 播放地址在详情页混淆数组里：片段按序重组 -> decodeURIComponent -> 去掉随机后缀标记
import html as _html
import json
import re
import urllib.parse
import urllib.request

try:
    import requests
except Exception:
    requests = None

try:
    from base.spider import Spider as _Base
except Exception:
    class _Base(object):
        pass

BAD = re.compile(r"萝莉|幼女|未成年|少女|学生妹|loli|teen", re.I)


class Spider(_Base):
    HOST = "https://www.papalah.com"
    UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36")
    # tid: 最新/热门/排行榜/人气收藏为特殊页，其余为 tag 名
    CLASSES = [("最新", "最新"), ("热门", "热门"), ("排行榜", "排行榜"),
               ("人气收藏", "人气收藏"), ("自拍", "自拍"), ("做愛", "做爱"),
               ("台灣", "台湾"), ("內射", "内射"), ("顏射", "颜射"),
               ("熟女", "熟女"), ("人妻", "人妻"), ("OL", "OL"),
               ("女朋友", "女朋友"), ("長腿", "长腿"), ("大奶", "大奶"),
               ("明星", "明星"), ("老師", "老师"), ("同事", "同事")]
    SPECIAL = {"最新": "/", "热门": "/hot", "排行榜": "/top", "人气收藏": "/favorite"}

    def __init__(self):
        try:
            super().__init__()
        except Exception:
            pass
        self.host = self.HOST
        self._sess = requests.Session() if requests else None

    def init(self, extend=""):
        if extend and isinstance(extend, str) and extend.startswith("http"):
            self.host = extend.rstrip("/")
        return None

    def getName(self):
        return "啪啪啦"

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or ""))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    def getDependence(self):
        return []

    def localProxy(self, param):
        return [404, "text/plain", b"", {}]

    def action(self, action=""):
        return ""

    def _get(self, path, allow404=False):
        url = path if path.startswith("http") else self.host + path
        headers = {"User-Agent": self.UA, "Accept-Language": "zh-CN,zh;q=0.9",
                   "Referer": self.host + "/"}
        last = None
        for _ in range(2):
            try:
                if self._sess is not None:
                    r = self._sess.get(url, headers=headers, timeout=15, verify=False)
                    # 搜索页返回 404 状态但页面体有结果卡片
                    if r.status_code == 200 or (allow404 and len(r.content) > 2000):
                        return _html.unescape(r.content.decode("utf-8", "ignore"))
                    last = Exception("HTTP %s" % r.status_code)
                else:
                    req = urllib.request.Request(url, headers=headers)
                    with urllib.request.urlopen(req, timeout=15) as resp:
                        return _html.unescape(resp.read().decode("utf-8", "ignore"))
            except Exception as e:
                last = e
        raise last

    def _cards(self, text):
        out, seen = [], set()
        pat = re.compile(
            r'href="(v/\d+/[^"]+)"[^>]*title="([^"]*)"[^>]*>'
            r'(?:.*?data-thumb="([^"]*)")?', re.S)
        for href, name, pic in pat.findall(text):
            if href in seen or BAD.search(name):
                continue
            seen.add(href)
            out.append({"vod_id": href, "vod_name": name.strip(),
                        "vod_pic": pic or "", "vod_remarks": ""})
        return out

    def homeContent(self, filter=None):
        classes = [{"type_id": k, "type_name": v} for k, v in self.CLASSES]
        lst = []
        try:
            lst = self._cards(self._get("/"))
        except Exception:
            pass
        return {"class": classes, "filters": {}, "list": lst}

    def homeVideoContent(self):
        return {"list": []}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        tid = str(tid)
        pg = int(pg or 1)
        if tid in self.SPECIAL:
            path = self.SPECIAL[tid]
        else:
            path = "/tag/" + urllib.parse.quote(tid)
        if pg > 1:
            path += "?page=%d" % pg
        lst = self._cards(self._get(path))
        return {"list": lst, "page": pg, "pagecount": pg + 1 if lst else pg,
                "limit": len(lst), "total": 999999}

    def _detail_path(self, ids):
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ""
        else:
            vid = str(ids or "")
        vid = vid.strip().lstrip("/")
        if vid.startswith("http"):
            vid = urllib.parse.urlparse(vid).path.lstrip("/")
        return "/" + vid

    def detailContent(self, ids):
        path = self._detail_path(ids)
        text = self._get(path)
        m = re.search(r'property="og:title" content="([^"]*)"', text) or \
            re.search(r"<title>(.*?)</title>", text, re.S)
        name = re.split(r"[-_|]", m.group(1))[0].strip() if m else path
        p = re.search(r'property="og:image" content="([^"]*)"', text) or \
            re.search(r'poster="([^"]+)"', text)
        vod = {"vod_id": path.lstrip("/"), "vod_name": name,
               "vod_pic": p.group(1) if p else "",
               "vod_play_from": "在线播放",
               "vod_play_url": "播放$" + path,
               "vod_content": "", "vod_remarks": ""}
        return {"list": [vod]}

    def searchContent(self, key, quick=False, pg="1"):
        pg = int(pg or 1)
        path = "/search/" + urllib.parse.quote(str(key))
        if pg > 1:
            path += "?page=%d" % pg
        try:
            lst = self._cards(self._get(path, allow404=True))
        except Exception:
            lst = []
        return {"list": lst, "page": pg, "pagecount": pg + 1 if lst else pg,
                "limit": len(lst), "total": 999999}

    def _decode_play(self, text):
        # const _xxxx = ["片段",...]; const _yyyy = [序,...];
        # 拼接顺序: frag[order.indexOf(i)]，再 decodeURIComponent 并去掉 _xxxxxx 标记
        m = re.search(r"const\s+(_\w+)\s*=\s*(\[.*?\]);\s*const\s+(_\w+)\s*=\s*(\[.*?\]);",
                      text, re.S)
        if not m:
            return ""
        try:
            frags = json.loads(m.group(2))
            order = json.loads(m.group(4))
            joined = "".join(frags[order.index(i)] for i in range(len(order)))
            url = urllib.parse.unquote(joined)
            url = re.sub(r"_[0-9a-f]{6}(?=\.|$)", "", url)
            url = re.sub(r"_[0-9a-f]{6}", "", url)
            return url
        except Exception:
            return ""

    def playerContent(self, flag, ids, vipFlags=None):
        if isinstance(ids, (list, tuple)):
            url = str(ids[0]) if ids else ""
        else:
            url = str(ids or "")
        if re.search(r"\.(m3u8|mp4)(\?|$)", url):
            return {"parse": 0, "jx": 0, "url": url,
                    "header": {"User-Agent": self.UA, "Referer": self.host + "/"}}
        text = self._get(self._detail_path(url))
        play = self._decode_play(text)
        if not play or not play.startswith("http"):
            mm = re.findall(r'https?://[^\s"\'<>\\]+\.(?:m3u8|mp4)[^\s"\'<>\\]*',
                            text.replace("\\/", "/"))
            mm = [u for u in mm if "banner" not in u]
            play = mm[0] if mm else ""
        return {"parse": 0 if play else 1, "jx": 0, "url": play,
                "header": {"User-Agent": self.UA, "Referer": self.host + "/"}}
