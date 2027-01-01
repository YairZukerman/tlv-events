import json,re,datetime as dt
from zoneinfo import ZoneInfo
from urllib.parse import urljoin,unquote
import requests
from bs4 import BeautifulSoup

TODAY=dt.datetime.now(ZoneInfo('Asia/Jerusalem')).date()
END=TODAY+dt.timedelta(days=31)
HEAD={'User-Agent':'Mozilla/5.0 (compatible; tlv-events/1.0)'}
DATE=re.compile(r'(?<!\d)(\d{1,2})[./-](\d{1,2})(?:[./-](\d{4}|\d{2}))?(?!\d)')
TIME=re.compile(r'(?<!\d)([01]?\d|2[0-3]):([0-5]\d)')

def soup(url):
    r=requests.get(url,headers=HEAD,timeout=30); r.raise_for_status()
    r.encoding='utf-8'; return BeautifulSoup(r.text,'html.parser')

def text(n): return ' '.join(n.get_text(' ',strip=True).split())

def date_of(m):
    d,mo,y=int(m[1]),int(m[2]),m[3]
    try:
        if y: return dt.date(int(y)+(2000 if len(y)==2 else 0),mo,d)
        x=dt.date(TODAY.year,mo,d)
        return x if x>=TODAY-dt.timedelta(30) else x.replace(year=x.year+1)
    except ValueError: return None

def card(a,marker,need_time=False):
    """Smallest block around the link that holds a date (and a time, if needed), for one event only."""
    n,fallback=a,None
    for _ in range(9):
        if n is None: break
        links={unquote(x['href']) for x in n.select(f'a[href*="{marker}"]')}
        if len(links)>1: break
        t=text(n)
        if DATE.search(t):
            fallback=fallback if fallback is not None else n
            if not need_time or TIME.search(t): return n
        n=n.parent
    return fallback

def full_title(link,short):
    """The Levontin listing cuts long names, so read the name from the event page."""
    try:
        page=soup(link)
        h=page.find('meta',property='og:title')
        t=h['content'] if h else text(page.find('h1') or page.title)
        return re.split(r'\s+[–-]\s+(?:Levontin|לבונטין|מועדון)',t)[0].replace('|','/').strip() or short
    except Exception as e:
        print('title',link,e); return short

def collect(venue,url,marker,cat):
    out={}
    for a in soup(url).select(f'a[href*="{marker}"]'):
        c=card(a,marker,venue=='l')
        if c is None: continue
        t=text(c); link=urljoin(url,a['href'])
        title=a.get('title') or text(a.find(['h2','h3','h4','strong']) or a)
        title=DATE.split(title)[0]
        title=re.split(r' (?:הופעות|מסיבות|סטנד-אפ|הרצאות|פודקאסטים לייב) ',title)[0]
        title=re.sub(r'\s*(יום \S+?)?\s*,?\s*$','',title).replace('|','/').strip()
        if len(title)<2 or title.startswith('http') or title=='כרטיסים': continue
        times=sorted({f'{int(h):02d}{m}' for h,m in TIME.findall(t)})[:2]
        if venue=='l': times=times[-1:]
        sold='1' if re.search(r'sold ?out|אזל',str(c),re.I) else ''
        found=list(DATE.finditer(t))
        if venue=='l': found=found[-1:]
        elif venue!='t': found=found[:1]
        for m in found:
            d=date_of(m)
            if d and TODAY<=d<=END:
                key=(d,link)
                if key in out and out[key].split('|')[3]!='m' and cat(title,t)=='m': continue
                out[key]=f'{d:%Y%m%d}|{",".join(times)}|{venue}|{cat(title,t)}|{title}|{link}|{sold}'
    if venue=='l':
        names={}
        for k,row in out.items():
            f=row.split('|'); link=f[5]
            if link not in names: names[link]=full_title(link,f[4])
            f[4]=names[link]; out[k]='|'.join(f)
    if venue=='r':
        try:
            films={urljoin(url,a['href']) for a in soup(url+'movies/').select('a[href*="/product/"]')}
            for k,row in out.items():
                f=row.split('|')
                if f[5] in films: f[3]='f'; out[k]='|'.join(f)
        except Exception as e: print('movies',e)
        try:
            room={urljoin(url,x['href']) for x in soup(url+'hamartef/').select('a[href*="/product/"]')}
            for k,row in out.items():
                f=row.split('|')
                if f[5] in room:
                    if 'מרתף' not in f[4]: f[4]+=' (במרתף)'
                    f[3]='m'; out[k]='|'.join(f)
        except Exception as e: print('hamartef',e)
    return list(out.values())

