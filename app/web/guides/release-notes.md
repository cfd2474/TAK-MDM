# Release notes

Newest first, one section per release. ATLAS — ATAK Tactical Lifecycle & Administration System, by TAK-Solutions LLC.

## v2.48.0 — 2026-12-22

**Before you update:** back up `token_vault.key` (in the server's `pki` folder) together with the database. After this update, do not go back to an older ATLAS version: it would send encrypted text to devices as the password.

- **App configurations can now hold a list.** Some apps take a list in their managed settings, such as the **TAK servers** of ATAKPilot2, where each entry has its own address, login and certificates. In **App Management › App configurations** you can add, change and remove entries. **ATLAS manages this list** decides whether the app gets your entries, clears them, or keeps its own list. Works for every app that declares such a list. The device needs **agent 0.149.0**; until then its page says so, and its other settings still arrive.
- **Passwords in app configurations are encrypted.** This covers passwords, tokens and pasted certificates. The ones you already saved are encrypted when the new version starts. No page shows a saved password again: its box is empty and says **Stored. Leave blank to keep it.** If you change the address of an entry in a list, type its passwords again. Not encrypted: values that contain a device variable, and the passwords in the ATAK settings section.
- **The policy page has a new order:** App Management, ATAK Config, File management, Kiosk, Wallpaper, Knox Configurations, Password, Networks, Network data use management, Restrictions, Web Filtering, Tracking and fencing, Customizations, Compliance. Your saved policies do not change.
- **Agent 0.149.0** is included. If one entry in a list is not valid, the agent sends nothing for that app, the app keeps its last good settings, and the device page shows the reason.
- **Fix:** when Android refused an app's new configuration, for example because it was too large, the agent cleared the old one. It now keeps the old one.
- **Fix:** a yes/no setting with "password" in its name, such as Chrome's PasswordManagerEnabled, is no longer hidden as if it were a password.
- **Fix:** a setting that waited for a newer agent is now sent at the first check-in after the agent updates. Before, it could wait until the next policy change.
- **Guides:** Uploading an app (App settings that are a list; Passwords in app settings); Building a policy (order of the categories); Certificates and troubleshooting (restoring a backup).

## v2.47.1 — 2026-12-22

- **TAKWERX Update all:** each result pill now fits on one line. "Test group first" and the reason a plugin was not imported are shown under the pill.

## v2.47.0 — 2026-12-22

- **Update all on the TAKWERX Plugins tab.** One button imports the newest build of every TAKWERX plugin that is already in your library, for the ATAK version shown: the rows marked **update**. It never adds a plugin that you do not have. Each build is checked like a single import (checksum, same signer), goes to the test group first if one is set, and is written to the audit log. A list under the button shows each plugin and whether it was imported, and why not. Devices whose policy uses **Always the newest build** then install the new builds at their next check-in.
- **Guides:** App sources (Update all).

## v2.46.1 — 2026-12-19

- **Fix: a multi-app kiosk no longer gets tiles for the tools inside ATAK.** ATAK 5.9 carries seven tools of its own (TAK GeoCam, HelmCam, TAK ICU, Image Markup, Network Monitor, Night Vision and Serial Monitor). ATLAS read them as companion apps when an ATAK build was uploaded, so devices on that ATAK installed all seven and each got a kiosk tile in the first free spot. ATAK is not a plugin, and its tools are no longer treated as companions. The next time ATLAS starts, it removes the links it made, and devices stop getting these apps and tiles at their next check-in. The apps stay in the library, so you can still add one to a policy like any other app. Apps already installed stay on the device unless ATAK Core has **Uninstall if withdrawn** on.
- **Guides:** Uploading an app; Kiosk (ATAK and its plugins).

## v2.46.0 — 2026-12-18

- **TAKWERX update checks can import new builds automatically.** Tick **Import new builds automatically** on a TAKWERX update-check alert (Admin › General › Alerts), or click it on an alert you already have. Each newer build the check finds then goes into the library, and devices whose policy uses **Always the newest build** install it silently at their next check-in, kiosks included. It imports only plugins already in your library, only builds the catalog publishes a checksum for, and only from the same signer. If a test group is set (Admin › Google Play), the test group gets the build first. The email says what was imported, and what was not and why; each import is in the audit log. Off unless you turn it on.
- **Why plugin updates from a marketplace inside ATAK stop at "Installing…"** on managed devices, and what to do instead, is now explained in the guides. Android asks a person to allow ATAK to install apps and then to confirm each update, which ATLAS cannot answer for them, and in a kiosk Android blocks that screen completely. Updating plugins through the ATLAS library needs no prompt.
- **Guides:** App sources (Plugin updates on managed devices); Alerts (importing automatically); Kiosk (ATAK and its plugins).

## v2.45.1 — 2026-12-16

- **Updates card:** pressing Enter in the history search box no longer reloads the page.

## v2.45.0 — 2026-12-16

- **Updates card and update history on the device page.** A new **Updates** card shows whether an OS update is waiting, how many app installs the device still has to do, and how many updates were installed or failed in the last 30 days. **Details** shows the device's current update facts (firmware, security patch, Google Play system update, OS update schedule, Samsung's last check, Update apps now, the last package list) and a **history** of every update ATLAS saw: time, category, app, from and to version, result, trigger (manual, scheduled or automatic) and restart. Search by name and filter by category, result and dates; **Download CSV** has every row.
- The history is kept on the ATLAS server, 365 days by default (**Admin › Location › Keep update history for**). No new agent is needed: ATLAS records new versions it sees at check-ins and in the device's package lists. To fill the history, ATLAS now asks each device for its package list once a day (**Admin › Location › Ask devices for their app list every**, 0 turns it off).
- **Guides:** Certificates and troubleshooting (Updates).

## v2.44.0 — 2026-12-16

- **Update apps now and Install waiting OS update now for many devices.** Select devices on the fleet page or a group page and run **Update apps now**, **Update apps now, then restart** or **Install waiting OS update now**. Each device does the same as with the button on its own page: no policy changes, a held build stays held and a pinned build stays pinned. A device whose agent is too old is skipped and says which agent it needs. On the run's page, **Results on the device page** opens each device's own update result.
- **Guides:** Device actions on many devices; Building a policy (app update window); Certificates and troubleshooting (Update apps now).

## v2.43.5 — 2026-12-16

- **Agent 0.148.2.**
- **A kiosk with the lock screen blocked no longer shows the lock screen after a restart.** On some Samsung devices, the swipe lock screen came back after a restart, although the kiosk policy blocks it. Setting the lock screen to Available and then Blocked again removed it. Now the agent finds this after a restart and at each check-in, also with no network, and makes Android remove the lock screen again. A PIN, pattern or password lock screen is not changed.
- **Guides:** Kiosk (Lock screen).

## v2.43.4 — 2026-12-16

- **Agent 0.148.1.**
- **A kiosk no longer stays blank after a firmware update.** On a Samsung device, after an OS update and restart, the kiosk could be locked but show only the wallpaper, with no ATLAS launcher and no way out. Starting and ending kiosk maintenance repaired it. Now, on the first restart after a firmware update, the agent opens the kiosk again from the start, also with no network. The screen flashes once. Normal restarts still lock at once, with no flash.
- **Guides:** Kiosk (after a firmware update).

## v2.43.3 — 2026-12-16

- **Guides:** Configure ATAK and connect to TAK Servers. The device page section now says that a failed enrollment is also retried when the extra enrollment roots change. No change to ATLAS itself.

## v2.43.2 — 2026-12-16

- **ATLAS plugin 1.8.1** for ATAK 5.6, 5.7, 5.8 and 5.9.
- **A failed enrollment now retries at once when you add extra enrollment roots.** With plugin 1.8.0, ATLAS sent the new roots, but the plugin waited until ATAK restarted before it tried again.
- **Guides:** Configure ATAK and connect to TAK Servers (when a failed enrollment is retried).

## v2.43.1 — 2026-12-15

- **Adding extra enrollment roots now retries a failed enrollment.** Before, ATLAS waited for a new login after a failure, so a device that failed because ATAK did not trust the server stayed failed after you added the root. Connections without extra roots are not affected.
- Tested on a Samsung XCover6 Pro with release ATAK 5.8 and the signed ATLAS plugin 1.8.0.
- **Guides:** Configure ATAK and connect to TAK Servers (when a failed enrollment is retried).

## v2.43.0 — 2026-12-15

- **ATLAS plugin 1.8.0**, now also built for **ATAK 5.9**.
- **Extra enrollment roots for a TAK Server connection.** ATAK's enrollment trusts only the root certificates built into ATAK, not the device's own list. A server whose enrollment certificate comes from a newer public root (for example DigiCert TLS RSA4096 Root G5) or from your own CA failed with *"The TAK Server's identity could not be verified"*. In an **Enroll for a certificate** connection, you can now paste up to 5 root certificates (PEM) in **Extra enrollment roots**. The plugin trusts them only while that server enrolls, re-enrolls or renews, and removes them after. Needs ATLAS plugin 1.8.0; the device page warns when a device's plugin is older.
- **Guides:** Configure ATAK and connect to TAK Servers (Extra enrollment roots).

## v2.42.0 — 2026-12-15

- **Agent 0.148.0.**
- **Why a Samsung device does not update by itself.** On Samsung, the OS update schedule only *installs* an update that Samsung has already downloaded. Samsung downloads by itself only when **Download OS updates automatically** (Knox Configurations) is on. The policy editor and the guide now say so. If an update was already waiting, restart the device once after you turn it on.
- **More about OS updates on the device page** (agent 0.148.0 or later): the schedule the device has now, its firmware and security patch, whether the waiting update is a security patch, and when Samsung last checked for an update. The page warns when a Samsung device has a schedule but automatic download is off.
- **New device action: Install waiting OS update now.** The device sets its schedule to automatic, so Android installs an update that is already downloaded at once and restarts. The policy's own schedule comes back when the update has installed, or after 24 hours. It cannot make Samsung download an update. Needs ATLAS as Device Owner.
- **Guides:** Building a policy (OS update schedule: Samsung, and Install waiting OS update now).

## v2.41.1 — 2026-12-14

- **Agent 0.147.1.**
- **Managed Wi-Fi can no longer cut a device off from ATLAS.** In v2.41.0, a user could still forget a policy network, and with **Users may join other Wi-Fi networks** off, the device could not add it again. Now:
  - If a policy network is removed from the device, ATLAS saves it again at once, also when the device has no connection to ATLAS.
  - **Users may join other Wi-Fi networks** is not applied while a policy network is missing from the device. The device page says so.
  - Android protects only networks that ATLAS itself saved. When one of the three Wi-Fi switches is off, ATLAS now saves each policy network again as its own, once, for example the network the device was enrolled on. The device drops off Wi-Fi for a few seconds, one time. After that, the user cannot forget or share the network.
- **Guides:** Building a policy (Networks: protect managed Wi-Fi).

## v2.41.0 — 2026-12-11

- **Agent 0.147.0.**
- **Protect managed Wi-Fi.** The Networks policy has three new switches. Left unset, nothing changes. Each works alone, also without a kiosk, and when one policy turns a switch off, off wins.
  - **Users may change or forget the networks above:** off, only ATLAS can edit or remove the policy's networks (Android 11 or later).
  - **Users may join other Wi-Fi networks:** off, the device joins only the policy's networks and the allowed Wi-Fi names, and the user cannot add a network (Android 13 or later).
  - **Users may share the networks above:** off, the user cannot share the policy's networks, for example as a QR code (Android 13 or later).
  - Turn a switch back on and ATLAS removes the rule it set. No setting in Android stops a user from disconnecting by hand; the device joins again by itself.
- **A Wi-Fi allowlist never cuts a device off.** ATLAS does not apply a list of allowed Wi-Fi names that leaves out the network the device is on now, because the device would lose its connection to ATLAS. The device page shows a warning instead. This also applies to the existing **Allowed Wi-Fi networks** list.
- **Guides:** Building a policy (Networks: protect managed Wi-Fi).

## v2.40.0 — 2026-12-11

- **Agent 0.146.0 and ATLAS launcher 0.22.0.**
- **The kiosk is locked from the first moment after a restart.** A multi-app or website kiosk now locks as soon as the ATLAS home screen shows after a restart, also with no network. Before, it stayed open until ATLAS itself had started, which on some devices took 20 seconds or more. Kiosk maintenance and an exit at the device still keep it open, and **Relaunch the kiosk app after a reboot** still waits as set. A single-app kiosk locks when ATLAS starts, as before.
- **Check in now on many devices shows who checked in.** The result page compares each device's last check-in with the time you asked: **checked in** with the time, **waiting**, or **expired** after an hour, which you can retry.
- **Guides:** Kiosk mode (Relaunch the kiosk app after a reboot); Device actions on many devices (Checked in).

## v2.39.0 — 2026-12-11

- **Agent 0.145.0.**
- **Update apps now, on one device.** A new button on the device page installs the device's waiting app updates at once. For two hours, the device does not wait for its app update window, and it does not wait out the days of a staged release. A build you held stays held, a pinned build stays pinned, and no policy changes. ATLAS first asks the device for a new list of its apps, so a system app update can come in the same request. Needs agent 0.145.0; with an older agent the button is off and says so.
- **Restart when done.** Tick it to restart the device after the request installed an update. The device restarts only after it has told ATLAS that it finished, and only within the two hours. If nothing was installed, it does not restart.
- **The device page shows the progress.** A new **Update now** card shows when you asked, whether it is waiting, installing, finished, finished and restarted, or out of time, and the state of each app: installed, up to date, pinned, waiting or failed.
- **Start after restart: open an app after every restart.** Each app timing row has a new **Open** choice. **Only if needed** (the default) works as before: ATLAS leaves an app alone when Android starts it by itself. **Always after a restart** opens the app after every restart, for apps whose own start after a restart is not enough.
- **The device page shows what Start after restart did.** A new **Start after restart** table lists each app, the last restart, what ATLAS did (opened, left alone, not installed, could not open) and why. Needs agent 0.145.0.
- **Guides:** Build a policy (App updates; Start apps after a restart); Certificates and troubleshooting (Update apps now).

## v2.38.1 — 2026-12-10

- **The Remote Assist app must be signed by the EUD Remote Assist release key.** ATLAS now checks this for every build it takes from the Remote Assist server, the first one included. Before, the first build set the key that later builds had to match. Nothing changes for a library that already holds the real app.
- **Guides:** Remote assist (The app comes from Remote Assist).

## v2.38.0 — 2026-12-10

- **The Remote Assist app comes from the Remote Assist server.** While ATLAS is connected to EUD Remote Assist, it takes the Remote Assist app from that server into the library. You no longer upload it. ATLAS checks at start, every 15 minutes, and as soon as you save a policy that names the app. When the server has a newer build, ATLAS imports it.
- **New policy rows for Remote Assist start on "Always the newest build",** so devices get each new build without a policy edit. A row that names one build stays on it.
- **Checked before it is kept.** ATLAS downloads only from the Remote Assist address it is set with. It refuses a file that does not match the SHA-256 the server publishes, is not the Remote Assist app, or is signed by a different key than the builds before it.
- **Apps → Local apps has a Remote Assist panel:** the build in the library, the last check (and why it failed, if it did), and **Get from Remote Assist** to check now. A failed import is written to the Audit log once, not on every check.
- The app still updates itself from the Remote Assist server too. A device that updates itself first shows a warning about a newer build until ATLAS imports the same build. That is not a fault.
- **Guides:** Remote assist (The app comes from Remote Assist).

## v2.37.0 — 2026-12-10

- **Agent 0.144.0.**
- **While kiosk is paused, the device's own home screen comes back.** During kiosk maintenance, and after an exit with the passcode, the Home button now opens the launcher the device had before kiosk (for example One UI Home), not the ATLAS launcher. When kiosk locks again, the ATLAS launcher is the home screen again. There is nothing to set.
- **Return to kiosk from the device.** While kiosk is paused, a notification, "Kiosk mode is paused", has a **Return to kiosk** button. One tap locks the device into its kiosk at once, with no passcode, no restart and no connection to ATLAS. It ends maintenance early. The notification goes away when kiosk locks again.
- **The device page shows it.** The Kiosk maintenance card shows when someone last returned to kiosk on the device, and the device's events list it as **Returned to kiosk on the device**. A policy can turn that event off under Events not kept.
- **Guides:** Kiosk mode (While kiosk is paused).

## v2.36.0 — 2026-12-10

- **Agent 0.143.1.**
- **Fix: enroll over USB on some tablets.** On some devices (seen on a Samsung tablet, SM-X520, with Android 17), the last adb command answered `device_owner_starting` every time, and the device never got its server. The agent now waits for Android to finish making it Device Owner. A device that is stuck like this needs a factory reset; then enroll it again with this agent.
- **Android 10 devices can now enroll.** ATLAS used to need Android 11. The agent, the launcher, the call filter and app shortcuts now install on Android 10.
- **On Android 10, enroll over USB where you can.** A device enrolled with adb works like any other. A device enrolled with the QR works too, but Android 10 does not let that agent use shared storage or location in the background: it cannot deploy files, and it reports its location only while it is open. The agent says so on the device. Apps the agent installs are not affected.
- **What Android 10 cannot do:** the device policy settings that need Android 11 (protection from force stop and clear data, and turning location on remotely) are skipped on Android 10, with a note in the device's log.
- **Agent updates go only to devices that can run them.** ATLAS no longer offers an agent build to a device whose Android version or processor that build does not support.
- **Guides:** Enroll a device; Migrating from another MDM.

## v2.35.1 — 2026-12-10

- **Enroll over USB: download and check the agent first.** The adb box under each QR now starts with a command that downloads the agent from this server, and shows the SHA-256 the file must have, with the command to check it on Windows, macOS and Linux. Check it before you install: a QR makes Android check who signed the agent, but adb does not, and the agent gets full control of the device and the enrollment secret. If the values differ, stop.
- **Guides:** Enroll a device (Enroll over USB).

## v2.35.0 — 2026-12-10

- **Agent 0.142.0.**
- **Enroll a device over USB with adb.** Under every enrollment QR there is now a folded box, **Enroll over USB (adb)**, with three commands and a Copy button for each: install the agent, make it Device Owner, and give it the server and the enrollment secret. Use it for a device that cannot scan a QR. It works only on a device that was never set up and has no accounts, and only within 60 minutes of becoming Device Owner. The commands carry the same secret and limits as the QR, so keep them as safe as the QR. If the last command answers `device_owner_starting`, wait a few seconds and run it again.
- **Guides:** Enroll a device (Enroll over USB).

## v2.34.0 — 2026-12-10

- **Remote assist from ATLAS.** With EUD Remote Assist 3.5.0 or later connected, a device's page has a **Remote assist** box. It shows whether the device is connected to Remote Assist, and **Open remote assist** opens the device's screen in a new tab, with touch control. Only administrators with Device actions permission see it, and only for devices they manage. Each session is in the audit log with your name.
- **ATLAS sets up the Remote Assist app for you.** In a policy's **App configurations**, pick EUD Remote Assist and ATLAS fills in the server address, the enrollment token and the device's ATLAS ID. ATLAS gets the token from Remote Assist and keeps it up to date. Two new device variables: `${remote_assist.device_url}` and `${remote_assist.enrollment_token}`.
- **Off until it is set.** It needs `TAKMDM_REMOTE_ASSIST_URL` and `TAKMDM_REMOTE_ASSIST_SECRET` in ATLAS, and the same secret in Remote Assist's `ATLAS_TENANTS`. Nothing changes with this update until both are set.
- **Guides:** Remote assist (new).

## v2.33.0 — 2026-12-09

- **Security: ATLAS can check that the device proxy sent a device's certificate.** With the new setting `TAKMDM_DEVICE_PROXY_SECRET`, ATLAS accepts a device certificate only when the proxy also sends that secret. Then a program that reaches ATLAS directly cannot pose as a device. The setting is off until it is set, so nothing changes with this update. InfraTAK will set it once its device proxy sends the secret; we asked the InfraTAK team for that change. Until then, ATLAS on InfraTAK writes a warning in its log at start.
- **Guides:** Device certificates, recovery and troubleshooting.

## v2.32.0 — 2026-12-09

- **See when ATLAS cannot answer a device.** When ATLAS fails while it answers a device's check-in, the device page and the Fleet list now show **Can't deliver policy**, with the time it started and the type of error. Before, the device only looked online while it got no policy and no actions. It clears by itself at the next check-in ATLAS answers.
- **New alert event:** "ATLAS failed to answer a device's check-in". It is raised once when it starts, and the device's timeline has an entry.
- **Guides:** Alerts, Device certificates, recovery and troubleshooting.

## v2.31.0 — 2026-12-09

- **Agent 0.141.0.**
- **Signed check-ins.** Everything ATLAS tells a device at a check-in now comes in one signed answer: actions (also a wipe), the policy, the check-in interval, the certificate settings and agent updates. Before, only the policy was signed. The device refuses an answer that was changed on the way, a copy of an earlier answer, or an answer for another device, and then does nothing that answer asks. After its first signed answer, a device accepts only signed answers. Older agents keep working as before.
- ⚠️ **Do not go back to an older ATLAS, and do not restore an older database,** after devices have agent 0.141.0. They refuse unsigned answers and older policy versions. To fix it, update ATLAS again or enroll the device again. See Device certificates, recovery and troubleshooting → Signed check-ins.
- **A device never runs the same action twice**, also when ATLAS sends it again. An action that a restart stopped is reported **Failed: interrupted**, so you can retry it. Before, the device stayed silent and the action showed "exceeded max attempts".
- **A damaged policy copy on a device is repaired by itself.** The device reports a fingerprint of the policy it holds, and ATLAS sends the policy again when it does not match.
- **Guides:** Device certificates, recovery and troubleshooting (Signed check-ins), Device actions on many devices (Interrupted).

## v2.30.2 — 2026-12-08

- **A device stays "online" when ATLAS fails during its check-in.** Before, a server error while ATLAS prepared the device's policy undid the whole check-in, also the time, so the device looked offline although it had reached ATLAS. Now the time is kept, and the error is in the server log.
- **A bad policy version from a device is refused cleanly.** A device that sends a version number out of range gets a clear error instead of causing a server error. A device can no longer report a version that ATLAS never sent.
- **A policy can never hold a value that cannot be signed.** Every decimal field has limits, and the signer refuses "not a number" and infinity.
- **Standalone install:** the agent package name and device admin receiver set in `.env` now reach ATLAS. They are only for a build of the agent under another package.

## v2.30.1 — 2026-12-08

- **Security fix for the standalone install** (ATLAS run with its own nginx, without InfraTAK). The console could pass a device certificate that a user typed into a request header on to ATLAS, so a console user could act as an enrolled device. The console now drops that header. InfraTAK installs were not affected: their console does not serve the device paths.

## v2.30.0 — 2026-12-08

- **Agent 0.140.0.**
- **See the sound mode and Do Not Disturb on the device page.** The Volume block now shows the sound mode (normal, vibrate or silent) and Do Not Disturb (off, priority only, alarms only or total silence). When Do Not Disturb is on, the page says so, and that ATLAS cannot turn it off on Android 15 and later.
- **Why a stream is silent.** Each volume row says **muted** when Android silences that stream, and why: Do Not Disturb, or vibrate or silent mode.
- **The Accessibility volume**, read only. On most devices it follows Media.
- **Samsung Knox: hide the Do Not Disturb tile.** Knox → **Sounds and vibration → Do Not Disturb tile in the quick panel**: *Hidden* removes that tile from the quick panel. Removing the setting puts back the tiles the device had, but only if ATLAS changed them. Settings and schedules can still turn Do Not Disturb on. ⚠️ Test it on one device of each model first: Samsung does not say whether other tiles can disappear with it.
- **Guides:** Building a policy (Volume, Knox sounds and vibration).

## v2.29.0 — 2026-12-07

- **Agent 0.139.0 and ATLAS launcher 0.20.0.**
- **A multi-app or website kiosk locks again after a restart, also with no network.** Before, only a single-app kiosk did; the others stayed unlocked until the device reached ATLAS.
- **The kiosk locks when the wait after a restart ends.** With **Relaunch the kiosk app after a reboot**, nothing locked the device when the wait ended until its next check-in. Now it locks on time, also with no network.
- **Choose where the exit taps work.** **Where the exit taps work**: All apps (as before), Home screen (ATLAS launcher), ATLAS console, or ATLAS Settings. The corner no longer covers buttons in your apps unless you choose All apps.
- **Reboot and tap to exit** is now followed: off, the corner does nothing in the wait after a restart.
- **Kiosk maintenance on one device.** On the device page, start 5, 15, 30 or 60 minutes out of the kiosk, or end it. Policies and groups do not change, and check-ins do not lock it meanwhile. When the time ends it locks again by itself, also offline and after a restart. The page shows the state, the time left and the request's result; starts and ends are in the audit log.
- **More volume streams, and how each is kept.** Restrictions → Volume now also has Notifications, System sounds, Voice calls and Dial pad tones. For each: **Set** (the user may change it after), **At least** (a lower level is put back) or **Hold** (any change is put back). Ringer, Notifications and System sounds must have the same level, because many devices link them.
- **See each stream's volume on the device page**: the level now, what the policy asks, and whether it is applied.
- **Guides:** Kiosk (exit location, maintenance, no way out at the device), Building a policy (Volume).

## v2.28.0 — 2026-12-07

- **A group of every device.** A super admin can now set a device group to **Every device, except those excluded**. Every device is in it at once, and every device that enrolls or is added later joins by itself. Use it for the policies every device should have.
- **Exclude a device** by unticking it in the group's member list. It stays out through check-ins and ATLAS updates until you tick it again. The group's page lists the excluded devices, and the device's page says it is excluded.
- The devices stay in their other groups too. On a device's page, the group is marked **every device**.
- **Standard admins:** only a super admin can make a group hold every device. When you choose groups for a standard admin, a group of every device is marked: it gives the whole fleet.
- **Guides:** Policy stacking describes the group of every device; Administrators has the warning.

## v2.27.0 — 2026-12-07

- **Run an action on many devices at once.** On the fleet page, tick devices (or tick the header box for every device the filter shows) and choose an action: Check in now, Play sound, Lock screen, Locate, Restart, and with Samsung Knox also Restart app, Re-enable after wrong passwords and Power off. Restart, Lock screen and Power off ask first, with the number of devices.
- **The same from a group's page.** **Device actions** lists the group's members to select and act on. The confirmation names the group.
- **The selection stays** when you refresh the page, change the filter or run an action, so you can run the next action on the same devices.
- **Every device's result on one page.** Each run shows each device as waiting, done, failed (with the device's reason), expired or skipped. **Retry** sends again only to the devices that failed or expired. Devices that are not enrolled yet, or retired, are skipped. Each run is in the audit log.
- **Export many devices.** **Export selected** downloads the device reports, or the policy config, of up to 200 devices in one ZIP.
- **A button on the page of a device that has not enrolled yet** now says why nothing was sent, instead of showing an error page.
- **Guides:** new guide, Device actions on many devices.

## v2.26.5 — 2026-12-07

- **A policy left open in the editor saves.** Before, opening any other console page, even in another tab, could make the editor's next save fail with "The server refused the save", and saving again failed each time. Now all your console tabs share one security token.
- **If a save is refused because its security token is out of date**, the editor now gets a new token and saves again by itself. Nothing you entered is lost. If that save is also refused, the editor says the token is the problem, instead of "correct it and save again".
- The security check itself is unchanged.
- **Guides:** the FAQ says how long you can leave a policy open.

## v2.26.4 — 2026-12-03

- **Add a plugin's companion app to a multi-app kiosk without its plugin.** A companion app that comes inside a plugin (Mesh Relay's push-to-talk app, for example) is now in the kiosk's **Other apps** list when the plugin is not in the same policy. Before, it was not offered anywhere unless you also chose the plugin in that policy.
- When you choose the plugin in the same policy, the companion keeps its own tile under **ATAK and plugins**, as before. It is never listed twice.
- **Guides:** Kiosk describes the companion app in Other apps.

## v2.26.3 — 2026-11-30

- **See a Wi-Fi password while you edit it.** In the **Networks** policy, each Wi-Fi network's password now has a **Show** button, so you can check what you typed. **Hide** covers it again. It works on saved networks and on networks you add. The Versions list and the device page still show the password as ••••.
- **Guides:** Building a policy describes the Wi-Fi networks list.

## v2.26.2 — 2026-11-30

- **The Knox key's expiry, exactly.** The dashboard's **Knox key** tile and **Admin › Samsung Knox** now say **expires** with the exact date for the key that ships with ATLAS. **Expires about** stays only for a key of your own, where ATLAS can only estimate the date.
- **If you entered the ATLAS key yourself** before ATLAS shipped with it, ATLAS now treats it as the ATLAS key: it shows the exact date, and it warns you before the key expires.
- **Expiry details in Admin › Samsung Knox.** A new **Expires** line under **Current key** gives the date and the days left. For a key of your own, it gives the estimate and what it is based on.
- **What to do about a license failure.** When Samsung's answer is about the key itself (refused, terminated, expired or out of seats), the device page now says what to do: update ATLAS when you use the ATLAS key, or check your key with Samsung or select **Use the ATLAS key** when you use your own.
- **Agent 0.137.1:** its Knox license messages no longer tell you to go to Samsung's Knox Admin Portal. They state what Samsung said, and the device page gives the advice.
- **Guides:** Building a policy and the FAQ describe the expiry line and the advice.
- Devices take agent 0.137.1 through the usual agent update. It changes message text only.

## v2.26.1 — 2026-11-30

- **A refused Knox key no longer needs a step from you.** When Samsung refuses your own key (codes 201, 204, 206 or 208, for example a key that is not associated with the ATLAS agent) and no device is active on it, ATLAS moves to the key that ships with it by itself. **Admin › Samsung Knox** says when it did so and why. It waits one hour after you save a key, and it never replaces a key that is active on a device. A working key of your own stays until you select **Use the ATLAS key**.
- **Guides:** two new FAQ entries, "How do I move from my own Knox key to the ATLAS key?" and "When does the ATLAS Knox key expire, and what do I do then?". Building a policy and the Dashboard guide now describe the **Expires soon** and **Expired** key states, and no longer describe Knox switched on without a key, which cannot happen now that ATLAS ships with one.
- The move to the ATLAS key is tested: our Samsung devices moved from a development key to the ATLAS key.
- No agent update is needed.

## v2.26.0 — 2026-11-30

- **ATLAS now ships with a Samsung Knox license key.** You no longer need a key of your own: switch **Enable KNOX** on in **Admin › Samsung Knox**, and Samsung devices activate the key that ships with ATLAS. Samsung activates a key only for an app that is associated with it, so a key that you generate in the Knox Admin Portal is refused with error 208. The key that ships with ATLAS is associated with the ATLAS agent.
- **If you already entered your own key, nothing changes.** Your key stays in use. **Admin › Samsung Knox** says which key is in use, and a new **Use the ATLAS key** button drops your key: each device activates the ATLAS key, then removes yours. Use it if your devices show **Failed** with code 208.
- **If Knox is on with no key,** devices activate the ATLAS key at their next check-in.
- **Key expiry.** The key that ships with this release expires on 2028-11-10. From 90 days before that date, the dashboard's **Knox key** tile and **Admin › Samsung Knox** turn amber and ask you to update ATLAS; a newer release will have a renewed key. After the date they turn red.
- **Guides:** Building a policy and the FAQ describe this, with a new FAQ entry for "Failed, code 208".
- No agent update is needed.

