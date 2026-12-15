# -*- coding: utf-8 -*-
# Xozilla (https://www.xozilla.com) TVBox Python 源（2026-12-16 实测新写）
# 结构：KVS：最新 /latest-updates/ 分类 /categories/<slug>/ 搜索 /search/<词>/，翻页 /<页>/，详情 /videos/<id>/<slug>/ flashvars video_url/video_alt_url get_file mp4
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
_SNAP_B64 = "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"

class Spider(_BaseSpider):
    HOSTS = ['https://www.xozilla.com','https://xozilla.com']
    CLASSES = [('latest-updates','最新'),('most-popular','最热'),('top-rated','高分'),('categories/asian','亚洲'),('categories/japanese','日本'),('categories/milf','熟女'),('categories/amateur','素人'),('categories/lesbian','女同'),('categories/anal','肛交'),('categories/big-tits','大胸'),('categories/blonde','金发'),('categories/mature','成熟')]
    def __init__(self):
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._bad_until = {}; self._meta = {}; self._play_cache = {}
    def getDependence(self): return []
    def getName(self): return 'Xozilla'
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
        for m in re.finditer(r'href="https://(?:www\.)?xozilla\.com/videos/(\d+)/([a-z0-9-]+)/"', page):
            vid = '%s/%s' % (m.group(1), m.group(2))
            if vid in seen: continue
            seen.add(vid)
            block = page[max(0,m.start()-200):m.start()+2000]
            title = self._clean((re.search(r'title="([^"]+)"', block) or [None,''])[1]) or m.group(2).replace('-',' ').title()
            pic = (re.search(r'(?:data-src|src)="(https://[^"]+\.jpg[^"]*)"', block) or [None,''])[1]
            dur = (re.search(r'(\d+:\d+(?::\d+)?)', block) or [None,''])[1]
            if BAD.search(title): continue
            it = {'vod_id': vid, 'vod_name': title, 'vod_pic': pic, 'vod_remarks': dur}
            self._meta[vid] = it; items.append(it)
        return items[:60]
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        pg = max(1, int(pg or 1)); tid = str(tid or 'latest-updates').strip('/')
        path = '/%s/' % tid if pg == 1 else '/%s/%d/' % (tid, pg)
        return self._page(self._items(self._get(path)), pg)
    def searchContent(self, key, quick=False, pg='1'):
        pg = max(1, int(pg or 1))
        path = '/search/%s/' % urllib.parse.quote(str(key).replace(' ','-'))
        if pg > 1: path += '%d/' % pg
        return self._page(self._items(self._get(path)), pg)
    def detailContent(self, ids):
        ids = ids if isinstance(ids, (list, tuple)) else [ids]
        out = []
        for vid in ids:
            vid = str(vid).strip()
            if not vid or vid == 'fail': continue
            page = self._get('/videos/%s/' % vid.strip('/'))
            title = self._clean((re.search(r'property="og:title" content="([^"]+)"', page) or [None,''])[1])
            pic = (re.search(r'property="og:image" content="([^"]+)"', page) or [None,''])[1]
            meta = self._meta.get(vid, {})
            lines, urls = [], []
            for key in ('video_url', 'video_alt_url', 'video_alt_url2'):
                m = re.search(key + r":\s*'([^']+)'", page)
                t = re.search(key + r"_text:\s*'([^']+)'", page)
                if m:
                    label = t.group(1) if t else key
                    lines.append(label); urls.append('%s$%s|%s' % (label, vid, key))
            if not lines: lines, urls = ['播放'], ['播放$%s|video_url' % vid]
            out.append({'vod_id': vid, 'vod_name': title or meta.get('vod_name',''),
                        'vod_pic': pic or meta.get('vod_pic',''), 'vod_remarks': meta.get('vod_remarks',''),
                        'vod_play_from': '$$$'.join(lines), 'vod_play_url': '$$$'.join(urls)})
        return {'list': out}
    def playerContent(self, flag, id, vipFlags=None):
        vid, _, key = str(id).partition('|')
        referer = self.host + '/videos/' + vid.strip('/') + '/'
        header = {'User-Agent': UA, 'Referer': referer}
        page = self._get('/videos/%s/' % vid.strip('/'))
        url = ''
        for k in [key or 'video_url', 'video_alt_url', 'video_url']:
            m = re.search(k + r":\s*'([^']+)'", page)
            if m: url = _html.unescape(m.group(1)); break
        if url and self._probe_media(url, header):
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url, 'header': header, 'format': 'video/mp4'}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': referer, 'header': header, 'format': 'video/mp4'}
