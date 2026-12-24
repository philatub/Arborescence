// Fixed-mode KMS output for a dedicated Pi console. No mode setting.
// Submit every attached primary plane in one blocking atomic commit.
#include <drm_fourcc.h>
#include <xf86drm.h>
#include <xf86drmMode.h>
#include <sys/mman.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdio.h>
#include <string.h>

enum { W=1920, H=1080, FB=0, X, Y, SX, SY, SW, SH, CW, CH, TYPE, COUNT };
static const char *names[] = {"FB_ID","CRTC_X","CRTC_Y","SRC_X","SRC_Y","SRC_W","SRC_H",
                              "CRTC_W","CRTC_H","type"};
static const uint64_t full[] = {0,0,0,0,0,W<<16,H<<16,W,H};
struct buffer {
    uint32_t fb, handle, pitch;
    uint64_t size;
    unsigned char *map;
};
struct output {
    uint32_t plane, crtc, connector, prop[COUNT];
    uint64_t saved[COUNT], seq, missed;
    struct buffer buf[2];
};
static struct output out[2];
static int fd=-1, n, back, changed;

static int alloc_buffer(struct buffer *b) {
    uint64_t offset;
    if (drmModeCreateDumbBuffer(fd,W,H,32,0,&b->handle,&b->pitch,&b->size) ||
        b->pitch<W*4 || b->size<(uint64_t)b->pitch*H) return -1;
    uint32_t handles[4]={b->handle}, strides[4]={b->pitch}, offsets[4]={0};
    if (drmModeAddFB2(fd,W,H,DRM_FORMAT_XRGB8888,handles,strides,offsets,&b->fb,0) ||
        drmModeMapDumbBuffer(fd,b->handle,&offset)) return -1;
    b->map=mmap(NULL,b->size,PROT_WRITE|PROT_READ,MAP_SHARED,fd,offset);
    return b->map==MAP_FAILED ? -1 : 0;
}

static int find_plane(struct output *o, drmModePlaneRes *planes) {
    for (uint32_t j=0;j<planes->count_planes;++j) {
        drmModePlane *p=drmModeGetPlane(fd,planes->planes[j]);
        if (!p) continue;
        int active=p->crtc_id==o->crtc && p->fb_id;
        uint32_t id=p->plane_id;
        drmModeFreePlane(p);
        if (!active) continue;
        drmModeObjectProperties *list=drmModeObjectGetProperties(fd,id,DRM_MODE_OBJECT_PLANE);
        if (!list) continue;
        memset(o->prop,0,sizeof(o->prop));
        for (uint32_t i=0;i<list->count_props;++i) {
            drmModePropertyRes *pr=drmModeGetProperty(fd,list->props[i]);
            if (!pr) continue;
            for (int k=0;k<COUNT;++k) if (!strcmp(pr->name,names[k])) {
                o->prop[k]=pr->prop_id;
                o->saved[k]=list->prop_values[i];
            }
            drmModeFreeProperty(pr);
        }
        drmModeFreeObjectProperties(list);
        if (o->prop[TYPE] && o->saved[TYPE]==DRM_PLANE_TYPE_PRIMARY) {
            for (int k=0;k<TYPE;++k) if (!o->prop[k]) return -1;
            o->plane=id;
            return 0;
        }
    }
    return -1;
}

static int commit(int restore, uint32_t flags) {
    drmModeAtomicReq *req=drmModeAtomicAlloc();
    if (!req) return -1;
    int result=-1;
    for (int i=0;i<n;++i) for (int k=0;k<TYPE;++k) {
        uint64_t v=restore ? out[i].saved[k] : (k==FB ? out[i].buf[back].fb : full[k]);
        if (drmModeAtomicAddProperty(req,out[i].plane,out[i].prop[k],v)<0) goto done;
    }
    result=drmModeAtomicCommit(fd,req,flags,NULL);
done:
    drmModeAtomicFree(req);
    return result;
}

