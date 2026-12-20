# Put a device in kiosk mode

Kiosk (lock-task) is **optional and never the default**. The agent stays out of
the way unless a policy asks for lockdown.

This guide has three parts:

- **Part 1: Lock a device to its kiosk.** Engaging and releasing a kiosk, what
  the user can still reach, the way out at the device, and the kiosk's own
  wallpaper. This applies to every kiosk.
- **Part 2: Design a multi-app home screen.** The ATLAS launcher, its apps, the
  layout, the dock and the settings a kiosk user can change.
- **Part 3: Lock a device to a website.** One https site, full screen, with no
  address bar.

# Part 1: Lock a device to its kiosk

## Engage

Set **Kiosk app** in a policy's **Kiosk** category, under **Single app**, to the
app the device should be locked to. Pick its **Kiosk app build** too, and assign
the policy. (Kiosk is its own category. It is not part of App Management.) On
the next check-in the agent:

- allows that app into lock task,
- makes the kiosk app the device's home screen, so HOME goes back to it,
- relaunches the app into lock task.

When the kiosk app is already on the device and is not being updated, the lock
comes before the device downloads any other apps. When the kiosk app itself is
being installed or updated, the lock comes right after that download.

**Activity class** opens one screen of the app instead of its normal start
screen. **Restrict to this activity only** stops other apps opening inside the
locked task.

⚠️ It cannot stop the kiosk app moving between its own screens. Android has no
lock for one screen of an app.

## What the user can still reach

**Permitted features** sets what a locked-in user keeps. Each one is
**Available** or **Blocked**:

- **Home button**: available by default. It goes back to the kiosk, not to the
  normal home screen.
- **Recents button**: blocked by default.
- **Notifications**: available by default. Android allows it only while the
  home button is available too.
- **Status bar information**: the clock, battery and signal. Available by
  default.
- **Lock screen**: available by default, so the device still locks. Block it
  for a wall-mounted kiosk with no keyguard.

  Blocking works only for a swipe lock screen. A PIN, pattern or password
  lock screen always stays on. Android tries to remove the swipe lock screen
  only once when the kiosk locks. If that try fails, for example right after a
  restart, the agent makes Android try again after the restart and at each
  check-in, also with no network. This needs agent 0.148.2.
- **Power menu**: available by default.

⚠️ **Blocking the power menu removes the only way to turn the device off or
restart it at the device.** A fielded device that then misbehaves is
recoverable by factory reset and little else.

**Peripheral Settings** has three more switches that apply only while the
device is locked in its kiosk: **Camera**, **Screen capture** and **Airplane
mode**. The standard Restrictions come back when the device leaves the kiosk.

**Background apps** lets other apps run beside the kiosk app, such as a
keyboard, a VPN app or an app the kiosk app hands off to. They are allowed into
lock task. They are not opened for you.

**Night mode** tints the whole screen red, amber or green to keep dark
adaptation, over every app. **Tint strength** never reaches fully dark.

## The way out at the device

**Kiosk exit settings** lets someone at the device leave the kiosk without a
policy change:

- **Allow manually exiting kiosk mode** turns it on. Off, the only way out is to
  change the policy.
- **Kiosk exit passcode** is 4 to 32 characters.
- **Taps to show the passcode prompt** is how many taps bring up the prompt (3
  to 20). Tap the **top-left corner, just below the status bar**: the area is
  about 2 cm square and shows nothing. Each tap must come within 3 seconds of the
  last. A tap on the very edge of the screen misses it.
- **Where the exit taps work** picks the screen that takes the taps:
  - **All apps** (the default): the corner works over every app.
  - **Home screen (ATLAS launcher)**: only on the kiosk's home screen. A user
    inside an app sees no exit at all.
  - **ATLAS console**: only while the ATLAS console is open.
  - **ATLAS Settings**: only while ATLAS Settings is open. The kiosk must offer
    the **Device Settings** tile.

  Any choice but **All apps** needs a multi-app kiosk, not a website kiosk.
