// Compare decoded UYVY byte for byte with the SDK using two independent lanes.
#include <cassert>
#include <chrono>
#include <cstdio>
#include <vector>
#include <thread>
#include <pthread.h>
extern "C" {
void *ar_new(int,int,int);
int ar_encode420(void*,void*,int,int,void*,int);
int ar_decode422(void*,void*,int,void*,int);
int mv_decode422(void*,void*,int,void*,int);
void VMX_Destroy(void*);
}

using Clock=std::chrono::steady_clock;
void test(int lane){
    pthread_set_qos_class_self_np(QOS_CLASS_USER_INITIATED,0);
    const int w=3840,h=2160;
    std::vector<unsigned char> in(w*h*3/2),packet(10<<20),a(w*h*2),b(w*h*2);
    void *enc=ar_new(w,h,2),*ref=ar_new(w,h,2),*fast=ar_new(w,h,2);
    assert(enc && ref && fast);
    double total[2]={};
    for(int f=0;f<6;f++){
        for(int i=0;i<int(in.size());i++)in[i]=(i/w+f+i/(1+lane)+(i%w>>4)*f)%256;
        int n=ar_encode420(enc,in.data(),w,h,packet.data(),int(packet.size()));
        assert(n>0 && !mv_decode422(fast,packet.data(),n,b.data(),1));
        for(int i=0;i<20;++i){
            bool useNew=((i+f)&1);
            auto t=Clock::now();
            int ok=(useNew ? mv_decode422:ar_decode422)(useNew ? fast:ref,packet.data(),n,
                                                        useNew ? b.data():a.data(),w*2);
            total[useNew]+=std::chrono::duration<double,std::milli>(Clock::now()-t).count();
            assert(ok);
            if(i%2)assert(a==b);
        }
    }
    printf("lane %d · 60 frames · two workers %.2f ms · dispatch %.2f ms · pixels OK\n",
           lane,total[0]/60,total[1]/60);
    VMX_Destroy(enc);VMX_Destroy(ref);VMX_Destroy(fast);
}
int main(){std::thread other(test,1);test(0);other.join();}
