"""Checks dat.py against a real system.dat: every TOC entry must land inside the file.
python tests/test_dat.py <path to Switch StreamingAssets/system.dat>"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
import dat

path = sys.argv[1]; size = os.path.getsize(path)
ents = list(dat.entries(path))
assert ents and all(pos + n <= size for _, pos, n, _ in ents), 'TOC decrypts to offsets outside the file'
assert any(name.startswith('scripts/en/') for name, *_ in ents), 'no English scripts listed'
print(f'ok: {len(ents)} entries')