- **Reboot and tap to exit** lets the corner work during the wait after a
  restart (below), when nothing is locked yet. Off, the corner does nothing in
  that wait.
- **Relaunch the kiosk app after a reboot** waits that many seconds after
  start-up before the device is locked again (0 to 300). The device locks when
  the wait ends, also with no network. Android can hold that lock up to about a
  minute late if the agent was stopped during the wait.

  With a wait of 0, a multi-app or website kiosk locks as soon as the ATLAS
  home screen shows after a restart, before ATLAS itself has started. This
  needs agent 0.146.0 and ATLAS launcher 0.22.0. A single-app kiosk locks when
  ATLAS starts, a little later.

  After a firmware (OS) update, the first restart is different: when ATLAS
  starts, it opens the kiosk again from the start, so the screen flashes once.
  On some Samsung devices the kiosk was locked but blank after an update until
  it was opened again. This needs agent 0.148.1 and works with no network.
- **Re-enter kiosk automatically** decides whether the device locks again at
  its next check-in after someone exits.

⚠️ **The exit passcode is a gate, not a secret.** It travels in the policy the
device holds, so anyone with USB debugging can read it. Do not reuse a passcode
that protects anything else.

To allow **no** way out at the device, turn **Allow manually exiting kiosk
mode** off. Then the only ways out are a policy change and kiosk maintenance
(below).

## Maintenance on one device

To work on one device without changing its policies or groups, open the device
page. Under **Actions**, **Kiosk maintenance** shows while its policy has a
kiosk:

1. Choose 5, 15, 30 or 60 minutes and click **Start maintenance**. At its next
   check-in the device leaves its kiosk.
2. Do the work. Check-ins do not lock the device again during this time.
3. Click **End maintenance**, or wait. When the time ends, the device locks
   into its kiosk again by itself, also with no connection to ATLAS and also
   after a restart.

The card shows what the device last reported: in or out of kiosk, the time
maintenance ends, and whether your last request is still waiting, done or
failed. Each start and end is in the audit log. A new start replaces the time
left with the new length. It needs agent 0.138.0 or later.

⚠️ Android can lock the device up to about a minute after the end if the agent
was stopped during maintenance. Moving the device's clock back ends maintenance
at once; it never makes it longer.

## While kiosk is paused

Kiosk is paused during maintenance, and after an exit with the passcode until
the device restarts (or until its next check-in, with **Re-enter kiosk
automatically** on). While it is paused:

- **The device's own home screen comes back.** The Home button opens the
  launcher the device had before kiosk, for example One UI Home on a Samsung
  device, not the ATLAS launcher. When kiosk locks again, the ATLAS launcher is
  the home screen again. This is always on; there is nothing to set.
- **A notification, "Kiosk mode is paused", offers Return to kiosk.** Tap it, or
  its **Return to kiosk** button, to lock the device into its kiosk at once. It
  needs no passcode, no restart and no connection to ATLAS. It ends maintenance
  early, and the device tells ATLAS at its next check-in. The notification goes
  away when kiosk locks again.

All the device's other policies stay in force while kiosk is paused.

The device page's **Kiosk maintenance** card shows when someone last returned
to kiosk on the device, and the device's events list it as **Returned to kiosk
on the device**. Both need agent 0.144.0 or later.

## Kiosk wallpaper

The **Kiosk wallpaper** section gives the kiosk its own background: a **Tablet
wallpaper**, a **Phone wallpaper** and **Also set the lock screen**. It works
with single-app and multi-app kiosks.

- While the device is in its kiosk, the kiosk image replaces the Wallpaper
  policy's image. When the kiosk is removed, the Wallpaper policy's image comes
  back.
- Set one image only and it is used on phones and tablets alike.
- Leave the section empty and the kiosk keeps the Wallpaper policy's image.
- **Stop the user changing it** and the device ID label still come from the
  Wallpaper policy. See [Identify a device on sight](/guides/howto/identification).
- In a single-app kiosk the app usually covers the background. It shows between
  apps, and on the lock screen if you set that.

