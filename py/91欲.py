# -*- coding: utf-8 -*-
"""
91yyw / 91zyw 影视 Spider  v2
目标站点：https://f260828.91zyw.sbs/  (备用: https://91yyw.com)
技术栈：Vite SPA + Tailwind，SSR 含 data-config / z-image-loader-url
- 列表：HTML 解析，href="/v/{id}" + img z-image-loader-url
- 详情：SSR HTML data-config 中直接含 m3u8 直链
- 分类：/category?id={tid}&page={pg}
- 搜索：/search?name={key}&page={pg}
- 分页：HTML 末尾 "當前{pg}/{total}頁" -> pagecount=total
- 网络：使用 requests + 代理探测（按 proxy_network.md）
"""
import sys
import os
import re
import json
import urllib.parse

sys.path.append('..')

# ===== 兼容导入 =====
try:
    from base.spider import Spider as _Base
except Exception:
    class _Base:
        pass

try:
    import requests
    HAS_REQ = True
except Exception:
    HAS_REQ = False
    import urllib.request, ssl
    requests = None


class Spider(_Base):

    DOMAINS = [
        "https://f260828.91zyw.sbs",
        "https://91yyw.com",
        "https://www.91yyw.com",
    ]

    def init(self, extend=""):
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 '
                          '(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh-TW;q=0.9,en;q=0.8',
        }
        self.host = ""
        self.classes = []
        self.session = None
        self.proxies = None
        self.ext = {}
        self._init_session(extend)
        self._probe_domain()

    # ===== 代理/会话 =====
    def _init_session(self, extend=""):
        if not HAS_REQ:
            return
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        try:
            if isinstance(extend, str) and extend.strip().startswith("{"):
                self.ext = json.loads(extend)
            elif isinstance(extend, dict):
                self.ext = extend
        except Exception:
            self.ext = {}
        self._probe_proxy()
        if self.proxies:
            self.session.proxies.update(self.proxies)

    def _probe_proxy(self):
        # 1) extend 传入
        p = ""
        if isinstance(self.ext, dict):
            p = self.ext.get("proxy", "")
        if p:
            if not p.startswith("http"):
                p = "http://" + p
            self.proxies = {"http": p, "https": p}
            return
        # 2) 本机端口探测
        for host in ("127.0.0.1", "localhost"):
            for port in ("7890", "7891", "1080", "1087", "10809",
                         "24780", "2333", "6153", "16666", "20170",
                         "9090", "7070"):
                try:
                    t = "http://" + host + ":" + port
                    self.session.get(
                        "http://www.gstatic.com/generate_204",
                        timeout=1, proxies={"http": t, "https": t}, verify=False,
                    )
                    self.proxies = {"http": t, "https": t}
                    return
                except Exception:
                    pass
        # 3) 环境变量
        for k in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy",
                  "ALL_PROXY", "all_proxy", "PROXY", "proxy"):
            v = os.environ.get(k)
            if v:
                if not v.startswith("http"):
                    v = "http://" + v
                self.proxies = {"http": v, "https": v}
                return

    # ===== 通用 GET =====
    def _get(self, url, referer=None, timeout=20):
        full = url if url.startswith("http") else self.host + url
        headers = dict(self.headers)
        headers["Referer"] = referer or (self.host + "/")
        if HAS_REQ and self.session is not None:
            try:
                r = self.session.get(
                    full, headers=headers, timeout=timeout, verify=False,
                    proxies=self.proxies or None,
                )
                r.encoding = r.apparent_encoding or "utf-8"
                return r.text
            except Exception:
                return ""
        # urllib 回退
        import urllib.request, ssl
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        try:
            req = urllib.request.Request(full, headers=headers)
            rsp = urllib.request.urlopen(req, timeout=timeout, context=ctx)
            return rsp.read().decode("utf-8", errors="ignore")
        except Exception:
            return ""

    # ===== 域名探测 =====
    def _probe_domain(self):
        for d in self.DOMAINS:
            html = self._get(d + "/", referer=d + "/", timeout=12)
            if html and "page-scroll" in html and len(html) > 5000 \
                    and "bdorz" not in html.lower():
                self.host = d.rstrip("/")
                return
        # 兜底：能拿到 html 即使用（应对劫持）
        for d in self.DOMAINS:
            html = self._get(d + "/", referer=d + "/", timeout=12)
            if html and len(html) > 2000:
                self.host = d.rstrip("/")
                return
        if not self.host:
            self.host = self.DOMAINS[0].rstrip("/")

    # ===== 五接口 =====
    def homeContent(self, filter):
        if not self.host:
            return {"class": [], "list": []}
        html = self._get(self.host + "/")
        if not html:
            return {"class": [], "list": []}
        classes = self._parse_class(html)
        self.classes = classes
        return {"class": classes, "list": self._parse_list(html, limit=60)}

    def homeVideoContent(self):
        if not self.host:
            return {"list": []}
        html = self._get(self.host + "/")
        if not html:
            return {"list": []}
        return {"list": self._parse_list(html, limit=60)}

    def categoryContent(self, tid, pg, filter, extend):
        if not self.host:
            return {"list": [], "page": pg, "pagecount": 1, "limit": 24, "total": 0}
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        url = f"{self.host}/category?id={tid}&page={pg}"
        html = self._get(url, referer=self.host + "/category?id=" + str(tid))
        if not html:
            return {"list": [], "page": pg, "pagecount": 1, "limit": 24, "total": 0}
        videos = self._parse_list(html, limit=24)
        pagecount = self._parse_pagecount(html)
        return {
            "list": videos,
            "page": pg,
            "pagecount": pagecount,
            "limit": 24,
            "total": pagecount * 24,
        }

    def detailContent(self, ids):
        if not self.host:
            return {"list": []}
        if isinstance(ids, str):
            ids = [ids]
        vod_id = ids[0]
        url = f"{self.host}/v/{vod_id}"
        html = self._get(url, referer=self.host + "/")
        if not html:
            return {"list": []}
        vod = self._parse_detail(html, vod_id)
        if not vod:
            return {"list": []}
        return {"list": [vod]}

    def searchContent(self, key, quick, pg="1"):
        if not self.host:
            return {"list": []}
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        kw = urllib.parse.quote(key)
        url = f"{self.host}/search?name={kw}&page={pg}"
        html = self._get(url, referer=self.host + "/")
        if not html:
            return {"list": []}
        videos = self._parse_list(html, limit=24)
        pagecount = self._parse_pagecount(html)
        return {
            "list": videos,
            "page": pg,
            "pagecount": pagecount,
            "limit": 24,
            "total": pagecount * 24,
        }

    def playerContent(self, flag, id, vipFlags):
        if not self.host or not id:
            return {"parse": 1, "playUrl": "", "url": id or "", "header": self.headers}
        if isinstance(id, str) and any(ext in id.lower() for ext in [".m3u8", ".mp4", ".flv"]):
            return {"parse": 0, "playUrl": "", "url": id, "header": self.headers}
        # 走详情页拿 m3u8
        url = f"{self.host}/v/{id}"
        html = self._get(url, referer=self.host + "/")
        m3u8 = self._extract_m3u8(html) if html else ""
        if not m3u8:
            m3u8 = f"{self.host}/v/{id}/index.m3u8"
        return {
            "parse": 0 if m3u8 else 1,
            "playUrl": "",
            "url": m3u8 or id,
            "header": self.headers,
        }

    def localProxy(self, param):
        return [200, "video/MP2T", b"", ""]

    def destroy(self):
        pass

    def close(self):
        self.destroy()

    # ===== 解析方法 =====
    def _parse_class(self, html):
        defaults = [
            ("1", "國產"), ("14", "日韓"), ("29", "探花"), ("31", "傳媒"),
            ("34", "歐美"), ("36", "動漫"), ("38", "主播"), ("41", "AV解說"),
            ("43", "同性"),
        ]
        live = re.findall(
            r'href="/category\?id=(\d+)"[^>]*>\s*([^<\s][^<]*?)\s*</a>', html)
        if not live:
            return [{"type_id": t, "type_name": n} for t, n in defaults]
        seen = set()
        classes = []
        for tid, name in live:
            tid = tid.strip()
            name = name.strip()
            if tid in seen or not name:
                continue
            seen.add(tid)
            classes.append({"type_id": tid, "type_name": name})
        return classes

    def _parse_list(self, html, limit=24):
        results = []
        pattern = re.compile(r'<a\s+href="/v/(\d+)"[^>]*>(.*?)</a>', re.DOTALL)
        seen = set()
        for match in pattern.finditer(html):
            vid, block = match.groups()
            if vid in seen:
                continue
            seen.add(vid)
            if len(results) >= limit:
                break

            pic_m = re.search(r'z-image-loader-url="([^"]+)"', block)
            pic = pic_m.group(1) if pic_m else ""

            name_m = re.search(
                r'class="[^"]*(?:truncate|line-clamp)[^"]*"[^>]*>([^<]+)<',
                block)
            name = re.sub(r"\s+", " ", name_m.group(1)).strip() if name_m else ""

            spans = re.findall(r'<span[^>]*>(.*?)</span>', block, re.DOTALL)
            nums = []
            for sp in spans:
                txt = re.sub(r"<[^>]+>", "", sp).strip()
                if re.match(r"^[\d:.KkMmWw]+$", txt):
                    nums.append(txt)
            remarks = " / ".join(nums[:2]) if nums else ""

            if not name:
                continue
            results.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": pic,
                "vod_remarks": remarks,
            })
        return results

    def _parse_detail(self, html, vod_id):
        name = ""
        m = re.search(r'<title>正在播放:\s*([^<\-]+?)(?:\s*-\s*|\s*</title>)', html)
        if m:
            name = m.group(1).strip()
        if not name:
            m = re.search(r'class="text-\[17px\] font-bold leading-snug">([^<]+)<', html)
            if m:
                name = m.group(1).strip()

        pic = ""
        m = re.search(r'z-image-loader-url="(https?://[^"]+)"', html)
        if m:
            pic = m.group(1)

        play_url = self._extract_m3u8(html)
        if not play_url:
            return None

        return {
            "vod_id": vod_id,
            "vod_name": name or ("视频 " + vod_id),
            "vod_pic": pic,
            "type_name": "",
            "vod_year": "",
            "vod_area": "",
            "vod_remarks": "",
            "vod_actor": "",
            "vod_director": "",
            "vod_content": "",
            "vod_play_from": "默認線路",
            "vod_play_url": "正片$" + play_url,
        }

    def _extract_m3u8(self, html):
        if not html:
            return ""
        m = re.search(
            r'data-config="[^"]*?\\&quot;src\\&quot;:\\&quot;(https?:[^\\&]+?\\.m3u8)',
            html)
        if not m:
            m = re.search(
                r'data-config="[^"]*?"src":"(https?:[^"]+?\.m3u8)"',
                html)
        if not m:
            m = re.search(r'"src"\s*:\s*"(https?:[^"]+?\.m3u8)"', html)
        if not m:
            m = re.search(r'(https?://[^\s"\'<>]+\.m3u8)', html)
        if m:
            url = m.group(1)
            url = url.replace("\\/", "/").replace("\\\\/", "/")
            url = url.replace("\\u002F", "/").replace("&amp;", "&")
            return url
        return ""

    def _parse_pagecount(self, html):
        m = re.search(r'當前\s*\d+\s*/\s*(\d+)\s*頁', html)
        if m:
            try:
                return max(1, int(m.group(1)))
            except Exception:
                pass
        return 1


