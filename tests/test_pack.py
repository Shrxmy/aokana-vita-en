"""Decodes every config screen: python tests/test_pack.py <folder with other.map> <folder with other.rom>"""
import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1] / 'tools')); import dcfs, pack

assert sorted(pack.swizzle(64, 16).ravel()) == list(range(1024))
assert pack.swizzle(4, 4)[1, 0] == 1 and pack.swizzle(4, 4)[0, 1] == 2  # y takes the lowest bit
n = 0
with open(Path(sys.argv[2]) / 'other.rom', 'rb') as rom:
    for d, k, h, blk, info in dcfs.index(Path(sys.argv[1]) / 'other.map'):
        if d == 'config': assert pack.picture(dcfs.read(rom, blk)[0]).shape == (544, 960, 4); n += 1
assert n == 6; print('ok:', n, 'config screens')
