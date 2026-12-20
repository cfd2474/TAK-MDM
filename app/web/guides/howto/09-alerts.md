# Alerts

Email when the fleet needs attention. Set up in **Admin → General**, in two
parts: what is worth being told about, and who gets told.

## Who gets told

**Alert recipients.** Add an address, optionally with a name. ⚠️ An empty list
means nothing is sent — alerts with nobody to send to are discarded, not queued,
so that the first address you ever add does not arrive to a backlog of
everything since the server was built.

**Paused is not removed.** If an address starts bouncing or somebody goes on
leave, pause them: they stop receiving today and the record of who was on the
list stays.

## What is worth being told about

Four kinds, and you can have as many as you like of each.

**Turn an alert off without removing it.** Each alert has an **On** switch in
its row. Select **yes** to pause it, and **paused** to turn it on again. A
paused alert sends nothing and, for an update check, does not check.

**When something happens.** Pick one of these events:

- A device finished enrolling.
- A device was disenrolled.
- A device stopped applying its policy.
- A device was put into breach mode.
- A device started failing a compliance rule.
- A device meets its compliance rules again.
- A device's user declined the EULA. The device is reset.
- A device with an expired certificate was restored with the security code.
- An already-enrolled device enrolled again.
- A re-enrollment is waiting for the security code on the tablet.
- ATLAS failed to answer a device's check-in.

"ATLAS failed to answer a device's check-in" is an ATLAS fault, not the
device's: the device reached ATLAS, but gets no policy and no actions until a
check-in is answered. It is raised once when it starts, not at every check-in.
The device shows **Can't deliver policy** until a check-in is answered again.

"An already-enrolled device enrolled again" is worth a rule of its own. A wipe
and re-provision does this. So does someone who claims that device's identity
with a leaked enrollment QR. If you didn't just re-provision the device, look
at it. Each one is also in the audit log, with or without a rule.

"A re-enrollment is waiting for the security code on the tablet" means a
tablet asked to take over a device's record and could not prove it is the same
tablet. See [Device certificates, recovery and
troubleshooting](/guides/howto/certificates-and-troubleshooting).

⚠️ "Stopped applying its policy" fires on the *change*, not the state. A device
that has been failing for a week reports it on every check-in; you are told once
when it breaks and once more if it recovers and breaks again.

**When a device goes quiet.** No check-in for a span you choose, with its own
unit — 90 minutes, 72 hours, 14 days. Add several: a short one to notice a
device dropping off, a long one to catch a tablet nobody has picked up in a
fortnight.

⚠️ **A device that has *never* checked in is a different problem** and is not
covered by these. That is a provisioning failure, and it is already reported on
the device's own page. Alerting on it here would tell you about every device in
the fleet the moment you created a threshold.

⚠️ The shortest threshold allowed is fifteen minutes. Anything shorter is true
of every healthy device all the time.

**When a device looks like this.** Pick a device field, a test and a value —
battery level under 20, model contains SM-X, compliance is failed. Give it a
name you will recognize in a list.

Device health fields (agent 0.136.0 or later): **Battery temperature (°C)**,
**Battery health**, **Wi-Fi signal (dBm)**, **Storage free (%)**, **Restarts in the
last 24 hours**, **Percent of the last 7 days on the charger** and **Blocked site
lookups in the last 24 hours**. For example: restarts in the last 24 hours is more
than 3, or battery temperature is at least 45, or blocked site lookups is more
than 25. Numbers are whole numbers.

⚠️ **A device with no value for the field never matches**, whatever the test. A
tablet that has never reported its battery is not a tablet whose battery "is not
20" — otherwise every device yet to check in would match.

**When an app or plugin in the library has a newer release.** On a schedule
you set, ATLAS checks a plugin catalog or Google Play. It tells you when a
newer build exists of something you already hold. Choose the source and what
to check against:

- **TAKWERX marketplace**, for an ATAK version written the marketplace's way,
  such as `5.8.0.CIV`.
- **TAK.gov (TPC)**, for an edition (CIV, GOV or MIL) and a version. ⚠️ This
  needs the TAK.gov account linked on **Admin → TAK.gov**.
