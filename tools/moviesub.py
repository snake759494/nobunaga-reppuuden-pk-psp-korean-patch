"""영상에 한글 자막을 입혀 원본과 같은 형식의 PMF로 만든다.
작업 폴더에서: python tools/moviesub.py <ffmpeg 경로> NOBUNAGA|OPENING  →  work/trans/movie/<이름>.PMF
GOP마다 원본 크기를 넘지 않을 때까지 비트레이트를 조정하며 다시 인코딩한다."""
import sys,subprocess,re,os
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0,os.path.join(ROOT,'tools'));from pmf import *;import pspavc
from PIL import Image,ImageDraw,ImageFont
FF=os.path.abspath(sys.argv[1]); n=sys.argv[2]
os.makedirs(os.path.join(ROOT,'work/mv'),exist_ok=True); os.chdir(os.path.join(ROOT,'work/mv'))
CF={'NOBUNAGA':([('역사 시뮬레이션 게임',168,(255,255,255)),('노부나가의 야망',204,(255,255,255))],"[0:v][1:v]overlay=enable='between(t,7.5,11.6)'[a];[a][2:v]overlay=enable='gte(t,15)'[v]"),
 'OPENING':([('노부나가의 야망 · 열풍전 with 파워업키트',256,(16,24,56))],"[0:v][1:v]overlay=enable='gte(t,94.5)'[v]")}
ov=[]
f=ImageFont.truetype('../../Galmuri14.ttf',15)
for i,(t,y,c) in enumerate(CF[n][0]):
    im=Image.new('RGBA',(480,272));d=ImageDraw.Draw(im);d.fontmode='1';d.text((240,y),t,font=f,fill=c+(255,),anchor='mm');im.save(f'{n}{i}.png');ov+=['-i',f'{n}{i}.png']
orig=open(f'../iso/PSP_GAME/USRDIR/MOVIE/{n}.PMF','rb').read();o=frames(es_of(orig));g=gop_starts(orig)+[len(o)]
I=[k for k,x in enumerate(o) if any(b&31 in(1,5) for b in nal_types(x)) and x[5]>>5==0]   # AUD primary_pic_type 0 = I
print(n,len(I),I[:15])
fac=[1.0]*(len(g)-1)
open(n+'_o.h264','wb').write(es_of(orig))
for it in range(12):
    z='/'.join(f'{a},{b-1},b={q:.3f}' for a,b,q in zip(g,g[1:],fac) if q<.999)
    xp="keyint=600:min-keyint=1:scenecut=0:bframes=0:ref=1:weightp=0:slices=1:deblock=0,0:chroma-qp-offset=0:psy=0:ipratio=1.1:aud=1"+(':zones='+z if z else '')
    for p in(1,2):
        subprocess.run([FF,'-v','error','-y','-r','30000/1001','-i',n+'_o.h264',*ov,'-filter_complex',CF[n][1],'-map','[v]','-c:v','libx264','-profile:v','main','-level','2.1','-pix_fmt','yuvj420p','-b:v','950k','-maxrate','1700k','-bufsize','1600k','-force_key_frames','expr:'+'+'.join(f'eq(n,{k})' for k in I),'-forced-idr','1','-x264-params',xp,'-pass',str(p),'-passlogfile',n,'-f','h264','NUL' if p==1 else n+'_x.h264'],check=True)
    w=pspavc.convert(o,frames(open(n+'_x.h264','rb').read()))
    r=[sum(map(len,w[a:b]))/sum(map(len,o[a:b])) for a,b in zip(g,g[1:])]
    print(it,'max',round(max(r),3),'avg',round(sum(map(len,w))/sum(map(len,o)),3),flush=True)
    if max(r)<=0.995:
        try: out=remux(orig,b''.join(w))
        except AssertionError as e:
            print(e); j=int(re.search(r'GOP (\d+)',str(e)).group(1)); fac[j]*=.95
        else:
            c=check(out);e=sum(all(x[0]==0xbe for x in L) for _,L in packs(out));mx=(max(map(len,w)),max(map(len,o)));print('check',c,'빈팩',e,'최대프레임',mx)
            if c[0]==0 and e==0 and mx[0]<=40000 and c[1]>=240: open(f'../trans/movie/{n}.PMF','wb').write(out);print('ok');break
    fac=[q*min(1,.97/x) for q,x in zip(fac,r)]
else: raise SystemExit('맞추지 못함')
