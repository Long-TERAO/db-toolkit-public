"""Virtual partitions the DB way: every interzone Wall that carries a full-size Hole opening (virtual.py HOLE pair) points to its
DB partition via adjacentPartitionHandle; set that <InternalPartition> to type="Virtual" (DB UI 2-Virtual partition, confirmed
in a user export) and remove the Hole openings from those walls. A partition is made virtual only when every wall that references
it carries a hole (mixed partitions are reported and left Solid with their holes).
usage: python3 vp_to_virtual.py in.xml out.xml"""
import re, sys, collections
src, dst = sys.argv[1:3]
x = open(src, encoding='iso-8859-15', newline='').read()
walls = collections.defaultdict(lambda: [0, 0])          # partition handle -> [walls, walls with hole]
for m in re.finditer(r'<Surface type= ?"Wall"[^>]*adjacentPartitionHandle="(\d+)"[^>]*>', x):
    se = x.find('</Surface>', m.start()); seg = x[m.start():se]
    if m.group(1) == '-1': continue
    walls[m.group(1)][0] += 1; walls[m.group(1)][1] += '<Opening type="Hole">' in seg
virt = {h for h, (n, k) in walls.items() if k and 2 * k >= n}      # each wall appears twice (zone body + InnerSurfaceBody copy without openings)
mixed = {h for h, (n, k) in walls.items() if k and 2 * k < n}
# remove hole openings on walls of virtual partitions
def fix_surface(m):
    seg = m.group(0)
    h = re.search(r'adjacentPartitionHandle="(\d+)"', seg)
    if not h or h.group(1) not in virt: return seg
    return re.sub(r'[ \t]*<Opening type="Hole">.*?</Opening>\r?\n', '', seg, flags=re.S)
x = re.sub(r'<Surface type= ?"Wall"[^>]*adjacentPartitionHandle="\d+"[^>]*>.*?</Surface>', fix_surface, x, flags=re.S)
n = 0
def fix_part(m):
    global n
    blk = m.group(0); h = re.search(r'<ObjectIDs handle="(\d+)"', blk).group(1)
    if h in virt and 'type="Solid"' in blk[:60]: n += 1; return blk.replace('type="Solid"', 'type="Virtual"', 1)
    return blk
x = re.sub(r'<InternalPartition type="[^"]*".*?</InternalPartition>', fix_part, x, flags=re.S)
open(dst, 'w', encoding='iso-8859-15', newline='').write(x)
print('partitions set Virtual', n, '| mixed (left Solid + holes)', len(mixed), '| Hole openings left', x.count('<Opening type="Hole">'))
