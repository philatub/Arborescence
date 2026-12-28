// Dual UHD15 monitor for the Mac control application. Wire formats follow
// common.py and ndi_media.py. NDI is an optional runtime, not redistributed.
#import <Foundation/Foundation.h>
#include "Multiview.h"
#include <arpa/inet.h>
#include <fcntl.h>
#include <poll.h>
#include <sys/socket.h>
#include <unistd.h>
#include <dlfcn.h>
#include <algorithm>
#include <atomic>
#include <array>
#include <chrono>
#include <condition_variable>
#include <deque>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

extern "C" {
void *pair_open();
void *pair_input(void *,int);
double pair_render(void *,int,int);
bool pair_present(void *,uint32_t,void *);
void pair_close(void *);
void *ar_new(int,int,int);
int mv_decode422(void *,void *,int,void *,int);
void VMX_Destroy(void *);
}

namespace {
using namespace std;
using Clock=chrono::steady_clock;
constexpr double period=1./15;
constexpr int width=3840,height=2160;
constexpr unsigned maxPacket=10*1024*1024+32;
double now(){return chrono::duration<double>(Clock::now().time_since_epoch()).count();}
struct Source {const char *name,*url;};
struct Finder {bool local; const char *groups,*extra;};
struct Receiver {Source source; int color,bandwidth; bool fields; const char *name;};
struct Video {
    int w,h,format,num,den;
    float aspect;
    int scan;
    int64_t tc;
    uint8_t *data;
    int stride;
    const char *meta;
    int64_t pts;
};

struct SDK {
    void *lib=dlopen("/usr/local/lib/libndi.dylib",RTLD_LOCAL|RTLD_NOW);
    bool (*init)();
    void *(*find)(Finder *);
    bool (*wait)(void *,uint32_t);
    Source *(*list)(void *,uint32_t *);
    void (*endFind)(void *);
    void *(*open)(Receiver *);
    int (*capture)(void *,Video *,void *,void *,uint32_t);
    void (*release)(void *,Video *);
    void (*close)(void *);
    bool valid=false;
    SDK(){
        if(!lib)return;
#define LOAD(f,k) if(!(f=reinterpret_cast<decltype(f)>(dlsym(lib,"NDIlib_" #k))))return
        LOAD(init,initialize); LOAD(find,find_create_v2); LOAD(wait,find_wait_for_sources);
        LOAD(list,find_get_current_sources); LOAD(endFind,find_destroy);
        LOAD(open,recv_create_v3); LOAD(capture,recv_capture_v2);
        LOAD(release,recv_free_video_v2); LOAD(close,recv_destroy);
#undef LOAD
        valid=init();
    }
};
SDK& ndi(){static SDK sdk;return sdk;}

struct Frame {int slot;double time,ready;};
struct Lane {
    string address;
    bool isNDI=false;
    MVLane stats{};
    double last=0,offset=0,phase=0,previous=0;
    deque<double> offsets,jitter;
    deque<Frame> pending;
    vector<int> free;
    int fd=-1;
    thread receiver;
    int demand(){
        if(jitter.empty())return 1;
        return min(6,1+int(round(*max_element(jitter.begin(),jitter.end())/period)));
    }
    void discard(){
        free.push_back(pending.front().slot);
        pending.pop_front();
        ++stats.discarded;
    }
    Frame select(double cursor){
        while(pending.size()>1 && pending.front().time<cursor-.75*period &&
              pending[1].time<=cursor+.5*period)discard();
        if(pending.empty() || pending.front().time>cursor+.5*period)return {-1,0,0};
        auto f=pending.front();
        pending.pop_front();
        if(f.time<cursor-1.5*period)++stats.late;
        return f;
    }
    void push(int slot,int64_t pts,double elapsed){
        double ready=now(),stamp=pts>0 ? double(pts)*1e-7:ready;
        double delta=ready-stamp;
        if(!offsets.empty() && (stamp<=previous || delta-offset>5 || offset-delta>1)){
            offsets.clear(); jitter.clear(); phase=0;
            while(!pending.empty())discard();
        }
        previous=stamp;
        offsets.push_back(delta);if(offsets.size()>90)offsets.pop_front();
        auto sorted=offsets;sort(sorted.begin(),sorted.end());
        double low=sorted[sorted.size()/10];
        offset=sorted.size()<=15 ? low:offset+clamp(low-offset,-.00025,.00025);
        double mapped=stamp+offset,err=mapped-phase-period;
        if(phase && abs(err)<period)mapped=phase+period+err/24;
        phase=mapped;
        jitter.push_back(max(0.,ready-mapped));if(jitter.size()>30)jitter.pop_front();
        pending.push_back({slot,mapped,ready});
        ++stats.decoded;
        stats.totalWorkMs+=elapsed;
        if(elapsed>period*1000)++stats.overBudget;
        stats.state=1;
        stats.decodeMs=stats.decoded==1 ? elapsed:stats.decodeMs*.9+elapsed*.1;
    }
};

template<typename T>T load(const uint8_t *p){T value;memcpy(&value,p,sizeof value);return value;}
bool exact(int fd,uint8_t *p,size_t n){
    while(n){
        ssize_t got=recv(fd,p,n,0);
        if(got<0 && errno==EINTR)continue;
        if(got<=0)return false;
        p+=got; n-=got;
    }
    return true;
}
bool connectOMT(int fd,const string& name){
    auto colon=name.rfind(':');
    if(colon==string::npos)return false;
    string port=name.substr(colon+1);
    if(port.empty() || port.size()>5 || port.find_first_not_of("0123456789")!=string::npos)return false;
    int n=atoi(port.c_str());
    sockaddr_in addr{};
    addr.sin_family=AF_INET;
    if(n<1 || n>65535 || inet_pton(AF_INET,name.substr(0,colon).c_str(),&addr.sin_addr)!=1)return false;
    addr.sin_port=htons(n);
    int flags=fcntl(fd,F_GETFL);
    if(flags<0 || fcntl(fd,F_SETFL,flags|O_NONBLOCK)<0)return false;
    int on=1;setsockopt(fd,SOL_SOCKET,SO_NOSIGPIPE,&on,sizeof on);
    if(connect(fd,(sockaddr*)&addr,sizeof addr)<0){
        if(errno!=EINPROGRESS)return false;
        pollfd p{fd,POLLOUT,0};
        int error=0;socklen_t len=sizeof error;
        if(poll(&p,1,3000)<=0 || getsockopt(fd,SOL_SOCKET,SO_ERROR,&error,&len) || error)return false;
    }
    if(fcntl(fd,F_SETFL,flags))return false;
    timeval timeout{4,0};setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&timeout,sizeof timeout);
    const char sub[]="<OMTSubscribe Video=\"true\" />";
    uint8_t packet[16+sizeof sub]={1,1};
    packet[12]=sizeof sub;
    memcpy(packet+16,sub,sizeof sub);
    return send(fd,packet,sizeof packet,0)==sizeof packet;
}
struct Packet {vector<uint8_t> bytes;int64_t pts;int len;double arrival;};

