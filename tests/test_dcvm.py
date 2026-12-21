"""Checks dcfs/dcvm against the real script.rom: every script rebuilds byte-identically, the
three checksums the game verifies hold, and an edited script gets them right again.
python tests/test_dcvm.py <folder with script.map + script.rom>"""
import os, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
import dcfs, dcvm

d = sys.argv[1]; m, r = os.path.join(d, 'script.map'), os.path.join(d, 'script.rom')
rom, n = open(r, 'rb'), 0
for _, k, _, blk, _ in dcfs.index(m):
    data, _ = dcfs.read(rom, blk)
    if not data: continue
    vm = dcvm.DCVM(data)
    assert vm.build() == data, f'{k}: rebuild differs'
    code = vm.get(b'CODE')
    assert dcvm.roll(code[20:20 + struct.unpack_from('<I', code, 8)[0]]) == struct.unpack_from('<I', code, 12)[0], f'{k}: code sum'
    n += 1
vm.raw[-1] += b'!'; vm.raw.append(b'new'); out = dcvm.DCVM(vm.build())
assert out.raw[-2:] == vm.raw[-2:]
s8 = sum(b - 256 * (b > 127) for s in out.raw for b in s) & 0xFFFFFFFF
assert struct.unpack_from('<I', out.prefix)[0] == s8
assert struct.unpack_from('<I', out.head, 8)[0] == (s8 + struct.unpack_from('<I', out.get(b'CODE'), 12)[0]) & 0xFFFFFFFF
assert dcfs.repack(m, r, {}) == (open(m, 'rb').read(), open(r, 'rb').read()), 'no-op repack differs'
print(f'ok: {n} scripts')