void ar_restore(void) {
    if (fd<0) return;
    if (changed && commit(1,0)) perror("KMS restore");
    for (int i=0;i<n;++i) {
        if (changed) fprintf(stderr,"HDMI-A-%u · intervalles sans bascule observés %llu\n",
            out[i].connector,(unsigned long long)out[i].missed);
        for (int j=0;j<2;++j) {
            struct buffer *b=&out[i].buf[j];
            if (b->map && b->map!=MAP_FAILED) munmap(b->map,b->size);
            if (b->fb) drmModeRmFB(fd,b->fb);
            if (b->handle) drmModeDestroyDumbBuffer(fd,b->handle);
        }
    }
    close(fd);
    fd=-1; n=changed=back=0;
    memset(out,0,sizeof(out));
}

int ar_screen(const char *path,int wanted) {
    if (fd>=0 || wanted<1 || wanted>2) return -1;
    fd=open(path,O_RDWR|O_CLOEXEC);
    if (fd<0) return -1;
    drmModeRes *resources=NULL;
    drmModePlaneRes *planes=NULL;
    if (!drmIsMaster(fd) || drmSetClientCap(fd,DRM_CLIENT_CAP_ATOMIC,1)) goto fail;
    resources=drmModeGetResources(fd);
    planes=drmModeGetPlaneResources(fd);
    if (!resources || !planes) goto fail;
    for (int j=0;j<resources->count_connectors;++j) {
        drmModeConnector *c=drmModeGetConnector(fd,resources->connectors[j]);
        if (!c) continue;
        if (c->connector_type==DRM_MODE_CONNECTOR_HDMIA && c->connection==DRM_MODE_CONNECTED) {
            drmModeEncoder *e=drmModeGetEncoder(fd,c->encoder_id);
            if (e && e->crtc_id && n<2) {
                out[n].crtc=e->crtc_id;
                out[n++].connector=c->connector_type_id;
            }
            if (e) drmModeFreeEncoder(e);
        }
        drmModeFreeConnector(c);
    }
    if (n!=wanted || (n==2 && out[0].crtc==out[1].crtc)) goto fail;
    if (n==2 && out[0].connector>out[1].connector) {
        struct output tmp=out[0]; out[0]=out[1]; out[1]=tmp;
    }
    for (int i=0;i<n;++i) {
        drmModeCrtc *c=drmModeGetCrtc(fd,out[i].crtc);
        if (!c) goto fail;
        drmModeModeInfo m=c->mode;
        int valid=c->mode_valid && m.hdisplay==W && m.vdisplay==H && !(m.flags &
            (DRM_MODE_FLAG_INTERLACE|DRM_MODE_FLAG_DBLSCAN)) && m.vscan<=1 &&
            (uint64_t)m.clock*1000==(uint64_t)m.htotal*m.vtotal*60;
        drmModeFreeCrtc(c);
        if (!valid || find_plane(&out[i],planes) ||
            alloc_buffer(&out[i].buf[0]) || alloc_buffer(&out[i].buf[1])) goto fail;
        fprintf(stderr,"Sortie %d → HDMI-A-%u, CRTC %u, 1080p60\n",i+1,out[i].connector,out[i].crtc);
    }
    if (commit(0,DRM_MODE_ATOMIC_TEST_ONLY)) goto fail;
    drmModeFreeResources(resources);
    drmModeFreePlaneResources(planes);
    return 0;
fail:
    if (resources) drmModeFreeResources(resources);
    if (planes) drmModeFreePlaneResources(planes);
    ar_restore();
    return -1;
}

int ar_show(const unsigned char *left,const unsigned char *right) {
    if (fd<0 || !left || (n==2 && !right)) return -1;
    for (int i=0;i<n;++i) {
        const unsigned char *src=i ? right : left;
        struct buffer *b=&out[i].buf[back];
        for (int y=0;y<H;++y) memcpy(b->map+y*b->pitch,src+y*W*4,W*4);
    }
    // No ASYNC or NONBLOCK. Never overwrite the visible buffer.
    if (commit(0,0)) return -1;
    changed=1;
    back^=1;
    for (int i=0;i<n;++i) {
        uint64_t seq,ns;
        if (drmCrtcGetSequence(fd,out[i].crtc,&seq,&ns)) return -1;
        if (out[i].seq && seq>out[i].seq+1) out[i].missed+=seq-out[i].seq-1;
        out[i].seq=seq;
    }
    return 0;
}

uint64_t ar_missed(int i) {
    return i>=0 && i<n ? out[i].missed : 0;
}
