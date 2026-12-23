import struct
from mips import *
def make_stub(S,path_off,kbase,foff,ksize,game_read,delay,dcache_wbinv):
    """게임이 효과음을 읽은 뒤 부르는 캐시 비우기 호출(0x12C20)을 대신한다.
    한글 데이터(MESSAGE.NB8 끝에 붙임)를 게임 자체의 파일 읽기 함수로 읽고 캐시를 비운다.
    실패(-1)하면 0.1초 뒤 다시 한다."""
    c=[];lab={};fix=[]
    def L(n): lab[n]=len(c)
    def br(w,n): fix.append((len(c),n)); c.extend([w,NOP])
    def near(f,delay_slot=NOP):     # 시스템 함수 스텁은 가까워서 상대 분기로 바로 부른다
        off=(f-(S+4*len(c)+4))//4; assert -0x8000<=off<0x8000; c.extend([bal(off),delay_slot])
    c+=[addiu('sp','sp',-32),sw('ra',28,'sp'),sw('s0',24,'sp')]
    c+=[bal(1),NOP]
    c+=li32('t0',S+4*len(c))+[subu('s0','ra','t0')]      # s0 = 모듈 시작 주소
    L('retry')
    c+=li32('t0',path_off)+[addu('a0','s0','t0')]+li32('t0',kbase)+[addu('a1','s0','t0')]
    c+=li32('a2',foff)+li32('a3',ksize)
    c+=li32('t0',game_read)+[addu('t9','s0','t0'),jalr('t9'),NOP]
    c+=li32('t0',ksize); br(I(4,'v0','t0',0),'ok')
    c+=li32('a0',100000); near(delay); br(I(4,'zero','zero',0),'retry')
    L('ok')
    near(dcache_wbinv)     # 읽은 코드가 RAM에 확실히 내려가게
    c+=[lw('s0',24,'sp'),lw('ra',28,'sp'),jr('ra'),addiu('sp','sp',32)]
    for i,n in fix: c[i]=(c[i]&0xffff0000)|((lab[n]-i-1)&0xffff)
    return b''.join(struct.pack('<I',x) for x in c)