def guess(title,t):
    s=title+' '+t
    for words,c in [(('סטנדאפ','סטנד אפ','סטנד-אפ'),'s'),(('מסיבת','מסיבות','PARTY'),'p'),(('ילדים',),'k'),(('הרצאה','הרצאות'),'a'),(('מחזה','מחזמר','קומדיה','תיאטרון','מחול'),'h')]:
        if any(w in s for w in words): return c
    return 'm'

SITES={
 'l':('https://levontin7.com/','/events/',lambda a,b:'m'),
 'o':('https://ozentelaviv.com/','/event/',guess),
 'r':('https://radical.org.il/calendar/','/product/',lambda a,b:'m' if 'מרתף' in a else 'a'),
 'z':('https://www.tzavta.co.il/shows','/event/',guess),
 't':('https://www.hatarbut.co.il/events/category/%D7%94%D7%95%D7%A4%D7%A2%D7%95%D7%AA-%D7%95%D7%9E%D7%95%D7%96%D7%99%D7%A7%D7%94/','/events/event/',guess),
}

def hameretz():
    out=[]
    base='https://hameretz2.org/schedule/'
    seen=set()
    for a in soup(base).select('a[href*="/e/"]'):
        m=re.match(r'^(.*) · (\d{1,2})\.(\d{1,2})$',text(a))
        link=urljoin(base,a['href'])
        if not m or link in seen: continue
        seen.add(link)
        d=date_of(DATE.search(f'{m[2]}.{m[3]}'))
        if not d or not TODAY<=d<=END: continue
        show=doors=desc=''
        try:
            page=soup(link); t=text(page)
            x=re.search(r'ב(?:ינואר|פברואר|מרץ|אפריל|מאי|יוני|יולי|אוגוסט|ספטמבר|אוקטובר|נובמבר|דצמבר)\s*·\s*(\d{1,2}:\d\d)',t)
            y=re.search(r'(\d{1,2}:\d\d)\s*דלתות',t)
            show=x[1].replace(':','').zfill(4) if x else ''
            doors=y[1].replace(':','').zfill(4) if y else ''
            meta=page.find('meta',attrs={'name':'description'})
            desc=meta['content'].split('.')[0] if meta else ''
        except Exception as e: print('h page',link,e)
        title=m[1].replace('|','/').strip()
        cat='p' if 'מסיב' in desc else 'f' if 'הקרנ' in desc or 'סרט' in desc else 'm' if 'הופעה' in desc else guess(title,desc)
        out.append(f'{d:%Y%m%d}|{show}|h|{cat}|{title}|{link}||{doors}')
    return out

def teder():
    """The Teder list is drawn by JavaScript, so a real (headless) browser is needed."""
    from playwright.sync_api import sync_playwright
    base='https://www.teder.fm/home'
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page(locale='he-IL')
        page.goto(base,wait_until='networkidle',timeout=60000)
        page.wait_for_timeout(4000)
        doc=BeautifulSoup(page.content(),'html.parser')
        browser.close()
    out={}
    for a in doc.select('a[href*="/events/"]'):
        c=card(a,'/events/',True)
        if c is None: continue
        t=text(c); m=DATE.search(t)
        d=date_of(m) if m else None
        if not d or not TODAY<=d<=END: continue
        title=a.find(['h1','h2','h3','h4'])
        title=text(title) if title else re.split(r'[-·]?\s*יום \S+',text(a))[0]
        title=title.strip(' -·').replace('|','/')
        if len(title)<2 or title=='פרטים נוספים': continue
        x=TIME.search(t); link=urljoin(base,a['href'])
        out[(d,link)]=f'{d:%Y%m%d}|{x[1].zfill(2)+x[2] if x else ""}|d|{guess(title,t)}|{title}|{link}|'
    return list(out.values())

