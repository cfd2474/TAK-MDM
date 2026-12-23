# Build a policy

What **New Policy** builds is a **profile**: a composite that bundles several
single-concern settings — password, restrictions, apps, files — as categories.
Each category you fill in becomes an independent stackable **section**
underneath, named `<profile> · <category>`.

⚠️ **A section is assigned through its profile, never on its own.** The
Policies list shows the profile, not its sections, and assigning a section
directly is refused. Assign the profile, and every section it owns applies
together, at one rank.

## Steps

1. On the **Policies** page, press **New Policy**, then **Create from scratch**.
2. Name the policy.
3. Choose its **Deployment** state (see below).
4. Work down the category rail on the left. For each category you want to set,
   fill in its controls. Leave a control at *Not managed* to skip it. Only the
   settings you set are stored, so a narrow policy stacks onto a broad one
   without blanking it. The categories are, in order: App Management, ATAK
   Config, File management, Kiosk, Wallpaper, Knox Configurations (only while
   Samsung Knox is on), Password, Networks, Network data use management,
   Restrictions, Web Filtering, Tracking and fencing, Customizations and
   Compliance.
5. Categories shown as *"Not available yet"* need support that has not shipped.
   They will light up in place when it does.
6. Press **Create policy**, or **Save as template** to keep it as a template
   instead. **Create policy** stays grayed out until the policy has a name.
7. You land on the policy's page. It is the same editor, with one **Save policy**
   button for every category. A category whose settings changed gets a new
   version. Set every control in a category to *Not managed* and save to remove
   that category.

**Duplicate policy**, at the bottom of a saved policy, opens a new policy filled
in with all its saved settings, named "Copy of …". The copy is not assigned to
anything, and uses the deployment choice on the new-policy page.

## Assigning it

On the policy's page, use **Assign to devices**. Set the **Rank**, tick devices
or groups, and press **Save and Apply**. It saves your edits to the policy first,
then applies it. The whole thing applies at one rank; unticking a box unassigns.

Each list has a search box: type part of a device's name, serial or model, or
part of a group's name. Devices the policy is already assigned to are listed
first.

You can also work from the other end: a group's page has an **Assign to this
group** control, one A–Z list of every policy.

To change a rank afterwards for one device or one group without touching the
others, edit it where the assignment lives: on the device's page for a policy
assigned to that device, or on the group's page for a policy assigned to the
group. See *How policy stacking works*.

## How a device applies its policies

All policies assigned to a device are combined into one set of settings (see
*How policy stacking works*). The device then applies that set in this order,
so that nothing protective waits behind a long download:

1. **Protect.** Restrictions, password, radios, then the App Management
   blocklist (apps that came with the device are hidden, others are removed),
   the allowlist, compliance suspensions, a breach purge and data blocks. A
   kiosk locks here too, and the web filter starts here, when the apps they
   need are already installed and none of them is being updated in this check-in.
2. **Download.** Apps to install or update.
3. **Finish.** The blocklist, allowlist, compliance and data blocks run again
   for any app just installed. A kiosk or web filter that needed an app from
   step 2 starts now. Then files, wallpaper, boot animation and the rest.

For example, a new device in a group with **Disable Play Store** hides the Play
Store before it starts downloading its apps.

⚠️ **Disable Play Store** also stops Google Play system updates: the device
cannot check for them while the Play Store is hidden. Google Play services and
ATLAS's own updates of Play apps keep working.

## Templates

Save a finished policy as a **template** from its page, or press **Save as
template** when you create it. A template is a blueprint: it is never assigned,
only cloned into a new policy. Find templates on the **Templates** tab of the
Policies page, and choose **Create a policy from this template**.

## Moving policies to another ATLAS

**Export.** On a policy's page, **Export policy config** (beside **Duplicate
policy**) downloads that policy's saved settings as one `.json` file. On the
Policies page, **Export policy configs** downloads every policy on the
**Device policies** tab as a `.zip` file, one `.json` file for each policy.
Templates and archived policies are not included.

⚠️ **The files include passwords**: Wi-Fi keys, TAK Server passwords, the kiosk
exit passcode and the device password. Anyone who gets a file can read them, so
keep the files as safe as you keep the server.

An export does not include the devices or groups a policy is assigned to, and it
does not include Content files (wallpapers, animations, data packages). It
records each file's name and fingerprint instead.

**Import.** On the **New policy** page, press **Import policy config** and choose
a `.json` or `.zip` export. ATLAS lists the policies in it. Select the ones you
want, or use **Select all** at the top, then press **Import**. For each policy,
the result shows:

