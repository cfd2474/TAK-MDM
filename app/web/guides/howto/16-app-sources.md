# Get apps from Google Play, TAK.gov and the plugin catalogs

Besides uploading a file, the **Apps** page can fetch apps from four places, each
on its own tab:

- **TPC Plugins**: the TAK.gov plugin catalog. Needs a linked TAK.gov account.
- **TAKWERX Plugins**: the TAKWERX catalog of ATAK plugins. Needs no account.
- **Google Play**: needs a linked Google account.
- **3rd Party Repos**: F-Droid, the F-Droid archive, IzzyOnDroid and APKPure.
  Needs no account.

⚠️ **Importing is not deploying.** An imported build joins the library, on the
**Local apps** tab, and nothing installs it until a policy names it. Importing a
newer build does not move devices either: change the build in the policy, or set
the app to **Always the newest build**. See
[Upload and deploy an app](/guides/howto/uploading-an-app).

Every import is checked by reading the downloaded file, the same way an upload
is. What a catalog says about an app is never taken on trust.

## Link a TAK.gov account

Go to **Admin → TAK.gov** and press **Link a TAK.gov account**. ATLAS shows a
short code. Enter it at tak.gov while signed in, then press **I have entered the
code**. This is the same "Link EUD" flow ATAK itself uses.

- **linked**: the catalog shows what that account is entitled to see. The link
  is a person's account, so treat it like that person's password.
- **waiting for you at tak.gov**: a code was issued and not yet entered. The page
  shows when it expires.
- **link broken**: the link worked once and has stopped. Link it again.
- **not linked**: there is no TAK.gov catalog to show.

The dashboard's **TAK.gov** tile shows the same state: **Linked**, **Waiting for
code**, **Broken** or **Not linked**.

## Link a Google account

Go to **Admin → Google Play**, then get a one-time token from Google:

