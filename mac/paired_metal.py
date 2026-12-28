"""Shared Apple silicon buffers. All surfaces live until both decoders stop."""
import ctypes as C
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common import native, I, P, ROOT

WIDTH, HEIGHT, DEPTH = 3840, 2160, 9


class Metal:
    def __init__(self):
        lib = C.CDLL(str(ROOT/'build/libpaired_metal.dylib'))
        self.close_native = native(lib,'pair_close',None,P)
        self.draw = native(lib,'pair_render',C.c_double,P,I,I)
        self.read = native(lib,'pair_check_pixels',C.c_bool,P,I,I,P)
        address = native(lib,'pair_input',P,P,I)
        self.ctx = native(lib,'pair_open',P)()
        if not self.ctx:
            raise RuntimeError('Metal indisponible sur ce Mac')
        self.slots = []
        for i in range(2*DEPTH):
            ptr = address(self.ctx,i)
            if not ptr:
                self.close()
                raise MemoryError('Tampon Metal absent')
            slot = (C.c_ubyte*(WIDTH*HEIGHT*2)).from_address(ptr)
            slot.index = i
            self.slots.append(slot)

    def inputs(self, lane):
        return self.slots[lane*DEPTH:(lane+1)*DEPTH]

    def render(self, a, b):
        elapsed = self.draw(self.ctx, a.index if a is not None else -1,
                            b.index if b is not None else -1)
        if elapsed < 0:
            raise RuntimeError('Échec de la commande Metal')
        return elapsed

    def close(self):
        if self.ctx:
            self.close_native(self.ctx)
            self.ctx = None


def check():
    metal = Metal()
    try:
        # Distinct chroma and luma patterns on both layers, including padding boundaries.
        patterns = [bytes((128,16,128,235,77,93,196,160)),bytes((212,120,40,179,128,18,128,200))]
        expected = []
        for i, pattern in enumerate(patterns):
            row = bytearray()
            for u,y,v,z in (pattern[:4],pattern[4:]):
                for l in (y,z):
                    for c in (541*(u-128),-55*(u-128)-136*(v-128),459*(v-128)):
                        row.append(max(0,min(255,(298*(l-16)+128+c)>>8)))
                    row.append(255)
            expected.append(bytes(row)*(WIDTH//4))
            pixels = pattern*(WIDTH*HEIGHT//4)
            C.memmove(metal.inputs(i)[0],pixels,len(pixels))
        out = C.create_string_buffer(WIDTH*4)
        for mask in (3,1,2):
            ms = metal.render(metal.inputs(0)[0] if mask&1 else None,
                              metal.inputs(1)[0] if mask&2 else None)
            for i in range(2):
                for y in (0,HEIGHT//2,HEIGHT-1):
                    if not metal.read(metal.ctx,i,y,out) or out.raw != expected[i]:
                        raise ValueError(f'Couleurs invalides, voie {i}, ligne {y}')
            print(f'Metal mask={mask}, BGRA checked, {ms:.3f} ms')
            if mask == 3:
                # A missing input must leave the other layer intact.
                C.memset(metal.inputs(1)[0],0,len(metal.inputs(1)[0]))
            if mask == 1:
                C.memmove(metal.inputs(1)[0],pixels,len(pixels))
                C.memset(metal.inputs(0)[0],0,len(metal.inputs(0)[0]))
    finally:
        metal.close()


if __name__ == '__main__':
    check()