- the new policy, with a link. If the name is already used on this server, the
  policy is imported as a copy, "*name* (imported)". Nothing that exists changes.
- each setting that was left out, because its Content file is not on this
  server. A file that is on both servers (the same file, such as the stock ATLAS
  animations) is used without a note. To keep a setting, upload the file to
  Content first, then import again.
- the reason, if the policy could not be imported. The others are still
  imported.

Imported policies are not assigned to anything. Check each one, then assign it.

## Holding it back, or scheduling it

A policy can be complete — content, devices, groups — and still not be in force.
Every policy is in one of three states, chosen under **Deployment** when you
create it and changeable afterwards from its page:

- **Live**: in force now, on everything it targets. This is the default and
  what every existing policy is.
- **Hold**: reaches no device until you come back and deploy it. Targets can be
  set up freely in the meantime.
- **Deploy at**: reaches devices at the date and time you give, on its own.

⚠️ **Decide it when you create the policy, not after.** A brand-new policy has no
targets, so creating it live is harmless in itself — but you then have to
remember to hold it *before* ticking the first device, and forgetting sends it
to the fleet on the spot.

A held or scheduled policy is marked in the Policies list. A live one is not:
almost everything is live, and a badge on every row is a badge nobody reads.

### The time you type is your time

Times are in the console timezone, set in **Admin → General**. When you save a
schedule the console confirms it back in **both** that zone and UTC — for
example *"deploys at Wed 16 Dec 2026, 08:00 PST (Wed 16 Dec 2026, 16:00 UTC)"*.

⚠️ **Read that line.** It is the only place a timezone set wrongly ever shows
itself: the form redisplays what you typed and the list shows the local form of
it, so both agree with each other and with a wrong zone. A deployment eight
hours out lands on field devices in the middle of the night.

A time that has already passed is accepted rather than refused — it is how
"deploy now" comes out of a form that only offers a date — and the confirmation
says so.

### If the server is off at the appointed hour

Nothing is lost. The schedule is not a job queued to run at a moment; it is a
fact the system reads every time it works out what a device should have. A
server that was down at 08:00 puts the policy in force on the way back up, and a
device that checks in before anything has swept still gets it.

## Taking an app back when the policy stops asking for it

Each required app has an **Uninstall if withdrawn** tick. So do ATAK Core and
each ATAK plugin, under **App Management › ATAK Core and Plugins**. With it on,
the device
removes that app once no policy requires it any more — when you unassign the
policy, delete it, or simply take the app out of its list.

⚠️ **Uninstalling destroys the app's data**, which is why this is off by default
and set per app rather than per policy. A network profile can be removed and
re-added for free; an app cannot. Uninstalling ATAK removes its data too, and
its plugins have their own tick: tick theirs as well if they should go with it.

⚠️ **Ticking it does not uninstall anything.** The app is still required, so it
stays. The tick only says what happens the day nothing requires it.

The device does the deciding, because only the device knows what it has. It
claims an app the first time it sees one that is required, ticked and installed
— including apps installed long before you turned this on, so the setting works
on tablets already in the field.

Two apps are never removed this way: the ATLAS agent, which Android refuses to
uninstall anyway, and the ATLAS launcher, which the kiosk policy removes when it
is no longer needed.

⚠️ An app that ships with the device cannot be uninstalled at all. The device
reports that it could not remove it, on every check-in, rather than going quiet
about an app that is still there.

## Airplane mode and device controls

Standard Android, so these work on every device:

- **Restrictions → Radios → Airplane mode** — Blocked stops the user turning
  airplane mode on or off.
- **Restrictions → Device controls:** **Status bar expansion**, **Add users**,
  **Backup** and **Force stop and clear data**. A managed device starts with
  backup off; Allowed turns it on.

These keep their last setting when you remove them, like **Camera**; set
**Allowed** to lift one. While the web filter runs, **Force stop and clear
data** stays blocked whatever this control says.

## Volume

**Restrictions → Volume** sets the level of each sound stream: Ringer,
Notifications, Alarms, System sounds, Media, Voice calls and Dial pad tones. An
empty level means the stream is not managed. For each level, choose how it is
kept:

- **Set**: the level is set when the policy arrives. The user may change it
  after. It is set again only when the policy changes the level.
- **At least**: the user may raise it. A lower level is put back within seconds.
- **Hold** (also when you choose nothing): any change is put back within
  seconds, including a switch to vibrate or silent.

This works after a restart and with no connection to ATLAS.

⚠️ **Ringer, Notifications and System sounds move together on many devices**
(Samsung: "Use Ring volume for notifications"). When you manage more than one
of them, give them the same level; ATLAS refuses different levels. If two
policies still give them different levels, the device uses the highest.

