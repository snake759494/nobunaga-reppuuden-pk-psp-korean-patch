import struct
from mips import *
def make_stub(S,path_off,kbase,ksize,io_open,io_read,io_close,umd_init,delay,dcache_wbinv):
    """게임의 UMD 준비 함수 호출을 감싼다: 원래 함수 → KOR.BIN 읽기 → 데이터 캐시 비우기 → 복귀.
    실기에서는 게임이 sceUmdActivate 를 부르기 전(module_start)에는 disc0: 를 열 수 없으므로
    반드시 디스크 준비가 끝난 뒤에 읽는다. 끝까지 읽지 못하면 0.1초 뒤 처음부터 다시 한다."""
    c=[];lab={};fix=[]
    def L(n): lab[n]=len(c)
    def br(w,n): fix.append((len(c),n)); c.extend([w,NOP])
    def call(f,delay_slot=NOP): c.extend(li32('t0',f)+[addu('t9','s0','t0'),jalr('t9'),delay_slot])
    def near(f,delay_slot=NOP):     # 시스템 함수 스텁은 가까워서 상대 분기로 바로 부른다
        off=(f-(S+4*len(c)+4))//4; assert -0x8000<=off<0x8000; c.extend([bal(off),delay_slot])
    c+=[addiu('sp','sp',-32),sw('ra',28,'sp'),sw('s0',24,'sp'),sw('s1',20,'sp'),sw('s2',16,'sp')]
    c+=[bal(1),NOP]
    c+=li32('t0',S+4*len(c))+[subu('s0','ra','t0')]      # s0 = 모듈 시작 주소
    call(umd_init); c+=[sw('v0',12,'sp')]
    L('retry')
    c+=li32('t0',path_off)+[addu('a0','s0','t0'),addiu('a1','zero',1)]
    near(io_open,addiu('a2','zero',0))
    br(bltz('v0',0),'wait'); c+=[move('s1','v0'),move('a0','v0')]
    c+=li32('t0',kbase)+[addu('a1','s0','t0')]+li32('a2',ksize)
    near(io_read); c+=[move('s2','v0')]
    near(io_close,move('a0','s1'))
    c+=li32('t0',ksize); br(I(4,'s2','t0',0),'ok')       # 다 읽었으면 끝
    L('wait')
    c+=li32('a0',100000); near(delay); br(I(4,'zero','zero',0),'retry')
    L('ok')
    near(dcache_wbinv)     # 읽은 코드가 RAM에 확실히 내려가게
    c+=[lw('v0',12,'sp'),lw('s2',16,'sp'),lw('s1',20,'sp'),lw('s0',24,'sp'),lw('ra',28,'sp'),jr('ra'),addiu('sp','sp',32)]
    for i,n in fix: c[i]=(c[i]&0xffff0000)|((lab[n]-i-1)&0xffff)
    return b''.join(struct.pack('<I',x) for x in c)
