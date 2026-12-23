# Device certificates, recovery and troubleshooting

How a device proves who it is, how to bring one back when that breaks, and the
tools for finding out what a device is doing.

## Device certificates

Every enrolled device signs in to ATLAS with its own certificate. Set how long
they last under **Admin › Certificates**:

- **Device certificates last (days):** from 7 to 825. The default is 90.
- **Devices renew when this many days remain:** the renewal window. The
  default is 30. It must be shorter than the lifetime.

Devices renew by themselves, over their usual connection, once they are inside the window.
Nobody touches the tablet. If a renewal fails, the device keeps its working
certificate and tries again.

The note under the numbers says what they mean: a device renews about every
*lifetime − window* days.

⚠️ **The renewal window decides how long a device can be offline, not the
lifetime.** A device that goes offline just before it renews has only the
window left. If your devices spend long stretches offline, raise the window.

A new lifetime applies to certificates issued from then on. A new window
reaches every device at its next check-in.

## A device offline past its certificate's expiry

A device whose certificate expired can't reach ATLAS at all. ATLAS shows it:

- On **Manage**, a **certificate expired** pill beside its last check-in. Point
  at it for the date and what can be done.
- On the device page, a banner at the top says when it expired and what to do.
- On the dashboard, the **Expired device certificates** tile counts them.

## The security code

The security code is on **Admin › Security and Environment**. Typed on a device, it does
two things:

- It skips the permissions step during provisioning, when setup is blocked
  because a required permission hasn't been granted.
- It restores a device whose certificate expired.

The code is checked by ATLAS, so the device must be able to reach the server.
It is never put in an enrollment QR, and it gives no access to the console.
**Regenerate code** replaces it at once, for both uses. Do it if the code has
been shared more widely than you'd like.

## Restoring a device whose certificate expired

When such a device comes back online, it shows a **Restore this device**
screen. Whoever holds it types the security code. The device is back with the
same record, policies, apps and settings, and no factory reset.

- It works for up to 180 days after the certificate expired. After that, the
  device has to be set up again.
- It never works for a device that is retired, has its certificate revoked,
  is in breach mode, or has a disenrollment it hasn't acknowledged yet. The
  device is told only that it can't be restored this way.
- The device itself is needed. The code alone is not enough.
- Each device gets 10 tries.
- **Admin › Security and Environment** has a checkbox, *Allow devices with an expired
  certificate to be restored with the security code*. It is on unless you turn
  it off. When it is off, a device with an expired certificate has to be set
  up again. Setting up new devices is not affected.

An alert event, "A device with an expired certificate was restored with the
security code", can tell you when it happens. See [Alerts](/guides/howto/alerts).

⚠️ **A device in breach mode can't be restored.** It has to be set up again.
See [Breach mode](/guides/howto/breach-mode).

## Enrolling a device again

When a device ATLAS already manages enrolls again (after a wipe, for example),
it has to show that it is the same tablet. It does that in one of two ways:

- **Its hardware proves it.** Many devices can have their secure hardware sign
  their own serial number or IMEI. These enroll again with nothing to type.
- **Someone holding the tablet types the security code.** Every other device
  is held, and the tablet shows a **Confirm this device** screen. Type the
  security code from **Admin › Security and Environment** and setup carries on, with the
  same record and history.

The **Identity** row in the device page's **Device info** says which way a
device will go: **provable** devices need no code, **not provable** ones ask
for it.

While a re-enrollment waits, nothing changes. The device keeps its
certificate and its policies, and its page says so near the top. If you
aren't re-provisioning it, someone may be trying to take over its identity:
leave it, and the request lapses after a day. Each one is in the audit log, and
the alert event "A re-enrollment is waiting for the security code on the
tablet" can tell you about it.

A wrong code uses one of the same 10 tries the restore screen uses. Once one
is used, **Reset code attempts** appears in the **Lifecycle** section at the
bottom of the device page. It lets the tablet try again. It approves nothing
by itself.

