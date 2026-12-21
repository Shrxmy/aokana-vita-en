"""The Vita's compiled scripts (DCVM), as stored in rom/script.rom.

Layout: 'DCVM' + u32 size + u32 checksum + u32 we keep as-is, then chunks (tag, u32 size incl.
header): STOR PTBL PSTR VTBL FTBL CODE 'STR ' STBL.
- 'STR ' is a byte pool of NUL-terminated Shift-JIS strings after an 8-byte prefix (u32 string
  sum, u32 xor length, 0 here). STBL is u32 count + one u32 offset per string (relative to the
  pool after that prefix).
- CODE starts with u32 x2, u32 bytecode length, u32 bytecode checksum, u32 xor length (0).
  It pushes a string as an int push plus 0x37 ('32 u8 37' below 256, '31 u16 37' above), so
  strings are referenced by index only and the pool can be rewritten freely.
- A displayed line is that push followed by '32 01 32 F 0b': a call to the file's message
  function F. The checksums are covered in build().

Text is Shift-JIS with one twist: hiragana are stored as the single-byte half-width katakana
codes (0xA1-0xDF), which the game draws as hiragana. ASCII is drawn as-is."""
import re, struct

KANA = '。「」、・をぁぃぅぇぉゃゅょっーあいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわん゛゜'
PUSH = re.compile(rb'\x31(..)\x37|\x32(.)\x37', re.S)
VOICE = re.compile(r'[a-z]+/[a-z]+_\d+$')


def decode(b):
    out, i = [], 0
    while i < len(b):
        c = b[i]
        if 0xA1 <= c <= 0xDF:
            out.append(KANA[c - 0xA1]); i += 1
        elif 0x81 <= c <= 0x9F or 0xE0 <= c <= 0xFC:
            out.append(b[i:i + 2].decode('cp932', 'replace')); i += 2
        else:
            out.append(chr(c)); i += 1
    return ''.join(out)


class DCVM:
    def __init__(self, data):
        assert data[:4] == b'DCVM', data[:4]
        self.head, self.chunks, o = data[:16], [], 16
        while o + 8 <= len(data):
            tag, size = data[o:o + 4], struct.unpack_from('<I', data, o + 4)[0]
            if size < 8: break
            self.chunks.append([tag, data[o + 8:o + size]]); o += size
        self.tail = data[o:]
        pool, tbl = self.get(b'STR '), self.get(b'STBL')
        n = struct.unpack_from('<I', tbl)[0]
        self.prefix = pool[:8]
        self.offs = struct.unpack_from(f'<{n}I', tbl, 4)
        self.raw = [pool[8 + off:pool.index(b'\0', 8 + off)] for off in self.offs]
        self.text = [decode(s) for s in self.raw]
        self.code = bytearray(self.get(b'CODE'))

    def get(self, tag):
        return next(body for t, body in self.chunks if t == tag)

    def put(self, tag, body):
        next(c for c in self.chunks if c[0] == tag)[1] = body

    def pushes(self):
        """(code offset of the u16 operand, string index) for every string push, in code order."""
        for m in PUSH.finditer(self.code):
            i = struct.unpack('<H', m.group(1))[0] if m.group(1) else m.group(2)[0]
            if i < len(self.raw): yield m.start() + 1, i

    def build(self):
        # Keep the original byte order (strings added later go last), share identical strings,
        # and pad with 1-4 NULs the way the compiler does, so a no-op rebuild is byte-identical.
        order = sorted(range(len(self.raw)), key=lambda i: (self.offs[i] if i < len(self.offs) else 1 << 32, i))
        pool, at = bytearray(self.prefix), {}
        for i in order:
            if self.raw[i] not in at: at[self.raw[i]] = len(pool) - 8; pool += self.raw[i] + b'\0'
        offs = [at[s] for s in self.raw]
        pool += b'\0' * (4 - len(pool) % 4)
        # The loader (eboot 0x810fc4a0) refuses a script unless three sums check out, so a
        # same-length kana swap slips through and any real edit gets the whole file skipped:
        # the pool prefix = signed byte sum of every STBL entry's string, the CODE header holds a
        # rolling sum of the bytecode, and DCVM+8 = those two added together.
        strsum = sum(b - 256 * (b > 127) for s in self.raw for b in s) & 0xFFFFFFFF
        struct.pack_into('<I', pool, 0, strsum)
        code = bytearray(self.code)
        struct.pack_into('<I', code, 12, roll(code[20:20 + struct.unpack_from('<I', code, 8)[0]]))
        self.put(b'STR ', bytes(pool))
        self.put(b'STBL', struct.pack(f'<I{len(offs)}I', len(offs), *offs))
        self.put(b'CODE', bytes(code))
        body = b''.join(t + struct.pack('<I', len(b) + 8) + b for t, b in self.chunks)
        out = bytearray(self.head + body + self.tail)
        struct.pack_into('<I', out, 4, len(out))
        struct.pack_into('<I', out, 8, (strsum + struct.unpack_from('<I', code, 12)[0]) & 0xFFFFFFFF)
        return bytes(out)


def roll(b):
    """The CODE checksum: add each byte plus its index, and flip all bits after every odd index."""
    f = 0
    for i, c in enumerate(b):
        f = (f + c + i) & 0xFFFFFFFF
        if i & 1: f ^= 0xFFFFFFFF
    return f


def is_text(s):
    """Story text: has Japanese or the <a>( quote tag, and isn't a path, label or voice id."""
    return ('<a>(' in s or re.search(r'[ぁ-んァ-ヶ一-龯。、…]', s)) and '/' not in s and '.' not in s[-4:]


def lines(vm):
    """Displayed lines in code order: (operand offset, index, voice, name). A line is a text push
    followed by a call to the message function; the voice is the last one played (the game also
    pushes the next speaker's voice early, to preload it) and the name the last one pushed."""
    code, P = vm.code, list(vm.pushes())
    def call_after(at, i):
        end = at + (2 if i > 255 or code[at - 1] == 0x31 else 1) + 1
        t = code[end:end + 5]
        return t[4] if len(t) == 5 and t[:3] == b'\x32\x01\x32' and t[4] == 0x0b else None, t[3] if len(t) == 5 else None
    import collections
    funcs = collections.Counter(call_after(at, i)[1] for at, i in P if '<a>(' in vm.text[i] and call_after(at, i)[0])
    if not funcs: return
    msg = funcs.most_common(1)[0][0]
    voice = name = None
    for at, i in P:
        s = vm.text[i]
        ok, f = call_after(at, i)
        if VOICE.match(s):
            end = at + (2 if code[at - 1] == 0x31 else 1) + 1
            t = code[end:end + 9]  # played (not preloaded): voice, x, 0, 4 args -> call
            if len(t) == 9 and t[0] == 0x32 and t[2:6] == b'\x32\x00\x32\x04' and t[6] == 0x32 and t[8] == 0x0b:
                voice = s.split('/')[1]
        elif ok and f == msg and is_text(s):
            yield at, i, voice, name
            voice = name = None
        elif is_text(s) and len(s) <= 8 and '<a>' not in s: name = s
