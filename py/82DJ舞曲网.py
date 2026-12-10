# -*- coding: utf-8 -*-
"""
82DJ舞曲 · OK影视 爬虫插件（基于模板3 / base.spider）
================================================================================
目标站点：https://m.82dj.com（82DJ舞曲网 - 高音质DJ舞曲/MV分享站）

【站点结构（移动版 m.82dj.com 实测，音频走PC版 /list/，视频走移动版 /video_list/）】
    音频舞曲列表  https://www.82dj.com/list/{分类}-{子类}-0-{页码}   如 /list/1-0-0-1
                 分类：1串烧 2慢歌 3中文 4英文；子类：1-7慢摇
    视频MV列表    https://m.82dj.com/video_list/{子类}?page={页码}    如 /video_list/18
                 子类：0全部 17热舞 18夜店 24写真 29酒吧背景 30车载MV 31超清MV
    音频播放页    /play/{作品ID}        如 /play/30611（试听mp3在JS中）
    视频播放页    /video/{作品ID}       如 /video/331（在线观看mp4在JS中，标清360P）
    下载页        /down/{id} 或 /down/video-{id}   需DJ币付费，爬虫不用
    搜索          /search?search={关键词}&type=0&order=1&page={页码}
    列表卡片      <li> 内含 封面img + 标题a + /play/{id}或/video/{id} + 时长/大小/清晰度/日期

【两级分类】主分类(左) + 子分类(右，filter筛选器)
    主分类：1串烧 2慢歌 3中文 4英文 10车载视频
    子分类：1下→慢摇(7)；10下→热舞(17)/夜店(18)/写真(24)/酒吧背景(29)/车载MV(30)/超清MV(31)

【播放地址获取（双保险）】
    播放页的媒体地址藏在 <audio>/<video> 或 JS 变量里：
      1) 优先正则提取 mp3/mp4/m3u8 直链（快、省流量）
      2) 提取不到 → parse:1 让 OK影视 用内置 webview 嗅探（动态加载也能拦到）

【安装使用】
    1. 本文件放入 OK影视 仓库的 py/ 目录（文件名 82DJ舞曲.py）
    2. 配置 82DJ舞曲.json：type:3, api:"./py/82DJ舞曲.py", filterable:1
    3. 首页选主分类(左)→选子分类(右)→浏览→点击试听/观看；或搜索框搜歌名/DJ名

【扩展参数 extend】
    host=https://www.82dj.com    音频站域名
    vhost=https://m.82dj.com     视频站域名
    ua=...                       自定义请求UA

【本地自检】python3 82DJ舞曲.py （无 base.spider 环境时自动用调试桩）
"""
import re
import json
import requests
from requests.adapters import HTTPAdapter
from requests.packages.urllib3.util.retry import Retry
requests.packages.urllib3.disable_warnings()

# 核心：继承OK影视内置base.spider.Spider类（必须保留）
# 本地无 base.spider 时使用调试桩，便于命令行自检
try:
    from base.spider import Spider
except ImportError:
    class Spider(object):
        def init(self, extend=""):
            pass


