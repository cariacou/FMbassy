"""Italy: towns (GeoNames) and frequency tables in the pages kept in <cache>/it2/. parse(text) -> [(kHz, region, places, raw)]."""
import collections
import hashlib
import html
import io
import json
import os
import re
import unicodedata
import zipfile
from urllib.parse import quote, urljoin

from common import CACHE

IT2 = os.path.join(os.path.dirname(CACHE), "it2")
P = os.path.join(IT2, "pages")


D=IT2;J=os.path.join(D,'geo','gaz.json')
def plain(s):
    s=''.join(c for c in unicodedata.normalize('NFD',s) if not unicodedata.combining(c)).lower()
    return re.sub(r'[^a-z0-9]','',s)
A1={'01':'65','02':'77','03':'78','04':'72','05':'45','06':'36','07':'62','08':'42','09':'25','10':'57','11':'67','12':'21','13':'75','14':'88','15':'82','16':'52','17':'32','18':'55','19':'23','20':'34'}
REG={'21':'Piemonte','23':"Valle d'Aosta",'25':'Lombardia','32':'Trentino-Alto Adige','34':'Veneto','36':'Friuli Venezia Giulia','42':'Liguria','45':'Emilia-Romagna','52':'Toscana','55':'Umbria','57':'Marche','62':'Lazio','65':'Abruzzo','67':'Molise','72':'Campania','75':'Puglia','77':'Basilicata','78':'Calabria','82':'Sicilia','88':'Sardegna'}
def build():
    z=zipfile.ZipFile(os.path.join(D,'geo','IT.zip'));G=collections.defaultdict(dict);adm={};prov={}
    for l in io.TextIOWrapper(z.open('IT.txt'),encoding='utf-8'):
        c=l.rstrip('\n').split('\t');_,name,asc,alt,la,lo,cl,co=c[:8];a1,a2,a3=c[10:13];pop=int(c[14] or 0)
        if a1 not in A1: continue
        if cl=='P' and co!='PPLQ' or co in('ADM3','ADM2'):
            if co=='ADM2': prov[a2]=name
            w=pop+({'ADM3':50,'PPLA':10**6,'PPLA2':10**6,'PPLC':10**7,'PPLA3':5000}.get(co,0))
            rec=(name,a2,A1[a1],round(float(la),2),round(float(lo),2),w)
            if co=='ADM2': continue
            names={name}|({x for x in alt.split(',') if re.fullmatch(r"[A-Za-zÀ-ÿ' /-]{3,40}",x)} if co in('ADM3','PPLA3','PPLA2','PPLA','PPLC') else set())
            for n in names:
                k=plain(n)
                if not k: continue
                if n!=name: r2=rec[:5]+(pop//50,)
                else: r2=rec
                o=G[k].get((a2))
                if o is None or o[5]<r2[5]: G[k][a2]=r2
    json.dump({k:sorted(v.values(),key=lambda r:-r[5]) for k,v in G.items()},open(J,'w'))
    json.dump(prov,open(os.path.join(D,'geo','prov.json'),'w'))
if not os.path.exists(J): build()
G=json.load(open(J));PROV=json.load(open(os.path.join(D,'geo','prov.json')))
def find(name,region=None,prov=None,minw=0):
    r=[x for x in G.get(plain(name),[]) if (not region or x[2]==region) and (not prov or x[1]==prov) and x[5]>=minw]
    return r[0] if r else None

def path(url): return os.path.join(P,hashlib.sha1(url.encode()).hexdigest()[:16])

def text(b):
    t=b.decode('utf-8','replace')
    if t.count('\ufffd')>5: t=b.decode('cp1252','replace')
    import html
    t=re.sub(r'(?is)<(script|style|svg|noscript)\b.*?</\1>','',t)
    t=re.sub(r'(?i)<(br|/p|/div|/li|/tr|/h\d|/option|/section|p|tr|li)\b[^>]*>','\n',t);t=re.sub(r'(?i)</t[dh]>','\t',t)
    t=html.unescape(re.sub(r'<[^>]+>',' ',t));t=re.sub(r'[ \xa0]+',' ',t);return re.sub(r'\s*\n\s*','\n',t)

R=re.compile(r'(?<![\d.,:/])(8[7-9]|9\d|10[0-8])\s?[.,]\s?(\d{1,3})(?![\d]|[.,]\d)')
def freqs(l):
    out=[]
    for m in R.finditer(l):
        d=(m[2]+'00')[:3];k=int(m[1])*1000+int(d)
        if 87500<=k<=108000 and k%50==0: out.append((k,m.start(),m.end()))
    return out
def body(u):
    f=path(quote(u,safe="%/:=&?~#+!$,;'@()*[]"));return open(f,'rb').read() if os.path.exists(f) else b''
RN={plain(v):k for k,v in REG.items()};RN.update(valledaosta='23',valleaosta='23',valdaosta='23',aosta='23',trentinoaltoadige='32',trentinoaltoadigesudtirol='32',altoadige='32',trentino='32',friuliveneziagiulia='36',friuli='36',emiliaromagna='45',sudtirol='32')
del RN['aosta']
STOP=re.compile(r"(?i)\b(e |ed |parte |tutta |tutto |intera |gran |città( di| metropolitana( di)?)?|citta( di)?|province|provincie|provincia|prov\.?|provinciale|area|zona|zone|nord|sud|est|ovest|centro|basso|bassa|alto|alta|limitrof\w+|hinterland|circondario|costa|litorale|di|del|della|dell'|dei|su|sui|sugli|sulle|in|da|a|ad|al|la|il|le|i|gli|lo|per|con|dintorni|comune|comuni|capoluogo|vallata|valle|val|città|FM|MHz|Mhz|frequenz[ae]|Radio|ascolta(ci)?|DAB\+?)\b")
W=re.compile(r"\s*(?:,|;|/|\||–|—|•|·|\s-\s|-(?=[A-Z])|\be\b|\bed\b|&|\+|:|\.(?=\s|$)|\n|\t)\s*")
SIG={k for k in PROV}
ALIAS={'cortina':"Cortina d'Ampezzo",'trezzo':"Trezzo sull'Adda",'monza e brianza':'Monza','forlicesena':'Forlì','carboniaiglesias':'Carbonia','massacarrara':'Massa','verbanocusioossola':'Verbania','vco':'Verbania','barlettaandriatrani':'Barletta','bat':'Barletta','valledaosta':'Aosta','pesarourbino':'Pesaro','pesaroeurbino':'Pesaro','monzaebrianza':'Monza','monzabrianza':'Monza','appianosullastrada':'Appiano sulla Strada del Vino','caldarosullastrada':'Caldaro sulla Strada del Vino','montecatini':'Montecatini Terme','versilia':'Viareggio','lunigiana':'Aulla','garfagnana':'Castelnuovo di Garfagnana','salento':'Lecce','brianza':'Monza','valtellina':'Sondrio','irpinia':'Avellino','mugello':'Borgo San Lorenzo','casentino':'Bibbiena','costasmeralda':'Olbia','gallura':'Olbia','cilento':'Vallo della Lucania','maremma':'Grosseto','ciociaria':'Frosinone','sannio':'Benevento','trastevere':'Roma','etna':'Catania','ogliastra':'Tortolì','barbagia':'Nuoro','valsusa':'Susa','valsugana':'Borgo Valsugana','cadore':'Pieve di Cadore','polesine':'Rovigo','alessandrino':'Alessandria','bresciano':'Brescia','bergamasco':'Bergamo','cuneese':'Cuneo','astigiano':'Asti','torinese':'Torino','capitale':'Roma','emilia':'','romagna':'','lazio':'','reno':'','italia':'','musica':'','ponte':'','lago':'','monte':'','casa':'','villa':'','torre':'','campagna':'','natale':'','sole':'','porto':'','marina':'','borgo':'','stella':'','pace':'','croce':'','piano':'','campo':'','chiesa':'','info':'','contatti':'','classic':'','smart':'','cavo':'','reggio':"Reggio nell'Emilia",'barcellona':'Barcellona Pozzo di Gotto','sanbenedetto':'San Benedetto del Tronto','bozen':'Bolzano','meran':'Merano','castellammare':'Castellammare di Stabia','lamezia':'Lamezia Terme','vallo':'Vallo della Lucania','santagata':"",'sanmarco':'','sanpaolo':'','sanpietro':'','sangiovanni':'','sanmartino':''}
FOREIGN=re.compile(r"(?i)^\s*(canton )?(ticino|svizzera|austria|slovenia|croazia|francia|costa azzurra|nordtirol|schweiz)\s*$")
def region_of(l):
    """region number; "" where a heading names several regions; "XX" outside Italy; None: no region heading"""
    if len(l)>70: return None
    if FOREIGN.match(l): return 'XX'
    one=lambda x:RN.get(plain(re.sub(r'(?i)\b(regione|in|frequenze|fm|elenco|orientale|occidentale|nord|sud)\b','',x)))
    r=one(l)
    if r: return r
    p=[x for x in re.split(r'\s*(?:,|/|&|\s-\s|\be\b)\s*',l) if x.strip()]
    return '' if len(p)>1 and all(one(x) or FOREIGN.match(x) for x in p) else None
IT={'Rome':'Roma','Milan':'Milano','Florence':'Firenze','Naples':'Napoli','Turin':'Torino','Venice':'Venezia','Genoa':'Genova','Syracuse':'Siracusa','Padua':'Padova','Mantua':'Mantova','Leghorn':'Livorno'}
CAP={}
for _n,_r in G.items():
    for _x in _r:
        if _x[5]>=10**6 and (_x[1] not in CAP or CAP[_x[1]][5]<_x[5]): CAP[_x[1]]=_x
CAPN={plain(IT.get(r[0],r[0])):k for k,r in CAP.items()}
def abbreviated(l,reg):
    """"VE, TV, PD e province", "VR e hinterland": the provinces' capitals"""
    t=re.sub(r'\([^)]*\)',' ',re.sub(R,'',l))
    s=[x for x in re.findall(r'\b[A-Z]{2}\b',t) if x in CAP and x not in('FM',) and (not reg or CAP[x][2]==reg)]
    if len(s)<2 and not re.search(r'\b[A-Z]{2}\b (e prov|e hint|citt|centro|ovest|est|collinare)',t,re.I): return []
    return [(IT.get(CAP[x][0],CAP[x][0]),)+tuple(CAP[x][1:]) for x in dict.fromkeys(s) if not(x=='TV' and len(s)<2)]
PP=set()  # provinces the station surely serves
def places(l,reg=None,prefer=()):
    """towns named in a line, best first"""
    out=[]
    m=re.search(r'\(([A-Z]{2})\)',l);sig=m[1] if m and m[1] in SIG else None
    m=re.search(r'\((?:prov\w*\.? )?([^)]{3,40})\)\s*$',l)
    if m and not sig and plain(m[1]) in CAPN and places(l[:m.start()]+' ('+CAPN[plain(m[1])]+')',reg,prefer):  # "Town (Province)"
        return places(l[:m.start()]+' ('+CAPN[plain(m[1])]+')',reg,prefer)
    l2=re.sub(r'\(([^)]*)\)',lambda m:' , '+m[1]+' , ' if len(m[1])>2 else ' ',l)
    parts=[l2] if len(l2)<40 else []
    for p in parts+W.split(l2):
        p=re.sub(r"\s+",' ',p).strip(" .:-–\"'*")
        c=[p]
        q=re.sub(r"\s+",' ',STOP.sub(' ',p)).strip(" .:-–'")
        if q!=p: c.append(q)
        for x in c:
            if len(plain(x))<3 or not re.match(r"[A-ZÀ-Ý']",x) or re.search(r'\d',x): continue
            x=ALIAS.get(plain(x),x)
            if not x: continue
            cand=G.get(plain(x),[])
            if sig: cand=[r for r in cand if r[1]==sig] 
            if reg: cand=[r for r in cand if r[2]==reg]
            elif prefer: cand=[r for r in cand if r[2] in prefer] or [r for r in cand if r[5]>=30000]
            else: cand=[r for r in cand if r[5]>=2000 or sig]
            if not cand: continue
            r=max(cand,key=lambda r:(r[5]>=60000,r[1] in PP,r[5]))
            nm=x if plain(x)!=plain(r[0]) and r[0] in('Rome','Milan','Florence','Naples','Turin','Venice','Genoa') else r[0]
            nm=IT.get(nm,nm)
            if nm not in [o[0] for o in out]: out.append((nm,)+tuple(r[1:]))
            break
    if not out:
        for s,n in PROV.items():
            n2=re.sub(r"(?i)^(provincia( autonoma)?( di| dell'| del)?|province of|metropolitan city of|città metropolitana di)\s*",'',n)
            if plain(n2)==plain(STOP.sub(' ',l)): pass
    have={o[1] for o in out}
    out+=[a for a in abbreviated(l,reg) if a[1] not in have]
    m=max([o[5] for o in out],default=0)
    if m>=5000: out=[o for o in out if o[5]>=1500]
    return sorted(out,key=lambda r:-r[5])
NOISE=re.compile(r"(?i)\b(fm|mhz|mhz\.|frequenz[ae]|radio|in|su|e|dab\+?|rds|khz|canale|modulazione|di|ukw|stereo|al|a|sui|sulla|sulle|la|le|anche|isofrequenza)\b|[\d.,:;()|/+•·–—\-*'\"“”\s]")
HIST=re.compile(r"(?i)\b(19[6-9]\d|200\d|201\d|anni (sessanta|settanta|ottanta|novanta)|nacque|trasmetteva|rimase|allora|euro|€|persone|ascoltatori|ddl|milioni|spettatori|per ?cento)\b")
def parse(t,prefer=(),maxlen=260):
    L=[re.sub(r'[ \xa0]+',' ',l).strip() for l in t.split('\n')];L=[l for l in L if l]
    K=[]
    for l in L:
        f=freqs(l)
        if f:
            rest=NOISE.sub('',re.sub(R,'',l))
            K.append(('F' if len(rest)<3 else 'B',l,f))
        elif region_of(l) is not None: K.append(('R',l,region_of(l)))
        elif len(l)<=maxlen: K.append(('P?',l,None))
        else: K.append(('X',l,None))
    # orientation
    pf=fp=0
    isP=lambda i:0<=i<len(K) and K[i][0]=='P?' and bool(places(K[i][1],None,prefer or tuple(REG)))
    i=0
    while i<len(K):
        if K[i][0]=='F':
            j=i
            a,b=isP(i-1),isP(i+1)
            if a and not b: pf+=2
            if b and not a: fp+=2
        i+=1
    # tie (chain P F P F): what starts it
    if pf==fp:
        for i in range(len(K)):
            if K[i][0]=='F':
                if isP(i-1): pf+=1
                elif isP(i+1): fp+=1
                break
    out=[];reg=None;last=-99
    for i,(k,l,x) in enumerate(K):
        if k=='R': reg=x or None;last=i;continue
        if k in('F','B'):
            if reg and i-last>150: reg=None
            last=i if reg else last
        if k=='F':
            o=[-1,-2] if pf>=fp else [1]
            pl=[];rawp=''
            for d in o:
                if 0<=i+d<len(K) and K[i+d][0]=='P?':
                    pl=places(K[i+d][1],reg,prefer)
                    if pl: rawp=K[i+d][1];break
                elif d==-1 and 0<=i+d<len(K) and K[i+d][0]=='F':
                    continue
            for f in x: out.append((f[0],reg,pl,rawp))
        elif k=='B' and HIST.search(l) and len(l)>70: continue
        elif k=='B' and len(l)<700:
            # text pieces between frequencies
            pcs=[];p=0
            for f in x: pcs.append(l[p:f[1]]);p=f[2]
            tail=l[p:]
            first=bool(places(pcs[0],reg,prefer));lastp=bool(places(tail,reg,prefer))
            before=first or not lastp
            cur=None
            for n,f in enumerate(x):
                seg=pcs[n] if before else (pcs+[tail])[n+1]
                pl=places(seg,reg,prefer)
                if pl: cur=(pl,seg)
                elif not before:
                    for m in range(n+1,len(x)):
                        pl=places((pcs+[tail])[m+1],reg,prefer)
                        if pl: cur=(pl,(pcs+[tail])[m+1]);break
                out.append((f[0],reg,cur[0] if cur else [],re.sub(r'\s+',' ',(cur[1] if cur else l))[:90]))
    return out,('PF' if pf>=fp else 'FP',pf,fp)
def rows(recs,home=None):
    """one row per frequency and province"""
    out={}
    for f,reg,pl,rw in recs:
        done=set()
        for p in pl:
            if p[1] in done: continue
            done.add(p[1]);k=(f,p[2],p[1])
            if k not in out or out[k][3]<p[5]: out[k]=(p[0],p[3],p[4],p[5],rw)
        if not pl: out.setdefault((f,reg or '',''),('','','',0,rw))
    have={k[0] for k in out if k[2]}
    return {k:v for k,v in out.items() if k[2] or (k[1] and not any(o[0]==k[0] and o[1]==k[1] and o[2] for o in out)) or k[0] not in have}