A device enrolled straight into a kiosk gets its wallpaper at once. It does not
wait for the setup screen to close.

## Release

Clear **Kiosk app** in the policy's Kiosk category, switch off **Enable
multi-app kiosk**, or clear **Website**, and save. At the device's next check-in, lock task, the
allowlist and the home screen choice all clear. No cable is needed.

## If a device is stuck

- `adb shell am task lock stop`
- `adb shell dpm remove-active-admin com.taksolutions.atlasmdm/.admin.MdmDeviceAdminReceiver`
- factory reset (last resort)

## Pick the build, not just the app

Every kiosk app needs **which build** as well as which app: the single-app
kiosk and every tile of a multi-app kiosk. The exceptions are a tile that uses
the device's own copy (see *Built-in apps* in Part 2), and ATAK in a multi-app
kiosk, which uses the build chosen for ATAK.

⚠️ **A kiosk app with no build named cannot be installed**, so the device has
nothing to lock to. It reports that the app is not installed yet and that the
device was not locked to it. Nothing is chosen on your behalf: ATLAS stopped
guessing "the newest build" after an unpinned policy entry nearly installed the
wrong app across a fleet.

A kiosk policy written before this needs the build picking once. Its page says
so: the app reads *"no version chosen — edit the policy and pick the build to
install"*.

If a build needs a newer Android than some of the policy's devices run, the
policy's page says which devices and which build. Those devices report the
install as failed and stop retrying it, so pick a build for their Android version
(on Apps › Google Play, download it for **All my models**, so each device gets
the build made for its own model).

The **ATLAS launcher** needs nothing from you. It is shipped with ATLAS rather
than uploaded, so there is no wrong build to pick, and a multi-app kiosk
installs it automatically.

# Part 2: Design a multi-app home screen

## Many apps: the ATLAS launcher

A kiosk does not have to be one app. In the Kiosk category's **Multi app**
section, switch on **Enable multi-app kiosk**, add the apps to **Kiosk apps**,
and arrange them in the layout. The device gets the **ATLAS launcher** as its
home screen, locked to it. Only the apps you add can be opened.

Switch **Enable multi-app kiosk** off and save, and the policy no longer has a
multi-app kiosk. While it is off, the app list, the layout and the home screen
settings (search bar, clock, orientation) are hidden. The rows of settings a
user can change stay, because their **Blocked** choices apply to a single-app
kiosk too.

## The ATLAS console is already in the list

You will find **ATLAS Console** in Kiosk apps before you add anything. It cannot
be removed and it has no build to pick: it is the agent itself, already on the
device and updated through the agent channel. In a multi-app kiosk the launcher
is the only route to anything, and someone standing at a misbehaving tablet needs
a way to reach sync, permissions and the device's own state.

What you *can* do is decide where it goes: drag it to any cell of the layout, or
into the dock row to keep it along the bottom.

⚠️ **A list holding nothing but the console is not a multi-app kiosk.** Open
the Kiosk category, add nothing, and the section saves nothing. The console on
its own is not a home screen, and a device locked to a grid of one tile is not
what anybody meant.

## ATAK and its plugins

With **Enable multi-app kiosk** on, the ATAK and plugin pickers move from App
Management into **Multi app**, under **ATAK and plugins**, above your other
apps. App Management shows a link to them while they are there. They move back
when the multi-app kiosk is off.

- **ATAK gets a tile** as soon as you choose its build. The tile only sets
  where ATAK sits; its build is always the one chosen for ATAK.
- **Plugins never get a tile.** They run inside ATAK. A plugin cannot be added
  as a kiosk tile; saving one is refused.
- **A plugin's companion app** (TAK Beacon, for example) gets a tile of its own
  as soon as you choose the plugin. Place it or dock it like any app.
- **A companion app whose plugin is not in this policy** is in the **Other
  apps** list, like any app. Choose its build there. When another policy
  installs the plugin and you do not add the companion here, the device puts
  its tile in the first free spot.
- **The tools inside ATAK** (TAK GeoCam, Night Vision and the others) are not
  companions and get no tile. To put one in the kiosk, upload it and add it
  under **Other apps**.
