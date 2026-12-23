# Enroll a device

ATLAS enrolls an Android device as a **Device Owner** during the out-of-box setup
wizard. Device Owner cannot be established after setup, so the device must be at
factory-reset state.

Moving a fleet from another MDM? See
[Move devices from another MDM](/guides/howto/migrating-from-another-mdm).

## Steps

1. Open the **Enroll** page. If there is no active enrollment token, give one a
   name and press **Create enrollment token**. The token has no group setting.
2. Fill in the Wi-Fi network the device should use during provisioning. Choose a
   group under **Enroll into group** if the device should join one: it then picks
   up that group's policies on its first check-in, with no second step. Press
   **Generate enrollment QR**.

   Two options limit how long the code works:

   - **Set expiration timer.** On by default, at 15 minutes. Choose minutes,
     hours or days, up to 30 days.
   - **Set use count.** The number of devices that can enroll with the code. Each
     enrollment uses one, including re-enrolling the same device. Scanning without
     enrolling does not.

   With both set, the code stops working when the first limit is reached, so a
   photograph of it stops working too.

   With **neither** set, the QR is permanent, and the page asks you to confirm
   that. Re-generating it gives the identical image, so it can be printed and left
   on a provisioning bench for bulk onboarding; use **Save QR** to download it.
   ⚠️ A permanent QR stays a live credential, so anyone who photographs it can
   enroll devices until the token is retired. **Retire & create new** on the Enroll
   page undoes that. That risk is why the default is a 15-minute timer.
3. On the factory-reset device, tap the first setup-wizard screen six times in the
   same spot to open the QR scanner. Scan the code.
4. The device joins Wi-Fi, downloads the agent, installs it as Device Owner, and
   checks in. It appears on the **Manage** page within a few seconds.

Setup finishes as soon as the device is enrolled. Apps and files download in the
background afterwards, with a notification on the device. If a EULA is set under
**Admin → End-user license agreement**, the device shows it after setup, and the
user must accept it.

Android 10 and later can enroll with the QR code. On Android 10, prefer
[Enroll over USB](#enroll-over-usb-adb): Android 10 does not let an agent
installed by QR use shared storage or location in the background, so it cannot
deploy files and reports its location only while it is open. The agent shows
this on the device. Apps the agent installs are not affected.

⚠️ The QR carries the key that signs every policy, and the device checks the
server's answers against it. If a network between the device and ATLAS
intercepts the connection, enrollment stops with a clear message.

## Groups are chosen on the QR, not the token

The enrollment token has no group setting. When you generate a QR you pick the
group the device should land in, and that choice belongs to the QR.

⚠️ This used to be offered in both places, which meant one decision could be
made twice and differently. The QR is the one that decides.

## Getting a QR back

Every code that still works is listed under **Live QR codes** on the Enroll page.
That includes permanent codes, and limited codes until they expire or are used up.
The list shows the time and uses each one has left. **Show QR**
draws the same code again — you do not have to remember which group or which
Wi-Fi it was made with, and re-typing those from memory would have produced a
*different* code with nothing on screen to say so.

⚠️ **That list is a shelf of live credentials, not a history.** Every row
still enrolls devices.
- **Revoke**, on a limited code, stops it immediately.
- **Forget**, on a permanent code, takes the row off the list and nothing more.
  The code carries on working, because it carries the token's own secret. To stop
  every code a token can produce, use **Retire & create new**.

A code that has expired, been used up, or lost its token drops off the list on its
own, so anything you can see there still works.

If a code had Wi-Fi baked into it, the password is kept sealed so the code can be
reproduced byte for byte. If you would rather nothing was kept, generate
permanent codes without Wi-Fi — the list still reproduces them.

## Enroll over USB (adb)

For a device on the bench, you can enroll without the setup wizard's QR
scanner. Under every QR, **Enroll over USB (adb)** shows the commands to copy:

1. Download the agent from this server, and check its SHA-256.
2. Install the agent.
3. Make the agent Device Owner with `dpm set-device-owner`.
4. Give the agent this server and the enrollment secret.

**Check the SHA-256 before you install.** A QR makes Android check who signed
the agent; adb does not. The page shows the SHA-256 of the agent this server
serves, and the commands to compare it: `certutil -hashfile atlas-agent.apk
SHA256` on Windows, `shasum -a 256 atlas-agent.apk` on macOS or Linux. If the
values differ, stop: that file would get full control of the device and the
enrollment secret.

The commands carry **the same secret as the QR**, with the same limits and
expiry. Treat them like the QR.

What the device needs:
- Factory reset or never set up, with no accounts on it. Android allows a
  Device Owner only then.
- USB debugging on.
- ATLAS agent 0.143.1 or later. With 0.142.0 some devices answer
  **device_owner_starting** every time; factory reset them and use 0.143.1.

The last command works only within 60 minutes after step 3, and never after the
device has enrolled. A device set up by QR or Knox is never changed this way.
It answers `status=ok` when it took the values; the device then enrolls by
itself. Other answers:
- **device_owner_starting**: Android is still finishing step 3. Run the command
  again in a few seconds.
- **window_closed**: more than 60 minutes passed. Factory reset and start again.
- **already_enrolled** or **provisioned_by_qr**: the device already has its
  server.
- **not_device_owner**: step 3 did not succeed.

Only someone with USB debugging access to the device can run these commands.
No app on the device can.

## After enrollment

- Give the device a friendly name on its detail page.
- Assign it a policy (or add it to a group that already has one).
- Re-enrollment after a wipe re-adopts the same record — identity is matched on a
  set of identifiers, not a single serial.

## Re-enrolling a device ATLAS already manages

A leaked QR and a serial number are not enough to take over a managed device.
When a device ATLAS already manages enrolls again, one of two things happens:

- **Its hardware proves it is the same device.** Many devices can do this. They
  re-enroll with nothing to type.
- **Someone holding it types the security code.** Every other device shows a
  **Confirm this device** screen. Type the security code from
  **Admin → Security and Environment**, and setup carries on with the same record and history.
  Emulators and some rugged tablets are in this group.

While a re-enrollment waits for the code, the device's page says so near the top.
Its record, certificate and policies do not change. A wrong code uses one of 10
attempts. **Reset code attempts** on the device's page lets the device try again;
it approves nothing by itself. If you are not re-provisioning that device, leave
it: the request lapses after a day.

The device page's **Identity** row says whether a device's hardware can prove
which device it is. An alert rule can tell you each time an enrolled device
enrolls again, or waits for the code; see [Alerts](/guides/howto/alerts).

⚠️ **A retired device cannot enroll again.** Its setup says why. To put it back
into service, delete its record on its device page, then enroll it as a new
device.