To let users change the volume during a call, leave **Voice calls** empty.
The accessibility volume cannot be managed: only an accessibility service may
set it.

The device's page shows each stream's level under **Volume**: the level now,
what the policy asks, and **applied** or **not yet**. It needs agent 0.139.0 or
later.

With agent 0.140.0 or later, the same place also shows:

- the **sound mode**: Normal, Vibrate or Silent;
- **Do Not Disturb**: Off, or On with its kind (priority only, alarms only,
  total silence);
- **muted** beside a stream that Android silences, and why: Do Not Disturb, or
  vibrate or silent mode;
- the **Accessibility** volume, read only. On most devices it follows Media,
  until an accessibility service gives it its own level.

⚠️ **ATLAS cannot turn off Do Not Disturb that the user turned on** (Android 15
and later). A held level does not help while it is on: the stream stays silent.
The device page shows it, so you can see why a device was quiet. On Samsung, the
Knox page **Sounds and vibration** can hide the Do Not Disturb tile from the
quick panel (agent 0.140.0). That removes the easiest way in, not every way:
Settings and schedules can still turn it on.

## OS update schedule

**Restrictions → OS updates → When to install OS updates** works on every device,
with Knox on or off:

- **Automatic** installs an update as soon as it is ready.
- **Daily Window** installs it only between the two times you set. The window
  can go past midnight.
- **Postpone 30 Days** holds an update for up to 30 days.

Samsung's **Block OS updates** (Knox Configurations) wins over any schedule.

### Samsung: the schedule installs, it does not download

On a Samsung device the schedule only *installs* an update that Samsung has
already downloaded. Samsung says so in its own documentation. A window alone
does not make the device update. To make Samsung download by itself:

1. Turn on **Download OS updates automatically** (Knox Configurations → OS
   updates). Samsung then downloads on Wi-Fi.
2. Keep **Block OS updates** off.
3. If an update was already waiting for the user, restart the device once.
   Samsung does not download a waiting update until it restarts.

Samsung installs only when the device is idle, the battery is above 20%, and
no call, audio or DeX is in use. A device that is always in use can miss its
window.

The device page shows the schedule the device has now, its firmware and
security patch, whether an update is waiting, and when Samsung last checked
(agent 0.148.0 or later). It warns when a Samsung device has a schedule but
automatic download is off.

### Install waiting OS update now

The device page's **Install waiting OS update now** button sets the device's
schedule to automatic. Android then installs an update that is already
downloaded at once, and the device restarts. The policy's own schedule comes
back when the update has installed, or after 24 hours. It cannot make Samsung
download an update. It needs ATLAS as Device Owner and agent 0.148.0 or later.

### Scheduled restart

In the same group, **Scheduled restart days**, **Scheduled restart from** and
**Restart window (minutes)** restart devices on the days you tick, once a day.
Each device picks its own moment inside the window (device time, default 60
minutes), so a fleet does not restart all at once. A device on a phone call
waits and tries again later in the window. The device does this by itself, so
it restarts on time even when it cannot reach ATLAS. A restart also installs a
Google Play system update that is waiting. Needs agent 0.134.0 or later. The
device page shows the schedule and when the device last restarted on it.

To restart one device now, use **Restart** on its page. It restarts within a
minute, or after a phone call ends.

## Device events

Under **Restrictions → Device events**, how the device event log (the
**Events** card on each device page) is kept for these devices:

- **Keep device events for**: days. Empty uses **Admin › Location › Keep device
  events for** (30 days unless changed). When policies stack, the longest wins.
- **Lowest severity kept**: **Information** keeps everything, **Warning** keeps
  warnings and errors, **Error** keeps only errors.
- **Events not kept**: kinds these devices do not keep, for example **Charger
  connected** and **Charger removed** on docked kiosks. A kind is dropped only when
  every policy on the device drops it.
- **Security logging**: **On** turns on Android's own security log. Each start
  and shutdown of Android is then recorded even when the ATLAS agent was not
  running, with the verified boot state (anything but *green* shows as a warning).
  ATLAS keeps only those entries, not the rest of the log (app starts, unlocks and
  so on). Fully managed devices only, and Android pauses it while a user or profile
  that ATLAS does not manage is on the device.

Needs agent 0.137.0 or later. The device sends every event; ATLAS keeps what the
policy says when it receives them.

## Date and time, SMS, default browser and Wi-Fi names

Standard Android, so these work on every device:

- **Restrictions → Date and time:** **Automatic date and time** (On or Off) and
  **Change date and time** (Blocked stops the user changing the date, time or
  time zone). ⚠️ A device with the wrong time can fail to reach ATLAS.
