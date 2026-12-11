"""Minimal in-place cell writer for xlsx/xlsm sheet XML (keeps styles, validations, controls, VBA)."""
import re
from xml.sax.saxutils import escape


def col2n(c):
    n = 0
    for ch in c: n = n * 26 + ord(ch) - 64
    return n


def split(ref):
    m = re.match(r'([A-Z]+)(\d+)$', ref); return m.group(1), int(m.group(2))


def cell_xml(ref, value, style):
    s = f' s="{style}"' if style else ''
    if isinstance(value, bool):
        return f'<c r="{ref}"{s} t="b"><v>{1 if value else 0}</v></c>'
    if isinstance(value, (int, float)):
        return f'<c r="{ref}"{s}><v>{value}</v></c>'
    return f'<c r="{ref}"{s} t="inlineStr"><is><t xml:space="preserve">{escape(str(value))}</t></is></c>'


class Sheet:
    def __init__(self, path):
        self.path = path; self.x = open(path, encoding='utf8').read(); self.log = []

    def set(self, ref, value, allow_formula=False):
        col, row = split(ref)
        rm = re.search(r'<row r="%d"[^>]*?(/>|>(.*?)</row>)' % row, self.x, re.S)
        if not rm: raise SystemExit(f'{self.path}: row {row} missing for {ref}')
        if rm.group(1) == '/>':
            raise SystemExit(f'{self.path}: empty row {row} for {ref}')
        body_start = rm.start(2); body = rm.group(2)
        cm = re.search(r'<c r="%s"(?=[ >/])([^>]*?)(/>|>(.*?)</c>)' % ref, body, re.S)
        if cm:
            attrs = cm.group(1); inner = cm.group(3) or ''
            if '<f' in inner and not allow_formula:
                raise SystemExit(f'{self.path}: {ref} holds a formula - not an input cell')
            st = re.search(r' s="(\d+)"', attrs); st = st.group(1) if st else None
            new = cell_xml(ref, value, st)
            body = body[:cm.start()] + new + body[cm.end():]
        else:
            cells = list(re.finditer(r'<c r="([A-Z]+)%d"' % row, body))
            pos = len(body)
            for c in cells:
                if col2n(c.group(1)) > col2n(col): pos = c.start(); break
            body = body[:pos] + cell_xml(ref, value, None) + body[pos:]
        self.x = self.x[:body_start] + body + self.x[body_start + len(rm.group(2)):]
        self.log.append((ref, value))

    def save(self):
        open(self.path, 'w', encoding='utf8').write(self.x)