// TCP can deliver several complete frames together after a retransmission.
// One producer, one decoder. The caller serializes queue operations, but
// neither socket reads nor VMX decoding hold that mutex. No startup fill.
struct PacketQueue {
    static constexpr int limit=4;
    array<Packet,limit+2> packets; // plus one in flight and one being decoded
    deque<int> ready;
    int busy=-1;

    int writable() const {
        int i=0;
        while(i==busy || find(ready.begin(),ready.end(),i)!=ready.end())++i;
        return i;
    }
    bool publish(int i,double arrival){
        packets[i].arrival=arrival;
        bool full=ready.size()==limit;
        if(full)ready.pop_front();
        ready.push_back(i);
        return full;
    }
    int take(double t){
        int expired=0;
        while(ready.size()>1 && t-packets[ready.front()].arrival>1.5*period){
            ready.pop_front();
            ++expired;
        }
        busy=ready.front();
        ready.pop_front();
        return expired;
    }
};
struct Session {
    mutex lock;
    Lane lanes[2];
    MVStats stats{};
    atomic<bool> stop{false};
    void *gpu=nullptr;
    thread clockThread;
    void state(Lane& l,int s){lock_guard<mutex> g(lock); l.stats.state=s;}
    int acquire(Lane& l){
        lock_guard<mutex> g(lock);
        if(l.free.empty())l.discard();
        int slot=l.free.back();l.free.pop_back();return slot;
    }
    void overwritten(Lane& l,int count){
        if(!count)return;
        lock_guard<mutex> guard(lock);
        l.stats.discarded+=count;
        l.stats.overwritten+=count;
    }
    int omt(Lane& l,int fd){
        if(!connectOMT(fd,l.address))return -1;
        auto codec=ar_new(width,height,2);
        if(!codec)return -4;
        PacketQueue queue;
        mutex m;condition_variable wake;
        bool done=false;
        atomic<bool> invalid{false};
        thread decode([&]{
            pthread_set_qos_class_self_np(QOS_CLASS_USER_INITIATED,0);
            for(;;){
                int expired;
                {
                    unique_lock<mutex> guard(m);
                    wake.wait(guard,[&]{return done || !queue.ready.empty();});
                    if(done)return;
                    expired=queue.take(now());
                }
                overwritten(l,expired);
                auto& p=queue.packets[queue.busy];
                int slot=acquire(l);
                double t=now();
                bool ok=mv_decode422(codec,p.bytes.data()+32,p.len,pair_input(gpu,slot),width*2);
                {
                    lock_guard<mutex> guard(lock);
                    if(ok)l.push(slot,p.pts,(now()-t)*1000);
                    else l.free.push_back(slot);
                }
                {lock_guard<mutex> guard(m);queue.busy=-1;}
                if(!ok){invalid=true;shutdown(fd,SHUT_RDWR);return;}
            }
        });
        int status=-1;
        while(!stop && !invalid){
            uint8_t header[16];
            if(!exact(fd,header,sizeof header))break;
            unsigned n=load<uint32_t>(header+12),extra=load<uint16_t>(header+10);
            if(header[0]!=1 || (header[1]!=1 && header[1]!=2) || !n || n>maxPacket ||
               extra>n || (header[1]==1 && n>65536)){status=-2;break;}
            int next;
            {lock_guard<mutex> guard(m);next=queue.writable();}
            auto& p=queue.packets[next];
            // Retain each high-water mark to avoid allocating on every frame.
            if(p.bytes.size()<n)p.bytes.resize(n);
            auto b=p.bytes.data();
            if(!exact(fd,b,n))break;
            if(header[1]==1)continue;
            if(n-extra<=32 || memcmp(b,"VMX1",4) || load<int>(b+4)!=width || load<int>(b+8)!=height ||
               load<int>(b+16)<=0 || load<int>(b+12)!=15LL*load<int>(b+16) ||
               (load<int>(b+24)&25) || load<int>(b+28)!=709){status=-2;break;}
            p.pts=load<int64_t>(header+2);p.len=n-32-extra;
            bool dropped=false;
            {lock_guard<mutex> guard(m);dropped=queue.publish(next,now());}
            wake.notify_one();
            overwritten(l,dropped);
        }
        {lock_guard<mutex> guard(m);done=true;}
        wake.notify_one();decode.join();VMX_Destroy(codec);
        return invalid ? -4:status;
    }
    int receiveNDI(Lane& l){
        auto& api=ndi();
        if(!api.valid)return -3;
        bool endpoint=l.address.rfind("ndi://",0)==0;
        Source s=endpoint ? Source{nullptr,l.address.c_str()+6}:Source{l.address.c_str(),nullptr};
        Receiver cfg{s,1,100,false,"Arborescence Multiview"};
        auto rx=api.open(&cfg);
        if(!rx)return -1;
        int status=-1;
        double last=now();
        while(!stop){
            Video v{};
            int kind=api.capture(rx,&v,nullptr,nullptr,150);
            if(kind==4 || (kind!=1 && now()-last>8))break;
            if(kind!=1)continue;
            last=now();
            if(!v.data || v.w!=width || v.h!=height || v.scan!=1 || v.den<=0 || v.num!=15LL*v.den ||
               v.stride<width*2 || v.stride>65536 || memcmp(&v.format,"UYVY",4)){
                api.release(rx,&v);status=-2;break;
            }
            int slot=acquire(l);
            auto dst=(uint8_t*)pair_input(gpu,slot);
            if(v.stride==width*2)memcpy(dst,v.data,width*height*2);
            else for(int y=0;y<height;++y)memcpy(dst+y*width*2,v.data+y*v.stride,width*2);
            auto pts=v.pts;
            api.release(rx,&v);
            lock_guard<mutex> g(lock);
            l.push(slot,pts,(now()-last)*1000);
        }
        api.close(rx);return status;
    }
    void run(Lane& l){
        pthread_set_qos_class_self_np(QOS_CLASS_USER_INITIATED,0);
        while(!stop){
            int result=-1;
            if(l.isNDI)result=receiveNDI(l);
            else {
                int fd=socket(AF_INET,SOCK_STREAM,IPPROTO_TCP);
                if(fd>=0){
                    {lock_guard<mutex> g(lock);l.fd=fd;}
                    result=omt(l,fd);
                    {lock_guard<mutex> g(lock);l.fd=-1;}
                    close(fd);
                }
            }
            state(l,result);
            if(result!=-1)return;
            for(int i=0;i<20 && !stop;i++)this_thread::sleep_for(chrono::milliseconds(100));
        }
    }
    void play(){
        pthread_set_qos_class_self_np(QOS_CLASS_USER_INITIATED,0);
        double cursor=now(),delay=2*period,release=cursor;
        int target=2;
        while(!stop){
            double t=now();
            if(t<cursor+delay){
                this_thread::sleep_for(chrono::duration<double>(min(.010,cursor+delay-t)));
                continue;
            }
            // Account for missed deadlines even when the host resumes after a stall.
            auto skipped=uint64_t(floor(max(0.,t-(cursor+delay))/period));
            cursor+=double(skipped)*period;
            Frame f[2];
            {
                lock_guard<mutex> g(lock);
                int demand=1;
                for(int i=0;i<2;++i){
                    f[i]=lanes[i].select(cursor);
                    if(!lanes[i].address.empty())demand=max(demand,lanes[i].demand());
                }
                stats.reserveMs=delay*1000;
                if(demand>=target){target=demand;release=t+3;}
                else if(t>=release){--target;release=t+3;}
                delay+=clamp(target*period-delay,-period/4,period/4);
                stats.ticks+=1+skipped;
            }
            cursor+=period;
            if(f[0].slot<0 && f[1].slot<0)continue;
            double ms=pair_render(gpu,f[0].slot,f[1].slot);
            double end=now();
            lock_guard<mutex> g(lock);
            if(ms<0){for(auto& l:lanes)l.stats.state=-4;stop=true;return;}
            stats.gpuMs=stats.gpuMs ? .9*stats.gpuMs+.1*ms:ms;
            if(f[0].slot>=0 && f[1].slot>=0){
                ++stats.both;
                stats.skewMs=abs(f[0].time-f[1].time)*1000;
            }
            for(int i=0;i<2;++i)if(f[i].slot>=0){
                auto& l=lanes[i];
                l.free.push_back(f[i].slot);
                ++l.stats.updated;
                if(l.last){
                    double gap=(end-l.last)*1000;
                    l.stats.maxGap=max(l.stats.maxGap,gap);
                    if(gap>200)++l.stats.gaps;
                }
                l.last=end;
                l.stats.waitMs=(end-f[i].ready)*1000;
            }
        }
    }
    void start(){
        gpu=pair_open();
        if(!gpu){for(auto& l:lanes)state(l,-4);return;}
        for(int i=0;i<2;++i){
            Lane& l=lanes[i];
            if(l.address.empty())continue;
            for(int n=0;n<9;++n)l.free.push_back(i*9+n);
            l.receiver=thread([this,i]{run(lanes[i]);});
        }
        play();
    }
    ~Session(){
        stop=true;
        {lock_guard<mutex> g(lock);for(auto& l:lanes)if(l.fd>=0)shutdown(l.fd,SHUT_RDWR);}
        if(clockThread.joinable())clockThread.join();
        for(auto& l:lanes)if(l.receiver.joinable())l.receiver.join();
        if(gpu)pair_close(gpu);
    }
};
}