- **Restrictions → Network & communication → SMS and MMS:** Blocked stops text
  messages.
- **App Management → Default apps → Default browser:** the app that opens web
  links. The app must be installed. It is not applied to the app a kiosk is
  locked to.
- **Networks → Wi-Fi networks:** networks pushed to the device, each with its
  SSID, security, password and Hidden. Select **Show** beside a password to see
  what you typed, and **Hide** to cover it again. The policy's Versions list and
  the device page always show the password as ••••.
- **Networks → Allowed Wi-Fi networks (SSID):** the device joins only these
  networks. ⚠️ Include the network it uses to reach ATLAS. Needs Android 13 or
  later. ATLAS does not apply a list that leaves out the network the device is
  on; the device page says so (agent 0.147.0).
- **Networks → protect managed Wi-Fi** (agent 0.147.0). Three switches, each on
  its own, also outside a kiosk. A policy that turns one off wins over the
  others.
  - **Users may change or forget the networks above**, off: only ATLAS can
    change or remove the networks the policy sets (Android 11 or later).
    Android cannot stop a user from disconnecting by hand; the device joins
    again by itself.
  - **Users may join other Wi-Fi networks**, off: the device joins only the
    networks ATLAS policies set and the allowed networks, and the user cannot
    add one (Android 13 or later).
  - **Users may share the networks above**, off: the user cannot share the
    networks ATLAS sets (Android 13 or later).

  These stay on after a restart with no network. A device too old for one says
  so on its page.

  Android protects only networks that ATLAS itself saved. With agent 0.147.1
  or later, when one of these switches is off, ATLAS saves each policy
  network again as its own the first time, for example the network the device
  was enrolled on. The device drops off Wi-Fi for a few seconds, once. If a
  policy network is still removed from the device, ATLAS saves it again at
  once, also with no connection to ATLAS. **Users may join other Wi-Fi
  networks** is not applied while a policy network is missing, so a device
  can always get back on Wi-Fi.

The 24-hour clock is Samsung Knox only: **Knox Configurations → Date and
time → Time format**.

## App updates

Under **App Management**, three settings decide how apps are kept up to date
(details in [App sources](/guides/howto/app-sources)):

- **App update window starts / ends:** the hours (device time, may pass
  midnight) when a device may update apps it already has. Outside them it
  waits. A first install always goes at once. Needs agent 0.132.0 or later.
  To update one device at once, use **Update apps now** on its device page
  (see [Certificates and troubleshooting](/guides/howto/certificates-and-troubleshooting)).
  For many devices or a group, use it from the
  [selection](/guides/howto/device-actions).
- **Keep these system apps updated by ATLAS:** system apps, such as WebView or
  Chrome, that ATLAS updates with Google Play's build for each device's model.
  **Google core** adds a ready-made set. Needs agent 0.133.0 or later.
- **Keep Google Play services updated by ATLAS:** the same for Google Play
  services, which needs its own handling.
- With either one, you do not add the apps to the library yourself: ATLAS
  downloads them from Google Play, for each device model, and adds them.

## App protection

Under **App Management → App protection**, standard Android, every device:

- **Apps the user cannot uninstall.** ATLAS can still update them.
- **Apps the user cannot force stop or clear.** Android also keeps them out of
  App Standby, so ATAK keeps reporting.

An app cannot be both protected and on the blocklist.

## Start apps after a restart

Under **App Management → Start after restart**, standard Android, every device.
Use it for apps that must be running without anyone opening them, such as a
phone (SIP) or alarm app. The launcher or home screen stays in front.

- **Apps to start after a restart.** After the device restarts and someone
  unlocks it, ATLAS makes sure each app is running.
- **Wait before starting them.** Seconds after the unlock. Empty means 30.
- **Check again every.** Minutes between checks. Empty means only after a
  restart.
- **Timing for each app.** Optional. Add a row for an app that needs more time
  to get ready, for example a phone app that must sign in to its server. A row
  also adds the app to the list above.
  - **Wait**: seconds after the unlock before ATLAS opens this app. Empty means
    the wait above.
  - **In front**: seconds the app stays on the screen, from 1 to 300. Empty
    means about half a second.
  - **Return to the home screen**: **No** leaves the app on the screen. Apps
    that stay on the screen open after the others: such an app also waits
    until the longest wait of the other apps has ended. If more than one says
    No, the last one stays in front.
  - **Open**: **Only if needed** (the default) opens the app only when it
    cannot start by itself (see below). **Always after a restart** opens it
    after every restart, even if Android starts it by itself. Use **Always**
    for an app that does not work until it is opened, for example an alarm
    app that sounds no alarms after a restart until someone opens it. Needs
    agent 0.145.0 or later; an older agent opens the app only if needed.
  - The timing is used only when ATLAS opens the app (see below). An app that
    starts itself after a restart is left alone, and its row changes nothing,
    unless **Open** is **Always after a restart**.
  - Needs agent 0.135.0 or later; agent 0.135.2 or later keeps the wait to
    the second. An older agent starts the app with the default timing.

