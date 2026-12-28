// One Wayland connection per output. Only acquire/write/end run on the decoder thread.
#define _GNU_SOURCE
#include <arm_neon.h>
#include <drm_fourcc.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/dma-buf.h>
#include <linux/dma-heap.h>
#include <linux/input-event-codes.h>
#include <poll.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#include <wayland-client.h>
#include "xdg-shell.h"
#include "linux-dmabuf-v1.h"
#include "presentation-time.h"

enum { W=1920, H=1080, N=10, MAX_OUTPUT=8, RING=256 };
typedef struct Display Display;
typedef struct {
    int fd;
    struct wl_buffer *buffer;
    void *data;
    atomic_int busy;
} Slot;
typedef struct {
    struct wl_output *obj;
    uint32_t id;
    char name[96];
} Monitor;
typedef struct {
    uint64_t tag,ns,flags;
} Receipt;
typedef struct Feedback {
    Display *d;
    struct wp_presentation_feedback *obj;
    uint64_t tag;
    struct wl_list link;
} Feedback;
struct Display {
    struct wl_display *conn;
    struct wl_registry *registry;
    struct wl_compositor *compositor;
    struct wl_surface *surface;
    struct xdg_wm_base *wm;
    struct xdg_surface *xdg;
    struct xdg_toplevel *top;
    struct zwp_linux_dmabuf_v1 *dma;
    struct wp_presentation *timing;
    struct wl_seat *seat;
    struct wl_keyboard *keyboard;
    Monitor monitors[MAX_OUTPUT], *target;
    int count,configured,stop,entered,format,bytes,linear,clock_ok;
    Slot slots[N];
    Receipt reports[RING];
    unsigned rd,wr;
    struct wl_list pending;
};
static void geometry(void *p,struct wl_output *o,int32_t x,int32_t y,int32_t w,int32_t h,
                     int32_t sub,const char *make,const char *model,int32_t transform){}