## A retired device can't enroll again

A device you retired is refused when it tries to enroll, and the tablet's setup
says why. To put a retired tablet back into service, select **Delete
permanently** in its **Lifecycle** section, then enroll it as a new device.
Its history, logs and assignments are deleted with it.

## Troubleshooting tools on the device page

**What these do**, under the buttons at the top, explains each one.
**Restart** restarts the device within a minute, or after a phone call ends.

**Update apps now** installs the device's waiting app updates at once (agent
0.145.0 or later):

- For two hours, the device does not wait for its app update window, and it
  does not wait out the days of a staged release.
- A build you **held** stays held. A pinned build stays pinned. No policy
  changes, and no other device is affected.
- ATLAS first asks the device for a new list of its apps. So a system app
  update, such as WebView, can come in the same request.
- Tick **Restart when done** to restart the device after it installed an
  update. If nothing was installed, it does not restart.
- **Update now**, under the device details, shows the progress: each app
  (installed, up to date, pinned, waiting or failed), when it finished, and
  when the device restarted. If an update still waits after two hours, it
  says that time ran out.
- To update many devices or a group at once, select them on the fleet or group
  page and run **Update apps now** there; see
  [Device actions on many devices](/guides/howto/device-actions).

- **Export device report** downloads everything on the page as a ZIP, with one
  CSV file for each table. Times are in UTC. Secrets are masked. Location
  history isn't included.
- **Export policy config** downloads one CSV of every policy setting that
  reaches the device, one row per value: which policy set it, at what scope,
  and which policy it overrode.

On Samsung devices, while Knox is on, there are also **Restart app**, **Re-enable
after wrong passwords** and **Power off**. See [Build a policy](/guides/howto/building-a-policy),
"Knox buttons on the device page".

**Effective policy** has one card per policy category. **Details** on a card
shows every setting, the policy it came from, how it was chosen and what it
overrode.

**Health**, beside **Device info**, shows how the device itself is doing, as
of its last check-in (agent 0.136.0 or later):

- **Battery health** (Good, Overheating, Dead, Too cold and so on), **Battery
  temperature**, **Power** (on battery, AC charger, USB, wireless charger or
  dock), **Battery voltage**, and **Charge cycles** on Android 14 and later
  where the device counts them (our Samsung tablets do not).
- **Wi-Fi**: the network, its signal in dBm (good, fair or weak), link speed and
  band, and the access point.
- **Signal** for each SIM, in bars (0 to 4) and dBm.
- **Storage** and **Memory** free, **Up for** (time since the last restart) and
  **Restarts since setup**.

A value shows in amber or red when it needs a look: a battery that is not
**Good**, hotter than 45 °C, weak Wi-Fi (below -75 dBm), one bar or none, or less
than 10% storage free. A value the device could not read is left out, never
shown as zero.

**Details** on the card shows charts of **Battery**, **Battery temperature** and
**Wi-Fi signal** over the kept history; a line breaks where readings are missing
(the device was off or offline), it is not drawn across. Below them, a **History**
table: one reading every 15 minutes
at most, newest first, with a CSV. **Admin › Location › Keep device health
history for (days)** decides how long readings are kept (30 days by default; 0
keeps them for ever).

**Across the fleet**, **Manage › Devices** has a **Health** filter: restarted more
than 3 times in 24 h, battery 45 °C or hotter, battery health not good, on the
charger 90% of the last 7 days (with at least 6 hours of readings), weak Wi-Fi
(below -75 dBm) and less than 10% storage free. The dashboard counts the devices
seen in the last 24 hours in each, under the fleet bar. A device that never reported
a value is in no filter for it. Alert rules can watch the same facts (see
[Alerts](/guides/howto/alerts)).

**Events**, beside **Health**, is the device's event log (agent 0.137.0 or
later), newest first:

- **Restarted**, with how long the device had been up, how long it was off, and
  whether it shut down cleanly. *No clean shutdown* means a power loss, a crash
  or a forced restart.
