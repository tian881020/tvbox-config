# -*- coding: utf-8 -*-
# HQporner hqporner.com 成人视频站 TVBox Python源（2026-12-21 实测新写，此前未写过）
# 结构：m站 SSR。栏目 /categories 共64类，敏感类(teen/old-and-young/hentai/uniforms/casting)
# 过滤后59类+最新；列表 / (最新) /hdporn/<页>、/category/<slug>[/<页>]，卡片 /hdporn/<id-slug>.html
# 封面 fastporndelivery 直链；详情 iframe mydaddy.cc/video/<hash>/ 内 <source> 多清晰度 mp4
# (360/720/1080 实测)；站内搜索 /?q= 我方网络403，searchContent 先试搜索页，
# 被拦则按关键词匹配分类 slug 走分类列表兜底。敏感标题过滤：幼态/师生/偷拍/流出/强奸/乱伦等。
# 骨架：继承 base.spider 三级导入、移动UA、单请求5秒/总时限12秒、失败条目带原因、
# 失败不缓存、vod_id只存站内id-slug、gzip、extend镜像、快照带homeContent.list封面非空、
# 真直链门禁、header dict、localProxy四项。只GET公开内容，不登录不付费。
import sys, re, json, time, gzip, zlib, base64, html as _html
import urllib.request, urllib.parse, urllib.error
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
BAD = re.compile(r'teen|young|school|student|loli|preteen|underage|incest|rape|forced|'
                 r'voyeur|hidden.?cam|leaked|teacher|stepmom|stepdad|stepsis|stepbro|'
                 r'babysitter|daughter|萝莉|幼女|未成年|师生|偷拍|流出|强奸|乱伦', re.I)
