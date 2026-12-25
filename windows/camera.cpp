// Small, short-lived DirectShow control process. No graph, no video frames.
#define WIN32_LEAN_AND_MEAN
#define STRSAFE_NO_DEPRECATE
#include <windows.h>
#include <dshow.h>
#include <cstdio>
#include <cwchar>
#include <cstdlib>

static IBaseFilter* selectCamera(const wchar_t* name, int index) {
    ICreateDevEnum* devs=nullptr;
    IEnumMoniker* list=nullptr;
    if (FAILED(CoCreateInstance(CLSID_SystemDeviceEnum,nullptr,CLSCTX_INPROC_SERVER,
                                IID_ICreateDevEnum,(void**)&devs))) return nullptr;
    HRESULT hr=devs->CreateClassEnumerator(CLSID_VideoInputDeviceCategory,&list,0);
    devs->Release();
    if (hr!=S_OK) return nullptr;
    IMoniker* item=nullptr;
    IBaseFilter* filter=nullptr;
    while (list->Next(1,&item,nullptr)==S_OK) {
        IPropertyBag* props=nullptr;
        bool found=false;
        if (SUCCEEDED(item->BindToStorage(nullptr,nullptr,IID_IPropertyBag,(void**)&props))) {
            VARIANT v;
            VariantInit(&v);
            found=SUCCEEDED(props->Read(L"FriendlyName",&v,nullptr)) && v.vt==VT_BSTR &&
                  !wcscmp(v.bstrVal,name) && index--==0;
            VariantClear(&v);
            props->Release();
        }
        if (found) item->BindToObject(nullptr,nullptr,IID_IBaseFilter,(void**)&filter);
        item->Release();
        if (found) break;
    }
    list->Release();
    return filter;
}

template<class T> static bool process(T* ctrl,int group,int count,int argc,wchar_t** argv) {
    if (argc==3) {
        for (int id=0;ctrl && id<count;++id) {
            long lo,hi,step,def,caps,val,flags;
            if (SUCCEEDED(ctrl->GetRange(id,&lo,&hi,&step,&def,&caps)) &&
                SUCCEEDED(ctrl->Get(id,&val,&flags)) && hi>lo && (caps&2))
                printf("%d %d %ld %ld %ld %ld %ld %ld\n",group,id,lo,hi,step,val,caps,flags);
        }
    }
    for (int i=3;i<argc;i+=4) {
        if (_wtoi(argv[i])!=group) continue;
        long id=_wtoi(argv[i+1]), val=_wtol(argv[i+2]), flags=_wtol(argv[i+3]);
        long lo,hi,step,def,caps;
        if (!ctrl || id<0 || id>=count || (flags!=1 && flags!=2) ||
            FAILED(ctrl->GetRange(id,&lo,&hi,&step,&def,&caps)) ||
            !(caps&flags) || val<lo || val>hi ||
            FAILED(ctrl->Set(id,val,flags))) return false;
    }
    return true;
}
int wmain(int argc,wchar_t** argv) {
    if (argc<3 || (argc-3)%4 || FAILED(CoInitializeEx(nullptr,COINIT_MULTITHREADED))) return 1;
    IBaseFilter* camera=selectCamera(argv[2],_wtoi(argv[1]));
    if (!camera) {CoUninitialize();return 2;}
    IAMCameraControl* lens=nullptr;
    IAMVideoProcAmp* video=nullptr;
    camera->QueryInterface(IID_IAMCameraControl,(void**)&lens);
    camera->QueryInterface(IID_IAMVideoProcAmp,(void**)&video);
    bool ok=process(lens,0,7,argc,argv) && process(video,1,10,argc,argv);
    if (video) video->Release();
    if (lens) lens->Release();
    camera->Release();
    CoUninitialize();
    return ok ? 0 : 3;
}