def barby():
    """Barby's page loads its shows from an internal JSON address; read it through a real browser."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page(locale='he-IL')
        with page.expect_response(lambda r:'/api/shows/find' in r.url,timeout=60000) as res:
            page.goto('https://barby.co.il/',wait_until='domcontentloaded',timeout=60000)
        shows=res.value.json()['returnShow']['show']
        browser.close()
    print('b received',len(shows),'items; without a date:',sum(not x.get('showDate') for x in shows))
    out=[]
    for x in shows:
        found=DATE.search(x.get('showDate') or '')
        d=date_of(found) if found else None
        if not d or not TODAY<=d<=END or not x.get('showId') or not x.get('showName'): continue
        m=TIME.search(x.get('showTime') or '')
        # The listed time is when the doors open; Barby states that shows start an hour later.
        doors=f'{int(m[1]):02d}{m[2]}' if m else ''
        show=f'{(int(m[1])+1)%24:02d}{m[2]}' if m else ''
        title=' '.join(x['showName'].split()).replace('|','/')
        out.append(f'{d:%Y%m%d}|{show}|b|{guess(title,"")}|{title}|https://barby.co.il/show/{x["showId"]}||{doors}')
    return out

MONTHS='ינואר פברואר מרץ אפריל מאי יוני יולי אוגוסט ספטמבר אוקטובר נובמבר דצמבר'.split()

def row(d,show,v,cat,title,link,sold='',doors=''):
    if not d or not TODAY<=d<=END: return None
    title=' '.join(title.split()).replace('|','/')
    return f'{d:%Y%m%d}|{show.replace(":","")}|{v}|{cat}|{title}|{link.replace("|","%7C")}|{sold}|{doors.replace(":","")}'

def make(y,m,d):
    try: return dt.date(int(y),int(m),int(d))
    except ValueError: return None

def amama():
    url='https://www.goshow.co.il/pages/place/1780'; out={}
    for li in soup(url).select('li'):
        m=re.search(r'(\d\d)\.(\d\d)\.(\d{4})\s*בשעה\s*(\d{1,2}:\d\d)',text(li))
        a=next((a for a in li.select('a[href*="/event/"]') if text(a)),None)
        if not m or not a: continue
        r=row(make(m[3],m[2],m[1]),m[4].zfill(5),'a','m',text(a).strip('* '),urljoin(url,a['href']))
        if r: out[r]=1
    return list(out)

def shablul():
    url='https://shablul.smarticket.co.il/'; out={}
    when=re.compile(r'פרטים נוספים (.*?) שבלול ביום \S+, (\d{1,2}) ב('+'|'.join(MONTHS)+r') (\d{4}) בשעה (\d{1,2}:\d\d)')
    for a in soup(url).select('a[href*="?id="]'):
        t=text(a); m=when.search(t)
        if not m: continue
        r=row(make(m[4],MONTHS.index(m[3])+1,m[2]),m[5].zfill(5),'s','m',m[1],urljoin(url,a['href']),'1' if 'אזלו' in t else '')
        if r: out[r]=1
    return list(out)

def bargiora():
    """Only the first shows are on the page; the rest appear after pressing 'load more'."""
    from playwright.sync_api import sync_playwright
    url='https://bar-giyora.co.il/'
    with sync_playwright() as p:
        browser=p.chromium.launch(); page=browser.new_page(locale='he-IL')
        page.goto(url,wait_until='domcontentloaded',timeout=60000); page.wait_for_timeout(5000)
        for _ in range(12):
            try:
                page.get_by_text('טען עוד').first.click(timeout=4000); page.wait_for_timeout(2500)
            except Exception: break
        doc=BeautifulSoup(page.content(),'html.parser'); browser.close()
    out={}
    for a in doc.select('a[href*="/product/"]'):
        if len(text(a))<2 or text(a)=='כרטיסים': continue
        c=card(a,'/product/',True)
        if c is None: continue
        t=text(c); m=re.search(r'(\d\d)\.(\d\d)\.(\d{4})',t); h=re.search(r'דלתות:?\s*(\d{1,2}:\d\d)',t)
        if not m: continue
        cat='s' if 'סטנדאפ' in t else guess(text(a),t)
        r=row(make(m[3],m[2],m[1]),'','g',cat,text(a),urljoin(url,a['href']),'1' if 'אזלו' in t else '',h[1].zfill(5) if h else '')
        if r: out[r]=1
    return list(out)

def unicorn():
    url='https://theunicorn.co.il/calendar/'; out={}
    for a in soup(url).select('a[href*="/event/"]'):
        c=card(a,'/event/')
        if c is None: continue
        t=text(c); m=DATE.search(t); d=date_of(m) if m else None
        link=urljoin(url,a['href'])
        if not d or not TODAY<=d<=END or (d,link) in out: continue
        title=unquote(link.rstrip('/').split('/')[-1]).replace('-',' '); show=''
        try:
            page=soup(link); og=page.find('meta',property='og:title')
            if og: title=re.split(r'\s+[-–]\s+The Unicorn',og['content'])[0]
            h=re.search(r'(?:דלתות|פתיחה|שעה|בשעה)\D{0,15}?(\d{1,2}:\d\d)',text(page))
            show=h[1].zfill(5) if h else ''
        except Exception as e: print('u page',link,e)
        cat='p' if 'dance' in t.lower() else 'a' if 'Inspiration' in t else 'm'
        out[(d,link)]=row(d,'','u',cat,title,link,'',show)
    return list(out.values())

def traklin():
    url='https://traklinlive.co.il/'; out={}
    for a in soup(url).select('a[href*="/event/"]'):
        t=text(a)
        m=re.search(r'^(.*?) (\d\d)\.(\d\d)\.(\d\d) \S+ · (\d\d:\d\d)',t)
        if not m: continue
        h=re.search(r'דלתות (\d\d:\d\d)',t)
        doors=h[1] if h and h[1]<=m[5] else ''
        r=row(make('20'+m[4],m[3],m[2]),m[5],'k',guess(m[1],t),m[1],urljoin(url,a['href']),'',doors)
        if r: out[r]=1
    return list(out)

def ariela():
    base='https://ariela.today/events'; out={}
    pat=re.compile(r'^(\d\d) / (\d\d) / (\d\d) (.*?) יום (?:ראשון|שני|שלישי|רביעי|חמישי|שישי|שבת)(?: · (\d{1,2}:\d\d))?(?: · (.*?))? לפרטים')
    for n in range(1,21):
        found=[]
        for a in soup(base if n==1 else f'{base}/page:{n}').select('a[href]'):
            m=pat.search(text(a))
            if not m: continue
            d=make('20'+m[1],m[2],m[3]); found.append(d)
            title=m[4]+(f' ({m[6]})' if m[6] else '')
            s=title+' '+a['href']
            cat='k' if any(w in s for w in ('שעת סיפור','סיפור לשעת','לילדים','kids','infants','תיאטרון השעה')) else 'h' if 'תיאטרון' in s else 'a'
            r=row(d,(m[5] or '').zfill(5) if m[5] else '','e',cat,title,urljoin(base,a['href']))
            if r: out[r]=1
        if not found or all(d and d>END for d in found): break
    return list(out)

def tmuna():
    url='https://www.tmu-na.org.il/?pg=show'; out={}; day=None
    cats={'מחול':'h','תיאטרון':'h','ילדים':'k','ספרות':'a','מוסיקה':'m','מוזיקה':'m'}
    for tr in soup(url).select('tr'):
        if tr.find('tr'): continue
        cells=[text(td) for td in tr.find_all('td')]
        a=tr.select_one('a[href*="ArticleID="]')
        m=next((x for x in (re.match(r'^(\d\d)/(\d\d)/(\d{4})',c) for c in cells) if x),None)
        if m: day=make(m[3],m[2],m[1])
        if not a or not text(a): continue
        show=next((c for c in cells if re.fullmatch(r'\d{1,2}:\d\d',c)),'')
        cat=next((v for c in cells for k,v in cats.items() if c==k),None) or guess(text(a),'')
        r=row(day,show.zfill(5) if show else '','n',cat,text(a),urljoin(url,a['href']),'1' if any('אזלו' in c for c in cells) else '')
        if r: out[r]=1
    return list(out)

def annette():
    url='https://fbmc.co.il/flagship/studio-annette/'; out={}; times={}
    for a in soup(url).select('a[href*="/show/"]'):
        c=card(a,'/show/')
        if c is None: continue
        m=DATE.search(text(c)); d=date_of(m) if m else None
        link=urljoin(url,a['href'])
        if not d or not TODAY<=d<=END or (d,link) in out: continue
        h=c.find(['h1','h2','h3','h4']); title=text(h) if h else text(a)
        if len(title)<3 or title in ('כרטיסים','פרטים נוספים','לפרטים','לרכישה'): title=unquote(link.rstrip('/').split('/')[-1]).replace('-',' ')
        if link not in times:
            times[link]=''
            try:
                x=re.search(r'(?:בשעה|שעה|\d{4}\s*[|,·-])\D{0,5}?(\d{1,2}:\d\d)',text(soup(link)))
                if x: times[link]=x[1].zfill(5)
            except Exception as e: print('x page',link,e)
        out[(d,link)]=row(d,times[link],'x','m',title,link)
    return list(out.values())

def haezor():
    """Dates here are written with Hebrew month names, without a year."""
    url='https://haezor.com/%d7%9c%d7%95%d7%97-%d7%94%d7%95%d7%a4%d7%a2%d7%95%d7%aa/'; out={}
    when=re.compile(r'(?<!\d)(\d{1,2}) ב('+'|'.join(MONTHS)+')')
    for a in soup(url).select('a[href*="/events/"]'):
        title=text(a); n=a
        if len(title)<2: continue
        for _ in range(8):
            if n is None or len({unquote(x['href']) for x in n.select('a[href*="/events/"]')})>1: break
            t=text(n); m=when.search(t)
            if m and TIME.search(t):
                d=date_of(DATE.search(f'{m[1]}.{MONTHS.index(m[2])+1}'))
                h=TIME.search(t); link=urljoin(url,a['href'])
                r=row(d,h[1].zfill(2)+h[2],'i',guess(title,t),title,link,'1' if 'אזל' in t else '')
                if r: out[(d,link)]=r
                break
            n=n.parent
    return list(out.values())

def loft():
    url='https://guitarloft.co.il/%d7%9c%d7%95%d7%97-%d7%9e%d7%95%d7%a4%d7%a2%d7%99%d7%9d/'; out={}; pages={}
    for a in soup(url).select('a[href*="/product/"]'):
        c=card(a,'/product/')
        if c is None: continue
        t=text(c); m=DATE.search(t); d=date_of(m) if m else None
        link=urljoin(url,a['href'])
        if not d or not TODAY<=d<=END or (d,link) in out: continue
        if link not in pages:
            title=text(a); show=doors=''
            try:
                page=soup(link); h=page.find('h1')
                if h: title=text(h)
                body=text(page.select_one('div.product') or page)
                x=re.search(r'דלתות\D{0,12}?(\d{1,2}:\d\d)',body); y=re.search(r'(?:מופע|הופעה|תחילת|בשעה|שעה)\D{0,12}?(\d{1,2}:\d\d)',body)
                doors=x[1].zfill(5) if x else ''; show=y[1].zfill(5) if y else ''
            except Exception as e: print('j page',link,e)
            pages[link]=(title,show,doors)
        title,show,doors=pages[link]
        if len(title)<2: continue
        r=row(d,show,'j',guess(title,''),title,link,'1' if 'אזל' in t else '',doors)
        if r: out[(d,link)]=r
    return list(out.values())

def main():
    path='site/events.json'
    old=json.load(open(path,encoding='utf-8'))
    rows,stale=[],[]
    jobs={v:(lambda v=v,a=a: collect(v,*a)) for v,a in SITES.items()}
    jobs.update(h=hameretz,d=teder,b=barby,a=amama,s=shablul,g=bargiora,u=unicorn,k=traklin,e=ariela,n=tmuna,x=annette,i=haezor,j=loft)
    for v,job in jobs.items():
        try: new=job()
        except Exception as e:
            print(v,'ERROR',e); new=[]
        print(v,len(new),'events'); print(*new[:3],sep='\n')
        if not new:
            stale.append(v)
            new=[r for r in old['rows'] if r.split('|')[2]==v]
        rows+=new
    json.dump({'updated':f'{TODAY:%d.%m.%Y}','stale':stale,'rows':sorted(rows)},open(path,'w',encoding='utf-8'),ensure_ascii=False,indent=0)

if __name__=='__main__': main()