How it works, and what the user sees:

- Android does not start an app that was never opened, or that was force
  stopped. ATLAS opens such an app once. Its screen shows for about half a
  second (or for its **In front** time), then the home screen comes back.
- An app that starts itself after a restart (most phone and alarm apps do) then
  does so every time, with nothing on the screen. ATLAS opens it again only if it
  is force stopped.
- An app that cannot start itself is opened after every restart, with the same
  short screen. If such an app works only after it was on the screen for a
  while, give it an **In front** time. ATLAS opens the apps one after the
  other, so the times add up.
- While an app is in front, the user can use the device as normal. When the time
  ends, the home screen comes back even if the user opened something else.
- A device with a PIN or password starts nothing until someone unlocks it once
  after the restart. This is how Android works.
- A device with only a swipe lock screen starts the apps at once, sometimes
  behind the lock screen. The user sees the app that stays in front after the
  swipe.
- ⚠️ Android does not let ATLAS see whether an app crashed. A check starts the
  apps that were force stopped or never opened, not a crashed one.
- The device page shows, under **Start after restart**, what ATLAS did for
  each app at the last restart (opened, left alone, not installed, could not
  open) and why. If an app was left alone because Android starts it by
  itself, but it does not work after a restart, set its **Open** to
  **Always after a restart**. Needs agent 0.145.0 or later.
- Also put these apps on **Apps the user cannot force stop or clear**. Then a
  user cannot stop them in Settings. On Samsung devices with Knox, **Knox
  Configurations → Keep apps running** also takes them out of battery limits.
- In a kiosk, the apps are allowed to run without a tile.

An app cannot be both started after a restart and on the blocklist.

## Knox Configurations

Everything that needs Samsung Knox is in the **Knox Configurations** policy,
even where it is about radios, apps or data. Each control says **Samsung Knox
only**. A device without an active Knox license skips all of them, with one
warning on its device page, and applies them once its license is active.

### The Knox license (Admin → Samsung Knox)

- **Enable KNOX** (the slider): the Samsung-only controls and the Knox buttons
  on the device page show only while it is on. Off hides them, and devices stop
  applying Knox settings and release what ATLAS set. Knox Configurations stays
  in the policy maker's category list, grayed out, so you can see where it is;
  it opens when Knox is on.
- **License key:** ATLAS ships with a Knox license key, so you do not need one
  of your own. Switch **Enable KNOX** on, and every Samsung device on this ATLAS
  activates that key. The page shows the key masked, and says that it is the key
  that ships with ATLAS.
- **Expires**, under **Current key**: for the ATLAS key, the exact date and the
  days left. For a key of your own, **Expires about** with an estimate (2 years
  after its first activation on this ATLAS), because ATLAS cannot read the
  exact date from Samsung; Samsung's Knox portal has it. Before any device has
  activated your key, it says **not known yet**.
- **Use your own key** (optional): only if you have a KPE Premium key that
  Samsung has associated with the ATLAS agent in the Knox Developer Portal.
  Samsung refuses a key without that association (error 208). Enter the key and
  save: your key is then used in place of the ATLAS key, and ATLAS keeps it when
  Knox is switched off.
- **Use the ATLAS key:** shows when you use a key of your own. It drops your
  key. Each device activates the ATLAS key, then removes yours.
- **If Samsung refuses your own key** (not valid, or not associated with the
  ATLAS agent: codes 201, 204, 206 and 208), and no device is active on it,
  ATLAS moves to its own key by itself, one hour or more after you saved yours.
  The page then says that ATLAS moved, with the date and the code. A key that
  is active on a device is never replaced.
- **Update key** (renewal or a new license): enter the new key and save. Each
  device activates it, then removes the old key once the new one is in force
  there. A device that still reports the old key tries the new one again every
  hour.
- **Remove an older key from devices:** for a key used before ATLAS remembered
  keys, such as a development key. Devices remove it once the current key is in
  force.
- **Deactivate:** removes the license from every Samsung device and stops Knox
  settings, then switches Knox off — when no device reports the key, or after
  24 hours. The key stays saved, so switching **Enable KNOX** on again needs no
  re-entry.

