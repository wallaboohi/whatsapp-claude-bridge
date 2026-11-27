import sys,json
sys.path.insert(0,'research/pini')
from _fetch_imgs import api
def cat(c,n=40):
    r=api(generator='categorymembers',gcmtitle='Category:'+c,gcmtype='file|subcat',gcmlimit=n,prop='imageinfo',iiprop='url|extmetadata|size',iiurlwidth=900)
    for p in (r.get('query',{}).get('pages',{}) or {}).values():
        ii=(p.get('imageinfo') or [{}])[0];m=ii.get('extmetadata',{})
        print(' ',p['title'][:90],'|',m.get('LicenseShortName',{}).get('value'),'|',m.get('ImageDescription',{}).get('value','')[:70].replace('\n',' '))
for c in sys.argv[1:]:
    print('##',c);
    try: cat(c)
    except Exception as e: print('ERR',e)
