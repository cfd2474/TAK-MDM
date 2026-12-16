# Device actions on many devices

Run the same action on many devices at once: from the fleet page
(**Manage → Fleet**) or from a group's page.

## Select the devices

- **On the fleet page**, tick the box in front of each device. The box in the
  table's header ticks every device the search and the filters show. To act
  on all devices that match a filter, set the filter, then tick the header box.
- **On a group's page**, **Device actions** lists the group's members, each with
  a box. The header box ticks all of them.
- The bar above the table shows how many devices are selected, and how many of
  them the filter hides. **Clear selection** unticks them all.

The selection stays when you refresh the page, change the filter or run an
action. So after you send a check-in to 40 devices, you can restart an app on
the same 40 without selecting them again. Each browser keeps its own
selection, one for the fleet page and one for each group.

## Run an action

Choose the action and click **Run on selected**:

- Check in now, Play sound, Lock screen, Locate, Restart.
- Restart app (choose the app), Re-enable after wrong passwords and Power off,
  when Samsung Knox is on.

**Restart**, **Lock screen** and **Power off** ask first, and say how many
devices (and which group). They do the same as the buttons on a device's page;
see that page's **What these do**.

Devices that are not enrolled yet, or are retired, are skipped. A standard
admin can run actions only on devices they manage: if one selected device is
outside them, nothing is sent.

## See the results

Each run opens its own page, with one row for each device:

- **Waiting for the device**: not taken yet. A device that is off or out of
  coverage takes it when it connects again, until the action expires.
- **Done**: the device did it.
- **Failed**: the device could not, and says why: for example, its model or
  agent does not support the action. **Interrupted** means the device started
  the action but stopped before it finished, for example because it restarted.
  A device never runs the same action twice, so it does not try again by
  itself: retry it if you still want it.
- **Expired**: the device did not connect before the action expired.
- **Skipped**: nothing was sent: not enrolled yet, or retired.
- **Checked in** (Check in now only), with the time: the device checked in
  after you asked. Check in now is not a command, so ATLAS compares the
  device's last check-in with the time of the request. A device that has not
  checked in within 1 hour reads **Expired**, and you can retry it.

**Retry the ones that failed or expired** sends the action again to those
devices only, never to the ones that did it. Click **Refresh** to see new
results. Each run, and each retry, is in the [audit log](/guides/howto/audit-log)
with the number of devices.

## Export

**Export selected** downloads one ZIP: **Device reports** has a folder for each
device, the same as its page's **Export device report**; **Policy config** has
one CSV for each device. Export up to 200 devices at a time.