1. In a desktop browser (Chrome or Edge), open
   [accounts.google.com/EmbeddedSetup](https://accounts.google.com/EmbeddedSetup)
   and open the developer tools (**F12**).
2. Sign in with the account ATLAS should download as, and press **I agree**.
3. In the developer tools, open **Application → Storage → Cookies →
   https://accounts.google.com**, and select the cookie named **oauth_token**.
4. Copy its value from **Cookie Value** at the bottom. It starts with
   `oauth2_4/`.
5. Paste it with the account's email on **Admin → Google Play**, and press
   **Link account**.

![The oauth_token cookie in the browser's developer tools, under Application, Cookies, accounts.google.com](/static/guides/google-play-oauth-token.png)

The cookie also shows in the **Network** tab, on the last request to
accounts.google.com, under **Cookies**.

⚠️ **Using this violates Google Play's Terms of Service**, and Google may lock
the account. Use an account kept for this purpose only, never one with mail you
need.

⚠️ The one-time value works **once**. If linking fails, get a fresh one before
you try again.

The dashboard's **Google Play** tile says **Linked**, **Not linked**, or
**Broken**. Broken means the linked account stopped working: link it again on
**Admin → Google Play**, where the last error is shown.

**Unlink** destroys the token ATLAS holds. It does not revoke it at Google:
remove the server's access in the account's security settings as well.

If your network restricts outbound traffic, allow `android.clients.google.com`
for the ATLAS server.

## Google Play

Search by app name, or paste an exact package name to reach an app that search
does not show.

**Download for** chooses which devices the download is for. Play gives each
device model the build that suits it (CPU type, screen density, languages), so
this decides what you get.

- **All my models** (the choice once a device has checked in): ATLAS downloads
  the app once for each of your device models, and once as the **Flagship
  Smartphone**. The Flagship build is a placeholder: it holds the app so you can
  choose it in a policy before a device of a model exists. It is never installed
  on a device. When Play gives two models the
  same version, ATLAS keeps one build with each model's parts. When Play gives a
  model a different version, that model gets its own build. Each device then
  gets only the parts made for its own model.
- **One device model**: **Download as** chooses the one device Google Play
  serves the build for. Choose the device type, then the manufacturer, then the
  model. Every device that gets this build gets that device's parts.

The choice applies to the next import from this tab only. The library's
**Downloaded as** column and the policy editor's build lists say which models a
build is for.

When a policy pins a build from **All my models** (the Flagship placeholder or
any model's), each device gets the build Play gave its own model in that same
download, even when that is a different version.

**A device only ever gets a build made for its own model.** When its model has
none yet (a model that enrolled after the download), the device page says
*"Waiting for a Google Play build for …"* and nothing installs. ATLAS then
downloads the app as that model by itself, once the device has checked in, and
adds it to the same download, so the policy needs no change. The run shows in
the **Play updates** list as **New device model**; it usually takes a few
minutes. If Google Play offers that model no build, or the download fails, the
device keeps waiting with the reason, and ATLAS tries again the next day.

The library and the policy editor's build lists show each build's CPU type:
**32-bit**, **64-bit**, **32 + 64-bit**, or **any CPU** for a build with no
native code. A 32-bit build does not install on a device that runs only 64-bit
apps, such as many recent tablets. Android refuses it with
`INSTALL_FAILED_NO_MATCHING_ABIS`. Download the build again as one of those
devices, or set the policy's entry to **Always the newest build** so that each
device gets a build it can run.

⚠️ **Choose one of your own models.** Your enrolled devices' exact models appear
in the list once each has checked in. Until then the only choice is **Flagship
Smartphone**, a stand-in (a Samsung Galaxy S25 Ultra), not one of your devices.
While it is chosen, a yellow banner says so. A build fetched as the stand-in can
be the wrong one for a tablet or a rugged phone.

The **Play offers** column shows the version Play offers the chosen model. It
needs one of your own models: with the stand-in chosen, it says **pick a fleet
device**. If Play cannot be reached it says **version unknown**, and search and
import still work. Play can roll a release out gradually, so a download can still
bring a different build from the one shown. A badge compares it with your
library:

- **in library**: you already have this build.
- **update · you have** *version*: Play has a newer build than your library.
- **newer in library ·** *version*: your library already has a newer build.

### Update All Play Apps

**Update All Play Apps**, at the top of the Google Play tab, checks every app in
your library that came from Google Play. For each of your device models it asks
Play which version it serves that model, and downloads the app as that model
when your library has no build that new for it, or has the build without that
model's parts.

Google Play cannot be asked which version it offers the Flagship, so the
Flagship follows your models: it is downloaded for an app when one of your
models gets a newer build than the Flagship has, or once when the library has no
Flagship build of it.

A device model new to your fleet, for example after you enroll a new kind of
tablet, downloads each app once, even when the library already has that
version. That is how ATLAS learns which parts Google Play gives that model. The
row then says *Already held* or *Its parts added*, and later updates skip it.

The update runs in the background. The **Play updates** list under the button
shows each app for each model and its step: *Waiting*, *Asking Google Play*,
*Queued*, *Downloading* (with the megabytes so far: Google Play does not say how
big a download is), *Adding to the library*, then *Done*, *Up to date*, *Not
offered* or *Failed* with the reason. The list is sorted by status, with the
steps under way first, then what is queued or waiting, then the finished rows;
click **App**, **Model** or **Status** to sort by that column, and again to
reverse it. You can leave the page and come back; the list picks the update up
again. Only one update runs at a time. Downloading one
app for **All my models** shows in the same list.

**Stop updates**, beside the list while an update runs, ends it. The update shows
*Stopped* at once, and you can start a new one. Apps already added stay in the
library. A download that is under way cannot be cut off: it finishes, or times
out, in the background, and is then thrown away, not added. Nothing new starts.
The audit log records who stopped it. A scheduled update (below) that is stopped
runs again at its next turn.

**Automatic Play updates.** Under **Admin › Google Play › Automatic Play
updates**, tick **Update automatically** and choose every how many days and at
what time (the console's time zone). ATLAS then runs Update All Play Apps by
itself. A time already past when you switch it on waits for its next turn. If
another Play update is running at that time, the scheduled one runs right after
it. The Apps page shows when it runs next.

**Test group first.** In the same panel, choose a **Test group** and after how
many days everyone else gets a new build (default 3). When Update All adds a
newer build of an app, devices in the test group on **Always the newest build**
get it at once; the other devices stay on the build they had until the days are
up. In the library, such a build shows **Testing until** a date, with **Release
now** (everyone gets it now) and **Hold** (only the test group gets it, until you
press **Resume**). Pinned policies, uploads and a new device model's own build
are never held back. With no test group, every device gets a new build at once.

**App update window.** In a policy's **App Management** section, **App update
window starts** and **ends** set the hours (device time, may pass midnight) when
a device may update apps it already has. Outside them it waits, and updates at
its first sync inside the window. Installing an app the device does not have yet
always goes at once. The highest-ranked policy that sets a window wins. It needs
agent 0.132.0 or later.

**Play serves older.** Google Play sometimes offers a model an older version
than your library already has for it: during a staged rollout its answer can
change from one check to the next, and a stopped release goes back to the older
version. ATLAS keeps the newer build and never moves a device back by itself.
When Play gives the same older answer on two checks in a row, the row says
**Play serves older** with both versions. To follow Play, remove the newer
build from the library, or pin the older one in the policy.

When Google Play gives two models the same version with different files (it did
for Facebook, Google Maps and Tailscale on our test devices), ATLAS keeps each
model's own files in that one build, and each device gets only its own.

⚠️ A download does not move a pinned policy to a new version. A device whose
policy says **Always the newest build** gets the new build at its next check-in.

### Apps whose publisher changed signing keys

ATLAS refuses a build of an app signed by a different key, because Android
refuses it as an update and because a changed signer is how a substituted app
looks. A publisher can move to a new key, though, and the app's signature then
carries the history of its keys, each signed by the one before. ATLAS checks
that history and accepts a build signed by any key it proves. Google does this
for Google Play services: older devices can get a build signed by an older
Google key.

### Pins made before this release

A build downloaded as one device, or taken from a device, carries the parts of
that one model. A policy that pins it still works as before: every device gets
those parts. When some of the policy's devices are other models, the policy page
and the Google Play tab say so (*"Some devices get parts made for another device
model"*). To correct it, download the app for **All my models** or press
**Update All Play Apps**:

- If Play still serves the pinned version, ATLAS adds each model's parts to that
  same build. The notice goes away and the policy needs no change.
- If Play now serves a newer version, edit the policy and choose the new build.

## Keep Google Play services updated

Google Play services (`com.google.android.gms`) gives apps location, maps and
push messages. Google normally updates it through the Play Store. ATLAS can do
it for you instead, for every device in a policy, even when the device has no
Google account and the Play Store is disabled.

1. Link a Google account on **Admin › Google Play** (see above).
2. In a policy's **App Management** section, set **Keep Google Play services
   updated by ATLAS** to **Updated by ATLAS**, and save.
3. Assign the policy to the devices or groups you want.

What ATLAS then does:

- **You do not add Google Play services to the library yourself.** ATLAS
  downloads it and adds it to the library by itself.
- For each device model in those policies, it asks Google Play which Google Play
  services build Play gives **that model**. It uses how the model's own devices
  described themselves at check-in, so each model must have checked in once. A
  model new to the switch is checked within about 5 minutes, then once a day.
- When Play has a newer build than your library holds for that model, ATLAS
  downloads it as that model, with all its parts, and adds it to the library. It
  keeps the newest two builds per model and deletes older ones that no policy
  pins.
- Each device gets the newest build that Play gave **its own model**. A build
  for one model is never sent to another, and a device never gets an older
  build than it has.

**Admin › Google Play › Google Play services updates** shows, for each model,
the last check, what Play has, what the library has, and any problem. The device
page shows the device's version under **Google Play services**.

⚠️ This uses the linked Google account, under the same terms as every other
download from Google Play (see the warning on that page).

⚠️ If you also choose a build of Google Play services as a required app in the
same policy, your choice wins over the switch.

⚠️ **With the Play Store disabled, apps cannot get Google Play services'
optional modules.** Some apps ask for an extra part of Google Play services when
they first need it (Google Maps asks for its map module, for example). Only the
Play Store can deliver those parts. ATLAS installs the parts every device gets,
so most apps work, but a feature that needs an optional module may not.

## System apps

**Apps › System apps** shows which apps that came with your devices are older
than what Google Play offers each device's model.

1. Press **Refresh device lists**. Each device sends the list of its apps at its
   next check-in (the **Device lists** section shows how old each list is).
2. Press **Check Google Play**. ATLAS asks Google Play, as each device model, which
   build it offers for that model's system apps. The check shows in the **Play
   updates** list; the tab reloads when it is done.

Each app is **behind** (older than Google Play's build), **current**, or **ahead**.
Open an app to see which devices are behind, the version each has, and what
installed it. Apps Google Play does not offer that model (most of Samsung's own
apps and Android's own parts) are counted apart as **not on Google Play**: there
is nothing on Google Play to compare them with. **Download CSV** gives every
system app on every device.

The report changes nothing on a device. Google Play services can be kept updated
with **Keep Google Play services updated by ATLAS** (above).

### Keep system apps updated by ATLAS

In a policy's **App Management** section, **Keep these system apps updated by
ATLAS** lists system apps by package name. **Google core** adds WebView, Chrome,
Speech Services, Android System Intelligence, Gmail, Maps and YouTube in one
click. ATLAS then checks Google Play once a day for each device model in the
policy, downloads a newer build as that model (it shows in **Play updates** as
**System apps kept updated**), and installs it on the devices, with no prompt.

**You do not add these apps to the library yourself.** ATLAS downloads them and
adds them to the library by itself, with these limits:

- Only apps that at least one device of the model **has**. ATLAS knows this
  from each device's package list, so press **Refresh device lists** on **Apps ›
  System apps** first if the devices have not sent one yet (agent 0.133.0 or
  later).
- Only apps Google Play offers that model. Most of Samsung's own apps are not on
  Google Play, so they are never downloaded.
- The first time, ATLAS downloads Play's build for the model even when its
  devices already have that version or a newer one, because the library has
  nothing for the model yet. A device installs it only if it is newer than its
  own copy (see below).
- A Google account must be linked on **Admin › Google Play**, and each model
  must have checked in once.

A device gets an app only when **all** of these are true:

- it already has the app: ATLAS never adds a system app to a device;
- Google Play offers the app for its model, and the build is newer than the
  device's;
- the build is signed like the device's copy (the device reports its signers;
  agent 0.133.0 or later);
- a test group has had it for the days set (Admin › Google Play), if one is set.

The device page says, for each chosen app, whether it is current, updating, or
why not. The policy's app update window still applies. We tested it on a Galaxy
Tab S10 FE (Android 16) with WebView and Samsung's My Files.

## TPC Plugins and TAKWERX Plugins

Both catalogs list plugins per ATAK version. Choose the **ATAK version** (on TPC
Plugins, the **Product** too) and press **Show**. The catalog is not fetched until
you do.

⚠️ **A plugin must suit the ATAK it runs in.** ATAK loads a plugin built for its
own version or an older one, and refuses one built for a newer ATAK. Look at the
catalog for the ATAK version your devices run, which is the version your policy
chooses under **ATAK Core and Plugins**.

On TPC Plugins, a product other than ATAK-CIV needs the **ATAK Flavor plugin** on
the device. Without it, the plugins install and ATAK refuses to load them. GOV
and MIL plugins also carry access and export controls; clear that in writing
before you rely on it.

On TAKWERX Plugins, each row says whose plugin it is: **TAKWERX**, or **third
party** with its author. Every download is checked against the checksum the
catalog publishes, so a row without one shows **no checksum** and cannot be
imported.

Each row says what your library already holds of that plugin:

- **imported**: you have this exact build. It replaces the **Import** button.
- **update · you have** *version*: the catalog has a newer build than your
  library.
- **newer in library ·** *version*: your library already has a newer build.

If the build in your library was made for a different ATAK version, the row says
**built for ATAK** *version* beside the pill.

The list puts plugins with an **update** first. Next come plugins that are not in
your library. Plugins that you already have, with no update, come last.

### Update all (TAKWERX Plugins)

**Update all**, above the list, imports every row marked **update** for the ATAK
version shown: the newest build of each TAKWERX plugin that is already in your
library. It does not add a plugin that your library does not have. The button is
off when there is nothing to update.

Each build is checked like a single import. A build with no checksum, or signed
by a different signer than the build in your library, is not imported, and the
list under the button says why. If a test group is set (Admin › Google Play),
the test group gets the build first. One failure does not stop the other
plugins. When it is finished, press **Reload the list** to see the new pills.
Each import is in the audit log.

Update all looks at one ATAK version. If your devices run more than one, choose
each version and press **Update all** for each.

## Plugin updates on managed devices

Update ATAK plugins on managed devices through the library, not through a
marketplace inside ATAK such as TAKwerx Market.

⚠️ **A marketplace inside ATAK stops at "Installing…" on a managed device.**
It hands the plugin to Android's installer, with ATAK as the source. Android
then asks a person twice: to allow ATAK to install unknown apps, and to confirm
the update. ATLAS cannot answer for them: "Install unknown apps" is special app
access that a device owner cannot grant, and Android asks for every update that
the device owner does not install itself. In a kiosk, Android blocks its
installer screen, so nothing appears and the update never finishes.

The ATLAS agent installs from the library with no prompt, kiosk included:

1. On the **TAKWERX Plugins** tab, choose your ATAK version and import the
   plugins.
2. In your policy, under **App Management › ATAK Core and Plugins**, add them
   and choose **Always the newest build**.
3. Under **Admin → General**, in **Alerts**, add an update-check alert for the
   **TAKWERX marketplace** at the same ATAK version, and tick **Import new
   builds automatically**. See [Alerts](/guides/howto/alerts).

Devices then get each new build at their next check-in, or at once with
**Update apps now** (see [Device actions](/guides/howto/device-actions)).
Without automatic import, you import each update yourself when the alert
emails you.

## 3rd Party Repos

One search covers every repository on the tab, and each result says where it came
from. **What each source is** explains each one and whether it publishes a
checksum to check downloads against. **APKPure only answers to an exact package
name**, never an app name. It publishes no checksum, so its downloads are checked
only by reading the file.

## Hear about updates: update-check alerts

An update-check alert checks a catalog for newer builds of apps already in your
library, and emails you. A TAKWERX alert can also import them for you: see
[Plugin updates on managed devices](#plugin-updates-on-managed-devices). Add one under **Admin → General**, in **Alerts**, at
**When an app or plugin in the library has a newer release**. Each alert watches
one catalog:

- **TAKWERX marketplace**, for one ATAK version.
- **TAK.gov (TPC) plugins**, for one ATAK edition and version. Needs the TAK.gov
  link.
- **Google Play apps**, asked as one of your own devices. Needs the Google link,
  and checks only the apps you imported from Google Play. It can be added once an
  enrolled device has checked in.

Add one of each to watch several. Each runs every so many days at the time you
choose (every day at 06:00 unless you change it); **Change schedule** on its row
changes that. **Check now** runs it straight away. Each newer build is emailed
once. If a check cannot run, you get one email saying why.

ATLAS also keeps the updates on screen until you act on them:

- On **Apps › Local apps**, an app with an update waiting shows an **update
  available** badge under its version. Click it to open the catalog where you
  import the update.
- On the dashboard, the **Updates available** card counts the apps with an update
  waiting, and lists each one in the same words as the email. Below the list it
  shows each update-check alert, its schedule, whether it is on, and its last
  result. See [The dashboard](/guides/howto/dashboard).

Each check refreshes the list. An update leaves the badge and the card as soon as
the newer build (or a later one) is in the library. Only update-check alerts fill
the list: browsing a catalog tab does not. If no update-check alert is set up, or
all are off, the card says so and links to **Admin → General**.

⚠️ After ATLAS itself is updated, the list starts empty until each alert runs its
next check. To fill it now, press **Check now** on each alert.