if __name__ == "__main__":
    sp = Spider()
    sp.init("")
    print("Host:", sp.host)
    print("Proxies:", sp.proxies)

    home = sp.homeContent(True)
    print("Classes:", home.get("class", [])[:3], "...")
    print("Home videos:", len(home.get("list", [])))
    for v in home.get("list", [])[:3]:
        print("  ", v["vod_id"], v["vod_name"][:30], v["vod_remarks"])

    if home.get("class"):
        tid = home["class"][0]["type_id"]
        cat = sp.categoryContent(tid, "1", True, {})
        print("\nCategory", tid, "videos:", len(cat.get("list", [])),
              "pagecount:", cat.get("pagecount"))
        for v in cat.get("list", [])[:3]:
            print("  ", v["vod_id"], v["vod_name"][:30])

        if cat.get("list"):
            detail = sp.detailContent([cat["list"][0]["vod_id"]])
            if detail.get("list"):
                d = detail["list"][0]
                print("\nDetail:", d.get("vod_name"))
                print("  play_url:", d.get("vod_play_url"))
                play = sp.playerContent("", cat["list"][0]["vod_id"], [])
                print("  player:", play.get("url"))
                # 验证 m3u8
                import requests as _r
                try:
                    r = _r.get(play.get("url", ""), headers=sp.headers, timeout=10,
                               proxies=sp.proxies or None, verify=False)
                    print("  m3u8 status:", r.status_code,
                          "head:", r.text[:120].replace("\n", " | "))
                except Exception as e:
                    print("  m3u8 error:", e)