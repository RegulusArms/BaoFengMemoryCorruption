# Repository guidance

`WRITEUP.md` is the maintained stock-radio writeup; the root `README.md` is the setup and third-party-firmware testing guide. Keep measured packet bytes and hashes stable; put generated output under `runs/`. All active commands must work from an arbitrary checkout path. Use `python3 demo.py verify` for offline checks. Update the firmware matrix only from identified binary or physical evidence. Describe emulator results and physical RF results accurately. The historical source archive is reference material, not the supported command interface.