- **Enable automatic error logging**, beside the ATAK build, is here too while
  ATAK is in the kiosk.
- ⚠️ **Update plugins through the library, not a marketplace inside ATAK.** In
  a kiosk, Android blocks the installer screen that a marketplace such as
  TAKwerx Market opens, so its update stays on "Installing…". Choose **Always
  the newest build** for the plugin, and let a TAKWERX update-check alert import
  new builds. See [Plugin updates on managed
  devices](/guides/howto/app-sources#plugin-updates-on-managed-devices).

## Built-in apps

A tile can use the app the device already has, such as Chrome, Gmail, Maps,
YouTube, Drive, Calendar, Photos, Contacts, Phone, Messages, Clock, Calculator,
Files, Keep, Meet or Google. Pick it from **Built-in: the device's own app** in
the tile's app list, or choose **Built-in: the device's own app** as the build
of an app you uploaded. **Other built-in app…** takes any package name, for a
maker's own app (a Galaxy's Phone or Messages, say).

- ATLAS never installs a built-in app. If the device has it switched off, the
  agent switches it back on.
- A device without the app leaves its tile out, and the policy's page lists those
  devices. Pick a library build for that tile to have it installed instead.

## The ATLAS store inside the kiosk

Switch on **Allow the ATLAS store** and the kiosk user can install apps from the
ATLAS store, from the ATLAS console tile.

- The policy must also choose an ATLAS store in **App Management**. ATLAS will
  not save the switch without one.
- The store's apps are the approved apps. Adding an app to the store offers it;
  taking one out uninstalls it from the devices that added it. ATAK plugins are
  never offered.
- An installed app gets a tile in the first empty space, on a new page when the
  screen is full. The user can remove apps they added, never ones the policy
  requires.

## The layout

- **Layout**: **Phone** (3 to 5 columns, 4 to 7 rows) or **Tablet** (4 to 8
  columns, 3 to 6 rows), in pages of up to 5. A new kiosk starts as a Phone, 4
  columns by 5 rows.
- Drag each app to the cell you want. Dropping it on another app swaps them, and
  dropping it on a page's tab moves it to that page.
- With the keyboard: select a tile, then the arrow keys move it, Page Up and
  Page Down move it between pages, and **D** docks or undocks it.

## The dock

Below the layout is the **Dock** row: four slots along the bottom of every page.
Drag an app into it to dock it, drag it along to reorder, and drag it back onto
the layout to undock it.

A docked app appears only in the dock, never on the pages as well. The dock holds
four; a fifth is refused. If two policies together dock more than four, a device
docks the first four and puts the rest on the pages.

Docked apps spread evenly across the bar. An app the device does not actually
have is left out, so the bar never shows an empty slot for it.

## The clock, the search bar and orientation

These settings are in **Multi app**, below the layout:

- **Show the clock**: a clock along the bottom of the home screen, just above
  the dock. The local row is always 24-hour; **Zulu row** adds UTC beneath it.
  Zulu is the second line, not an alternative, so it cannot be shown without the
  local one.
- **Show the search bar**: shown only when there are more than eight apps on the
  pages. With fewer, everything is already on screen.
- **Screen orientation**: pin the launcher to portrait or landscape.

⚠️ **The clock used to be at the top, and it collided with the device ID
label.** That label is drawn by the agent over whatever is on screen (the
launcher, ATAK, anything) at the top center. The label is anchored where it is
so it survives rotation, and it is not the launcher's to move, so the clock
moved instead.

## The top of the screen is kept clear

A band across the top of the home screen is held empty for the device name label,
whether or not a label is switched on. The first row of app icons starts below
it.

⚠️ **It is held unconditionally, and that is deliberate.** The label is drawn
by the agent over whatever is on screen; the launcher has no way to ask whether
one is showing. An empty band on a kiosk with no device name is a much cheaper
mistake than a plate of white text sitting on the first row of icons.

## The settings rows

