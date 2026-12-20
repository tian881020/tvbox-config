# -*- coding: utf-8 -*-
# [影视]AcFun www.acfun.cn 公开接口自写 (2026-12-21 本机实测):
# 全站日榜 /rest/pc-direct/rank/channel、搜索 /rest/pc-direct/search/video、
# 详情/分P播放页 /v/ac{id}_{n} 页面内嵌播放信息取 m3u8 直链 parse=0。
# 规格: 单文件 Spider 五接口、首页快照栏目秒开、移动UA、单请求5s/总12s、失败显示原因。
import sys, re, json, time, gzip, zlib
import html as _html
import urllib.request, urllib.parse, urllib.error
try:
    from base.spider import Spider as _BaseSpider
except Exception:
    try:
        sys.path.append('..')
        from base.spider import Spider as _BaseSpider
    except Exception:
        try:
            from spider import Spider as _BaseSpider
        except Exception:
            _BaseSpider = object
UA = ('Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36')
HOST = 'https://www.acfun.cn'
BAD = re.compile(r'未成年|偷拍|乱伦|萝莉|幼女|loli|preteen|underage', re.I)

class Spider(_BaseSpider):
    NAME = 'AcFun'
    # 首页快照: 静态栏目不发请求; home=全站日榜, 其余走站内搜索关键词
    CLASSES = [('home', '全站日榜'), ('电影', '电影'), ('电视剧', '电视剧'),
               ('动漫', '动漫'), ('综艺', '综艺'), ('纪录片', '纪录片'),
               ('音乐', '音乐'), ('游戏', '游戏')]
    def __init__(self):
        try: super(Spider, self).__init__()
        except Exception: pass
        self._last_err = ''; self._deadline = 0
    def getDependence(self): return []
    def getName(self): return self.NAME
    def destroy(self): return None
    def action(self, action): return {}
    def liveContent(self, url=''): return ''
    def manualVideoCheck(self): return False
    def isVideoFormat(self, url): return bool(re.search(r'\.(m3u8|mp4)(\?|$)', str(url or '')))
    def localProxy(self, param): return [404, 'text/plain', b'', {}]
    def init(self, extend=''): pass
    def _clean(self, s):
        return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', str(s or '')))).strip()
    def _fail(self, why=''):
        return {'vod_id': 'fail', 'vod_name': '加载失败: ' + (why or self._last_err or '网络超时'),
                'vod_pic': '', 'vod_remarks': '下拉刷新重试'}
    def _begin(self): self._deadline = time.time() + 12
    def _timeout(self):
        left = self._deadline - time.time() if self._deadline else 12
        return max(1.0, min(5.0, left))
    def _http(self, url, referer=None):
        hdrs = {'User-Agent': UA, 'Accept': 'text/html,application/json,*/*',
                 'Accept-Language': 'zh-CN,zh;q=0.9', 'Referer': referer or HOST + '/'}
        errs = []
        try:
            import requests as _rq
            r = _rq.get(url, headers=hdrs, timeout=self._timeout(), verify=False)
            if r.status_code < 400 and r.text:
                return r.text
            errs.append('HTTP %s' % r.status_code)
        except ImportError:
            pass
        except Exception as e:
            errs.append('%s %s' % (type(e).__name__, str(e)[:60]))
        if time.time() < (self._deadline or time.time() + 12):
            try:
                req = urllib.request.Request(url, headers=hdrs)
                with urllib.request.urlopen(req, timeout=self._timeout()) as r:
                    raw = r.read(8 * 1024 * 1024)
                    enc = (r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc: raw = gzip.decompress(raw)
                    elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    return raw.decode('utf-8', 'ignore')
            except Exception as e:
                errs.append('%s %s' % (type(e).__name__, str(e)[:60]))
        self._last_err = errs[-1] if errs else '网络超时'
        return ''
    def _json(self, url):
        text = self._http(url)
        if not text: return None
        try: return json.loads(text)
        except Exception:
            self._last_err = '接口返回非JSON'
            return None
    def _items(self, rows):
        out, seen = [], set()
        for v in rows or []:
            if not isinstance(v, dict): continue
            vid = str(v.get('contentId') or v.get('dougaId') or v.get('id') or '')
            name = self._clean(v.get('title') or v.get('emTitle') or '')
            if not vid or not name or vid in seen or BAD.search(name): continue
            seen.add(vid)
            out.append({'vod_id': vid, 'vod_name': name,
                        'vod_pic': str(v.get('coverUrl') or v.get('cover') or ''),
                        'vod_remarks': self._clean(v.get('channelName') or v.get('userName') or '')})
        return out
    def _page(self, items, pg, pagecount=None):
        if not items:
            return {'list': [self._fail()], 'page': pg, 'pagecount': 1, 'limit': 0, 'total': 0}
        return {'list': items, 'page': pg,
                'pagecount': pagecount if pagecount else (999 if len(items) >= 20 else pg),
                'limit': len(items), 'total': 9999}
    def homeContent(self, filter=None):
        return {'class': [{'type_id': t, 'type_name': n} for t, n in self.CLASSES],
                'filters': {}}
    def homeVideoContent(self):
        return {'list': []}
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        self._begin()
        try: pg = max(1, int(pg))
        except Exception: pg = 1
        tid = str(tid or 'home')
        if tid == 'home':
            if pg > 1:
                return self._page([], pg, 1)
            d = self._json(HOST + '/rest/pc-direct/rank/channel?channelId=0&subChannelId='
                           '&rankLimit=30&rankPeriod=DAY')
            return self._page(self._items((d or {}).get('rankList')), pg, 1)
        return self._search(tid, pg)
    def _search(self, key, pg):
        q = urllib.parse.urlencode({'keyword': key, 'pCursor': pg})
        d = self._json(HOST + '/rest/pc-direct/search/video?' + q)
        return self._page(self._items((d or {}).get('videoList')), pg)
    def searchContent(self, key, quick=False, pg='1'):
        self._begin()
        try: pg = max(1, int(pg))
        except Exception: pg = 1
        if not str(key or '').strip():
            return self._page([], pg, 1)
        return self._search(str(key).strip(), pg)
    def _blob(self, text, marker):
        i = text.find(marker)
        if i < 0: return None
        j = text.find('{', i)
        if j < 0: return None
        depth, instr, esc = 0, False, False
        for k in range(j, len(text)):
            c = text[k]
            if instr:
                if esc: esc = False
                elif c == '\\': esc = True
                elif c == '"': instr = False
            elif c == '"': instr = True
            elif c == '{': depth += 1
            elif c == '}':
                depth -= 1
                if depth == 0:
                    try: return json.loads(text[j:k + 1])
                    except Exception: return None
        return None
    def detailContent(self, ids):
        self._begin()
        if isinstance(ids, (list, tuple)): ids = ids[0] if ids else ''
        vid = str(ids or '').strip()
        if not vid.isdigit():
            return {'list': [self._fail('无效视频ID')]}
        text = self._http('https://m.acfun.cn/v/?ac=' + vid)
        info = self._blob(text, 'window.videoInfo') if text else None
        if not info:
            return {'list': [self._fail()]}
        name = self._clean(info.get('title')) or ('AcFun ' + vid)
        if BAD.search(name):
            return {'list': [self._fail('内容已过滤')]}
        parts = info.get('videos') or []
        eps = []
        for idx, p in enumerate(parts, 1):
            title = self._clean(p.get('title')) or ('第%d集' % idx)
            title = title.replace('$', ' ').replace('#', ' ')[:40]
            if len(parts) > 1 and title == 'P%d' % idx:
                title = '第%d集' % idx
            if title in ('noTitle', 'P1') and len(parts) == 1:
                title = '播放'
            eps.append('%s$%s_%d' % (title, vid, idx))
        if not eps:
            eps = ['播放$%s_1' % vid]
        return {'list': [{'vod_id': vid, 'vod_name': name,
                          'vod_pic': str(info.get('cover') or info.get('videoCover') or ''),
                          'vod_remarks': '', 'vod_content': self._clean(info.get('des')),
                          'vod_play_from': 'AcFun',
                          'vod_play_url': '#'.join(eps)}]}
    def playerContent(self, flag, ids, vipFlags=None):
        self._begin()
        if isinstance(ids, (list, tuple)): ids = ids[0] if ids else ''
        pid = str(ids or '').strip()
        if not re.match(r'^\d+(_\d+)?$', pid):
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': '',
                    'header': {'User-Agent': UA, 'Referer': HOST + '/'}}
        text = self._http(HOST + '/v/ac' + pid)
        url = ''
        if text:
            flat = text.replace('\\u002F', '/').replace('\\/', '/').replace('&amp;', '&')
            m = re.findall(r'https?://[^\s"\'<>\\]+\.m3u8(?:\?[^\s"\'<>\\]*)?', flat)
            if m: url = m[0]
        return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url,
                'header': {'User-Agent': UA, 'Referer': HOST + '/'},
                'format': 'application/x-mpegURL'}
