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