Below the layout in **Multi app** are the controls the launcher offers a
locked-down user: night mode, brightness, screen timeout, volume, flashlight,
Bluetooth, Wi-Fi, **Radios off** and **Power off**.

- Switch any of them to **User can change** and a **Device Settings** tile appears
  in the layout, where the user finds those controls.
- **Power off** adds a **Power** tile as well.
- Drag either tile where you want it, or into the dock, like any app.
- Switch the controls off and the tiles go.

⚠️ Setting volume, brightness, Wi-Fi or Bluetooth to **Blocked** locks it on the
device. That works on a single-app kiosk too, so look for those switches here
even when the kiosk has one app.

⚠️ **Radios off** turns Wi-Fi and Bluetooth off together. It is *not* airplane
mode and does not touch the cellular radio. No app can set airplane mode,
because it needs a permission no Device Owner is granted.

⚠️ **Power off** raises Android's power menu, and needs the ATLAS power menu
enabled in the device's accessibility settings. That **cannot be done from a
locked device**, so grant it before the kiosk policy is assigned. Without it the
row appears and explains itself rather than working. It also needs **Power
menu** left available under Permitted features.

# Part 3: Lock a device to a website

## Engage

In the Kiosk category's **Website kiosk settings**, set **Website** to the page
the device shows, for example `https://records.example.gov/lobby`, and assign
the policy. The device gets the **ATLAS launcher**, locked to it, and the
launcher shows that page full screen instead of a grid of apps. There is no
address bar, and no other app can be opened.

- **https only.** An `http://` address is refused when you save.
- A policy has a website **or** kiosk apps, not both. When two stacked policies
  give a device both, the website wins.
- **Permitted features**, **Peripheral Settings**, **Kiosk exit settings**,
  **Night mode**, **Kiosk wallpaper** and **Screen orientation** work as for any
  kiosk. The exit gate is the way out at the device.
- There is no grid, so there is no ATLAS Console, Device Settings or Power tile.

⚠️ **The device needs agent 0.129.0 and launcher 0.19.0 or later.** An older
agent sees no app to lock to and applies no kiosk. Both ship with this release.

## Which sites open

The website's own site is always allowed. **Other allowed sites** adds more, one
per line:

- `auth.example.gov` allows that name only.
- `*.example.gov` allows every name under example.gov, but not example.gov
  itself. Add both lines if you need both.

A link, a redirect or a form that goes to any other site does nothing, and the
user sees *"That site is not allowed here"*. Links that open another app
(`tel:`, `mailto:`, `intent:`, a store link) never open.

Only the **pages** are checked. Images, scripts and frames inside a page load
from wherever the page asks, or most real sites would break. **Web Filtering**
still applies to every site the device looks up, the page's own and the ones
it loads things from.

## What a page cannot do

Downloads, file uploads, the camera, the microphone and location are all
refused. A new window opens in the same view. A page Google Safe Browsing marks
as unsafe goes back to the last safe page.

⚠️ **The site needs a certificate from a public certificate authority.** A page
whose certificate the device does not trust never loads. The device shows *"The
page's security certificate is not trusted"* and tries again. A certificate from
a private or agency CA is not supported.

## Buttons, idle and reboot

- **Back button**, **Home button** and **Reload button** each put that button
  under the page. All are off by default. The Android Back key always goes back
  one page and never leaves the website.
- **Return to the start page after** (30 to 86400 seconds) opens the start page
  again after that long with no touch.
- **Clear browsing data when it returns** removes cookies, stored data and
  history at the same time, so the next person does not get the last person's
  session. It is on when you set an idle time.
- After a reboot, the device opens the start page again.

If the page cannot load, because there is no network or the browser part of the
page stops, the screen says so in plain words and tries again: first after 2
seconds, then less often, up to once a minute. If the device has no **Android
System WebView**, or it is turned off, the screen says that instead.

## Web activity

With **Log web activity** on, the sites the page looks up appear in **Web
activity** under **ATLAS Launcher**. A link the kiosk refused is never looked
up, so it does not appear there. See [Web activity](/guides/howto/web-activity).
