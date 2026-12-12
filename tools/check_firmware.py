#!/usr/bin/env python3
"""Quick DM-32 firmware vulnerability triage.

Runs the static scanner (scan_stock_firmware) against one or more firmware
images and reduces the result to a single verdict per image:

  VULNERABLE    loaded as a stock-layout CK803 DM-32 image and at least one
                known defect signature matched; exploit targets resolved.
  NOT-MATCHED   loaded as a stock-layout image but no known signature matched.
                Not a clean bill of health -- needs manual review.
  UNRECOGNIZED  not a stock-layout CK803 DM-32 image (clean-room rebuild, other
                hardware, or a non-firmware file). Automated check cannot assess.

Requires the C-SKY disassembler: run `python3 demo.py setup binutils` once, or
point CSKY_BINUTILS at an existing binutils build.

Examples:
  python3 tools/check_firmware.py runs/thirdparty-fw/image.bin
  python3 tools/check_firmware.py firmware/stock-images/*.bin --cache runs/fw-scan-cache
  python3 tools/check_firmware.py image.bin --json --out runs/check.json

Exit status: 1 if any image is VULNERABLE, 2 if an image is UNRECOGNIZED and
none were vulnerable, else 0.
"""
import argparse,json,sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from scan_stock_firmware import scan,DEFAULT_DB  # noqa: E402

ROUTES=[
 ('dmr_reassembly_unchecked_copy','reassembly_core_verified','DMR reassembly unchecked copy'),
 ('aprs_record_store_overflow','aprs_store_layout_verified','APRS record-store overflow'),
 ('aprs_latitude_saved_pc_overflow','aprs_popup_layout_verified','APRS latitude saved-PC field'),
]


def assess(path,db,cache=None):
 try:
  r=scan(path,db,cache)
 except Exception as exc:
  return {'file':Path(path).name,'verdict':'UNRECOGNIZED','reason':str(exc),
          'note':"Not a stock-layout CK803 DM-32 image. UNRECOGNIZED is not 'safe'."}
 geom=r['geometry'];sym=r['symbols']
 routes={key:bool(geom.get(flag)) for key,flag,_ in ROUTES}
 vulnerable=any(routes.values())
 resolved=[n for n,d in r['payload_dependencies'].items() if d.get('resolved')]
 return {
  'file':r['file'],'sha256':r['sha256'],'format':r['format'],'version':r['version'],
  'verdict':'VULNERABLE' if vulnerable else 'NOT-MATCHED',
  'routes':routes,
  'resolved_targets':{
   'reassembly_unchecked_copy':sym.get('dmr.unchecked_copy',{}).get('address'),
   'reassembly_buffer_base':sym.get('dmr.base',{}).get('address'),
   'reassembly_offset_counter':sym.get('dmr.counter',{}).get('address'),
   'scheduler_idle_hook':sym.get('os.idle_hook',{}).get('address'),
   'aprs_store_saved_pc_offset':geom.get('aprs_store_saved_pc_offset'),
   'aprs_latitude_saved_pc_offset':geom.get('aprs_popup_latitude_saved_pc_offset'),
  },
  'resolved_payload_families':resolved,
  'note':("Vulnerable code present and targets resolvable. A running proof also "
          "needs an emulator/radio that models this build.") if vulnerable else
         ("Stock-layout image, no known signature matched. Review this build's "
          "own parser by hand; this is not a clean bill of health."),
 }


def _h(v):
 return hex(v) if isinstance(v,int) else '-'


def render(r):
 out=[f"=== {r['file']} ==="]
 if 'sha256' in r:out.append(f"  sha256:  {r['sha256']}")
 if r.get('version') and r['version']!='unknown':out.append(f"  version: {r['version']}")
 if 'format' in r:out.append(f"  format:  {r['format']}")
 out.append(f"  VERDICT: {r['verdict']}")
 if r['verdict']=='UNRECOGNIZED':
  out.append(f"  reason:  {r['reason']}")
  out.append(f"  note:    {r['note']}")
  return '\n'.join(out)
 for key,_,text in ROUTES:
  out.append(f"  {text:<32}: {'PRESENT' if r['routes'][key] else 'not found'}")
 if r['verdict']=='VULNERABLE':
  t=r['resolved_targets']
  out.append(f"  targets: copy {_h(t['reassembly_unchecked_copy'])}  idle-hook "
             f"{_h(t['scheduler_idle_hook'])}  counter {_h(t['reassembly_offset_counter'])}")
  if r['resolved_payload_families']:
   out.append(f"  resolved payload families: {', '.join(sorted(r['resolved_payload_families']))}")
 out.append(f"  note:    {r['note']}")
 return '\n'.join(out)


def main():
 p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
 p.add_argument('images',type=Path,nargs='+',help='firmware image(s) to check')
 p.add_argument('--signatures',type=Path,default=DEFAULT_DB,help='signature database (default: firmware/signatures.json)')
 p.add_argument('--cache',type=Path,help='disassembly cache directory (reused across runs)')
 p.add_argument('--json',action='store_true',help='emit machine-readable JSON instead of text')
 p.add_argument('--out',type=Path,help='also write the JSON report to this path')
 a=p.parse_args()
 db=json.loads(a.signatures.read_text())
 results=[assess(path,db,a.cache) for path in a.images]
 if a.json:
  print(json.dumps(results,indent=2))
 else:
  print('\n'.join(render(r) for r in results))
 if a.out:
  a.out.parent.mkdir(parents=True,exist_ok=True)
  a.out.write_text(json.dumps(results,indent=2)+'\n')
 if any(r['verdict']=='VULNERABLE' for r in results):sys.exit(1)
 if any(r['verdict']=='UNRECOGNIZED' for r in results):sys.exit(2)
 sys.exit(0)


if __name__=='__main__':
 main()