- **Google Play**, asked as one of your own devices. ⚠️ This needs the Google
  account linked on **Admin → Google Play**, and at least one enrolled device
  that has checked in.
  - Play answers per device, so choose the model your fleet runs. The
    Flagship Smartphone can't be chosen here.
  - It checks only the apps you imported from Google Play.
  - Play can roll a release out gradually, so a later download may still get
    the older build for a while.
  - The alert only tells you. To download Google Play updates by themselves,
    set **Automatic Play updates** under Admin › Google Play (see
    [App sources](/guides/howto/app-sources#update-all-play-apps)).

Each source is its own alert, so to watch several, add one of each. You can
add more than one ATAK version or device, too.

**A TAKWERX alert can also import what it finds.** Tick **Import new builds
automatically** when you add it, or click that link on its row later (**Stop
importing automatically** turns it off). Then each newer build goes into the
library as well, and devices whose policy uses **Always the newest build** get
it silently at their next check-in. This is the way to keep plugins current on
managed devices, kiosks included; see [App
sources](/guides/howto/app-sources#plugin-updates-on-managed-devices).

- It imports only plugins already in your library, never a new one.
- It imports only a build the catalog publishes a checksum for, signed by the
  same certificate as the build in your library.
- If a test group is set under **Admin › Google Play**, the build goes to the
  test group first, and to the other devices some days later.
- A policy that names an exact build keeps that build.
- The email says which builds were imported, and which were not and why. A build
  that could not be imported is not tried again; import it by hand if you want
  it. Each import is in the audit log, by "system".

**What the check finds also stays on screen.** Until you put the newer build in
the library, the app shows an **update available** badge on the Apps page, and
the dashboard's **Updates available** card lists it. Each check refreshes that
list. A check that could not run keeps the last list. Only these alerts fill
it: browsing a catalog tab does not. After you update ATLAS, the list is empty
until each alert checks again; press **Check now** to fill it at once. See
[App sources](/guides/howto/app-sources) and [The
dashboard](/guides/howto/dashboard).

⚠️ **Each newer build is emailed once.** If it stays available for weeks, you
hear about it once; you hear again only when an even newer build appears.
Importing the update (or a later build) stops it being reported, and its badge
and card line go away at once. Only the newest build of each plugin is named.

"Newer" is the same test the TAKWERX and TAK.gov tabs use for their **update**
badge, and the Google Play tab uses for its **Play offers** column. So the
email and the tab always agree.

If the check can't run (no account linked, the link broken, the catalog or
Google Play down, the chosen device's profile gone), you get one email saying
why, and no more until a check works again. Each alert's row shows when it
last checked and what it found, and **Check now** runs it straight away.
Anything it finds goes out on the next sweep.

### When the check runs

Each of these alerts has its own schedule: **every X days at a time of day**.
X is a whole number from 1 to 365. Unless you change it, that is every day at
06:00.

- The count starts on the day you save the schedule. For example, every 3 days
  saved on 30 October runs on 30 October (if the time is still to come), then
  2 November, 5 November and so on.
- Set it when you add the alert, or change it later with **Change schedule**
  on the alert's row. Changing it starts the count again from that day. The
  row shows the schedule and when the next check is.
- Times are in the console's timezone (**Admin › General › Default
  timezone**; until it is set, every page shows a red **Local Timezone Not
  Set** banner). If you change the timezone, 06:00 stays 06:00 on your clock.
- If ATLAS was down when a check was due, the check runs once when ATLAS comes
  back. The following checks stay on their usual days.
- **Check now** doesn't change the schedule.
- A new alert, or one whose schedule you change, waits for its next scheduled
  time. Use **Check now** to see results straight away.

Alerts about devices aren't scheduled. ATLAS looks at the fleet every few
minutes and emails as soon as something is found.

## What you will receive

⚠️ **One message per sweep, listing everything raised** — not one email per
alert. A single bad policy push can put the whole fleet out of compliance at
once, and two hundred emails is the same outcome as none.

⚠️ **You are told once per condition.** A device quiet for three days is quiet
on every sweep; you hear about it when it crosses your threshold and again only
if it comes back and goes quiet a second time.

Alerts are checked every five minutes. Something raised while you were watching
the console — a device enrolling, a breach engaged — goes out on the next sweep
rather than instantly.

## If nothing arrives

In order:

1. **Is there a recipient?** An empty list sends nothing.
2. **Is mail configured?** **Admin → Email (SMTP)** — either your own server, or
   tick *use InfraTAK's email configuration* and press **Test the relay**.
3. **Is there a rule?** No rules means nothing to send.
4. **Check the server log.** Every discard and every failed send is logged with
   the reason. ⚠️ A send that fails is retried on the next sweep, so an alert is
   not lost by a relay being briefly down.
