# -*- coding: utf-8 -*-
"""
91PORNY源 porny91.py (在线源写法, 2026-12-17 recon侦查+实测)
实测: 91porny.org SSR(Cloudflare); 栏目 / 首页48卡 /video 91视频 /vod 精选
 /videos 成人电影 /madou 麻豆 /swag, 均 ?page=N 分页24卡; 搜索 /search?keywords=词&page=N;
 /tags 热搜493词(只精选安全词做栏目); 卡片 .colVideoList, 封面 background-image
 (ucloud165 thumb 真图jpeg探活200), 标题 a.title, 时长 .layer;
 详情 /video/view/ /video/viewhd/ /vod/view/ /videos/view/ 内直出签名m3u8或mp4,
 viewhd无直链时走 /video/embed/<id> 取m3u8(实测200), 签名时效播放时现取。
未成年/偷拍/乱伦分类与标题过滤(含0X年/未满18等年龄暗示); 首页快照秒开+后台刷新; 手机规格5s/12s。
"""
import re, json, time, zlib, base64, html, threading
import urllib.parse, urllib.request
try:
    import requests
except Exception:
    requests = None
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass

HOST = "https://91porny.org"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(r"萝莉|少女|学生|乱伦|偷拍|未成年|强奸|迷奸|母子|父女|兄妹|姐弟|幼女|"
                 r"0[0-9]年|1[0-7]岁|未满|初中|高中|校服|teen|loli|underage|incest|"
                 r"hidden|voyeur|rape|stepmom|stepsis|daughter|sister", re.I)
# (type_id, 名称)  path:栏目路径  kw:搜索词栏目
CATS = [("path:/video", "最新"), ("path:/vod", "精选"),
        ("path:/videos", "成人电影"), ("path:/madou", "麻豆"), ("path:/swag", "SWAG"),
        ("kw:国产", "国产"), ("kw:自拍", "自拍"), ("kw:露脸", "露脸"), ("kw:少妇", "少妇"),
        ("kw:熟女", "熟女"), ("kw:人妻", "人妻"), ("kw:阿姨", "阿姨"), ("kw:巨乳", "巨乳"),
        ("kw:黑丝", "黑丝"), ("kw:丝袜", "丝袜"), ("kw:高跟", "高跟"), ("kw:制服", "制服"),
        ("kw:老师", "老师"), ("kw:护士", "护士"), ("kw:空姐", "空姐"), ("kw:秘书", "秘书"),
        ("kw:按摩", "按摩"), ("kw:户外", "户外"), ("kw:车震", "车震"), ("kw:酒店", "酒店"),
        ("kw:情侣", "情侣"), ("kw:女友", "女友"), ("kw:老婆", "老婆"), ("kw:御姐", "御姐"),
        ("kw:网红", "网红"), ("kw:抖音", "抖音"), ("kw:日本", "日本"), ("kw:韩国", "韩国"),
        ("kw:欧美", "欧美"), ("kw:黑人", "黑人"), ("kw:调教", "调教"), ("kw:捆绑", "捆绑"),
        ("kw:足交", "足交"), ("kw:口交", "口交"), ("kw:内射", "内射"), ("kw:潮吹", "潮吹"),
        ("kw:自慰", "自慰"), ("kw:直播", "直播"), ("kw:原创", "原创"), ("kw:高清", "高清")]