class Spider(Spider):
    # ========== 插件基础配置 ==========
    def getName(self):
        """插件名称"""
        return "82DJ舞曲"

    # ========== 初始化全局配置 ==========
    def init(self, extend=""):
        """初始化：站点地址、请求头、会话、两级分类"""
        super().init(extend)

        # 1. 站点域名：音频用PC版(列表服务端渲染)，视频用移动版(有数据)
        self.host = "https://www.82dj.com"      # 音频 /list/
        self.vhost = "https://m.82dj.com"       # 视频 /video_list/
        # 2. 请求头
        self.ua = "Mozilla/5.0 (Linux; Android 10; Mobile) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Mobile Safari/537.36"

        # 解析 extend：host= / vhost= / ua=
        for k, v in self._parseExtend(extend):
            if not k or v in (None, ""):
                continue
            if k == "host":
                self.host = str(v).rstrip("/")
            elif k == "vhost":
                self.vhost = str(v).rstrip("/")
            elif k == "ua":
                self.ua = str(v)

        self.headers = {
            "User-Agent": self.ua,
            "Referer": self.host + "/",
            "Accept-Language": "zh-CN,zh;q=0.9"
        }

        # 3. 会话保持 + 请求重试
        self.sess = requests.Session()
        retry = Retry(total=3, backoff_factor=1, status_forcelist=[500, 502, 503, 504])
        self.sess.mount("https://", HTTPAdapter(max_retries=retry))
        self.sess.mount("http://", HTTPAdapter(max_retries=retry))

        # 4. 两级分类：主分类(左) + 子分类(右)
        #    audio(1/2/3/4)：类型子类 → /list/{tid}-{子类}-0-1?page={页}  (第四段1=精品推荐)
        #      1串烧:0全部/7慢摇/8迪高/25喊麦
        #      2慢歌:0全部/11流行金曲/12发烧经典
        #      3中文:0全部/13商业/14咚鼓/15碎拍/16中文Disco/28车载DJ
        #      4英文:0全部/19英文商业/20英文电音/22英文Disco
        #    video(10)：移动版子类 → /video_list/{子类}?page={页}
        #      17热舞 18夜店 24写真 29酒吧背景 30车载MV
        self.main_cates = [
            {"type_id": "1", "type_name": "串烧舞曲", "kind": "audio",
             "subs": [("全部", "0"), ("慢摇串烧", "7"), ("迪高串烧", "8"), ("喊麦现场", "25")]},
            {"type_id": "2", "type_name": "慢歌连版", "kind": "audio",
             "subs": [("全部", "0"), ("流行金曲", "11"), ("发烧经典", "12")]},
            {"type_id": "3", "type_name": "中文舞曲", "kind": "audio",
             "subs": [("全部", "0"), ("商业舞曲", "13"), ("咚鼓舞曲", "14"),
                      ("碎拍舞曲", "15"), ("中文Disco", "16"), ("车载DJ", "28")]},
            {"type_id": "4", "type_name": "英文舞曲", "kind": "audio",
             "subs": [("全部", "0"), ("英文商业", "19"), ("英文电音", "20"),
                      ("英文Disco", "22")]},
            {"type_id": "10", "type_name": "车载视频", "kind": "video",
             "subs": [("热舞视频", "17"), ("夜店视频", "18"), ("写真视频", "24"),
                      ("酒吧背景视频", "29"), ("车载MV", "30")]},
        ]

    # ========== 通用请求方法（GET）==========
    def fetch(self, url, timeout=12):
        """通用GET请求：请求失败返回None"""
        try:
            return self.sess.get(url, headers=self.headers, timeout=timeout, verify=False)
        except Exception:
            return None

    # ========== 工具：解析扩展参数 ==========
    def _parseExtend(self, extend):
        """支持 "k=v&k=v" 字符串 / JSON字符串 / dict"""
        items = []
        if isinstance(extend, dict):
            items = list(extend.items())
        elif extend:
            s = str(extend).strip()
            if s.startswith("{"):
                try:
                    d = json.loads(s)
                    if isinstance(d, dict):
                        items = list(d.items())
                except Exception:
                    items = []
            else:
                for kv in s.replace("&", " ").split():
                    if "=" in kv:
                        k, v = kv.split("=", 1)
                        items.append((k.strip(), v.strip()))
        return items

    # ========== 工具方法 ==========
    def _abs(self, url):
        """相对地址转绝对地址"""
        url = (url or "").strip()
        if not url:
            return ""
        if url.startswith("//"):
            return "https:" + url
        if url.startswith("http://") or url.startswith("https://"):
            return url
        if url.startswith("/"):
            return self.host + url
        return self.host + "/" + url

    def isMediaFormat(self, url):
        """判断是否为可直接播放的音视频直链"""
        return bool(re.search(r'\.(mp3|m4a|m3u8|mp4|flac|wav|aac|ogg|mkv|webm|mov|avi|ts)(\?|#|$)', url or "", re.I))

    def _unescape(self, s):
        """简单HTML实体反转义"""
        if not s:
            return ""
        return (s.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
                 .replace("&#039;", "'").replace("&#39;", "'").replace("&quot;", '"')
                 .replace("&nbsp;", " "))

    # ========== 核心：从播放页HTML提取媒体直链 ==========
    def _extractMedia(self, html):
        """提取播放页 mp3/mp4/m3u8 直链（多策略兜底）"""
        if not html:
            return None
        # 策略1：<audio>/<source>/<video> 标签 src
        m = re.search(r'<(?:audio|source|video)[^>]+src=["\']([^"\']+)["\']', html, re.I)
        if m:
            u = self._abs(m.group(1))
            if self.isMediaFormat(u):
                return u
        # 策略2：data-* 属性
        for m in re.finditer(r'data-(?:url|src|audio|video|music|play|file|media)\s*=\s*["\']([^"\']+)["\']', html, re.I):
            u = self._abs(m.group(1))
            if self.isMediaFormat(u):
                return u
        # 策略3：JS 变量赋值
        m = re.search(
            r'(?:var\s+)?(?:url|playUrl|play_url|videoUrl|video_url|musicUrl|music_url|audioUrl|audio_url|mp3url|mp3_url|mp4url|mp4_url|fileUrl|file_url|media_url|mediaUrl|src|source)\s*[:=]\s*["\']([^"\']+)["\']',
            html, re.I)
        if m:
            u = self._abs(m.group(1))
            if self.isMediaFormat(u):
                return u
        # 策略4：兜底——任意媒体格式URL
        m = re.search(r'https?://[^\s"\'<>]+\.(?:mp3|m4a|m3u8|mp4|flac|wav|aac|ogg|mkv|webm)', html, re.I)
        if m:
            return m.group(0)
        return None

    # ========== 通用：解析列表页（兼容音频/play 和 视频/video）==========
    def _parseList(self, html):
        """从列表页HTML提取卡片，兼容 /play/{id} 和 /video/{id}"""
        video_list = []
        if not html:
            return video_list

        # 策略A：按 <li> 卡片分块
        blocks = re.findall(r'<li[^>]*>(.*?)</li>', html, re.S)
        for block in blocks:
            item = self._parseItem(block)
            if item:
                video_list.append(item)
        if video_list:
            return video_list

        # 策略B：无<li>时，按"带title的详情链接"提取（兼容表格/搜索结果）
        for m in re.finditer(
                r'<a[^>]*href=["\']([^"\']*?/(?:play|video)/(\d+))["\'][^>]*?title=["\']([^"\']+)["\']', html, re.I):
            video_list.append({
                "vod_id": self._abs(m.group(1)),
                "vod_name": self._unescape(m.group(3)),
                "vod_pic": "",
                "vod_remarks": "",
                "style": {"type": "rect", "ratio": 1.0}
            })
        if video_list:
            return video_list

        # 策略C：只要有 /play/或/video/ 链接就提取
        for m in re.finditer(r'href=["\']([^"\']*?/(?:play|video)/(\d+))["\']', html, re.I):
            video_list.append({
                "vod_id": self._abs(m.group(1)),
                "vod_name": "作品" + m.group(2),
                "vod_pic": "",
                "vod_remarks": "",
                "style": {"type": "rect", "ratio": 1.0}
            })
        return video_list

    def _parseItem(self, block):
        """从单个<li>卡片提取一条信息（兼容play/video）"""
        # 详情页链接 /play/{id} 或 /video/{id}
        play = re.search(r'href=["\']([^"\']*?/(?:play|video)/(\d+))["\']', block, re.I)
        if not play:
            return None
        pid_url = self._abs(play.group(1))
        # 标题：a 的 title 属性，否则 a 内文字
        title_m = re.search(r'title=["\']([^"\']+)["\']', block)
        if not title_m:
            title_m = re.search(r'>\s*([^<>]{4,100})\s*<', block)
        title = self._unescape(title_m.group(1)).strip() if title_m else "未命名"
        # 去掉标题里常见的 [MP4] 前缀
        title = re.sub(r'^\s*\[MP4\]\s*', '', title)
        # 封面
        img = re.search(r'src=["\']([^"\']+\.(?:jpg|jpeg|png|webp|gif))["\']', block, re.I)
        pic = self._abs(img.group(1)) if img else ""
        # 备注：清晰度/大小/时长/日期
        clarity = re.search(r'(超清|高清|标清)\s*\(?(\d+P)\)?', block)
        size = re.search(r'(?:SIZE|大小)[:\s]*([0-9.]+\s*M?B)', block, re.I)
        time_m = re.search(r'(?:TIME|时长)[:\s]*([0-9分秒:]+)', block, re.I)
        date = re.search(r'(\d{2}-\d{2}|\d{4}/\d{1,2}/\d{1,2})', block)
        parts = []
        if clarity:
            parts.append(clarity.group(1) + clarity.group(2))
        elif size:
            parts.append(size.group(1))
        if time_m:
            parts.append(time_m.group(1))
        if date:
            parts.append(date.group(1))
        remarks = "·".join(parts) if parts else "82DJ"
        return {
            "vod_id": pid_url,
            "vod_name": title,
            "vod_pic": pic,
            "vod_remarks": remarks,
            "style": {"type": "rect", "ratio": 1.0}
        }

    # ========== 首页分类接口（两级：主分类+子分类筛选）==========
    def homeContent(self, filter):
        """
        主分类(左, class) + 子分类(右, filters)
        """
        classes = [{"type_id": c["type_id"], "type_name": c["type_name"]}
                   for c in self.main_cates]
        filters = {}
        for c in self.main_cates:
            filters[c["type_id"]] = [{
                "key": "sc",
                "name": "类型",
                "init": c["subs"][0][1],
                "value": [{"n": n, "v": v} for n, v in c["subs"]]
            }]
        return {"class": classes, "filters": filters}

    # ========== 分类列表接口 ==========
    def categoryContent(self, tid, pg, filter, extend):
        """
        tid=主分类，extend.sc=子类
          - audio 类(1/2/3/4)：/list/{tid}-0-0-{排序}?page={页码}  sc=排序(1精品/0最新/7年度)
          - video 类(10)：/video_list/{sc}?page={页码}  (sc=0 时为总列表)
        """
        pg = int(pg) if str(pg).isdigit() else 1
        sc = "0"
        if extend:
            if isinstance(extend, dict):
                sc = str(extend.get("sc") or extend.get("subclass") or "0")
            else:
                d = dict(self._parseExtend(extend))
                sc = str(d.get("sc") or d.get("subclass") or "0")
        if not sc:
            sc = "0"

        cate = next((c for c in self.main_cates if c["type_id"] == tid), None)
        if cate and cate.get("kind") == "video":
            # 移动版视频列表
            path = sc if sc != "0" else ""
            list_url = "%s/video_list/%s" % (self.vhost, path)
            if pg > 1:
                list_url += ("&" if "?" in list_url else "?") + "page=%d" % pg
        else:
            # PC版音频列表：第二段=类型子类(0全部/7慢摇/13商业等)，第四段1=精品推荐，页码?page=
            list_url = "%s/list/%s-%s-0-1" % (self.host, tid, sc)
            if pg > 1:
                list_url += "?page=%d" % pg

        res = self.fetch(list_url)
        video_list = []
        if res and res.ok:
            video_list = self._parseList(res.text)
        pagecount = pg + 1 if len(video_list) else pg
        return {
            "list": video_list,
            "page": pg,
            "pagecount": pagecount,
            "limit": 20,
            "total": 9999
        }

    # ========== 视频详情接口（兼容 /play/ 和 /video/）==========
    def detailContent(self, ids):
        """vod_id 为 /play/{id}(音频) 或 /video/{id}(视频) 播放页地址"""
        vod_id = ids[0] if ids else ""
        if not vod_id:
            return {"list": [{"vod_name": "ID为空"}]}
        src_url = self._abs(vod_id) if not vod_id.startswith("http") else vod_id

        res = self.fetch(src_url)
        if not (res and res.ok):
            return {"list": [{"vod_id": vod_id, "vod_name": "详情页请求失败"}]}

        html = res.text
        # 标题：h1/h2/h3，退回 <title> 去站点后缀
        name = ""
        for tag in ("h1", "h2", "h3"):
            m = re.search(r'<%s[^>]*>([^<]{3,100})</%s>' % (tag, tag), html)
            if m:
                name = self._unescape(m.group(1)).strip()
                break
        if not name:
            m = re.search(r'<title>([^<]+)</title>', html)
            if m:
                t = self._unescape(m.group(1))
                for sep in [" - 82DJ舞曲网", " 在线观看", " 在线试听", "MP4格式MV下载 - 82DJ舞曲网",
                            "高音质MP3下载 - 82DJ舞曲网", "_82DJ舞曲网", " | 82DJ舞曲网"]:
                    t = t.replace(sep, "")
                name = t.strip()
        if not name:
            name = "82DJ作品"
        name = re.sub(r'^\s*\[MP4\]\s*', '', name).strip()

        # 提取直链（成功直接给播放器；失败交 playerContent 嗅探）
        play = self._extractMedia(html)
        play_url = ("试听$" + play) if play else ("播放$" + src_url)
        remarks = "试听" if play else "点击嗅探"

        # 简介
        info = []
        for m in re.finditer(r'(音质|画质|大小|时长|时间|作者|分类|清晰度)[:\s]*([^<\s][^<]{0,40})', html):
            info.append("%s：%s" % (m.group(1), m.group(2).strip()))
        content = "来源：82DJ舞曲网\n" + src_url + ("\n" + "\n".join(info[:6]) if info else "")

        return {"list": [{
            "vod_id": vod_id,
            "vod_name": name,
            "vod_pic": "",
            "vod_remarks": remarks,
            "type_name": "DJ舞曲",
            "vod_play_from": "82DJ",
            "vod_play_url": play_url,
            "vod_content": content
        }]}

    # ========== 搜索接口 ==========
    def searchContent(self, key, quick, pg=1):
        """搜索：/search?search={关键词}&type=0&order=1&page={页码}（空关键词无结果）"""
        pg = int(pg) if str(pg).isdigit() else 1
        key = (key or "").strip()
        if not key:
            return {"list": [], "page": 1, "pagecount": 1, "limit": 20, "total": 0}
        search_url = "%s/search?search=%s&type=0&order=1&page=%d" % (
            self.host, requests.utils.quote(key), pg)
        res = self.fetch(search_url)
        video_list = []
        if res and res.ok:
            video_list = self._parseList(res.text)
        pagecount = pg + 1 if len(video_list) else pg
        return {
            "list": video_list,
            "page": pg,
            "pagecount": pagecount,
            "limit": 20,
            "total": len(video_list) if len(video_list) < 9999 else 9999
        }

    # ========== 播放解析接口（兼容音频/视频，双保险）==========
    def playerContent(self, flag, id, vipFlags):
        """
        id 为媒体直链(.mp3/.mp4) → parse:0 直接播放
        id 为播放页URL(/play/或/video/) → 正则提媒体，提不到则 parse:1 webview嗅探
        """
        play_url = id.split("$", 1)[1].strip() if "$" in (id or "") else (id or "").strip()
        if not play_url:
            return {"parse": 0, "url": "", "header": self.headers, "msg": "播放地址为空"}
        play_url = self._abs(play_url) if not play_url.startswith("http") else play_url

        header = {"User-Agent": self.ua, "Referer": self.host + "/"}

        # 直链直接播
        if self.isMediaFormat(play_url):
            return {"parse": 0, "url": play_url, "header": header}

        # 播放页：正则提取媒体地址
        res = self.fetch(play_url)
        if res and res.ok:
            media = self._extractMedia(res.text)
            if media:
                return {"parse": 0, "url": media, "header": header}

        # 兜底：交OK影视内置webview嗅探
        return {"parse": 1, "url": play_url, "header": header}