- **Shut down**, **ATLAS agent stopped** (with the reason: a crash, *it stopped
  responding*, Android needed the memory, and so on), **Charger connected** /
  **removed**, **Battery low** (under 15% and not charging) and **Battery hot**
  (45 °C or more), **Network lost** and **Network back** (gaps of 2 minutes or
  more).
- From ATLAS itself: **Policy could not be applied**, **Kiosk found unlocked**,
  **Agent fault** and **Compliance changed**, each when it changes, not at every
  check-in.
- With **Security logging** on in the policy: **Android started** and **Android
  shut down**, recorded by Android even when the agent was not running.

The card counts the last 24 hours: errors, warnings and restarts. **Details** lists
the newest 500 events, sortable, with a CSV. A device that was offline sends its
events when it is back; one offline for a long time keeps its newest 500 and
reports how many older ones it dropped. **Admin › Location › Keep device events
for (days)** (30 by default) and **Restrictions › Device events** decide what is
kept and for how long.

**Updates**, beside **Events**, puts every update fact in one place and keeps
a history of updates on the ATLAS server, so it stays after the device's own logs
are gone:

- The card shows whether an OS update is waiting, how many app installs the
  device still has to do, and how many updates were installed or failed in the
  last 30 days.
- **Details › Now** shows what the device says today: the waiting OS update and
  since when, firmware, security patch, Google Play system update, the OS update
  schedule on the device, when Samsung last checked for an update, Update apps
  now, the last package list and the last update recorded.
- **Details › History**, newest first: time, category (Android OS and security
  patch, Google Play system update, system apps such as Google Play services,
  managed apps, ATLAS apps), name and package, from and to version, result,
  trigger and whether a restart was needed. Search by name or package, and
  filter by category, result and dates. **Download CSV** has every row.

ATLAS records an update when it sees a new version: firmware, security patch,
Google Play system update, the agent and ATAK at each check-in; every other app
by comparing the device's package lists. So a device needs no new agent. ATLAS
asks each device for its package list at a check-in when the last one is more
than 24 hours old (agent 0.82.0 or later). An app's time is its own install time
from the device; anything else has the time of the check-in that showed it. A
failed update comes from **Update apps now** (each app it could not install) and
from **Install waiting OS update now**.

