import json,sys,urllib.parse,urllib.request,os
UA={'User-Agent':'PiniResearch/1.0 (wallaboohi@gmail.com)'}
def api(**p):
    p.update(format='json',action='query')
    u='https://commons.wikimedia.org/w/api.php?'+urllib.parse.urlencode(p)
    return json.load(urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=30))
def search(q,n=8):
    r=api(generator='search',gsrsearch=q+' filetype:bitmap',gsrnamespace=6,gsrlimit=n,prop='imageinfo',iiprop='url|extmetadata|size',iiurlwidth=900)
    out=[]
    for p in (r.get('query',{}).get('pages',{}) or {}).values():
        ii=p['imageinfo'][0];m=ii['extmetadata']
        out.append(dict(title=p['title'],thumb=ii.get('thumburl'),page=ii['descriptionurl'],lic=m.get('LicenseShortName',{}).get('value'),art=m.get('Artist',{}).get('value','')[:80],desc=m.get('ImageDescription',{}).get('value','')[:110],w=ii['width']))
    return out
if __name__=='__main__':
    for q in sys.argv[1:]:
        print('##',q)
        for o in search(q): print(' ',o['title'],'|',o['lic'],'|',o['desc'])