static void mode(void *p,struct wl_output *o,uint32_t flags,int32_t w,int32_t h,int32_t rate){}
static void done(void *p,struct wl_output *o){}
static void scale(void *p,struct wl_output *o,int32_t scale){}
static void name(void *p,struct wl_output *o,const char *s){
    Monitor *m=p; snprintf(m->name,sizeof m->name,"%s",s);
}
static void description(void *p,struct wl_output *o,const char *s){}
static const struct wl_output_listener monitor_events={geometry,mode,done,scale,name,description};
static void ping(void *p,struct xdg_wm_base *wm,uint32_t serial){xdg_wm_base_pong(wm,serial);}
static const struct xdg_wm_base_listener pings={ping};
static void clock_id(void *p,struct wp_presentation *t,uint32_t clock){
    ((Display*)p)->clock_ok=clock==CLOCK_MONOTONIC;
}
static const struct wp_presentation_listener clocks={clock_id};
static void format(void *p,struct zwp_linux_dmabuf_v1 *o,uint32_t fmt){}
static void modifier(void *p,struct zwp_linux_dmabuf_v1 *o,uint32_t fmt,uint32_t hi,uint32_t lo){
    Display *d=p;
    if(fmt==(uint32_t)d->format && !hi && !lo) d->linear=1;
}
static const struct zwp_linux_dmabuf_v1_listener formats={format,modifier};
static void keymap(void *p,struct wl_keyboard *k,uint32_t f,int fd,uint32_t size){close(fd);}
static void focus(void *p,struct wl_keyboard *k,uint32_t s,struct wl_surface *o,struct wl_array *keys){}
static void blur(void *p,struct wl_keyboard *k,uint32_t s,struct wl_surface *o){}
static void key(void *p,struct wl_keyboard *k,uint32_t s,uint32_t t,uint32_t code,uint32_t state){
    Display *d=p;
    if(state==WL_KEYBOARD_KEY_STATE_PRESSED){
        if(code==KEY_ESC)d->stop=1;
        if(code==KEY_F)d->stop=2;
    }
}
static void mods(void *p,struct wl_keyboard *k,uint32_t s,uint32_t a,uint32_t b,uint32_t c,uint32_t g){}
static const struct wl_keyboard_listener keys={.keymap=keymap,.enter=focus,.leave=blur,.key=key,.modifiers=mods};
static void capabilities(void *p,struct wl_seat *s,uint32_t caps){
    Display *d=p;
    if(!d->keyboard && (caps&WL_SEAT_CAPABILITY_KEYBOARD)){
        d->keyboard=wl_seat_get_keyboard(s);
        wl_keyboard_add_listener(d->keyboard,&keys,d);
    }
}
static const struct wl_seat_listener seats={.capabilities=capabilities};
static void global(void *p,struct wl_registry *r,uint32_t id,const char *ifc,uint32_t v){
    Display *d=p;
#define BIND(type,ver) wl_registry_bind(r,id,&type##_interface,ver)
    if(!strcmp(ifc,"wl_compositor") && v>=4) d->compositor=BIND(wl_compositor,4);
    else if(!strcmp(ifc,"wl_seat") && !d->seat){
        d->seat=BIND(wl_seat,1);wl_seat_add_listener(d->seat,&seats,d);
    }else if(!strcmp(ifc,"xdg_wm_base")){
        d->wm=BIND(xdg_wm_base,1);xdg_wm_base_add_listener(d->wm,&pings,d);
    }else if(!strcmp(ifc,"zwp_linux_dmabuf_v1") && v>=3){
        d->dma=BIND(zwp_linux_dmabuf_v1,3);
        zwp_linux_dmabuf_v1_add_listener(d->dma,&formats,d);
    }else if(!strcmp(ifc,"wp_presentation")){
        d->timing=BIND(wp_presentation,1);wp_presentation_add_listener(d->timing,&clocks,d);
    }else if(!strcmp(ifc,"wl_output") && v>=4 && d->count<MAX_OUTPUT){
        Monitor *m=&d->monitors[d->count++];
        m->obj=BIND(wl_output,4);m->id=id;
        wl_output_add_listener(m->obj,&monitor_events,m);
    }
#undef BIND
}
static void removed(void *p,struct wl_registry *r,uint32_t id){
    Display *d=p;if(d->target && d->target->id==id)d->stop=1;
}
static const struct wl_registry_listener globals={global,removed};
static void configure(void *p,struct xdg_surface *o,uint32_t serial){
    xdg_surface_ack_configure(o,serial);((Display*)p)->configured=1;
}
static const struct xdg_surface_listener config={configure};
static void size(void *p,struct xdg_toplevel *o,int32_t w,int32_t h,struct wl_array *states){
    if((w && w!=W)||(h && h!=H))((Display*)p)->stop=3;
}
static void finish(void *p,struct xdg_toplevel *o){((Display*)p)->stop=1;}
static const struct xdg_toplevel_listener top_events={.configure=size,.close=finish};
static void enter(void *p,struct wl_surface *s,struct wl_output *o){
    Display *d=p;if(o==d->target->obj)d->entered=1;
}
static void leave(void *p,struct wl_surface *s,struct wl_output *o){
    Display *d=p;if(o==d->target->obj)d->entered=0;
}
static const struct wl_surface_listener surface_events={.enter=enter,.leave=leave};
static void released(void *p,struct wl_buffer *o){atomic_store(&((Slot*)p)->busy,0);}
static const struct wl_buffer_listener releases={released};
static void created(void *p,struct zwp_linux_buffer_params_v1 *o,struct wl_buffer *b){
    Slot *s=p;s->buffer=b;wl_buffer_add_listener(b,&releases,s);
}
static void failed(void *p,struct zwp_linux_buffer_params_v1 *o){}
static const struct zwp_linux_buffer_params_v1_listener imported={created,failed};

static void free_event(Feedback *f){
    wl_list_remove(&f->link);wp_presentation_feedback_destroy(f->obj);free(f);
}
static void record(Feedback *f,uint64_t t,uint32_t flags){
    Display *d=f->d;
    if(d->wr-d->rd>=RING)d->rd++;
    d->reports[d->wr++%RING]=(Receipt){f->tag,t,flags};
    free_event(f);
}
static void sync_output(void *p,struct wp_presentation_feedback *o,struct wl_output *out){
    Feedback *f=p;if(out!=f->d->target->obj)f->d->stop=3;
}
static void presented(void *p,struct wp_presentation_feedback *o,uint32_t hi,uint32_t lo,
    uint32_t ns,uint32_t period,uint32_t sh,uint32_t sl,uint32_t flags){
    record(p,(((uint64_t)hi<<32)|lo)*1000000000ULL+ns,flags);
}
static void discarded(void *p,struct wp_presentation_feedback *o){record(p,0,0);}
static const struct wp_presentation_feedback_listener events={sync_output,presented,discarded};

