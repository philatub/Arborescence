// Apple silicon. Unit tests use the same timeline as the native Mac monitor.
// The final check uses only synthetic frames and the loopback interface.
#include "../mac/Multiview.mm"
#include <cassert>
#include <cstdio>

extern "C" int ar_encode422(void *,void *,int,int,void *,int);

static void burstTests(){
    PacketQueue q;
    q.publish(q.writable(),1);
    assert(q.take(1)==0 && q.busy==0);
    for(int i=1;i<=5;++i){
        int next=q.writable();
        assert(next==i && next!=q.busy);
        assert(q.publish(next,1+i*.001)==(i==5));
    }
    assert(q.ready.size()==4 && q.writable()==1);
    q.busy=-1;
    for(int i=2;i<=5;++i){
        assert(q.take(1.05)==0 && q.busy==i);
        q.busy=-1;
    }
    assert(q.ready.empty());
    for(double t:{1.,1.02,1.04,1.3})q.publish(q.writable(),t);
    assert(q.take(1.31)==3 && q.busy==3 && q.ready.empty());
}

static void clockTests(){
    Lane l;
    assert(l.demand()==1);
    l.jitter.push_back(.6);
    assert(l.demand()==6);
    l.pending={{0,1.0,1.0},{1,1.07,1.08},{2,1.14,1.15}};
    assert(l.select(.93).slot==-1);
    assert(l.select(1.09).slot==1);
    assert(l.stats.discarded==1 && l.free.back()==0);
    assert(l.select(1.40).slot==2 && l.stats.late==1);
    assert(l.select(1.5).slot==-1);
    l.push(3,120000000,2);
    l.push(4,110000000,2);
    assert(l.pending.size()==1 && l.pending.front().slot==4);
    assert(l.free.back()==3 && l.stats.decoded==2);
    Session s;
    auto& q=s.lanes[0];
    for(int i=0;i<9;++i)q.free.push_back(i);
    for(int i=0;i<99;++i)q.push(s.acquire(q),0,1);
    assert(q.pending.size()==9 && q.stats.discarded==90);
    assert(s.lanes[1].pending.empty());
}

static int listenLocal(string& address){
    int fd=socket(AF_INET,SOCK_STREAM,IPPROTO_TCP);
    assert(fd>=0);
    sockaddr_in local{};
    local.sin_family=AF_INET;
    local.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
    assert(::bind(fd,(sockaddr*)&local,sizeof local)==0);
    socklen_t len=sizeof local;
    assert(getsockname(fd,(sockaddr*)&local,&len)==0);
    address="127.0.0.1:"+to_string(ntohs(local.sin_port));
    assert(listen(fd,2)==0);
    return fd;
}

static int subscriber(int listener){
    pollfd p{listener,POLLIN,0};
    assert(poll(&p,1,7000)==1);
    int fd=accept(listener,nullptr,nullptr);
    assert(fd>=0);
    timeval timeout{3,0};
    setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&timeout,sizeof timeout);
    uint8_t h[16],body[128];
    assert(exact(fd,h,16) && h[0]==1 && h[1]==1 && h[12]<sizeof body);
    assert(exact(fd,body,h[12]));
    assert(string((char*)body,h[12]).find("OMTSubscribe")!=string::npos);
    return fd;
}

static void sendAll(int fd,const uint8_t *p,size_t n){
    while(n){
        ssize_t sent=send(fd,p,n,0);
        assert(sent>0);
        p+=sent;n-=sent;
    }
}

static void streamTests(){
    string a,b;
    int first=listenLocal(a),second=listenLocal(b);
    auto session=mv_open(a.c_str(),false,b.c_str(),false);
    int left=subscriber(first),right=subscriber(second);
    // Unsupported resolution on B must leave A running.
    uint8_t wrong[49]={1,2};
    wrong[12]=33;
    memcpy(wrong+16,"VMX1",4);
    sendAll(right,wrong,sizeof wrong);
    close(right);
    // Interrupt a partial packet on A. The receiver must resubscribe.
    sendAll(left,wrong,12);
    close(left);
    left=subscriber(first);
    auto codec=ar_new(width,height,2);
    assert(codec);
    vector<uint8_t> pixels(width*height*2,128),packet(maxPacket+16);
    int n=ar_encode422(codec,pixels.data(),width,height,packet.data()+48,maxPacket-32);
    assert(n>0);
    VMX_Destroy(codec);
    packet[0]=1;packet[1]=2;
    int size=n+32;
    memcpy(packet.data()+12,&size,4);
    memcpy(packet.data()+16,"VMX1",4);
    int fields[]={width,height,15,1,0,0,709};
    memcpy(packet.data()+20,fields,sizeof fields);
    sendAll(left,packet.data(),7);
    sendAll(left,packet.data()+7,41+n);
    MVStats stats{};
    for(int i=0;i<300;++i){
        mv_status(session,&stats);
        if(stats.left.updated && stats.right.state==-2)break;
        this_thread::sleep_for(chrono::milliseconds(10));
    }
    assert(stats.left.decoded==1 && stats.left.updated==1);
    assert(stats.right.state==-2 && !stats.right.updated && !stats.both);
    // Stop with a partial header still in flight.
    sendAll(left,packet.data(),5);
    mv_close(session);
    close(left);close(first);close(second);
}

int main(){
    @autoreleasepool {
        burstTests();
        clockTests();
        streamTests();
        puts("OK · file bornée, changement d’horloge, reconnexion OMT, isolation des voies, arrêt");
    }
}
