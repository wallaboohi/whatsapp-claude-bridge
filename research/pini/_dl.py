import sys,json,urllib.request,os,re
sys.path.insert(0,'research/pini')
from _fetch_imgs import api,UA
NAMES=["Hatzav-120mm-tank-cartridge.jpg","120mm M829A2 APFSDS-T.jpg","125mm BM-42 APFSDS.JPG","125mm Bm15 APFSDS.JPG","105mm HEAT-MP.JPG","105mm HEP typeB.JPG","105-mm APAM Cartridge.jpg","Ammunition-latrun-exhibition-2.jpg","Tank ammunition APDS - HEAT - HESH for Leopard 1 - Panzermuseum Munster 2010.jpg","RL-83 HESH round.jpg","Arjuntankammo.png","VoraGerdecAlbaniaExplosions.jpg","Waterjet cutting machine.jpg","CNC water jet cutter.jpg","Ammunition Bunkers, Hawthorne Army Depot, Hawthorne, Nevada (15516707159).jpg","ROCA Tank Gun Ammunitions Display 20130302.jpg","U.S Army M1 Abrams 105 mm rounds laid out Desert Shield.jpg","Charge of 125mm T-72 Tank shell. (49203953097).jpg","Bulgarians Land Forces Fire 120mm Tank Rounds during STRIKE BACK (5463526).jpg","Strong Europe Tank Challenge 2018 (42056455434).jpg"]
meta={}
for n in NAMES:
    r=api(titles='File:'+n,prop='imageinfo',iiprop='url|extmetadata',iiurlwidth=900)
    p=list(r['query']['pages'].values())[0]
    if 'imageinfo' not in p: print('MISSING',n);continue
    ii=p['imageinfo'][0];m=ii['extmetadata']
    fn=re.sub(r'[^A-Za-z0-9]+','_',n.rsplit('.',1)[0])[:40]+'.jpg'
    path='research/pini/img/'+fn
    if not os.path.exists(path):
        data=urllib.request.urlopen(urllib.request.Request(ii['thumburl'],headers=UA),timeout=60).read()
        open(path,'wb').write(data)
    strip=lambda s:re.sub('<[^>]+>','',s or '').strip()
    meta[fn]=dict(title=n,page=ii['descriptionurl'],lic=m.get('LicenseShortName',{}).get('value'),art=strip(m.get('Artist',{}).get('value'))[:90],desc=strip(m.get('ImageDescription',{}).get('value'))[:140])
    print(fn,meta[fn]['lic'],'|',meta[fn]['art'])
json.dump(meta,open('research/pini/img/meta.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
