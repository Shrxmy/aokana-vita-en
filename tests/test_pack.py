"""Decodes every config screen: python tests/test_pack.py <folder with other.map> <folder with other.rom>"""
import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1] / 'tools')); import dcfs, pack

assert sorted(pack.swizzle(64, 16).ravel()) == list(range(1024))
assert pack.swizzle(4, 4)[1, 0] == 1 and pack.swizzle(4, 4)[0, 1] == 2  # y takes the lowest bit
n = 0
with open(Path(sys.argv[2]) / 'other.rom', 'rb') as rom:
    for d, k, h, blk, info in dcfs.index(Path(sys.argv[1]) / 'other.map'):
        if d == 'config':
            pic = dcfs.read(rom, blk)[0]; im = pack.picture(pic); assert im.shape == (544, 960, 4); n += 1
            assert pack.write(pic, {}) == pic  # nothing changed: same bytes
            new = im.copy(); new[100:140, 100:300] = (255, 0, 0, 255); got = pack.picture(pack.paint(pic, new)).astype(int)
            assert abs(got - new).max() <= 24 and (got[300:] == im[300:]).all()
assert n == 6; print('ok:', n, 'config screens')
