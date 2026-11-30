# The dashboard

The page ATLAS opens on. It shows how the server is doing and whether
anything in ATLAS needs you. Open it any time from **Dashboard** in the menu,
or by selecting the ATLAS logo.

It updates itself every minute while it is open. Under the tiles it says
when it last updated; if an update fails it says so and keeps showing the
figures it last had, with their time. It does not update while the tab is
in the background, and catches up as soon as you come back to it.

## A newer ATLAS

When a newer ATLAS release is out, a blue banner at the top of the dashboard
says so. It names the new version and the version this server runs. ATLAS
cannot update itself, so the banner asks you to contact your InfraTAK
administrator, who updates it from InfraTAK's ATLAS page.

- ATLAS compares itself with the main release only. A server on a newer
  development release shows no banner.
- ATLAS checks when it starts, then every 6 hours. The banner can therefore
  appear up to 6 hours after a release.
- A server that cannot reach GitHub shows no banner. It shows no error either.

## Updates available

The first card. It lists the apps in your library that have a newer build in a
catalog, as found by your update-check alerts. The count beside the title is
the number of apps. An app that two alerts found (for two ATAK versions, for
example) counts once, but each alert keeps its own line.

- Each line names the app and the newer version, with the same words as the
  alert email. Select it to open the catalog where you import the update.
- When you put the newer build (or a later one) in the library, its line goes
  away at once. Each check refreshes the list.
- Below the list, **Checked by** names each update-check alert, whether it is
  **on** or **off**, its schedule and its last result.

The card only fills when an update-check alert is set up and on. Otherwise it
says so, with a link to **Admin › General** to add or turn one on. Browsing a
catalog tab does not fill it. After you update ATLAS, the list is empty until
each alert checks again; press **Check now** on the alert to fill it at once.
See [Alerts](/guides/howto/alerts).

## Server resources

Three rings for the server ATLAS runs on. They describe the whole server,
not only ATLAS, because that is what runs out.

- **CPU:** how busy the processors have been since the last update, about
  the last minute. Below it, the load average over 1, 5 and 15 minutes and
  the number of processors.
- **Memory:** memory in use, out of the server's total.
- **Disk:** space used on the disk that holds the app and file library, out
  of its total. It is the same figure as the storage meter on the Apps and
  Content pages.

A ring turns amber at 75 % and red at 90 %. A figure ATLAS cannot read shows
a dash, never 0 %.

## Status

One tile each. Green is fine, amber needs attention soon, red needs it now,
gray is either not set up or not readable. The line under each value says
which.

- **Database**: That ATLAS's database is answering, and how big it is.
- **HTTPS certificate**: Days until the certificate on the console's address expires. Amber under 30 days, red once expired. ATLAS reads it by connecting to its own address about once an hour, so a renewal can take up to an hour to show. If the server cannot reach its own address (some firewalls and load balancers prevent it), the tile shows **Unknown**.
- **Device CA**: Days until the certificate authority that signs device certificates expires. Renew it from **Admin › Certificates** before it does.
- **Google Play**: Whether a Google account is linked for downloading apps. **Not linked** is gray: you only need it to import from Google Play. **Broken** means the account stopped working and must be linked again.
- **TAK.gov**: The same for the TAK.gov link.
- **Open alerts**: Alert conditions that still hold, such as a device out of compliance. Events that are over (a device was wiped) are not counted. See **Alerts**.
- **Expired device certificates**: Enrolled devices whose certificate has expired. They cannot check in until restored. See [Device certificates, recovery and troubleshooting](/guides/howto/certificates-and-troubleshooting).
- **Stalled enrollments**: Devices that enrolled and then never checked in. The device page says what to check.
- **Knox key**: Shows only while **Admin › Samsung Knox › Enable KNOX** is on. **Valid** (green) when devices are active on the key in use (the key that ships with ATLAS, or your own), with when it expires; amber when some devices are still on another key, when no device has confirmed the key yet, or when the ATLAS key expires within 90 days (**Expires soon**: update ATLAS); red when Samsung refused it, or when the ATLAS key has expired (**Expired**: update ATLAS). See [Build a policy](/guides/howto/building-a-policy), "The Knox license".

Below the tiles: how long the server has been up, and the total size of the
app and file library.

## The device list

The list of devices that used to be the first page is under **Manage**.

## The summary and the warning banner

The line under the title counts enrolled devices: how many checked in during
the last 24 hours, how many have not been seen in over a year, how many have
never checked in, and how many have a last known location. Devices that
were imported but never enrolled, and retired devices, are not counted
anywhere on this page.

When any status tile is red, a banner under the summary says which and why.
It disappears on the next update once nothing is red.

## Fleet by last check-in

Every enrolled device falls into one bucket, by when it last checked in:

- **Active <24h**: Within the last 24 hours
- **Stale 1–7d**: 1 to 7 days ago
- **Stale 7–30d**: 7 to 30 days ago
- **Stale 30d–1y**: 30 days to a year ago
- **Stale >1y**: Over a year ago
- **Never checked in**: Enrolled, and has not checked in yet

The bar shows the whole fleet; the table below it gives the counts. Next to
the bar: the total, how many are stale (the four Stale buckets) with their
share of the devices that have ever checked in, and how many are over a
year.

Above the bar: **new enrollments** in the last 24 hours and 7 days (by when
the device record was created, so a device re-enrolled under an existing
record keeps its first date), and **low battery**: devices under 20 % that
checked in within the last 24 hours.

## Groups: active vs stale

One bar per device group, in the same buckets. A device in several groups
counts in each, so the groups can add up to more than the fleet. Devices in
no group have a **No group** row. Bar length is the group's size, against
the largest group.

Sort with the tabs: **Most stale**, **Most >1 year**, **Stale share** or
**Largest**.

## Last known device locations

Each enrolled device at the last position it reported, on the map tiles set
under **Admin › Location**. Devices within about 1 km of each other share a
dot. A bigger dot is more devices; its color is the oldest bucket among
them. Select a dot for the devices in it, each a link to its page.

Switch buckets on and off with the checkboxes, and choose a group to see
only its devices. The map stays where you put it when it updates.

## Trends

ATLAS takes one reading a day, in the console's timezone, and keeps a year
of them. Four charts, over the last 30, 90 or 365 days:

- **Checked in:** devices that checked in within an hour, and within 24
  hours, of the reading.
- **Stale over 30 days:** devices that have checked in before, but not for
  30 days or more.
- **Disk and memory:** the server's disk and memory use, in percent.
- **Low battery devices:** as above.

The charts start on the day this version is installed. ATLAS does not
record the past, so there is nothing to fill in before then. A day with no
reading (the server was off all day) is a gap in the line. Point at a dot
for its date and value.
