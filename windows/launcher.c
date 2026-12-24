#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <wchar.h>
#include <cpuid.h>
int WINAPI wWinMain(HINSTANCE h, HINSTANCE prev, PWSTR args, int show) {
    wchar_t path[32768], cmd[32768];
    unsigned a,b,c,d;
    if (!__get_cpuid(1,&a,&b,&c,&d) || !(c & (1u<<20))) {
        MessageBoxW(NULL,L"Processeur SSE4.2 requis.",L"Arborescence",MB_ICONERROR);
        return 2;
    }
    DWORD n=GetModuleFileNameW(NULL,path,32768);
    if (!n || n>=32700) return 1;
    wcscpy(wcsrchr(path,L'\\')+1,L"runtime\\pythonw.exe");
    if (swprintf(cmd,32768,L"\"%ls\" pi_station.py run",path)<0) return 1;
    wchar_t dir[32768];
    wcscpy(dir,path);
    *wcsrchr(dir,L'\\')=0;
    STARTUPINFOW si={.cb=sizeof(si)};
    PROCESS_INFORMATION pi={0};
    if (!CreateProcessW(path,cmd,NULL,NULL,FALSE,0,NULL,dir,&si,&pi)) {
        MessageBoxW(NULL,L"Extraire le dossier complet puis lancer Diagnostic.cmd.",L"Arborescence",MB_ICONERROR);
        return 1;
    }
    CloseHandle(pi.hThread);
    WaitForSingleObject(pi.hProcess,INFINITE);
    DWORD code=0;
    GetExitCodeProcess(pi.hProcess,&code);
    CloseHandle(pi.hProcess);
    if (code) MessageBoxW(NULL,L"Fermer toute autre instance ou lancer Diagnostic.cmd.",L"Arborescence",MB_ICONWARNING);
    return code;
}
