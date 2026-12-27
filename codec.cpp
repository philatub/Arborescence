#include "vmxcodec.h"
#include <algorithm>
#include <cstdint>

// One instance per channel and per direction. Buffers belong to the caller.
extern "C" VMX_INSTANCE *ar_new(int w, int h, int threads) {
    auto *v = VMX_Create({w,h}, VMX_PROFILE_OMT_SQ, VMX_COLORSPACE_BT709);
    if (v) VMX_SetThreads(v,threads);
    return v;
}
extern "C" VMX_INSTANCE *ar_sd(int w, int h, int threads) {
    auto *v = VMX_Create({w,h}, VMX_PROFILE_OMT_SQ, VMX_COLORSPACE_BT601);
    if (v) VMX_SetThreads(v,threads);
    return v;
}
extern "C" VMX_INSTANCE *ar_camera(int w, int h, int threads, int profile) {
    const VMX_PROFILE modes[] = {VMX_PROFILE_OMT_LQ, VMX_PROFILE_OMT_SQ, VMX_PROFILE_OMT_HQ};
    if (profile < 0 || profile > 2 || threads < 1 || threads > 4) return nullptr;
    auto *v = VMX_Create({w,h}, modes[profile], h <= 480 ? VMX_COLORSPACE_BT601 : VMX_COLORSPACE_BT709);
    if (v) VMX_SetThreads(v,threads);
    return v;
}
extern "C" int ar_encode422(VMX_INSTANCE *v, BYTE *src, int w, int h, BYTE *packet, int capacity) {
    if (VMX_EncodeUYVY(v,src,2*w,0) != VMX_ERR_OK) return 0;
    return VMX_SaveTo(v,packet,capacity);
}
extern "C" int ar_encode420(VMX_INSTANCE *v, BYTE *y, int w, int h, BYTE *packet, int capacity) {
    BYTE *u = y + w*h, *cr = u + w*h/4;
    if (VMX_EncodeYV12(v,y,w,u,w/2,cr,w/2,0) != VMX_ERR_OK) return 0;
    return VMX_SaveTo(v,packet,capacity);
}
extern "C" int ar_encode(VMX_INSTANCE *v, BYTE *pixels, int stride, BYTE *packet, int capacity) {
    if (VMX_EncodeBGRX(v,pixels,stride,0) != VMX_ERR_OK) return 0;
    return VMX_SaveTo(v,packet,capacity);
}
extern "C" int ar_decode(VMX_INSTANCE *v, BYTE *packet, int size, BYTE *pixels, int stride) {
    return VMX_LoadFrom(v,packet,size) == VMX_ERR_OK &&
           VMX_DecodeBGRX(v,pixels,stride) == VMX_ERR_OK;
}
extern "C" void ar_pattern(uint32_t *p, int w, int h, int channel, int frame, int detail) {
    const uint32_t bars[] = {0xffffff,0xffff00,0x00ffff,0x00ff00,0xff00ff,0xff0000,0x0000ff,0};
    for (int y=0;y<h;y++) {
        for (int x=0;x<w;x++) {
            uint32_t rgb = bars[x*8/w];
            if (detail && y>h/4) {
                unsigned k = (x+frame*3) ^ (y+channel*37);
                rgb = (k*0x01050bU) & 0x00ffffff;
            }
            if (y>=h*3/4) {
                int cell = x*20/w;
                int code = ((channel<<16) | (frame&65535));
                rgb = (code & (1<<(19-cell))) ? 0xeeeeee : 0x101010;
            }
            if (y>=h/2 && y<h*3/4 && (x+frame*8+channel*64)%w<24) rgb ^= 0xffffff;
            p[y*w+x] = 0xff000000 | rgb;
        }
    }
}
extern "C" int ar_decode422(VMX_INSTANCE *v, BYTE *packet, int size, BYTE *pixels, int stride) {
    return VMX_LoadFrom(v,packet,size) == VMX_ERR_OK &&
           VMX_DecodeUYVY(v,pixels,stride) == VMX_ERR_OK;
}

#if defined(__linux__) && defined(__aarch64__)
// This entry point uses the slice API of the libvmx revision pinned in build.sh.
// DMA-BUF YU16 has three planes with 1088 allocated rows and 1080 visible.
#include "thread_tasks.h"
extern void VMX_ResetStream(VMX_INSTANCE*);
extern "C" void VMX_DecodePlane(VMX_INSTANCE*, VMX_PLANE*, VMX_SLICE_SET*);
extern "C" int ar_decode_yu16(VMX_INSTANCE *v, BYTE *packet, int size, BYTE *dst, int capacity) {
    constexpr int yBytes=1920*1088;
    if (!v || !dst || capacity<2*yBytes || v->Planes[0].Size.width!=1920 ||
        v->Planes[0].Size.height!=1080 || v->AlignedHeight!=1088 || v->SliceCount!=68 ||
        v->Planes[0].Stride!=1920 || v->Planes[1].Stride!=960 || v->Planes[2].Stride!=960 ||
        v->Threads<1 || !v->Tasks || v->Threads>v->Tasks->numThreads ||
        VMX_LoadFrom(v,packet,size)!=VMX_ERR_OK || v->Format!=VMX_FORMAT_PROGRESSIVE) return 0;
    VMX_ResetStream(v);
    auto decode=[v,dst](int begin,int end) {
        VMX_PLANE planes[]={v->Planes[0],v->Planes[1],v->Planes[2]};
        planes[0].Data=dst;
        planes[1].Data=dst+yBytes;
        planes[2].Data=dst+yBytes+yBytes/2;
        for(int i=begin;i<end;i++)
            for(auto &plane:planes)VMX_DecodePlane(v,&plane,v->Slices[i]);
    };
    // Use the caller for one partition to avoid an extra worker and wakeup.
    const int n=v->Threads;
    for(int i=1;i<n;i++)
        v->Tasks->tasks[i-1]->Push([=]{decode(68*i/n,68*(i+1)/n);});
    decode(0,68/n);
    for(int i=1;i<n;i++)v->Tasks->tasks[i-1]->Join();
    return 1;
}
#endif
