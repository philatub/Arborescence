// MIT. One fixed-size FIFO swapchain per lane. The graphics queue and WSI
// belong to the GUI thread. Each swapchain image owns its present semaphore.
#ifdef _WIN32
#include <windows.h>
#include <vulkan/vulkan_win32.h>
#define PLATFORM_SURFACE VK_KHR_WIN32_SURFACE_EXTENSION_NAME
#else
#include <vulkan/vulkan_wayland.h>
#define PLATFORM_SURFACE VK_KHR_WAYLAND_SURFACE_EXTENSION_NAME
#endif

#define IMAGE_LIMIT 12
typedef struct {
    void *display, *window;
    VkSurfaceKHR surface;
    VkSwapchainKHR swap;
    VkImage image[IMAGE_LIMIT];
    VkSemaphore done[IMAGE_LIMIT], acquired[SLOTS];
    VkCommandBuffer copy[SLOTS];
} Presenter;

static int attach(Presenter *p,VkInstance instance) {
#ifdef _WIN32
    VkWin32SurfaceCreateInfoKHR ci={.sType=VK_STRUCTURE_TYPE_WIN32_SURFACE_CREATE_INFO_KHR,
        .hinstance=GetModuleHandleW(NULL),.hwnd=(HWND)p->window};
    VK(vkCreateWin32SurfaceKHR(instance,&ci,NULL,&p->surface));
#else
    VkWaylandSurfaceCreateInfoKHR ci={.sType=VK_STRUCTURE_TYPE_WAYLAND_SURFACE_CREATE_INFO_KHR,
        .display=p->display,.surface=p->window};
    VK(vkCreateWaylandSurfaceKHR(instance,&ci,NULL,&p->surface));
#endif
    return 1;
}

static int swapchain(Presenter *p,VkPhysicalDevice gpu,VkDevice dev,VkCommandPool pool) {
    VkSurfaceCapabilitiesKHR caps;
    VK(vkGetPhysicalDeviceSurfaceCapabilitiesKHR(gpu,p->surface,&caps));
    if (!(caps.supportedUsageFlags & VK_IMAGE_USAGE_TRANSFER_DST_BIT) ||
        (caps.currentExtent.width!=UINT32_MAX &&
         (caps.currentExtent.width!=1920 || caps.currentExtent.height!=1080))) return 0;
    uint32_t count=0;
    VK(vkGetPhysicalDeviceSurfaceFormatsKHR(gpu,p->surface,&count,NULL));
    if (!count || count>128) return 0;
    VkSurfaceFormatKHR formats[128];
    VK(vkGetPhysicalDeviceSurfaceFormatsKHR(gpu,p->surface,&count,formats));
    VkFormat format=VK_FORMAT_UNDEFINED;
    for (unsigned i=0;i<count;i++) {
        VkFormat f=formats[i].format;
        if ((f==VK_FORMAT_B8G8R8A8_UNORM || f==VK_FORMAT_B8G8R8A8_SRGB) &&
            formats[i].colorSpace==VK_COLOR_SPACE_SRGB_NONLINEAR_KHR) format=f;
    }
    if (format==VK_FORMAT_UNDEFINED) return 0;
    unsigned n=caps.minImageCount<3?3:caps.minImageCount;
    if (caps.maxImageCount && n>caps.maxImageCount) n=caps.maxImageCount;
    VkSwapchainCreateInfoKHR ci={.sType=VK_STRUCTURE_TYPE_SWAPCHAIN_CREATE_INFO_KHR,
        .surface=p->surface,.minImageCount=n,.imageFormat=format,.imageExtent={1920,1080},
        .imageColorSpace=VK_COLOR_SPACE_SRGB_NONLINEAR_KHR,.imageArrayLayers=1,
        .imageUsage=VK_IMAGE_USAGE_TRANSFER_DST_BIT,.preTransform=caps.currentTransform,
        .compositeAlpha=caps.supportedCompositeAlpha & (0u-caps.supportedCompositeAlpha),
        .presentMode=VK_PRESENT_MODE_FIFO_KHR,.clipped=VK_TRUE};
    VK(vkCreateSwapchainKHR(dev,&ci,NULL,&p->swap));
    count=IMAGE_LIMIT;
    VK(vkGetSwapchainImagesKHR(dev,p->swap,&count,p->image));
    VkSemaphoreCreateInfo si={.sType=VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO};
    for (unsigned i=0;i<count;i++) VK(vkCreateSemaphore(dev,&si,NULL,&p->done[i]));
    for (unsigned i=0;i<SLOTS;i++) VK(vkCreateSemaphore(dev,&si,NULL,&p->acquired[i]));
    VkCommandBufferAllocateInfo ai={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
        .commandPool=pool,.commandBufferCount=SLOTS};
    VK(vkAllocateCommandBuffers(dev,&ai,p->copy));
    return 1;
}

static void detach(Presenter *p,VkDevice d) {
    for (unsigned i=0;i<IMAGE_LIMIT;i++) vkDestroySemaphore(d,p->done[i],NULL);
    for (unsigned i=0;i<SLOTS;i++) vkDestroySemaphore(d,p->acquired[i],NULL);
    vkDestroySwapchainKHR(d,p->swap,NULL);
}

static int record_copy(VkCommandBuffer cmd,VkBuffer src,VkImage dst) {
    VkCommandBufferBeginInfo begin={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO,
        .flags=VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT};
    VK(vkResetCommandBuffer(cmd,0));
    VK(vkBeginCommandBuffer(cmd,&begin));
    VkMemoryBarrier ready={.sType=VK_STRUCTURE_TYPE_MEMORY_BARRIER,
        .srcAccessMask=VK_ACCESS_SHADER_WRITE_BIT,.dstAccessMask=VK_ACCESS_TRANSFER_READ_BIT};
    VkImageMemoryBarrier img={.sType=VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER,
        .dstAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT,.oldLayout=VK_IMAGE_LAYOUT_UNDEFINED,
        .newLayout=VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,.srcQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,
        .dstQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,.image=dst,
        .subresourceRange={VK_IMAGE_ASPECT_COLOR_BIT,0,1,0,1}};
    vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT,
        0,1,&ready,0,NULL,1,&img);
    VkBufferImageCopy copy={.imageSubresource={VK_IMAGE_ASPECT_COLOR_BIT,0,0,1},
        .imageExtent={1920,1080,1}};
    vkCmdCopyBufferToImage(cmd,src,dst,VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,1,&copy);
    img.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT;
    img.dstAccessMask=0;
    img.oldLayout=VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
    img.newLayout=VK_IMAGE_LAYOUT_PRESENT_SRC_KHR;
    vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,
        0,0,NULL,0,NULL,1,&img);
    VK(vkEndCommandBuffer(cmd));
    return 1;
}