**Key status**, on the same page and as the dashboard's **Knox key** tile.
Samsung offers no check an MDM can call, so this is what the devices report:

- **Valid:** at least one device is active on this key. With the ATLAS key, it
  says **expires** and the exact date. With a key of your own, it says **expires
  about** and an estimate (a KPE Premium key lasts 2 years from its first
  activation). Amber when some devices are still on another key.
  If you entered the same key that ships with ATLAS as your own, ATLAS treats it
  as the ATLAS key, with the exact date.
- **Refused:** Samsung refused the key, with its error codes.
- **Not confirmed:** no device has activated the key yet.
- **Expires soon** (amber): you use the key that ships with ATLAS, and it
  expires within 90 days. The status gives the date. Update ATLAS before then:
  a newer release has a renewed key.
- **Expired** (red): the key that ships with this ATLAS release has expired.
  Samsung devices cannot apply Knox settings until you update ATLAS.

ATLAS ships with a key, so Knox is never on without one. To move from a key of
your own to the ATLAS key, see the FAQ, "How do I move from my own Knox key to
the ATLAS key?".

Each device page shows the device's own license state — for example **Active**,
**Active on another key** or **Failed**, with Samsung's reason — and the ATLAS
agent's screen on the device shows the same. When the failure is about the key
itself (refused, terminated, expired or out of seats), the device page adds what
to do: update ATLAS when you use the ATLAS key, or check your key with Samsung
or select **Use the ATLAS key** when you use your own.

### Knox buttons on the device page

Samsung Knox only, and shown only while **Enable KNOX** is on:

- **Restart app** stops the chosen app (ATAK by default) and starts it again,
  for an app stuck in the field. The app must be in the library.
- **Re-enable after wrong passwords** lets a device that **Lock and storage**
  disabled accept passwords again. It reaches the device only while it is still
  running and online.
- **Power off** asks you to confirm. The device checks in again only when
  someone turns it on.

### The Knox Configurations pages

**Fonts.** Choose a **Font** that is already on the device, and a **Font
size** in percent. Knox cannot add a new font. The font box offers the fonts
that devices have reported, each with the devices that reported it, and you
can also type a name. A device that does not have the font keeps its own font
and says so. Each device uses the font size nearest to the one you set. A
factory reset removes both settings.

**Power and USB:**

- **Start up when USB power is connected:** the device starts fully when power
  reaches its USB port, instead of only showing the charging screen — for
  tablets in a vehicle mount or a case.
- **Shut down when USB power is removed:** the device turns off when its USB
  power is disconnected.
- **USB connection type:** what the device offers a computer it is plugged into:
  the device default, MTP (file transfer), PTP (photo transfer), MIDI, or
  charging only. To forbid file transfer altogether, use Restrictions.

Removing one of these from the policy puts it back to the device's default,
but only if ATLAS set it.

**Lock screen:** tick the items to hide — clock, date, battery information,
carrier name, owner information, app shortcuts, help text, notifications.
Samsung says not every item works on every device.

**Sounds and vibration:** call, notification and touch feedback vibration, 0
(off) to 5. **Do Not Disturb tile in the quick panel:** *Hidden* removes only
that tile (agent 0.140.0). Removing the setting puts back the tiles the device
had, but only if ATLAS changed them. ⚠️ Test it on one device of each model
first: Samsung does not say whether other tiles can disappear with it.

**Keyboard:** the Samsung Keyboard in its normal mode, with predictive text off,
or with its settings locked.

**Notifications:** apps whose notifications are blocked, and how — all of it,
the text only, or the text and the sound.

**Firmware recovery** (on the OS updates page): Blocked stops the device being
reflashed with recovery tools.

Removing any of these puts back what the device had, but only where ATLAS
changed it.

**Lock and storage:**

- **Disable after wrong passwords:** after this many wrong passwords the device
  is disabled, not wiped, so its data stays. Re-enable it from its device page
  (**Re-enable after wrong passwords**). Set it lower than any wipe limit in the
  Password policy, or the wipe comes first.
- **Keep the SD card on a wrong-password wipe:** the card's ATAK maps and imagery
  survive the wipe.
- **Encrypt the SD card:** the device asks the user to start encryption and enter
  the device password; a user who cancels is asked again the next day. It needs an
  alphanumeric device password. Removing the setting does not decrypt the card.

**App control:**

- **Apps that do not update from a store:** Google Play and the Galaxy Store
  cannot update them, so ATAK and its plugins stay on the version your policy
  installs. ATLAS can still install the version a policy names.
- **Stop blocklisted apps being installed again:** apps on App Management's
  blocklist cannot come back between check-ins. Apps that came with the device
  are left alone.