# ========== 本地自检入口（OK影视中不会执行，仅便于命令行调试）==========
if __name__ == "__main__":
    sp = Spider()
    sp.init()
    print("插件名称：", sp.getName())
    print("音频站：", sp.host, "| 视频站：", sp.vhost)
    h = sp.homeContent(None)
    print("主分类：", [c["type_name"] for c in h["class"]])
    print("车载视频子类：", [v["n"] for v in h["filters"]["10"][0]["value"]])

    # 模拟移动版视频卡片HTML（来自实测逆向）
    video_html = '''<li>
      <a href="https://www.82dj.com/video/331"><img src="https://www.82dj.com/uploads/images/43/66101609ec94e05263f78275a846877cd67538.jpg"/></a>
      <a href="https://www.82dj.com/video/331" title="[MP4] 大头针-一言难尽(Dj宁 Electro Rmx 国语男)-车载DJ夜店视频MV">[MP4] 大头针-一言难尽</a>
      <span>TIME:06分52秒  SIZE:182 MB  超清 (1080P)</span>
      <span>10-10</span>
    </li>'''
    items = sp._parseList(video_html)
    print("\n视频卡片解析：", len(items), "条")
    if items:
        print("  名:", items[0]["vod_name"])
        print("  id:", items[0]["vod_id"])
        print("  图:", items[0]["vod_pic"][:60])
        print("  注:", items[0]["vod_remarks"])
    print("\n超清MV分类URL:", sp.categoryContent.__doc__.split("\n")[1].strip() if sp.categoryContent.__doc__ else "")
