// MIT. Vulkan compute and presentation, fixed 1080p output. Each job owns both buffers
// until its completion fence signals. No software ICD.
#include <vulkan/vulkan_core.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API __attribute__((visibility("default")))
#endif
#define OUTPUT (1920*1080)
#define SLOTS 4
#define VK(call) do { VkResult r=(call); if (r!=VK_SUCCESS) { \
    fprintf(stderr,"%s: VkResult %d\n",#call,r); return 0; } } while (0)

#include "present.h"

typedef struct {
    VkBuffer buf;
    VkDeviceMemory mem;
    void *map;
} Buffer;
typedef struct {
    Buffer in, out;
    VkCommandBuffer cmd;
    VkFence fence;
    VkQueryPool queries;
    int busy;
} Job;
typedef struct {
    Presenter view;
    VkInstance instance;
    VkDevice dev;
    VkQueue queue;
    VkPhysicalDeviceMemoryProperties props;
    VkCommandPool commands;
    VkDescriptorSetLayout set;
    VkDescriptorPool pool;
    VkPipelineLayout layout;
    VkShaderModule shader;
    VkPipeline pipeline;
    Job jobs[SLOTS];
    unsigned scale, bits, camera, count;
    float tick;
    char name[VK_MAX_PHYSICAL_DEVICE_NAME_SIZE];
} Engine;

static int alloc_buffer(Engine *e, Buffer *b, size_t size) {
    VkBufferCreateInfo info={.sType=VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,
        .size=size,.usage=VK_BUFFER_USAGE_STORAGE_BUFFER_BIT|VK_BUFFER_USAGE_TRANSFER_SRC_BIT};
    VK(vkCreateBuffer(e->dev,&info,NULL,&b->buf));
    VkMemoryRequirements req;
    vkGetBufferMemoryRequirements(e->dev,b->buf,&req);
    unsigned flags=VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
    int type=-1;
    for (unsigned i=0;i<e->props.memoryTypeCount;i++) {
        unsigned mask=e->props.memoryTypes[i].propertyFlags;
        if ((req.memoryTypeBits&(1u<<i)) && (mask&flags)==flags) {
            type=(int)i;
            if (mask&VK_MEMORY_PROPERTY_HOST_CACHED_BIT) break;
        }
    }
    if (type<0) return 0;
    VkMemoryAllocateInfo ai={.sType=VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
        .allocationSize=req.size,.memoryTypeIndex=(unsigned)type};
    VK(vkAllocateMemory(e->dev,&ai,NULL,&b->mem));
    VK(vkBindBufferMemory(e->dev,b->buf,b->mem,0));
    VK(vkMapMemory(e->dev,b->mem,0,size,0,&b->map));
    return 1;
}

static int setup_job(Engine *e, Job *j) {
    unsigned pixels=OUTPUT*e->scale*e->scale;
    unsigned src=e->camera ? pixels*3/2 : pixels*2;
    unsigned dst=e->camera ? (e->camera==3 ? OUTPUT : pixels)*3/2 : OUTPUT*4;
    if (!alloc_buffer(e,&j->in,src) || !alloc_buffer(e,&j->out,dst)) return 0;
    VkDescriptorSetAllocateInfo alloc={.sType=VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
        .descriptorPool=e->pool,.descriptorSetCount=1,.pSetLayouts=&e->set};
    VkDescriptorSet ds;
    VK(vkAllocateDescriptorSets(e->dev,&alloc,&ds));
    VkDescriptorBufferInfo buffers[]={{j->in.buf,0,VK_WHOLE_SIZE},{j->out.buf,0,VK_WHOLE_SIZE}};
    for (unsigned i=0;i<2;i++) {
        VkWriteDescriptorSet write={.sType=VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET,
            .dstSet=ds,.dstBinding=i,.descriptorCount=1,.descriptorType=VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,
            .pBufferInfo=&buffers[i]};
        vkUpdateDescriptorSets(e->dev,1,&write,0,NULL);
    }
    VkFenceCreateInfo fi={.sType=VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
    VK(vkCreateFence(e->dev,&fi,NULL,&j->fence));
    VkCommandBufferAllocateInfo ci={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
        .commandPool=e->commands,.commandBufferCount=1};
    VK(vkAllocateCommandBuffers(e->dev,&ci,&j->cmd));
    VkCommandBufferBeginInfo begin={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
    VK(vkBeginCommandBuffer(j->cmd,&begin));
    vkCmdBindPipeline(j->cmd,VK_PIPELINE_BIND_POINT_COMPUTE,e->pipeline);
    vkCmdBindDescriptorSets(j->cmd,VK_PIPELINE_BIND_POINT_COMPUTE,e->layout,0,1,&ds,0,NULL);
    vkCmdPushConstants(j->cmd,e->layout,VK_SHADER_STAGE_COMPUTE_BIT,0,4,e->camera ? &e->camera : &e->scale);
    if (e->bits) {
        VkQueryPoolCreateInfo q={.sType=VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO,
            .queryType=VK_QUERY_TYPE_TIMESTAMP,.queryCount=2};
        VK(vkCreateQueryPool(e->dev,&q,NULL,&j->queries));
        vkCmdResetQueryPool(j->cmd,j->queries,0,2);
        vkCmdWriteTimestamp(j->cmd,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,j->queries,0);
    }
    if (e->camera) vkCmdDispatch(j->cmd,e->camera==2 ? 60 : 30,e->camera==2 ? 102 : 203,1);
    else vkCmdDispatch(j->cmd,60,135,1);
    if (e->bits)
        vkCmdWriteTimestamp(j->cmd,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,j->queries,1);
    VkMemoryBarrier barrier={.sType=VK_STRUCTURE_TYPE_MEMORY_BARRIER,
        .srcAccessMask=VK_ACCESS_SHADER_WRITE_BIT,.dstAccessMask=VK_ACCESS_HOST_READ_BIT};
    vkCmdPipelineBarrier(j->cmd,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_HOST_BIT,
                         0,1,&barrier,0,NULL,0,NULL);
    VK(vkEndCommandBuffer(j->cmd));
    return 1;
}

static int init(Engine *e,const uint32_t *spv, size_t bytes) {
    VkInstanceCreateInfo ii={.sType=VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
    const char *extensions[]={VK_KHR_SURFACE_EXTENSION_NAME,PLATFORM_SURFACE};
    int live=e->view.window!=NULL;
    if (!e->count) e->count=2;
    if (live) { ii.enabledExtensionCount=2; ii.ppEnabledExtensionNames=extensions; }
    VK(vkCreateInstance(&ii,NULL,&e->instance));
    if (live && !attach(&e->view,e->instance)) return 0;
    VkPhysicalDevice gpu[16];
    uint32_t count=16, family=0;
    VK(vkEnumeratePhysicalDevices(e->instance,&count,gpu));
    VkPhysicalDevice chosen=NULL;
    for (unsigned i=0;i<count && !chosen;i++) {
        VkPhysicalDeviceProperties p;
        vkGetPhysicalDeviceProperties(gpu[i],&p);
        if (p.deviceType!=VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU &&
            p.deviceType!=VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU) continue;
        VkQueueFamilyProperties queues[32];
        uint32_t n=32;
        vkGetPhysicalDeviceQueueFamilyProperties(gpu[i],&n,queues);
        for (unsigned k=0;k<n;k++) if (queues[k].queueFlags&VK_QUEUE_COMPUTE_BIT) {
            if (live) {
                VkBool32 supported=VK_FALSE;
                VK(vkGetPhysicalDeviceSurfaceSupportKHR(gpu[i],k,e->view.surface,&supported));
                if (!supported) continue;
            }
            family=k;
            e->bits=queues[k].timestampValidBits;
            e->tick=p.limits.timestampPeriod;
            chosen=gpu[i];
            snprintf(e->name,sizeof(e->name),"%s",p.deviceName);
            break;
        }
    }
    if (!chosen) { fprintf(stderr,"No hardware Vulkan compute queue\n"); return 0; }
    vkGetPhysicalDeviceMemoryProperties(chosen,&e->props);
    float priority=1;
    VkDeviceQueueCreateInfo qi={.sType=VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
        .queueFamilyIndex=family,.queueCount=1,.pQueuePriorities=&priority};
    VkDeviceCreateInfo di={.sType=VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,
        .queueCreateInfoCount=1,.pQueueCreateInfos=&qi};
    const char *swap=VK_KHR_SWAPCHAIN_EXTENSION_NAME;
    if (live) { di.enabledExtensionCount=1; di.ppEnabledExtensionNames=&swap; }
    VK(vkCreateDevice(chosen,&di,NULL,&e->dev));
    vkGetDeviceQueue(e->dev,family,0,&e->queue);
    VkCommandPoolCreateInfo pool={.sType=VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,
        .queueFamilyIndex=family,.flags=VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT};
    VK(vkCreateCommandPool(e->dev,&pool,NULL,&e->commands));
    if (live && !swapchain(&e->view,chosen,e->dev,e->commands)) return 0;
    VkDescriptorPoolSize size={VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,2*SLOTS};
    VkDescriptorPoolCreateInfo dpi={.sType=VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
        .maxSets=SLOTS,.poolSizeCount=1,.pPoolSizes=&size};
    VK(vkCreateDescriptorPool(e->dev,&dpi,NULL,&e->pool));
    VkDescriptorSetLayoutBinding bindings[]={
        {0,VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,1,VK_SHADER_STAGE_COMPUTE_BIT,NULL},
        {1,VK_DESCRIPTOR_TYPE_STORAGE_BUFFER,1,VK_SHADER_STAGE_COMPUTE_BIT,NULL}};
    VkDescriptorSetLayoutCreateInfo si={.sType=VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
        .bindingCount=2,.pBindings=bindings};
    VK(vkCreateDescriptorSetLayout(e->dev,&si,NULL,&e->set));
    VkPushConstantRange range={VK_SHADER_STAGE_COMPUTE_BIT,0,4};
    VkPipelineLayoutCreateInfo li={.sType=VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
        .setLayoutCount=1,.pSetLayouts=&e->set,.pushConstantRangeCount=1,.pPushConstantRanges=&range};
    VK(vkCreatePipelineLayout(e->dev,&li,NULL,&e->layout));
    VkShaderModuleCreateInfo mi={.sType=VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO,
        .codeSize=bytes,.pCode=spv};
    VK(vkCreateShaderModule(e->dev,&mi,NULL,&e->shader));
    VkComputePipelineCreateInfo ci={.sType=VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO,
        .layout=e->layout,.stage={.sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,
        .stage=VK_SHADER_STAGE_COMPUTE_BIT,.module=e->shader,.pName="main"}};
    VK(vkCreateComputePipelines(e->dev,VK_NULL_HANDLE,1,&ci,NULL,&e->pipeline));
    for (unsigned k=0;k<e->count;k++) if (!setup_job(e,&e->jobs[k])) return 0;
    return 1;
}

API void ar_free(Engine *e) {
    if (!e) return;
    if (e->dev) {
        VkDevice d=e->dev;
        vkDeviceWaitIdle(d);
        if (e->view.window) detach(&e->view,d);
        vkDestroyCommandPool(d,e->commands,NULL);
        vkDestroyDescriptorPool(d,e->pool,NULL);
        vkDestroyPipeline(d,e->pipeline,NULL);
        vkDestroyShaderModule(d,e->shader,NULL);
        vkDestroyPipelineLayout(d,e->layout,NULL);
        vkDestroyDescriptorSetLayout(d,e->set,NULL);
        for (int i=0;i<SLOTS;i++) {
            Job *j=&e->jobs[i];
            vkDestroyQueryPool(d,j->queries,NULL);
            vkDestroyFence(d,j->fence,NULL);
            for (int k=0;k<2;k++) {
                Buffer *b=k?&j->in:&j->out;
                if (b->map) vkUnmapMemory(d,b->mem);
                vkDestroyBuffer(d,b->buf,NULL);
                vkFreeMemory(d,b->mem,NULL);
            }
        }
        vkDestroyDevice(d,NULL);
    }
    if (e->view.surface) vkDestroySurfaceKHR(e->instance,e->view.surface,NULL);
    if (e->instance) vkDestroyInstance(e->instance,NULL);
    free(e);
}

API Engine *ar_display_slots(unsigned scale,const uint32_t *spv,size_t bytes,void *display,void *window,unsigned slots) {
    if (slots!=2 && slots!=SLOTS) return NULL;
    if ((scale!=1 && scale!=2) || !spv || bytes<20 || bytes%4) return NULL;
    Engine *e=calloc(1,sizeof(*e));
    if (!e) return NULL;
    e->count=slots;
    e->view.display=display;
    e->view.window=window;
    e->scale=scale;
    if (!init(e,spv,bytes)) { ar_free(e); return NULL; }
    return e;
}
API Engine *ar_display(unsigned scale,const uint32_t *spv,size_t bytes,void *display,void *window) {
    return ar_display_slots(scale,spv,bytes,display,window,2);
}
API Engine *ar_camera(unsigned mode,const uint32_t *spv,size_t bytes) {
    if (mode<1 || mode>3 || !spv || bytes<20 || bytes%4) return NULL;
    Engine *e=calloc(1,sizeof(*e));
    if (!e) return NULL;
    e->camera=mode;
    e->scale=mode==1 ? 1 : 2;
    if (!init(e,spv,bytes)) { ar_free(e); return NULL; }
    return e;
}
API Engine *ar_init(unsigned scale,const uint32_t *spv,size_t bytes) {
    return ar_display(scale,spv,bytes,NULL,NULL);
}
API int ar_slots(Engine *e) { return e->count; }
API const char *ar_gpu(Engine *e) { return e->name; }
API void *ar_map(Engine *e,unsigned index,int output) {
    if (index>=e->count || e->jobs[index].busy) return NULL;
    return output ? e->jobs[index].out.map : e->jobs[index].in.map;
}
API int ar_submit(Engine *e,unsigned index) {
    if (index>=e->count || e->jobs[index].busy) return 0;
    Job *j=&e->jobs[index];
    VkSubmitInfo submit={.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO,
        .commandBufferCount=1,.pCommandBuffers=&j->cmd};
    VK(vkResetFences(e->dev,1,&j->fence));
    VK(vkQueueSubmit(e->queue,1,&submit,j->fence));
    j->busy=1;
    return 1;
}
API int ar_wait(Engine *e,unsigned index) {
    if (index>=e->count || !e->jobs[index].busy) return 0;
    Job *j=&e->jobs[index];
    VK(vkWaitForFences(e->dev,1,&j->fence,VK_TRUE,2000000000ULL));
    j->busy=0;
    return 1;
}

API double ar_seconds(Engine *e,unsigned index) {
    if (!e->bits || index>=e->count || e->jobs[index].busy) return -1;
    uint64_t ticks[2];
    VkResult r=vkGetQueryPoolResults(e->dev,e->jobs[index].queries,0,2,
        sizeof(ticks),ticks,sizeof(uint64_t),VK_QUERY_RESULT_64_BIT|VK_QUERY_RESULT_WAIT_BIT);
    if (r!=VK_SUCCESS) return -1;
    uint64_t mask=UINT64_MAX>>(64-e->bits);
    return (double)((ticks[1]-ticks[0])&mask)*e->tick*1e-9;
}

// Independent scalar reference, built with the platform compiler's -O3.
static inline unsigned sat(int x) { return x<0 ? 0u : (x>255 ? 255u : (unsigned)x); }
static inline uint32_t rgb(int y, int u, int v) {
    int l=(y-16)*298+128;
    return 0xff000000u | sat((l+541*u)>>8) | (sat((l-55*u-136*v)>>8)<<8)
        | (sat((l+459*v)>>8)<<16);
}
API void ar_cpu(const uint8_t *restrict src,uint32_t *restrict dst,unsigned scale) {
    if (scale==1) {
        for (int i=0;i<OUTPUT/2;i++) {
            const uint8_t *p=src+i*4;
            dst[i*2]=rgb(p[1],p[0]-128,p[2]-128);
            dst[i*2+1]=rgb(p[3],p[0]-128,p[2]-128);
        }
    } else if (scale==2) {
        for (int y=0;y<1080;y++) for (int x=0;x<1920;x++) {
            const uint8_t *a=src+y*15360+x*4, *b=a+7680;
            dst[y*1920+x]=rgb((a[1]+a[3]+b[1]+b[3]+2)/4,
                (a[0]+b[0]+1)/2-128,(a[2]+b[2]+1)/2-128);
        }
    }
}

// 1 = input may be reused, 2 = still in flight, 0 = device error.
API int ar_available(Engine *e,unsigned index) {
    if (index>=e->count) return 0;
    Job *j=&e->jobs[index];
    if (j->busy) {
        VkResult r=vkGetFenceStatus(e->dev,j->fence);
        if (r==VK_NOT_READY) return 2;
        if (r!=VK_SUCCESS) return 0;
        j->busy=0;
    }
    return 1;
}

// 1 = submitted to FIFO, 2 = retry later, 0 = abandon this surface.
API int ar_present(Engine *e,unsigned index) {
    if (!e->view.swap || index>=e->count || e->jobs[index].busy) return 0;
    Presenter *p=&e->view;
    Job *j=&e->jobs[index];
    unsigned image;
    VkResult r=vkAcquireNextImageKHR(e->dev,p->swap,0,p->acquired[index],VK_NULL_HANDLE,&image);
    if (r==VK_NOT_READY || r==VK_TIMEOUT) return 2;
    if (r!=VK_SUCCESS && r!=VK_SUBOPTIMAL_KHR) return 0;
    if (!record_copy(p->copy[index],j->out.buf,p->image[image])) return 0;
    VkCommandBuffer cmds[]={j->cmd,p->copy[index]};
    VkPipelineStageFlags stage=VK_PIPELINE_STAGE_TRANSFER_BIT;
    VkSubmitInfo si={.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO,
        .waitSemaphoreCount=1,.pWaitSemaphores=&p->acquired[index],.pWaitDstStageMask=&stage,
        .commandBufferCount=2,.pCommandBuffers=cmds,.signalSemaphoreCount=1,.pSignalSemaphores=&p->done[image]};
    VK(vkResetFences(e->dev,1,&j->fence));
    VK(vkQueueSubmit(e->queue,1,&si,j->fence));
    j->busy=1;
    VkPresentInfoKHR pi={.sType=VK_STRUCTURE_TYPE_PRESENT_INFO_KHR,.waitSemaphoreCount=1,
        .pWaitSemaphores=&p->done[image],.swapchainCount=1,.pSwapchains=&p->swap,.pImageIndices=&image};
    r=vkQueuePresentKHR(e->queue,&pi);
    return r==VK_SUCCESS || r==VK_SUBOPTIMAL_KHR;
}
