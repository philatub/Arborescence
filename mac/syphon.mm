#import <Cocoa/Cocoa.h>
#import <Metal/Metal.h>
#import <Syphon/Syphon.h>

// All Syphon entry points run on the main thread. The encoder reads its own copy.
static id<MTLDevice> device;
static id<MTLCommandQueue> queue;
static SyphonMetalClient *client;
static SyphonMetalServer *fixture;
static id<MTLTexture> testTexture;

static void pump(double seconds) {
    [[NSRunLoop currentRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:seconds]];
}
static NSString *label(NSDictionary *d) {
    return [NSString stringWithFormat:@"%@/%@", d[SyphonServerDescriptionAppNameKey] ?: @"",
            d[SyphonServerDescriptionNameKey] ?: @""];
}
extern "C" void ar_list() {
    @autoreleasepool {
        SyphonServerDirectory *dir = SyphonServerDirectory.sharedDirectory;
        pump(1);
        for (NSDictionary *d in dir.servers) puts(label(d).UTF8String);
    }
}
extern "C" int ar_open(const char *source, int w, int h) {
    @autoreleasepool {
        device = MTLCreateSystemDefaultDevice();
        queue = [device newCommandQueue];
        if (!queue) return 0;
        NSDictionary *description = nil;
        if (!source) {
            fixture = [[SyphonMetalServer alloc] initWithName:@"Arborescence QA" device:device
                      options:@{SyphonServerOptionIsPrivate:@YES}];
            description = fixture.serverDescription;
            MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:
                                      MTLPixelFormatBGRA8Unorm width:w height:h mipmapped:NO];
            d.storageMode = MTLStorageModeShared;
            testTexture = [device newTextureWithDescriptor:d];
            if (!testTexture) return 0;
        } else {
            SyphonServerDirectory *dir = SyphonServerDirectory.sharedDirectory;
            pump(1);
            for (NSDictionary *d in dir.servers) {
                if ([label(d) isEqualToString:[NSString stringWithUTF8String:source]]) {
                    if (description) return 0; // Refuse ambiguous routes.
                    description = d;
                }
            }
        }
        if (!description) return 0;
        client = [[SyphonMetalClient alloc] initWithServerDescription:description device:device
                                          options:nil newFrameHandler:nil];
        pump(.1);
        return client != nil;
    }
}
extern "C" int ar_read(void *dst, int w, int h) {
    @autoreleasepool {
        if (fixture) {
            [testTexture replaceRegion:MTLRegionMake2D(0,0,w,h) mipmapLevel:0 withBytes:dst bytesPerRow:w*4];
            id<MTLCommandBuffer> cb = [queue commandBuffer];
            [fixture publishFrameTexture:testTexture onCommandBuffer:cb imageRegion:NSMakeRect(0,0,w,h) flipped:NO];
            [cb commit];
            [cb waitUntilCompleted];
            if (cb.status != MTLCommandBufferStatusCompleted) return -1;
        }
        pump(.0003);
        if (!client.isValid) return -1;
        if (!client.hasNewFrame && !fixture) return 0;
        id<MTLTexture> image = [client newFrameImage];
        if (!image) return 0;
        if (image.width != (NSUInteger)w || image.height != (NSUInteger)h ||
            image.pixelFormat != MTLPixelFormatBGRA8Unorm) return -2;
        [image getBytes:dst bytesPerRow:w*4 fromRegion:MTLRegionMake2D(0,0,w,h) mipmapLevel:0];
        return 1;
    }
}
extern "C" void ar_stop() {
    @autoreleasepool {
        [client stop]; [fixture stop];
        client = nil; fixture = nil; testTexture = nil; queue = nil; device = nil;
    }
}

extern "C" void ar_pump() { @autoreleasepool { pump(.0003); } }