- **USB devices apps may use without asking:** each row is an app, and a USB
  device's vendor and product ID (4 hex digits each, from the device's label or
  documentation). The app then gets no "Allow access?" prompt.

**Keep apps running:** what stops ATAK reporting in the background.

- **Battery optimization exceptions:** apps that Android never puts to sleep to
  save battery, for example ATAK. Pick apps from the library or type a package
  name.
- **Power saving mode** and **Data Saver:** Blocked keeps them off.
- **Developer options Don't keep activities** and **Background process limit:**
  Blocked holds them at safe values. These matter only when Developer options
  are allowed.

**Radios:** **NFC (Samsung)** — Keep on, or Off and locked; on a Samsung device it
takes the place of Restrictions › Radios › NFC, and it also works before Android
15. **Cellular data**, **Bluetooth discoverable**, **Hotspot and tethering** and
**USB tethering**. ⚠️ Blocking cellular data on a tablet with
no Wi-Fi leaves it no way to reach ATLAS to lift the block.

**Bluetooth** (on the Radios page): **Bluetooth pairing** — Blocked stops new
pairings, and paired devices keep working, but one the user unpairs cannot pair
again. **Bluetooth devices allowed** — only the listed addresses can connect; list
every issued radio, headset and sensor.

**Radio silence:** **Bluetooth Low Energy** and **Wi-Fi scanning** — Blocked
stops them; Samsung keeps both scanning while Bluetooth or Wi-Fi is merely
blocked. **Built-in speaker** — Blocked sends sound to a headset only.

**Roaming:** **Data**, **WAP push**, **Data sync** and **Voice calls** while
roaming.

**Device controls:** **Power off**, **Microphone**, **Settings changes**,
**Clipboard**, **Share menu** and **Smart select**. ⚠️ Blocking the microphone
also stops push-to-talk in ATAK.

For the radio, roaming and device controls, a block wins when stacked policies
disagree. Removing a control allows it again, but only if ATLAS blocked it.
The device page lists what Knox blocks on that device.

**USB and storage:**

- **USB host (OTG)** — Blocked stops everything plugged into the USB port:
  drives, card readers, keyboards and adapters. Charging still works.
- **SD card write** — Blocked makes the SD card read-only.
- **Allowed USB devices** — tick the kinds of USB device that may work; every
  other kind is blocked. USB hubs always work. A device that is several kinds
  at once, such as a headset with buttons, needs each kind ticked. Leave all
  boxes empty to not manage it. It has no effect while **USB host** is
  Blocked. When stacked policies set it, the highest-ranked policy wins; the
  lists are not combined.

**Hardware keys:** what the XCover key and the top key do on Samsung rugged
devices, by short or long press. Each row is one key and press:

- **Open app** opens the app you choose.
- **Send to app** sends the app's own action name, for push-to-talk apps that
  support Samsung's key mapping. Choosing it shows two more boxes: the action
  name, and a release action name if the app needs one. The app's maker gives
  you both.

When stacked policies set mappings, the highest-ranked policy wins. Removing a
mapping gives the key back.

**Data blocking** and **App data blocking.** Android itself gives an MDM no
way to block data, so this is Knox only.

- **Block Wi-Fi data** and **Block mobile data** block every app on that network.
- **Data usage restrictions** block the device when its use passes a limit.
  The block lifts when the day, week or month resets.
- **Always allowed apps** keep their data when the device is blocked, for
  example ATAK on mobile data. Pick an app with **Add from library**, or type
  any package name.
- **Per-app data usage restrictions** block one app when its own use passes a
  limit.
- **Always blocked apps** block one app on Wi-Fi, mobile data or both, all the
  time.

⚠️ The usage limits count use the way the **Network data use management**
policy tracks it: its reset time and day, and only while **Enable data usage
tracking** is on. With tracking off, a usage limit never blocks.

The ATLAS agent is never blocked, so a block cannot cut a device off from
ATLAS. An app cannot be both always allowed and blocked. When stacked policies
disagree, a block wins. A limit is checked at each check-in, not at the exact
moment it is passed. A device without Knox shows **Data blocking: Not
enforced** on its device page, with the reason.

**Domain filter:** **Block listed domains**, or **Allow only listed domains**,
and the list. A `*` may stand at the start and/or the end of a name only:
`*example.com` is example.com and every name ending in it. Every device on the
policy gets one rule for all apps; the ATLAS agent is never filtered, so a filter
cannot cut a device off from ATLAS. When stacked policies set it, the
highest-ranked one wins, mode and list together.

- **Report blocked domains** (off unless set): the device page lists the latest
  domains the filter blocked, with the app that asked.