void *mv_open(const char *a,bool na,const char *b,bool nb){
    auto s=new Session;
    s->lanes[0].address=a;s->lanes[0].isNDI=na;
    s->lanes[1].address=b;s->lanes[1].isNDI=nb;
    s->clockThread=thread([s]{@autoreleasepool{s->start();}});
    return s;
}
void mv_close(void *ctx){delete static_cast<Session*>(ctx);}
void mv_status(void *ctx,MVStats *out){
    auto s=static_cast<Session*>(ctx);
    lock_guard<mutex> g(s->lock);
    *out=s->stats;
    for(int i=0;i<2;++i){
        auto& l=s->lanes[i];
        auto& v=i ? out->right:out->left;
        v=l.stats;v.depth=int(l.pending.size());v.age=l.last ? now()-l.last:-1;
    }
}
bool mv_draw(void *ctx,int32_t i,void *drawable){
    auto s=static_cast<Session*>(ctx);
    if(i<0 || i>1)return false;
    {lock_guard<mutex> g(s->lock);if(!s->lanes[i].stats.updated)return false;}
    if(!pair_present(s->gpu,i,drawable))return false;
    lock_guard<mutex> g(s->lock);++s->lanes[i].stats.drawn;return true;
}
char *mv_sources(const char *ips){
    @autoreleasepool {
        auto& api=ndi();if(!api.valid)return nullptr;
        Finder config{true,nullptr,*ips ? ips:nullptr};
        auto finder=api.find(&config);
        if(!finder)return nullptr;
        double end=now()+2;
        while(now()<end)api.wait(finder,150);
        uint32_t count=0;auto sources=api.list(finder,&count);
        NSMutableArray *rows=[NSMutableArray array];
        for(uint32_t i=0;i<count && sources;++i){
            auto& src=sources[i];
            NSString *name=src.name ? [NSString stringWithUTF8String:src.name]:nil;
            NSString *url=src.url ? [NSString stringWithUTF8String:src.url]:nil;
            if(name.length && name.length<=512)[rows addObject:@[name,url ?: @""]];
        }
        api.endFind(finder);
        NSData *bytes=[NSJSONSerialization dataWithJSONObject:rows options:0 error:nil];
        return bytes ? strndup((const char *)bytes.bytes,bytes.length):nullptr;
    }
}
void mv_free(char *text){free(text);}
