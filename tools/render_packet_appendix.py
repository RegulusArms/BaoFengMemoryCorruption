#!/usr/bin/env python3
"""Regenerate the README's complete decoded packets from the shipped binaries."""
import json,struct,tempfile
from pathlib import Path
import inspect_dmr_packet as D
import inspect_aprs_packet as A
import packet_code as CODE

ROOT=Path(__file__).resolve().parents[1]
START='<!-- PACKET_APPENDIX:START -->'
END='<!-- PACKET_APPENDIX:END -->'

def main():
    destination=ROOT/'proofs/decoded-packets'
    destination.mkdir(parents=True,exist_ok=True)
    inventory=[]; listings=[]
    # Waveforms are the canonical physical demonstrations. The additional
    # records below belong to the proven native radio-pair experiments.
    names={x['plan'] for x in json.loads((ROOT/'proofs/waveform-index.json').read_text())['waveforms']}
    names.add('payloads/radio-to-radio-led/recipient-plan.json')
    for folder in ('screen-receiver-049',):
        names.update(p.relative_to(ROOT).as_posix() for p in (ROOT/'payloads'/folder).rglob('plan.json'))
    paths=[ROOT/name for name in sorted(names)]
    for path in paths:
        meta=json.loads(path.read_text());schema=meta.get('schema')
        if schema not in ('dm32-packet-lab/1','dm32-aprs-experiment/1'):
            continue
        rel=path.relative_to(ROOT).as_posix()
        if schema=='dm32-aprs-experiment/1':
            report=A.inspect(path.parent,code=True);report['plan']=rel;text=A.render(report)
        else:
            report=D.inspect(path,code=True);report['plan']=rel;text=D.render(report)
        if not report['passed']:raise ValueError('Invalid packet '+rel)
        slug=rel.removesuffix('/plan.json').removesuffix('.json').replace('/','--')
        target=destination/(slug+'.txt');target.write_text(text)
        target.with_suffix('.json').write_text(json.dumps(report,indent=2)+'\n')
        inventory.append({'plan':rel,'trace':target.relative_to(ROOT).as_posix(),
                          'frames_sha256':report['frame_bytes_sha256'],
                          'crc_checks_passed':True})
        label=rel.removeprefix('payloads/').removesuffix('/plan.json').removesuffix('.json')
        listings.append('<details>\n<summary>'+label+': decoded DMR, memory writes, and CK803 instructions</summary>\n\n```text\n'+text.rstrip()+'\n```\n\n</details>')
    # These eighteen messages are one independently decoded outgoing
    # transfer, not eighteen demonstrated recipient compromises. Recreate
    # them from the linked image instead of distributing old run folders.
    import compile_dmr_packet as C
    import build_led_cps as P
    from reproduce_installer_messages import stage_for_job,packet_for_job
    bundle=ROOT/'payloads/persistent-installer'
    body=(bundle/'persistent-agent.bin').read_bytes()
    manifest=json.loads((bundle/'manifest.json').read_text());messages=[]
    with tempfile.TemporaryDirectory(prefix='dm32-installer-decode-') as temp:
        for job in range(manifest['agent_messages_per_job']):
            stage=stage_for_job(bundle,body,job)
            plan,content,frames=C.make_plan(P.IDLE,struct.pack('<I',P.STAGE),mode='complete_exact',tail=bytes(6),stage=stage,dst=123,src=1234567,cc=1,seq=job%8)
            _,expected=packet_for_job(bundle,body,job)
            if b''.join(frames)!=expected:raise ValueError('Installer records differ')
            folder=Path(temp)/f'installer-message-{job:02d}';folder.mkdir()
            (folder/'plan.json').write_text(json.dumps(plan));(folder/'dmr-records.bin').write_bytes(expected)
            (folder/'dmr-message.bin').write_bytes(content);(folder/'rx-installer.bin').write_bytes(stage)
            report=D.inspect(folder/'plan.json',code=True)
            if not report['passed']:raise ValueError('Invalid installer message')
            report['plan']=f'generated persistent-installer message {job:02d}'
            messages.append(D.render(report).rstrip())
    text='\n\n'.join(messages)+'\n'
    (ROOT/'proofs/persistent-installer/decoded-transfer/expected-messages.txt').write_text(text)
    linked=CODE.render_linked_agent()
    (ROOT/'proofs/persistent-installer/decoded-transfer/linked-agent-code.txt').write_text(linked)
    (ROOT/'proofs/packet-index.json').write_text(json.dumps({'plans':inventory},indent=2)+'\n')
    readme=ROOT/'WRITEUP.md';doc=readme.read_text()
    if doc.count(START)!=1 or doc.count(END)!=1:raise ValueError('WRITEUP appendix markers missing')
    before,rest=doc.split(START);_,after=rest.split(END)
    readme.write_text(before+START+'\n\n'+'\n\n'.join(listings)+'\n\n'+END+after)
    print('Decoded',len(inventory),'packets;',len(listings),'complete WRITEUP listings')

if __name__=='__main__':main()