## v2.25.2 — 2026-11-30

- **Guides:** a new FAQ entry on limiting battery charging (80% or 85%): what Samsung's Knox Service Plugin can do, why ATLAS cannot set it yet, and how to find devices that are always on a charger.
- No agent update is needed.

## v2.25.1 — 2026-11-30

- **Fix: "On the charger" for devices with a full battery.** A device plugged in at 100% reports that it is not charging, so always-plugged devices were counted as on the charger only part of the time. ATLAS now counts the time a charger is connected.
- No agent update is needed.

## v2.25.0 — 2026-11-30

- **Health across the fleet.** **Manage › Devices** has a new **Health** filter: restarted more than 3 times in 24 h, battery 45 °C or hotter, battery health not good, on the charger 90% of the last 7 days, weak Wi-Fi (below -75 dBm) and less than 10% storage free. The dashboard counts the devices seen in the last 24 hours in each.
- **Charts on the Health card.** **Details** now draws the battery level, the battery temperature and the Wi-Fi signal over the kept history. Where readings are missing, the line breaks instead of being drawn across.
- **Alerts on device health.** Custom alert rules can ask about battery temperature and health, Wi-Fi signal, storage free, restarts in the last 24 hours, the time on the charger, and blocked site lookups in the last 24 hours.
- No agent update is needed; devices need agent 0.136.0 or later for health, and 0.137.0 for restarts.

## v2.24.0 — 2026-11-30

- **Device events.** A new **Events** card on each device page lists what happened on the device: restarts (with how long it had been up, how long it was off and whether it shut down cleanly), shutdowns, the ATLAS agent stopping (and why: a crash, not responding, Android needing the memory), the charger connected or removed, battery low or hot, and the network lost and back. ATLAS adds its own events when they change: a policy that could not be applied, a kiosk found unlocked, an agent fault and a compliance change. The card counts the last 24 hours; **Details** has the newest 500, with a CSV. A device that was offline sends its events when it is back.
- **Restrictions › Device events.** Per policy: how long to keep events (the longest wins), the lowest severity kept, kinds not kept (for example charger events on docked kiosks), and **Security logging**, which has Android record every start and shutdown even when the agent was not running, with the verified boot state.
- **Admin › Location › Keep device events for (days)** sets the default (30 days).
- The Health card no longer shows "0 charge cycles" for devices that do not count them, and durations read "1 h" instead of "1 h 0 min".
- This release includes agent 0.137.0. A device needs it to report events; the events ATLAS makes itself work with any agent.

## v2.23.0 — 2026-11-29

- **Device health on the device page.** A new **Health** card, beside Device info, shows how each device is doing as of its last check-in: battery health, temperature, power source (battery, AC, USB, wireless or dock), voltage and charge cycles (Android 14 and later); the Wi-Fi network, its signal, speed and band; each SIM's signal; free storage and memory; and the time since the last restart. Values that need a look show in amber or red: a battery that is not Good or is at 45 °C or more, weak Wi-Fi, one signal bar or none, or less than 10% storage free.
- **Health history.** **Details** on the card lists one reading every 15 minutes at most, with a CSV. **Admin › Location › Keep device health history for (days)** sets how long they are kept (30 days by default).
- This release includes agent 0.136.0. A device needs it to report its health; older agents show no Health card.

## v2.22.5 — 2026-11-29

- **Guides:** App sources, Building a policy and a new FAQ entry now say that **Keep Google Play services updated by ATLAS** and **Keep these system apps updated by ATLAS** add the apps to the library by themselves, for each device model, and what they need to do so.
- No agent update is needed.

## v2.22.4 — 2026-11-29

- **Steadier under load.** The last pages that could hold up the whole console while they waited for the database (importing a device list or a policy file, making a boot animation, building a data package, restarting an app on a device) no longer can. A Google Play download no longer keeps a database connection busy for the minutes it takes.
- Reloading the device-list import preview now goes back to the device list instead of showing an error.
- No agent update is needed.

## v2.22.3 — 2026-11-29

- **The Play updates list sorts.** Click **App**, **Model** or **Status** to sort by that column, and again to reverse it. It is sorted by status by default: downloading, adding to the library, queued, waiting, then done, Play serves older, up to date and not offered. The order holds while the list updates itself.
- No agent update is needed.

## v2.22.2 — 2026-11-29

- **Stop updates.** The **Play updates** list on the Apps page has a **Stop updates** button while an update runs. It ends the update at once, so you can start a new one. Apps already added stay in the library; a download under way finishes in the background and is not added. The audit log records who stopped it.
- **Faster Update All Play Apps: fewer Flagship downloads.** The Flagship is now downloaded only when one of your models gets a newer build than the Flagship has. Before, any model that needed a download was enough, even when that download turned out to be a build the library already had, which cost a whole extra download (for example 263 MB for WebView).
- Guides: App sources › Update All Play Apps explains Stop updates, and why a model new to your fleet downloads each app once.
- No agent update is needed.

## v2.22.1 — 2026-11-29

- **Fix: the console could stop answering (504) on a busy box until ATLAS was restarted.** When the database connections ran out for a moment, for example on a box with many devices during **Update All Play Apps**, the devices' waiting check-ins could block the whole server, so the connections were never given back. They no longer can, and ATLAS now keeps twice as many database connections (30).
- No agent update is needed.

## v2.22.0 — 2026-11-29

- **Find devices that are behind on updates.** **Manage › Devices** has a new **Updates** filter: an OS update waiting (also 7+ and 30+ days), and a Google Play system update 3+ or 6+ months old.
- **Two new compliance rules**, under **Device**: **Maximum days an OS update may wait** and **Maximum Google Play system update age**. A device that has not reported the fact shows "not reported", which never makes it non-compliant by itself. Android knows of a waiting OS update only when the device's own updater reports it, and we have not yet seen a Samsung device do so.
- **Disable Play Store** now says that it also stops Google Play system updates.
- Guides: Compliance (the new rules and the filter), Building a policy (Disable Play Store) and a new FAQ entry.
- No agent update is needed.

## v2.21.2 — 2026-11-29

- **Apps started after a restart open on time when their waits differ.** When one app was still in front as the next app's wait ended, the next app opened up to 15 seconds late; it now opens as soon as the first app's time in front is over.
- **An app set to stay on the screen now always opens last.** It also waits until the other apps' waits have ended, so an app with a longer wait can no longer open over it.
- This release includes agent 0.135.2.

## v2.21.1 — 2026-11-29

- **The wait before an app starts after a restart is now exact.** A device opened the app up to 15 seconds after its wait; it now opens it on the second. This applies to **Wait before starting them** and to the **Wait** in **Timing for each app**.
- **Guides:** Building a policy › Start apps after a restart now says that the timing is used only for an app ATLAS has to open (an app that starts itself is left alone), and that a swipe lock screen can cover the app. The FAQ entry says what to try when the timing is not used.
- This release includes agent 0.135.1. Tested on a Galaxy Tab S10 FE: two apps opened in the right order, each in front for its time, and the app set to stay on the screen stayed.

## v2.21.0 — 2026-11-29

- **Timing for each app started after a restart.** Under **App Management › Start after restart**, the new **Timing for each app** gives one app its own **Wait** after the unlock, an **In front** time (how long its screen stays open, up to 5 minutes, instead of about half a second) and **Return to the home screen** (Yes or No). Use it for an app, such as a phone (SIP) app, that works only after it was on the screen for a while. A row also adds the app to the list. Apps that stay on the screen open after the others.
- This release includes agent 0.135.0. A device needs it for the new timing; an older agent still starts the app, with the default timing.

## v2.20.1 — 2026-11-29

- **Guides for restarts:** a new FAQ entry "Can devices restart on a schedule?", the Restart button in the device page's tools (Troubleshooting) and in the Device actions permission (Administrators).
- No agent update is needed.

## v2.20.0 — 2026-11-29

- **Restart a device from its page.** The new **Restart** button restarts the device within a minute, or after a phone call ends.
- **Scheduled restarts in a policy.** Under **Restrictions › OS updates**, tick the **Scheduled restart days** and set **Scheduled restart from** and the **Restart window** (default 60 minutes, device time). Each device restarts once on those days at its own moment inside the window, so a fleet does not restart all at once. A device on a phone call tries again later in the window. The device does this by itself, so it restarts on time even without a connection to ATLAS. A restart also installs a waiting Google Play system update. The device page shows the schedule and the last scheduled restart.
- This release includes agent 0.134.0. A device needs it for scheduled restarts; the Restart button works with older agents too.

## v2.19.2 — 2026-11-29

- **Guides brought up to date** with the Google Play and app update changes since v2.13.0: Building a policy (a new "App updates" section), Uploading an app ("Always the newest build" with Google Play builds, the test group and the update window), Kiosk, Alerts, Troubleshooting ("Waiting for a Google Play build", system apps that are not updating, signers in the package list) and two new FAQ entries (system apps, automatic updates).
- No agent update is needed.

## v2.19.1 — 2026-11-29

- **A newly chosen system app is updated at once.** After you add an app to **Keep these system apps updated by ATLAS**, ATLAS now checks it at its next background check (within minutes), not up to a day later when Apps › System apps had checked Google Play recently.
- No agent update is needed.

## v2.19.0 — 2026-11-29

- **Keep system apps updated by ATLAS.** In a policy's **App Management** section, list the system apps to keep updated, or press **Google core** (WebView, Chrome, Speech Services, Android System Intelligence, Gmail, Maps, YouTube). Once a day ATLAS checks Google Play for each device model, downloads a newer build as that model, and installs it with no prompt. A device gets an app only when it already has it, the build is newer and made for its model, and it is signed like the device's own copy. The device page says, for each app, whether it is current, updating, or why not. Tested on a Galaxy Tab S10 FE with WebView and Samsung's My Files.
- **The agent's "last sync" counts live.** On the device's ATLAS screen, "just now / 2 min ago" now updates while the screen is open, and the time itself is current.
- Device package lists now include each app's signing certificate.
- This release includes agent 0.133.0. A device needs it for system app updates and the live count.

## v2.18.0 — 2026-11-29

- **A report of outdated system apps.** The new **Apps › System apps** tab shows which apps that came with your devices are older than what Google Play offers each device's model. Press **Refresh device lists**, then **Check Google Play**. Each app is behind, current or ahead; open one to see which devices are behind and the version each has. Apps Google Play does not offer (most of Samsung's own apps) are counted apart. **Download CSV** gives every system app on every device. The report changes nothing on a device.
- No agent update is needed.

## v2.17.0 — 2026-11-28

- **Automatic Play updates.** Under **Admin › Google Play › Automatic Play updates**, tick **Update automatically** and choose every how many days and at what time. ATLAS then runs **Update All Play Apps** by itself. The Apps page shows when it runs next.
- **A test group first.** In the same panel, choose a **Test group** and after how many days everyone else gets a new build (default 3). When Update All adds a newer build, the test group's devices on **Always the newest build** get it at once and the others after the days. In the library such a build shows **Testing until** a date, with **Release now** and **Hold**. Pins, uploads and a new device model's own build are never held back. With no test group, nothing changes.
- **An app update window in the policy.** In **App Management**, **App update window starts** and **ends** set the hours (device time) when a device may update apps it already has; outside them it waits. A first install always goes at once.
- This release includes agent 0.132.0. A device needs it for the app update window.

## v2.16.1 — 2026-11-28

- **"Play serves older" in the Play updates list.** When Google Play gives a model the same older version than your library has on two checks in a row, the row now says so, with both versions. During a staged rollout Play's answer can change from one check to the next, and a stopped release goes back to an older version, so ATLAS keeps the newer build and never moves a device back by itself. To follow Play, remove the newer build or pin the older one.
- **A device's Google Play services version updates on the device page at once.** After an update, the device page showed "updating" until the agent restarted. The agent now reports the new version at its next check-in.
- This release includes agent 0.131.3. A device needs it for the second change.

## v2.16.0 — 2026-11-28

- **A device only ever gets a Google Play build made for its own model.** A build downloaded for **All my models** goes only to the models Google Play served it to. A device of another model no longer gets another model's build (since v2.15.1 it got the Flagship's): its page says *"Waiting for a Google Play build for …"* and nothing installs until its own build is there.
- **ATLAS fetches that build by itself.** Soon after a device of a new model checks in, ATLAS downloads the app as that model and adds it to the same download the policy chose, so the policy needs no change. The run shows in **Play updates** as **New device model** and usually takes a few minutes. If Google Play offers that model no build, or the download fails, the device keeps waiting with the reason and ATLAS tries again the next day.
- **The Flagship build is a placeholder.** It holds the app so you can choose it in a policy before a device of a model exists. It is never installed on a device; each device gets its own model's build of it.
- No agent update is needed.

## v2.15.3 — 2026-11-28

- **An app signed by a newer or older key of the same publisher is accepted.** A publisher can move to a new signing key, and the app's signature then carries the history of its keys, each signed by the one before. ATLAS now checks that history and accepts a build signed by any key in it. Before, it accepted only one key per app. A key the history does not prove is still refused, with the same message.
- This lets Google Play services update on devices that Google serves with an older Google key, such as the BLU View 3 (Android 11).
- No agent update is needed.

## v2.15.2 — 2026-11-28

- **The Play updates list shows the build your library holds.** When Google Play offered a model an older version than the library already has, an "Up to date" row showed Play's older number, which read as if the model had that build. It now shows the library's build and says, for example, *"Google Play offers 386314284; the library has a newer build for this model (386314341)."*
- No agent update is needed.

## v2.15.1 — 2026-11-28

- **The generic Flagship is part of every Google Play fleet download.** **All my models** and **Update All Play Apps** now also download each app as the **Flagship Smartphone** (a Galaxy S25 Ultra profile). Its files go to any device whose model ATLAS has not downloaded for yet. Google Play cannot be asked which version it offers the Flagship, so it follows your models: it is downloaded when one of your models gets something new, or once when the library has no Flagship build of the app.
- No agent update is needed.

## v2.15.0 — 2026-11-28

- **Play updates now run in the background, with a live list.** Under **Update All Play Apps**, a **Play updates** list shows each app for each device model and its step: waiting, asking Google Play, queued, downloading (with the megabytes so far), adding to the library, then done, up to date, not offered or failed with the reason. You can leave the page and come back; the list picks the update up again. Downloading one app for **All my models** shows in the same list. Only one update runs at a time.
- **Apps whose files differ by device now update for every model.** Google Play can give two device models the same version of an app with different files (in our tests Facebook, Google Maps and Tailscale did). Before, ATLAS refused the second model's download. Now it keeps each model's own files in the one build, and each device gets only its own.
- No agent update is needed.

## v2.14.0 — 2026-11-28

- **Download a Google Play app for all your device models at once.** On Apps › Google Play, **Download for** now offers **All my models**. ATLAS downloads the app once for each device model in your fleet. When Google Play gives two models the same version, ATLAS keeps one build with each model's parts (screen density, CPU type, languages). Each device then installs only the parts made for its own model. **One device model** still works as before.
- **Update All Play Apps.** A new button at the top of the Google Play tab checks every app in your library that came from Google Play, for each of your device models, and downloads what a model does not have yet. A window lists what each model got. A download never moves a pinned policy to a new version. Devices set to **Always the newest build** get the new build.
- **Pins made before this release keep working as they did.** When a policy pins a build that was downloaded as one device (or taken from a device) and some of its devices are other models, the policy page and the Google Play tab now say so. Download the app for All my models: if Google Play still serves that version, each model's parts are added and the notice goes away with no policy change. If not, edit the policy and choose the new build.
- The library and the policy editor's build lists now say which device models each build is for.
- See the guide sections "Google Play", "Update All Play Apps" and "Pins made before this release" (Guides › App sources).
- No agent update is needed.

## v2.13.1 — 2026-11-28

- **A device now applies its protections before it downloads apps.** When a sync has apps to download, the device first hides or removes blocked apps (for example the Play Store when **Disable Play Store** is on), applies the allowlist and compliance suspensions, runs a breach purge, and applies data blocks. Before, these waited until every download had finished, which left a blocked Play Store working for a minute or more on a new device.
- **A kiosk locks before the downloads too**, when its apps are already installed and none of them is being updated in that sync. The web filter does the same.
- Everything that needs a freshly installed app still runs again after the downloads.
- Guides: "How a device applies its policies" (Building a policy), the kiosk guide, and a note on Google Play services' optional modules when the Play Store is disabled (App sources).
- This release includes agent 0.131.2. A device needs it for the new order.

## v2.13.0 — 2026-11-27

- **ATLAS can keep Google Play services updated for you.** In a policy's **App Management** section, set **Keep Google Play services updated by ATLAS**. Once a day ATLAS asks Google Play for a newer Google Play services build for each device model in the policy, downloads it as that model, and installs it on those devices. It works with no Google account on the device and with the Play Store disabled. Each device gets only a build made for its own model, and never an older one than it has. It needs a linked Google account (Admin › Google Play).
- **Admin › Google Play › Google Play services updates** shows each model's last check, the version Google Play has, the version in your library, and any problem. The device page shows the device's Google Play services version.
- See the guide section "Keep Google Play services updated" (Guides › App sources).
- No agent update is needed.

## v2.12.1 — 2026-11-27

- **The kiosk exit area is twice as big.** To leave a kiosk at the device, tap the **top-left corner, just below the status bar**. The area is now about 2 cm square (it was about 1 cm), and each tap must come within 3 seconds of the last. A tap on the very edge of the screen still misses it. The policy editor and the kiosk guide now say where to tap; before, they said only "the corner".
- This release includes agent 0.131.1. A device needs it for the bigger area.

## v2.12.0 — 2026-11-27

- **Retry a Knox license activation from the device page.** Under **OEM license**, a new **Retry activation** button asks the device to activate the Knox license again at its next check-in. It shows only while the license is Activating, Failed or on another key, and you can use it once every 5 minutes. It never activates a license that is already active.
- **When Samsung does not answer, the device page now says so.** A device asks Samsung again by itself 20 minutes after an activation request that got no answer. Now the page also shows *"Samsung did not answer the last activation request within 20 minutes; ATLAS asked again."* until Samsung answers. The device log carries the same text.
- See the FAQ entry "A device's Knox license stays on Activating".
- This release includes agent 0.131.0. A device needs it for the button to work.

## v2.11.1 — 2026-11-26

- **Fixed: a kiosk could stay unlocked after a launcher update or a restart.** When the kiosk was not locked, the agent only brought the launcher to the front, and the device stayed unlocked. Now the agent starts the kiosk again in lock task, at most once every 10 minutes. Restarts are now detected by Android's boot counter, so a restart is no longer missed.
- If a kiosk is still not locked 30 seconds after the agent started it again, the device now reports an error. Before, it reported the policy as applied with no errors.
- **Fixed:** an exit from the kiosk on the device (with the passcode) now ends at the next restart, as documented. Before, only **Re-enter kiosk automatically** ended it.
- After the update, a device in a kiosk starts the kiosk again one time.
- This release includes agent 0.130.1.

## v2.11.0 — 2026-11-25

- **Start apps after a restart.** In a policy's **App Management** category, the new **Start after restart** page lists apps that must be running without anyone opening them, such as a phone (SIP) or alarm app. After the device restarts and is unlocked, and after a wait you set (30 seconds by default), ATLAS makes sure each one is running. The launcher or home screen stays in front.
- An app that starts itself after a restart does so with nothing on the screen. ATLAS opens an app only when Android would not start it: the first time, after a force stop, or when the app cannot start itself. Its screen then shows for about half a second before the home screen comes back.
- **Check again every** (optional, 5 minutes to 24 hours) starts any listed app that was force stopped or never opened. Android does not let ATLAS see whether an app crashed, so a crashed app is not started again by this check.
- A device with a PIN or password starts nothing until someone unlocks it after the restart. In a kiosk, the listed apps may run without a tile. Also add them to **Apps the user cannot force stop or clear**. See the guide **Building a policy**, "Start apps after a restart".
- This release includes agent 0.130.0. A device needs it for the new page to take effect.

## v2.10.2 — 2026-11-24

- **Fixed:** a warning in the server's start-up log about a text pattern in the web activity search. The search already worked. A future Python version would have turned the warning into an error that stops the server from starting.

## v2.10.1 — 2026-11-24

- **A sign-in that a reload cannot fix now offers the way out.** When ATLAS uses Authentik's signed token, a browser can keep a sign-in from before the switch for up to an hour, and reloading the page sends the same sign-in again. ATLAS now shows a **Sign out and sign in again** link in that case. It never signs you out by itself.

## v2.10.0 — 2026-11-23

- **Security: administrator sign-in can use Authentik's signed token.** ATLAS can now read who an administrator is, and which groups they are in, from the token Authentik signs, instead of from plain request headers. An InfraTAK update that includes this change turns it on for each ATLAS deployment, after it checks that the deployment is ready. Until then sign-in works as before.
- If sign-in cannot be checked, the console says so. An expired sign-in asks you to reload the page.

## v2.9.1 — 2026-11-23

- **Security fix in administrator sign-in.** Update soon.
- If an administrator group name in your settings contains `|`, ATLAS now logs an error at start-up, because such a name can never match. Nothing else changed.

## v2.9.0 — 2026-11-23

- **Website kiosk.** Lock a device to one website. In a policy's **Kiosk** category, under **Website kiosk settings**, set **Website** to an https page. The device shows that page full screen in the ATLAS launcher, with no address bar, and no other app can be opened. **Other allowed sites** lists more sites a link may go to (`*.example.gov` for every name under example.gov). Links to any other site do nothing.
- Optional **Back**, **Home** and **Reload** buttons. **Return to the start page after** opens the start page again after a time with no touch, and clears cookies and history so the next person does not get the last person's session. After a reboot the device opens the start page again.
- Downloads, file uploads, the camera, the microphone and location are refused. The site needs a certificate from a public certificate authority. The exit gate, permitted features, peripheral settings, night mode and orientation work as for any kiosk. Web Filtering still applies, and the sites appear in **Web activity** under ATLAS Launcher.
- A policy has a website or kiosk apps, not both. When stacked policies give a device both, the website wins.
- This release includes agent 0.129.0 and ATLAS launcher 0.19.0. A device needs both for a website kiosk. See the guide **Put a device in kiosk mode**, Part 3. The screensaver is still not built.

## v2.8.0 — 2026-11-22

- **Load devices before they enroll.** On **Manage**, under **Names and attributes in bulk**, tick **Also add serials that are not enrolled yet** before **Preview import**. Each serial in the file that matches no device becomes a record **waiting to enroll**, with its name and custom attributes. When a device with that serial scans an enrollment QR, it takes the record. Its group still comes from the QR it scans. This is for moving a fleet from another MDM: load the names before the reset, not after.
- **Manage** shows waiting devices with a label and a count, and a filter lists only them. A waiting device's page lets you change its name and attributes, or delete the record. It offers no commands, because there is no device behind it yet.
- **Fixed:** a device added through the API (`POST /api/v1/devices`) could not enroll afterwards. Setup on the device failed. It now takes its record when it enrolls.
- The guide **Move devices from another MDM** now loads the devices before the reset.

## v2.7.1 — 2026-11-22

- **New guide: Move devices from another MDM.** For a fleet that another MDM (for example Headwind MDM) manages as Device Owner. It explains why every device must be factory reset, which enrollment methods ATLAS supports, what the reset removes, and how to export an inventory before the reset. It also gives the order of work for many agencies, and how to name the devices in one step after they enroll. Find it in **Guides**; the enrollment guide and the FAQ link to it.
- Nothing else changed.

## v2.7.0 — 2026-11-21

- **Web activity.** You can now see which sites each app on a device looked up, and when. Turn on **Log web activity** in a policy's **Web Filtering** section. It turns the ATLAS filter on even when no site is blocked. Then open the device page, **Web filter**, **Web activity**. Sites are shown per day and grouped by site (www.cnn.com and edition.cnn.com count as cnn.com). Each site shows its first and last time, an estimate of visits, the app that looked it up, and whether Web Filtering blocked it. **Browsers only** is the default; **All apps** adds every other app.
- It records site names only. It never records full addresses, pages, search words or content. It works in Chrome and Samsung Internet with their default settings, and in every app that looks names up. The device user is told: Android's Device management screen says that browsing data is visible to the IT admin.
- **Time in apps**: on a device where the user allowed ATLAS usage access, the page also shows how long each app was in front that day.
- **Which devices reached a site?** finds every device that looked up a site, or any name under it, in the last 1 to 90 days. **Export all web activity** downloads a device's full record as CSV.
- **Who can see it:** super admins, and standard admins given the new **View web activity** action, for their own devices only. **View devices** alone does not give it. Every view, export and search is written to the audit log.
- Web activity is kept 30 days by default. Change it in **Admin › Location** with **Keep web activity for (days)**.
- This release includes agent 0.128.0 and ATLAS filter 0.3.0. A device needs both to log web activity. See the guide **Web activity**.

## v2.6.0 — 2026-11-20

- **The dashboard says when a newer ATLAS is out.** When this server runs an older version than the newest main release, a banner at the top of the dashboard names both versions and asks you to contact your InfraTAK administrator to update. A server that is current, or on a newer development release, shows nothing. ATLAS checks when it starts and then every 6 hours, by reading the version number from raw.githubusercontent.com. A server that cannot reach it shows no banner and no error.

## v2.5.0 — 2026-11-20

- **Builds show 32-bit or 64-bit.** The build lists in the policy editor, and the library's newest-build and Architecture columns, now show each build's CPU type: 32-bit, 64-bit, 32 + 64-bit, or any CPU. A 32-bit build does not install on a device that runs only 64-bit apps (Android says `INSTALL_FAILED_NO_MATCHING_ABIS`), and Google Play gives you the build for the device you choose under **Download as**. A build uploaded before ATLAS scanned for native code shows no label.

## v2.4.1 — 2026-11-20

- **The standard admin guide now says what is needed before a standard admin can sign in.** **Guides › Super admins and standard admins** lists the versions needed and the ATLAS **Update** step in InfraTAK that lets the group in. It also gives the group names for the plain (non-agency) deployment, and says what to check when a standard admin cannot sign in. Nothing else changed.

## v2.4.0 — 2026-11-20

- **Dock apps stay where you put them.** In a multi-app kiosk, an app dragged to the dock now stays in the slot you drop it in, so a slot can stay empty. Drop on a taken slot and the two apps swap. With the keyboard, D docks an app in the first free slot, and Left and Right move it one slot. The device shows the dock in four fixed slots, with empty ones left blank. This needs agent 0.127.0 and launcher 0.18.0, which this release includes.
- Existing kiosks do not change on their devices until you save them in the layout designer. Until then, and on devices with an older agent, the docked apps are spread evenly as before.
- **The plugin settings picker shows only plugins.** In **ATAK Core and Plugins › Plugin preferences**, "Add plugin" now lists the plugins in your library, not every app. An app that a policy already has settings for stays in the list, marked "not recognized as a plugin", so you can still edit or remove it. A plugin uploaded before ATLAS recorded which builds are plugins may be missing; upload it again to list it.

## v2.3.0 — 2026-11-19

- **Standard admins.** An agency can now have a second kind of administrator. Members of the Authentik group `atlas-<agency>-standard-admins` reach only the device groups, devices and actions that a super admin gives them, on **Admin › Administrators**. They see only their own devices, policies whose every target is theirs, enrollment into their own groups, and their own part of the audit log. A super admin can also share chosen templates with them, so they can create policies from those templates.
- These stay with super admins: server settings, certificates, alerts, creating and deleting device groups, making and changing templates, archiving and deleting policies, and the app and content library.
- Super admins see no change. Members of `atlas-<agency>-admins` keep full access.
- **Update InfraTAK to v10.4.2-alpha or newer first.** It creates the standard admin group and a read-only Authentik account that lists the group's members. Standard admins can sign in after InfraTAK also allows the group into ATLAS. That InfraTAK change comes in a later InfraTAK release.
- See the guide **Super admins and standard admins**.

## v2.2.2 — 2026-11-18

- **Content defaults now fill General Files.** The destination, persist, extract, extract-to and overwrite defaults set for a file on the **Content** page were saved but never used. When you pick that file in a **File Management › General Files** row with no destination, the row now fills with them. A row that already has a destination keeps it.

## v2.2.1 — 2026-11-18

- Spelling fix in these release notes. Nothing else changed.

## v2.2.0 — 2026-11-18

- **The wallpaper is centered.** A wallpaper set by ATLAS showed the left edge of the picture on a phone held upright, and the top of a tall picture on a tablet held sideways. The agent (0.126.0) now shows the middle of the picture, cut to the shape of the screen: upright on a phone, sideways on a tablet. Devices that already have the wallpaper set it once more after the agent updates, so you do not need to change the image.
- Android centers only one cut. A phone turned sideways shows the middle of the picture, zoomed in. A tablet turned upright still shows the left part of the sideways cut. For the best result, upload separate phone and tablet images, each the shape of its screen.

## v2.1.3 — 2026-11-18

- **Breach mode engages again.** Pressing **Engage Breach Mode** showed "Internal Server Error" on any server whose library holds the ATLAS ATAK plugin. Breach mode now starts, and it never blocks ATLAS's own apps: the agent, the launcher, the web filter and the ATAK plugin.
- **A General Files entry with no destination is refused, not lost.** A file added in **File Management › General Files** with an empty destination was left out of the policy when you saved it, with no message. The save now stops and asks for the folder on the device. The **extract** setting is now a list (**extract: no** / **extract: yes**) on each row, so with several files it applies to the row you chose.

## v2.1.2 — 2026-11-15

- **Policy exports are logged.** Each **Export policy config** and **Export policy configs** download now appears in the audit log, with who did it and when, because the files hold passwords. Browsers are also told not to keep a cached copy.

## v2.1.1 — 2026-11-14

- **The 24-hour time format saves.** In Knox Configurations, choosing **24-hour** refused the save with "Input should be '12' or '24'". It now saves.

## v2.1.0 — 2026-11-13

- **Export and import policies.** On a policy's page, **Export policy config** downloads its settings as a file. On the Policies page, **Export policy configs** downloads every policy in one zip. On the **New policy** page, **Import policy config** reads an export, lists its policies with a checkbox each and **Select all** at the top, and imports the ones you choose. A policy whose name is already used is imported as a copy, "name (imported)". Imported policies are not assigned to any device.
- ⚠️ **Exports include passwords** (Wi-Fi, TAK Server, kiosk exit, device password). Keep the files safe. Content files are not included: a setting whose file is not on the importing server is left out, and the import says which.

## v2.0.4 — 2026-11-13

- **ATLAS boot and shutdown animations come built in.** Content › Boot/shutdown animations now lists `atlas_portrait_boot`, `atlas_portrait_bootloop` and `atlas_portrait_shutdown`, and the same three for landscape (`atlas_landscape_…`). Choose them in a policy like any other animation. The landscape shutdown is already turned for a tablet held in landscape. An animation of your own with one of these names is kept, and a deleted one comes back at the next update.

## v2.0.3 — 2026-11-12

- **Making a boot or shutdown animation refreshes the page.** After **Close**, Content reloads, so the new animation is listed at once. The progress window now closes only through its own buttons, so Esc or a click outside cannot hide an upload in progress.

## v2.0.2 — 2026-11-12

