# Remote assist

See and control a device's screen from its page in ATLAS, through
**EUD Remote Assist**. ATLAS decides who may open a session and on which
devices. Remote Assist carries the screen.

## What you need

- EUD Remote Assist **3.5.0 or later**, on a server ATLAS can reach.
- The EUD Remote Assist app **3.5.0 or later** on each device.
- ATLAS connected to Remote Assist (below). Until it is, nothing about remote
  assist shows in ATLAS.

## Connect ATLAS to Remote Assist

1. On the Remote Assist server, give ATLAS a tenant: in the portal's `.env`, set

   ```
   ATLAS_TENANTS=[{"id":"atlas","secret":"<a random value, 32 characters or more>"}]
   ```

   then `docker compose up -d server` and `docker compose restart nginx`.
2. On the ATLAS server, set the same secret and Remote Assist's address:

   ```
   TAKMDM_REMOTE_ASSIST_URL=https://remote.example.com
   TAKMDM_REMOTE_ASSIST_SECRET=<the same secret>
   ```

   then `docker compose up -d --build`.
3. Optional: `TAKMDM_REMOTE_ASSIST_DEVICE_URL`, the address devices use. Leave it
   blank for the usual InfraTAK layout: the same host on port 8448.

Use an **https** address. The secret travels with every request ATLAS sends.

Treat the secret like a password. Anyone who has it can start a session on any
device in that tenant.

## Get devices into Remote Assist

ATLAS sends the Remote Assist app its settings through a policy. You do not
type a server address or an enrollment token anywhere.

1. Add the EUD Remote Assist app to a policy's **Required apps**. You do not
   upload it: ATLAS takes it from the Remote Assist server (see
   [The app comes from Remote Assist](#the-app-comes-from-remote-assist)).
   A new row for it starts on **Always the newest build**.
2. In the same policy, open **App Management → App configurations**,
   click **Add configuration** and pick **EUD Remote Assist**. ATLAS fills in:
   - **Tracking Server URL**: `${remote_assist.device_url}`
   - **Enrollment Token**: `${remote_assist.enrollment_token}`
   - **ATLAS Device ID**: `${device.id}`
3. Leave **TLS Pin Hash** empty. With a public certificate (as InfraTAK uses),
   a pin breaks every device at the next certificate renewal.
4. Assign the policy.

ATLAS gets the enrollment token from Remote Assist when it starts, then every
15 minutes. If the token changes, devices get the new one at their next
check-in. If Remote Assist cannot be reached, ATLAS keeps the last token, so a
short outage changes nothing on the devices.

On the device, the person still turns on what the app asks for: Remote Control
(an accessibility service) and screen capture. Android does not let an MDM
turn these on.

## The app comes from Remote Assist

The Remote Assist server hosts its own app. While ATLAS is connected to it,
ATLAS keeps that app in its library:

- At start, then every 15 minutes, ATLAS asks the Remote Assist server which
  build it offers. If that build is newer than the library's, ATLAS imports it.
- When you save a policy that names the app, ATLAS asks at once.
- To ask now, open **Apps → Local apps** and click **Get from Remote Assist**.
  The panel also shows the last check, and why it failed if it did.

ATLAS downloads only from the Remote Assist address it is set with. It refuses a
file that does not match the SHA-256 the server publishes, that is not the
Remote Assist app, or that is not signed by the EUD Remote Assist release key.
That last check applies to the first build too, so a server that answers in
Remote Assist's place cannot put its own app into the library. A refused or failed import is written once to the **Audit log**, not on every
check.

A policy row set to **Always the newest build** installs each new build. A row
that names one build stays on that build until you change it.

The app also updates itself from the Remote Assist server. Both ways stay on: if
one fails, the other still updates the device. A device that updated itself
before ATLAS imported the build shows a warning that it has a newer build than
the policy installs. That is not a fault. ATLAS keeps the newer build, and the
warning goes away when ATLAS imports the same build.

## Open a session

On the device's page, the **Remote assist** box shows the device's state:
*Connected to Remote Assist*, *Enrolled in Remote Assist, not connected now*,
or *Not enrolled in Remote Assist for this ATLAS*.

Click **Open remote assist**. A new tab opens with the device's screen and
touch control. The session starts without a prompt on the device. It ends
when you close the tab, click **End Remote Assist**, or reach the time limit
(60 minutes by default).

- Only administrators with **Device actions** permission see the button, and
  only for devices they manage.
- Each session is recorded in the audit log (`device.remote-assist`) with your
  name. Remote Assist records it as well.
- The link in the new tab works once, for 60 seconds. If you copy it, it is
  already used.

## When it does not open

If it does not open, the device page says why. The message starts with:

- **The device is not connected to Remote Assist right now.** The device is off or offline, or the app is stopped. Try again when it is online.
- **The device is not enrolled in Remote Assist for this ATLAS.** Check that the policy with the app configuration reaches the device, and that the app is 3.5.0 or later.
- **Remote Assist is limiting requests.** Wait a minute and try again.
- **Remote Assist could not be reached.** Check TAKMDM_REMOTE_ASSIST_URL, and that the Remote Assist server is up.
- **Remote Assist refused this ATLAS.** The secret is not the same on the two servers, or the tenant was removed.
- **Remote Assist has the ATLAS link turned off.** ATLAS_TENANTS is empty on the Remote Assist server.

A device that first enrolled in Remote Assist without ATLAS moves into ATLAS's
tenant once, when it gets ATLAS's settings. A device that belongs to another
ATLAS's tenant does not move; remove it in the Remote Assist portal first.
