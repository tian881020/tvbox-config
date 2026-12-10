#!/usr/bin/python
# -*- coding: utf-8 -*-
import re,json,requests
from lxml import etree
from base.spider import Spider

class Spider(Spider):
    def getName(self):return "看客"
    def init(self,extend=""):
        self.host="https://www.seesee.sbs"
        self.headers={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36","Referer":self.host+"/"}
        self.categories=[{"type_id":"20","type_name":"电影"},{"type_id":"37","type_name":"剧集"},{"type_id":"43","type_name":"动漫"},{"type_id":"45","type_name":"综艺"}]
        self.filters={"20":[{"key":"type","name":"分类","value":[{"n":"全部","v":""},{"n":"Netflix电影","v":"/vodtype/53.html"},{"n":"动作片","v":"/vodtype/21.html"},{"n":"喜剧片","v":"/vodtype/22.html"},{"n":"爱情片","v":"/vodtype/23.html"},{"n":"科幻片","v":"/vodtype/24.html"},{"n":"恐怖片","v":"/vodtype/25.html"},{"n":"剧情片","v":"/vodtype/26.html"},{"n":"战争片","v":"/vodtype/27.html"},{"n":"惊悚片","v":"/vodtype/28.html"},{"n":"犯罪片","v":"/vodtype/29.html"},{"n":"冒险篇","v":"/vodtype/30.html"},{"n":"动画片","v":"/vodtype/31.html"},{"n":"悬疑片","v":"/vodtype/32.html"},{"n":"武侠片","v":"/vodtype/33.html"},{"n":"奇幻片","v":"/vodtype/34.html"},{"n":"纪录片","v":"/vodtype/35.html"},{"n":"其他片","v":"/vodtype/36.html"}]}],"37":[{"key":"type","name":"分类","value":[{"n":"全部","v":""},{"n":"Netflix自制剧","v":"/vodtype/54.html"},{"n":"国产剧","v":"/vodtype/38.html"},{"n":"港台剧","v":"/vodtype/39.html"},{"n":"欧美剧","v":"/vodtype/40.html"},{"n":"日韩剧","v":"/vodtype/41.html"},{"n":"其他剧","v":"/vodtype/42.html"}]}],"43":[{"key":"type","name":"分类","value":[{"n":"全部","v":""},{"n":"动漫","v":"/vodtype/44.html"}]}],"45":[{"key":"type","name":"分类","value":[{"n":"全部","v":""},{"n":"综艺","v":"/vodtype/46.html"}]}]}

        # 预加载首页视频缓存
        self.video_cache={}
        try:
            html=self._get(self.host+"/")
            tree=etree.HTML(html)
            items=tree.xpath('//div[contains(@class,"vod-item")]//a[contains(@href,"/vodplay/")]')
            for item in items:
                href=item.get("href","")
                m=re.search(r'/vodplay/(\d+)-',href)
                if not m:continue
                vid=m.group(1)
                if vid in self.video_cache:continue
                title=item.get("title","")
                img=item.xpath('.//img/@src')
                pic=img[0] if img else ""
                remarks="".join(item.xpath('.//span[@class="remarks"]/text()')).strip()
                self.video_cache[vid]={"title":title,"pic":pic,"remark":remarks}
        except:pass
    def _get(self,url):
        try:r=requests.get(url,headers=self.headers,timeout=15);r.encoding=r.apparent_encoding or "utf-8";return r.text
        except:return ""
    def _fix(self,u):return "https:"+u if u and u.startswith("//") else self.host+u if u and u.startswith("/") else u or ""
    def _clean(self,t):return re.sub(r'\s+',' ',t or '').strip()
    def _parse_card(self,html):
        if not html:return []
        tree=etree.HTML(html);results,seen=[],set()
        items=tree.xpath('//div[contains(@class,"vod-item")]//a[contains(@href,"/vodplay/")]')
        for item in items:
            try:
                href=item.get("href","");m=re.search(r'/vodplay/(\d+)-',href)
                if not m or m.group(1) in seen:continue
                seen.add(m.group(1))
                img=item.xpath('.//img/@src')
                pic=self._fix(img[0]) if img else ""
                title=item.get("title","")
                remarks="".join(item.xpath('.//span[@class="remarks"]/text()')).strip()
                results.append({"vod_id":m.group(1),"vod_name":title,"vod_pic":pic,"vod_remarks":remarks})
            except:continue
        return results
    def homeContent(self,filter):
        html=self._get(self.host+"/")
        videos=self._parse_card(html)
        return {"class":self.categories,"list":videos[:24],"filters":self.filters}
    def categoryContent(self,tid,pg,filter,extend):
        base_url=None
        if extend:
            for k,v in extend.items():
                if v:
                    base_url=v
                    break
        if not base_url:
            if pg=="1":
                base_url=f"{self.host}/vodtype/{tid}.html"
            else:
                base_url=f"{self.host}/vodtype/{tid}-{pg}.html"
        else:
            base_url=self.host+base_url
            if pg!="1":
                base_url=base_url.replace('.html',f'-{pg}.html')
        html=self._get(base_url)
        if not html:
            return {"page":int(pg),"pagecount":1,"limit":30,"total":0,"list":[]}
        items=self._parse_card(html)
        pc=1 if len(items)<30 else 99
        return {"page":int(pg),"pagecount":pc,"limit":30,"total":len(items)*pc,"list":items}
    def detailContent(self,ids):
        result={"list":[]}
        for vid in ids:
            try:
                url=f"{self.host}/vodplay/{vid}-1-1.html"
                html=self._get(url)
                if not html:continue
                tree=etree.HTML(html)
                # 标题从 play-title 提取，去掉 " - xxx" 后缀
                pt_el=tree.xpath('//h1[@class="play-title"]/text()')
                if pt_el:
                    name=re.sub(r'\s*-\s*.*$','',pt_el[0]).strip()
                else:
                    name=vid
                # 封面和备注从首页缓存查找
                cache=self.video_cache.get(vid,{})
                pic=self._fix(cache.get("pic",""))
                remark=cache.get("remark","")
                # 多线路提取
                sources,episodes=[],[]
                tab_items=tree.xpath('//span[contains(@class,"source-tab-item")]')
                panes=tree.xpath('//div[contains(@class,"source-pane")]')
                for idx,(tab,pane) in enumerate(zip(tab_items,panes)):
                    src_name=tab.text.strip() if tab.text else f"线路{idx+1}"
                    btns=pane.xpath('.//a[contains(@class,"play-btn-item")]')
                    ep_list=[]
                    for b in btns:
                        eh=b.get("href","")
                        et=b.get("title","")
                        if et:
                            ep_list.append(f"{et}${eh}")
                    if ep_list:
                        sources.append(src_name)
                        episodes.append("#".join(ep_list))
                if not sources:
                    sources.append("默认线路")
                    episodes.append(f"播放${url}")
                result["list"].append({"vod_id":vid,"vod_name":name,"vod_pic":pic,"vod_remarks":remark,"vod_play_from":"$$$".join(sources),"vod_play_url":"$$$".join(episodes)})
            except:continue
        return result
    def searchContent(self,key,quick,pg="1"):
        if pg=="1":
            url=f"{self.host}/vodsearch/{key}-------------.html"
        else:
            url=f"{self.host}/vodsearch/{key}----------{pg}---.html"
        html=self._get(url)
        if not html:
            return {"list":[],"page":int(pg),"pagecount":1}
        items=self._parse_card(html)
        return {"list":items,"page":int(pg),"pagecount":1}
    def playerContent(self,flag,id,vipFlags):
        url=id if id.startswith("http") else self._fix(id)
        return {"parse":1,"url":url,"header":self.headers}