void ar_close(Display *d){
    if(!d)return;
    Feedback *f,*next;
    wl_list_for_each_safe(f,next,&d->pending,link)free_event(f);
    if(d->top)xdg_toplevel_destroy(d->top);
    if(d->xdg)xdg_surface_destroy(d->xdg);
    if(d->surface)wl_surface_destroy(d->surface);
    for(int i=0;i<N;i++){
        Slot *s=&d->slots[i];
        if(s->buffer)wl_buffer_destroy(s->buffer);
        if(s->data && s->data!=MAP_FAILED) munmap(s->data,d->bytes);
        if(s->fd>=0)close(s->fd);
    }
    for(int i=0;i<d->count;i++)wl_output_release(d->monitors[i].obj);
    if(d->keyboard)wl_keyboard_destroy(d->keyboard);
    if(d->seat)wl_seat_destroy(d->seat);
    if(d->wm)xdg_wm_base_destroy(d->wm);
    if(d->dma)zwp_linux_dmabuf_v1_destroy(d->dma);
    if(d->timing)wp_presentation_destroy(d->timing);
    if(d->compositor)wl_compositor_destroy(d->compositor);
    if(d->registry)wl_registry_destroy(d->registry);
    if(d->conn){wl_display_flush(d->conn);wl_display_disconnect(d->conn);}
    free(d);
}

static Display *open_window(const char *output,int nv16,int surface_only){
    Display *d=calloc(1,sizeof *d);
    if(!d)return NULL;
    int heap=-1;
    wl_list_init(&d->pending);
    for(int i=0;i<N;i++)d->slots[i].fd=-1;
    d->format=nv16==2?DRM_FORMAT_YUV422:(nv16?DRM_FORMAT_NV16:DRM_FORMAT_XRGB8888);
    d->bytes=nv16==2?W*1088*2:W*H*(nv16?2:4);
    if(!(d->conn=wl_display_connect(NULL)))goto bad;
    d->registry=wl_display_get_registry(d->conn);
    wl_registry_add_listener(d->registry,&globals,d);
    if(wl_display_roundtrip(d->conn)<0 || wl_display_roundtrip(d->conn)<0)goto bad;
    for(int i=0;i<d->count;i++)if(!strcmp(d->monitors[i].name,output))d->target=&d->monitors[i];
    if(!d->target||!d->compositor||!d->wm||(!surface_only && (!d->linear||!d->clock_ok)))goto bad;
    d->surface=wl_compositor_create_surface(d->compositor);
    wl_surface_add_listener(d->surface,&surface_events,d);
    d->xdg=xdg_wm_base_get_xdg_surface(d->wm,d->surface);
    xdg_surface_add_listener(d->xdg,&config,d);
    d->top=xdg_surface_get_toplevel(d->xdg);
    xdg_toplevel_add_listener(d->top,&top_events,d);
    xdg_toplevel_set_title(d->top,"Arborescence");
    xdg_toplevel_set_app_id(d->top,"arborescence");
    xdg_toplevel_set_fullscreen(d->top,d->target->obj);
    struct wl_region *opaque=wl_compositor_create_region(d->compositor);
    wl_region_add(opaque,0,0,W,H);wl_surface_set_opaque_region(d->surface,opaque);
    wl_region_destroy(opaque);
    wl_surface_commit(d->surface);
    if(wl_display_roundtrip(d->conn)<0 || !d->configured || d->stop)goto bad;
    if(surface_only)return d;
    heap=open("/dev/dma_heap/linux,cma",O_RDONLY|O_CLOEXEC);
    if(heap<0)goto bad;
    for(int i=0;i<N;i++){
        Slot *s=&d->slots[i];
        struct dma_heap_allocation_data a={.len=d->bytes,.fd_flags=O_RDWR|O_CLOEXEC};
        if(ioctl(heap,DMA_HEAP_IOCTL_ALLOC,&a)<0)goto bad;
        s->fd=a.fd;
        s->data=mmap(NULL,d->bytes,PROT_READ|PROT_WRITE,MAP_SHARED,s->fd,0);
        if(s->data==MAP_FAILED)goto bad;
        struct zwp_linux_buffer_params_v1 *params=zwp_linux_dmabuf_v1_create_params(d->dma);
        zwp_linux_buffer_params_v1_add_listener(params,&imported,s);
        zwp_linux_buffer_params_v1_add(params,s->fd,0,0,nv16?W:4*W,0,0);
        if(nv16==2){
            zwp_linux_buffer_params_v1_add(params,s->fd,1,W*1088,W/2,0,0);
            zwp_linux_buffer_params_v1_add(params,s->fd,2,W*1088*3/2,W/2,0,0);
        }else if(nv16)zwp_linux_buffer_params_v1_add(params,s->fd,1,W*H,W,0,0);
        zwp_linux_buffer_params_v1_create(params,W,H,d->format,0);
        int rc=wl_display_roundtrip(d->conn);
        zwp_linux_buffer_params_v1_destroy(params);
        if(rc<0||!s->buffer)goto bad;
    }
    close(heap);
    return d;
bad:
    if(heap>=0)close(heap);
    ar_close(d);
    return NULL;
}
Display *ar_open(const char *output,int nv16){return open_window(output,nv16,0);}
Display *ar_vk_window(const char *output){return open_window(output,0,1);}
void *ar_vk_display(Display *d){return d->conn;}
void *ar_vk_surface(Display *d){return d->surface;}

