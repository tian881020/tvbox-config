# AkiAnime 动漫爬虫插件 | OK影视/TVBox 专用 | 基于 base.spider.Spider
# 逆向结论（AkiAnime_2.3.1.apk 静态分析）：
#   - 主站: https://www.akianime.cc （苹果CMS v10 / 模板 dsn2）
#   - 备用域名(apk assets/name.txt 下发): akianime2.cc / moefun.cc / akiani.cc / akifun.cc
#   - 分类列表: GET /index.php/ajax/data.html?mid=1&tid={tid}&page={pg}  -> JSON
#   - 详情页:   /bgmdetail/{id}.html
#   - 播放页:   /bgmplay/{id}-{sid}-{nid}.html 内嵌 var player_aaaa={...}，url 为直链 m3u8(encrypt=0)
#   - 搜索页:   /bgmsearch/{关键词}-------------.html
import sys
import re
import json
import requests
from requests.adapters import HTTPAdapter
from requests.packages.urllib3.util.retry import Retry
requests.packages.urllib3.disable_warnings()

from base.spider import Spider

class Spider(Spider):
    # ========== 插件基础配置 ==========
    def getName(self):
        return "AkiAnime"

    # ========== 初始化全局配置 ==========
    def init(self, extend=""):
        super().init(extend)

        # 主站 + 备用域名（APK name.txt 下发的镜像站）
        self.site_url = "https://www.akianime.cc"
        self.backup_hosts = [
            "https://www.akianime2.cc",
            "https://www.moefun.cc",
            "https://www.akiani.cc",
            "https://www.akifun.cc",
        ]
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Linux; Android 10; Mobile) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Mobile Safari/537.36",
            "Referer": self.site_url,
            "Accept-Language": "zh-CN,zh;q=0.9",
        }
        # 仅分类 AJAX 接口需要的请求头（详情/播放页必须去掉 X-Requested-With，否则站点返回异常页面）
        self.ajax_headers = dict(self.headers)
        self.ajax_headers["X-Requested-With"] = "XMLHttpRequest"
        self.sess = requests.Session()
        retry = Retry(total=2, backoff_factor=0.5, status_forcelist=[500, 502, 503, 504])
        self.sess.mount("https://", HTTPAdapter(max_retries=retry))
        self.sess.mount("http://", HTTPAdapter(max_retries=retry))
        self.page_size = 10      # 站点 AJAX 接口每页 10 条
        self.total = 9999

        # 尝试拉取官方备用域名列表（失败静默，不影响主站使用）
        try:
            r = self.sess.get(self.site_url + "/name.txt", headers=self.headers, timeout=6, verify=False)
            if r.ok:
                hosts = re.findall(r'https?://[a-zA-Z0-9.\-]+', r.text)
                if hosts:
                    self.backup_hosts = [h.rstrip("/") for h in hosts]
        except Exception:
            pass

    # ========== 通用请求方法（自动降级备用域名） ==========
    def fetch(self, url, timeout=10, headers=None):
        hs = headers or self.headers
        try:
            res = self.sess.get(url, headers=hs, timeout=timeout, verify=False)
            if res.ok:
                return res
        except Exception:
            pass
        # 主站失败时依次尝试备用域名
        for host in self.backup_hosts:
            try:
                alt = url.replace(self.site_url, host, 1)
                res = self.sess.get(alt, headers=hs, timeout=timeout, verify=False)
                if res.ok:
                    return res
            except Exception:
                continue
        return None

    # ========== 工具方法：相对路径补全 ==========
    def _full_url(self, url):
        if not url:
            return ""
        if url.startswith("//"):
            return "https:" + url
        if url.startswith(("http://", "https://")):
            return url
        return self.site_url + (url if url.startswith("/") else "/" + url)

    # ========== 首页分类接口 ==========
    def homeContent(self, filter):
        # 站点模板未启用筛选（实测服务端忽略全部筛选/排序参数），不提供 filters
        return {"class": [
            {"type_name": "新旧番剧", "type_id": "20"},
            {"type_name": "动漫剧场", "type_id": "21"},
        ]}

    # ========== 分类列表接口（苹果CMS AJAX JSON） ==========
    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg) if str(pg).isdigit() else 1
        # 站点模板未启用筛选，忽略 filter 参数，直接请求基础列表
        list_url = f"{self.site_url}/index.php/ajax/data.html?mid=1&tid={tid}&page={pg}"
        res = self.fetch(list_url)
        video_list = []
        pagecount = pg
        total = 0
        if res and res.ok:
            try:
                data = res.json()
                if data.get("code") == 1:
                    for item in data.get("list", []):
                        vod_id = item.get("detail_link", "")
                        vod_name = item.get("vod_name", "")
                        vod_pic = item.get("vod_pic", "")
                        if not vod_id or not vod_name:
                            continue
                        video_list.append({
                            "vod_id": self.site_url + vod_id if vod_id.startswith("/") else vod_id,
                            "vod_name": vod_name.strip(),
                            "vod_pic": self._full_url(vod_pic),
                            "vod_remarks": (item.get("vod_remarks") or "").strip(),
                            "style": {"type": "rect", "ratio": 0.75},
                        })
                    pagecount = int(data.get("pagecount") or pg)
                    total = int(data.get("total") or len(video_list))
            except Exception:
                pass
        return {
            "list": video_list,
            "page": pg,
            "pagecount": pagecount if video_list else pg,
            "limit": self.page_size,
            "total": total if video_list else len(video_list),
        }

    # ========== 视频详情接口 ==========
    def detailContent(self, ids):
        vod_id = ids[0] if ids else ""
        if not vod_id:
            return {"list": [{"vod_name": "视频ID为空"}]}
        res = self.fetch(vod_id)
        if not (res and res.ok):
            return {"list": [{"vod_id": vod_id, "vod_name": "视频详情解析失败"}]}
        html = res.text

        # 标题（<title>名称_分类 - 站名</title>，取 _ 之前）
        title = ""
        m = re.search(r"<title>([^<]+)</title>", html)
        if m:
            title = m.group(1).split("_")[0].strip()

        # 封面
        pic = ""
        m = re.search(r'class="detail-pic"[^>]*>.*?<img[^>]*data-src="([^"]+)"', html, re.S)
        if m:
            pic = self._full_url(m.group(1))

        # 选集区块结构：.anthology-tab .swiper-slide 为线路标题，.anthology-list-box ul 为对应集数
        # 线路标题与集数盒子按页面顺序一一对应（注意 sid 与 tab 顺序不一定一致，不能按 sid 命名）
        tab_titles = []
        for t in re.findall(r'<a class="swiper-slide"[^>]*>(.*?)</a>', html, re.S):
            # 剔除 span（如集数徽标 badge），避免数字拼入线路名
            txt = re.sub(r'<span[^>]*>.*?</span>', '', t)
            txt = re.sub(r'<[^>]+>', '', txt)
            txt = txt.replace('&nbsp;', ' ').replace('\xa0', ' ').strip()
            if txt:
                tab_titles.append(txt)

        ul_blocks = re.findall(r'<ul class="anthology-list-play[^"]*"[^>]*>(.*?)</ul>', html, re.S)

        play_from = []
        play_urls = []
        for i, ul in enumerate(ul_blocks):
            eps = re.findall(r'href="(/bgmplay/[^"]+\.html)"[^>]*>([^<]+)<', ul)
            eps = [(name.strip(), self.site_url + full) for full, name in eps if name.strip()]
            if not eps:
                continue
            line_title = tab_titles[i] if i < len(tab_titles) else f"线路{i + 1}"
            play_from.append(line_title)
            play_urls.append("#".join([f"{name}${url}" for name, url in eps]))

        # 兜底：若 anthology 结构解析失败，退回按 sid 分组（仅当无线路解析成功时）
        if not play_from:
            links = re.findall(r'href="(/bgmplay/([^"-]+)-(\d+)-(\d+)\.html)"[^>]*>([^<]+)<', html)
            if not links:
                return {"list": [{"vod_id": vod_id, "vod_name": title or "视频详情解析失败"}]}
            lines = {}
            for full, vid, sid, nid, name in links:
                lines.setdefault(sid, []).append((nid, name.strip(), self.site_url + full))
            for sid, eps in sorted(lines.items(), key=lambda x: int(x[0]) if x[0].isdigit() else 0):
                eps.sort(key=lambda x: int(x[0]) if x[0].isdigit() else 0)
                play_from.append(f"线路{sid}")
                play_urls.append("#".join([f"{name}${url}" for _, name, url in eps]))

        detail_info = {
            "vod_id": vod_id,
            "vod_name": title or "未知名称",
            "vod_pic": pic,
            "vod_remarks": "",
            "type_name": "",
            "vod_content": "",
            "vod_play_from": "$$$".join(play_from),
            "vod_play_url": "#".join(play_urls),
        }
        return {"list": [detail_info]}

    # ========== 搜索接口 ==========
    def searchContent(self, key, quick, pg=1):
        pg = int(pg) if str(pg).isdigit() else 1
        search_url = f"{self.site_url}/bgmsearch/{requests.utils.quote(key)}-------------.html"
        res = self.fetch(search_url)
        video_list = []
        if res and res.ok:
            html = res.text
            # 搜索项结构：左侧 img(alt/data-src)，右侧 a[href=/bgmdetail/..] + h3 标题
            for m in re.finditer(r'<img[^>]*alt="([^"]*)"[^>]*data-src="([^"]+)"(.*?)href="(/bgmdetail/[^"]+\.html)"', html, re.S):
                name, pic, _, link = m.groups()
                name = name.strip()
                if not name:
                    continue
                # 备注：紧跟 h3 的 span.slide-info-remarks
                remarks = ""
                rm = re.search(r'href="' + re.escape(link) + r'"[^>]*><h3[^>]*>.*?</h3>.*?slide-info-remarks[^>]*>([^<]+)<', html, re.S)
                if rm:
                    remarks = rm.group(1).strip()
                video_list.append({
                    "vod_id": self.site_url + link,
                    "vod_name": name,
                    "vod_pic": self._full_url(pic),
                    "vod_remarks": remarks,
                    "style": {"type": "rect", "ratio": 0.75},
                })
        pagecount = pg + 1 if len(video_list) else pg
        return {
            "list": video_list,
            "page": pg,
            "pagecount": pagecount,
            "limit": self.page_size,
            "total": len(video_list) if len(video_list) < self.total else self.total,
        }

    # ========== 播放解析接口 ==========
    def playerContent(self, flag, id, vipFlags):
        # id 形如「第1集$https://www.akianime.cc/bgmplay/xxx-1-1.html」
        play_url = id.split("$")[1] if "$" in id else id
        if not play_url:
            return {"parse": 0, "url": "", "header": self.headers}
        # 播放页内嵌 var player_aaaa={...}，url 字段为直链 m3u8（encrypt=0）
        res = self.fetch(play_url)
        if res and res.ok:
            final_url = self._extract_player_url(res.text)
            if final_url:
                if final_url.startswith("//"):
                    final_url = "https:" + final_url
                elif final_url.startswith("/"):
                    final_url = self.site_url + final_url
                return {"parse": 0, "url": final_url, "header": self.headers}
        # 兜底：直接返回原地址尝试播放
        return {"parse": 0, "url": play_url, "header": self.headers}

    # ========== 工具方法：从播放页提取 player_aaaa 中的播放地址 ==========
    def _extract_player_url(self, html):
        i = html.find("var player_aaaa=")
        if i < 0:
            return ""
        j = html.find("{", i)
        if j < 0:
            return ""
        depth = 0
        k = j
        while k < len(html):
            c = html[k]
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    break
            k += 1
        try:
            data = json.loads(html[j:k + 1])
            return data.get("url", "")
        except Exception:
            m = re.search(r'"url"\s*:\s*"((?:[^"\\]|\\.)*)"', html[j:k + 1])
            return m.group(1) if m else ""

# ========== 无额外入口（OK影视自动识别Spider类） ===========
