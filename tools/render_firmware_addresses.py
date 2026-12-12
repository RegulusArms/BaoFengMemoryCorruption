#!/usr/bin/env python3
"""Render the hash-bound address catalog for the monolithic writeup (WRITEUP.md)."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def render():
 c=json.loads((ROOT/'firmware/catalog.json').read_text());rows={r['sha256']:r for r in c['images']};profiles=[(rows[h],json.loads((ROOT/'firmware/profiles'/(Path(rows[h]['path']).stem+'.json')).read_text())) for h in rows];profiles.sort(key=lambda x:x[1]['version'])
 def addr(p,k):
  v=p['symbols'].get(k,{})
  return f"`0x{v['address']:08x}`" if 'address'in v else '**'+v.get('status','missing')+'**'
 out=['| Stock image | SHA-256 prefix | Header / block handler | Reassembly buffer / offset counter | Idle hook / tick | APRS popup copy |','|---|---|---|---|---|---|']
 for row,p in profiles:
  link='firmware/profiles/'+Path(row['path']).stem+'.json';out.append(f"| [{p['version']}]({link}) | `{p['sha256'][:12]}` | {addr(p,'dmr.header')} / {addr(p,'dmr.block')} | {addr(p,'dmr.buffer')} / {addr(p,'dmr.counter')} | {addr(p,'os.idle_hook')} / {addr(p,'os.tick')} | {addr(p,'aprs.popup_copy')} |")
 out+=['','Each expandable profile below lists every resolved symbol. The JSON also records the matching method, source reference, instruction-window strength, exact copy geometry, startup relocation table, dependency groups, and the complete resource-sector hashes. `matched` means a unique normalized instruction context; `derived` means a checked relationship such as an initialized callback pointer or a stock call target. An unresolved value remains unresolved.','']
 for row,p in profiles:
  out += ['<details>',f"<summary>{p['version']} — complete address map ({p['sha256'][:12]})</summary>",'',f"Image: [{Path(row['path']).name}](firmware/{row['path']}). SHA-256 `{p['sha256']}`.",'', '| Symbol | Runtime address | Evidence |','|---|---|---|']
  for k,v in sorted(p['symbols'].items()):
   reason=v.get('method',v['status'])
   if v.get('body_present') is False:reason+='; target body absent from this image'
   out.append(f"| `{k}` | {addr(p,k)} | {reason} |")
  unresolved=[k for k,v in p['payload_dependencies'].items() if not v['resolved']]
  out+=['',f"Dependency groups with missing evidence: {', '.join(unresolved) if unresolved else 'none'}. Static BSS ends at `0x{p['placement']['bss_end']:08x}`; that does not reserve the remaining RAM against runtime stacks or allocations.",'','</details>','']
 return '\n'.join(out)
if __name__=='__main__':print(render())