The trigger is **Manual** for an update during **Update apps now** or after
**Install waiting OS update now**, **Scheduled** when the device has an update
window (the policy's app update window, or a daily OS update window), and
**Automatic** for anything else. The first values ATLAS sees from a device are
its starting point, not updates. **Admin › Location › Keep update history for
(days)** (365 by default) and **Ask devices for their app list every (hours)**
(24 by default; 0 turns it off) set how long the history is kept and how often
the list is asked for.

**Diagnostics**, under **Records**:

- **Collect logs** asks the agent for its own log and wakes the device at once.
  Each log has **view** and **download .txt**. ATLAS keeps the last 20 for each
  device.
- **ATAK session logs** are ATAK's own logs, one per session, while **Enable
  automatic error logging** is on in the device's policy. ATLAS keeps the last
  20, for up to 14 days. A log marked **still running** is replaced by the
  whole session once it ends.

**ATLAS plugin** shows whether the ATLAS plugin is running inside ATAK, its
version and ATAK's, and any problem it reports. It also lists ATAK's plugins,
what loads automatically and the TAK servers. **Extract current pref**, under
**ATAK preferences**, takes a copy of ATAK's current settings. ⚠️ The file can
include a certificate password, and each download is recorded in the audit log.

**Device package list** lists every package on the device, system apps
included, with each app's signing certificate (agent 0.133.0 or later). Select
**Device Package List Report** to ask the device for it, then **View / print**
or **Download CSV**. **Apps › System apps** puts every device's list beside what
Google Play offers each model.

**Location history**, under **Location**, shows the device's stored positions
for a date range. **Export all history** downloads every stored point.

## Reports

**Reports** in the menu has fleet-wide views. Each opens on screen and
downloads as CSV:

- **Fleet inventory**
- **Convergence & compliance**
- **Policy deployment**
- **Command history**
- **App inventory**
- **Marketplace selections**

## Signed check-ins

From agent 0.141.0, everything ATLAS tells a device at a check-in comes in one
signed answer: actions (also a wipe), the policy, the check-in interval, the
certificate settings and agent updates. The device checks the signature with
the key it received when it enrolled, and checks that the answer is for this
device and for this check-in. A copy of an earlier answer, or an answer
changed on the way, is refused, and the device does nothing that answer asks.

After its first signed answer, a device accepts only signed answers.

⚠️ **Two things a signed device refuses:**

- **An older ATLAS.** If you go back to an ATLAS from before v2.31.0, its
  answers are not signed, and devices on agent 0.141.0 or later refuse them.
- **An older database.** If you restore ATLAS's database from a backup, a
  device that already has a newer policy version than the backup refuses the
  older version.

In both cases, update ATLAS again or [enroll the device again](#enrolling-a-device-again).

## Common problems

**App settings lost their passwords after a restore.** ATLAS encrypts the
passwords in **App configurations** with `token_vault.key`, in the server's
`pki` folder. Restore that file together with the database. Without it, ATLAS
leaves those settings out, and you must type the passwords again.

**No device can check in, and the server log says "device certificate header
without the device proxy secret".** ATLAS has a device proxy secret
(`TAKMDM_DEVICE_PROXY_SECRET`), but the proxy in front of it does not send it.
InfraTAK sets both together; if you set the secret by hand, remove it from
ATLAS's `.env` and restart ATLAS, or make the proxy send
`X-Infratak-Device-Proxy-Auth` with the same value.

**A device shows "Can't deliver policy".** The device reached ATLAS, but ATLAS
failed to answer its check-in, so the device gets no policy and no actions. It
is an ATLAS error, not the device's: the pill names the type of error, and the
ATLAS server log has the details. It clears by itself at the first check-in
ATLAS answers. You can be alerted when it starts: see [Alerts](/guides/howto/alerts).

**The device shows "check-in response refused".** The device refused an
answer from ATLAS (see [Signed check-ins](#signed-check-ins)), and the reason
follows. The device tries again on its next check-in. If it keeps refusing,
something between the device and ATLAS changes the answers (a proxy that
inspects traffic), or ATLAS was downgraded or restored from a backup.

**A device shows "behind".** On **Manage**, the **Convergence** column is the
policy version the device has applied, then the version ATLAS wants it to
have. **behind** means ATLAS has a newer version than the device has confirmed
applying. The device page says the same at the top. Usually the device is
offline, or applying the policy is failing: check its **Compliance**, or
collect its logs.

**A device shows "No hardware serial".** The device page's **Identity** card
warns when a device is known only by values that change on a factory reset. A
wipe would then enroll it as a new record, and it would lose its policies. The
agent needs the phone-state permission to read the real serial. It grants
itself its permissions at every sync, so installing a current agent and
waiting for one sync fixes it.

**An app says "Waiting for a Google Play build for …".** The app came from
Google Play for **All my models**, and ATLAS has no build for this device's
model yet. ATLAS downloads one by itself soon after the device checks in (it
shows in Apps › Google Play › **Play updates** as **New device model**). If it
keeps waiting, Google Play may not offer the app for that model, or the download
failed; the Play updates list says which, and ATLAS tries again the next day.

**A system app in "System apps kept updated" is not updating.** The device page
says why for each app: the device does not have it, Google Play has no newer
build for its model, the build is signed with another key, or its agent is too
old to report signers (it needs 0.133.0). A device outside the policy's **App
update window** waits for the window.

**An app upload is refused because its signing certificate differs.** The
new file is signed with a different certificate from the version already in
the library. Android would refuse that update on the device, so ATLAS refuses
it at upload, where the reason can be shown.