- **Knox Configurations stays visible when Samsung Knox is off.** In the policy maker it shows grayed out at the top of the category list, and it opens when you turn Knox on in **Admin › Samsung Knox**. Knox settings already saved in a policy are kept.

## v2.0.1 — 2026-11-12

- **Knox Configurations is now first** in the policy maker's category list. It shows only while Samsung Knox is on; without Knox, the list is unchanged.

## v2.0.0 — 2026-11-12

**Samsung Knox support.** This release brings everything since v1.138.0: a full set of Samsung Knox controls, Knox license management, and console improvements. Read **Before you update** first.

**Before you update**

- **Samsung Knox starts off.** Turn it on in **Admin → Samsung Knox → Enable KNOX** and enter a KPE Premium key (free from Samsung's Knox Admin Portal; the page links to Samsung's guide). A server that already has a Knox key saved is switched on for you.
- **A red "Local Timezone Not Set" banner** shows on every page until you choose a timezone in **Admin → General**. The timezone list is now a short list of zones with major cities; a zone you already chose stays selected.
- **Admin:** the **Integrations** tab is gone (it held only placeholders), and **Environment** is now **Security and Environment**.
- **Manage → Fleet:** the **Serial** column is gone (the serial shows under each device's name) and the device type shows under the model, so the list fits the page.
- **Device agent 0.125.0**, signed through Google Play, so Play Protect does not flag it during QR enrollment.

**New: Knox Configurations** (Samsung devices with an active Knox license)

- **Device:** fonts, boot and shutdown animations (made in **Content → Boot/shutdown animations** from PNG frames), power and USB start-up and shut-down, USB connection type, time format, lock screen items, vibration, keyboard, notifications.
- **Radios and roaming:** cellular data, Bluetooth discoverable, pairing and an allow list of Bluetooth devices, hotspot and tethering, NFC keep-on or off-and-locked, and roaming data, sync, WAP push and calls.
- **Radio silence:** Bluetooth Low Energy, Wi-Fi scanning and the built-in speaker.
- **Device controls:** power off, microphone, settings changes, clipboard, share menu and smart select.
- **USB and storage:** USB host, SD card write, and the kinds of USB device allowed.
- **Keep apps running:** battery exceptions, Power saving mode, Data Saver and the developer options that stop ATAK in the background.
- **App control:** apps that do not update from a store (pin ATAK to your version), blocklisted apps cannot be reinstalled, and USB devices apps may use without asking.
- **Hardware keys:** what the XCover key and the top key do, by short or long press.
- **Lock and storage:** disable instead of wipe after wrong passwords, keep the SD card on a wipe, and SD card encryption.
- **OS updates:** block OS updates, automatic download, and firmware recovery.
- **Data blocking:** block Wi-Fi or mobile data for every app or one app, usage limits, and always allowed apps.
- **Domain filter:** block listed domains or allow only listed domains, with an optional report of blocked domains on the device page.
- **IP rules:** block or allow addresses and ports for every app. Block mobile data and allow your TAK Server to leave only the TAK Server reachable.
- The ATLAS agent is never blocked by any of these, so a policy cannot cut a device off from ATLAS. A device without an active Knox license skips them with one warning.

**New: Knox license management** (**Admin → Samsung Knox**)

- Key status on the page and as a dashboard tile: **Valid**, **Not confirmed**, **Refused**, or **No key** (red), with about when the key expires.
- **Update key** for a renewal: devices move to the new key, then remove the old one. **Remove an older key from devices** for a development key.
- **Deactivate:** removes the license from every Samsung device, then switches Knox off.

**New on the device page** (Samsung Knox only): **Restart app** (ATAK by default), **Power off**, and **Re-enable after wrong passwords**; the device's Knox license state and what Knox blocks.

**Also new**

- **Restrictions:** airplane mode, status bar expansion, add users, backup, force stop and clear data, date and time, SMS, and the OS update schedule (every device).
- **App Management:** apps the user cannot uninstall, apps the user cannot force stop or clear, and the default browser.
- **Networks:** allowed Wi-Fi networks (Android 13 and later).
- **Guides:** the Knox pages, the license, a picture of where to find the Google Play token, and tips for testing IP rules.

## v1.167.2 — 2026-11-12

**Smaller changes for Knox IP rules and the domain filter.**

- **Build a policy** now says how to test an IP rule in a browser: use an Incognito tab, or an address that does not redirect. A browser remembers redirects, so a correct block can look like it failed.
- The device agent's log now records when it removes firewall rules or domain filter rules, not only when it adds them.
- Device agent 0.125.0, signed through Google Play.

## v1.167.1 — 2026-11-12

**Fixed: Knox IP rules and data blocks stay on a device after they are removed.**

- When rules changed while the Knox firewall was already on, Samsung reported "The specified rule is already enabled". The device agent read that as a failure, forgot the rules it had set, and later did not remove them when the policy no longer asked for them. A device could keep blocking until another rule replaced the old one.
- The agent now turns the firewall on only when it is off, and always removes rules it may have set. The "turning the firewall on" warning on the device page goes away after this update.
- Device agent 0.124.0, signed through Google Play.

## v1.167.0 — 2026-11-12

**New, for testing: IP and port rules on Samsung devices (Knox).**

- **Knox Configurations → IP rules:** each row is **Block** or **Allow**, an address (`*`, one IPv4 or IPv6 address, or a range such as `10.0.0.1-10.0.0.50`), a port (`*`, one, or a range), a protocol and a network. The rules apply to every app; the ATLAS agent is never blocked. Rows from stacked policies are combined.
- The device page lists them under **Data blocking**.
- ⚠️ Samsung lets an allow win over a block: an app on Data blocking's **Always allowed apps** also passes an IP block. The same rule means **Block mobile data** plus an **Allow** rule for the TAK Server leaves the TAK Server reachable on mobile data.
- Device agent 0.123.0, signed through Google Play.

## v1.166.0 — 2026-11-12

**New, for testing: a domain filter on Samsung devices (Knox).**

- **Knox Configurations → Domain filter:** **Block listed domains**, or **Allow only listed domains**, with the list. A `*` may stand at the start or end of a name only, for example `*example.com`. The ATLAS agent is never filtered, so a filter cannot cut a device off from ATLAS. When stacked policies set it, the highest-ranked one wins.
- **Report blocked domains** (off unless set): the device page lists the latest domains the filter blocked, and which app asked.
- ⚠️ Samsung filters by blocking name lookups: an app that does its own (a browser with secure DNS on) is not filtered, and a site visited recently can stay reachable for a while. A device another MDM filtered first refuses ATLAS's rules, and says so.
- The device page now shows when Knox settings were skipped because the device has no active Knox license.
- Device agent 0.122.0, signed through Google Play.

## v1.165.0 — 2026-11-12

**New: a picture of where to find the Google Play token.**

- **Guides › App sources** now walks through getting the one-time Google token step by step, with a screenshot of the browser's developer tools showing the **oauth_token** cookie (Application → Cookies → accounts.google.com).
- **Apps › Google Play** shows the same short steps and picture while no Google account is linked, or the link has broken. Once an account is linked, they are hidden.
- **Admin › Google Play** describes the same route, and links to the picture.

## v1.164.0 — 2026-11-12

**New: a reminder to set the console timezone, and a shorter timezone list.**

- Until a timezone is chosen, every console page shows a red **Local Timezone Not Set** banner (times are then in UTC). **Click Here to Set** opens **Admin › General**. Choosing any zone and saving, UTC included, removes it.
- **Default timezone** is now a short list: UTC, then the main time zones from west to east, each with a few major cities and its standard offset — for example "Mountain Time — Denver, Salt Lake City, El Paso (UTC−7)". A zone saved before this update stays selected even if it is not in the list.
- The Admin page's description no longer mentions integration settings.

## v1.163.2 — 2026-11-12

**Fixed: the Manage › Fleet device list fits a normal window.** The **Check in** button was still cut off. Now the check-in date sits over its time, the OS version over the agent version, and the device type (Smartphone, Tablet) under the model instead of in its own column, and the button is smaller. The list fits a window about 1000 pixels wide; in a narrower window it scrolls sideways. Filtering by type still works. Nothing else changed.

## v1.163.1 — 2026-11-12

**Fixed: the Manage › Fleet device list fits its page.** The list no longer runs past the edge of its panel; on a narrow window it scrolls sideways inside the panel. Dates, versions, headings and the **Check in** button stay on one line, and words no longer break in the middle. The separate **Serial** column is gone: the serial still shows under each device's name, and the filter box still finds it. Nothing else changed.

## v1.163.0 — 2026-11-12

**New: clear warnings when Samsung Knox is on without a key; devices wait for a license.**

- With **Enable KNOX** on and no key, the dashboard's **Knox key** tile is red, and **Admin › Samsung Knox** and the Knox Configurations policy pages warn that Samsung devices skip every Knox setting.
- **Where to get a key:** Admin › Samsung Knox and the FAQ link to Samsung's guide. A KPE Premium key is free from the Knox Admin Portal and lasts 2 years.
- **Devices without an active Knox license now skip every Knox setting**, with one warning on the device page instead of one per setting, and apply them once the license is active. Standard Android settings, such as the OS update schedule, still apply.
- Fixed: **Deactivate** could leave some Knox settings on a device when Samsung answered quickly. Devices now remove ATLAS's Knox settings first, then the license.
- **Admin:** the **Integrations** tab is gone (it held only placeholders), and **Environment** is now **Security and Environment**.
- Device agent 0.121.0, signed through Google Play.

## v1.162.1 — 2026-11-12

**Guides updated for Samsung Knox.** **Build a policy** now explains the Knox license page (the **Enable KNOX** slider, **Update key**, **Remove an older key**, **Deactivate**), what the key status means, and the Knox buttons on the device page. **The dashboard** describes the **Knox key** tile. Nothing else changed.

## v1.162.0 — 2026-11-11

**New: Samsung Knox key management.**

- **Admin → Samsung Knox** has an **Enable KNOX** slider, shows the saved key masked, and keeps it, so switching Knox off and on again needs no re-entry.
- **Update key**, for a renewal or a new license: each device activates the new key, then removes the old key once the new one is active there.
- **Remove an older key from devices:** for a key used before ATLAS remembered keys, such as a development key.
- **Deactivate:** removes the license from every Samsung device and stops Knox settings. Knox switches off when no device reports the key, or after 24 hours. The key stays saved.
- Device agent 0.120.0, signed through Google Play.

## v1.161.0 — 2026-11-11

**Changed: the OS update schedule is in Restrictions; a Knox license fix.**

- **Restrictions → OS updates** now holds the install schedule (Automatic, Daily window, Postpone 30 days). It is standard Android, so it works on every device, with Samsung Knox on or off. **Knox Configurations → OS updates** keeps Samsung's own switches: Block OS updates, Download automatically and Firmware recovery.
- ⚠️ A schedule saved in Knox Configurations is cleared by this update; set it again in Restrictions.
- Fixed: a Samsung device that Samsung licensed on this instance's key, while still listing an older key first, showed "Active on another key" and kept retrying. It now shows Active on this instance's key.
- Device agent 0.119.0, signed through Google Play.

## v1.160.1 — 2026-11-11

**A spelling fix in these release notes.** Nothing else changed.

## v1.160.0 — 2026-11-11

**New: a Samsung Knox switch, key status, and lock and storage controls.**

- **Admin → Samsung Knox → Enable Samsung Knox.** Off hides every Knox page and control, and devices stop applying Knox settings and release what ATLAS set. A box that already has a Knox key is switched on by this update, so nothing changes for it.
- **Key status** on that page and as a dashboard tile: Valid, Not confirmed or Refused, with how many devices are active on this key and about when it expires. Samsung offers no check an MDM can call, so this is what the devices report.
- The "Coming Soon" labels are gone.
- **Knox Configurations → Lock and storage:** **Disable after wrong passwords** (disabled, not wiped — re-enable from the device page), **Keep the SD card on a wrong-password wipe**, and **Encrypt the SD card** (the user is asked to start it; needs an alphanumeric password).
- The device page has **Re-enable after wrong passwords**. The agent's own screen shows the OEM license again.
- Device agent 0.118.0, signed through Google Play.

## v1.159.0 — 2026-11-11

**New, for testing: remote power off and app restart on Samsung devices (Knox).**

- The device page has two new buttons, Samsung Knox only: **Restart app** — stops the chosen app (ATAK by default) and starts it again, for an app stuck in the field — and **Power off**, which asks you to confirm. A powered-off device checks in again only when someone turns it on.
- Device agent 0.117.0, signed through Google Play.

## v1.158.0 — 2026-11-11

**New, for testing: Bluetooth control and radio silence on Samsung devices (Knox).**

- **Knox Configurations → Radios:** **Bluetooth pairing** (Blocked stops new pairings; paired devices keep working) and **Bluetooth devices allowed** (only the listed addresses can connect — list every issued radio, headset and sensor).
- **Radio silence:** block **Bluetooth Low Energy** and **Wi-Fi scanning** (Samsung keeps both scanning while Bluetooth or Wi-Fi is merely blocked), and the **Built-in speaker** (sound through a headset only).
- Device agent 0.116.0, signed through Google Play.

## v1.157.0 — 2026-11-11

**New, for testing: app control on Samsung devices (Knox).**

- **Knox Configurations → App control → Apps that do not update from a store:** Google Play and the Galaxy Store cannot update them, so ATAK and its plugins stay on the version your policy installs. ATLAS can still install the version a policy names.
- **Stop blocklisted apps being installed again:** apps on App Management's blocklist cannot come back between check-ins. Apps that came with the device are left alone.
- **USB devices apps may use without asking:** an app and a USB device's vendor and product ID; the app gets no "Allow access?" prompt for it.
- Device agent 0.115.0, signed through Google Play.

## v1.156.0 — 2026-11-11

**Fixed: every device moves to this ATLAS instance's Knox key.**

- A Samsung device that is licensed on a different key — for example a development key you have since replaced — now activates the key set in **Admin → Samsung Knox**, and tries again every hour until Samsung confirms it. Knox keeps working on the old key in the meantime.
- Its device page says **Active on another key**, with the last characters of this instance's key and Samsung's last answer.
- Before this fix, such a device kept showing the old key, and lost Knox when that key expired.
- Device agent 0.114.0, signed through Google Play.

## v1.155.0 — 2026-11-11

**New, for testing: keep ATAK running, and app protection.**

- **Knox Configurations → Keep apps running** (was Battery optimization): besides the battery exceptions, block **Power saving mode** and **Data Saver**, and hold the developer options **Don't keep activities** and **Background process limit** at safe values. Samsung Knox only.
- **App Management → App protection**, every device: **Apps the user cannot uninstall** (ATLAS can still update them), and **Apps the user cannot force stop or clear** (Android also keeps these out of App Standby).
- The device page no longer shows the one-time Samsung probe answers. It shows the NFC state on Samsung devices instead.
- Device agent 0.113.0, signed through Google Play.

## v1.154.0 — 2026-11-11

**New, for testing: NFC on Samsung devices (Knox).**

- **Knox Configurations → Radios → NFC (Samsung):** **Keep on** (NFC on, and the user cannot turn it off) or **Off and locked** — which also works on Samsung devices older than Android 15.
- On a Samsung device it takes the place of **Restrictions → Radios → NFC**. Removing it unlocks NFC and puts back what the device had.
- Device agent 0.112.0, signed through Google Play.

## v1.153.0 — 2026-11-11

**New, for testing: an NFC check on Samsung devices (Knox).**

- The device agent asks Samsung once whether its NFC controls still work, without changing anything on the device. The answer shows on the device page as **NFC**.
- If it answers yes, a later release adds **Keep on** and **Off and locked** for NFC on Samsung devices.
- Device agent 0.111.0, signed through Google Play.

## v1.152.1 — 2026-11-11

**Fixes to the hardware keys and the pickers.**

- **Hardware keys:** short and long press only — the XCover and top keys have no double press on the device. The two action name boxes now show only for **Send to app**, with labels.
- **App and font pickers** are plain dropdowns before and after you choose: the hardware key app, **Default browser** and **Font**. A saved choice that is no longer listed stays selected.
- The device agent is unchanged (0.110.0).

## v1.152.0 — 2026-11-11

**New, for testing: hardware keys on Samsung rugged devices (Knox).**

- **Knox Configurations → Hardware keys:** choose what the XCover key and the top key do, by short, long or double press.
- **Open app** opens the app you choose. **Send to app** sends a push-to-talk app its own action name (the app's maker gives you the name, and a release name if it needs one).
- When stacked policies set mappings, the highest-ranked policy wins. Removing a mapping gives the key back.
- Not yet confirmed on hardware: whether a mapped key also keeps its own function.
- Device agent 0.110.0, signed through Google Play.

## v1.151.0 — 2026-11-11

**New, for testing: the last Samsung Knox controls.**

- **Knox Configurations → Lock screen:** hide the clock, date, battery, carrier name, owner information, shortcuts, help text or notifications. Samsung says not every item works on every device.
- **Sounds and vibration:** call, notification and touch feedback vibration, 0 to 5.
- **Keyboard:** the Samsung Keyboard normal, with predictive text off, or with its settings locked.
- **Notifications:** apps whose notifications are blocked, and how — all, the text, or the text and the sound.
- **OS updates → Firmware recovery:** block reflashing with recovery tools.
- Removing any of these puts back what the device had, but only where ATLAS changed it.
- Device agent 0.109.0, signed through Google Play.

## v1.150.0 — 2026-11-11

**New, for testing: date and time, SMS, default browser and Wi-Fi names.**

- **Restrictions → Date and time:** **Automatic date and time** (On or Off) and **Change date and time**. Standard Android, every device.
- **Restrictions → Network & communication → SMS and MMS:** block text messages. Every device.
- **Knox Configurations → Date and time → Time format:** 12-hour or 24-hour clock, Samsung Knox only. Removing it puts back the device's own format.
- **App Management → Default apps → Default browser:** the app that opens web links, typed or picked from the library. It is not applied to the app a kiosk is locked to.
- **Networks → Allowed Wi-Fi networks (SSID):** the device joins only these networks. Include the network it uses to reach ATLAS. Needs Android 13 or later.
- Device agent 0.108.0, signed through Google Play.

## v1.149.0 — 2026-11-11

**Changed: every Samsung Knox setting is now in Knox Configurations.**

- **Knox Configurations** now holds every control that needs Samsung Knox, as new pages: **Battery optimization**, **Radios**, **Roaming**, **Device controls**, **USB and storage**, **Data blocking** and **App data blocking**.
- They moved from **Restrictions**, **Network data use management** and **App Management**. Standard Android controls stayed where they were: Airplane mode, Status bar expansion, Add users, Backup, and Force stop and clear data.
- ⚠️ **Values saved in the old places were removed.** Set them again in a Knox Configurations policy. These controls were released for testing only, so no main release had them.
- The usage limits in **Data blocking** still count usage the way **Network data use management** tracks it, so tracking must be on there.
- Device agent 0.107.0, signed through Google Play.

## v1.148.0 — 2026-11-11

**New, for testing: USB and storage controls (Samsung Knox).**

- **Restrictions → USB and storage:** **USB host (OTG)** — Blocked stops everything plugged into the USB port, not only drives; charging still works. **SD card write** — Blocked makes the SD card read-only.
- **Allowed USB devices:** tick the kinds of USB device that may work (keyboards, audio, storage, and so on); every other kind is blocked. USB hubs always work. When stacked policies set it, the highest-ranked policy wins.
- The device page shows which USB devices are allowed.
- Device agent 0.106.0, signed through Google Play.

## v1.147.0 — 2026-11-10

**New, for testing: device controls.**

- **Restrictions → Device controls**, on Samsung devices with Knox: **Power off**, **Microphone**, **Settings changes**, **Clipboard**, **Share menu** and **Smart select**. Blocking the microphone also stops push-to-talk in ATAK.
- On every device: **Status bar expansion**, **Add users**, **Backup** and **Force stop and clear data**. These keep their last setting when you remove them from a policy, like **Camera**; set **Allowed** to lift one.
- While the web filter runs, **Force stop and clear data** stays blocked.
- Device agent 0.105.0, signed through Google Play.

## v1.146.1 — 2026-11-10

**The device agent is Google Play's build again (0.104.1).**

- The agent in this release is signed through Google Play, as releases up to v1.131.0 were. Releases v1.139.0 to v1.146.0 carried a build that Play Protect could flag during first provisioning (QR enrollment). If you tested one of those, update to this release before you enroll new devices.
- No other change.

## v1.146.0 — 2026-11-10

**New, for testing: radio and roaming controls.**

- **Restrictions → Radios:** **Airplane mode** (works on every device), and, on Samsung devices with Knox, **Cellular data**, **Bluetooth discoverable**, **Hotspot and tethering** and **USB tethering**.
- **Restrictions → Roaming** (Samsung Knox only): **Data**, **WAP push**, **Data sync** and **Voice calls** while roaming.
- The device page lists what Knox blocks on each device.

Knox is still marked **Coming Soon** while this is tested. **ATLAS agent 0.104.0** carries this out.

## v1.145.0 — 2026-11-10

**New, for testing: power, USB and battery settings on Samsung devices with Knox.**

- **Knox Configurations → Power and USB:** **Start up when USB power is connected** (the tablet starts fully on USB power instead of showing the charging screen, for vehicle mounts), **Shut down when USB power is removed**, and **USB connection type** (device default, MTP, PTP, MIDI or charging only).
- **App Management → Battery optimization:** apps Android never puts to sleep to save battery, for example ATAK, so it keeps reporting in the background.
- The device page shows the power and USB settings and the battery list as the device reports them.

Knox is still marked **Coming Soon** while this is tested. **ATLAS agent 0.103.0** carries this out.

## v1.144.1 — 2026-11-10

**Security: an imaging library updated.** v1.144.0 added the Pillow imaging library (to turn shutdown animation frames) at a version with known security issues. This release uses Pillow 13.0.0, which fixes them. Update from v1.144.0 to this release. Nothing else changes.

## v1.144.0 — 2026-11-10

**Fixed: the shutdown animation was too short and on its side on tablets.** Two new choices for a **shutdown sequence** in **Content → Boot/shutdown animations**:

- **Landscape tablet: turn the shutdown animation.** On a tablet held in landscape, Samsung shows the shutdown animation turned on its side (measured on the SM-X520). With this on, ATLAS turns your frames so landscape art shows the right way up. It is on by default when you choose a tablet's screen size, and off for phones.
- **Shutdown length**, 1 to 5 seconds (3 by default). Before, 12 frames lasted only one second, and the tablet turned off before you could see them.

Boot animations are not changed: they already showed the right way and at the right speed. Make your shutdown animation again to use these choices.

## v1.143.2 — 2026-11-10

**Fixed: a bootup sequence needed frames in both lanes.** **Make animation** refused a bootup sequence with frames in only one lane ("add at least one bootup frame"). Now one lane is enough: with frames only in **Boot animation**, the loop holds the last frame until the device is ready; with frames only in **Boot loop**, the same frames also play once first. The window says what ATLAS filled in. This works for zips too: a zip with only `bootup01.png`… or only `bootloop01.png`… is enough.

## v1.143.1 — 2026-11-10

**Improved: Make animation now shows what is happening.** In **Content → Boot/shutdown animations**, clicking **Make animation** opens a window with each step: **Check** (the name and frames, before anything is sent), **Upload** (with a progress bar), **Make** (with a timer while ATLAS makes the `.qmg` files), and the **Outcome**: the files made with their frame count and size, or the exact reason nothing was made. You can cancel while it uploads. After a refusal, **Back to the form** keeps what you entered.

## v1.143.0 — 2026-11-10

**New: build an animation from PNG frames, one by one.** In **Content → Boot/shutdown animations**, **PNG frames, one by one** is now the first choice. Add PNG files to each part (for a bootup sequence, the boot animation and the boot loop); several files are added in name order. Each frame shows a preview, its number and size; move it up or down, or remove it. The card counts frames against Samsung's limits (99 for boot and loop, 30 for shutdown) and marks a frame over 2 MB. ATLAS names the frames for you, so you need not follow Samsung's file names.

## v1.142.0 — 2026-11-10

**New, for testing: make boot and shutdown animations in ATLAS.** **Content** has a new **Boot/shutdown animations** card. Give the animation a name, choose **Bootup sequence** or **Shutdown sequence** and the screen size, and upload a zip of PNG frames named as in Samsung's guide, or ready-made `.qmg` files. ATLAS makes the `.qmg` files and names them after you: *name*\_boot and *name*\_bootloop, or *name*\_shutdown. Animations play at 12 frames per second, Samsung's rate.

In **Knox Configurations**, you now choose each animation by that name; choosing a boot animation also chooses its loop. Animations you uploaded straight into a policy before stay chosen.

The `.qmg` files are made by qmgc, an open-source encoder (GNU GPL version 3), which now ships with ATLAS with its source code.

## v1.141.1 — 2026-11-10

**Fixed: a boot or shutdown animation without a sound was refused.** Samsung requires a sound with each animation, and refused the animation with error -50 when there was none. The ATLAS agent now uses a silent sound when the policy has no sound, so **Boot sound** and **Shutdown sound** are truly optional. **ATLAS agent 0.102.1** carries this out; each device sets its animation once more after the update.

## v1.141.0 — 2026-11-10

**New, for testing: boot and shutdown animation on Samsung devices with Knox.** In **Knox Configurations**, the **Boot/shutdown animation** page now works. Upload Samsung's `.qmg` animation files (boot animation and boot loop together, and a shutdown animation), each with an optional OGG sound. The device page shows the result for each one. Knox is still marked **Coming Soon** while this is tested.

Samsung makes `.qmg` files from your PNG frames through a support ticket in the Knox Admin Portal. Samsung also warns that encrypted devices may still show the default animation, and that US carrier models do not support it.

**ATLAS agent 0.102.0** carries this out. It updates through the library as usual.

## v1.140.1 — 2026-11-10

**Fixed: a font chosen in Knox Configurations was not saved.** The policy dropped the **Font** when you saved it, so no device received it. Choose the font again and save; devices then change at their next check-in.

**Improved: each suggested font shows the devices that reported it.** In the **Font** box, each font now says "reported by" and names up to three devices, then how many more.

## v1.140.0 — 2026-11-10

**New, for testing: Knox Configurations.** The **Knox Configurations** policy category now works. Knox is still marked **Coming Soon** while this is tested.

- **Fonts** (Samsung Knox only): choose a font that is already on the device, and a font size. The font box offers the fonts devices have reported, or you can type a name.
- **When to install OS updates**: automatically, in a daily window, or postponed for up to 30 days. This is standard Android, so it works on every device.
- **Block OS updates** and **Download OS updates automatically** (Samsung Knox only): Samsung's own switches, in case Samsung handles updates differently.
- The device page shows whether an OS update is waiting, the active font, and Samsung's update switches.

**Boot and shutdown animation** is not available yet. Samsung marks this feature as old, so devices first check whether it still works, and the device page shows the answer.

**ATLAS agent 0.101.0** carries this out. It updates through the library as usual.

## v1.139.1 — 2026-11-10

**Improved: pick always allowed apps from the library.** In the **Network data use management** policy, **Always allowed apps** now has an **Add from library** list above it. Pick an uploaded app to add its package name. You can still type any package name, for an app that is not in the library.

## v1.139.0 — 2026-11-10

**New, for testing: block data on Samsung devices with Knox.** The **Network data use management** policy can now block data, not only track it. These controls work only on Samsung devices with an active Knox license, and each one says **Samsung Knox only**. Knox is still marked **Coming Soon** while this is tested.

- **Block Wi-Fi data** and **Block mobile data** for every app.
- **Data usage restrictions**: block the device when its use passes a limit. The block lifts when the day, week or month resets.
- **Always allowed apps**: apps that keep their data when the device is blocked, for example ATAK on mobile data.
- **Per-app data usage restrictions**: block one app when its own use passes a limit.
- **Always blocked apps**: block one app on Wi-Fi, mobile data or both, all the time.

The ATLAS agent is never blocked, so a block cannot cut a device off from ATLAS. The device page has a new **Data blocking** line that lists each block in force. On a device without Knox it says **Not enforced** and why.

**ATLAS agent 0.100.0** carries this out. It updates through the library as usual.

## v1.138.0 — 2026-11-09

**New: plugins with an update are at the top of the plugin catalogs.** On **Apps → TPC Plugins** and **Apps → TAKWERX Plugins**, the list now shows plugins with an update first. Next come plugins that are not in your library. Plugins that you already have, with no update, come last.

## v1.137.0 — 2026-11-06

**New: a warning when certificate renewal is not ready.** Devices enrolled outside ATLAS, for example from a TAK Portal QR code, move off a retired CA through certificate renewal. Renewal needs InfraTAK to make ATLAS's renewal account in Authentik and to send TAK Server's list of revoked certificates. If your InfraTAK does not do this yet, or Renewal is off for the deployment, **Admin → TAK Server CAs** and the **Retire** dialog now show a red warning with the cause and what to do.

You can still retire the CA, because connections that an ATLAS policy manages still move. But each device enrolled outside ATLAS then needs a new QR code before you use InfraTAK's **Revoke Old CA**. Usually the fix is to update InfraTAK, then press **Update** for ATLAS.

## v1.136.0 — 2026-11-06

**New: Retire walks you through the steps before a CA rotation.** On **Admin → TAK Server CAs**, the **Retire** dialog now lists what to do first:

1. In InfraTAK, open **TAK Server → Rotate Intermediate CA** and make the new intermediate CA. InfraTAK restarts TAK Server.
2. Check that TAK Server has restarted and is working.
3. Then retire the old CA in ATLAS.

It also warns you not to use InfraTAK's **Revoke Old CA** until every device has moved, because that step cuts off every device still on the old CA.

Turn on both switches, **a new intermediate CA has been made** and **TAK Server has restarted and is working**, to enable **Retire and start re-enrollment**. The audit log records both.

## v1.135.0 — 2026-11-06

**New: a certificate that TAK Server has revoked never renews.** If you revoke a TAK certificate in TAK Server, for example for a lost tablet, ATLAS's certificate renewal no longer turns it into a new one. The connection shows **revoked by TAK Server** on **Admin → TAK Server CAs**, and ATLAS does not try that certificate again.

InfraTAK copies TAK Server's revoked certificates to ATLAS every 5 minutes. ⚠️ Renewal now needs that copy: until your InfraTAK provides it, or whenever it is more than an hour old, certificate renewal waits.

## v1.134.0 — 2026-11-06

**New: Admin → TAK Server CAs shows only your own TAK Server's CAs.** Users can add connections to other TAK Servers on their devices. Those servers' CAs no longer appear in the list, **Retire** refuses them, and certificate renewal leaves those connections alone.

This needs an InfraTAK that gives ATLAS your TAK Server's CA certificates. Until your InfraTAK does, the list shows every CA, as before, and the page says so.

## v1.133.1 — 2026-11-06

**ATLAS plugin 1.7.0 is here, signed for ATAK 5.6, 5.7 and 5.8.** It applies your answers to the two questions on **Retire** (see v1.133.0), so ATAK does not ask the user about the TAK Server's config pref or channels pref during that CA rotation. The plugin updates through the library as usual, and runs once ATAK restarts.

## v1.133.0 — 2026-11-06

**New: decide for the user whether ATAK takes the TAK Server's prefs during a CA rotation.** When a device enrolls for its new certificate, ATAK downloads the TAK Server's profile. If ATAK is set to ask before it imports preferences, the user sees a prompt such as *"Would you like to apply the configuration from enable-channels.pref?"*.

- **Admin → TAK Server CAs → Retire** now opens a dialog that asks **Accept Incoming Config Pref** and **Accept Incoming Channels Pref** (Yes or No, both required).
- The ATLAS plugin applies your answers with no prompt, **only while that device moves off this CA**. Then ATAK's own setting applies again, as the user or a policy set it.
- The channels pref is `enable-channels.pref`. The config pref is any other preference file in the profile. **No** skips the whole file.
- A rotation started before this release has no answers, and ATAK asks as it is set. To give answers, click **Stop** and **Retire** again.

**What it needs:** ATLAS plugin 1.7.0, which is being signed for ATAK 5.6, 5.7 and 5.8. Until it arrives, devices move as before, and ATAK asks as it is set.

## v1.132.2 — 2026-11-06

**Fixed: retiring the CA that TAK Server still signs with would renew a QR-enrolled connection every hour.** Each renewal got a new certificate from the same CA, which was still being retired. Now such a connection renews once, and **Admin → TAK Server CAs** says it stays on that CA because TAK Server still signs with it. It still renews as usual 30 days before its certificate ends.

## v1.132.1 — 2026-11-06

**ATLAS plugin 1.6.0 is here, signed for ATAK 5.6, 5.7 and 5.8.** It lets ATLAS renew a TAK certificate that came from a TAK Portal QR code, with no new QR code (see v1.132.0). The plugin updates through the library as usual, and runs once ATAK restarts.

Renewal also needs an InfraTAK that sets up ATLAS's renewal account. Until your InfraTAK has it, **Admin → TAK Server CAs** says "certificate renewal is not set up on this server".

## v1.132.0 — 2026-11-05

**New: renew TAK certificates from TAK Portal QR codes, with no new QR code.** A TAK client certificate ends after about two years. If a device got its TAK connection from a TAK Portal QR code, ATLAS had no login for it, so the user had to scan a new QR code. Now ATLAS renews it by itself, 30 days before the certificate ends, or while you retire its CA.

- The device proves it holds the certificate. ATLAS then makes a password for that user which works for 10 minutes, and the ATLAS plugin enrolls the connection at once. The user keeps the same TAK identity. ATLAS deletes the password after.
- ATLAS never makes a password for an Authentik administrator or a service account. A refused or failed renewal tries again after a day.
- On **Admin → TAK Server CAs**, these connections now show as their own kind: renewing, renewed, or paused with the reason. Before, the page told you to upload a certificate to a policy that does not exist.

**What it needs, and why it is not active yet:**

- **An InfraTAK update** that makes the `atlas-renewal` account in Authentik and starts ATLAS's renewal container. Until then the page says "certificate renewal is not set up on this server".
- **ATLAS plugin 1.6.0** on the device. It is being signed. Until it arrives the page says the connection renews once its plugin is 1.6.0 or later.

The guide *Configure ATAK and connect to TAK Servers* has a new section, "Connections enrolled outside ATLAS (TAK Portal QR codes)".

## v1.131.1 — 2026-11-05

**Fixed: retiring a TAK Server CA did not reach some devices.** If a device was waiting to enroll when you clicked **Retire** (for example, it had just been given an ATAK Config policy with a login), it never got the list of CAs being retired. It kept its certificate from the old CA and was shown as still on it. Now every device on the retiring CA gets the change at its next check-in, and **Stop** reaches them the same way. Devices on other CAs are not affected.

## v1.131.0 — 2026-11-05

**New: move devices to a new TAK Server intermediate CA, with no new QR code.** When your TAK Server's intermediate CA is rotated, go to **Admin → TAK Server CAs**, choose the old CA, and click **Retire**. You can give an optional **Retire by** date.

- **Connections that enroll with a login:** at its next check-in, each device on the old CA enrolls again for a certificate from the new CA. There is no prompt on the device. A device that has moved stops getting the login.
- **Connections with uploaded certificate files:** the page lists each policy whose client certificate is from the old CA, so you know where to upload a new one. ATAK replaces the certificate on every device under the policy.
- The page shows the devices still on the old CA, the devices on another CA, and the devices that cannot say. **Stop** ends the move.
- ATLAS does not change TAK Server. The guide *Configure ATAK and connect to TAK Servers* has a new section, "Moving to a new TAK Server intermediate CA", with the order of steps on TAK Server.

**New: see which TAK CA each device's certificates are from.**

- The device page's TAK servers table has an **Issued by** column, with the start of the certificate's fingerprint. The CSV export has the full values.
- The device list shows **TAK CA** and the CA's name under each device name. The filter box finds devices by CA.
- When you upload a client certificate to an ATAK Config policy, ATLAS shows which CA issued it.

**ATLAS plugin 1.5.0** is needed for both. A device with an older plugin shows **unknown**, never "moved". The plugin updates through the library as usual.

**Improved: American English everywhere.** The guides, the console, the agent's screens and the README now use American spelling (enroll, license, catalog, color, center, behavior). Guide titles changed with it, for example *Enroll a device*; their addresses are unchanged. Agent 0.99.1 changes only its text.

## v1.130.3 — 2026-11-05

**Fixed: a corrected TAK Server password never reached a device whose enrollment had failed.** If a device's first enrollment failed, for example because of a wrong password in an ATAK Config policy, correcting the password in the policy did not help: that device kept waiting, and only removing and re-adding the connection got it going. Now the corrected password goes to the device once, and it enrolls on its own. A device that fails again with the corrected password still waits for the next change, so a wrong password is never tried over and over.

## v1.130.2 — 2026-11-04

**Improved: the README on GitHub is up to date.** It no longer mentions tags, which ATLAS no longer has, or a policy preview the console doesn't have. It now covers the dashboard, the updates waiting, the audit log, the Admin tabs as they are today, and how a managed device proves itself when it enrolls again. Its video is now the new ATLAS overview. Nothing in the console changed.

## v1.130.1 — 2026-11-04

**Improved: the Guides section is up to date.** Every guide was checked against the current console, and corrected where it had fallen behind.

- **Four new guides:** *Configure ATAK and connect to TAK Servers*, *Get apps from Google Play, TAK.gov and the plugin catalogs*, *Device certificates, recovery and troubleshooting*, and *Compliance*.
- **Corrected:** *Build a policy* (one **Save policy** button, **Save and Apply**, no JSON), *Put a device in kiosk mode* (the **Kiosk app** field, the HOME button, Kiosk wallpaper, ATAK in a multi-app kiosk), *Enroll a device* (enrolling a managed device again), *How policy stacking works*, *Upload and deploy an app*, *Deploy files to devices*, and the others.
- **The FAQ no longer says ATLAS sends no email.** It emails alerts. The troubleshooting FAQ moved into the new certificates and troubleshooting guide.
- *Network requirements* now says it covers an InfraTAK install, and lists one more address the server reaches.
- Lists in the guides and release notes no longer break in the middle of an item, and the dashboard guide's tables now read as lists.

**Fixed: two console notes.** The note after **Test the relay** no longer says ATLAS sends no email. The kiosk's **Show the clock** tip now says the clock is above the dock.

## v1.130.0 — 2026-11-04

**New: see which apps have an update waiting.** An update-check alert (Admin › General) already emails you when a catalog has a newer build than the library. ATLAS now also keeps the list of those updates on screen until you put the newer build in the library.

- **On the Apps page,** an app with an update waiting shows an "update available" badge under its version. Click it to open the catalog where you import the update. Point at it to see which alert found it.
- **On the dashboard,** a new "Updates available" card near the top shows how many apps have an update waiting and lists each update in the same words as the email. Below the list, it shows the update-check alerts that are set up: each one's schedule, whether it is on or off, and its last result.
- Each check refreshes the list, so new updates appear and updates the catalog no longer offers go away. When you put the newer build (or a later one) in the library, its badge and its card line go away at once.
- Only update-check alerts fill the list. Browsing a catalog tab does not.
- If no update-check alert is set up, or all of them are off, the card says so and links to Admin › General to add or turn one on.
- After you update ATLAS, the list is empty until each alert runs its next check. To fill it now, press "Check now" on each alert on Admin › General.

## v1.129.0 — 2026-11-03

**New: Kiosk wallpaper.** The Kiosk policy has a Kiosk wallpaper section: a tablet image, a phone image, and "Also set the lock screen". It works with both multi-app and single-app kiosks.

- While a device is in its kiosk, the kiosk image replaces the Wallpaper policy's image. When the kiosk is removed, the Wallpaper policy's image comes back.
- Leave the section empty and the kiosk keeps the Wallpaper policy's image, as before.
- "Stop the user changing it" and the device ID label still come from the Wallpaper policy.

**Fixed: a newly enrolled kiosk device could show the stock background instead of its wallpaper.** On a device enrolled straight into a kiosk, the wallpaper waited for the setup screen to be closed. The kiosk opened on top of that screen, where nobody could reach it, so the wallpaper waited for up to two hours. Turning the kiosk off and on again uncovered the screen, which is why that worked. A device in a kiosk no longer waits.

**Agent update: 0.99.0.** Devices pick it up automatically.

## v1.128.4 — 2026-11-03

**Fixed: a device's Wi-Fi kept connecting and disconnecting when its network was in a Networks policy.** On every sync the agent deleted each Networks Wi-Fi network and added it again. If that was the network the device was on, the device dropped off Wi-Fi each time and came back seconds later, again and again. It shows most when the Networks policy names the same network as the enrollment QR. The agent now leaves an unchanged network alone. Changing a network in the policy costs one brief reconnect.

**Fixed: removing the enrollment network from a Networks policy could leave a device with no Wi-Fi.** If a device was already on a network when a Networks policy took it over, removing that network from the policy now leaves it saved on the device. A network the policy added itself is still removed, as before.

- Devices updating from an earlier agent keep their network as it is, with no reconnect.
- Until a device has this update, keep the enrollment QR's network out of its Networks policy.

**Agent update: 0.98.2.** Devices pick it up automatically.

## v1.128.3 — 2026-11-03

**Improved: Play sound gets through Do Not Disturb where Android allows it.** If a device's Do Not Disturb blocks alarms (Total silence, or priority-only with alarms switched off), Play sound now switches it to "alarms only" for its 30 seconds, then puts it back exactly as it was.

- On Android 11 to 14 this works whatever Do Not Disturb setting is on.
- On Android 15 and later, Android doesn't let any app override Do Not Disturb that the user turned on themselves. Such a device stays silent and shows the Stop screen. Do Not Disturb with the default settings lets alarms through, so Play sound already rings there.
- "What these do" on the device page now says so.

**Fixed: Play sound during Do Not Disturb could leave the alarm volume at its minimum.** Afterwards, the device's alarm (an alarm clock, for example) could be barely audible. The alarm volume is now always put back where it was, even if the agent stops mid-ring.

**Agent update: 0.98.1.** Devices pick it up automatically.

## v1.128.2 — 2026-11-03

Nothing an operator would see changes in this release. It fixes the automated check that v1.128.1's new device-page help failed.

No agent update is needed.

## v1.128.1 — 2026-11-03

**Improved: "What these do" on the device page explains every button.** It covered only Play sound and Lock screen. It now also explains Check in now, Locate, Export device report and Export policy config, including how long a command waits for a device that's offline (Play sound one hour, Locate six hours, Lock screen three days).

No agent update is needed.

## v1.128.0 — 2026-11-03

**New: a device ATLAS already manages can't be taken over with a leaked enrollment QR.** Until now, anyone holding a valid enrollment QR and a device's serial number could enroll in that device's place, revoking the real tablet's certificate and receiving its policies. Now a device ATLAS already manages re-enrolls in one of two ways:

- **Its hardware proves it is the same tablet.** Many devices can have their secure hardware sign their own serial number or IMEI. These re-enroll as before, with nothing to type.
- **Someone holding the tablet types the security code.** Every other device is held. Its record, certificate and policies stay exactly as they were, and the tablet shows a **Confirm this device** screen. Type the security code from **Admin › Environment** and setup carries on, with the same record and history.

What this means day to day:

- Re-provisioning a tablet that can't prove itself now asks for the security code once, during setup. Emulators and the Tripltek are among these.
- A wrong code uses one of the same 10 attempts the restore screen uses. If they run out, **Reset code attempts** on the device's page lets the tablet try again. It approves nothing by itself.
- While a re-enrollment waits, the device's page says so near the top. A new alert event, "A re-enrollment is waiting for the security code on the tablet", can notify you, and each one is in the audit log. If you aren't re-provisioning that device, leave it: nothing changes, and the request lapses after a day.
- Each device page has a new **Identity** row saying whether its hardware can prove which device it is. It fills in with the device's daily attestation once it runs the new agent.
- Brand-new devices, and devices you pre-registered, enroll exactly as before.

**Agent update: 0.98.0.** Devices pick it up automatically.

## v1.127.5 — 2026-11-02

**New: an alert when an enrolled device enrolls again.** When a device ATLAS already manages enrolls again, ATLAS revokes its old certificate and hands its identity and policies to the new enrollment. That's what a wipe and re-provision does. It's also what it looks like when someone with a leaked enrollment QR and a device's serial number claims that device. Until now the two looked the same. Now:

- Each one is in the audit log, whether or not you have an alert rule for it.
- A new alert event, "An already-enrolled device enrolled again", can notify you. Add a rule for it under **Admin › General**, in **Alerts**. If you didn't just re-provision that device, look at it.

**Changed: a retired device can't enroll again.** A device you retired is refused when it tries to enroll, and the tablet's setup says why. To put a retired tablet back into service, delete its record on its device page, then enroll it as a new device.

No agent update is needed.

## v1.127.4 — 2026-10-31

**Fixed: apps with a managed configuration reloaded it at every check-in.** The agent sent each app its managed configuration again at every check-in, even when nothing had changed, and Android tells the app its configuration changed every time. Gboard showed it most: the on-screen keyboard refreshed as if reloading. The agent now sends a configuration only when it differs from what the device already holds. The same goes for the kiosk launcher's own settings.

- A changed configuration is still sent at the next check-in.
- An app that was reinstalled (Android drops its configuration then) gets its configuration again.

**Agent update: 0.97.3.** Devices pick it up automatically.

## v1.127.3 — 2026-10-31

**Fixed: a policy error held back the agent update.** A device that reported an error applying its policy (for example a managed-configuration key a new Chrome no longer supports) was not offered the newer agent, and would not install one, until the error was cleared. A policy or compliance error no longer stops an agent update.

- A device still checks in twice on its current agent before it's offered another, so a faulty agent build can't be handed update after update.
- Devices on agent 0.97.1 or older make the same check themselves. One with an error needs it cleared once to take this update; after that, errors never block one.

**Agent update: 0.97.2.** Devices pick it up automatically.

## v1.127.2 — 2026-10-31

**Fixed: devices reported an error after a newer app went into the library.** When a newer build of an app (Chrome, for example) stops supporting a managed-configuration key your policy still sets, devices showed an error for it. ATLAS now leaves such keys out of what it sends, since the app no longer reads them, and the error clears at the next check-in.

**New: remove keys an app no longer uses.** On the policy page, an app configuration says which of its saved keys the app's current build no longer declares. Under **Edit**, each of those keys has a **Remove** button, and there's a **Remove all** button when there are several. Saving the configuration drops them from the policy.

- Keys you added by hand as custom keys are still sent, with the type you chose.
- If ATLAS has no record of which keys an app's build declares, it sends every key as before.

No agent update is needed.

## v1.127.1 — 2026-10-31

**Fixed: the dashboard map scrolled over the menu bar.** When you scrolled the dashboard, the map and its zoom buttons were drawn on top of the menu bar at the top of the page. They now pass underneath it, as the maps on device pages do.

**Fixed: a trend chart's scale could read 1, 1, 0.** With a highest value of 1, the middle line was labeled with a rounded 0.5. A chart now has a middle line only where it falls on a whole number.

No agent update is needed.

## v1.127.0 — 2026-10-30

**New: the rest of the dashboard.** Below server resources and status:

- **A summary line:** enrolled devices, how many checked in in the last 24 hours, how many haven't been seen in over a year, how many never checked in, and how many have a last known location.
- **A warning banner** whenever a status tile is red, saying which and why.
- **Fleet by last check-in:** a bar and a table of enrolled devices by when they last checked in: within 24 hours, 1–7 days, 7–30 days, 30 days–1 year, over a year, or never. Above them are new enrollments in the last 24 hours and 7 days, and devices with low battery (under 20 %, seen in the last 24 hours).
- **Groups: active vs stale:** the same bar for each device group, sorted by most stale, most over a year, stale share or size. A device in several groups counts in each. Devices in no group have their own row.
- **Last known device locations:** a map of each device's last reported position. Devices within about 1 km share a dot, colored by the oldest bucket among them. You can switch buckets on and off and filter by group. Select a dot to list its devices.
- **Trends:** ATLAS now takes one reading a day and keeps a year of them. There are charts of devices checked in within 1 hour and 24 hours, devices stale for over 30 days, disk and memory use, and low-battery devices, over 30, 90 or 365 days. The charts start on the day you install this version, because ATLAS has no record of earlier days.

The guide **The dashboard** describes each section.

No agent update is needed.

## v1.126.0 — 2026-10-30

**New: a dashboard, now the page ATLAS opens on.** **Dashboard** is first in the menu, and the ATLAS logo opens it. The device list is still under **Manage**.

- **Server resources:** CPU, memory and disk use for the server ATLAS runs on, as rings that turn amber at 75 % and red at 90 %. Under each ring are the details: the load average, and the amounts used and total.
- **Status:** one tile each for the database, the HTTPS certificate, the device CA, the Google Play and TAK.gov links, open alerts, expired device certificates and stalled enrollments. Green is fine, amber needs attention soon, red needs it now. Gray means not set up (a link you never made) or not readable. A figure ATLAS can't read is never shown as fine.
- **It updates every minute** while it's open, and catches up when you come back to the tab. If an update fails, it says so and shows when its figures are from.
- The **HTTPS certificate** tile works by ATLAS connecting to its own address about once an hour. If the server can't reach its own address, for example behind some firewalls or load balancers, it shows Unknown.
- There's a new guide, **The dashboard**, under Guides.

No agent update is needed.

## v1.125.3 — 2026-10-30

**Fixed: new devices didn't get their ATAK settings, custom toolbar or plugin auto-load.** On a newly enrolled device, the ATAK settings from the policy could be replaced before ATAK was first opened. This happened when a plugin installed shortly after ATAK. When ATAK opened, it had ATAK's default toolbar instead of the custom one, none of the policy's other ATAK settings, and no list of plugins for the ATLAS plugin to load. The agent now keeps sending every ATAK setting until the ATLAS plugin, running inside ATAK, shows that ATAK has read them.

- Devices that already have the problem get the policy's full set of ATAK settings once when the agent updates. Any ATAK setting a user changed by hand on such a device goes back to the policy's value at that point.
- On a device without the ATLAS plugin, ATLAS can't tell when ATAK has read its settings, so each policy change sends every ATAK setting again.

**Agent update: 0.97.1.** Devices pick it up automatically.

## v1.125.2 — 2026-10-30

**Fixed: the console stops loading while many devices download a large app.** Each device downloading an app used to keep one of ATLAS's database connections open until its download finished. With a large app such as Chrome going to many devices at once, the downloads used every connection. The console, device check-ins and scheduled checks then waited and failed, with `QueuePool limit ... reached` in the ATLAS log. A download now gives its connection back before the file starts sending, so any number of devices can download at once while the console keeps working. The same applies to the agent download used during provisioning.

No agent update is needed.

## v1.125.1 — 2026-10-30

**Fixed: the On switch on Admin › General alerts is easier to read.** In the Alerts and Alert recipients tables, the **yes** / **paused** switch is now a white button instead of a blue one, so its green or amber label stands out.

No agent update is needed.

## v1.125.0 — 2026-10-30

**Changed: update-check alerts now run every X days.** The weekday tick-boxes from v1.124.0 are replaced by **every [X] day(s) at [time]**, where X is a whole number from 1 to 365.

- The count starts on the day you save the schedule. For example, every 3 days saved on 30 October runs on 30 October (if the time is still to come), then 2 November, 5 November and so on.
- Changing the schedule with **Change schedule** starts the count again from that day.
- Schedules set in v1.124.0 carry over. Every day stays every day. A single weekday becomes every 7 days on that weekday. Any other pattern becomes every day.
- If ATLAS was down when a check was due, the check runs once when it comes back, and the following checks stay on their usual days.

No agent update is needed.

## v1.124.0 — 2026-10-30

**New: choose when update-check alerts run.** Each alert that watches for newer releases (TAKWERX, TAK.gov or Google Play) now has its own schedule: a time of day and the days of the week.

- Set it when you add the alert on **Admin › General › Alerts**, or change it later with **Change schedule** on the alert's row.
- The row shows the schedule and when the next check is.
- Times are in the console's timezone (**Admin › General › Default timezone**), and daylight-saving changes are handled.
- Existing alerts run every day at 06:00. Before, they ran once a day at whatever time ATLAS last started.
- If ATLAS was down at a scheduled time, the check runs once when it comes back. **Check now** still runs straight away and doesn't change the schedule.

Alerts about devices are unchanged: they are still checked every few minutes and emailed as soon as they're found. No agent update is needed.

## v1.123.0 — 2026-10-29

**New: see Google Play's current version before you import.** Google Play search results on **Apps › Google Play** have a **Play offers** column.

- It shows the version Play currently offers the device chosen under **Download as**, with the version code on hover.
- A badge compares it with your library: **in library**, **update · you have vX**, or **newer in library · vX**.
- Choose one of your own devices to see versions. With the Flagship Smartphone chosen, the column says to pick a fleet device.
- If Play can't be reached, the column says **version unknown**. Search and Import work as before.
- Play can roll a release out gradually, so a download can still bring a different build than the column showed. The imported file is always checked.

**New: an email when Google Play has a newer build of a library app.** **Admin › General › Alerts** can now watch Google Play as well as TAKWERX and TAK.gov.

- Choose one of your own devices for Play to be asked as. Only apps you imported from Google Play are checked, once a day.
- Each newer build is emailed once. If the check can't run, you get one email saying why.

If your network restricts outbound traffic, allow `android.clients.google.com` for the ATLAS server. No agent update is needed.

## v1.122.0 — 2026-10-28

**New: Export policy config.** A button at the top of the device page, beside **Export device report**, downloads one CSV of every policy setting the device receives, for troubleshooting.

- One row per value, with the policy it came from, that policy's version, scope and rank, how it was chosen, and anything it overrode.
- Every policy type is included, App Management too.
- Lists such as Wi-Fi networks and app configurations get a row per field, with a path like `wifi_networks[1].ssid` to filter and sort on.
- Secrets are masked as they are on the page, so a Wi-Fi password shows as ••••.
- The file opens cleanly in Excel. Its name carries the device and the time in UTC.

No agent update is needed.

## v1.121.1 — 2026-10-26

**ATAK preference extracts now work.** This release brings the ATLAS plugin **1.4.0** for ATAK 5.6, 5.7 and 5.8, signed by the TAK Product Center. Devices that install it can use **Extract current pref** in the device page's **ATLAS plugin** window.

- Devices pick up the new plugin wherever a policy installs ATAK, with the build for their ATAK version.
- Until a device's plugin has updated and reported in, the button stays disabled with the reason shown.

No new agent is needed beyond 0.97.0.

## v1.121.0 — 2026-10-26

**New: extract ATAK's current preferences from a device.** The device page's **ATLAS plugin** window has an **ATAK preferences** section with an **Extract current pref** button.

- ATAK writes a .pref of its current configuration, the same as its own "export settings", and ATLAS keeps it on the device page for download until you delete it.
- Each file is named `<DeviceName>.pref_extract.<MMDDYYYY.HH.MM.SS>.pref`, with the time in UTC.
- The plugin exports while ATAK is running. A request made with ATAK closed shows **waiting for ATAK** until it next runs; a failure shows the plugin's reason.
- ⚠️ The file is exactly what ATAK writes, so it can include a certificate password. Only administrators can download it, and every download and delete is recorded in the audit log.
- It doesn't include the device's TAK Server connections: ATAK keeps those outside its settings, so its own export leaves them out too.
- **Needs the ATLAS plugin 1.4.0**, which follows in a later release. Until a device's plugin reports it, the button is shown disabled with that reason.

Agent **0.97.0** is needed; devices update to it on their own.

## v1.120.0 — 2026-10-26

**New: flag devices that still trust a distrusted certificate authority.** In October 2026 the private keys of eight eMudhra intermediate CAs were found to be guessable. Browsers and operating systems have since stopped trusting the root above them, **emSign ECC Root CA - G3**, but Android phones keep trusting it until an OS or Google Play system update removes it. Android 11 to 14 all ship it.

- **Admin › Distrusted CAs** lists the certificates no device should trust. ATLAS ships the eMudhra root and its affected intermediates; you can add your own by SHA-256 fingerprint. Built-in entries can't be removed.
- Every device checks its trusted certificates against the list and reports any it finds, in the system store or installed by the user. The device page's **Compliance rules** window shows what it found, with its **Google Play system update** date and **Conscrypt** version.
- **Compliance › No distrusted CAs trusted** turns this into a rule. A device that fails it is flagged and you're alerted, but by default nothing is suspended, locked or wiped, because the user usually can't fix it. Set **Act on distrusted CAs** to count it toward those actions like any other rule.
- The fix shown is the one for that store: an OS or Google Play system update for a system certificate; removing it under Trusted credentials for one the user installed.

**More secure enrollment.** The enrollment QR code and Knox Mobile Enrollment profile now carry the key that signs every policy, and devices check the server's answer against it. Enrollment through a network that intercepts the connection stops with a clear message, instead of taking policy from the interceptor. QR codes made before this release still work.

**Fixed: devices that stopped applying policy after the agent restarted.** After a reboot or an agent update, a device could fail every sync with "applying the policy crashed" until the agent was restarted another way. Fixed.

Agent **0.96.2** is needed for the certificate report and the enrollment check; devices update to it on their own. Older agents show the rule as not reported.

## v1.119.1 — 2026-10-25

**New: the overflow menu's layout.** **ATAK Config › Custom Toolbars** has an **Overflow menu layout** setting: **Tiles** or **List**. Leave it at **Not managed** and devices keep the layout they have.

- **Import .pref** sets it from the file, along with the toolbars, and says so.
- Devices pick it up without restarting ATAK.

No new agent is needed.

## v1.119.0 — 2026-10-25

**New: custom toolbars from a .pref.** **ATAK Config** has a new **Custom Toolbars** section, below ATAK Core Pref Config.

- **Import .pref** lists the custom toolbars in a file exported from ATAK, by name.
- Rename a toolbar in its box, or **Remove** the ones you don't want (**Put back** undoes it). Save the policy to keep them.
- ATAK's built-in **Default** toolbar is listed but removed to start, because sending it replaces each device's own Default.
- Each toolbar names the plugins its tools come from; devices need those plugins for the buttons to work.
- **Active toolbar** switches devices to one of the listed toolbars. Leave it at None and devices keep the toolbar they're using.
- Devices apply each toolbar once, like other ATAK settings, so a user's own changes to a delivered toolbar stay until you change that toolbar in the policy.

**Fixed: some exported .pref files couldn't be imported.** ATAK writes raw binary into a few of its own internal entries, which made the whole file unreadable. Those entries are now listed as not importable and the rest of the file imports.

No new agent is needed.

## v1.118.1 — 2026-10-24

**New: Clear all values.** **ATAK Config › ATAK Core Pref Config** has a **Clear all values** button that sets every ATAK setting in the policy back to not managed. It asks first. ATLAS stops managing them when you save, and devices keep the values they already have.

**Fixed: settings with several choices, such as Coordinate Entry tabs.** ATAK keeps these as a set of values. ATLAS now shows them as a list of checkboxes rather than a single choice, sends them the way ATAK reads them, and imports all of a .pref file's values for them. Before, setting one in a policy sent ATAK the wrong kind of value, and importing one brought nothing in.

**Fixed: .pref import details.**
- A setting that is empty in the file is listed as left unmanaged, rather than offered and then silently not imported.
- A number written differently from the list's own option (`1.0` for `1.00`) imports as that option.
- The confirmation counts settings, not table rows.

Agent **0.95.1** (231), delivered to devices with this release, sends a changed multiple-choice setting to ATAK; 0.95.0 sent it only the first time.

## v1.118.0 — 2026-10-24

**New: import a .pref file into a policy.** In **ATAK Config › ATAK Core Pref Config**, **Import .pref** reads a preference file exported from ATAK and shows every entry in a table.

- ATAK's own settings are listed with a checkbox each, all ticked, with **Uncheck all / Check all** at the top. Untick anything you don't want, then **Import ticked settings** fills those fields. Save the policy to keep them.
- Entries that aren't ATAK settings (ATAK's internal state, such as map position or dismissed hints, and other apps' settings) are listed separately and aren't imported. A full export is too large to send to devices anyway.
- Entries that would be wrong on another device are **removed, and the table tells you which and why**:
  - `AtakCertificateDatabase`, which makes ATAK re-enroll its certificate after an import and can drop the server connection if the enrollment token has expired;
  - certificate passwords and locations, and the mesh key;
  - sign-in tokens and API keys;
  - TAK Server connections (set those in TAK Server connections);
  - the exporting device's UID and callsign.
- ATLAS also refuses to send the certificate identity, passwords and tokens if they get into a policy some other way, and warns you.
- ATLAS's preferences reach devices whatever a device's **Import Preferences Action** is set to. That setting only affects .pref files a user imports themselves.

**Changed: devices apply each ATAK setting once.** A device now sends ATAK only the settings that are new or changed since it last received them. If someone changes a setting on the device, it stays changed until you change that setting in the policy. Editing a different setting no longer puts it back. When ATAK is reinstalled, the device gets the whole configuration again. This needs agent **0.95.0** (229), which comes with this release.

## v1.117.1 — 2026-10-23

**The devices a policy is assigned to now come first in its Assign to devices list.** On a policy's page, the devices it's already assigned to are listed at the top, then everything else, each part in serial-number order. Groups and tags are listed as before. No new agent is needed.

## v1.117.0 — 2026-10-23

**New: choose the ATAK version before the ATAK build.** In a policy's **App management › ATAK Core and Plugins**, the ATAK Core row now has an **ATAK version** dropdown between the ATAK and its build.

- It lists only the versions that have a build of that ATAK in your library, newest first. If the library only has 5.8, only 5.8 is offered.
- Choosing a version shows only that version's builds.
- **"Always the newest build" now stays within the chosen version.** A policy set to the newest 5.7 build keeps devices on 5.7 when a 5.8 build is uploaded, so plugins built for 5.7 keep working. Change the version in the policy when you're ready to move to 5.8.
- Plugins set to "Always the newest build" are chosen for that ATAK version too.
- Policies saved before this release keep their current behavior (the newest build of any version) until you open and save them, which records the version shown.
- Deleting a pinned ATAK build from the library now moves those policies to another build of the same ATAK version when there is one, as it already did for plugins.

**New: download Content items.** Every item on the **Content** page has a **Download** button that saves it to your computer exactly as ATLAS holds it and sends it to devices. For a data package, that includes any visibility change you made.

No new agent is needed.

## v1.116.2 — 2026-10-23

**New: "Uninstall if withdrawn" for ATAK Core.** In a policy's **App management › ATAK Core and Plugins**, the ATAK Core build now has the same **Uninstall if withdrawn** checkbox as each plugin and each required app. Ticked, ATAK is uninstalled from a device once no policy requires it any more. It's off by default, so nothing changes on existing policies until you tick it.

⚠️ Uninstalling ATAK removes its data on the device. Plugins have their own checkbox; tick theirs too if they should go with it.

No new agent is needed.

## v1.116.1 — 2026-10-23

**Tapping the download notification on a device now shows what's downloading.** While ATLAS is downloading or installing apps or files on a device, tapping its notification opens the same progress screen people see when a device is first set up, listing everything in progress. Before, it only did that during first setup; afterwards it opened the ATLAS status page.

- Opened after first setup, the screen says **Downloads complete** (or **Some downloads didn't finish**) rather than "Setup complete", and closes the same way.
- When nothing is in progress, for example while ATLAS is updating itself, the notification still opens the status page.

Agent **0.94.2** (227), delivered to devices with this release.

## v1.116.0 — 2026-10-23

**New: an email when a plugin in your library has a newer release.** **Admin › General › Alerts** has a new kind of alert, *When a plugin in the library has a newer release*. ATLAS checks once a day and emails you when the catalog has a newer build of a plugin you already hold.

- **Choose the catalog and the ATAK version.** TAKWERX marketplace, for a version such as `5.8.0.CIV`; or TAK.gov (TPC), for an edition (CIV, GOV or MIL) and a version. TAK.gov needs the account linked on **Admin › TAK.gov**.
- **Each catalog is its own alert.** To watch both, add one of each.
- **Each newer build is emailed once.** You hear about it again only when an even newer build appears. Importing the update stops it being reported.
- **"Newer" matches the update badge** on the TAKWERX and TAK.gov tabs.
- **If a check can't run**, for example because no TAK.gov account is linked, you get one email saying why, and no more until it works again.
- Each alert shows when it last checked and what it found, and **Check now** runs it straight away.

See **Guides › Alerts**. No new agent is needed.

## v1.115.0 — 2026-10-22

**New: an audit log of who changed what.** **Admin › Audit log** records every change made through the console or the API, with who made it, where they connected from, and whether it worked or was refused.

- **Changes in plain words.** Saving a policy, retiring or disenrolling a device, putting one in breach mode, uploading or deleting an app, enrollment tokens and QR codes, the security code, certificate settings and every Admin setting are described in words. A policy save names each section that changed and its version, such as *Passcode v3 → v4: min_length changed: 4 → 8*.
- **Secrets are never recorded.** Passwords, PINs, keys, Wi-Fi networks and enrollment secrets show as *changed*, never as their value.
- **Who used the console today:** each person's first visit of the day, when they were last active, and how many changes they made.
- **Find and export.** Filter by person, kind of action, outcome, date, or one device's whole history, and download the result as CSV.
- **Verify chain** checks that no entry was edited or removed outside ATLAS, and says where if one was.
- **Kept for a year by default.** Change it under **Admin › Audit log**: at least 30 days, or 0 to keep everything.

On a standalone install, **From** shows the proxy's address until `TAKMDM_TRUSTED_PROXIES` names it; InfraTAK installs set this already. See **Guides › Audit log**. No new agent is needed.

## v1.114.1 — 2026-10-21

**Fix: the policy editor no longer marks ATAK Core and Plugins as filled in on every policy.** Since v1.112.0, the hidden **Enable automatic error logging** checkbox counted as content, so the green check appeared beside **ATAK Core and Plugins**, or **Kiosk › Multi app** when ATAK lives in the kiosk, even when no ATAK build was chosen. The check now appears only once you choose one. Saved policies weren't affected: the setting was only ever saved for policies with ATAK.

## v1.114.0 — 2026-10-21

**The console now says when a device's certificate has expired.** A device whose ATLAS certificate expired can't reach ATLAS at all, and until now it simply looked like a device that had stopped checking in.

- **Device list:** a **certificate expired** pill beside its last check-in. Hover over it for the date and what can be done.
- **Device page:** a banner at the top says when it expired and what to do. Usually that's to restore it on the device with the security code before a stated date. Otherwise the banner says it has to be set up again: it's past 180 days, it's in breach mode, it has a disenrollment pending, or restoring is turned off.
- **Admin › Certificates:** an expired certificate now reads **expired**, not **valid**.

**New: turn restoring with the security code on or off.** **Admin › Environment › Security code** has a checkbox, *Allow devices with an expired certificate to be restored with the security code*. It's on, as it was in v1.113.0. Turned off, a device with an expired certificate can't come back with the code and has to be set up again. Setting up new devices is not affected.

**New: set how long device certificates last, and when devices renew them.** **Admin › Certificates** now has two numbers you can change: how many days a device certificate lasts (7 to 825), and how many days before it expires a device renews it. They start at your current values (90 and 30), so nothing changes until you edit them. A note below explains what your numbers mean:

- A device renews about every *lifetime − window* days.
- **How long a device can be offline depends on the renewal window, not the lifetime.** A device that goes offline just before it renews has only the window left. So if your devices spend long stretches offline, raise the window.
- A new lifetime applies to certificates issued from then on. A new window reaches every device at its next check-in.

No new agent is needed for any of this.

## v1.113.0 — 2026-10-21

**New: restore a device whose certificate expired, with the security code.** A device that stayed offline past its ATLAS certificate's expiry (90 days) used to be locked out until it was factory reset and set up again. Now, when such a device comes back online, it shows a **Restore this device** screen. Enter the security code from the console's **Admin** page there, and the device is back: same record, same policies, apps and settings, no reset. This works inside a kiosk too.

- **It only works for up to 180 days after the certificate expired.** After that, the device still needs to be set up again.
- **It never works for a device you've given up on:** one that is retired, has its certificate revoked, is in **breach mode**, or has a **disenrollment it hasn't acknowledged yet**. The device is told only that it can't be restored this way.
- **The device itself is required.** The code alone isn't enough; the request is signed with a key that can't be copied off the phone. Each device gets 10 tries.
- **You'll know when it happens:** a new alert event, *A device with an expired certificate was restored with the security code*, can be added to your alert rules.
- **The security code now does more,** so the Admin page calls it the **Security code**, explains both uses, and has a **Regenerate code** button. Regenerating replaces the code at once, for provisioning and for restoring devices. Do it if the code has been shared more widely than you'd like.
- Needs the new agent, 0.94.1, which your devices pick up as usual. A device that has already been offline past expiry runs whatever agent it last had, so this helps devices that take 0.94.1 before they go dark.

## v1.112.0 — 2026-10-20

**New: ATAK session logs, collected by ATLAS.** ATAK can write a log of every session. ATLAS now turns that on and brings the logs back to the console, so when a phone has trouble at launch (for example, losing its TAK Server certificate), the log of that launch is there to download and send to ATAK's developers. You no longer need to catch it by hand on the phone.

- **⚠️ On by default, including for your existing policies.** After this update, every policy that installs ATAK turns on ATAK's **Enable Logcat File** setting (all messages, not only errors) on its devices. ATAK warns that logging has a small performance cost.
- **To turn it off,** open the policy's **App Management › ATAK Core and Plugins** (or **Kiosk › Multi app**, if the policy has a multi-app kiosk) and untick **Enable automatic error logging** beside the ATAK build. ATAK's logging switches off on the device. Where policies disagree, one that unticks it wins over one that has never set it.
- **Where to find them:** a device's **Diagnostics** card now lists its **ATAK session logs**, each with a **download .txt** link. ATLAS sends a copy of the session ATAK is running once it is 10 minutes old, marked *still running*, and replaces it with the whole session after ATAK restarts. It keeps the last 20 per device for up to 14 days.
- **Needs the new agent,** 0.93.0, which your devices pick up as usual. Logs travel through ATLAS, not through the TAK Server, so a phone that has lost its TAK certificate can still send them. ATAK's own upload-to-TAK-Server settings are not changed.
- If ATLAS can't read ATAK's log folder on a device (all-files access not granted), that device's page says so.
- If you set ATAK's **Enable Logcat File** yourself in ATAK Core Pref Config, your setting is used instead of the checkbox. A hand-written ATAK settings document in App Management is never replaced by the checkbox alone.

## v1.111.3 — 2026-10-20

**Security: other websites can no longer act on the console through your browser.** Previously, while you were signed in to ATLAS, a page on another site could quietly submit some of the console's forms, such as retiring enrollment tokens or stopping agent updates. This mostly affected deployments that sign in with the browser's own login prompt instead of Authentik. Those requests are now refused. Nothing changes in how you use the console, and scripts calling the API are unaffected.

**Releases are now signed.** Each ATLAS release on GitHub carries a signature from the ATLAS release key. Once InfraTAK's ATLAS module is updated to check it, a box will refuse to install or update to a release that isn't signed by that key, even one that appears on GitHub.

## v1.111.2 — 2026-10-18

**Duplicate policy is a button.** It now looks like the **Save policy** button beside it, instead of plain link text. It works as before; with unsaved edits on the page it still asks before leaving.

## v1.111.1 — 2026-10-18

**Fix: the ATAK section in Kiosk › Multi app fits its card.** With a multi-app kiosk on, ATAK Core and the plugin rows no longer spill past the edge of the policy editor. Each setting now shows its description above its controls, and the build pickers fill the width. The ATAK tile and any plugin companion tiles are now listed under **ATAK and plugins** rather than **Other apps**.

## v1.111.0 — 2026-10-18

**New: Duplicate policy.** A saved policy now has a **Duplicate policy** button in the bottom bar, after **Save policy** (**Duplicate template** on a template). It opens **New policy** filled in with every saved setting of the original, named "Copy of [Policy Name]", with the same description. Rename it if you like; nothing is created until you click **Create policy**.

- **Not carried over:** assignments and deployment state. The copy starts unassigned and uses the deployment choice on the new-policy page.
- **Saved settings only:** unsaved edits to the original aren't copied, and the page warns before you leave with unsaved changes.
- **TAK Server passwords come with it,** without ever being shown on the page.
- Breach mode can't be duplicated.

**Kiosk launcher settings moved into Multi app.** The search bar, clock, Zulu row and screen orientation settings for the kiosk home screen are now in **Kiosk › Multi app**, below the home screen designer, and the separate **Launcher** page is gone. They only apply to a multi-app kiosk, so they show only while **Enable multi-app kiosk** is on. Existing policies keep their values.

## v1.110.1 — 2026-10-18

**Fix: a plugin's companion app now shows in the kiosk home screen designer.** In **Kiosk › Multi app**, choosing a plugin that carries a companion app (such as TAK Beacon) now adds the companion's tile to the designer straight away, so you can place it or dock it. Removing the plugin takes the tile with it. The companion is installed at the build that came with the plugin, and **Other apps** no longer offers it separately, so it can't end up with two tiles. Before this fix the companion still got a tile on the device, in the first free spot, but you couldn't see or place it in the designer.

## v1.110.0 — 2026-10-18

**New: companion apps that come inside ATAK plugins are installed by ATLAS.** Some plugins carry the app they work with inside themselves. TAK Beacon is one: it carries the TAK Beacon app. Until now the plugin installed that app from inside ATAK, which asks the user to confirm and needs them to let ATAK install apps.

- **Found on upload:** when you upload or import a plugin, ATLAS finds any app inside it and adds it to the Apps library as an app of its own. The library labels it **Companion of** the plugin, and the plugin's versions list says which companion each build carries. The upload message says what was found, or why an app inside the plugin was skipped (for example, a different signer from the copy already in your library). A skipped companion never stops the plugin from being added.
- **Installed with the plugin:** a policy that installs the plugin now also installs its companion, at the build that came inside that plugin build, just before the plugin. The plugin finds its app already there and never asks the user. "Always the newest build", **Uninstall if withdrawn** and automatic updates follow the plugin. If a policy lists the companion itself, your entry wins.
- **Plugins already in your library** are checked for companions once, the next time ATLAS starts.
- **Deleting:** deleting a companion warns that its plugins will start asking users to install it themselves. Deleting a plugin keeps its companion in the library.

**New: ATAK and its plugins inside the multi-app kiosk.** In the policy editor, turning on **Enable multi-app kiosk** moves the ATAK and plugin pickers into **Kiosk › Multi app**, under **ATAK and plugins**, above your other apps. App Management › ATAK Core and Plugins shows a link to them while they're there, and they move back when the multi-app kiosk is off.

- **ATAK gets a tile** in the home screen designer as soon as you choose an ATAK build. Its build is always the one you chose; the tile only sets where ATAK sits.
- **Plugins never get a tile.** They run inside ATAK. A plugin's companion app gets a tile of its own, in the first free spot, which also lets it open in the kiosk. Place it yourself in the designer if you want it somewhere else.
- **Plugins can't be kiosk tiles any more.** The kiosk's app list no longer offers them, and a kiosk saved with a plugin as a tile is refused with a message pointing to ATAK Core and Plugins. A policy that already has one shows a warning on that row.
- **Older kiosk policies** that placed ATAK as an ordinary tile open with it in the ATAK row, at the same spot. If ATAK Core was empty, the tile's build fills it on your next save. If the two named different builds, the page says so and keeps ATAK Core's, which is what devices already install.
- The standalone single-category kiosk policy (Policies › Advanced) is unchanged: there ATAK is an ordinary tile with its own build.

No agent update is needed.

## v1.109.1 — 2026-10-18

**An introduction video.** The README on GitHub now opens with a short video tour of ATLAS: [watch it on YouTube](https://youtu.be/6nZLPP671kE). Nothing in ATLAS itself changes.

## v1.109.0 — 2026-10-17

**New: custom configuration keys for any app.** The **App configuration** window in the policy editor now has a **Custom keys** section for every app, including apps that declare no managed configuration.

- **What a custom key is:** add a key by its name, as the app's own documentation spells it. Choose its type (**Text**, **True/false** or **Number**) and enter its value. ATLAS sends it to the device as that type, so an app reading a true/false or a number gets the real value, not text.
- **Checked before saving:** a key needs a name and a value, can't be listed twice, and a Number must be a whole number. A key the app already declares has its own control above, so it can't also be added as a custom key.
- **Clearly marked:** saved custom keys show as "(custom key)" on the policy and on the device page.
- **Only for apps that read them:** ATLAS delivers the key, but an app uses it only if it was written to read it. A key the app never reads is ignored silently.
- **No agent update needed.**

## v1.108.4 — 2026-10-16

**App configuration windows stay open on a stray click.** In the policy editor, the **App configuration** and **Plugin settings** windows no longer close when you click outside them, so a half-finished managed configuration isn't lost. Close them with their own buttons, as before. Other windows behave as they always have.

## v1.108.3 — 2026-10-15

**App pickers in the policy editor are sorted by app name.** The dropdowns for **Required apps** and **ATAK plugins** now list apps alphabetically by the name shown first in each option, ignoring upper and lower case, instead of by package name. The editor's other app pickers (kiosk apps, app configurations, ATAK Core) follow the same order. It's the same order as the Apps library.

## v1.108.2 — 2026-10-15

**Lifecycle moves to the bottom of the device page.** It's no longer a card in Records. It's now its own section at the very bottom of the device page. It lists the enrollment state, the enrolled date, and any breach or factory-reset times, followed by **Breach mode**, **Disenroll and factory reset**, and **Retire** (or **Delete permanently** for a retired device) directly on the page. They're no longer behind a Details window. Each still asks you to type the serial number to confirm. The device report's lifecycle CSV is unchanged.

## v1.108.1 — 2026-10-15

**The Apps library is sorted by app name.** The list on **Apps** now opens in alphabetical order of the name shown, ignoring upper and lower case, instead of by package name. The App name header shows the sort arrow; click it to reverse the order. An app's opened versions panel stays under its app when you re-sort.

## v1.108.0 — 2026-10-15

**New: "Uninstall if withdrawn" for ATAK plugins.** In App Management › ATAK Core and Plugins, each plugin row now has the same **Uninstall if withdrawn** checkbox as a required app. When it's ticked and no policy requires that plugin any more, devices uninstall it. When it's left unticked, a withdrawn plugin stays installed, as before. Nothing changes for existing policies until a box is ticked.

## v1.107.0 — 2026-10-15

**New: the EULA is shown on devices, and must be accepted.** The EULA on **Admin › End-user license agreement** was stored but never shown to anyone. Devices now show it full screen.

- **Generic or Custom.** Choose **Generic EULA** for a ready-made agency-owned device agreement, with your agency's name filled in from the **Agency Name** box beside the dropdown. That box starts with the name ATLAS was installed with, and you can change it. Choose **Custom EULA** to write your own, as before. A preview shows exactly what devices will see.
- **Nothing changes until you choose.** Upgraded servers start on Custom with an empty box, which means no EULA.
- **Who sees it:** every enrolled device, at its next check-in once a EULA is set, and again whenever the text or the agency name changes. It appears after the device's own setup screens, before ATLAS's Setup screen. In a kiosk it stays on top.
- **Rejecting is deliberate, and resets the device.** "I Do Not Agree" leads to a warning that rejecting factory-resets the device and is not reversible. Then comes a final **CONFIRM REJECT AND RESET PHONE**, with **NO, Return to EULA** in green and **YES - REJECT AND RESET PHONE** in red. Only the red button rejects. The device is then disenrolled exactly as **Disenroll** on the device page does it: factory reset, Factory Reset Protection cleared, certificates revoked, and the record removed. A device that rejects while offline is reset as soon as it reconnects.
- **New alert:** "A device's user declined the EULA".
- **Needs agent 0.92.0,** included in this release.

**Clearer: the agent signature checksum.** **Admin › Environment** now shows the checksum QR codes actually use, normally taken from the uploaded agent build, instead of "(unset)". It only reads as a problem when something really is wrong.

## v1.106.1 — 2026-10-14

**Fixed: editing an ATLAS store.** Saving a store failed whenever an app stayed on it, for example when unticking one app and keeping the rest, or changing an app's build. Stores now save any edit, and devices pick up the change as before.

## v1.106.0 — 2026-10-14

**New: the ATLAS store inside a multi-app kiosk.** A multi-app kiosk can now let its user install approved apps from the ATLAS store. Turn on **Allow the ATLAS store** under **Kiosk › Multi app**.

- **Approved apps are the store's apps.** The policy must also choose an ATLAS store in **App Management › App catalog**; ATLAS won't save the switch without one. Adding apps to that store, or removing them, changes what the kiosk allows with no policy edit. ATAK plugins are never offered to a kiosk.
- **On the device:** an app the user installs from the store gets a tile in the first empty space on the kiosk screen, and a new page is added when the screen is full.
- **Removing:** the user can remove an app they added, from the ATLAS console's Apps screen. Apps the policy requires can't be removed this way.
- **Leaving the store:** when an app is taken out of the store, devices that added it uninstall it at their next check-in. Only apps the user added are uninstalled this way, never ones the policy requires.
- **Switch off:** with the switch off, a multi-app kiosk no longer shows store offers at all.
- **Visibility:** the device's **Apps** card counts the apps added from the store, and its Details window lists them.
- **Needs agent 0.91.0,** included in this release.

## v1.105.0 — 2026-10-14

**New: filters on the device list.** Next to the search box on **Manage › Devices** there are now four dropdowns: **Type**, **Group**, **Model** and **Compliance**.

- **How they combine:** use them together and with the search; a device shows only when it matches all of them.
- **Options:** each dropdown lists only what your fleet actually has. Group also has **No group**, and a device in several groups appears under each of them.
- **Model column:** the Model column, and the Model dropdown, now show the device's common name with its model number, for example "Galaxy Tab S10 FE (SM-X520)".

## v1.104.2 — 2026-10-14

**Clearer arrows in the policy editor's side panel.** Sections with sub-pages now show a proper arrow that points right when closed and down when open. The old one was small enough to look like a dot.

## v1.104.1 — 2026-10-14

**The policy editor's sections, re-sorted.** The side panel now lists related sections together: Password, Restrictions, Compliance; Networks, Web Filtering, Network data use management; App Management, ATAK Config, File management, Kiosk; Wallpaper, Customizations; Tracking and fencing; then Knox Configurations, which is still coming soon. The sections themselves haven't changed.

## v1.104.0 — 2026-10-14

**New: "Always the newest build" for an app in a policy.** In App Management, every app's build list under **Required apps**, **ATAK Core** and **ATAK plugins** now starts with **Always the newest build (now …)**. Choose it, and the policy keeps that app current without being edited again.

- **Each device gets the newest build it can run.** Builds that need a newer Android or a different CPU type are skipped. An ATAK plugin gets the build for the ATAK version the device runs, or the newest build for an older ATAK that it can still load, never one for a newer ATAK.
- **New builds roll out automatically.** When a newer build reaches the library by upload, Google Play, F-Droid or TAK.gov, those devices get it at their next check-in.
- **It's set per app, in the policy.** Apps that name a specific build behave exactly as before, and new rows still start on a specific build. The device's Apps window marks a build chosen this way as "(newest)".

## v1.103.1 — 2026-10-14

**Edit a group's description on its page.** A group's page now has a **Description** field under **Name**, saved with the same **Save** button. The group list shows the new description, and clearing the field removes it.

**The product name in the footer.** Every page's footer now reads "ATAK Tactical Lifecycle & Administration System" above the version number.

## v1.103.0 — 2026-10-13

**New: upload a file into an app's configuration.** Some apps ask for a file, such as a certificate, as a text setting. TAK Beacon's **client certificate** and **trust store** are examples. Those settings now have an upload control in App Management › App configurations, so you no longer paste the file's text.

- **Which settings:** any text setting whose key ends in `_base64`, or that names a `.p12`.
- **Checking a certificate:** fill in the certificate's password setting first. ATLAS then checks that the password opens the `.p12` and shows its name and expiry, so a wrong password is caught at upload, not on the device.
- **What you see:** the file appears by name everywhere: in the editor, on device pages, in summaries and in exports. Its contents are only sent to the devices. **Remove file** clears it, and pasting still works for anyone who prefers it.
- **A removed file:** if an uploaded file is no longer stored, ATLAS leaves that setting out for devices; it does not send a broken value.

## v1.102.3 — 2026-10-12

**Search when assigning a policy.** Under **Assign to devices**, the device and group lists each have a search box. Type part of a device's name, serial or model, or part of a group's name, to narrow the list. When a search uses several words, every word must match. Devices and groups you've already ticked stay selected even while a search hides them, and pressing Enter in a search box doesn't apply the form.

## v1.102.2 — 2026-10-12

**Phone number on the Device info card.** A device's Device info card now shows its phone number when the device reports one. The Details window still explains why a number is missing.

## v1.102.1 — 2026-10-12

**Device name at the top.** The device name field is back at the top of the device page, just under the title, instead of inside the Device info window.

## v1.102.0 — 2026-10-12

**New: a cleaner device page.** Every section of a device's page is now a card showing a few key numbers. Its full detail is one click away under **Details**.

- **Cards in four groups:**
  - **Device:** info, location with its map, groups, compliance rules, and the policies reaching the device.
  - **Apps and files:** apps, files, ATLAS plugin, web filter, and the device package list.
  - **Effective policy:** one card per category.
  - **Records:** identity, custom attributes, diagnostics, and lifecycle.
- **Details windows:** tables you can sort by any column, each with its own **Download CSV**. Lists such as Wi-Fi networks, required apps and app configurations get their own tables, one row each. They are no longer packed into a single cell.
- **Apps:** the Apps card replaces App Management's separate entry. Its window lists each app's name, package, version and status, the blocked and allowed apps, and app configurations.
- **Controls:** renaming, re-ranking or removing a policy, editing attributes, collecting logs, requesting the package list, and breach, disenroll and retire are all inside their card's window. Each works as before.
- **Actions bar:** **Check in now** now sits with Play sound, Lock screen and Locate.

**New: Export device report.** A button at the top of the device page downloads a ZIP with one CSV per table on the page. It includes a summary of the device, and every policy category and list. Times are in UTC. Location history is left out, because it has its own export.

**Changed: Wi-Fi passwords are hidden.** They no longer appear on the device page, in policy summaries or in any export. The policy editor still shows them.

## v1.101.1 — 2026-10-12

**Fleet inventory column order.** The report and its CSV now list Category, Name, Manufacturer, Model, Serial, IMEI 1, IMEI 2, Phone number, Carrier, OS, Agent, State, Last check-in and Enrolled, in that order.

## v1.101.0 — 2026-10-12

**New: more in the Fleet inventory report.** **Reports › Fleet inventory** now also shows each device's **Category** (smartphone or tablet), **Manufacturer**, **IMEI 1**, **IMEI 2**, **Phone number** and **Carrier**. The CSV download includes them too.

**Fixed: sorting tables by date or version.** Clicking a column header sorts by that column, and clicking again reverses it. An arrow shows the column and direction. This applies to every sortable table in the console:

- **Dates and versions:** these now sort correctly. Before, every date in a column counted as the same year and tied, and 0.90.10 sorted before 0.90.4.
- **Empty cells:** these always go to the bottom, in either direction.

## v1.100.2 — 2026-10-12

**The app library jumps to the versions you opened.** On the Apps page, clicking **N versions in the library** now scrolls the page to that app's version list, instead of leaving it further down the page.

## v1.100.1 — 2026-10-12

**Agent 0.90.4.** A tablet whose Play Store is disabled by policy now still reports the Play Store's version. Once the agent has updated, each tablet sends its corrected profile at its next check-in, so Google Play downloads made **as** that tablet use its real Play Store version.

## v1.100.0 — 2026-10-12

**Fixed: Google Play downloads "as" a tablet with the Play Store disabled.** If a policy disables the Play Store on your tablets, Google Play downloads made **as** one of those tablets came back empty for every app ("The download produced no APK"). Those downloads now work. Nothing needs to change on the tablets.

**New: see which device a Google Play build was downloaded as.** Every build downloaded from Google Play now records the device chosen under **Download as**:

- **Apps page:** the build list has a **Downloaded as** column.
- **Policy editor:** build pickers show it next to the version, for example "· for Galaxy Tab S10+ 5G (SM-X828U)".

Builds downloaded before this update are filled in from their download record. Builds that were uploaded by hand or came from another source show nothing.

## v1.99.2 — 2026-10-12

**Clearer Google Play download errors.** When Google Play hands back no APK, the error now quotes what Play's download tool reported, after the usual "Play may not offer this app" advice. Previously that detail was dropped, which made a device under **Download as** that fails for every app impossible to diagnose. The linked account's email and token are never shown.

## v1.99.1 — 2026-10-12

**Guides brought up to date.** *Put a device in kiosk mode* now covers the **Enable multi-app kiosk** switch, built-in apps and the build-compatibility warning; *Building a policy* and *How policy stacking works* explain changing a rank from a device's or a group's page.

## v1.99.0 — 2026-10-12

**New: change ranks on a group's page.** On a group's page, every policy and profile assigned to the group now has an editable rank with **Save**. The new rank applies to every device in the group, and the higher number wins. Devices pick it up at their next check-in.

## v1.98.0 — 2026-10-12

**New: change a policy's rank from the device page.** In **Policies reaching this device**, the rank of a policy or profile assigned directly to that device is now a box you can edit and save. The higher number wins, and the device picks the change up at its next check-in. This lets you re-rank one device without changing the rank for every device the profile is assigned to.

A policy that reaches the device through a group or a tag still shows its rank and where it comes from, but can't be changed here, because that would change it for every device in the group or tag.

## v1.97.1 — 2026-10-12

No visible changes: groundwork for a setting still being tested on devices.

Agent 0.90.3.

## v1.97.0 — 2026-10-12

**New: an Enable multi-app kiosk switch.** A kiosk policy's **Multi app** section now starts with **Enable multi-app kiosk**. Off, the app list and the home screen designer are hidden, and saving the policy that way removes its multi-app kiosk. A policy that already has kiosk apps opens with it on. The settings a kiosk user can change stay visible either way, because blocking volume, brightness, Wi-Fi or Bluetooth still applies to a single-app kiosk.

**Fixed: Multi app showed as set up on every policy.** The green tick beside **Multi app** now appears only when the policy actually has a multi-app kiosk.

**Changed: one list when assigning to a group.** A group's **Assign** list is now one list of policies, A to Z, instead of separate Profiles and Policies headings.

## v1.96.1 — 2026-10-12

**Fixed: the Device Settings volume showed "$pct%".** On a kiosk's Device Settings screen, the volume level now shows as a percentage.

Agent 0.90.2.

## v1.96.0 — 2026-10-12

**New: place the Device Settings and Power tiles on a kiosk home screen.** The switches for what a kiosk user can change (night mode, brightness, screen timeout, volume, flashlight, Wi-Fi, Bluetooth, Radios off and Power off) have moved from Peripheral Settings into **Multi app**, just below the layout.

- **The tiles:** switch any of them to **User can change** and a **Device Settings** tile appears in the layout straight away. **Power off** adds a **Power** tile too.
- **Arranging:** drag either tile to any cell or into the dock, like any app. Turn the switches off and the tiles leave the layout.
- **Existing kiosks:** kiosks that already offer these controls get their tiles placed in the first free cells. Open each one to move them where you want them.
- **Single-app kiosks:** setting volume, brightness, Wi-Fi or Bluetooth to **Blocked** still locks it on a single-app kiosk; those switches are now under Multi app.

## v1.95.0 — 2026-10-12

**New: Safe search in Web Filtering.** A Web Filtering policy now has a **Safe search** switch. With it on, Google, Bing and DuckDuckGo only return safe results, and YouTube runs in restricted mode, whatever each user has set. It works on the whole device, in every browser and app, through the ATLAS filter, and Chrome also enforces it itself.

- **YouTube restricted mode:** Moderate (the default) or Strict. Strict hides more, including some ordinary videos.
- **Works on its own:** Safe search needs no allowed or blocked sites, and works alongside them. A site you block stays blocked.
- **Stacked policies:** if any policy reaching a device turns Safe search on, it is on, and the stricter YouTube level applies.

ATLAS filter 0.2.0.

## v1.94.2 — 2026-10-12

**Fixed: app names on crowded kiosk home screens.** On a phone with 7 rows, v1.94.1 left no room for app names at all, and at 5 rows the bottom of letters such as "p" was still cut off. When a row is tight, the space around each app now narrows first, so the name always keeps a full line at its normal size and the icon takes what is left.

ATLAS launcher 0.17.1.

## v1.94.1 — 2026-10-12

**Fixed: app names were cut off on a kiosk's home screen.** On a phone with many rows, each app's name showed only as a sliver below its icon. Icons now shrink to fit the row, to no smaller than about two-thirds of their full size, so the name always keeps a line; with room to spare, icons stay full size and names get two lines. The dock was not affected.

ATLAS launcher 0.17.0.

## v1.94.0 — 2026-10-12

**The scrolling grid is retired: every multi-app kiosk is a Phone or Tablet layout.** In a kiosk policy's **Multi app** section, **Layout** offers **Phone** and **Tablet** only, and a new kiosk starts as a Phone, 4 columns by 5 rows.

⚠️ **Existing scrolling-grid kiosks are converted when you install this update.**
- **What changes:** each such kiosk policy, profile sections included, gets a new version as a Phone layout, noted "Converted to a Phone layout: the scrolling grid is retired". Its earlier version stays in the policy's history.
- **The layout:** its column count is kept where a phone allows it (3 to 5), it gets 5 rows and as many pages as its apps need, and docked apps stay docked.
- **On devices:** their home screen redraws as pages at their next sync.
- **Arrangement:** apps take the cells in their list order. Open each converted kiosk to drag them where you want them.
- **A kiosk with too many apps for 5 Phone pages** is left as it was. It still shows as before on its devices, and the editor asks you to add a page or dock some apps when you next open it.

Through the API, a multi-app kiosk saved without a layout is now a Phone layout too.

## v1.93.0 — 2026-10-12

**New: drag apps into the kiosk's dock.** In a kiosk policy's **Multi app** section, the Dock checkbox beside each app is gone. Below the home screen there's now a **Dock** row of four slots, for every layout, including the plain scrolling grid.

- **Dock or undock:** drag an app into the dock to dock it. Drag it back onto the home screen to undock it.
- **Reorder:** drag apps along the dock.
- **Keyboard:** with an app selected, **D** docks or undocks it, and the left and right arrow keys move it along.
- **Limit:** the dock holds up to four apps.
- **Scrolling grid:** the apps now show in their scrolling order, and dragging one onto another moves it there. This replaces the separate home screen preview.

**Fixed: a docked app also appeared in the scrolling grid.** On a kiosk without a designed layout, a docked app showed both in the dock and among the other apps. It now shows only in the dock, and search results leave it out too.

Existing kiosk policies keep their docked apps. A policy that docks more than four asks for some to be moved out of the dock the next time it is saved; until then, devices dock the first four and show the rest with the other apps.

ATLAS launcher 0.16.0.

## v1.92.1 — 2026-10-11

**Fixed: a multi-app kiosk pulled users out of the app they opened.** Each time the device synced with the server, about once a minute, the kiosk home screen came back to the front. Someone using Chrome or Gmail from a kiosk tile was sent back to the home screen mid-task. The home screen now stays put while the user is in one of the kiosk's apps. A change to the kiosk policy still appears on the home screen without interrupting them. A single-app kiosk is unchanged.

Agent 0.90.1.

## v1.92.0 — 2026-10-11

**New: put the device's own apps on a multi-app kiosk.** A kiosk tile no longer has to be an app uploaded to the library. In a kiosk policy's **Multi app** section, the app list has a **Built-in** group: Chrome, Gmail, Maps, YouTube, Drive, Calendar, Photos, Contacts, Phone, Messages, Clock, Calculator, Files, Keep, Meet and Google. **Other built-in app…** takes any other app by its package name, such as a Samsung phone's own dialer.

- A built-in tile uses the app already on the device. ATLAS never installs it, so a library build made for a different Android version can't block it.
- If the device has the app switched off from setup, the agent switches it back on. An app hidden by the policy's blocklist stays hidden.
- To use a library build instead, pick it in the tile's build list. Every app's build list also offers **Built-in: the device's own app**.
- The policy page names any device that doesn't have a built-in app the kiosk places. That device's home screen leaves the tile out.

**New: a warning when a policy names a build some of its devices can't install.** The policy page and the profile editor list each app build that needs a newer Android than some of the devices the policy reaches, and name those devices. It's a warning only, and nothing is blocked.

**Setup carries on by itself past failures that can't be fixed.** When everything left on the device's setup screen is a failure that retrying won't change, such as an app built for a newer Android, the screen counts down from 10 and continues as if **Continue anyway** were tapped. **Stay here** stops the count. Failures that a retry might fix still wait for someone at the device.

Agent 0.90.0.

## v1.91.0 — 2026-10-11

**New: design the multi-app kiosk home screen.** In a kiosk policy's **Multi app** section, choose a **Layout** of **Phone** or **Tablet** and the home screen becomes pages of a grid you arrange yourself. The users swipe between the pages.

- **Grid size:** choose the columns and rows within reason for the device. Phone: 3–5 columns and 4–7 rows (starting at 4 × 5). Tablet: 4–8 columns and 3–6 rows (starting at 6 × 4).
- **Arranging:** drag each app to the cell you want. Dropping it on another app swaps the two, and dropping it on a page's tab moves it to that page. With the keyboard, focus an app, then the arrow keys move it and Page Up / Page Down change its page.
- **Pages:** **Add page** gives up to 5. A page can only be removed when it is empty, and every page needs at least one app.
- **Docked apps** stay in the strip below the grid, on every page.
- **Placing automatically:** new apps, and the ATLAS console and Device Settings tiles, take the first free cell.
- **On the device:** a search still finds apps on every page. An app that isn't installed leaves its cell empty, so the rest of the layout stays where you put it.
- **Existing kiosks:** choosing **Scrolling grid (not designed)** keeps the home screen you have today, and existing kiosk policies stay that way until you choose a layout. The grid columns setting has moved here from the Launcher section.

Agent 0.89.0 and ATLAS launcher 0.15.0.

## v1.90.4 — 2026-10-11

**Agent updates can no longer be blocked by an agent fault.** If the agent crashed while applying a device's policy, it never reached the step that installs agent updates, so a device could get stuck on a faulty agent even when the fixed one was published. That happened to Android 11 devices with Bluetooth on Keep on: they couldn't take the agent that fixed it until the policy was removed. From this agent on, a crash no longer stops an offered update from installing.

- The device's page now shows **Agent fault: its last sync crashed**, with the error, until a sync completes without crashing.
- A device still on an older agent and stuck this way needs the setting that trips it relaxed once to reach this version.

Agent 0.88.3.

## v1.90.3 — 2026-10-11

**Removed from view: three unfinished kiosk settings.** v1.90.2 showed **Designed for**, **Grid rows** and **Pages** in a kiosk policy's Launcher section. They belong to a kiosk layout designer that isn't finished, and devices ignored them. They're hidden until it is.

## v1.90.2 — 2026-10-11

**Fixed: Bluetooth "Keep on" on Android 11 devices.** On Android 11 the agent lacked a Bluetooth permission that version needs, so holding Bluetooth on failed with "Need BLUETOOTH permission", and that failure stopped the device's whole policy from applying. The kiosk's Bluetooth switch had the same fault. Both now work. Separately, a radio the agent cannot switch is now reported on its own and no longer stops the rest of the policy. Agent 0.88.2.

## v1.90.1 — 2026-10-11

**BLU devices are now recognized.** The device catalog adds BLU's range (317 models), so a BLU device shows by its product name and as a phone or tablet. The B140DL shows as **BLU View 3 (B140DL)**. The catalog was also refreshed from Google's latest list, which adds a few recent Samsung, TECNO, Xiaomi and vivo models.

## v1.90.0 — 2026-10-11

**New: device variables. One policy, a different value on every device.** Write `${device.name}` or `${attribute.Unit}` in a setting and each device receives its own name or Unit in its place, so a fleet of trackers needs one policy rather than one each. See the new guide **Give every device its own callsign**.

- **Variables:** `${device.name}`, `${device.id}`, `${device.serial}`, `${device.model}`, and any custom attribute by its exact name, such as `${attribute.Unit}`. A variable can sit inside other text.
- **Where:** text settings in **App Management › App configurations** (AndroidTAKTracker's callsign, for example, including inside a JSON setting), and **ATAK Config** core and plugin settings, such as ATAK's own callsign.
- **Insert device variable…** sits beside every text setting. Saving refuses a variable that does not exist, a custom attribute you have not created, or a variable in a number or true/false setting.
- **When a device has no value**, that one setting is left out for it and the app keeps its own default. ATLAS never sends the `${…}` text or an empty value. The device's page says which setting is waiting for what.
- **Preview device variables** on a policy's page shows, across every device it is assigned to, how many have a value for each setting and which do not, plus any value several devices would share, such as two trackers with one callsign. Pick a device to see exactly what it would receive.
- **Changes follow the device:** renaming a device or changing one of its attributes sends the new value on its next check-in.
- An attribute a policy uses can no longer be deleted; ATLAS names the policies to change first.

**New: names and attributes in bulk.** On **Fleet › Devices**, **Download CSV** gives every device's serial, model, name and custom attributes. Fill it in and **Preview import** lists every change before anything is applied. A blank cell clears a value; a column left out of the file is not touched.

**Secrets kept off the screen.** App and ATAK settings whose name says password, token, secret or similar now show as `••••••` in the policy's version history, the policy list, previews and the device page. Devices still receive the real value.

## v1.89.2 — 2026-10-10

**Web Filtering recovers in seconds.** If the ATLAS filter is force stopped (for example over adb), the agent now restarts it straight away instead of at its next check-in, which left the device unfiltered for up to about two minutes. Agent 0.88.1.

## v1.89.1 — 2026-10-10

**Fix: blocked sites were still reachable.** Two things were wrong, both fixed:

- **A site name now covers the whole site.** `youtube.com` in Blocked sites blocks youtube.com, www.youtube.com, m.youtube.com and every other subdomain. Before, it blocked only the bare name, and browsers go straight to www. or m. Lists you have already saved take the new meaning; nothing needs re-entering.
  - **.example.com** (leading dot) is that exact name only.
  - **\*.example.com** is the subdomains only, not example.com itself.
- **Chrome now receives the lists.** Its filtering was not reaching devices, and devices with Web Filtering showed as Degraded. They return to compliant on their next check-in.

The ATLAS filter app updates to 0.1.1 by itself.

## v1.89.0 — 2026-10-10

**Web Filtering now covers the whole device.** A policy with Allowed or Blocked sites now also installs the **ATLAS filter** app, and the ATLAS agent keeps it running as the device's always-on VPN. Every app's site lookups pass through it, not just Chrome's. Chrome keeps its own filtering as well.

- The device page has a new **Web filter** section. It shows whether the device is filtering, which lists it is running, how many lookups it has blocked, and any problem.
- Your ATLAS server and the TAK Servers the policy configures are always reachable, even with a **\*** in Blocked sites.
- ⚠️ **While Web Filtering rules apply, Force stop and Clear data are unavailable in Settings for every app**, and the device's VPN and Private DNS settings are locked. This keeps users from switching the filter off. Removing the rules gives all of it back.
- ⚠️ **Filtering is by site name.** Apps often use names you would not expect: the YouTube app never asks for youtube.com. To block an app, block it under App Management.
- Agent 0.88.0.

## v1.88.0 — 2026-10-10

**Web Filtering is now enforced in Chrome.** A policy's Allowed and Blocked sites are turned into Chrome's own URL filtering, so Chrome on the device opens only what the lists allow and shows its "blocked by your administrator" page for the rest. Chrome decides every site exactly as **Test a site** does.

- Anything you set by hand in Chrome's App configuration (its own URLBlocklist or URLAllowlist) is kept; the web filter's entries are added to it.
- ⚠️ **Chrome only, for now.** Other browsers and apps are not filtered yet; block other browsers under App Management. The ATLAS filter app, covering every app on the device, follows in a later update.

## v1.87.0 — 2026-10-10

**New: Web Filtering in the policy editor (lists only, not enforced yet).** Each policy can now carry a list of allowed sites and a list of blocked sites, one per line.

- **example.com** is that site name only; **\*.example.com** is its subdomains; a **\*** alone in Blocked sites blocks every site that is not allowed.
- When a site matches both lists, the more specific rule wins (an allowed **tak.gov** beats a blocked **\***), and an exact tie is blocked.
- **Test a site** shows what the lists on the page would do to any site or address, before you save.
- ⚠️ **Devices do not enforce these lists yet.** Chrome's own filtering and the ATLAS filter app follow in later updates; the editor says so on every Web Filtering page. Filtering is by site name only: it cannot see pages or anything inside HTTPS.

## v1.86.1 — 2026-10-10

Needs agent **0.87.2** (included).

- **Fixed: the "Finish wallpaper setup" banner on Samsung phones now clears within seconds** of finishing Samsung's wallpaper step. Before, it stayed for up to two minutes, until the device's next routine update.
- **Fixed: Retry on the setup screen now tries again straight away**, and the wallpaper goes on as soon as the setup screen closes. Both could previously wait up to two minutes.

## v1.86.0 — 2026-10-10

**New: download a device's log as a text file.** On a device's page, each collected log now has a **download .txt** link next to **view**, and the log page has one too. The file is the log exactly as the device sent it, named after the device's serial number and the time it was collected.

## v1.85.1 — 2026-10-10

**The screen stays on while ATLAS is open.** Needs agent **0.87.1** (included). Whenever an ATLAS screen is in front, including the setup screen while apps and files download, the display no longer times out. Leave ATLAS and the screen times out as usual. The ATLAS kiosk launcher is not affected.

## v1.85.0 — 2026-10-10

**New: a setup screen that shows apps and files arriving on a new device.** Needs agent **0.87.0** (included).

- After **Finish setup**, and once Google's and Samsung's own setup screens are done, the device opens an ATLAS setup screen on reaching the home screen. The ATLAS banner stays at the top, with the device's ID (its name in ATLAS, or its serial until it has one) under it.
- It lists the required apps as they download and install, each with a progress bar, then the required files.
- Anything that fails says why. **Retry** appears where trying again can help, and **Continue anyway** is always offered after a failure. ATLAS keeps trying in the background either way.
- When everything is done the screen says so and returns to the home screen. Until then, the notification reads "Setting up this device" and opens the screen.
- **Faster delivery:** two downloads now run at the same time. Apps still install one at a time, in policy order.
- **Wallpaper waits for the home screen.** It's applied once the setup screen closes (or after two hours at most). On a Samsung phone that needs the one-time wallpaper step, that step now opens by itself at that point.
- **Finish setup is easier to reach.** The setup screens now keep clear of the navigation bar, and once every permission is granted, Finish setup sits in the middle of the screen.

## v1.84.1 — 2026-10-10

**Fixed: ATAK Config › TAK Server connections no longer shows a green check when no server is set up.** The check now appears only once a server has been added.

## v1.84.0 — 2026-10-10

**Deleting an app from the library now removes it from your policies.** Before, a deleted app stayed in every policy that listed it, shown as a blank row and reported as unavailable on devices.

- The app is removed from required apps, ATAK Core and plugins, app configurations, multi-app kiosk apps, plugin auto-load and plugin settings. Block, allow and background lists, data-usage rules and compliance "suspend apps" are not changed.
- **Devices where the app is marked "Uninstall if withdrawn" uninstall it.** Other devices keep it, no longer managed. The Delete confirmation lists the policies that will change and says this before anything happens.
- If removing the app would switch off a kiosk (it is the single-app kiosk app, or the last app on a multi-app kiosk), nothing is deleted and the message names the policy to change first.

**New: delete one build of an app.** Open an app's versions on the Apps page; each build has a **Delete** button.

- Policies that install that build move to the newest build left. A plugin stays on a build for the same ATAK version when there is one.
- Deleting an app's last build removes the app from policies, as above.
- If you delete the newest build, policies move to an older one. Android will not install an older build over a newer one, so devices that already have the deleted build keep it. The confirmation warns you.

## v1.83.0 — 2026-10-10

**Save and Apply in one click.** On a policy's page, the button in **Assign to devices** is now **Save and Apply**. It saves your changes to the policy first, then applies it to the devices and groups you ticked.

- If the save is refused, nothing is applied. The reason is shown at the top of the page and everything you entered stays as it was.

## v1.82.6 — 2026-10-10

**Fixed: Restrictions › Volume no longer shows a green check when nothing is set.** The check appeared on every policy because each volume slider always has a position. Now the page shows a check only when at least one volume's **Enforce** box is ticked.

## v1.82.5 — 2026-10-10

**New look for TAK Server connections in the policy editor.** Each server is now a card. **Add TAK Server** opens a window where you first choose **Enroll for a certificate** or **Upload certificate files**, then fill in the matching details. **Save** adds the card; click a card to edit it or remove it. Changes are stored when you save the policy, as before.

- Saved passwords are still never shown. Leave a password box blank to keep the saved one; if you change a server's address, enter its password again.
- Certificate files are still checked the moment you choose them.

## v1.82.4 — 2026-10-10

**Fixed: removing every ATAK policy from a device now removes its flagged TAK Servers.** When a device lost the policy that installs ATAK, ATLAS stopped configuring ATAK altogether, so the ATLAS plugin was never told the servers were gone and "Remove server upon policy removal" did nothing. ATLAS now keeps telling the plugin (with an empty list) for as long as the device reports the plugin installed.

## v1.82.3 — 2026-10-10

**Fixed: "Remove server upon policy removal" now follows the latest setting.** Before, a device kept the setting it first saw for a connection, so ticking the box later had no effect there and the server stayed in ATAK when the policy was removed. With plugin **1.3.3** (included), ticking or unticking the box takes effect on the device's next update.

## v1.82.2 — 2026-10-10

**Fixed: Enroll connections on a device with no other TAK Server.** Plugin 1.3.1 still did not add the server when ATAK had no servers set up at all, which is the usual case on a new device. Plugin **1.3.2** (included) does, and repairs devices left with a certificate but no server, without enrolling again.

## v1.82.1 — 2026-10-09

**Fixed: a TAK Server set to Enroll now appears in ATAK.** With ATLAS plugin 1.3.0, a device enrolled for its certificate but the server connection was never added to ATAK. Plugin **1.3.1** (included) adds the connection before enrolling.

- **Devices already affected repair themselves:** once they receive plugin 1.3.1, the missing server is added using the certificate they already have, with no new enrollment.
- Uploaded-certificate connections, renewal and removal were not affected.

## v1.82.0 — 2026-10-09

**New: TAK Server connections in ATAK Config.** Set up the TAK Servers ATAK connects to, from the policy editor. Needs agent **0.86.0** and the ATLAS plugin **1.3.0** (both included).

**Two ways to connect**
- **Uploaded certificates:** upload the server's CA truststore and the client certificate (.p12), each with its password. ATLAS checks right away that the password opens the file and that it's the right kind of file, then shows the certificate's name and expiry. ATAK gets the connection and certificates directly; no plugin needed.
- **Enroll for a certificate:** give a username and password, and the ATLAS plugin enrolls each device for its own certificate with no prompt on the device. Every device under the policy enrolls as that one TAK Server user. The server's enrollment port (8446) needs a publicly trusted certificate, such as Let's Encrypt.

**Passwords stay protected**
- Once saved, a password is never shown again, in the editor or anywhere else in the console. Leave the box blank to keep it.
- A device receives the enrollment password only until it has enrolled, and again when its certificate is within 14 days of expiring. The plugin deletes it from the device afterwards.
- If enrollment fails (for example, a wrong password), ATAK shows an error on the device and ATLAS does **not** try again until you change the login in the policy, so the account isn't locked by repeated attempts.

**Remove server upon policy removal**
- A checkbox on each connection: when no policy names the server any more, the plugin removes it from ATAK, with its certificates.

**On the device page**
- **Managed TAK Server connections** shows each connection's status (enrolled, waiting, or failed). A warning appears when a device's ATLAS plugin is too old to enroll.

**Also:** if a renewal fails, the device keeps using its existing certificate until it really expires.

## v1.81.1 — 2026-10-09

Fixes and clearer guidance for the new radio and volume controls (agent **0.85.1**):

- **No more Do Not Disturb setup step.** The agent can already hold the ringer through silent and Do Not Disturb, so new devices are no longer asked for it.
- **Ringer** switched to vibrate or silent is now put back at once on every device. Before, some phones took up to 5 seconds.
- **Wi-Fi Block** now warns in the policy editor: a device with no other connection (a Wi-Fi-only tablet, or a phone without a SIM) can't reach ATLAS once Wi-Fi is blocked, so it never receives the change that lifts the block, and it has to be factory reset.
- **NFC:** a device without NFC now ignores NFC Block quietly. The help also notes that Samsung devices turn NFC back on by themselves when the block is lifted.
- Quieter device logs: restrictions are written only when they change, a successful Wi-Fi switch is no longer logged as refused, and a device without StrongBox logs one line instead of an error trace.

## v1.81.0 — 2026-10-09

**New: keep radios on, block NFC, and force volume levels.** All in **Restrictions**, with agent **0.85.0**.

**Radios**
- **Wi-Fi** and **Bluetooth** can now be set to **Allow**, **Block** or **Keep On**. Keep On turns the radio on and puts it straight back on if someone switches it off. On Android 13 and later, Wi-Fi's on/off switch is also locked for Block and Keep On.
- **NFC** can be set to **Allow** or **Block**. Block needs Android 15 or later; an older device shows a warning on its page. Keeping NFC on needs Samsung Knox and isn't offered yet.
- If two policies disagree about a radio, the **higher-ranked policy wins**.
- A **geofence** that turns a radio off takes priority over Keep On until the device leaves the fence.
- Existing policies' Bluetooth setting is carried over automatically: Allowed becomes Allow, Blocked becomes Block. Devices on older agents keep blocking Bluetooth as before.

**Volume**
- **Ringer**, **Media** and **Alarms** each have an **Enforce** box and a percentage slider. The device holds that level and puts it back within seconds if someone changes it.
- **Ringer** is held even through silent and Do Not Disturb. *(Corrected: this note first said the device needed a Do Not Disturb access step. It doesn't, and agent 0.85.1 removes the step.)*
- Find my device still rings at full volume, even with a lower alarm level set.

**Also in agent 0.85.0:** the Samsung "Finish wallpaper setup" notification now drops down as a banner, so one tap opens Samsung's screen.

## v1.80.2 — 2026-10-09

Smoother one-time wallpaper step on Samsung phones (agent **0.84.1**):

- The **"Finish wallpaper setup"** notification now shows on its own, so one tap opens Samsung's screen. Before, it was bundled with "Device management active" and the first tap only expanded the bundle.
- The **Wallpaper** section of the policy editor now explains the Samsung phone step at the top of every page. Before, the explanation was only on the Phone wallpaper setting, though a policy with only a tablet image applies it to phones too.
- Clearer device logs about which wallpaper image went to which kind of device, and when the one-time step finished.

## v1.80.1 — 2026-10-09

**Fixed: a refused policy save no longer empties the policy editor.** Before, if a save was refused (for example, a new policy with no name, or a name already in use), the page reloaded and everything typed into the editor was lost.

- **A new policy needs a name before it can be saved.** **Create policy** and **Save as template** stay grayed out until the name has something other than spaces in it.
- **If a save is refused, you stay on the page with everything you entered.** The reason shows at the top. Correct it and save again. This applies to new policies and to saving changes to an existing one.
- **If the server can't be reached,** the page says so and keeps your entries.

## v1.80.0 — 2026-10-08

**Wallpapers on Samsung phones now turn with the screen, after one quick step on each phone.** On Samsung phones (One UI), a wallpaper set by any management app, ATLAS included, turned sideways when the home screen rotated to landscape. Samsung only lays a wallpaper out for landscape after someone has set a wallpaper once through Samsung's own app. Samsung tablets were not affected.

- **Agent 0.84.0** handles this. When a phone wallpaper is applied to a Samsung phone that needs the step, the phone shows a **"Finish wallpaper setup"** notification, and a copy of the wallpaper appears in **Pictures › ATLAS**. Whoever holds the phone taps the notification, then **Next** and **Done**. ATLAS then puts its own wallpaper back, and from then on every wallpaper it sets on that phone turns correctly.
- **Once per phone**, until the phone is factory reset.
- **"Stop the user changing it" is held off** on that phone until the step is done, because Samsung hides its wallpaper screen under that restriction. It comes back on by itself afterwards.
- The **device page** shows **"Wallpaper: one-time step waiting on the device"** while ATLAS is waiting.
- The **Phone wallpaper** setting and **Guides › Identify a device on sight** explain the step. In landscape a phone shows the middle of the picture, so keep badges and text in the center band.

## v1.79.1 — 2026-10-08

No change to ATLAS itself. The project's public README now lists the supported Android and ATAK versions, the features added since v1.52, the current state of Samsung Knox, and what a proxy in front of ATLAS must pass through for enrollment to work.

## v1.79.0 — 2026-10-07

**New: ATLAS now supports Android 11.** Devices running Android 11 can be enrolled with the QR code, the same way as newer devices. Before, ATLAS needed Android 12 or later.

- **Agent 0.83.0:** fixes enrollment on Android 11, which failed with "issued certificate is for a different key". Devices on Android 12 and later behave as before.
- **Setup can no longer be canceled by accident.** Pressing Back on the agent's setup screen used to stop provisioning with "Can't set up device", and the only fix was a factory reset. Back now does nothing on that screen. Use **Finish setup** to continue. This applied to every Android version.
- **Launcher 0.14.0** and **home-screen shortcuts** now install on Android 11 too.
- ⚠️ Android 11 has been tested on an emulator, not yet on a physical Android 11 device.

## v1.78.0 — 2026-10-07

**New: save policies as templates from the policy creator.** Before, only the older single-type policies could be templates.

- **When creating a policy:** **Save as template** sits next to **Create policy**. It keeps what you've filled in as a template instead of a live policy.
- **On an existing policy:** **Save as template** saves a copy of the policy's saved settings as a template. The policy itself doesn't change.
- **Using a template:** open it from the **Templates** tab, or from its own page, and choose **Create a policy from this template**. The new policy starts with every category the template holds; then edit and assign it as usual.
- **Templates are never assigned or deployed.** Their pages have no assignment or deployment controls, and they don't appear in the Device policies list or in any assignment picker.

## v1.77.1 — 2026-10-07

**Devices can now apply settings inside a group.** Agent **0.82.5** applies the grouped settings that v1.77.0 added to App configurations, for example Gboard's **Number row** and **Touch & hold keys for symbols** under **Gboard settings**.

- Each setting is checked against the type the app declares for it.
- A setting that can't be applied is reported on the device's page, and the rest of the group still applies.
- Once a device updates to 0.82.5, its "Waiting for agent 0.82.5" notice goes away.

## v1.77.0 — 2026-10-07

**New: App configurations can now set settings that an app keeps inside a group.** Some apps keep settings in a nested group (a "bundle") instead of as separate keys. For example, Gboard keeps 43 of its settings, including **Number row** and **Touch & hold keys for symbols**, inside **Gboard settings**. Until now the editor showed these groups as unsupported.

- **In the editor:** a group appears with all of its settings, using the app's own names and the right control for each one. Set only the ones you want; the rest keep the app's default.
- **Search:** the filter looks inside groups too, so typing "number" finds Number row.
- **Saved policies:** the configuration row shows how many settings a group holds, for example "preferences: 2 settings".
- ⚠️ **Devices need agent 0.82.5 or later to apply these settings.** That agent is coming in the next release. Until a device has it, the group is held back, everything else in the configuration still applies, and the device's page shows **"Waiting for agent 0.82.5"**.

Lists of groups are still shown as unsupported.

## v1.76.6 — 2026-10-06

**Data packages and other files now show their download on the device, like apps do.** Agent **0.82.4** shows a notification for file content:

- **While downloading:** "Downloading 0-COR-DPA" with a progress bar, named as the file is in the console.
- **While saving:** "Saving …" while the file is put in place or unpacked. A large DTED archive takes a while to unpack.

## v1.76.5 — 2026-10-06

**Devices keep checking in while they download.** Before, a device downloading apps and data packages over a slow link didn't check in until every download had finished. It could look stale for most of an hour, and **Sync now** and console commands waited behind the downloads.

Agent **0.82.3** limits each sync to three minutes of downloading:
- **When time runs out,** the download in progress pauses and keeps what it has.
- **The next sync starts at once.** It checks in first, then resumes exactly where it stopped.
- **During long downloads,** a device now checks in about every three minutes, and commands reach it within one sync.

**New on the console:** a device that is still downloading shows **"Downloading — 2 apps, 5 files still to come"** on its page, and a **downloading** tag in the fleet list. Both clear when it reports that it has finished. Devices on older agents don't report this, so nothing new appears for them.

## v1.76.4 — 2026-10-06

**The policy creator no longer shows a Troubleshooting section.** It was a placeholder with nothing in it. Device logs are still collected from each device's page with **Collect logs**.

## v1.76.3 — 2026-10-06

**Setup no longer waits for apps and files to download.** Before, "Enrolling this device…" downloaded and installed everything in the device's policy before setup could finish. On a slow connection it looked stuck, and could time out.

Agent **0.82.2** only enrolls the device during setup. Once setup has finished, the agent applies the policy in the background, installs apps and places files, and shows its usual notification.

If setup is ever interrupted part-way, the device starts applying its policy by itself after two hours. Devices that are already set up are not affected.

## v1.76.2 — 2026-10-06

**Fixed: some Samsung devices refused every policy with "desired-state signature did not verify".** On those devices Android handed the agent the wrong tool for checking the server's signature, so every policy was refused before its signature was read. Agent **0.82.1** checks signatures with its own built-in code on every device. Other devices were not affected.

- **Wipe and re-enroll an affected device.** It can't update itself, because the agent only installs updates after a policy applies cleanly. Every other device updates to 0.82.1 as usual.
- **Fixed:** a device whose policy was refused retried several times a second until the server turned it away. It now waits between attempts, as it does when the server can't be reached.

## v1.76.1 — 2026-10-06

**Fixed: the Content page's "Deployed by" now lists policies that deliver ATAK data packages and DTED terrain archives.** Before, these showed "No policy places this file yet" even when a policy delivered them.

- **Delete:** these files could be deleted while a policy still delivered them, and devices on that policy then reported the file as unavailable. Delete now refuses and names the policy, as it already did for other files.
- **Links:** a policy built in the policy creator now opens its own page from **Deployed by**. Before, the link went to a page that did not exist.

## v1.76.0 — 2026-10-06

**New: choose whether a data package's overlays show on the map when ATAK imports it.** Each data package on the **Content** page now has a **Show on the map when imported** switch.

- **Off:** the package's overlays (KML/KMZ layers, imagery, PDF maps) arrive hidden, and users turn them on in ATAK's Overlay Manager.
- **On:** they appear on the map as soon as the package is imported.
- **Half-set:** some overlays show and some don't, as the package was built. Switching on shows them all.
- Map items (markers, shapes, routes) always show. ATAK does not let a package hide them, so a package of only map items has no switch.

The switch rewrites the package's manifest. The package keeps its name, and every policy that delivers it keeps delivering it.

⚠️ **Devices on those policies receive the package again, once, and ATAK imports it again.** The switch asks before acting when any policy uses the package. It is not yet confirmed whether ATAK applies the new setting to an overlay it has already imported, or only to new imports.

## v1.75.2 — 2026-10-06

**App configurations no longer lists ATAK plugins.** A plugin's settings belong in **ATAK Core and Plugins**, under its plugin preferences. A policy that already has an App configuration for a plugin keeps it, and it can still be edited.

## v1.75.1 — 2026-10-06

**ATAK Core and Plugins:** a plugin you've picked in one row is no longer offered in the dropdowns for further plugins. Removing or changing a row offers it again. Required apps already worked this way.

## v1.75.0 — 2026-10-06

**New: filter and sort the policy list.** Device policies now has a filter bar:

- **Name:** type to narrow the list.
- **Category:** shows only policies containing a category you pick, such as Password, Kiosk or File management. Only categories some policy uses are offered.
- **Both together** narrow the list further, and a count shows how many match.

Each policy's categories now show as tags. Click **Name** or **Categories** to sort.

## v1.74.1 — 2026-10-06

**Fixed:** after you saved a policy, its ATAK data packages showed a long ID (such as `cf63c464-72e7-…`) instead of the package's name. They show their names again, and so do DTED terrain archives, which had the same fault. Nothing was wrong with what was saved, and devices were unaffected: the name was looked up wrongly when the saved page was drawn.

## v1.74.0 — 2026-10-06

**Duplicate data packages are now caught.** Before, uploading the same package twice added it to the library twice.

- **The exact same file** is refused, with the name it's already in the library under.
- **The same package with different contents** (same name, or the same ID inside its manifest) makes the upload dialog ask:
  - **Replace** keeps the existing library entry and every policy that uses it, and swaps in the new contents. Devices on those policies receive the new version once, on their next check-in. The dialog says how many policies that reaches.
  - **Keep both** adds it under the next free name, such as "Ops Layer (1)".
  - **Skip** adds nothing.
- **In a bulk upload**, the batch pauses on each duplicate to ask, then carries on.
- **Your choice doesn't re-send the file:** the server holds the upload for up to an hour while you decide.

This covers uploads from the Content page and from inside the policy editor.

## v1.73.0 — 2026-10-06

**New: upload several data packages at once.** On the Content page, choose several zips in **Upload packages you already have**.

- **One at a time:** each is uploaded and checked separately. The dialog shows "Uploading 2 of 5", with progress, speed and time left.
- **One problem costs one file:** a refused package, or a dropped connection, affects only that file. **Cancel** stops the rest.
- **At the end** the dialog lists what happened to each: added, refused with the reason, or not sent. Closing it refreshes the list.

With several zips, each is named from its own manifest. The name field is for a single upload.

## v1.72.3 — 2026-10-06

**Uploads inside the policy editor now use the same upload dialog as the Content page.** This covers **Upload package zip**, **Create data package**, and **Upload DTED archive**. Each shows:

- **Progress:** the percentage, the amount sent, the speed, and the time left.
- **A real Cancel.**
- **Server work:** the step where the server checks the package.

**What happens next:**
- **A refused package** shows the reason in the dialog, as before.
- **An accepted one** closes the dialog and appears on the policy's list. The editor never leaves the page, so your unsaved policy is kept.

## v1.72.2 — 2026-10-06

**Google Play downloads:** while **Flagship Smartphone** is the chosen device, a yellow banner says it is a generic stand-in (a Samsung Galaxy S25 Ultra), not one of your devices. Google Play serves the build that phone would get. Choose your own device's model to make the banner go away.

## v1.72.1 — 2026-10-06

**ATAK data packages in a policy:** once a package is on the install list, it no longer appears in the **add a data package** dropdown. Removing it puts it back in the list. When every package is already on the policy, the dropdown says so.

A policy that lists the same data package twice is now refused when saved, from the API as well as the page.

## v1.72.0 — 2026-10-06

**Every upload now shows its progress.** Uploading a file, a data package, an app or a web shortcut icon opens a dialog that shows:

- **Progress:** the percentage, the amount sent, the speed, and the time left.
- **Server work:** what the server is doing once the last byte arrives, such as checking a data package.

**Behavior:**
- **Cancel** stops an upload.
- The dialog won't close on a stray click, and leaving the page asks first, because leaving would abandon the upload.
- If an upload fails, the dialog says why in plain words: too large, dropped by the server or its proxy, or signed out.

Before this, only app uploads showed progress. A large data package on a slow connection showed nothing but the browser's spinner for minutes.

## v1.71.0 — 2026-10-06

**Web shortcut icons can now come from the website itself.** **From the website** is the default: ATLAS fetches the icon the site serves for itself and shows a preview as soon as you enter the address.

- **A site with no icon**, or only a tiny one, gets the **first letter of the shortcut's name** on a colored background.
- **Custom picture** is still there to use your own image.
- **When you edit a shortcut** with a website icon, it fetches the icon again. One with a custom picture offers to keep it.

## v1.70.0 — 2026-10-06

**New: web shortcuts.** Put a web link on any device as an app icon. Open **Apps → Web shortcuts**, then:

1. Enter a name and a web address.
2. Choose any picture for the icon, and drag and zoom to crop it.
3. Press **Build shortcut**.

ATLAS builds and signs a small app that opens the address in the device's default browser, and adds it to the Library. Add it to a policy or a General apps group to put it on devices. It installs silently, and people can drag it to their home screen. It works on every brand of device, not only Samsung.

Editing a shortcut builds a new version of the same app. Policies keep the version they name: the shortcut's page lists them and marks any on an older version. See **Guides → Put a web link on devices**.

## v1.69.1 — 2026-10-05

**Fixed: the Device Package List Report page now fits the screen.** Package names wrap at their dots, and the version code sits under the version.

Preinstalled apps that were never updated now say **factory image** instead of a misleading date (31 Dec 2008, or 1 Jan 2009 in UTC). That is the fixed date Android gives everything built into the device.

## v1.69.0 — 2026-10-05

**New: Device Package List Report.** A device's page has a new **Device Package List Report** section. Press the button and the device sends a list of every installed package, system apps included. Each row shows:

- the app's name and package;
- its version;
- whether it's a system app, whether it's enabled, and whether ATLAS has hidden it;
- what installed it;
- when it was first installed and last updated.

You can **download it as CSV** (times in UTC) or **open it and print to PDF** (times in the console's time zone). Only the latest report for each device is kept, and pressing the button again refreshes it.

Agent **0.82.0** is included and is needed for the report. A device on an older agent says so on its page.

## v1.68.4 — 2026-10-05

On a Tripltek's device page, **Integrity** now reads **not verifiable**, with the reason and a note that it's exempt from the integrity rule. Before, it showed "problem". Other devices are unchanged, except that a problem no longer has "No details" printed beside it.

## v1.68.3 — 2026-10-05

**Tripltek tablets are exempt from the "Device integrity verified" compliance rule.** Their hardware vouches for itself through Tripltek rather than Google, so ATLAS cannot verify it.

- **What you'll see:** on a Tripltek, the rule shows as *not checked*, with the reason, instead of failing. It never makes the device non-compliant or triggers suspend, lock or wipe.
- **Still enforced:** any other integrity problem on a Tripltek still fails the rule.
- **Other devices:** unchanged, whatever Android version they run.

## v1.68.2 — 2026-10-05

The Tripltek 9 Pro now shows as **Tripltek 9 Pro (TRIPLTEK T93)**, type Tablet, on its device page. Before this, it showed only its model string and type Unknown, because the tablet reports a different model string from the one in Tripltek's product list.

## v1.68.1 — 2026-10-05

Creating an enrollment token, or using **Retire & create new**, no longer shows a QR code straight away. You return to the Enroll page. Set the Wi-Fi, the group and how long the QR should last, then press **Generate enrollment QR**.

## v1.68.0 — 2026-10-05

**New: enrollment QR codes with a use count, a timer, or both.** The Generate form on the Enroll page now has two options:

- **Set expiration timer.** On by default, at 15 minutes. Choose minutes, hours or days, up to 30 days.
- **Set use count.** The number of devices that can enroll with the code. Each enrollment uses one, including re-enrolling the same device.

With both set, the code stops working when the first limit is reached. With neither set, the QR is **permanent**: the page warns you and asks you to confirm before making it. This replaces the old "Make this QR permanent" checkbox.

A use is counted when a device actually enrolls. Scanning a code without enrolling does not use it up.

The saved list is now **Live QR codes**. It shows every QR that still works, with the time and uses it has left. **Show QR** draws the same code again. **Revoke** stops a limited code immediately. Permanent codes keep **Forget**, which removes them from the list but leaves the code working until the token is retired. Expired and used-up codes leave the list on their own.

QR codes made before this update keep working until their own 15 minutes run out.

## v1.67.3 — 2026-10-05

**Fixed:** a policy built in the policy editor no longer gains an empty **Kiosk** category when you didn't set up a kiosk. Existing policies that show an empty Kiosk category lose it the next time you save them. A Kiosk category with real settings is unaffected.

## v1.67.2 — 2026-10-04

Agent **0.81.3** replaces 0.81.2. The 0.81.2 build included a Google Play license check that asked devices to sign in to Google Play and could stop the agent running. **0.81.3 has no such check.**

- **Before updating:** if you unpublished the agent update in Admin, publish 0.81.3 once you've updated.
- **A device that installed 0.81.2 and stopped checking in** may need a factory reset and re-enrollment.

## v1.67.1 — 2026-10-04

Agent **0.81.2**. The agent is now the build produced by Google Play from ATLAS's own signing key, and is being reviewed for a Google Play testing track. It's the same app, with the same signing key as before, so enrolled devices update to it as usual and enrollment QR codes don't change. Its purpose is to give Google Play Protect a recognized, reviewed version of the agent, so it stops blocking QR enrollment.

## v1.67.0 — 2026-10-03

**ATLAS now supports Android 12.** The agent (**0.81.0**) and the ATLAS launcher (**0.13.0**) install and run on Android 12 and 12L, as well as on Android 13 and later. That includes rugged devices such as the Tripltek tablets that stay on Android 12.
- **Verified on Android 12 and 12L test devices:** enrollment, signed policy, required apps, compliance rules and actions.
- **Not yet verified:** first enrollment on a real Android 12 device, using the QR code and the device's own setup screens.
- **Keep in mind:** Android 12 no longer receives security updates from Google, so these devices will fail a "maximum security patch age" compliance rule.

## v1.66.3 — 2026-10-03

The device catalog now includes **Ulefone** (162 models, including the Armor X10 and Armor X10 Pro, and the Armor Pad tablets) and **Sonim** (13 rugged phones: XP10, XP8, XP Pro and others), from Google's certified-device list. Devices from both brands show their type and name on the device page.

## v1.66.2 — 2026-10-03

The device catalog now names all four **Tripltek** tablets in the fleet:
- **Tripltek X Pro** (model `TRIPLTEK X PRO`)
- **Tripltek 9 Pro** (`T93`)
- **Tripltek 8 Pro** (`T82 X30`)
- **Tripltek Mini** (`T mini`)

Each shows as a Tablet, with its name on the device page.

## v1.66.1 — 2026-10-03

The device catalog now includes **Tripltek** rugged tablets. Google's certified-device list currently names one model, the **T mini**, so it shows as a Tablet with its name. Other Tripltek models will be added as their model codes are confirmed.

## v1.66.0 — 2026-10-03

**Compliance: hardware integrity.** A new rule, **Device integrity verified**, under Compliance → Device. Once a day, the agent has the device's secure hardware vouch for how it booted, using Google's key attestation, and ATLAS checks the answer against Google's published roots and revocation list. A device passes when:
- its bootloader is locked;
- it booted verified software, so it isn't rooted or running a modified system;
- the key is in secure hardware.

A failing device is treated like any other rule failure, actions included.

The device page's **Device info** now shows an **Integrity** line: verified, or the problem found, with what the hardware reported and when.

If ATLAS can't reach Google's revocation list, the rule shows "not reported" rather than passing or failing. A device that hasn't attested in 7 days shows "not reported" too.

Agent **0.80.0** does the attestation. It needs no new permissions.

## v1.65.1 — 2026-10-03

In a policy's Compliance **Actions**, apps to suspend are now chosen from a dropdown, one at a time: each app you pick is added to the list below it, and can be removed from there. With none chosen, ATAK is suspended, as before.

## v1.65.0 — 2026-10-03

**Compliance: actions when a device keeps failing its rules.** In a policy's Compliance section, under **Actions**, choose what happens and how long after the device starts failing:
- **Suspend apps:** the apps you tick can't be opened and their notifications are hidden. Tick none to suspend ATAK. Plugins don't need ticking; suspending ATAK stops them.
- **Lock the device:** it's locked again on every check-in, about every 2 minutes, until it passes. That gives the user time to fix the cause, such as turning off USB debugging.
- **Wipe the device:** a factory reset, after a number of days. **Off unless you set it.** If the device passes its rules again before the wipe reaches it, the wipe is canceled.

Each action has its own delay, in hours (0 = at once) or days for wipe. Everything is lifted automatically on the device's next check-in after it passes again.

On the device page, the Compliance rules panel lists each action with when it starts and whether it's in force.

Agent **0.79.0** carries out suspend and lock.

## v1.64.0 — 2026-10-03

**New policy section: Compliance.** It replaces the "Android Enterprise compliance" placeholder. Set the rules a device must keep meeting:
- minimum Android version;
- maximum security patch age;
- storage encrypted;
- passcode meets the Password policy;
- USB debugging off;
- developer options off;
- installs from unknown sources blocked;
- minimum ATAK version;
- ATLAS plugin running;
- checked in within a number of hours.

Devices are checked on every check-in, and again periodically, which is how "checked in within" catches a device that has gone quiet.
- **On the device page,** a new **Compliance rules** panel shows each rule as pass, fail or not reported. A label at the top shows "rules met" or how many rules are failing, and the same label appears in the fleet list.
- **A device on an older agent** that hasn't reported a fact shows that rule as "not reported". That alone never makes it non-compliant.
- **Separate from "applying its policy":** failing a rule doesn't affect whether a device applied its policy, so it still receives agent updates.
- **Two new alert events** you can attach notifications to: a device starts failing a compliance rule, and a device meets its rules again.

Agent **0.78.0** reports what the rules need: security patch date, USB debugging, developer options, the unknown-sources restriction, whether the passcode meets the policy, and encryption.

Coming next: actions when a device fails (suspend chosen apps, lock, and optionally wipe, each after a grace period), then hardware integrity checks.

## v1.63.2 — 2026-10-02

The policy editor's list of sections is tidier:
- **Removed:** Accounts, App usage management, Configurations and Security. None of them were available yet.
- **Moved to Knox Configurations:** fonts, boot and shutdown animations, and OS update scheduling, which are planned as part of Knox support.

## v1.63.1 — 2026-10-02

The ATLAS plugin **1.2.0** is now also shipped for **ATAK 5.6 and 5.7**. Auto-Load plugins, and the ATLAS plugin itself, update without the "Load plugin" prompt on those ATAK versions too. It's verified on ATAK 5.8; 5.6 and 5.7 use the same mechanism.

## v1.63.0 — 2026-10-02

**No more "Load plugin" prompts for Auto-Load plugins (ATAK 5.8).** The ATLAS plugin **1.2.0** for ATAK 5.8 tells ATAK in advance to load updates of Auto-Load plugins, and of the ATLAS plugin itself. When ATLAS updates one of them while ATAK is open, ATAK loads it without asking the user. Plugins that aren't on the Auto-Load list still prompt, as before.
- **The first update to 1.2.0** on a device may still show the prompt once: the older plugin can't pre-approve it.
- **Unticking Auto-Load** takes full effect after ATAK next restarts. Until then, one more update of that plugin may still load without a prompt.
- **On the device page,** the ATAK plugin section now shows, per Auto-Load plugin, whether its next update will load without a prompt, and the same for the ATLAS plugin's own updates.
- **ATAK 5.6 and 5.7** get this once their 1.2.0 builds are back from TAK.gov.

## v1.62.0 — 2026-10-02

**The device page now shows the cellular carrier.** For a device with a SIM, new rows show:
- **Carrier**, for example "Verizon";
- **Network**: the network it's connected to right now, with a **Roaming** label when that's not its own carrier;
- a line for the second SIM on a dual-SIM device.

A device with no SIM in it says **No active SIM**, and a Wi-Fi-only tablet still says it has no cellular radio.

Agent **0.77.3** also looks for the **phone number** in more places: the carrier's records and the network registration, not only the SIM. Some devices that showed no number before may now show one, though some carriers never make it available.

## v1.61.3 — 2026-10-02

The device page now shows a device's marketing name with its model number, for example **Galaxy XCover6 Pro (SM-G736U1)**, in the line under the device name and in the Model row. A model the device catalog doesn't know is shown as before.

## v1.61.2 — 2026-10-02

Agent **0.77.2**: two log refinements found while testing 0.77.1 on a tablet. Every "sync failed" line, and the enrollment ones, now names the error. The "network validated" line reports how much earlier the agent reconnected. Tested: with 0.77.1, a tablet back from a 13-minute Wi-Fi outage synced 3.8 seconds after Wi-Fi came on, instead of about 3 minutes later.

## v1.61.1 — 2026-10-02

Agent **0.77.1** (sync improvements):
- **Faster recovery after an outage.** When a device's network comes back, it now checks in within seconds, instead of waiting up to five minutes for its retry timer.
- **Clearer logs.** A failed sync now says why in the agent log, for example `UnknownHostException` when the device is offline, as opposed to a server error. Before, the line just said "sync failed".
- **Less load on a struggling server.** If the server's change notification fails instantly, the agent now backs off instead of checking in again straight away.

## v1.61.0 — 2026-10-02

**App groups now come in two kinds: General apps and ATAK plugins.** Apps → App groups has a section for each, and each group's picker offers only its own kind. ATAK itself can't be part of any group: you choose it under ATAK Core in the policy.

In the policy editor, general apps groups are offered under **Required apps**, as before. ATAK plugins groups are offered under **ATAK Core and Plugins**, where they fill in the plugin rows.

Existing groups were sorted automatically: a group made up only of plugins became an ATAK plugins group, and every other group became a general apps group. Nothing was removed. If an existing group contains something that no longer belongs (ATAK, or a plugin in a general apps group), the group shows a warning naming it, and the policy editor won't add it. Click **Save members** on that group to remove it.

## v1.60.5 — 2026-10-02

On the Apps page, opening the **Local apps** or **App groups** tab now briefly reloads the page. An app you just imported from another tab (TPC, TAKWERX, Google Play or a 3rd-party repo) therefore shows up in the library and in the group lists straight away, without a manual refresh.

## v1.60.4 — 2026-10-02

The **TPC Plugins** tab now offers ATAK versions **5.6.0 and higher** only, matching ATLAS's minimum supported ATAK. Older versions are no longer offered or queried.

## v1.60.3 — 2026-10-02

Wording only: the Google Play "no APK" message now starts with a capital letter and says **Try selecting another device under "Download as"**.

## v1.60.2 — 2026-10-02

When Google Play returns nothing for a download, the message now names the device you downloaded as and says first that the app may not be compatible with that device, suggesting you try another device under **Download as**. It still mentions paid and region-locked apps as other possible causes.

## v1.60.1 — 2026-10-02

Google Play now uses only the device you choose under **Download as** on Apps → Google Play, for searches as well as downloads. Search results name that device, for example "as Galaxy Tab S10 FE (SM-X520)". If nothing is chosen, **Flagship Smartphone** is used. The device setting under **Admin → Google Play** has been removed, both when linking an account and afterwards.

## v1.60.0 — 2026-10-02

**Download Google Play apps as your own devices.** On **Apps → Google Play**, choose **Download as** with three dropdowns, **Type**, **Manufacturer** and **Model**, each narrowing the next. Google Play then serves the exact build that device would get: the right processor type, screen density and Android version.

- **Your devices:** each device reports its Google Play profile once it updates to agent 0.77.0. Its model then appears in the list, named the way you'd recognize it, for example "Galaxy Tab S10 FE (SM-X520)".
- **Flagship Smartphone** (a Samsung Galaxy S25 Ultra) is always available, and is the default. Until a device has reported its profile, a notice explains that this generic model is in place.
- **Region:** downloads carry no location. What's available still depends on the server's location and the Google account's country, as before.

The choice applies to that one download. The account's stored device under Admin → Google Play is now used only as a fallback.

Needs **agent 0.77.0**.

## v1.59.0 — 2026-10-02

ATLAS now includes a reference catalog of about 6,800 phones and tablets from the ten largest Android brands: Samsung, Google, Motorola, Xiaomi, vivo, OPPO, HONOR, realme, Infinix and TECNO. Device **Type** uses it first, so devices from all ten brands are recognized by their exact model code: for example an OPPO Pad (`OPD2101`), a realme Pad (`RMP2102`) or a moto pad (`XT2575-1`), not only Samsung models. A model the catalog doesn't list still falls back to the existing rules, and otherwise shows **Unknown**.

The catalog is built from Google Play's published list of certified devices.

## v1.58.0 — 2026-10-02

Devices now have a **Type**: **Smartphone** or **Tablet**, worked out from the device model.

- **Where it shows:** a Type column in the device list, right after Model, and on each device's page.
- **Searching:** typing "tablet" or "smartphone" in the device list's filter shows just those devices.
- **Unknown models:** Samsung models are recognized by their model number. Other brands are recognized where the model name says so, such as "Pixel Tablet". Anything else shows as **Unknown**, rather than a guess.

## v1.57.5 — 2026-10-02

ATLAS now ships a single agent build. The ATLAS app that devices download is unchanged (0.76.9): it uses Samsung Knox features where available and behaves as a standard Android agent on other devices. The duplicate second build is no longer included.

## v1.57.4 — 2026-10-01

The **Apps** page now shows a warning at the top when the app library has no ATAK: *"No ATAK installation detected. Upload a version of ATAK to the app library. ATLAS requires ATAK 5.6 or higher."* If the library has ATAK builds but all are older than 5.6, it warns that no supported ATAK was found, and names the newest version there.

## v1.57.3 — 2026-10-01

After an update, the console's pages now always use the new version's scripts and styles. Until now a browser could keep using a cached older version after an update, so console changes, such as v1.57.2's new plugin compatibility message, didn't appear until the browser cache expired.

## v1.57.2 — 2026-10-01

The ATAK plugin compatibility message no longer says a working plugin will fail. ATAK loads a plugin built for an older ATAK, such as a 5.7 plugin on ATAK 5.8, so that case is now a quiet note on the policy editor and the device page, suggesting a matching build if the vendor has one. A plugin built for a **newer** ATAK still gets a warning, now saying plainly that ATAK will refuse to load it. As before, you can still assign it.

## v1.57.1 — 2026-10-01

After an update, devices now pick up the apps that ship with ATLAS straight away. Until now, a device could keep an older build, such as the ATLAS plugin 1.0.0 after v1.57.0, until something unrelated changed its policy. After each update or restart, every device now recalculates what it should have at its next check-in.

## v1.57.0 — 2026-10-01

**Auto-Load Plugin.** In a policy, **ATAK Config → Plugin behavior** now lists every ATAK plugin in the app library with an **Auto-Load Plugin** checkbox.

- **Loading:** the ATLAS plugin loads each ticked plugin inside ATAK within about 30 seconds of it being installed and not loaded, with no restart and no prompt. That includes a plugin that was never switched on, and one ATAK switched off after an update. ATAK still checks each plugin's version and signature, so a plugin it won't accept is shown as **refused** on the device page with the reason, and isn't retried until it's reinstalled or ATAK restarts.
- **Unticking:** stops the forcing, but doesn't unload or switch off the plugin.
- **After an update made while ATAK is open:** ATAK may still ask "Load plugin?". Either answer is fine; the plugin stays loaded.
- **Device page:** the **ATLAS plugin** section has a new **Auto-Load** table with each ticked plugin's result.

This release includes the ATLAS plugin **1.1.0** for ATAK 5.6, 5.7 and 5.8, signed by the TAK Product Center, which this feature needs.

## v1.56.1 — 2026-10-01

Fixes the **ATLAS plugin** section saying "not running" for a plugin that was running. The ATLAS app sometimes misjudged how old the plugin's last report was, by up to about 15 minutes. It now reads the time from the report itself.

Needs **agent 0.76.9**.

## v1.56.0 — 2026-09-30

A device's page now has an **ATLAS plugin** section showing what the ATLAS plugin inside ATAK last reported:

- whether it's **running**, **stopped**, or **not running** (no report in the last 15 minutes, which usually means ATAK is closed);
- the plugin and ATAK versions;
- every ATAK plugin on the device and whether it loaded, with the reason when it didn't;
- each TAK server set up in ATAK: connected or not, any connection error, the server's version, and when the device's certificate and truststore expire.

The section appears on devices that ATLAS installs the plugin on, and on any device that has reported. A device with an older ATLAS app shows "Not reported" until it updates.

Needs **agent 0.76.8**.

## v1.55.2 — 2026-09-30

The ATLAS ATAK plugin now comes back on after it's updated. If a plugin update arrives while ATAK is open, ATAK switches the plugin off and asks whether to load it. Until now, tapping **Cancel** or ignoring that question left it off for good. Now the ATLAS app turns it back on at its next sync, and the plugin loads the next time ATAK starts.

Needs **agent 0.76.7**.

## v1.55.1 — 2026-09-30

The ATLAS ATAK plugin now includes the build for **ATAK 5.7**, signed by the TAK Product Center. Devices whose policy installs ATAK 5.7 now get it. Until now they got no plugin, because only 5.6 and 5.8 builds were included. ATLAS supports ATAK 5.6 and newer; a device on an older ATAK gets no plugin.

## v1.55.0 — 2026-09-30

**The ATLAS ATAK plugin now ships with ATLAS.** Any device whose policy installs ATAK also gets the plugin, using the build made for that ATAK version. There's nothing to choose or configure. This release includes the builds for ATAK **5.6** and **5.8**, both signed by the TAK Product Center; the 5.5 and 5.7 builds will follow. If a device's ATAK has no build of its own, it gets the build for the nearest older ATAK. ATAK loads those, but never one built for a newer ATAK, so a device with no fitting build gets no plugin rather than one that won't load.

- ATLAS also sends ATAK the setting that keeps the plugin switched on. ATAK turns a plugin off if it's updated while ATAK is open, and the setting turns it back on the next time ATAK starts.
- Like the ATLAS app and launcher, the plugin is not offered in any policy, app group or store, and the build in use for each ATAK version can't be deleted from the library.
- The plugin's development build is refused if uploaded.
- An ATAK settings policy now finds ATAK when ATAK is set under **ATAK Core**. Previously, with more than one ATAK build in the library, such a policy couldn't tell which build its settings were for.

## v1.54.14 — 2026-09-30

During setup, the ATLAS app now requires **every** permission before it can finish, including usage access and the kiosk power menu, which it used to let you skip with **Continue without the rest**. That option is gone. **Continue anyway** with the bypass code from the admin console is still there, for a device where a permission can't be granted. Its message now says the device will report as degraded only when a truly required permission is missing. After setup, a missing usage-access or power-menu permission still counts as a warning, not an error, so it never blocks agent updates.

Needs **agent 0.76.6**.

## v1.54.13 — 2026-09-30

On **New policy**, the settings search now sits below the policy's name and **Deployment** choices, just above the list of sections it searches. Typing a search no longer counts as an unsaved change. A policy's own page keeps the search under its title.

## v1.54.12 — 2026-09-30

**Save deployment** on a policy no longer reloads the page, so unsaved changes in the policy editor are no longer lost.

- If nothing changed, for example the policy is already live and **Live** is still selected, a message says so and nothing is sent.
- If the policy has unsaved changes, you're asked first: **Save policy first**, **Save deployment only** (your unsaved edits stay on the page), or **Cancel**.
- Otherwise the deployment is saved in place. The confirmation appears in a dialog, and the status label next to the policy's name updates without a reload.

## v1.54.11 — 2026-09-30

After **Disenroll and factory reset** is sent, a notice at the **top** of the device page now confirms it: *"Factory reset sent to …"*. The page then returns to the device list after **5 seconds**, not 3. In v1.54.10 the notice appeared only near the bottom of the page, out of view, so the page seemed to jump straight to the device list.

## v1.54.10 — 2026-09-30

After **Disenroll and factory reset** is sent, the device page shows the confirmation for 3 seconds, then returns to the device list by itself. There's also a link to go now. It happens only right after sending: opening a device later that's still waiting for its reset doesn't redirect.

## v1.54.9 — 2026-09-30

- **App configurations can be edited.** Each saved configuration in a policy now has an **Edit** button, which opens it with every value filled in. **Save** updates that configuration in place. Before, the only way to change one value was to remove the configuration and enter every value again. If the app's current build no longer offers a key that was saved earlier, that value is kept as it is and the dialog says so, rather than being dropped.
- **New guide: Network requirements.** The ports ATLAS needs, and the timeout that any gateway, load balancer or firewall in front of port 8449 must allow: at least 135 seconds, 180 recommended. It also lists the sites ATLAS fetches from, for networks that inspect HTTPS.

## v1.54.8 — 2026-09-30

Tablets now keep their connection to ATLAS alive while they wait for changes. A tablet holds a connection open for up to two minutes so ATLAS can tell it the moment something changes. Some networks close a connection that stays silent, and on one deployment every wait was cut off after about 40 seconds, so its tablets re-synced every 42 seconds instead of only when something changed. The tablet now sends a small keepalive every 25 seconds, which such networks leave alone.

Needs **agent 0.76.5**.

## v1.54.7 — 2026-09-30

Fixes a password policy re-setting the tablet's lock-screen PIN on every sync, about every 40 seconds, which woke the screen each time. The PIN is now set only when the policy's PIN changes, or when the user changes it on the tablet, in which case it is set back. The same fix applies to a trusted-area geofence, which suspends the PIN once on arrival and restores it once on leaving.

Needs **agent 0.76.4**.

## v1.54.6 — 2026-09-29

Fixes the ATLAS app on the tablet starting its own update twice at the same moment. When Google Play Protect paused the update for a check, the second copy caused a second prompt, and a failed install appeared in the record even though the update had succeeded. The app now runs one sync at a time and never starts an update of itself while one is still waiting. This does not remove Play Protect's check on the update itself; that is still being investigated.

Needs **agent 0.76.3**. Tablets take it with the agent update, which may show the Play Protect prompt one more time.

## v1.54.5 — 2026-09-29

A policy can now be renamed from its own page, with the **Name** field and **Rename** button under the title. This works for the policies **New policy** creates and for standalone policies and templates.

- Renaming a policy renames each of its sections with it.
- A blank name, a name another policy already uses, or a name too long once a section's suffix is added is refused with a message.
- Devices the policy reaches show the new name on their pages.
- **Breach mode** cannot be renamed, and no policy can be given that name, because ATLAS finds the breach policy by it.

## v1.54.4 — 2026-09-29

In a policy's **Required apps**, an app already picked in one row is no longer offered in the dropdown of another. Picking, changing or removing a row, or adding an app group, updates every row's list straight away.

## v1.54.3 — 2026-09-29

**ATLAS MDM** and the **ATLAS launcher** can no longer be deleted from the app library. Their rows on **Apps → Local apps** say *Ships with ATLAS* instead of offering **Delete**, and the API refuses too. The newest build of each also cannot be deleted on its own, because it is the one provisioning hands out and the kiosk runs. Older builds, which pile up with each release, can still be removed through the API.

## v1.54.2 — 2026-09-29

The storage bar on **Apps** and **Content** no longer says *"Reserved for ATLAS — nothing else on this box can use it, and ATLAS cannot exceed it."* That was not true on any current deployment. Since InfraTAK stopped using a reserved storage image, ATLAS keeps its files in an ordinary folder on the host disk, in both fixed and dynamic mode. A fixed size is what InfraTAK plans the box around, but nothing holds that space or stops ATLAS going past it. The bar now always says it shares the disk with the rest of the box, and no longer shows an **Other** figure, which on a shared disk was the rest of the box's usage.

## v1.54.1 — 2026-09-29

Release notes are now organized by version, one section per release, instead of by change. Every release since v0.1.0 has an entry.

## v1.54.0 — 2026-09-29

The plugin catalogs on **Apps → TPC Plugins** and **Apps → TAKWERX Plugins** now say what your library already holds for each plugin:

- **update · you have X** when only older builds are in the library.
- **newer in library · Y** when the library holds a higher build.
- **imported** for the exact build, as before.
- A held build made for a different ATAK version is named.

This is information only. Nothing is imported or repointed on your behalf.

## v1.53.1 — 2026-09-29

The **TAKWERX Plugins** table no longer squeezes the Import column into one letter per line. The author is now shown beside the plugin name.

## v1.53.0 — 2026-09-29

New **Apps → TAKWERX Plugins** tab beside TPC: the TAKWERX plugin catalog, chosen per ATAK version. Every plugin is listed, and third-party plugins are labeled with their author.

Imports are checked against the SHA-256 the catalog publishes. Downloads are https only, and a redirect that would land inside your own network is refused.

## v1.52.13 — 2026-09-29

- Samsung Knox is marked **Coming Soon** while Samsung licensing is delayed: the Knox settings tab (with a placeholder banner; a key you enter is still saved), the Integrations Knox panel, the **Knox Configurations** category in the policy creator, every Knox-only field, and the OEM license row on the device page.
- On the tablet, the build number no longer ends in "-knox", the OEM license row is hidden, and the app no longer tells anyone to enter a key.

Needs **agent 0.76.2**.

## v1.52.12 — 2026-09-29

- A device's page has a new **Groups** section, directly above **Policies reaching this device**: every group the device is in, linked to the group, with its description — or "Not in any group".
- A group can now be renamed on its own page. The name cannot be blank, and a name another group already uses is refused with a message. Renaming is safe: devices and pages refer to groups by id, not by name.

## v1.52.11 — 2026-09-29

While an APK is uploading, clicking outside the upload dialog or pressing Escape no longer cancels it. Before, clicking the page underneath could move you to another page and end the upload without telling you. **Cancel upload** is now the only way to stop an upload, and leaving the page asks you first.

## v1.52.10 — 2026-09-29

ATLAS's own agent and launcher can no longer be chosen in any policy, app group or storefront. They are hidden from every picker, and a save that names them is refused.

The agent is installed at provisioning, and the launcher is applied automatically with any multi-app kiosk, so neither needs choosing. A policy that blocked or restricted the agent could cut the device off from ATLAS. Both stay in the library. The one exception is the **ATLAS Console** tile in a multi-app kiosk, which places the agent on the grid.

## v1.52.9 — 2026-09-28

The app-group picker is now in two parts. An **Add an app…** dropdown with search lists only the apps not yet in the group. Picking one moves it into a list below, and the dropdown stays open so you can add several in a row. Each app in the list has its own remove button. An app with no label is still shown by its package name.

## v1.52.8 — 2026-09-28

Apps are added to an app group from a searchable dropdown instead of a long list of package-name checkboxes, on both the new-group form and each group's page. Apps are listed by name with the package name underneath, sorted alphabetically, and the search matches either. An app with no label is shown by its package name.

## v1.52.7 — 2026-09-28

**Policies reaching this device** lists each policy profile once. It used to show one near-identical row for every section of the profile, and twice over when the profile reached the device two ways. Each profile is now one row, named as the profile, linked to its editor, and listing every route it arrives by. Standalone policies are unchanged.

## v1.52.6 — 2026-09-28

The admin page no longer says "ATLAS does not send mail yet", which had been untrue since alerts arrived in v1.42.0. It now says what this deployment will actually do: send alerts through the mail server you selected, or, if none is selected, discard them. Where InfraTAK's relay is available, it points you to the checkbox that uses it.

## v1.52.5 — 2026-09-24

ATLAS now starts again by itself after the host reboots. Before, its containers stayed stopped after a reboot while every other add-on came back, and the console showed a 502 error the next time you looked.

## v1.52.4 — 2026-09-23

Fixes QR provisioning failing during the agent download. Stored files were sent in tiny pieces, so the 21 MB agent took about four minutes to download and Android's setup wizard gave up. Files are now sent in 1 MiB blocks. The fix also speeds up every app install to managed devices, and every managed-file download.

## v1.52.3 — 2026-09-20

You can now change the Google Play device profile in **Admin** without relinking the account. **Apps → Google Play** can also use a different profile for a single import, and the build records which profile it was fetched with. The profile decides which build Play serves.

## v1.52.2 — 2026-09-19

The policy count on the fleet page now matches the Policies list. It used to count every section of a profile separately, and it counted the hidden breach profile as soon as **Admin → Breach mode** had been opened.

## v1.52.1 — 2026-09-19

Loading the bundled agent can no longer move the fleet back to an older agent build. On the first v1.52.0 update, a library that already held the Knox build was moved down to the plain build. Now a release only moves the fleet forward.

## v1.52.0 — 2026-09-19

The Knox-capable agent (0.76.1-knox) is now the agent the fleet runs. Installing this release moves devices onto it through the agent update. It is the same app as before, not a second one.

The agent now records Samsung's answer to a license activation, including the reason for a refusal. It no longer retries activation on every check-in: an unanswered attempt waits 20 minutes before it is tried again.

## v1.51.0 — 2026-09-18

ATLAS now writes out its device-certificate trust bundle (the root plus every intermediate that has ever signed) as a file that InfraTAK can read. This matters after a certificate-authority renewal: without it, InfraTAK could not see retired intermediates, and devices whose certificates they had signed would have been refused at the edge. Existing deployments write the file the first time they restart on this release.

## v1.50.0 — 2026-09-18

Groundwork for Samsung Knox licensing:

- A new **Samsung Knox** group in Admin holds the license key. The key is stored sealed and shown only as "set".
- The key reaches each device, and the device reports its license status back. That status is shown on the device page and in the ATLAS app on the tablet. A non-Samsung device reports "not applicable".
- A license problem never counts as a failed policy, so it cannot stop a device receiving agent updates.

Needs **agent 0.75.0**.

## v1.49.0 — 2026-09-18

`TAKMDM_ADMIN_GROUP` now accepts a comma-separated list of groups, and membership of any one of them is enough to administer ATLAS. This lets one server run an ATLAS per agency, each with its own admin group, while a global administrator in a shared group can reach them all. A single group name works exactly as before. When somebody is turned away, the refusal lists the groups that would have let them in.

## v1.48.1 — 2026-09-17

The agency name set in v1.48.0 now actually reaches ATLAS. Before this release it was saved in the settings file but never passed to the running application, so the footer did not show it.

## v1.48.0 — 2026-09-17

The footer can now show the name of the agency a deployment belongs to, before the version. When one server runs several ATLAS deployments, this tells you which fleet's console you are in before you push a policy or wipe a tablet. It is set with `TAKMDM_AGENCY_NAME`. If it is left empty, the footer is unchanged.

## v1.47.3 — 2026-09-17

Internal: the public release repository gains a readme. No change to what ATLAS does.

## v1.47.2 — 2026-09-16

Internal: release-publishing tooling. No change to what ATLAS does.

## v1.47.1 — 2026-09-16

The ATLAS container image is now built only from what the application needs. It used to include copies of uploaded APKs, repository caches and internal documents. On the reference box the image went from 4.56 GB to 362 MB. Docker stores images on the host's root disk, outside ATLAS's storage reservation, so every upload had been making it grow there.

## v1.47.0 — 2026-09-16

Both **Apps** and **Content** now open with a bar showing how much of ATLAS's storage is in use against what is left, with **Apps** and **Files** broken out.

It measures the storage ATLAS actually has. Where InfraTAK has reserved space for ATLAS, the bar shows that reservation — a 100 GB reservation reads as 97.9 GB usable, because the filesystem takes some for itself — and the panel says *"Reserved for ATLAS"*. Where there is no reservation, the panel says so: the space is shared with everything else on the box, and the used figure counts all of it.

⚠️ **Apps + Files does not add up to the used figure, and is not meant to.** The repository caches and the database share this space. On a reserved store, that remainder is shown as **Other**. A file that an app and a managed file both use is stored once and counted once, and is shown as **Shared** when there is any.

## v1.46.1 — 2026-09-16

Creating or replacing the enrollment token no longer asks *"Place enrolling devices in these groups"*. The group a device joins is chosen when you **generate its QR**, and nowhere else. It had been the same choice in two places, and a token set to one group with a QR set to another behaved in a way the page gave no hint of. Enrolling into a group works exactly as before, from the QR form.

## v1.46.0 — 2026-09-16

The Enroll page now lists the permanent QR codes this console can draw again, with what each one enrolls into and when it was last shown. **Show QR** redraws the same code — not a new one. Only permanent codes are listed: a fifteen-minute QR is a new credential each time.

⚠️ **Every row is a working credential, not a record of something that happened.** Anyone who photographs one can enroll devices until the token is retired. **Forget** removes the row and nothing else — the code keeps working; only **Retire & create new** stops it. A code whose token has been retired drops off the list by itself.

If a QR had Wi-Fi settings, the Wi-Fi password is kept (sealed) so the code can be reproduced exactly. Generate without Wi-Fi if you would rather nothing was kept.

## v1.45.2 — 2026-09-16

The **Sync now** button has gone from the top bar of the ATLAS app on the tablet. It was a duplicate: the Sync section has its own full-width **Sync now**, and that is still there. The logo now fills the top bar properly on narrower screens.

Needs **agent build 122**.

## v1.45.1 — 2026-09-16

The settings search from v1.45.0 is now on the **New policy** page, which it had missed. That page has the most to search: 94 settings across 42 sections. The search is now on every page with a section rail.

## v1.45.0 — 2026-09-16

A policy page now opens with a search box. Type two or more characters to list every matching setting with its section. Click one, or press Enter, to open that section with the field highlighted.

It searches the words you can see — the setting's name, its help text and its merge hint — and also the field's own key, so a name from a spec or an error message finds it too. Nothing is sent to the server.

## v1.44.2 — 2026-09-16

Ticking **Also set the lock screen** on a wallpaper that was already applied now works. Before, it changed nothing. The agent skips re-applying a wallpaper it has already applied, but it judged "already applied" by the image alone, so changing a checkbox looked like no change. **Stop the user changing it** had the same fault.

Turning **Also set the lock screen** off now removes the image from the lock screen too — but only if ATLAS put it there. A lock-screen picture the user chose is left alone.

Needs **agent build 121**. Each device re-applies its wallpaper once, on its first check-in after the agent update, and that fixes it.

## v1.44.1 — 2026-09-16

The device name label no longer sits on top of the first row of app icons in the kiosk home screen. A band across the top is now kept clear for the label. ⚠️ The band is kept clear even when no device name is shown, because the launcher cannot tell whether one is showing.

Needs **launcher build 13**.

## v1.44.0 — 2026-09-16

The kiosk clock now sits at the bottom of the home screen, just above the dock. With a device ID label shown and a kiosk clock turned on, the two had been drawn in the same place, one on top of the other. The label could not move instead: it is drawn over every app, not just the launcher.

Needs **launcher build 12**.

## v1.43.0 — 2026-09-16

**Kiosk apps** now starts with **ATLAS Console** already in the list. You cannot remove it and there is no build to choose, but the arrows and **Dock** work on it like any other tile. Nothing changes on the tablet, where the console has always been a tile. The list now shows it, and you can place it where you want.

⚠️ **Adding the console by hand used to break the policy**: it came back as a required app reading *"no version chosen"*. The console is never treated as a required app now. ⚠️ A kiosk list holding only the console is not a multi-app kiosk and will not save. Add at least one app of your own.

## v1.42.2 — 2026-09-16

Internal: release records only. No change to what ATLAS does.

## v1.42.1 — 2026-09-16

- ⚠️ **Fixes kiosk mode and multi-app kiosk, which could not start at all.** A kiosk app is made a required app automatically, but those automatic entries named no build, so the app never installed and the device reported it had nothing to lock to.
- The single-app kiosk and every multi-app tile now have a **build** select beside the app.
- ⚠️ **An existing kiosk policy needs its build picked once.** Its page says which app is missing one. ATLAS does not pick a build for you.
- The ATLAS launcher is the exception and needs no build picked. It ships with ATLAS, so there is no wrong build to choose.

## v1.42.0 — 2026-09-16

- **Admin → General** now has alerts: what to be told about, and who to tell.
- There are three kinds of rule, and you can add as many of each as you like. The four categories are device enrolled, disenrolled, out of compliance, and in breach mode. You can also add any number of "no check-in for N" thresholds, each with its own unit, and your own rules on device fields such as battery level or model.
- A **recipient list**, where pausing somebody is not the same as removing them.
- ⚠️ **One message per sweep**, listing everything raised. A bad policy push can put the whole fleet out of compliance at once.
- ⚠️ **You are told once per condition.** A device that has been quiet for three days is quiet on every sweep, but you hear about it only once.
- ⚠️ A device that has **never** checked in is a provisioning problem, not a quiet device, and is reported on its own page instead.
- ⚠️ An alert that cannot be sent is **retried**, not dropped. An alert with nobody to send it to is discarded and logged.
- This is the first mail ATLAS has ever sent. It goes through the server set in **Admin → Email (SMTP)** — your own, or InfraTAK's relay.

## v1.41.0 — 2026-09-16

- **Admin → Email (SMTP)** has a new tick: *use InfraTAK's email configuration*. With it on, the SMTP fields are grayed out and show what ATLAS would send through instead.
- ⚠️ **Needs InfraTAK's Email Relay to be deployed.** If it has not been, the page says so. **Test the relay** only checks that a mail server answers, not that mail will arrive.
- ⚠️ Using the relay needs **no username or password**, by design. The relay holds the provider password itself, and ATLAS never gets a copy.
- Your own SMTP settings are kept while the tick is on, and come back when you untick it.
- ATLAS did not send mail yet in this release. These settings were groundwork for alerts, which arrived in v1.42.0.

## v1.40.1 — 2026-09-15

Maps show tiles again instead of OpenStreetMap's "blocked" tile. ATLAS now sends map-tile requests the way OpenStreetMap's tile policy requires, using its current tile address. Pages still share only the console's address with a tile provider, never the page path. OpenStreetMap's tiles are for light use: a fleet console should point at its own tile server or a commercial provider.

## v1.40.0 — 2026-09-15

- Each required app now has an **Uninstall if withdrawn** tick. With it on, the device removes that app once no policy requires it any more.
- ⚠️ Off by default and set **per app**, because uninstalling destroys the app's data. Ticking it uninstalls nothing by itself — the app is still required; the tick only says what happens once it is not.
- This works on tablets already in the field, including for apps that were installed before the tick existed.
- The agent and the launcher are never removed this way, and an app that came with the device is reported rather than quietly left behind.

Needs **agent build 120**.

## v1.39.0 — 2026-09-15

- **Breach mode** is a new button on a device's page, for a tablet in the wrong hands. It **replaces every policy on that device** with a breach policy that blocks the apps in your library, empties the directories you name, forces on a passcode you chose, shows a lock-screen note, and reports the device's position every minute.
- ⚠️ This is deliberately **not** a factory reset, because a wiped device stops reporting where it is. **Disenroll** is still there when you want that instead.
- The breach policy is set up in **Admin → Breach mode**, and can only be changed there. It is hidden from every list and picker and cannot be assigned, so it cannot be applied to a group by mistake.
- The device page shows **breach sent** separately from **breach applied**, so a tablet that never came back does not look like one that obeyed.
- Clearing breach mode restores the device's policies exactly, but not its data. A device that has been in someone else's hands should still be wiped and reprovisioned.

Needs **agent build 119**.

## v1.38.0 — 2026-09-15

- A policy or profile can be built complete — content, devices, groups — and **held back**, either indefinitely or until a date and time you name. You choose this when you create it, and can change it from its page later.
- A scheduled policy goes live by itself. ⚠️ It does not depend on the server being up at that minute: a server that was down turns it on when it comes back, and a device that checks in first still gets it.
- Times use the console timezone (**Admin → General**), and every schedule is shown back to you in **both** that zone and UTC.
- Held and scheduled policies are marked in the Policies list.

## v1.37.3 — 2026-09-15

Internal: security-audit records only. No change to what ATLAS does.

## v1.37.2 — 2026-09-15

Fixes the phone menu from v1.37.0, which closed again on the same tap that opened it.

## v1.37.1 — 2026-09-15

Fixes the phone menu from v1.37.0: the full navigation banner was still being shown beside the **Menu** button.

## v1.37.0 — 2026-09-15

On a phone or other narrow or touch-only screen, the console's navigation is now a **Menu** button that opens a grid of tiles. It replaces the full banner, which used to take up most of the screen. Desktops and touch laptops with a mouse keep the banner.

## v1.36.0 — 2026-09-15

ATLAS now checks two things on every console request:

- The request must carry a secret that only InfraTAK's proxy adds after sign-in, so a process on the host cannot fake an administrator.
- The signed-in user must be in the admin group, which the InfraTAK module sets to Authentik's own **authentik Admins** — a group that always includes whoever installed ATLAS. Before, anyone Authentik let through was treated as an administrator.

Both checks are switched on by the InfraTAK module. The emergency way back in (break-glass) is to clear `TAKMDM_PROXY_AUTH_SECRET` from `.env` and run `docker compose up -d api`.

## v1.35.1 — 2026-09-15

Internal: security-audit records only. No change to what ATLAS does.

## v1.35.0 — 2026-09-15

When the agent or launcher shipped in a release cannot be loaded, because it is signed with a different key from the one already in your library, **Admin → Agent updates** now says so and explains how to fix it. Before, the refusal appeared only in the container logs, while the console went on showing the old agent as current.

## v1.34.0 — 2026-09-15

The agent and launcher are now signed with a dedicated ATLAS signing key. Before, they shared a key with an unrelated app published on Google Play. Needs **agent 0.72.0** and **launcher 0.11.0**.

⚠️ Android will not update an app to a build signed with a different key, so a deployment that already holds builds signed with the old key refuses the new ones (see v1.35.0).

## v1.33.1 — 2026-09-15

The InfraTAK module page now handles the offline root in one banner: save the recovery file, download it, upload it back, and the root key is removed from the server. A new deployment also creates its intermediate certificate automatically. After that, the only thing you need to do with the certificate authority is keep the recovery file and upload it about twice a decade.

## v1.33.0 — 2026-09-15

Adds the commands that turn the certificate authority's root key into a recovery file you keep: export it, check that a saved copy still matches, and delete it from the server once something else can sign. Checking a saved copy never writes it to the server's disk. Deleting a second time does no harm.

## v1.32.0 — 2026-09-15

- Device certificates now last 90 days instead of 825. Devices renew them on their own, so a certificate copied off a tablet stops working much sooner.
- Only the ATLAS launcher can open the ATLAS app screens behind its kiosk tiles. Other apps can no longer launch them.

Tablets must be enrolled onto **agent 0.71.0**, with **launcher 0.10.0**.

## v1.31.0 — 2026-09-14

The admin page no longer tells an operator that the root key is off the server when it is not. It now shows a warning for as long as the root key is still on the server, including when you created the intermediate certificate but did not delete the root. The reassuring message appears only once the key has actually gone.

## v1.30.0 — 2026-09-14

Device and enrollment requests are now rate limited. Limits are counted per device (by its certificate) and per enrollment token, not per network address, so hundreds of tablets behind one Wi-Fi connection are not throttled together. The limits are set generously enough for bulk policy edits and a provisioning bench. The agent download used during provisioning is deliberately not limited, because a throttled download fails inside Android's setup wizard.

## v1.29.0 — 2026-09-14

The geocoder and address-suggestion URLs in **Admin → Location** can no longer be used to reach the server's own internal services. A geocoder on your own private network still works. Loopback, link-local and cloud-metadata addresses are refused, and a redirect cannot lead anywhere more internal than where the request started.

## v1.28.0 — 2026-09-14

- Uploads over the size limit are now refused as they arrive, instead of after the whole file has been read into memory. InfraTAK's proxy also gets its own upload limit, set slightly above ATLAS's so that ATLAS gives the readable error.
- The release agent no longer contains a debug receiver that could have pointed it at a different management server.

Needs **agent 0.70.1**.

## v1.27.0 — 2026-09-14

- The console now sends strict security headers and no longer runs inline scripts. This also fixes a device serial number being able to run script in the administrator's browser.
- SMTP, Active Directory and SMS passwords are now stored sealed. Settings saved before this release still work.
- A DTED archive entry that would unpack outside its folder is refused.
- Links in guides are restricted to safe types, and the CSRF cookie cannot be read by page scripts.

## v1.26.0 — 2026-09-14

Updates the server's libraries to clear 24 published security advisories, including in the code that reads every upload and handles every request. Test tools are no longer installed in the running image.

## v1.25.0 — 2026-09-14

The trusted-proxy setting from v1.16.0 now reaches the running application. It was being written to the settings file and never passed on, so it had no effect. It takes effect on the next ATLAS update after this one.

## v1.24.1 — 2026-09-14

Internal: release records only. No change to what ATLAS does.

## v1.24.0 — 2026-09-14

Adds a certificate-authority status report for the InfraTAK module page to display. It shows what is signing certificates, when that expires, and whether the root key is still on the server, and it asks for attention 180 days before expiry.

## v1.23.0 — 2026-09-14

A device certificate can no longer outlast the certificate that signed it: its expiry is capped one day before its issuer's. As an issuer nears expiry, devices renew more often and move onto its replacement by themselves. Certificate signing is refused, with the command that fixes it, if the issuer has already expired.

## v1.22.0 — 2026-09-14

Devices now renew their own certificates before they expire, over the connection they already have. Nobody needs to touch a tablet. A failed renewal leaves the working certificate in place and tries again. The console shows the issuing certificate and its expiry, with a warning 180 days ahead. New intermediate certificates now default to five years.

Needs **agent 0.70.0**.

## v1.21.0 — 2026-09-14

Server side of certificate renewal: a device can ask for a new certificate using the certificate it already has. A revoked device cannot renew. Devices start using this in v1.22.0.

## v1.20.0 — 2026-09-14

The default lifetime of an intermediate certificate is now longer, because at this point devices could not yet renew and a short intermediate would cut their certificates short. The command warns you, and shows the numbers, when a shorter lifetime would shorten device certificates.

## v1.19.0 — 2026-09-14

ATLAS can now keep its certificate-authority root off the server. An offline root signs only a short-lived intermediate, and the intermediate on the server signs devices, so a stolen server key can be revoked instead of forcing every device to re-enroll. When the root key is missing, ATLAS refuses to start and tells you how to recover, instead of quietly creating a new authority that every enrolled device would reject.

## v1.18.1 — 2026-09-14

Internal: test records only. No change to what ATLAS does.

## v1.18.0 — 2026-09-14

Device certificates are now checked along the full chain to a trusted root, as groundwork for an offline root. Nothing changes for existing deployments or devices.

## v1.17.1 — 2026-09-14

Every InfraTAK deploy and update now checks whether ATLAS is restricted to administrators in Authentik, and says so in the deploy log and on the module tile when it is not. If Authentik cannot be reached, the last known answer is kept. ATLAS also logs at startup when it trusts every signed-in user as an administrator.

## v1.17.0 — 2026-09-14

Private keys are now created readable only by ATLAS from the start, and the `pki/` folder is private. At startup ATLAS warns about any key file whose permissions have been widened, and says how to fix it.

## v1.16.1 — 2026-09-14

Internal: security-report records only. No change to what ATLAS does.

## v1.16.0 — 2026-09-14

The console only accepts administrator requests from addresses listed in `TAKMDM_TRUSTED_PROXIES`, which the InfraTAK module supplies. If the setting is empty, nothing changes and ATLAS logs a warning at startup.

## v1.15.2 — 2026-09-14

Internal: security-audit records only. No change to what ATLAS does.

## v1.15.1 — 2026-09-14

Internal: security-audit records only. No change to what ATLAS does.

## v1.15.0 — 2026-09-14

The policy names under **Policies reaching this device** now link to their editors. A section of a profile opens the profile it belongs to.

## v1.14.3 — 2026-09-14

The location-history table heading names the console timezone instead of "UTC". If the rows fall either side of a daylight-saving change, the heading shows the zone's full name.

## v1.14.2 — 2026-09-14

The rest of the console now follows the timezone setting too: map pop-ups, every report, and the From/To date boxes. A date you type now means that day in the console timezone. The location-history CSV export stays in UTC, and its column headers say so.

## v1.14.1 — 2026-09-14

Devices enrolled before v1.12.0 now also get the default location-reporting interval. Before, only newly enrolled devices got it. The location-history retention field now shows its 30-day default instead of an empty box.

## v1.14.0 — 2026-09-14

A new **Admin → General** tab sets the console timezone. Timestamps on console pages are shown in that zone. Stored times are unchanged, and devices never see this setting.

## v1.13.0 — 2026-09-14

**Locate** and scheduled location reports now ask the device for a fresh position. Before, they read whatever position another app had last left behind, which could be hours old and somewhere else. If location is switched off on the device, **Locate** now switches it on. A fix that carries no accuracy is no longer shown as ±0 m. Not yet confirmed on a tablet with no other location app running.

Needs **agent 0.69.0**.

## v1.12.0 — 2026-09-14

Every enrolled device now reports its position, every 15 minutes by default. **Admin → Location** sets that default. A policy that sets the interval to 0 still turns tracking off for its devices. The location-history retention field shows its 30-day default.

## v1.11.0 — 2026-09-14

Devices are renamed on their own page only; the rename box has gone from each row of the fleet table. The device page now shows status under the name, then **Actions**, then **Device info** beside **Location**.

## v1.10.0 — 2026-09-14

The multi-app kiosk dock now holds five apps across instead of six, and wraps to a second row beyond that. Needs **launcher 0.9.0** (build 9).

## v1.9.0 — 2026-09-14

- The kiosk guide now covers the multi-app kiosk: tiles, dock, grid, clock and settings rows.
- ⚠️ **Power off** needs the ATLAS power menu turned on in the device's accessibility settings before the kiosk policy is assigned.
- ⚠️ **Radios off** turns off Wi-Fi and Bluetooth, not airplane mode, and does not affect the cellular radio.
- New guide, **Identify a device on sight**, covering wallpaper and the device ID label. The label cannot appear on the lock screen; the guide explains how to use the lock-screen message for that instead.

## v1.8.0 — 2026-09-14

Guides updated to match the product. Tags are no longer mentioned (assignment is to a device or a group), and the permanent enrollment QR is now documented. Also updated: storefronts, choosing an exact app build, kiosk as its own policy category, and data packages and DTED archives in file management.

## v1.7.2 — 2026-09-13

The assign form on a group's page no longer disappears once everything has been assigned. A profile already on the group is listed as "already assigned".

## v1.7.1 — 2026-09-13

A group's page can now be given a policy profile, which is what **New policy** creates. Profiles and standalone policies are in one picker. Adding a profile to a group adds that group, and leaves the profile's other groups and devices as they were.

## v1.7.0 — 2026-09-13

A group's page now shows the profiles assigned to it, and counts them. Before, a group with a profile said "nothing assigned". A single section of a profile can no longer be assigned to a group on its own.

## v1.6.1 — 2026-09-13

Saving a policy and then leaving the page no longer warns about unsaved changes that nobody made.

## v1.6.0 — 2026-09-13

The strict "must not be installed" package list has been removed; use the blocklist. Where an app cannot be uninstalled, the blocklist hides it instead. ⚠️ Packages that were listed only there are **not** moved to the blocklist, because that would start hiding apps you had asked to have deleted. Add them to the blocklist yourself if you still want them blocked.

## v1.5.0 — 2026-09-13

The app blocklist has three tickboxes that fill in the app stores for you: Google Play, Galaxy Store, and the third-party stores. The package names are written into the visible list, so you can check them, add a store, or remove one. Google Play services is deliberately left out, because ATAK and location depend on it.

## v1.4.0 — 2026-09-13

The Google Play device profile is now picked from a list, grouped by CPU architecture, instead of typed. ⚠️ Pick a 64-bit profile for 64-bit tablets: a 32-bit profile gets a working APK that is the wrong build for the device.

## v1.3.2 — 2026-09-13

After linking a Google Play account, the admin page and the success message now send you to **Apps → Google Play**, the tab that uses it.

## v1.3.1 — 2026-09-13

Internal: InfraTAK module branch housekeeping. No change to what ATLAS does.

## v1.3.0 — 2026-09-13

ATLAS now reports the version it is actually running, at `/version` and `/healthz`. This lets InfraTAK tell a finished update from a checkout that was never rebuilt.

## v1.2.2 — 2026-09-13

Reloading the page after generating an enrollment QR, or coming back to it after your sign-in lapsed, now returns you to the Enroll page. Before, it showed a raw "Method Not Allowed" error. The Wi-Fi details are not carried over.

## v1.2.1 — 2026-09-13

The Google Play panel no longer repeats itself when no account is linked.

## v1.2.0 — 2026-09-13

The logo in the top bar is twice the size, and the menu text is half as large again. On screens narrower than about 1400px the menu wraps onto a second line.

## v1.1.1 — 2026-09-13

Every form label now sits directly above its own field, on the groups, manage, storefront, new policy and profile pages.

## v1.1.0 — 2026-09-13

Required fields now show a red asterisk everywhere. This also fixes an error that stopped part of the Apps page's scripts from running.

## v1.0.2 — 2026-09-13

- **Apps → Google Play** no longer offers a search box until an account is linked, and says what to do instead.
- Links to a particular tab, such as **Admin → Google Play**, now open that tab.

## v1.0.1 — 2026-09-13

Internal: release process records only. No change to what ATLAS does.

## v1.0.0 — 2026-09-13

ATLAS now has numbered releases, so InfraTAK can tell when an update is available. The footer shows the version, with the exact build one hover away. When a release brings a new agent build, it is offered to the fleet automatically. This never overrides an agent update channel you have paused or pinned, and the launcher is never offered this way.

## v0.1.4 — 2026-09-13

The agent and the launcher now ship with ATLAS and are loaded into the library at install, so a fresh deployment can enroll devices straight away. The launcher is made available but not installed; policies assign it.

## v0.1.3 — 2026-09-13

The agent's signature checksum for the provisioning QR is now read from the uploaded agent build, so uploading the agent is the only setup needed. A configured checksum that does not match the build is refused.

## v0.1.2 — 2026-09-12

A blank admin group now stays blank: access is left to the identity provider, as intended. Before, a blank value silently turned into a group that did not exist, and every administrator was refused.

## v0.1.1 — 2026-09-12

A deployment can now set its own database password, and the setting that controls whether the TAK Server CA is included in provisioning now takes effect. Leaving an optional setting empty no longer stops the container starting.

## v0.1.0 — 2026-09-12

ATLAS appears as a module on the InfraTAK Marketplace and can be installed from there.

## Before v0.1.0

- The server, agent and protocol: stacked policies, enrollment and mTLS, desired-state check-in, the APK/XAPK pipeline, the managed-file marketplace, the Device Owner agent, kiosk, remote diagnostics, multi-identifier device identity, and the single persistent enrollment token.
- An eight-section console — Enroll, Manage, Policies, Apps, Content, Reports, Admin, Guides — themed to the ATLAS banner.
- **Manage**: a fleet table with device name, serial, model, the policies reaching each device, version and convergence, with filtering and sorting.
- **Policies**: Device, Templates and Archived tabs, and a guided composite policy creator with a category rail.
- **Apps** with local packages, an ATLAS store flag and app groups. **Content** with managed files and their deployment.
- **Reports** (fleet inventory, convergence and compliance, policy deployment, command history, app inventory, marketplace selections), each downloadable as CSV.
- **Admin**: certificates with per-certificate revoke, EULA, SMTP, AD, SMS and geofencing settings, and custom device attributes.
