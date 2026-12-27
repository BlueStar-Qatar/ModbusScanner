Modbus Scanner | Windows portable guide
=======================================

Modbus Scanner is an open-source Modbus testing tool developed for field use.
It is not part of Blue Star’s product or service portfolio.

Before connecting
-----------------
Use the scanner only on equipment and networks you have permission to test.
Confirm the target, unit IDs and polling interval with the site operator.
Even read-only requests add traffic and can disrupt sensitive equipment.
Test offline first where possible and follow site procedures. Never rely on
the scanner for safety-critical monitoring or control.

Getting started
---------------
1. Extract the ZIP and open ModbusScanner.exe. Python is included.
2. In Settings, choose Modbus RTU and verify the serial port and framing,
   or choose Modbus TCP and enter one known host and port.
3. Set the first and last unit ID to the same value to check one unit.
   Select a documented readable register and its zero-based offset.
4. Click Start Scan and inspect Results. Use the Read tab for a one-time
   read or polling. Click Stop or press Esc to end an operation.

Reports and privacy
-------------------
The scanner automatically saves a text report after each scan, including
stopped scans. Open Results and select Show Log to find its location.
Preferences are stored in .modbus_scanner under your home directory.
Protect these files. Remove site identifiers, network addresses and
equipment values before sharing reports or screenshots.

Licenses and redistribution
---------------------------
Open About and select Licenses and notices to read the texts offline.
Keep these files with the program when redistributing the portable ZIP.

LICENSE                  MIT license for Modbus Scanner, including its
                         warranty disclaimer and limitation of liability.
THIRD_PARTY_NOTICES.txt  Individual component terms and acknowledgements,
                         including the additional conditions for the
                         Windows Python build and Microsoft runtime files.
README.txt               This guide.

The MIT license applies to the scanner. The bundled components retain their
own terms. Review the applicable conditions before redistributing them.

Modbus® is a registered trademark of Schneider Electric USA, Inc.
No affiliation, certification or endorsement by Schneider Electric or the
Modbus Organization is implied.

Project and full instructions
https://github.com/BlueStar-Qatar/ModbusScanner
