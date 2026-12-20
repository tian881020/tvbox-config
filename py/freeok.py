# -*- coding: utf-8 -*-
# [影视]FreeOK www.freeok.in MacCMS站: /type/{slug} 列表、/vod/{id} 详情、/play/{id}-{线}-{集} 播放页取vid后 POST /jx/api.php 解码得直链 (2026-12-20 自行实测新写)
# 规格: 单文件 class Spider(base.spider) 三重import fallback、type=3五接口、
# 移动UA、单请求5s/总12s、静态栏目秒开、失败显示原因不空白、parse=0直连优先。
import sys, re, json, time, gzip, zlib, base64, hashlib, threading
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
BAD = re.compile(r'未成年|偷拍|乱伦|萝莉|幼女|loli|preteen|underage', re.I)

class Spider(_BaseSpider):
    NAME = 'FreeOK'
    CLASSES = [('home', '推荐'), ('dianying', '电影'), ('juji', '剧集'), ('dongman', '动漫'), ('zongyi', '综艺'), ('shuangju', '短剧')]
    def __init__(self):
        try: super(Spider, self).__init__()
        except Exception: pass
        self._meta = {}; self._last_err = ''; self._deadline = 0
    def getDependence(self): return []
    def getName(self): return self.NAME
    def destroy(self): return None
    def action(self, action): return {}
    def liveContent(self, url=''): return ''
    def init(self, extend=''): pass
    def _clean(self, s):
        if isinstance(s, (list, tuple)): s = ', '.join(str(x) for x in s)
        return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', str(s or '')))).strip()
    def _ep(self, s):
        return self._clean(s).replace('$', ' ').replace('#', ' ')[:40] or '播放'
    def _fail(self, why=''):
        return {'vod_id': 'fail', 'vod_name': '加载失败: ' + (why or self._last_err or '网络超时'),
                'vod_pic': '', 'vod_remarks': '下拉刷新重试'}
    def _page(self, items, pg, pagecount=None):
        items = [i for i in items if i]
        if not items:
            return {'list': [self._fail()], 'page': pg, 'pagecount': 1, 'limit': 0, 'total': 0}
        return {'list': items, 'page': pg,
                'pagecount': pagecount if pagecount else (999 if len(items) >= 20 else pg),
                'limit': len(items), 'total': 9999}
    def _begin(self): self._deadline = time.time() + 12
    def _timeout(self):
        left = self._deadline - time.time() if self._deadline else 12
        return max(1.0, min(5.0, left))
    def _http(self, url, referer=None, headers=None, data=None):
        hdrs = {'User-Agent': UA, 'Accept': 'text/html,application/json,*/*',
                 'Accept-Language': 'zh-CN,zh;q=0.9'}
        if referer: hdrs['Referer'] = referer
        if headers: hdrs.update(headers)
        body = urllib.parse.urlencode(data).encode() if isinstance(data, dict) else data
        if body is not None: hdrs.setdefault('Content-Type', 'application/x-www-form-urlencoded')
        errs = []
        fetch = getattr(self, 'fetch', None)
        if _BaseSpider is not object and callable(fetch) and body is None:
            try:
                r = fetch(url, headers=hdrs, timeout=self._timeout(), verify=False)
                text = getattr(r, 'text', None)
                if text is None and isinstance(r, dict):
                    text = r.get('content') or r.get('text') or ''
                code = getattr(r, 'status_code', None) or (r.get('code') if isinstance(r, dict) else 200)
                if text and (not code or int(code) < 400):
                    if 'cdndefend' in text[:2000]:
                        errs.append('站点浏览器验证拦截')
                    else:
                        return text
                else:
                    errs.append('HTTP %s' % code)
            except Exception as e:
                errs.append('%s %s' % (type(e).__name__, str(e)[:60]))
        if time.time() < (self._deadline or time.time() + 12):
            try:
                import requests as _rq
                r = _rq.request('POST' if body is not None else 'GET', url,
                                headers=hdrs, data=body, timeout=self._timeout(), verify=False)
                if r.text and 'cdndefend' in r.text[:2000]:
                    errs.append('站点浏览器验证拦截(HTTP %s)' % r.status_code)
                elif r.status_code < 400 and r.text:
                    return r.text
                else:
                    errs.append('HTTP %s' % r.status_code)
            except ImportError:
                pass
            except Exception as e:
                errs.append('%s %s' % (type(e).__name__, str(e)[:60]))
        if time.time() < (self._deadline or time.time() + 12) and not any('验证拦截' in x for x in errs):
            try:
                req = urllib.request.Request(url, headers=hdrs, data=body)
                with urllib.request.urlopen(req, timeout=self._timeout()) as r:
                    raw = r.read(8 * 1024 * 1024)
                    enc = (r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc: raw = gzip.decompress(raw)
                    elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    text = raw.decode('utf-8', 'ignore')
                    if 'cdndefend' in text[:2000]:
                        errs.append('站点浏览器验证拦截')
                    else:
                        return text
            except Exception as e:
                errs.append('%s %s' % (type(e).__name__, str(e)[:60]))
        self._last_err = next((e for e in errs if '验证拦截' in e), errs[-1] if errs else '网络超时')
        return ''
    def _json(self, url, referer=None, headers=None, data=None):
        text = self._http(url, referer, headers, data)
        if not text: return None
        t = text.strip()
        m = re.match(r'^[A-Za-z_$][\w$]*\((.*)\)\s*;?$', t, re.S)
        if m: t = m.group(1)
        try:
            d = json.loads(t)
            if isinstance(d, str):
                try: d = json.loads(d)
                except Exception: return d
            return d
        except Exception:
            self._last_err = '返回格式异常'
            return None
    def _abs(self, url, base=''):
        url = _html.unescape(str(url or '')).strip().replace('\\/', '/')
        if url.startswith('//'): return 'https:' + url
        if url.startswith('http'): return url
        if url.startswith('/'): return base + url
        return url
    def homeContent(self, filter=None):
        return {'class': [{'type_id': t, 'type_name': n} for t, n in self.CLASSES],
                'filters': {}, 'list': []}
    def homeVideoContent(self):
        try:
            lst = self.categoryContent(self.CLASSES[0][0], 1).get('list', [])
            if lst: return {'list': lst}
        except Exception: pass
        return {'list': [self._fail()]}
    def _play(self, url, referer, fmt='video/mp4'):
        header = {'User-Agent': UA, 'Referer': referer}
        url = _html.unescape(str(url or '')).strip().replace('\\/', '/')
        path = url.lower().split('?')[0]
        if url.startswith('http') and path.endswith(('.m3u8', '.mp4', '.mp3', '.m4a', '.flv', '.mkv')):
            if path.endswith('.m3u8'): fmt = 'application/x-mpegURL'
            elif path.endswith(('.mp3', '.m4a')): fmt = 'audio/mpeg'
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url, 'header': header, 'format': fmt}
        if url.startswith('http') and ('.m3u8' in url or '.mp4' in url or '.m4a' in url or '.mp3' in url):
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url, 'header': header, 'format': fmt}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': url or referer,
                'header': header, 'format': fmt}
    def isVideoFormat(self, url):
        return (url or '').lower().split('?')[0].endswith(
            ('.mp4', '.m3u8', '.mov', '.mkv', '.webm', '.mp3', '.m4a'))
    def manualVideoCheck(self): return True
    def localProxy(self, param):
        return [404, 'text/plain', b'Not Found', {}]

    HOST = 'https://www.freeok.in'
    def _cards(self, text):
        items, seen = [], set()
        for m in re.finditer(r'<a[^>]+href="(/vod/(\d+)\.html)"[^>]*>', text or ''):
            vid = m.group(2)
            if vid in seen: continue
            chunk = text[m.start():m.start() + 900]
            name = ''
            tm = re.search(r'title="([^"]+)"', m.group(0)) or re.search(r'class="module-poster-item-title"[^>]*>\s*([^<]+)', chunk) \
                or re.search(r'alt="([^"]+)"', chunk)
            if tm: name = self._clean(tm.group(1))
            if not name or BAD.search(name): continue
            pm = re.search(r'(?:data-original|data-src|src)="(https?://[^"]+\.(?:jpg|png|webp)[^"]*)"', chunk)
            rm = re.search(r'class="module-item-note"[^>]*>\s*([^<]*)', chunk)
            seen.add(vid)
            it = {'vod_id': vid, 'vod_name': name,
                  'vod_pic': self._abs(pm.group(1), self.HOST) if pm else '',
                  'vod_remarks': self._clean(rm.group(1)) if rm else ''}
            self._meta[vid] = it; items.append(it)
            if len(items) >= 60: break
        return items
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        self._begin()
        try:
            pg = max(1, int(pg or 1)); tid = str(tid)
            if tid == 'home':
                url = self.HOST + '/'
            elif pg <= 1:
                url = self.HOST + '/type/%s.html' % tid
            else:
                url = self.HOST + '/type/%s-%d.html' % (tid, pg)
            items = self._cards(self._http(url, self.HOST + '/'))
            if not items: self._last_err = self._last_err or '列表无数据'
            return self._page(items, pg)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def searchContent(self, key, quick=False, pg='1'):
        self._begin()
        try:
            pg = max(1, int(pg or 1))
            url = self.HOST + '/vodsearch.html?wd=' + urllib.parse.quote(str(key))
            if pg > 1: url += '&page=%d' % pg
            text = self._http(url, self.HOST + '/')
            items = self._cards(text)
            if not items and '人机验证' in (text or ''):
                self._last_err = '站内搜索有人机验证, 请用分类浏览'
            if not items: self._last_err = self._last_err or '搜索无结果(站内搜索验证)'
            return self._page(items, pg)
        except Exception as e:
            self._last_err = str(e)[:60]; return self._page([], 1)
    def detailContent(self, ids):
        self._begin()
        ids = ids if isinstance(ids, (list, tuple)) else [ids]
        out = []
        for vid in ids:
            vid = str(vid).strip()
            m = re.search(r'(\d+)', vid)
            vid = m.group(1) if m else vid
            if not vid or vid == 'fail': continue
            meta = self._meta.get(vid, {})
            text = self._http(self.HOST + '/vod/%s.html' % vid, self.HOST + '/')
            if not text:
                out.append(dict(meta, vod_id=vid,
                                vod_name=meta.get('vod_name') or '加载失败: ' + (self._last_err or '无数据'),
                                vod_play_from='播放', vod_play_url='重试$' + vid)); continue
            hm = re.search(r'<h1[^>]*>(.*?)</h1>', text, re.S)
            name = self._clean(hm.group(1)) if hm else meta.get('vod_name', vid)
            pm = re.search(r'property="og:image"[^>]+content="([^"]+)', text)
            groups = {}
            for mm in re.finditer(r'href="(/play/%s-(\d+)-(\d+)\.html)"[^>]*>(.*?)</a>' % vid, text, re.S):
                ep = self._ep(mm.group(4))
                if ep in ('立即播放', '播放'): ep = '第%s集' % mm.group(3)
                groups.setdefault(mm.group(2), {})[int(mm.group(3))] = ep + '$' + mm.group(1)
            lines, urls = [], []
            for sid in sorted(groups, key=int)[:4]:
                eps, seen_ep = [], set()
                for k in sorted(groups[sid]):
                    e = groups[sid][k]
                    if e.split('$')[0] in seen_ep: continue
                    seen_ep.add(e.split('$')[0]); eps.append(e)
                lines.append('线路' + sid); urls.append('#'.join(eps))
            if not lines: lines, urls = ['播放'], ['播放$/play/%s-1-1.html' % vid]
            dm = re.search(r'name="description"[^>]+content="([^"]+)', text)
            out.append({'vod_id': vid, 'vod_name': name,
                        'vod_pic': self._abs(pm.group(1), self.HOST) if pm else meta.get('vod_pic', ''),
                        'vod_remarks': meta.get('vod_remarks', ''),
                        'vod_content': self._clean(dm.group(1)) if dm else '',
                        'vod_play_from': '$$$'.join(lines), 'vod_play_url': '$$$'.join(urls)})
        return {'list': out}
    # 站内播放器 /jx/player.php 的两种地址编码, 按其公开JS逻辑自行实现
    _ALPHA = 'PXhw7UT1B0a9kQDKZsjIASmOezxYG4CHo5Jyfg2b8FLpEvRr3WtVnlqMidu6cN'
    def _decode_mode2(self, enc):
        try:
            s = base64.b64decode(enc).decode('latin-1', 'replace')
            out = []
            for i in range(1, len(s), 3):
                idx = self._ALPHA.find(s[i])
                out.append(s[i] if idx < 0 else self._ALPHA[(idx + 59) % 62])
            return ''.join(out)
        except Exception:
            return ''
    def _decode_mode1(self, enc):
        try:
            key = hashlib.md5(b'test').hexdigest()
            raw = base64.b64decode(enc)
            xored = bytes(raw[i] ^ ord(key[i % len(key)]) for i in range(len(raw)))
            parts = base64.b64decode(xored).decode('utf-8', 'replace').split('/')
            if len(parts) < 3: return ''
            table_val = json.loads(base64.b64decode(parts[0]).decode('utf-8'))
            table_idx = json.loads(base64.b64decode(parts[1]).decode('utf-8'))
            body = base64.b64decode('/'.join(parts[2:])).decode('utf-8', 'replace')
            out = []
            for ch in body:
                if ch.isalpha() and ch in table_val and ch in table_idx:
                    out.append(table_val[table_idx.index(ch)])
                else:
                    out.append(ch)
            return ''.join(out)
        except Exception:
            return ''
    def playerContent(self, flag, id, vipFlags=None):
        self._begin()
        url = str(id or '')
        if url.startswith('http') and ('.m3u8' in url or '.mp4' in url):
            return self._play(url, self.HOST + '/')
        page = self._abs(url, self.HOST) if url.startswith('/') else \
            self.HOST + '/play/%s-1-1.html' % re.sub(r'\D', '', url)
        text = self._http(page, self.HOST + '/')
        vid = ''
        if text:
            m = re.search(r'player_\w+\s*=\s*(\{.*?\})</script>', text, re.S)
            if m:
                try: vid = str(json.loads(m.group(1)).get('url') or '')
                except Exception: pass
            if not vid:
                m2 = re.search(r'"url"\s*:\s*"([^"]{40,})"', text)
                vid = m2.group(1) if m2 else ''
        if vid:
            if vid.startswith('http') and ('.m3u8' in vid or '.mp4' in vid):
                return self._play(vid, page)
            d = self._json(self.HOST + '/jx/api.php',
                           self.HOST + '/jx/player.php?vid=' + urllib.parse.quote(vid),
                           data={'vid': vid})
            data = (d or {}).get('data') or {}
            enc = str(data.get('url') or '')
            mode = str(data.get('urlmode') or '')
            real = ''
            if mode == '1': real = self._decode_mode1(enc)
            elif mode == '2': real = self._decode_mode2(enc)
            if not real.startswith('http'):
                for cand in (self._decode_mode1(enc), self._decode_mode2(enc)):
                    if cand.startswith('http'): real = cand; break
            if real.startswith('http'):
                return self._play(real, self.HOST + '/jx/player.php')
            self._last_err = '解析接口无直链'
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': page,
                'header': {'User-Agent': UA, 'Referer': self.HOST + '/'}, 'format': 'video/mp4'}
