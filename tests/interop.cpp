// Optional independent receiver using the official libomt SDK.
#include <libomt.h>
#include <cstdio>
#include <cstring>

int main() {
    auto *r=omt_receive_create("omt://127.0.0.1:6501",OMTFrameType_Video,
                               OMTPreferredVideoFormat_BGRA,OMTReceiveFlags_None);
    if (!r) return 2;
    int64_t last=-1;
    int count=0;
    for (;count<120;++count) {
        auto *f=omt_receive(r,OMTFrameType_Video,4000);
        if (!f || f->Type!=OMTFrameType_Video || f->Codec!=OMTCodec_BGRA ||
            f->Width!=1920 || f->Height!=1080 || f->FrameRateN!=60 ||
            f->FrameRateD!=1 || !f->Data || f->Stride<1920*4 ||
            f->DataLength<1080*f->Stride || f->Timestamp<=last) break;
        unsigned code=0;
        auto *row=static_cast<unsigned char *>(f->Data)+945*f->Stride;
        for (int i=0;i<20;++i) code=2*code+(row[4*(96*i+48)]>128);
        unsigned id=((f->Timestamp*60+5000000)/10000000)&65535;
        if (code!=(65536|id)) break;
        last=f->Timestamp;
    }
    omt_receive_destroy(r);
    omt_shutdown();
    printf("libomt · %d/120 images vérifiées\n",count);
    return count!=120;
}