- ⚠️ Samsung filters by blocking name lookups. An app that does its own lookups,
  such as a browser with secure DNS on, is not filtered, and a site visited
  recently can stay reachable for a while.
- ⚠️ Only one management app can own a device's domain rules. A device another
  MDM filtered first refuses ATLAS's rules, and its device page says so.
- Avoid using it together with the ATLAS web filter: Samsung warns that VPN apps
  can conflict with its firewall.

**IP rules:** each row is **Block** or **Allow**, an address (`*` for any, one
IPv4 or IPv6 address, or a range such as `10.0.0.1-10.0.0.50`), a port (`*`, one
port, or a range such as `8000-8100`), a protocol and a network. The rules apply
to every app; the ATLAS agent is never blocked. Rows from stacked policies are
combined. The device page lists them under **Data blocking**.

- ⚠️ Samsung lets an allow win over a block. An app on Data blocking's **Always
  allowed apps** also passes an IP block.
- **Testing a rule in a browser:** use an Incognito tab, or an address that shows
  its page without redirecting. A browser remembers redirects: 1.1.1.1 sends you
  to one.one.one.one, which also answers from other addresses, so a stored redirect
  can make a correct block look like it failed.
- The same rule is useful: **Block mobile data**, plus an **Allow** rule for the
  TAK Server's address, leaves the TAK Server as the only thing reachable on
  mobile data.

**OS updates** (Samsung's own switches): **Block OS updates** stops every OS
upgrade, and **Download OS updates automatically** sets Samsung's own Settings
option. **Firmware recovery** is on the same page. The install schedule is
standard Android, so it is in **Restrictions → OS updates**.

The device page shows whether an OS update is waiting to install. Samsung
downloads updates by itself only with **Download OS updates automatically** on:
see **OS update schedule** above.

**Boot and shutdown animation** (Samsung Knox only). **ATLAS comes with
its own animations**, ready to choose in the policy: **atlas_portrait_boot**,
**atlas_portrait_bootloop** and **atlas_portrait_shutdown** for a device held
upright, and the same three named **atlas_landscape_…** for a tablet held in
landscape (its shutdown is already turned for that). They are in Content at
every start; if you delete one, it comes back at the next update. To use your
own, first make the
animation in **Content → Boot/shutdown animations**: give it a name, choose
**Bootup sequence** or **Shutdown sequence**, and choose the screen size.
Then add the frames one way:

- **PNG frames, one by one:** add PNG files to each part (for a bootup
  sequence, the boot animation and the boot loop). Several files chosen at
  once are added in name order. Move a frame up or down with the arrows, or
  remove it. ATLAS names the frames for you. For a bootup sequence, **one
  lane is enough**: with frames only in the boot animation, the loop holds its
  last frame until the device is ready; with frames only in the boot loop,
  they also play once first.
- **A zip of PNG frames**, named as in Samsung's guide (`bootup01.png`… and
  `bootloop01.png`… for a bootup sequence, `shutdown01.png`… for a shutdown
  sequence).
- **Ready-made `.qmg` files.**

For a **shutdown sequence**, two more choices:

- **Landscape tablet: turn the shutdown animation.** On a tablet held in
  landscape, Samsung shows the shutdown animation turned on its side (measured
  on the SM-X520). With this on, ATLAS turns your frames so landscape art shows
  the right way up. It is on by default when you choose a tablet's screen size.
- **Shutdown length**, 1 to 5 seconds (3 by default). The frames are spread
  over this time; Samsung allows up to 30 shutdown frames.

When you click **Make animation**, a window shows each step: **Check** (the
name and the frames, before anything is sent), **Upload** (with progress),
**Make** (ATLAS makes the `.qmg` files), and the **Outcome**: the files made, or
the reason nothing was made. After a refusal, **Back to the form** keeps what
you entered, so you can fix it and try again. ATLAS adds `_boot`, `_bootloop` or
`_shutdown` to your name. Animations play at 12 frames per second; Samsung
allows up to 99 frames for boot and boot loop, and 30 for shutdown.

Then, in the policy, choose **Boot animation** and **Boot loop** (choosing
the *name*\_boot animation also picks *name*\_bootloop), and **Shutdown
animation**, by name. The
device saves them as `bootup.qmg`, `bootloop.qmg` and `shutdown.qmg`. Each
can have an OGG sound, and the boot sound can start after a delay. Without a
sound, the device uses a silent one, because Samsung requires a sound. Remove
the animations from the policy to bring back the device's own. The device
page shows the result for each animation.

⚠️ Samsung warns that a device with encryption on may show its default
animation, and that US carrier models do not support custom animations.
