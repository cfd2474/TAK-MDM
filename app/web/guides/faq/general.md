# FAQ — general

## Can ATLAS take over devices that another MDM manages?

Not in place. Each device must be factory reset and enrolled with an ATLAS QR
code. Android lets an app become Device Owner only during setup, and only the
current owner can hand Device Owner to another app. See
[Move devices from another MDM](/guides/howto/migrating-from-another-mdm) for the
order of work and how to bring device names across.

## Does ATLAS need managed Google Play?

No. Apps are sideloaded APK/XAPK. The agent installs them with `PackageInstaller`
under Device Owner privilege.

ATLAS can *fetch* from Google Play — Apps › Google Play, as one nominated
account linked under Admin — but that is a download source, not managed Play.
What arrives is an APK, held like every other upload, and it is still the agent
that installs it.

## How quickly does a policy change reach a device?

Immediately when the device is online — a long-poll "doorbell" wakes it in the
same second. Polling on a ~15-minute floor is the correctness guarantee for a
device that is offline.

## What happens when a device is offline for weeks?

Nothing is lost. On its next check-in it receives one declarative desired state
and converges. Transient commands (lock, locate) expire rather than surprising a
device that reappears.

## Can I remove an app with a policy?

Yes — the **blocklist** (`blocked_packages`). An ordinary app is uninstalled; one
that ships with the device is hidden instead, because a preinstalled app cannot
be removed.

⚠️ So "removed" means different things for the two cases. Uninstalling destroys
the app's data and reclaims its storage. Hiding does neither — the app is
unusable but still there — and it is reversible: take the package off the list
and the agent unhides it, having only ever hidden what it hid itself.

## Is the console authenticated?

It is meant to sit behind Authentik forward auth (`TAKMDM_ADMIN_AUTH_MODE=forward_auth`).
The `disabled` mode is for local development and says so loudly.

## Can I leave a policy open in the editor for a long time?

Yes. Each save carries a security token that proves the save came from the
console. All your console tabs share one token, so opening another page does
not break a policy you are still editing. A token lasts 8 hours. If a save is
refused because its token is out of date, the editor gets a new token and saves
again by itself, and everything you entered stays on the page. If that save is
also refused, the editor says so. Sign in again in another tab, then save again.

## Does ATLAS send email?

Yes: alert emails. You choose what is worth an email and who receives it under
**Admin › General**, and ATLAS sends through the mail server on **Admin › Email
(SMTP)**. ⚠️ With no mail server set, or nobody on the recipient list, alerts
are discarded rather than sent, and the page says so. See
[Alerts](/guides/howto/alerts).

## Can ATLAS send email through InfraTAK?

Yes, and it needs no credentials from you. In **Admin › Email (SMTP)**, tick
*Use InfraTAK's email configuration* and save. The page then shows what ATLAS
would send through.

⚠️ **InfraTAK's Email Relay has to be deployed first.** Configure it in the
InfraTAK console; if it has not been, ATLAS says so on the same page and nothing
will send. If you set the relay up *after* deploying ATLAS, run an ATLAS update
so it picks the settings up.

**Test the relay** opens a connection and reads the greeting. It sends nothing.
⚠️ That proves a mail server answered — not that mail will arrive. The provider
can still refuse the sender or the domain, and only a real alert email would
show that.

Why no username or password: the relay is Postfix on the same host, and it
accepts mail from ATLAS's container without authenticating. Postfix holds the
provider credential itself, so there is never a copy of it inside ATLAS.

Your own SMTP settings are kept while inheriting, not replaced — untick the box
and save, and they come straight back.

## Where do I get a Samsung Knox license?

You do not need one. ATLAS ships with a Knox license key. Switch **Enable
KNOX** on in **Admin › Samsung Knox**, and every Samsung device on this ATLAS
activates it.

