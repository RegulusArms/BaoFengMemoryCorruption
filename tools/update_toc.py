#!/usr/bin/env python3
"""Run pinned sk1418/ghtoc with Python 3 compatibility and GitHub anchors."""
import contextlib,io,re,tempfile,unicodedata
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
START='<!-- GHTOC:START -->';END='<!-- GHTOC:END -->'
def slug(text):
 text=re.sub(r'<[^>]*>','',text).lower()
 text=''.join(c for c in text if c in '_- ' or unicodedata.category(c)[0] in 'LNM')
 return text.replace(' ','-')
def main():
 path=ROOT/'WRITEUP.md';doc=path.read_text();assert doc.count(START)==doc.count(END)==1
 before,rest=doc.split(START);_,after=rest.split(END)
 headers=[];fence=False
 for line in (before+after).splitlines():
  if line.lstrip().startswith(('```','~~~')):fence=not fence
  if not fence and re.match(r'^#{1,6}\s',line):headers.append(line)
 source=(ROOT/'vendor/ghtoc/toc.py').read_text()
 source=source.replace('print "Backup was created: [%s]"%destf','print("Backup was created: [%s]"%destf)')
 source=source.replace('print """\n            Usage:\n            toc.py <markdown file>\n        """','print("""\n            Usage:\n            toc.py <markdown file>\n        """)')
 ns={'__name__':'ghtoc_runtime'};exec(compile(source,'ghtoc/toc.py','exec'),ns)
 seen={}
 def github_header(header):
  lvl,txt=re.findall(r'^(\d+) (.*)',header)[0];anchor=slug(txt);n=seen.get(anchor,0);seen[anchor]=n+1
  if n:anchor+='-'+str(n)
  return ns['lnk_temp']%((int(lvl)-ns['top_level'])*'    ',txt,anchor)
 ns['tr_header']=github_header
 with tempfile.TemporaryDirectory(prefix='ghtoc-') as tmp:
  p=Path(tmp)/'headings.md';original='\n'.join(headers)+'\n';p.write_text(original)
  with contextlib.redirect_stdout(io.StringIO()):ns['generate_toc'](str(p))
  generated=p.read_text();toc=generated[:generated.index(original)].rstrip()
 path.write_text(before+START+'\n\n'+toc+'\n\n'+END+after)
 print('Updated WRITEUP.md with sk1418/ghtoc 265af200472ccdc4a687702f6d92bf662c7886fc')
if __name__=='__main__':main()