SNAP_B64 = "eNq1WFtTG0cW/isUz4mnLzM9M3rLw1Z2q7Y2D9nKPmylUjM9PYGNucQCX5JyFdgIC3OxIMTGRhjbXITAF3GxEQLBn1HPjJ78F7aHkeMtujUIVbZKRQ1fz9H5vj6nzzmtX3vpdSeb7c30/PvX3pE7w+yHfk/80zvsjPRltJv9Hhvq/aInWRl0Bli8FhTHgseV3rtf9KhMhjzJINw7bY5NtTOIfWRlJ/lCo1YLF9/z+m4bywHHGxqVDJu142h3so1J9pbzo2Tx7b+++lp6/6dbGb5cb9RK0ustWGEQPdgOpmclgxasMGgW96KJqiwhgVWUKvN884FMKYEVBuHkKt/YlyOSwAoDsel881gyaMEqDUtnvLQla0hglYbDrcaRTKkFqzwczzeqK7KHBFZpqK5Er4qyhgRWedhZig5XZQ8JrNKQ/xAU5Ui3YFVqjI3zal5OjQRWGAQP1/najnwsElgV6XKNlwpypBNYZVBaahxtygYJrKI0MxXMl2VKCawyyB/y9ceKo30Oq3apvtksyundglWByy3w2hM5cAmsonQ/1zhdkyklsCrSG/v80bQc6QRuE+nypDLS5Umlh9OXqsC1YFXg6vNh7ZUcuARW5tLj5uq+IpfOYZXBk42g+Fo2SGBVHFbLoizKcUhglYfXpfB0TvaQwG2KQK2mLAICVsWhcj/4/akchwRWUZqdDI/nZUoJrPLwYb9RW5c9JLAq0o/WVAYtWGUwmeOVCdkggVUa6m954UjWkMBtWlauomxZuYoy+ZYPgoU3cvIlsErD3CrPL8saElhdjINqTlWMY/ju92Lhen92JBlZxLjRskwGCfGX3erzNKLrxDCoiw2KTcuyoO/68VfG7/9BYb3ENz40t5+1Wmq8NtxP46W+kZHhbEbT+gdHro3S60OjHiTGtdt3ftFG+kYHXA0iYgFkXvvP8I+fLG+wAefGT/Ek1QtABqAMMHs+cY5FtmPq2qbHPAdR12OCtK4Dal9kGj6t8/VysFAOpreSQvLxZCZ4+qwr1iSFNcwYekesmeER3cO+ayIKMQI20uFF1h9P8kmUP55MAR3DrthaqXvcIVsbEQocz9Udj1g69nXLN6RsWJiJE2J3PLr3Mth/GVTLwf6U2OZw+kVUPRJ4WDzpRgEGqQow6UiBjhxgA+ZRh/mGayFEPP2iguD9HJ99EkydBu9mw+knnwvglTddT6EMMhB3ltgWtQ0DY5NAZENqEReyi5Rd91Z0sBvzndkOj582qsfd8AXpfI3O+EIfuQ7yHYRMwmwbGDaUtlgcvubYSVS6JxonXylEc3v8wYtGdbor1jiVtQ47Ym0Bhm1mU0/kNITAMBxEpPJR2wzvvW2lx1gpmFgVt6v4CvDHbeJq3E2bgFTuqLPSxyxRNZDIC8N0bOwYlssk7s2VBb63DAAvzPWEBzvR1F4gWk1xqrn6ns/vd8PdstP3HbTlPuSdM9e+vd33i1Q+HtT44duotBYuV4OxlcbRdDS9mULvZkLPOmeHRFXWINSgpQHTIQhCg/i6SVzRwEwIqOkawNZ9w2QktZhAqxPu30n5kZ8M71WjD7mwVhI1MO42ucUuuFsWwrpLIEQYebbpWB5hrk688whTk14bHmzHHWcMuwPufxmVuJ9fV8JnE6KPh+WD4LdZ8cwru8HSuzBfv7IIqJkUW5bh+i7Api2KrW8zgHwDUE9oM20/RQTMANKJCCQlz2KB7+4m83gyxvOlqbCwf2X6QDNNQKkPLN+zMNYRsRl2LEBdYjHPEsmfnvuoA/rsn1LjOa8p8b6LIeVgg1ceXVpZlPSBrdmQ2Z7BIBLpDwExHUZcn0AbG8iiyCHdNqb/oe9Iu59/Fr444OsTwd7Lxlk5KOaFFECEjKSRfjwZj8/G3hTfKYvnHv5iOyxVgufj/LfxK0u0NEh1FwMGPeRQDwEfAmAhW9dtMZiIIVBPTzC9E4kDksTCHM9tBI8rYobk+YrQl9CPdo/C2pG4T0Rr60Lv+Sx8FH9O86IX84db4oEXXkfvVsRDMzfLC/krKzY1qjPEkO+LFKSe7TKEAAUWAa5PbfGWl6JY9JJOahr7RlJ8tsNPxvibuDQA43Ms68+vLMAQH8RckYeeOEaCMvagATzqIgdh08HiUKUJ0DspbOyv0qEqjkVn8837dV7cEjOdkBGVJpuv5q9MX9ewOEUmdkzECNCpDwl1gOE6um0iH2KWUpeRuMZ0tP93pLq88VxcrqLCTPJrcdfcbURFU/Gw69vEdiiC8YTjGlQUZqb7TlovJ531cvaPi9y/+lt0tt2o1sP7b/jhQRekfYeYSBCkiPom9SkyRS9ntk5MAHUG0wc/aKQOT9mENxRTKsGaDsWlADEY745ISA9DZOgORsK3bYg7jyadi43FYDHOpkZtsVEd62lUHzaXJ1M0/tw/2D96Z3RQjHyxSjo0OMIGR7ItMj9k6Q3GBrN9QwISnAAAn6hBC9yG2NBgG7UIZpB9uUakeQi7LvUdz/ORiQ3RhxnxLcs1xE3IM7Ddgcbp/4tGdKlG2JFGDDTn5pdD10XySKn4Xc83f+/5/Cv+nypA+L1UgJjLMrp+qQRka33s5/4vZQUx3AP/dO7CYQcJZhi9d7+/+1/vvgby"

