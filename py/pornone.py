# -*- coding: utf-8 -*-
# PornOne (https://pornone.com) TVBox Python 源（2026-12-16 实测新写）
# 结构：分类 /<slug>/ 翻页 /<slug>/<页>/，最新 /newest/，搜索 /search/?q=<词>，详情 /<cat>/<slug>/<id>/ 内 <source label> 多清晰度 mp4 直链
# 骨架：继承 base.spider 三级导入、移动 UA、单请求 5 秒总时限 12 秒、
# 失败条目、失败不缓存、敏感过滤、gzip、extend 镜像、栏目快照带首页列表、
# 真直链门禁（parse:0 前验媒体头，验不过降级 parse:1）。
import sys, re, json, time, gzip, zlib, base64, html as _html
import urllib.request, urllib.parse, urllib.error
try:
    import requests
except Exception:
    requests = None
try:
    from base.spider import Spider as _BaseSpider
except Exception:
    try:
        sys.path.append('..')
        from base.spider import Spider as _BaseSpider
    except Exception:
        _BaseSpider = object
UA = ('Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36')
BAD = re.compile(r'萝莉|幼女|未成年|少女|学生|loli|teen|preteen|underage|schoolgirl|student|stepmom|stepsister|stepdad', re.I)
_SNAP_B64 = "eNqNlF1vHDUUhv/K0d7QSj3Z+diP2blLSKEgIpBSQCKKkGft3XHjsUdjz242JRItEh8CifYGJKgEF6244QJBL6rwd5JQ/gX2TieI9aLsza48fs/jc955Pfc7Y0G07qRwcL9jFiX7mFO76Eg2Z9p0bkHzUJKCuceXTz69/O63zukt+I+aaE6kJz4/++Hy+e+e+B4piWSa+fDvn10++dXTF1xMPO1fn/908ewPv5GCGFZXvvz5z+dnZ55cMJ2t69yiLx5949MlEZ725cMfz8+eetqMT9Fwo332019efvbC1wslqe/J3188vvj2sa+uasmMWaP/c63e2lJXaxz/8pE10lOzTMnFOvRaD4nhkvjor786f/Ggc3poNwS3UVombKboq7JJLeWiOyOSC0GQspn9Z0gkxRPFFpgrIdScLNDMFboEaMzJjGFTFiVhlCRhr++Odcz21A8aHuw2PNiWFD6yPLjzigd35wr2HA/uWB684XgtpeRjB2mXFStIdeTuRieO0n6vGf3fEcZqPuWV6E6VmbjTKDLBT0jGTI76aCFIhVNmNBLUJRtzIv5nv92ldnvGlsMNBkHsDXdwddAh3G5JsL8kwZuWBNuw37BW97e2tq4fMuqlcbw6pFGlvSW6e68WnGBBThgqiXPuZjBEHLEKy2XLo+EoGa22/Largj1bBZGSIXzIXUdNHRyEQRKUh9c31hum8WC1MX3EK9PVhrn8iPoYadW8hMymp87sr8bMfsMwqynmFEsmTa5q3RicDJJwuNrt/hIG79TH8AnsNjjYseFxuNc07Fgc7NQUbkThILgJN3J60yrfs+TNDO6n/WR1jozRSqmiW6pKKslQs2OcccoUtq7GV/7Gqx2HQRCE8ShMetefHgRp2PczXI/zLhEC1QSL1pveKFw9aVsIeHcCe2yDyzJMI/+y1NVs0bUwF6PlAmvN5RQpF1S1Ew680G8vK+B1VwHvuwrYdRUbzDtM+0MvNex40aU58qKsbKxdAyZnyJpl20bsBXk3h7euSuBuzuB2s9zgrUdpHK1Jr/uQkSLDCotaj+0la0/vD30TsriCYIBhiFEQDWCvqdjAhCgNrAmHp/8AJ2yatQ=="

