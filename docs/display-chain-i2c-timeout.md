# #60's dark boot: the Type-C switch's I2C timeout and the display chain

> Written 2026-11-09 from read-only work. On the tablet only reads were made (the journal as JSON and verbose,
> `dmesg`, `/sys/kernel/debug/{devices_deferred,gpio,pinctrl}`); nothing was written, loaded or changed there, and the
> #61 build on the host was left alone. Source paths are in `/srv/ubuntu-iceland/build/pen-fix/` (branch `c1-rebase`
> at 15a7c4ae6100 = the pin b7d639cfb282 + the series through 0113 + #60's four patches); none of the cited driver
> files is touched by the series, so the line numbers also hold in the Perpetua checkout at the pin.

## 1. Summary

- **The 98 µs is the journal's clock, not the kernel's.** `journalctl -o short-monotonic` prints the time journald
  *received* the early kernel lines (it drained the ring buffer at ~2.6 s, ~100 µs per line). The kernel's own
  timestamps (`_SOURCE_MONOTONIC_TIMESTAMP`, the kmsg mirror's third field) put the bus coming up at 0.285092 s and the
  timeout at 1.377195 s: **1.092 s, a genuine `wait_for_completion_timeout(&gi2c->done, HZ)` expiry** with no
  completion and no error event from the GPI engine. Nothing else in the GPI path prints that message or returns -110.
- **It was not the first transfer.** The good boots run the switch's whole probe (two 20 ms sleeps and ~100 I2C
  messages) in 86–92 ms; the stalled transfer began ~92 ms after the bus came up, i.e. at the very end of the register
  sequence, after dozens of successful transfers on the same channel. That rules out a channel-not-ready / first-use
  race, and the GPI engine executed 12 channel commands within ~1 ms of the timeout, so it and its interrupt were alive.
- **Attribution: intermittent, not #60's patches.** The KTZ8869 code first ran at 1.383 s, a second after the stall
  began, on another QUP wrapper and another GPI controller; the dwc3 patch only changes dwc3's runtime-suspend path,
  only ever keeps votes, and at that point the interconnect framework still pins every node at its boot maximum.
  One failure in six kernel-logged boots of this pin; rate otherwise unknown.