class Spider(BaseSpider):
    def __init__(self):
        try: super(Spider, self).__init__()
        except Exception: pass
        self.host = HOST
        self.headers = {"User-Agent": UA, "Referer": HOST + "/",
                        "Accept-Language": "zh-CN,zh;q=0.9"}
        self._cache = {}
        self._snap = None
    def getName(self): return "91PORNY"
    def init(self, extend=""):
        if extend and "." in str(extend) and "=" not in str(extend):
            h = str(extend).strip()
            self.host = (h if h.startswith("http") else "https://" + h).rstrip("/")
            self.headers["Referer"] = self.host + "/"
    def isVideoFormat(self, url): return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or "", re.I))
    def manualVideoCheck(self): return False
    def getDependence(self): return []
    def localProxy(self, param): return None
    def action(self, action): return None
    def destroy(self): pass

    def _get(self, path, deadline=None):
        url = path if path.startswith("http") else self.host + path
        hit = self._cache.get(url)
        if hit and time.time() - hit[0] < 300: return hit[1]
        last = None
        for _ in range(2):
            if deadline and time.time() > deadline: break
            try:
                if requests is not None:
                    r = requests.get(url, headers=self.headers, timeout=5)
                    if r.status_code != 200: raise IOError("HTTP %s" % r.status_code)
                    text = r.text
                else:
                    req = urllib.request.Request(url, headers=self.headers)
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        text = resp.read().decode("utf-8", "ignore")
                if len(text) < 2000: raise IOError("页面无内容")
                self._cache[url] = (time.time(), text)
                return text
            except Exception as e:
                last = e
        raise last or IOError("超时")

    def _cards(self, page):
        out, seen = [], set()
        for m in re.finditer(r'class="colVideoList"(.*?)(?=class="colVideoList"|</body>)', page, re.S):
            b = m.group(1)
            a = re.search(r'href="(/video/view(?:hd)?/[^"]+|/vod/view/[^"]+|/videos/view/[^"]+)"', b)
            if not a: continue
            vid = html.unescape(a.group(1))
            if vid in seen: continue
            seen.add(vid)
            t = re.search(r'class="title[^"]*"[^>]*>(.*?)</a>', b, re.S)
            name = re.sub(r"<[^>]+>", "", t.group(1)).strip() if t else vid
            name = html.unescape(name)
            if not name or BAD.search(name): continue
            img = re.search(r"background-image:\s*url\('([^']+)'\)", b)
            pic = img.group(1) if img else ""
            if pic.startswith("//"): pic = "https:" + pic
            dur = re.search(r'class="layer">\s*([^<]+)<', b)
            hd = "高清" if "vip-layer" in b else ""
            rem = " ".join(x for x in [(dur.group(1).strip() if dur else ""), hd] if x)
            out.append({"vod_id": vid, "vod_name": name, "vod_pic": pic,
                        "vod_remarks": rem})
        return out

    def _classes(self):
        return [{"type_id": k, "type_name": v} for k, v in CATS]

    def _snapshot(self):
        if self._snap is None:
            try:
                self._snap = json.loads(zlib.decompress(base64.b64decode(SNAP_B64)).decode())
            except Exception:
                self._snap = {"class": self._classes(), "list": []}
        return self._snap

    def homeContent(self, filter):
        snap = self._snapshot()
        def refresh():
            try: self._get("/")
            except Exception: pass
        threading.Thread(target=refresh, daemon=True).start()
        return {"class": snap.get("class") or self._classes(), "filters": {},
                "list": snap.get("list") or []}

    def homeVideoContent(self):
        try:
            return {"list": self._cards(self._get("/", time.time() + 12))[:24]}
        except Exception:
            return {"list": self._snapshot().get("list") or []}

    def _list_path(self, tid, pg):
        if tid.startswith("kw:"):
            return "/search?keywords=%s&page=%s" % (urllib.parse.quote(tid[3:]), pg)
        path = tid[5:] if tid.startswith("path:") else "/"
        return "%s?page=%s" % (path, pg)

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        try:
            lst = self._cards(self._get(self._list_path(tid, pg), time.time() + 12))
        except Exception as e:
            lst = [{"vod_id": tid, "vod_name": "加载失败: %s" % e, "vod_pic": "",
                    "vod_remarks": "点重试"}]
        return {"list": lst, "page": pg, "pagecount": 999, "limit": 48, "total": 9999}

    def _play_urls(self, page):
        urls = []
        for u in re.findall(r'https?://[^"\'\\ ]+\.(?:m3u8|mp4)(?:\?[^"\'\\ ]*)?', page):
            u = html.unescape(u)
            if u not in urls: urls.append(u)
        return urls

    def detailContent(self, ids):
        vid = ids[0] if ids else ""
        try:
            page = self._get(vid, time.time() + 12)
        except Exception as e:
            return {"list": [{"vod_id": vid, "vod_name": "加载失败: %s" % e,
                              "vod_pic": "", "vod_play_from": "91PORNY",
                              "vod_play_url": "重试$%s" % vid}]}
        t = re.search(r'property="og:title" content="([^"]+)"', page)
        name = html.unescape(t.group(1)).split(" - ")[0].strip() if t else vid
        pic = re.search(r'property="og:image" content="([^"]+)"', page)
        rel = [c for c in self._cards(page) if c["vod_id"] != vid][:12]
        play = "正片$%s" % vid
        if rel:
            play += "$$$" + "#".join("%s$%s" % (c["vod_name"][:20], c["vod_id"]) for c in rel)
        return {"list": [{"vod_id": vid, "vod_name": name,
                          "vod_pic": html.unescape(pic.group(1)) if pic else "",
                          "vod_remarks": "", "vod_content": name,
                          "vod_play_from": "91PORNY$$$相关推荐" if rel else "91PORNY",
                          "vod_play_url": play}]}

    def searchContent(self, key, quick, pg="1"):
        if BAD.search(key or ""):
            return {"list": [], "page": 1, "pagecount": 1, "limit": 24, "total": 0}
        pg = int(pg or 1)
        try:
            path = "/search?keywords=%s&page=%s" % (urllib.parse.quote(key), pg)
            lst = self._cards(self._get(path, time.time() + 12))
        except Exception as e:
            lst = [{"vod_id": key, "vod_name": "搜索失败: %s" % e, "vod_pic": "",
                    "vod_remarks": ""}]
        return {"list": lst, "page": pg, "pagecount": 999, "limit": 24, "total": 9999}

    def playerContent(self, flag, id, vipFlags):
        try:
            deadline = time.time() + 12
            page = self._get(id, deadline)
            urls = self._play_urls(page)
            if not urls:
                emb = re.sub(r"/(video|vod)/viewhd?/", r"/\1/embed/", id)
                if emb != id:
                    urls = self._play_urls(self._get(emb, deadline))
            if urls:
                return {"parse": 0, "playUrl": "", "url": urls[0],
                        "header": {"User-Agent": UA, "Referer": self.host + "/"}}
            return {"parse": 1, "playUrl": "", "url": self.host + id,
                    "header": {"User-Agent": UA}}
        except Exception:
            return {"parse": 1, "playUrl": "", "url": self.host + id,
                    "header": {"User-Agent": UA}}