You can use a key of your own, but Samsung activates a key only for an app that
is associated with it. A free **KPE Premium** key from the Knox Admin Portal
(central.samsungknox.com → **Licenses** → **Manage license keys**) is not
associated with the ATLAS agent, so Samsung refuses it with error 208. To
associate it, you need a Knox Partner account and Samsung's approval to use the
**License keys** page of the Knox Developer Portal. There, register the key and
upload the ATLAS agent APK. Samsung explains the license in
[Knox Platform for Enterprise licenses](https://docs.samsungknox.com/admin/knox-platform-for-enterprise/before-you-begin/knox-platform-for-enterprise-licenses/).

Enter your own key in **Admin › Samsung Knox** (**Use your own key**). Every
Samsung device on this ATLAS uses the same key.

## How do I move from my own Knox key to the ATLAS key?

Do this if you entered a key before ATLAS shipped with one, and that key works.
ATLAS keeps a working key of your own until you change it. If Samsung refuses
your key (for example **Failed** with code 208), ATLAS moves to its own key by
itself, and you do not need these steps.

1. Update ATLAS to v2.26.0 or later.
2. Open **Admin › Samsung Knox**. Under **License key**, the page says *your own
   key*.
3. Select **Use the ATLAS key**, and confirm.
4. Wait for each device's next check-in. The device activates the ATLAS key,
   then removes your key.
5. Open a device's page. Under **OEM license**, it shows **Active**, with the
   last characters of the key. Compare them with **Current key** in **Admin ›
   Samsung Knox**: when they match, the device is on the ATLAS key.

While a device moves, its page can show **Active on another key** for a short
time. The **Key status** banner in Admin counts the devices on each key.

We tested this on our own Samsung devices: they moved from a development key to
the ATLAS key.

## When does the ATLAS Knox key expire, and what do I do then?

The key has an end date. **Admin › Samsung Knox** shows it under **Current
key**, as **Expires** with the days left, and the dashboard's **Knox key** tile
shows it too (for the key in v2.26.0: 2028-11-10). You do not renew it. A later ATLAS release
has a renewed key, so you only update ATLAS.

- From 90 days before the date, the dashboard's **Knox key** tile and the **Key
  status** banner are amber and say **Expires soon**. Update ATLAS then.
- After the date, they are red and say **Expired**. Samsung devices cannot apply
  Knox settings until you update ATLAS.

This applies only while you use the ATLAS key. A key of your own has its own
date, and you renew it with Samsung.

## A device's Knox license says "Failed", code 208

Samsung refused the key, because the key is not associated with the ATLAS agent.
This happens with a key of your own that you generated in the Knox Admin Portal,
and with a key that another MDM used before.

ATLAS corrects this by itself. When Samsung refuses your own key on a device,
and no device is active on that key, ATLAS moves to the key that ships with it.
**Admin › Samsung Knox** then says that ATLAS moved to this key by itself, with
the date and Samsung's code. Each device activates the ATLAS key at its next
check-in. To try again sooner on one device, select **Retry activation** under
**OEM license** on its page.

ATLAS waits one hour after you save a key before it does this, so that devices
have time to try the new key. It never replaces a key that is active on a
device. To move at once, select **Use the ATLAS key** in **Admin › Samsung
Knox**.

## A device's Knox license stays on "Activating"

The device's page shows the license under **OEM license**. **Activating** means
the device asked Samsung to activate the key and is waiting for the answer.
Samsung usually answers within a minute. If Samsung does not answer within 20
minutes, the device asks again by itself, and the page says *"Samsung did not
answer the last activation request within 20 minutes"*.

To ask again at once, press **Retry activation** under **OEM license**. The
device does so at its next check-in. The button shows only while the license is
Activating, Failed or on another key, and you can use it once every 5 minutes.
It never activates a license that is already active.

If Samsung never answers, check that the device can reach Samsung's servers,
and collect the device's logs: look for lines with `SamsungLicenseGateway`,
`KnoxLicenseStatusReceiver` and `OEM license`. When Samsung refuses, the page
shows Samsung's error code next to the reason.

## Can ATLAS update Google Play services on devices with no Google account?

Yes. Turn on **Keep Google Play services updated by ATLAS** in a policy's App
Management section. ATLAS downloads the right Google Play services build for
each device model from Google Play and installs it as the device manager, with
no prompt on the device. It works with the Play Store disabled.

We tested it on a Galaxy Tab S10 FE (Android 16). Samsung names the Play Store
as the app that updates Google Play services, and the install still went through
silently. If the Play Store is not disabled, it can also update Google Play
services by itself, even with no account. See
[Keep Google Play services updated](/guides/howto/app-sources#keep-google-play-services-updated).

## Do different device models get different builds of a Google Play app?

Yes. Google Play gives each device model the build that suits it: its screen
density, CPU type and languages, sometimes a different version. On Apps ›
Google Play, download with **All my models** and ATLAS gets the app once for each
of your device models, and each device installs only its own model's parts.
**Update All Play Apps** does this for every Google Play app in your library. See
[Google Play](/guides/howto/app-sources#google-play).

## Can ATLAS update apps that came with the device, like Chrome or WebView?

Yes, when Google Play offers them for the device's model. In a policy's **App
Management** section, list them under **Keep these system apps updated by
ATLAS**, or press **Google core**. ATLAS downloads each newer build as the
device's model and installs it with no prompt, only on devices that already have
the app and only when it is signed like the device's own copy. We tested it on a
Galaxy Tab S10 FE with WebView, Chrome, Gmail and Samsung's My Files. **Apps ›
System apps** shows which system apps are behind. Most of Samsung's own apps are
not on Google Play, so they cannot be updated this way. See
[Keep system apps updated by ATLAS](/guides/howto/app-sources#keep-system-apps-updated-by-atlas).

## Can app updates happen automatically?

Yes. Under **Admin › Google Play › Automatic Play updates**, choose every how many
days and at what time ATLAS runs **Update All Play Apps**. Choose a **test group**
to get new builds first, and set an **App update window** in the policy for the
hours devices may install them. Devices whose policy says **Always the newest
build** get the new builds; a pinned build does not move. See
[Update All Play Apps](/guides/howto/app-sources#update-all-play-apps).

## Can devices restart on a schedule?

Yes. In a Restrictions policy, under **OS updates**, tick the **Scheduled restart
days** and set **Scheduled restart from** and the **Restart window**. Each device
restarts once on those days at its own moment inside the window, so a fleet does
not restart together, and a device on a phone call tries again later in the
window. It needs agent 0.134.0 or later. To restart one device now, use
**Restart** on its page. See
[Scheduled restart](/guides/howto/building-a-policy#scheduled-restart).


## An app started after a restart does not work until someone opens it

Some apps, for example a phone (SIP) app, must be on the screen for a while
before their background part works. Give the app a row under **App Management →
Start after restart → Timing for each app**, with an **In front** time such as
30 seconds, and a **Wait** if it needs the network first. **Return to the home
screen: No** leaves it on the screen. It needs agent 0.135.0 or later.
ATLAS opens only an app that does not start itself after a restart; if the
device log says the app "starts itself after a restart; left alone", the timing
is not used, and **Knox Configurations → Keep apps running** is the next thing
to try. See
[Start apps after a restart](/guides/howto/building-a-policy#start-apps-after-a-restart).

## How do I find devices that are behind on OS or Google Play system updates?

On **Manage › Devices**, use the **Updates** filter: **OS update waiting** (also
7+ and 30+ days) and **Play system update 3+ months old** or **6+ months old**.
To flag them, add **Maximum days an OS update may wait** or **Maximum Google
Play system update age** to a Compliance policy. A Google Play system update
needs a Google account and a visible Play Store, so **Disable Play Store** stops
them. See [Compliance](/guides/howto/compliance#finding-devices-that-are-behind-on-updates).

## Do I have to add Google Play services or the "Google core" apps to the library first?

No. With **Keep Google Play services updated by ATLAS** or **Keep these system
apps updated by ATLAS** in a policy, ATLAS downloads the apps from Google Play
and adds them to the library by itself, once for each device model in the
policy. A model new to the policy is checked within minutes, then once a day.

What it needs: a Google account linked on **Admin › Google Play**, and each
model checked in once. For system apps, also a package list from the devices
(**Apps › System apps › Refresh device lists**): ATLAS downloads only the system
apps your devices have, and only those Google Play offers their model. You can
follow the downloads in the **Play updates** list on the Apps page. See
[Keep Google Play services updated](/guides/howto/app-sources#keep-google-play-services-updated)
and [Keep system apps updated by ATLAS](/guides/howto/app-sources#keep-system-apps-updated-by-atlas).

## Can I see a device's battery health, temperature or Wi-Fi signal?

Yes, on the device page's **Health** card, with agent 0.136.0 or later: battery
health, temperature, power source, voltage and charge cycles, Wi-Fi network and
signal, each SIM's signal, free storage and memory, and the time since the last
restart. **Details** has the history, one reading every 15 minutes at most. See
[Troubleshooting tools on the device page](/guides/howto/certificates-and-troubleshooting#troubleshooting-tools-on-the-device-page).

## Why did a device restart, and when?

The device page's **Events** card lists each restart, with how long the device had
been up, how long it was off and whether it shut down cleanly (agent 0.137.0 or
later). A restart without a clean shutdown means a power loss, a crash or a forced
restart. Charger, battery and network events beside it often explain why. Turn on
**Restrictions → Device events → Security logging** to have Android record every
start and shutdown even when the agent was not running. See
[Troubleshooting tools on the device page](/guides/howto/certificates-and-troubleshooting#troubleshooting-tools-on-the-device-page).

## How do I find the devices with a failing battery, overheating, weak Wi-Fi or low storage?

On **Manage › Devices**, use the **Health** filter: restarted more than 3 times in
24 h, battery hot, battery health not good, always on the charger, weak Wi-Fi or
low storage. The dashboard counts each under the fleet bar. To be told, add a
custom alert rule on the same facts, for example **Restarts in the last 24 hours**
is more than 3. Devices need agent 0.136.0 or later (0.137.0 for restarts). See
[Troubleshooting tools on the device page](/guides/howto/certificates-and-troubleshooting#troubleshooting-tools-on-the-device-page).

## Can ATLAS stop devices charging at 80% or 85%?

Not at the moment. Android has no setting a device manager can use for it. On
Samsung devices, Samsung's own **Knox Service Plugin** can (its *battery protection*
setting, or charging start and stop levels from KSP 26.08, with a Knox Premium
license), but ATLAS cannot configure the Knox Service Plugin yet. Other makers
offer no way for a device manager to do it. To find devices that are always on a
charger, use **Manage › Devices › Health › On the charger 90% of the last 7 days**.
