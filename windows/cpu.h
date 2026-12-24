#include <cpuid.h>
static inline bool arbo_avx2() {
    unsigned a,b,c,d,lo,hi;
    if (!__get_cpuid(1,&a,&b,&c,&d) || (c & 0x18000000) != 0x18000000) return false;
    __asm__ volatile ("xgetbv" : "=a"(lo), "=d"(hi) : "c"(0));
    if ((lo & 6) != 6 || !__get_cpuid_count(7,0,&a,&b,&c,&d) || (b & 0x128) != 0x128) return false;
    return __get_cpuid(0x80000001,&a,&b,&c,&d) && (c & 32);
}
static inline unsigned arbo_lz64(unsigned long long n) { return n ? __builtin_clzll(n) : 64; }
static inline unsigned arbo_tz64(unsigned long long n) { return n ? __builtin_ctzll(n) : 64; }
static inline unsigned arbo_lz32(unsigned n) { return n ? __builtin_clz(n) : 32; }
#undef __cpuid
