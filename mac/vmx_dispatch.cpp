// Private to the UHD monitor. These two C++ entry points belong to the
// libvmx revision pinned by compile_multiview.sh, not the public OMT ABI.
#include <dispatch/dispatch.h>
#include "vmxcodec.h"

extern void VMX_ResetStream(VMX_INSTANCE *);
extern void VMX_DecodeSlices(VMX_INSTANCE *,int,int);

static void decodeGroup(void *opaque, size_t index) {
    auto v=static_cast<VMX_INSTANCE *>(opaque);
    // 135 independent 16-line slices. Avoid a fixed half-image per thread
    // when the second half runs on a slower core.
    constexpr int groupSize=15;
    VMX_DecodeSlices(v,int(index)*groupSize,groupSize);
}

extern "C" int mv_decode422(void *opaque,void *data,int size,void *out,int stride) {
    auto v=static_cast<VMX_INSTANCE *>(opaque);
    if(!v || !data || !out || stride!=7680 || size<=0 ||
       VMX_LoadFrom(v,static_cast<BYTE *>(data),size)!=VMX_ERR_OK ||
       v->Format!=VMX_FORMAT_PROGRESSIVE || v->Planes[0].Size.width!=3840 ||
       v->Planes[0].Size.height!=2160 || v->SliceCount!=135) return 0;
    VMX_ResetStream(v);
    v->ImageData=static_cast<BYTE *>(out);
    v->ImageStride=stride;
    v->ImageFormat=VMX_IMAGE_UYVY;
    // Synchronous barrier before the Metal slot can be published.
    dispatch_apply_f(9,DISPATCH_APPLY_AUTO,v,decodeGroup);
    return 1;
}
