# Modbus Scanner release notes

## 2.0.0

- Select RTU or TCP in Settings. A TCP scan queries unit IDs 1–247 within the selected range on one host and port. Both transports support the same four read functions and polling controls.
- Use the same scan reports, status counters and profiles for both transports. Existing profiles without a transport field load as RTU.
- View the active endpoint in scan and read status messages. TCP errors distinguish name lookup, connection refusal, network reachability and timeout failures.
- Changing the connection or read source clears old values. Settings stay locked during communication.
- Native Tk draws the light and dark themes and loads the logo. Pillow and ttkbootstrap are no longer required or bundled.
- The Windows executable, title bar and taskbar use a text-free monitor icon with a blue star. The app header retains the full logo.
- Restored Windows system DPI awareness from 1.4.0 to keep text sharp on scaled displays. Window dimensions, table rows and fixed columns now follow the display scale.
- Added field-use guidance, credits and trademark information. Read the MIT license and third-party notices offline in **About → Licenses and notices**. The portable ZIP includes both texts and a short guide.

## 1.4.0

- Separated client setup, worker lifecycle, profiles, exports and themes from the main window. Shared register definitions drive decoding and validation.
- Added simulated RTU protocol tests, Windows GUI tests, Linux virtual-display CI and portable build checks.
- Fixed application icon packaging and separated build outputs by version.

## 1.3.0

- Restored last-used settings and read controls independently of named profiles. Added atomic preferences saves, recovery backups and visible save failures.
- Based progress and ETA on completed requests. Kept the final summary visible, retained floating-point precision and added scan context to exports.
- Protected automatic reports from same-second filename collisions.

## 1.2.0

- Reused one connection per polling session, added controlled recovery after a lost connection and waited for worker cleanup on exit.
- Validated serial framing, unit IDs, request limits, address spans, register alignment and poll intervals.

## 1.1.1

- Checked response identity and payload length before displaying values. Cleared failed samples and distinguished connection faults from silent units.
- Improved first-run port selection and missing-port feedback. Distinguished failed and cancelled operations and prevented one-time reads from redirecting polling.