class Spider(_BaseSpider):
    HOSTS = ['https://pornone.com','https://www.pornone.com']
    CLASSES = [('newest','最新'),('asian','亚洲'),('japanese','日本'),('milf','熟女'),('amateur','素人'),('lesbian','女同'),('anal','肛交'),('big-tits','大胸'),('blonde','金发'),('brunette','黑发'),('mature','成熟'),('ebony','黑人'),('latina','拉丁')]
    def __init__(self):
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._bad_until = {}; self._meta = {}; self._play_cache = {}
    def getDependence(self): return []
    def getName(self): return 'PornOne'
    def destroy(self): return None
    def action(self, action): return {}
    def init(self, extend=''):
        try:
            extra = []
            if isinstance(extend, dict): extend = json.dumps(extend)
            if isinstance(extend, str) and extend.strip():
                ext = extend.strip()
                if ext.startswith('{'):
                    cfg = json.loads(ext)
                    if cfg.get('host'): extra.append(str(cfg['host']))
                    extra += [str(h) for h in cfg.get('hosts') or []]
                elif ext.startswith('http'): extra.append(ext)
            extra = ['%s://%s' % (urllib.parse.urlparse(h).scheme, urllib.parse.urlparse(h).netloc)
                     for h in extra if h.startswith('http')]
            if extra:
                self.hosts = extra + [h for h in self.hosts if h not in extra]
                self.host = self.hosts[0]
        except Exception: pass
    def _clean(self, s):
        return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', s or ''))).strip()
    def _fail(self, why='网络超时'):
        return {'vod_id': 'fail', 'vod_name': '加载失败: ' + why, 'vod_pic': '', 'vod_remarks': '下拉刷新重试'}
    def _get(self, path, deadline=None):
        deadline = deadline or time.time() + 12
        hosts = sorted(self.hosts, key=lambda h: self._bad_until.get(h, 0) > time.time())
        for host in hosts + hosts:
            if time.time() >= deadline: break
            try:
                req = urllib.request.Request(host + path, headers={
                    'User-Agent': UA, 'Accept-Encoding': 'gzip',
                    'Accept-Language': 'zh-CN,zh;q=0.9', 'Referer': host + '/'})
                with urllib.request.urlopen(req, timeout=min(5, max(1, deadline - time.time()))) as r:
                    raw = r.read()
                    enc = (r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc: raw = gzip.decompress(raw)
                    elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    page = raw.decode('utf-8', 'ignore')
                    if len(page) > 2000 and 'Just a moment' not in page:
                        self.host = host; return page
            except Exception: pass
            self._bad_until[host] = time.time() + 600
        return ''
    def _page(self, items, pg):
        items = [i for i in items if i]
        return {'list': items or [self._fail()], 'page': pg, 'pagecount': 999 if items else 1,
                 'limit': len(items), 'total': 9999 if items else 0}
    def homeContent(self, filter=None):
        try:
            import threading
            threading.Thread(target=self.homeVideoContent, daemon=True).start()
        except Exception: pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            if snap.get('class'):
                return {'class': snap['class'], 'filters': {}, 'list': snap.get('list', [])}
        except Exception: pass
        return {'class': [{'type_id': t, 'type_name': n} for t, n in self.CLASSES],
                 'filters': {}, 'list': self.homeVideoContent().get('list', [])}
    def homeVideoContent(self):
        return {'list': self.categoryContent(self.CLASSES[0][0], 1).get('list', [])}
    def _probe_media(self, url, header):
        try:
            req = urllib.request.Request(url, headers=dict(header, Range='bytes=0-2047'))
            with urllib.request.urlopen(req, timeout=5) as r:
                head = r.read(2048)
                ct = (r.headers.get('Content-Type') or '').lower()
                return head.startswith(b'#EXTM3U') or b'ftyp' in head[:16] or 'video' in ct or 'mpegurl' in ct
        except urllib.error.HTTPError as e:
            return e.code in (403, 429) or e.code >= 500
        except Exception:
            return True
    def isVideoFormat(self, url):
        return (url or '').lower().split('?')[0].endswith(('.mp4', '.m3u8', '.mov', '.mkv'))
    def manualVideoCheck(self): return True
    def localProxy(self, param): return [404, 'text/plain', b'Not Found', {}]

    def _items(self, page):
        items, seen = [], set()
        for m in re.finditer(r'href="https://(?:www\.)?pornone\.com/([a-z0-9-]+)/([a-z0-9-]+)/(\d+)/(?:#[^"]*)?"[^>]*class="[^"]*videocard', page):
            vid = '%s/%s/%s' % (m.group(1), m.group(2), m.group(3))
            if vid in seen: continue
            seen.add(vid)
            block = page[m.start():m.start()+3000]
            title = self._clean((re.search(r'class="videotitle[^"]*">([^<]+)<', block) or [None,''])[1])
            pic = (re.search(r'<img src="(https://[^"]+\.jpg)"', block) or [None,''])[1]
            dur = (re.search(r'durlabel">.*?(\d+:\d+)', block, re.S) or [None,''])[1]
            if not title or BAD.search(title): continue
            it = {'vod_id': vid, 'vod_name': title, 'vod_pic': pic, 'vod_remarks': dur}
            self._meta[vid] = it; items.append(it)
        return items[:60]
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        pg = max(1, int(pg or 1)); tid = str(tid or 'newest')
        path = '/%s/' % tid if pg == 1 else '/%s/%d/' % (tid, pg)
        return self._page(self._items(self._get(path)), pg)
    def searchContent(self, key, quick=False, pg='1'):
        pg = max(1, int(pg or 1))
        path = '/search/?q=' + urllib.parse.quote(str(key))
        if pg > 1: path += '&page=%d' % pg
        return self._page(self._items(self._get(path)), pg)
    def _detail_page(self, vid):
        return self._get('/%s/' % vid.strip('/'))
    def detailContent(self, ids):
        ids = ids if isinstance(ids, (list, tuple)) else [ids]
        out = []
        for vid in ids:
            vid = str(vid).strip()
            if not vid or vid == 'fail': continue
            page = self._detail_page(vid)
            title = self._clean((re.search(r'<title>([^<]+)</title>', page) or [None,''])[1]).split(' - ')[0]
            pic = (re.search(r'property="og:image" content="([^"]+)"', page) or [None,''])[1]
            meta = self._meta.get(vid, {})
            srcs = re.findall(r'<source src="([^"]+)"[^>]*label="([^"]+)"', page)
            lines, urls = [], []
            for url, label in srcs:
                if label not in lines:
                    lines.append(label); urls.append('%s$%s|%s' % (label, vid, label))
            if not lines: lines, urls = ['播放'], ['播放$%s|' % vid]
            out.append({'vod_id': vid, 'vod_name': title or meta.get('vod_name',''),
                        'vod_pic': pic or meta.get('vod_pic',''), 'vod_remarks': meta.get('vod_remarks',''),
                        'vod_play_from': '$$$'.join(lines), 'vod_play_url': '$$$'.join(urls)})
        return {'list': out}
    def playerContent(self, flag, id, vipFlags=None):
        vid, _, label = str(id).partition('|')
        referer = self.host + '/' + vid.strip('/') + '/'
        header = {'User-Agent': UA, 'Referer': referer}
        page = self._detail_page(vid)
        srcs = re.findall(r'<source src="([^"]+)"[^>]*label="([^"]+)"', page)
        url = ''
        for u, l in srcs:
            if l == (label or flag): url = _html.unescape(u); break
        if not url and srcs: url = _html.unescape(srcs[0][0])
        if url and self._probe_media(url, header):
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url, 'header': header, 'format': 'video/mp4'}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': referer, 'header': header, 'format': 'video/mp4'}