- **Most likely class:** the switch or its bus stalled on one of the last accesses (by the Fedora port's reading of stock,
  GPIO 162 is not its reset line, so Linux never really resets it; and a transfer that never finishes is reported
  only by the 1-s timeout, because this GPI driver drops the engine's serial-engine notifications). Second: a lost completion in GPI descriptor matching after Perpetua's read-descriptor change
  (9bf579a3a9a6, in all six boots). Neither is proven; section 5 lists the instrumentation that would decide it.
- **Robustness:** two held patches in `build/display-work/held/`: `chain-1` lets the DisplayPort controller bind
  without its next bridge once the deferred probe timeout has passed (the panel survives *any* failure in the USB-C
  chain, ~22 s late; nothing changes when the chain is healthy); `chain-2` turns the switch's probe-time -ETIMEDOUT
  into a deferred probe until that timeout (a transient failure recovers fully, DisplayPort included). Recommended:
  `chain-1` alone as the next flight, testable on demand with `initcall_blacklist=wcd939x_usbss_driver_init`.

## 2. The event

**Timeline** (kernel time; #58 = boot -2, the last passing RAM boot; #60 = boot -1; same PC cable on both, `PD source
capabilities: none`):

| event | #58 (pass) | #60 (fail) |
|---|---|---|
| `geni_i2c a8c000.i2c: Bus frequency not specified` (bus 4 registered; the switch probes next) | 0.262778 | 0.285092 |
| `geni_i2c_gpi_xfer:I2C timeout` | — | 1.377195 |
| `GPI transfer failed: -110` (after `dmaengine_terminate_sync` × 2) | — | 1.377213 |
| `wcd939x-usbss 4-000e: probe ... failed with error -110` (unwound) | — | 1.378227 |
| `a9c000.serial` (next probe on the init thread) | 0.353195 | 1.379531 |
| buses 5 / 6 (backlight) registered | 0.354355 / 0.355683 | 1.381239 / 1.382645 |
| first `ktz8869 6-0011` line (the #60 backlight code starts here) | 0.356298 | 1.383300 |
| `msm_dpu ...: bound 9ad2000.displayport-controller` | 2.108090 | never |
| journald drains the kernel backlog (journal receive time of `Linux version`) | 1.589 | 2.598 |
| GDM started / "does not have a primary GPU! Proceeding with any GPU" (user-space time) | — | 5.009 / 15.010 |
| deferred-probe timeout summary (`deferred probe pending`) | — | 22.210 |

The whole boot slipped by the second the init thread spent waiting (journald, GDM, everything). Bus 4 came up 20.6 ms
after the UFS regulator line (13.0–24.6 ms in the five other boots) and the probe order was the same in all six.

**The dependency chain**, each link a deferred probe from the failure onwards:

1. `wcd939x-usbss 4-000e` (the WCD9395 USB-SS switch on `&i2c3`, DT `kaanapali-oneplus-iceland.dts:1062-1089`,
   `mode-switch; orientation-switch; #mux-state-cells`) failed and was not retried: -ETIMEDOUT is a final error.
2. `pmic_glink.altmode.0`: `fwnode_typec_mux_get()` on connector@0 finds two `mode-switch` providers on its graph (the
   combo PHY on `pmic_glink_ss_in`, the switch on `pmic_glink_sbu`, dts:167-184) and returns -EPROBE_DEFER while one is
   missing (`drivers/soc/qcom/pmic_glink_altmode.c:646-651`). Its DP HPD bridge is only added after the loop (697).
3. `aux_bridge.aux_bridge.0` (the combo PHY's DRM bridge): `devm_drm_of_get_bridge()` for its next bridge, the HPD
   bridge, fails (`drivers/gpu/drm/bridge/aux-bridge.c:125-128`).
4. `9ad2000.displayport-controller`: `msm_dp_display_probe_tail()` asks for the bridge on port 1 (the combo PHY,
   `kaanapali.dtsi:3968/4882`) and tolerates only -ENODEV (`drivers/gpu/drm/msm/dp/dp_display.c:1135-1141`); the
   -EPROBE_DEFER is returned without `dev_err_probe`, hence "(reason unknown)". `component_add()` (1143) never runs.
5. **No card0:** the msm master's component match lists every available interface on the DPU's ports — both DSI hosts
   and the DP controller (`drivers/gpu/drm/msm/msm_drv.c:938-975`); `component_master_add_with_match()` (1115) binds
   nothing until all have called `component_add()`. So the DSI panel, fully probed, is never driven.

Collateral in the same boot: `spi0.0` (touch) "panel is not on"; `sc8547_charger.vooc-phy.106` "Cannot get the D+/D-
mux" (SuperVOOC's D+/D- route lives in the same switch); dispcc and rpmhpd `sync_state()` held by the DP controller.

## 3. The timeout: code path

**What the message means.** `geni_i2c_xfer()` (`drivers/i2c/busses/i2c-qcom-geni.c:1065`) runs every transfer in GPI
mode on this bus: `geni_i2c_init()` reads `FIFO_IF_DISABLE` from `GENI_IF_DISABLE_RO` (1179) and, set by the SE
firmware, selects GPI and requests the `tx`/`rx` channels of `gpi_dma1` (1189-1192, 1116-1141; DT `kaanapali.dtsi:1400`,
gpii for SE 3). `geni_i2c_gpi_xfer()` (904) sends one message at a time: `geni_i2c_gpi()` (700) maps, configures,
preps and submits the descriptor(s), `dma_async_issue_pending()`, then `wait_for_completion_timeout(&gi2c->done,
XFER_TIMEOUT)` (1001; `XFER_TIMEOUT = HZ` at 82, HZ = 1000 on this config). Only a zero return prints
`"%s:I2C timeout"` (1003) and sets -ETIMEDOUT; the `err:` path prints `GPI transfer failed` (1025) and resets both
channels (1026-1027). `done` is completed only by the descriptor callback `i2c_gpi_cb_result()` (600-618).

**Nothing else matches the log.** Every other failure in this path is fast and says so: `dma config error` (766),
`prep_slave_sg failed` (-EIO, 788), `dmaengine_submit failed` (-EINVAL, 803), a mapping failure (-ENOMEM), an error
completion (`gpi.c:1056` "Error in Transaction" → `DMA txn failed` at 606 → -EIO). The multi-descriptor path has its
own messages (692, 819) and is not used for these 1- and 2-message transfers; the shared-SE lock (859-902) needs
`qcom,shared-se`, absent here. A missing DMA channel fails the adapter's probe (`Failed to get tx DMA ch`); a GPI
command timeout prints `cmd: ... completion timeout` (`drivers/dma/qcom/gpi.c:700`). None appears. And the clock says
1.092 s, not 98 µs (section 1). So: a real one-second wait in which no completion arrived.

**What was alive.** Right after the timeout, the two `dmaengine_terminate_sync()` calls ran `gpi_terminate_all()`
(`gpi.c:1460`): stop, reset and start (the re-alloc only rewrites the context) for both channels, twice — 12 commands, each answered by the GPII's
channel-control interrupt (`gpi_send_cmd()`, 673-716) — and the probe had unwound within 1.0 ms. The engine, its
doorbells and its interrupt worked at 1.377 s. The SE's clocks, pins and votes were held by runtime PM for the whole
probe (autosuspend 250 ms at 77/1302; the probe's longest gap is a 20 ms sleep), and every node of the kaanapali
interconnect providers is pinned at `INT_MAX` until their `sync_state` (`drivers/interconnect/core.c:1084-1085, 295`;
`qcom/kaanapali.c:1838`), which waits for consumers that were still probing seconds later.

**What would be silent.** Events reach the client only as a transfer-completion or immediate-data event matched to
the oldest issued descriptor of that channel (`gpi_process_xfer_compl_event()`, 998-1075; `vchan_next_desc()` at
1018). The GSI's QUP notification events — the channel through which the engine reports serial-engine conditions —
are dropped at `dev_dbg` (`gpi_process_events()`, 1115-1117). An address NACK is *not* silent: the Fedora port's issue
scanner records it as `Error in Transaction` + `DMA txn failed` (K-CAM-I2C, camera EEPROM on 884000.i2c), so a switch
that did not answer at all would have failed fast with -EIO. A 1-s silence needs either a bus/SE that never finished
the transaction or a completion consumed by the wrong descriptor.

**Where in the sequence.** `wcd939x_usbss_probe()` (`drivers/usb/typec/mux/wcd939x-usbss.c:713`): reset GPIO high,
regulator on, `msleep(20)`, GPIO low, `msleep(20)` (757-769, ≥ 42 ms at HZ 1000); then nine read-modify-writes and a
write (771-825), then `wcd939x_usbss_set()` in SAFE mode (827 → 250): six read-modify-writes, the forced
`AUDIO_FSM_START` trigger (334-337, its result unchecked), 35 µs–1 ms (340), then the USB part — `USB_SS_CNTL` mode,
`SWITCH_SELECT0`, and `SWITCH_SETTINGS_ENABLE` DNL/DPR, which closes the D+/D- switches (466-498). The regmap has no
cache and is paged (212-228; registers in pages 0 and 4, selector at 0x0): every access also reads the selector,
so the sequence is ~40 two-message reads and ~20 writes, ≥ 20 ms of wire time at 100 kHz plus per-message
DMA/IRQ/tasklet turnaround. In the five good boots the next probe starts 85.8–91.8 ms after bus-up, so the last access
ends ~84–90 ms after it. In #60 the stalled wait began 1092.1 − 1000 ≈ 92 ms after bus-up. A stall on the *first*
access would have started ≥ 20 ms earlier than that, against a boot-to-boot spread of 6 ms. The stalled transfer
was most probably one of the last three checked accesses (only one timeout was printed, and an `AUDIO_FSM_START` failure would not
have stopped the probe).

**Ranked causes:**

| | hypothesis | for | against |
|---|---|---|---|
| H1 | The switch or the bus stalled late in the sequence (SCL or SDA held, e.g. the switch's FSM or the D+/D- switches closing onto the live USB host upsetting it mid-transfer), surfacing as silence because a stalled transaction produces no completion and SE conditions arrive, if at all, as dropped QUP notifications. Linux never resets this chip: Fedora's 0107 found GPIO 162 is not its reset line (no stock node uses it; stock keeps it a pulled-down input; the live tablet shows it `out low` after our pulse), so state left by the previous kernel or the bootloader survives warm reboots. | position at the end of the sequence; engine alive; no NACK | not observed directly; #57/#58 passed with the same cable and warm-reboot path |
| H2 | A completion consumed by the wrong descriptor. Perpetua's 9bf579a3a9a6 (11-02, in the pin, so in all six boots) moved a read's callback to the rx descriptor and gave the read's tx GO TRE `LINK|IEOB` (`gpi.c:1691-1697`, `i2c-qcom-geni.c:793-797`). If the GSI ever skips that EOB event, the next write's completion is matched to the callback-less GO descriptor and that write times out silently. | silent 1-s timeout on a write after a read; non-upstream change one week old | needs the GSI to drop an event it raises deterministically; a hit at the very end is ~1-in-7 under H2 |
| H3 | GPI not ready / first-use race, GENI firmware, SE clocks, interconnect votes, TLMM pins, the QUP wrapper, a deferred-probe retry racing the first transfer | — | dozens of transfers had succeeded on the same channel; engine answered 12 commands after; bus 4 probed once, never deferred |
| H4 | #60's patches | — | section 4 |

## 4. Attribution: #60's patches or intermittent

- **KTZ8869 patches (held 0114-0116).** Driver-only (`drivers/video/backlight/ktz8869_iceland.c`), no DT change. Their
  code runs in `ktz8869_probe()` on buses 5/6, whose adapters register only after a8c000's probe has returned on the
  same init thread: first `ktz8869` line at 1.383300, 1.09 s after the stall began. Buses 5/6 sit on wrapper
  19c0000 with `gpi_dma3` (1900000); bus 4 on ac0000 with `gpi_dma1` (a00000): no shared GPI, SE, pins or bus.
  **Excluded by causality.**
- **dwc3 interconnect patch (now kernel/patches/0114).** It changes only `dwc3_qcom_runtime_suspend/resume()` (the
  system-suspend path keeps today's behaviour) and only by *keeping* the DDR/APPS votes; votes sum, so it can only add
  bandwidth. Before the providers' `sync_state` every node is at `INT_MAX` regardless (section 3). **Excluded.**
- **A different kernel image shifting timing.** Bus 4's start relative to the preceding probe (20.6 ms) is inside the
  good boots' range (13.0–24.6 ms); the order of probes was identical; the stall sat inside the switch's own sequence.
  Not attributable.
- **Exposure all along.** Six boots of this pin have kernel logs (#56 three times, #57, #58, #60; boot -6 has none);
  the saved host logs hold only today's boots (`build/pps-work/c-series/q32-soak/kmsg-mirror.log`, whose second #59
  block at 15:27 is a replay of the same boot: identical sequence numbers). One in six is compatible with a true rate
  anywhere from well under 1 % to tens of percent. The Fedora port runs the same switch, bus and upstream geni/gpi
  drivers (without Perpetua's read-descriptor change), has dropped the GPIO 162 pulse since 2 Oct (0107) and has no
  record of this failure in its docs or issue scanner — weak evidence that leans towards H1/H2 being specific to us.
- **Upstream fixes after the pin.** `git log b7d639cfb282..origin/perpetua/v7.3` over `i2c-qcom-geni.c`, `gpi.c` and
  `qcom-geni-se.c` is empty; every 2026 change to `i2c-qcom-geni.c` in the checkout (cancel-before-abort, dedicated
  completions, NACK phases, release on probe error, the GPI read-TRE fix 656147fb1d4c, Perpetua's 9bf579a3a9a6 and
  0abca8d104e8) is already in the pin. The Fedora clone here holds only `0001-infiniti` and `0002-iceland`, not their
  q90j–q90r "upstream geni fixes"; that queue is worth a look when it is fetched, but nothing here points to a missing
  fix. Neither their queue nor mainline changes how DP or altmode react to a missing switch: their kernel would go
  dark the same way.

## 5. Robustness options, ranked

**R1 — the DP controller binds without its next bridge after the deferred probe timeout (held: `chain-1-drm-msm-dp-
bind-without-the-next-bridge-after-the-de.patch`).** In `msm_dp_display_probe_tail()`:

```c
	if (IS_ERR(dp->next_bridge)) {
		ret = PTR_ERR(dp->next_bridge);
		dp->next_bridge = NULL;
		if (!dp->is_edp && ret == -EPROBE_DEFER)
			ret = driver_deferred_probe_check_state(dev);	/* -ETIMEDOUT after the timeout */
		if (dp->is_edp || (ret != -ENODEV && ret != -ETIMEDOUT))
			return ret;
		if (ret == -ETIMEDOUT)
			dev_warn(dev, "no next bridge, DisplayPort output disabled\n");
	}
```

`driver_deferred_probe_check_state()` (`drivers/base/dd.c:285-298`) is the established opt-in for "wait for a
dependency until the deferred probe timeout" (genpd, iommu, mdio use it). The timeout work (dd.c:301-310) re-triggers
every deferred device, so the DP controller re-probes, binds bridgeless (a NULL `next_bridge` is the documented -ENODEV
case, `dp/dp_drm.c:346`), and the master binds DSI with it. Healthy chain: found at ~2 s as today, no change. Broken
chain, whatever the cause (switch, altmode, PHY, pmic_glink firmware): panel and touch up at the timeout — 22.2 s in
#60 (CONFIG_DRIVER_DEFERRED_PROBE_TIMEOUT 10, extended by each module driver registration, dd.c:320-331) — and
DisplayPort off for the boot. Open point: GDM gave up waiting for a primary GPU at 15.0 s; whether it then starts the
greeter when seat0 turns graphical at ~22 s has to be seen in the flight (fallback: restart gdm). Small and
upstreamable on its merits. Compile-checked (clang `-fsyntax-only` with the kernel's flags); applies to the pin and
to `pen-fix`.

**R2 — the switch retries a probe whose register access timed out (held: `chain-2-usb-typec-mux-wcd939x-usbss-retry-
a-probe-whose-regi.patch`).** At the end of `wcd939x_usbss_probe()`'s unwinding:

```c
	if (ret == -ETIMEDOUT)
		ret = dev_err_probe(dev, driver_deferred_probe_check_state(dev),
				    "register access timed out\n");
```

The failed transfer has already reset both GPI channels; the next successful probe of any device (dozens follow at
boot) re-runs the whole switch probe within milliseconds, and altmode → HPD bridge → aux bridge → DP → master follow on
the deferred-probe triggers: a transient costs ~1 s and nothing else, and DisplayPort, USB-C audio and the SuperVOOC
D+/D- route survive. A bus that stays wedged costs ~1 s per deferred-probe pass until the timeout, then the error
stands (and R1 lights the panel). The reason shows in `devices_deferred`. Upstream would want a root cause first;
carry it locally. Compile-checked; applies to the pin and to `pen-fix`.

**R3 — pmic_glink_altmode acquires its switches lazily.** On -EPROBE_DEFER from `fwnode_typec_mux_get()` /
`fwnode_typec_switch_get()` keep NULL (both setters accept NULL), register the HPD bridges anyway, and retry the lookup
in `pmic_glink_altmode_worker()` before applying a state (keep the fwnode reference; re-apply the current state once
found). The panel then binds on time even with no switch. Larger, it changes the probe-ordering contract every
pmic_glink board relies on, and a late switch can miss the first altmode event. Behind R1 for us.

**R4 — geni retry or FIFO fallback: rejected.** This SE's firmware sets `FIFO_IF_DISABLE`: GPI is the only mode
(1179-1192); there is no FIFO to fall back to. A retry inside the adapter would repeat writes whose fate is unknown
(the transfer timed out, it did not fail cleanly), and the I2C core retries only -EAGAIN (arbitration). The retry
belongs to the client that knows its sequence is idempotent — R2.

**R5 — evidence for next time (diagnostic, no behaviour change).** (a) In the timeout branch at
`i2c-qcom-geni.c:1002-1005` log `i`, `msgs[i].addr/len/flags` and `SE_GENI_STATUS` (0x40, `M_GENI_CMD_ACTIVE`),
`SE_GENI_M_IRQ_STATUS` (0x610) and `SE_GENI_IOS` (0x908: the live SDA/SCL levels) — a held line or an active
command decides H1 against H2 on the spot. (b) Print QUP notification events at `dev_warn_ratelimited` with their
status/time/count (`gpi.c:1115-1117`). (c) Code-free: `trace_event=i2c:i2c_write,i2c:i2c_read,i2c:i2c_result` (with
a larger `trace_buf_size=`) on a test boot names the stalled message, if the trace is read before later bus traffic
overwrites it.

**R6 — DT hygiene, not a fix.** Fedora's 0107 drops `reset-gpios = <&tlmm 162 ...>` from the switch and gives the pad
stock's state (GPIO input, pull-down, 2 mA). Our probe drives that pad high for 20 ms each boot. Worth taking as its
own variable some day; nothing ties it to this failure. Making the switch's driver `PROBE_PREFER_ASYNCHRONOUS` would
also keep a future stall off the init thread (the whole #60 boot slipped by a second); cosmetic.

## 6. Recommendation for the next kernel build

1. **#61 flies as planned** (#57 + dwc3 only). It neither raises nor lowers the odds of this failure. If its boot goes
   dark, grep the kernel log (with kernel timestamps: `journalctl -k -o json` or `dmesg`, not `-o short-monotonic`) for
   the three lines of section 2 before blaming the dwc3 patch.
2. **#62 = #61 + `chain-1` alone** (one variable). Flight: (a) a normal RAM boot — `bound 9ad2000.displayport-controller`
   at ~2 s, `card0-DP-1` present, no "no next bridge" warning, DP over USB-C if a monitor is at hand; (b) the same
   bundle once with `initcall_blacklist=wcd939x_usbss_driver_init` on the command line (built-in initcall,
   CONFIG_KALLSYMS=y), which removes the switch on demand: expect `deferred probe timeout, ignoring dependency` and the
   warning at ~20 s, `card0` with DSI-1, panel and touch alive, and note what GDM does. Pass = both. Without `chain-1`,
   (b) reproduces #60's dark boot exactly, which also validates the dependency analysis.
3. **Then `chain-2`** as its own flight: only a no-regression check is possible (the timeout cannot be forced) —
   switch bound, `devices_deferred` clean, DP and USB-C audio unchanged. The KTZ8869 patches are exonerated and can
   return as their own flight whenever the glitch work wants them; their order relative to `chain-2` does not matter.
4. If the timeout recurs before R5 is in, keep the log with kernel timestamps and `/sys/kernel/debug/gpio`; if it
   recurs often, R5(a)+(b) as one diagnostic flight is the shortest path to choosing between H1 and H2.

## 7. References

- Failed boot: tablet `journalctl -b -1` (boot f1cf27a1…, kernel #59 = bundle #60), kernel times from
  `_SOURCE_MONOTONIC_TIMESTAMP`; passing boots -5/-4/0 (#56), -3 (#57), -2 (#58). Host witness:
  `build/pps-work/c-series/q32-soak/kmsg-mirror.log` lines 11971-11977 (seq 630-632, 1377195 µs).
- Drivers (pen-fix): `drivers/i2c/busses/i2c-qcom-geni.c` 82, 600-618, 700-843, 904-1038, 1065-1095, 1116-1222;
  `drivers/dma/qcom/gpi.c` 673-716, 825-913, 998-1075, 1077-1133, 1460-1521, 1625-1726;
  `drivers/usb/typec/mux/wcd939x-usbss.c` 212-228, 250-543, 713-888; `drivers/soc/qcom/pmic_glink_altmode.c` 581-700;
  `drivers/gpu/drm/bridge/aux-bridge.c` 114-128; `drivers/gpu/drm/msm/dp/dp_display.c` 1123-1148, 1248-1320;
  `drivers/gpu/drm/msm/msm_drv.c` 938-975, 1115; `drivers/base/dd.c` 260-331; `drivers/interconnect/core.c` 295,
  1084-1085.
- DT: `kaanapali-oneplus-iceland.dts` 167-184 (connector graph), 641-649 (L15B), 1062-1089 (switch);
  `kaanapali.dtsi` 1150-1171 (`gpi_dma1`), 1381-1412 (`i2c3` = a8c000), 3953-3969, 4882-4884 (DP ↔ combo PHY).
- Commits: Perpetua 9bf579a3a9a6 (GPI read on its own descriptor), 0abca8d104e8 (shared SE lock), pin b7d639cfb282;
  #60's patches `build/display-work/held/0114-0116-backlight-*`, `kernel/patches/0114-usb-dwc3-qcom-…`.
- Fedora iceland port: `ref/iceland-linux/patches/0002-iceland/0107-arm64-dts-qcom-kaanapali-oneplus-iceland-the-USB-C-s.patch`
  (GPIO 162), `ref/iceland-mainline/tools/diagnostics/issue-scan/known-issues.tsv` (K-CAM-I2C), `docs/MAINLINE-STATE.md`.
- Held patches (not in any build tree, not in kernel/patches): `build/display-work/held/chain-1-…`, `chain-2-…`.