static int sync_cpu(Slot *s,uint64_t flags){
    struct dma_buf_sync sync={.flags=flags|DMA_BUF_SYNC_WRITE};
    int r;
    do r=ioctl(s->fd,DMA_BUF_IOCTL_SYNC,&sync);while(r<0 && (errno==EINTR||errno==EAGAIN));
    return r;
}
void *ar_begin(Display *d,int *index){
    for(int i=0;i<N;i++){
        Slot *s=&d->slots[i];
        if(atomic_exchange(&s->busy,1))continue;
        if(sync_cpu(s,DMA_BUF_SYNC_START)<0){atomic_store(&s->busy,0);break;}
        *index=i;
        return s->data;
    }
    return NULL;
}
void ar_discard(Display *d,int i){atomic_store(&d->slots[i].busy,0);}
int ar_end(Display *d,int i){return sync_cpu(&d->slots[i],DMA_BUF_SYNC_END);}
void ar_copy(void *dst,const unsigned char *src,int stride,int nv16){
    unsigned char *y=dst,*uv=y+W*H;
    for(int row=0;row<H;row++,src+=stride){
        if(!nv16){memcpy(y+row*4*W,src,W*4);continue;}
        for(int x=0;x<W;x+=16){
            uint8x16x2_t pair=vld2q_u8(src+x*2);
            vst1q_u8(y+row*W+x,pair.val[1]);
            vst1q_u8(uv+row*W+x,pair.val[0]);
        }
    }
}
int ar_submit(Display *d,int i,uint64_t tag){
    Feedback *f=calloc(1,sizeof *f);
    if(!f)return -1;
    f->d=d;f->tag=tag;
    f->obj=wp_presentation_feedback(d->timing,d->surface);
    wl_list_insert(&d->pending,&f->link);
    wp_presentation_feedback_add_listener(f->obj,&events,f);
    wl_surface_attach(d->surface,d->slots[i].buffer,0,0);
    wl_surface_damage_buffer(d->surface,0,0,W,H);
    wl_surface_commit(d->surface);
    return wl_display_flush(d->conn)<0 && errno!=EAGAIN?-1:0;
}
int ar_pump(Display *d){
    if(wl_display_dispatch_pending(d->conn)<0)return -1;
    struct pollfd fd={.fd=wl_display_get_fd(d->conn),.events=POLLIN};
    if(poll(&fd,1,0)>0 && wl_display_dispatch(d->conn)<0)return -1;
    if(wl_display_flush(d->conn)<0 && errno!=EAGAIN)return -1;
    return d->stop;
}
int ar_receipt(Display *d,Receipt *r){
    if(d->rd==d->wr)return 0;
    *r=d->reports[d->rd++%RING];return 1;
}
int ar_entered(Display *d){return d->entered;}
