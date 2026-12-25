// Windows SDR display. One device and one flip chain per Qt output.
// Only the GUI thread touches Direct3D. Input is packed 1080p UYVY, BT.709.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <d3d11.h>
#include <dxgi1_2.h>
#include <d3dcompiler.h>
#include <new>
#include <cstring>
#include <algorithm>
#define API extern "C" __declspec(dllexport)
template<class T> void release(T *&obj) { if (obj) obj->Release(); obj=nullptr; }
struct Surface {
    HWND hwnd{};
    ID3D11Device *dev{};
    ID3D11DeviceContext *dc{};
    IDXGISwapChain *swap{};
    ID3D11RenderTargetView *target{};
    ID3D11Texture2D *tex{};
    ID3D11ShaderResourceView *view{};
    ID3D11VertexShader *vs{};
    ID3D11PixelShader *ps{};
    int w{},h{};
    ~Surface(){
        if(dc)dc->ClearState();
        release(ps);release(vs);release(view);release(tex);release(target);
        release(swap);release(dc);release(dev);
    }
    bool resize(int width,int height) {
        dc->OMSetRenderTargets(0,nullptr,nullptr);
        release(target);
        if(FAILED(swap->ResizeBuffers(0,width,height,DXGI_FORMAT_UNKNOWN,0)))return false;
        ID3D11Texture2D *buf=nullptr;
        if(FAILED(swap->GetBuffer(0,__uuidof(ID3D11Texture2D),(void**)&buf)))return false;
        HRESULT hr=dev->CreateRenderTargetView(buf,nullptr,&target);
        buf->Release();
        if(FAILED(hr))return false;
        w=width; h=height;
        float scale=std::min(w/1920.f,h/1080.f);
        D3D11_VIEWPORT vp={(w-1920*scale)*.5f,(h-1080*scale)*.5f,1920*scale,1080*scale,0,1};
        dc->RSSetViewports(1,&vp);
        return true;
    }
};
static const char shader[]=R"(
struct Out {float4 pos:SV_POSITION;float2 uv:TEXCOORD0;};
Out vertex(uint id:SV_VertexID){
    Out v;
    v.uv=float2((id<<1)&2,id&2);
    v.pos=float4(v.uv*float2(2,-2)+float2(-1,1),0,1);
    return v;
}
Texture2D<float4> uyvy:register(t0);
float3 unpackPixel(int2 xy){
    xy=clamp(xy,int2(0,0),int2(1919,1079));
    float4 p=uyvy.Load(int3(xy.x>>1,xy.y,0));
    return float3((xy.x&1)!=0?p.a:p.g,p.r,p.b);
}
float4 pixel(Out v):SV_Target {
    float2 pos=v.uv*float2(1920,1080)-0.5;
    int2 q=int2(floor(pos));
    float2 f=frac(pos);
    float3 a=lerp(unpackPixel(q),unpackPixel(q+int2(1,0)),f.x);
    float3 b=lerp(unpackPixel(q+int2(0,1)),unpackPixel(q+int2(1,1)),f.x);
    float3 c=(lerp(a,b,f.y)*255-float3(16,128,128))/float3(219,224,224);
    return float4(c.x+1.5748*c.z,c.x-0.187324*c.y-0.468124*c.z,c.x+1.8556*c.y,1);
}
)";
static bool init(Surface *s){
    DXGI_SWAP_CHAIN_DESC desc={};
    desc.BufferCount=2; desc.BufferDesc.Format=DXGI_FORMAT_B8G8R8A8_UNORM;
    desc.BufferUsage=DXGI_USAGE_RENDER_TARGET_OUTPUT;
    desc.OutputWindow=s->hwnd;desc.Windowed=TRUE;desc.SampleDesc.Count=1;
    desc.SwapEffect=DXGI_SWAP_EFFECT_FLIP_DISCARD;
    if(FAILED(D3D11CreateDeviceAndSwapChain(nullptr,D3D_DRIVER_TYPE_HARDWARE,nullptr,0,nullptr,0,
        D3D11_SDK_VERSION,&desc,&s->swap,&s->dev,nullptr,&s->dc)))return false;
    IDXGIDevice1 *queue=nullptr;
    if(SUCCEEDED(s->dev->QueryInterface(__uuidof(IDXGIDevice1),(void**)&queue))){
        queue->SetMaximumFrameLatency(1);queue->Release();
    }
    auto compile=(decltype(&D3DCompile))GetProcAddress(GetModuleHandleW(L"d3dcompiler_47.dll"),"D3DCompile");
    if(!compile)return false;
    for(int stage=0;stage<2;stage++){
        ID3DBlob *code=nullptr;
        if(FAILED(compile(shader,sizeof(shader)-1,nullptr,nullptr,nullptr,stage?"pixel":"vertex",
            stage?"ps_4_0":"vs_4_0",D3DCOMPILE_OPTIMIZATION_LEVEL3,0,&code,nullptr)))return false;
        HRESULT hr=stage?s->dev->CreatePixelShader(code->GetBufferPointer(),code->GetBufferSize(),nullptr,&s->ps):
                         s->dev->CreateVertexShader(code->GetBufferPointer(),code->GetBufferSize(),nullptr,&s->vs);
        code->Release();
        if(FAILED(hr))return false;
    }
    D3D11_TEXTURE2D_DESC t={};
    t.Width=960;t.Height=1080;t.ArraySize=t.MipLevels=t.SampleDesc.Count=1;
    t.Format=DXGI_FORMAT_R8G8B8A8_UNORM;t.BindFlags=D3D11_BIND_SHADER_RESOURCE;
    t.Usage=D3D11_USAGE_DYNAMIC;t.CPUAccessFlags=D3D11_CPU_ACCESS_WRITE;
    return SUCCEEDED(s->dev->CreateTexture2D(&t,nullptr,&s->tex)) &&
           SUCCEEDED(s->dev->CreateShaderResourceView(s->tex,nullptr,&s->view));
}
API Surface *ar_open(HWND hwnd) {
    auto *s=new(std::nothrow) Surface;
    if(!s)return nullptr;
    s->hwnd=hwnd;
    HMODULE compiler=LoadLibraryExW(L"d3dcompiler_47.dll",nullptr,LOAD_LIBRARY_SEARCH_SYSTEM32);
    bool ok=compiler && init(s);
    if(compiler)FreeLibrary(compiler);
    if(!ok){delete s;return nullptr;}
    return s;
}
API void ar_close(Surface *s){delete s;}
API int ar_present(Surface *s,const unsigned char *src,int bytes){
    RECT r{};
    if(!s||!src||bytes<3840*1080||!GetClientRect(s->hwnd,&r))return -1;
    if(!r.right||!r.bottom||IsIconic(s->hwnd))return 0;
    if((s->w!=r.right||s->h!=r.bottom)&&!s->resize(r.right,r.bottom))return -1;
    D3D11_MAPPED_SUBRESOURCE map{};
    auto dc=s->dc;
    if(FAILED(dc->Map(s->tex,0,D3D11_MAP_WRITE_DISCARD,0,&map)))return -1;
    if(map.RowPitch==3840)std::memcpy(map.pData,src,3840*1080);
    else for(int y=0;y<1080;y++)std::memcpy((char*)map.pData+y*map.RowPitch,src+y*3840,3840);
    dc->Unmap(s->tex,0);
    const float black[]={0,0,0,1};
    dc->OMSetRenderTargets(1,&s->target,nullptr);
    if(s->w*9!=s->h*16)dc->ClearRenderTargetView(s->target,black);
    dc->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    dc->VSSetShader(s->vs,nullptr,0);dc->PSSetShader(s->ps,nullptr,0);
    dc->PSSetShaderResources(0,1,&s->view);dc->Draw(3,0);
    HRESULT hr=s->swap->Present(1,DXGI_PRESENT_DO_NOT_WAIT);
    if(hr==DXGI_ERROR_WAS_STILL_DRAWING||hr==DXGI_STATUS_OCCLUDED)return 0;
    return FAILED(hr)?-1:1;
}
