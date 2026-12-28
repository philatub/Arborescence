// Two full-resolution SDR surfaces. Input belongs to the decoder until commit.
// The Python bridge recycles a slot only after its command has completed.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <QuartzCore/CAMetalLayer.h>
#include <array>
#include <memory>

namespace {
constexpr int W=3840,H=2160,N=18;
constexpr char source[]=R"metal(
#include <metal_stdlib>
using namespace metal;
inline float4 rgb(int y, int u, int v) {
    int l=(y-16)*298+128;
    int3 c=clamp((l+int3(459*v,-55*u-136*v,541*u)) >> 8,0,255);
    return float4(float3(c)/255.f,1.f);
}
kernel void pair709(device const uchar4 *left [[buffer(0)]],
                    device const uchar4 *right [[buffer(1)]],
                    constant uint &mask [[buffer(2)]],
                    texture2d_array<float,access::write> dst [[texture(0)]],
                    uint3 p [[thread_position_in_grid]]) {
    if (!(mask & (1u<<p.z))) return;
    uint k=p.y*1920+p.x;
    int4 a=int4(p.z ? right[k] : left[k]);
    uint2 xy=uint2(p.x*2,p.y);
    dst.write(rgb(a.y,a.x-128,a.z-128),xy,p.z);
    dst.write(rgb(a.w,a.x-128,a.z-128),xy+uint2(1,0),p.z);
}
struct Vertex { float4 pos [[position]]; float2 uv; };
vertex Vertex previewVertex(uint id [[vertex_id]]) {
    float2 uv=float2((id<<1)&2,id&2);
    return { float4(uv.x*2-1,1-uv.y*2,0,1),uv };
}
fragment float4 previewFragment(Vertex v [[stage_in]],texture2d_array<float> video [[texture(0)]],
                                constant uint &layer [[buffer(0)]]) {
    constexpr sampler filtering(filter::linear,address::clamp_to_edge);
    return video.sample(filtering,v.uv,layer);
}
)metal";
struct Pair {
    id<MTLDevice> dev;
    id<MTLCommandQueue> queue;
    id<MTLComputePipelineState> kernel;
    id<MTLTexture> output;
    id<MTLRenderPipelineState> preview;
    std::array<id<MTLBuffer>,N> slots;
};
}

extern "C" void *pair_open() {
    @autoreleasepool {
        auto p=std::make_unique<Pair>();
        p->dev=MTLCreateSystemDefaultDevice();
        if (!p->dev || !p->dev.hasUnifiedMemory) return nullptr;
        p->queue=[p->dev newCommandQueue];
        NSError *err=nil;
        id<MTLLibrary> lib=[p->dev newLibraryWithSource:[NSString stringWithUTF8String:source]
                                             options:nil error:&err];
        id<MTLFunction> fn=[lib newFunctionWithName:@"pair709"];
        if (fn) p->kernel=[p->dev newComputePipelineStateWithFunction:fn error:&err];
        if (!p->kernel || !p->queue) {
            NSLog(@"Arborescence Metal: %@",err);
            return nullptr;
        }
        auto render=[MTLRenderPipelineDescriptor new];
        render.vertexFunction=[lib newFunctionWithName:@"previewVertex"];
        render.fragmentFunction=[lib newFunctionWithName:@"previewFragment"];
        render.colorAttachments[0].pixelFormat=MTLPixelFormatBGRA8Unorm;
        p->preview=[p->dev newRenderPipelineStateWithDescriptor:render error:&err];
        if (!p->preview) { NSLog(@"Metal preview: %@",err); return nullptr; }
        auto desc=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                   width:W height:H mipmapped:NO];
        desc.textureType=MTLTextureType2DArray;
        desc.arrayLength=2;
        desc.storageMode=MTLStorageModeShared;
        desc.usage=MTLTextureUsageShaderWrite|MTLTextureUsageShaderRead;
        p->output=[p->dev newTextureWithDescriptor:desc];
        if (!p->output) return nullptr;
        for (auto &slot:p->slots) {
            slot=[p->dev newBufferWithLength:W*H*2 options:MTLResourceStorageModeShared];
            if (!slot) return nullptr;
        }
        return p.release();
    }
}

extern "C" void *pair_input(Pair *p,int i) {
    return p && i>=0 && i<N ? [p->slots[i] contents] : nullptr;
}

extern "C" double pair_render(Pair *p,int a,int b) {
    if (!p || a < -1 || b < -1 || a>=N || b>=N || (a<0 && b<0)) return -1;
    @autoreleasepool {
        auto job=[p->queue commandBuffer];
        auto encoder=[job computeCommandEncoder];
        if (!encoder) return -1;
        [encoder setComputePipelineState:p->kernel];
        // Bind a valid surface even for a missing lane. Its prior output is held.
        uint32_t mask=(a>=0 ? 1u:0u)|(b>=0 ? 2u:0u);
        [encoder setBuffer:p->slots[a>=0?a:b] offset:0 atIndex:0];
        [encoder setBuffer:p->slots[b>=0?b:a] offset:0 atIndex:1];
        [encoder setBytes:&mask length:sizeof(mask) atIndex:2];
        [encoder setTexture:p->output atIndex:0];
        [encoder dispatchThreads:MTLSizeMake(W/2,H,2) threadsPerThreadgroup:MTLSizeMake(16,8,1)];
        [encoder endEncoding];
        [job commit];
        [job waitUntilCompleted];
        if (job.status!=MTLCommandBufferStatusCompleted) return -1;
        return (job.GPUEndTime-job.GPUStartTime)*1000.;
    }
}

// Readback is for the synthetic validation only, never for a live camera.
extern "C" bool pair_check_pixels(Pair *p,int layer,int y,void *dst) {
    if (!p || !dst || layer<0 || layer>1 || y<0 || y>=H) return false;
    [p->output getBytes:dst bytesPerRow:4*W bytesPerImage:4*W
            fromRegion:MTLRegionMake2D(0,y,W,1) mipmapLevel:0 slice:layer];
    return true;
}
extern "C" void pair_close(Pair *p) {delete p;}

// Same serial Metal queue as the decoder. No readback or CPU scaling.
extern "C" bool pair_present(Pair *p,uint32_t layer,void *opaque) {
    if (!p || layer>1 || !opaque) return false;
    id<CAMetalDrawable> drawable=(__bridge id<CAMetalDrawable>)opaque;
    auto pass=[MTLRenderPassDescriptor renderPassDescriptor];
    pass.colorAttachments[0].texture=drawable.texture;
    pass.colorAttachments[0].loadAction=MTLLoadActionDontCare;
    pass.colorAttachments[0].storeAction=MTLStoreActionStore;
    auto job=[p->queue commandBuffer];
    auto enc=[job renderCommandEncoderWithDescriptor:pass];
    if (!enc) return false;
    [enc setRenderPipelineState:p->preview];
    [enc setFragmentTexture:p->output atIndex:0];
    [enc setFragmentBytes:&layer length:sizeof(layer) atIndex:0];
    [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
    [enc endEncoding];
    [job presentDrawable:drawable];
    [job commit];
    return true;
}