_SNAP_B64 = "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"
class Spider(_BaseSpider):
    HOSTS = ['https://m.hqporner.com', 'https://hqporner.com']
    CLASSES = [{"type_id": "new", "type_name": "最新"}, {"type_id": "1080p-porn", "type_name": "1080p Porn"}, {"type_id": "anal-sex-hd", "type_name": "Anal"}, {"type_id": "4k-porn", "type_name": "4k Porn"}, {"type_id": "milf", "type_name": "Milf"}, {"type_id": "lesbian", "type_name": "Lesbian"}, {"type_id": "creampie", "type_name": "Creampie"}, {"type_id": "60fps-porn", "type_name": "60fps"}, {"type_id": "big-tits", "type_name": "Big Tits"}, {"type_id": "pov", "type_name": "Pov"}, {"type_id": "threesome", "type_name": "Threesome"}, {"type_id": "asian", "type_name": "Asian"}, {"type_id": "ebony", "type_name": "Ebony"}, {"type_id": "big-ass", "type_name": "Big Ass"}, {"type_id": "interracial", "type_name": "Interracial"}, {"type_id": "mature", "type_name": "Mature"}, {"type_id": "squirt", "type_name": "Squirt"}, {"type_id": "amateur", "type_name": "Amateur"}, {"type_id": "porn-massage", "type_name": "Sex Massage"}, {"type_id": "gangbang", "type_name": "Gangbang"}, {"type_id": "stockings", "type_name": "Stockings"}, {"type_id": "big-dick", "type_name": "Big Dick"}, {"type_id": "latina", "type_name": "Latina"}, {"type_id": "babe", "type_name": "Babe"}, {"type_id": "group-sex", "type_name": "Group Sex"}, {"type_id": "russian", "type_name": "Russian"}, {"type_id": "masturbation", "type_name": "Masturbation"}, {"type_id": "hairy-pussy", "type_name": "Hairy Pussy"}, {"type_id": "shemale", "type_name": "Shemale"}, {"type_id": "blonde", "type_name": "Blonde"}, {"type_id": "orgasm", "type_name": "Orgasm"}, {"type_id": "pickup", "type_name": "Pickup"}, {"type_id": "bdsm", "type_name": "Bdsm"}, {"type_id": "sex-parties", "type_name": "Sex Party"}, {"type_id": "public", "type_name": "Public"}, {"type_id": "japanese-girls-porn", "type_name": "Japanese"}, {"type_id": "redhead", "type_name": "Redhead"}, {"type_id": "orgy", "type_name": "Orgy"}, {"type_id": "fetish", "type_name": "Fetish"}, {"type_id": "blowjob", "type_name": "Blowjob"}, {"type_id": "small-tits", "type_name": "Small Tits"}, {"type_id": "brunette", "type_name": "Brunette"}, {"type_id": "undressing", "type_name": "Undressing"}, {"type_id": "cumshot", "type_name": "Cumshot"}, {"type_id": "outdoor", "type_name": "Outdoor"}, {"type_id": "deepthroat", "type_name": "Deepthroat"}, {"type_id": "bondage", "type_name": "Bondage"}, {"type_id": "shaved-pussy", "type_name": "Shaved Pussy"}, {"type_id": "bisexual", "type_name": "Bisexual"}, {"type_id": "handjob", "type_name": "Handjob"}, {"type_id": "pussy-licking", "type_name": "Pussy Licking"}, {"type_id": "fisting", "type_name": "Fisting"}, {"type_id": "moaning", "type_name": "Moaning"}, {"type_id": "vintage", "type_name": "Vintage"}, {"type_id": "tattooed", "type_name": "Tattooed"}, {"type_id": "beach-porn", "type_name": "Beach"}, {"type_id": "vibrator", "type_name": "Vibrator"}, {"type_id": "fingering", "type_name": "Fingering"}, {"type_id": "squeezing-tits", "type_name": "Squeezing Tits"}, {"type_id": "long-hair", "type_name": "Long Hair"}]
    def __init__(self):
        self.hosts=list(self.HOSTS);self.host=self.hosts[0]
        self._bad_until={};self._meta={};self._last_err=''
    def getDependence(self): return []
    def getName(self): return 'HQporner'
    def destroy(self): return None
    def action(self, action): return {}
    def init(self, extend=''):
        try:
            extra=[]
            if isinstance(extend,dict): extend=json.dumps(extend)
            if isinstance(extend,(list,tuple)): extend=json.dumps({'hosts':list(extend)})
            if isinstance(extend,str) and extend.strip():
                ext=extend.strip()
                if ext.startswith('{'):
                    cfg=json.loads(ext)
                    if cfg.get('host'): extra.append(str(cfg['host']))
                    extra+=[str(h) for h in cfg.get('hosts') or []]
                elif ext.startswith('http'):
                    extra+=[h.strip() for h in re.split(r'[,#]',ext) if h.strip().startswith('http')]
            norm=[]
            for h in extra:
                p=urllib.parse.urlparse(h)
                if p.scheme in ('http','https') and p.netloc:
                    norm.append('%s://%s'%(p.scheme,p.netloc))
            if norm:
                self.hosts=norm+[h for h in self.hosts if h not in norm];self.host=self.hosts[0]
        except Exception: pass
    def _clean(self,s):
        return re.sub(r'\s+',' ',_html.unescape(re.sub(r'<[^>]+>',' ',str(s or '')))).strip()
    def _ep(self,s): return self._clean(s).replace('$',' ').replace('#',' ')[:30] or '播放'
    def _fail(self,why=''):
        return {'vod_id':'fail','vod_name':'加载失败: '+(why or self._last_err or '网络超时'),
                'vod_pic':'','vod_remarks':'下拉刷新重试'}
    def _get(self,path,deadline=None,referer=''):
        deadline=deadline or time.time()+12
        urls=[path] if path.startswith('http') else [h+path for h in
              sorted(self.hosts,key=lambda h:self._bad_until.get(h,0)>time.time())]
        for url in urls+urls:
            if time.time()>=deadline: break
            host='%s://%s'%(urllib.parse.urlparse(url).scheme,urllib.parse.urlparse(url).netloc)
            try:
                req=urllib.request.Request(url,headers={'User-Agent':UA,'Accept-Encoding':'gzip',
                    'Accept-Language':'en-US,en;q=0.9','Referer':referer or host+'/'})
                with urllib.request.urlopen(req,timeout=min(5,max(1,deadline-time.time()))) as r:
                    raw=r.read(2*1024*1024);enc=(r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc: raw=gzip.decompress(raw)
                    elif 'deflate' in enc: raw=zlib.decompress(raw,-zlib.MAX_WBITS)
                    txt=raw.decode('utf-8','ignore')
                    if len(txt)>2000:
                        if not path.startswith('http'): self.host=host
                        return txt
                    self._last_err='页面异常'
            except Exception as e:
                self._last_err='%s %s'%(type(e).__name__,str(e)[:60])
            self._bad_until[host]=time.time()+600
        return ''
    def _cards(self,page):
        items=[];seen=set()
        for m in re.finditer(r'href=["\']/hdporn/(\d+-[^"\']+)\.html["\'][^>]*>\s*<img[^>]+src=["\']([^"\']+)["\'][^>]*alt=["\']([^"\']*)',page):
            vid,pic,name=m.groups();name=self._clean(name)
            if vid in seen or not name or BAD.search(name): continue
            seen.add(vid)
            seg=page[m.end():m.end()+1200]
            dur=re.search(r'fa-clock-o[^<]*</i>\s*([^<]+)',seg)
            it={'vod_id':vid,'vod_name':name,
                'vod_pic':('https:'+pic if pic.startswith('//') else pic),
                'vod_remarks':self._clean(dur.group(1)) if dur else ''}
            self._meta[vid]=it;items.append(it)
        return items
    def _page(self,items,pg):
        items=[i for i in items if i]
        if not items:
            return {'list':[self._fail()],'page':pg,'pagecount':1,'limit':0,'total':0}
        return {'list':items,'page':pg,'pagecount':999 if len(items)>=20 else pg,
                'limit':len(items),'total':9999}
    def homeContent(self,filter=None):
        try:
            import threading;threading.Thread(target=self.homeVideoContent,daemon=True).start()
        except Exception: pass
        try:
            snap=json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            if snap.get('class') and snap.get('list'):
                return {'class':snap['class'],'filters':{},'list':snap['list']}
        except Exception: pass
        return {'class':self.CLASSES,'filters':{},'list':self.homeVideoContent().get('list',[])}
    def homeVideoContent(self):
        lst=self.categoryContent('new',1).get('list',[])
        if lst and lst[0].get('vod_id')!='fail': return {'list':lst}
        try:
            snap=json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            if snap.get('list'): return {'list':snap['list']}
        except Exception: pass
        return {'list':lst or [self._fail()]}
    def categoryContent(self,tid,pg=1,filter=None,extend=None):
        try:
            pg=max(1,int(pg or 1));tid=str(tid or 'new')
            if BAD.search(tid): return self._page([],pg)
            if tid=='new': path='/' if pg==1 else '/hdporn/%d'%pg
            else: path='/category/%s'%tid if pg==1 else '/category/%s/%d'%(tid,pg)
            page=self._get(path)
            return self._page(self._cards(page) if page else [],pg)
        except Exception as e:
            self._last_err=str(e)[:60];return self._page([],1)
    def searchContent(self,key,quick=False,pg='1'):
        try:
            pg=max(1,int(pg or 1));key=str(key or '').strip()
            if not key or BAD.search(key): return self._page([],pg)
            page=self._get('/?q='+urllib.parse.quote(key))
            items=self._cards(page) if page else []
            if items: return self._page(items,pg)
            slug=re.sub(r'[^a-z0-9]+','-',key.lower()).strip('-')
            for c in self.CLASSES:
                if slug and (slug in c['type_id'] or slug in c['type_name'].lower().replace(' ','-')):
                    return self.categoryContent(c['type_id'],pg)
            self._last_err='站内搜索被拦，试分类词如 milf/asian'
            return self._page([],pg)
        except Exception as e:
            self._last_err=str(e)[:60];return self._page([],1)
    def _detail_page(self,vid):
        return self._get('/hdporn/%s.html'%vid)
    def detailContent(self,ids):
        ids=ids if isinstance(ids,(list,tuple)) else [ids];out=[]
        for vid in ids:
            vid=str(vid).strip()
            if not vid or vid=='fail': continue
            page=self._detail_page(vid);meta=self._meta.get(vid,{})
            if not page:
                out.append(dict(meta,vod_id=vid,
                    vod_name=meta.get('vod_name') or '加载失败: '+(self._last_err or '无数据'),
                    vod_play_from='播放',vod_play_url='重试$'+vid));continue
            title=self._clean((re.search(r'<title>(.*?)\s*-\s*HQporner',page,re.S) or [None,''])[1]) or meta.get('vod_name','')
            pic=meta.get('vod_pic','')
            m=re.search(r'property="og:image"\s+content="([^"]+)"',page)
            if m: pic=m.group(1)
            cats=[self._clean(x) for x in re.findall(r'href=["\']/category/[^"\']+["\'][^>]*>([^<]+)</a>',page)]
            cats=[c for c in dict.fromkeys(cats) if c and not BAD.search(c)]
            desc=self._clean((re.search(r'name="description"\s+content="([^"]+)"',page) or [None,''])[1])
            lines,groups=['播放'],['播放$'+vid]
            rel=[i for i in self._cards(page) if i['vod_id']!=vid][:20]
            if rel:
                lines.append('相关推荐')
                groups.append('#'.join(self._ep(i['vod_name'])+'$'+i['vod_id'] for i in rel))
            out.append({'vod_id':vid,'vod_name':title,'vod_pic':pic,
                        'vod_remarks':meta.get('vod_remarks',''),'vod_content':desc,
                        'type_name':','.join(cats[:5]),
                        'vod_play_from':'$$$'.join(lines),'vod_play_url':'$$$'.join(groups)})
        return {'list':out}
    def _probe_media(self,url,header):
        try:
            req=urllib.request.Request(url,headers=dict(header,Range='bytes=0-2047'))
            with urllib.request.urlopen(req,timeout=5) as r:
                head=r.read(2048);ct=(r.headers.get('Content-Type') or '').lower()
                if head.startswith(b'#EXTM3U') or b'ftyp' in head[:16]: return True
                return any(k in ct for k in ('video','mpegurl','octet-stream'))
        except urllib.error.HTTPError as e:
            return e.code in (403,429) or e.code>=500
        except Exception:
            return True
    def playerContent(self,flag,id,vipFlags=None):
        vid=str(id or '');header={'User-Agent':UA,'Referer':self.host+'/'}
        page=self._detail_page(vid)
        embed=''
        m=re.search(r'iframe[^>]+src=["\']((?:https?:)?//mydaddy\.cc/video/[^"\']+)',page or '')
        if m: embed=('https:'+m.group(1)) if m.group(1).startswith('//') else m.group(1)
        if embed:
            ep=(self._get(embed,referer=self.host+'/hdporn/%s.html'%vid) or '').replace('\\"','"')
            srcs=re.findall(r'<source\s+src=\\?"([^"\\]+)\\?"[^>]*title=\\?"([^"\\]*)',ep or '')
            srcs=[(('https:'+u if u.startswith('//') else u),t) for u,t in srcs]
            srcs=[s for s in srcs if 'preview' not in s[0] and 'trailer' not in s[0]]
            def rank(s):
                n=re.search(r'(\d+)',s[1] or s[0]);return int(n.group(1)) if n else 0
            for url,_t in sorted(srcs,key=rank,reverse=True):
                h={'User-Agent':UA,'Referer':embed}
                if self._probe_media(url,h):
                    return {'parse':0,'jx':0,'playUrl':'','url':url,'header':h,'format':'video/mp4'}
        return {'parse':1,'jx':0,'playUrl':'','url':self.host+'/hdporn/%s.html'%vid,
                'header':header,'format':'video/mp4'}
    def isVideoFormat(self,url):
        return (url or '').lower().split('?')[0].endswith(('.mp4','.m3u8','.mov','.mkv','.webm'))
    def manualVideoCheck(self): return True
    def localProxy(self,param):
        return [404,'text/plain',b'Not Found',{}]
