# Q32: the silent PS_HOLD resets — evidence, hypotheses, and the plan

> Written 2026-11-09 from read-only work. On the tablet only reads were made (journal, dmesg, sysfs and debugfs as root,
> the PMIC's SDAM ring through the regmap debugfs file, the `xbl_sc_logs` partition with `dd`); nothing was written,
> loaded or changed there. The CPU retention state (cpuidle `state1`) stays disabled on all eight CPUs as the owner
> re-armed it on 11-09 at about 12:00 (`build/pps-work/c-series/q32-soak/soak.log`, last line). Paths without a
> prefix are under `/srv/ubuntu-iceland/build/pps-work/c-series/`; `F7a/` means its `flight-F7a-20261105-0952/`.

## 1. Summary

Since the pin moved to b7d639cfb282 (kernel #45, 2026-11-03) the tablet has reset itself sixteen times without a word
in the kernel log: six during the SuperVOOC and discharge work on #46/#47 (11-03/04), eight counted as Q32 on
#49/#50 and a test kernel (11-05..07), and two on #56 (11-08 and 11-09). The PMIC's own event ring and the
bootloader's log agree on every event they cover: the SoC let go of PS_HOLD while the PMIC's PS_HOLD reset type was
WARM; XBL's warm pass then dies at the AOP image load and XBL hard-resets; DDR is cold-initialised in both passes, so
nothing in DRAM (ramoops) or IMEM survives. A kernel reboot, a kernel panic (it hangs here) and a PMIC fault, UVLO or
key reset all leave different marks and are excluded. What remains are SoC-side agents below Linux: a firmware
watchdog (TrustZone's or the hypervisor's), a secure-world fatal error, or the always-on processors.

Two observations made today change the picture. First, the tablet goes dark 29–42 s before the next kernel starts in
every event the host heartbeat brackets (a clean reboot takes 6 s), and in the latest one (11-09 08:31) the kernel was
still printing and accepting TCP connections for at least 17 s after user space stopped answering; its only line was
the keyboard driver reporting 0.5 s of silence from a dock that stayed attached, a UART whose interrupt only CPU0
services. Second, the Lenovo TB323FU port (same SM8850) caught the same silent resets in a full DDR dump: "CPUs 0-4 of
cluster0 having entered retention (cpu-sleep-0) within 20 ms and never leaving it again", the other CPUs running on
"for about ten seconds until the SoC was reset" (tb323fu-linux patch 0106). They fixed it by keeping the system-domain
state for system suspend only (0106) and refusing the cluster states in runtime idle (0118, 3 h clean against 1.5
resets an hour).

**Top hypothesis (H1):** a CPU that enters a PSCI OS-initiated low-power state (CPU retention, with the cluster CL5
and APSS SS3 domain states it unlocks) does not come back; the rest of the SoC runs on, degrading, until a firmware
watchdog drops PS_HOLD. For it: the 21 h quiet stretch with retention disabled (p ≈ 0.02 against the 11-05..07 rate),
the SuperVOOC resets cured by a CPU latency QoS hold (0077), the peer port's dump and fix, the partial-life timing, and
the onset with the first kernel whose topology let the firmware grant cluster and system power-down. Against it, or
not yet decided: the rate on #56 is lower (2 events in 32 h), so the quiet stretch is weak evidence against that
rate (p ≈ 0.27), and a hang of another shape (11-08 00:04) happened with retention disabled.

**What the owner should know today.** (1) Both #56 resets came after the runtime setting was lost at the reboots of
11-08 00:05 and 01:49, i.e. with the default idle states; make it survive reboots until the ladder below ends (§7,
F1). (2) The record for 11-08 is wrong: the reset was at ≈14:03:55, not 13:51:28 — the host heartbeat logged in
successfully until 14:03:52; 13:51:28 is the moment the last surviving user-journal file was rotated. (3) The journal
tails are not complete despite the 10 s sync: in both #56 events the journal file active at the reset is gone, and
boot 11-08's whole system journal has already been vacuumed by the 256 MB cap. The host's kernel-log mirror is the
only complete witness; export each event boot's journal to the host right after the event (§5, I-4).

## 2. The events

Before Q32 was named (porting-log.md, the C6 "silent reset" item; default idle states; the PMIC ring decoder did not
exist yet, so the PS_HOLD signature is not confirmed for these):

| # | When (2026) | Kernel | Doing | Power | Source |
|---|---|---|---|---|---|
| P1 | 11-03 15:40:2x, up 1043 s | #46 | discharge load (stress, panel 4095, Chrome 155 %), a Wi-Fi rescan 11 s before | battery | porting-log.md:3243 |
| P2 | 11-03 ≈20:30:45 | #46 | SuperVOOC 46 W, +5:10 = the brick's own output step | brick | porting-log.md:3682 |
| P3 | 11-03 21:31:17 | #46 | same session repeated, +4:45 | brick | porting-log.md:3742 |
| P4 | 11-04 10:36:20 | #46 | 72 s into a discharge load right after D1's end | battery | porting-log.md:4116 |
| P5 | 11-04 12:20:42 | #46 + D2 modules | 10 s after a session end, at or near the unplug | brick | porting-log.md:4207 |
| P6 | 11-04 ≈17:59:00 | #47 (RAM boot) | the unplug 4 min after a session end, no load | brick | porting-log.md:4451 |

P2/P3 stopped happening when every cpuidle state above WFI was disabled (runs A, A2) and then when the driver held
`cpu_latency_qos` 0 for the session (0077, flight D1): three passes across the same adapter step that had killed
two runs (porting-log.md:3838–3905). That is the first piece of evidence that deep idle is involved.

Q32 (columns: "dark" = between the last heartbeat that completed and the first that failed, from `F7a/heartbeat.log`,
a 10 s ssh loop with a 5 s connect timeout and an 8 s overall timeout; "k0" = the next kernel's start, from the
census or from the clock-step line minus its monotonic time):

| # | Dark → k0 | Kernel, uptime | Doing | Power | Idle | Last records before it | PON ring / XBL |
|---|---|---|---|---|---|---|---|
| Q1 | 11-05 06:03:33 → ≈06:04:18 | #49 (rev 2c modules idle), ≈6 h 06 m | idle, 100 % | Anker 9 V | default | journal: a heartbeat touch; no kernel line | not decoded (before the decoder) |
| Q2 | 11-05 09:27:01 → 09:27:39 | #49, ≈3 h 23 m | the owner using it | Anker | default | abrupt; reset or restart uncertain (owner) | not decoded |
| Q3 | 11-05 16:17:09–19 → 16:17:49 | #49 (rev 6 modules idle), 2 h 01 m | owner present; GPU hangcheck 15:18, GMU fenced 15:21, 15:55 | Anker ≈90 % | default | no kernel line in 21 min | PON regs unreadable as reasons |
| Q4 | 11-05 22:48:56–49:06 → ≈22:49:38 | #50 (rev 8 modules idle), 4 h 49 m | idle | battery 79 % | default | journal 22:48:46 | XBL 355 W/356 H, VBAT 4215 mV 23 °C; ring warm, count 0x0401 |
| Q5 | 11-06 04:48:50–49:00 → 04:49:31 | #50, 5 h 59 m | idle (last kernel line 22:57) | battery | default | journal 04:48:29.79 | XBL 357 W/358 H, 4122 mV 19 °C; ring warm, 0x0001 |
| Q6 | 11-06 19:34:03–13 → ≈19:34:44 | #50, 14 h 45 m | idle | battery 66 % | default | journal 19:33:52.8; mirror: GMU fenced 18:30 | XBL 359 W/360 H, 4074 mV 23 °C; ring warm |
| Q7 | 11-06 20:57:24–34 → 20:58:06 | #50, 1 h 23 m | idle | battery 59 % | default | journal 20:57:14.3; mirror quiet since 19:53 | XBL 361 W/362 H, 3973 mV 25 °C; ring warm |
| Q8 | 11-07 02:31:32–42 → 02:32:14 | test kernel (`*_ignore_unused`), 3 h 20 m | idle, screen blank | battery 74 % | default | journal 02:31:01; GMU fenced 01:24 | XBL 364 W/365 H, 4167 mV 22 °C; ring warm |
| X1 | 11-07 ≈23:50 sluggish → owner's two-key reset ≈00:04 | #56, ≈5 h 50 m | a stuck suspend, apt and reboot queued behind it | unknown | **state1 off** | system journal lost after 21:05 | ring: fundamental reset + fault group, triggers KPDPWR, SMPL, USB (a hand reset; no PS_HOLD warm) |
| Q9 | 11-08 14:03:52–04:02 → 14:04:30.7 | #56, 12 h 13 m | unknown (display active at 13:51 with KMS debug on) | Anker, full | default | journal ends 13:51:28 (file rotation, see below); mirror deaf from ≈14:02 | ring warm (0x0020, 0x1101) → hard; XBL 378 W/379 H, 4466 mV 25 °C |
| Q10 | 11-09: user space stuck 08:31:23.7, kernel alive to ≥08:31:41, dark by 08:31:59 → 08:32:01.3 | #56, 18 h 27 m | idle overnight, keyboard docked | Anker, full | default | mirror: `keyboard detached` 08:31:24.68 (the only kernel line since 00:38:47) | ring warm (0x0020, 0x1101) → hard; XBL 380 W/381 H, 4464 mV 20 °C |

Sources: Q1–Q3 flight-sheet-F7.md:288–335 and 605–631; Q4–Q5 flight-sheet-F7.md:669–686 and 705–710; Q6–Q7
flight-sheet-F7.md:791–800 (its "kernel-0 ≈ 19:36" for Q6 is wrong: the heartbeat answers again at 19:34:58);
Q8 q32-soak/soak.log (soak 1 result and details); X1 C-series-notes.md:1386–1390 and porting-log.md:4881;
Q9/Q10 my reads today (`journalctl --list-boots`, the per-boot clock-step lines, `F7a/heartbeat.log` lines
26306–26310 and 32673–32677, `F7a/journal-mirror.log` lines 3736–3740 and 3804–3807, the ring and the XBL log below).

Corrections to the record, all checked today:

- **Q9 happened at ≈14:03:55, not 13:51:28.** The heartbeat completed an ssh login with sudo at 14:03:52 and failed to
  connect from 14:04:02; the next kernel started at 14:04:30.7 (`chronyd: System clock was stepped` at 14:04:48.778,
  monotonic 18.098). The journal's last entry, gnome-shell's KMS debug at 13:51:28.82, is the tail of
  `user-1000@…-00000000003547cb-….journal`, state ARCHIVED, "Rotate suggested: yes" (`journalctl --header --file`):
  that file was rotated at 13:51:28 and the file that replaced it did not survive the reset. So "the display was
  active at the reset" is not established; what the tablet was doing at 14:04 is an open question for the owner.
- **The journal tails are not complete.** Boot −1's system journal ends at 08:07:05.32 (`journalctl -b -1 --system`);
  the 24 minutes before Q10 survive only in the user journal (heartbeat lines, to 08:31:17.57). Boot −2 (Q9's) has
  no system-journal entry left at all ("No journal boot entry found" for `--system -b -2`): the 256 MB cap
  (`SystemMaxUse=256M`) vacuumed it within a day, fed by gnome-shell's KMS debug output (the user files of 11-08
  13:2x rotated every 2–9 minutes at 24 MB) and the livepatch snap's "cannot parse uname" line every ~10 s.
- **A kernel line did precede Q10**: `oneplus-pogo-keyboard serial0-0: keyboard detached` at 08:31:24.68 in the host
  mirror (`F7a/journal-mirror.log:3804`). The keyboard was docked through the night and the next boot found it still
  docked ("data line low: a dock is there", `journalctl -k -b 0`). The driver declares a dock gone after 0.5 s
  without a frame (`drivers/input/keyboard/oneplus-pogo-keyboard.c:269–271, 1481–1483`, worktree `pen-fix`), and the
  dock UART's interrupt (uart17 = GIC SPI 586 = IRQ 222) is delivered to CPU0 only (`/proc/irq/222`,
  effective affinity 0; no irqbalance). Unless the owner lifted the tablet at 08:31:24 and re-docked it within 37 s,
  this line is CPU0 going quiet, not a detach.
- **The 8 events counted over 11-05..07 ran on #49, #50 and the test kernel**, not on #52–#56: retention was disabled
  from 11-07 02:35 (soak 2) until the 11-08 00:05 reboot, so #52, #53 and #54 never ran with the default.

Rates. Q1–Q8: 8 events in 44.5 h (soak.log, soak 2 start line), MTBF ≈ 5.6 h. Soak 2 (WFI only): 0 silent resets
in ≈21 h (02:35 11-07 → 00:04 11-08 less three short reboot gaps) — probability 0.024 at a 5.6 h MTBF, 0.27 at 16 h.
#56 with the default: 2 events in 32.4 h (00:05 11-08 → 08:31 11-09), MTBF ≈ 16 h; seeing ≤ 2 in 32.4 h at the
old 5.6 h rate has probability 0.07. In this boot (08:32–≈12:00, default) the system domain entered its SS3 state
429 397 times (≈35 per second; `pm_genpd/power-domain-system/idle_states`), so one failure in ≈2 million entries.

## 3. What the signature means

### 3.1 The PMIC's event ring

The PMK8850 is a gen3 PON with no reason registers; its PBS writes 4-byte entries (state, event, 16-bit data) into a
ring in SDAM 5/6 (0x7400/0x7500, data bytes 0x4b–0xbf of each, 58 entries). `pmic-pon-log.py` decodes it; the state
and event names follow the Fedora port's `iceland-pon-log` tables (`/srv/ubuntu-iceland/ref/iceland-mainline/
packaging/iceland-device/files/iceland-pon-log:42–46`): states FAULT, PON, POFF, ON, RESET, OFF, FAULT, WARM_RESET;
events 1 PON trigger, 3 trim complete, 4 XVLO check, 6 reset trigger, 7 reset type, 8 warm reset count, 9/10 fault
reasons, 11 PBS PC at fault, 12 fundamental reset, **13 (0x0d) begin PON sequence**, 14 PON successful, 15 waiting on
PS_HOLD. Our script lacks names for 10–13, hence "event 0x0d". Today's 58 entries, oldest first, group into the five
transitions since 11-08 midnight:

```
 2-14  FAULT: fundamental reset 0xc000, fault reason 1/2 0x4000, fault reason 3, XVLO; OFF: trim;
       PON triggers KPDPWR_N, SMPL (0x0640), USB_CHARGER; PON: begin, waiting on PS_HOLD 0x0001,
       warm count 0x1100; ON                                              -> X1, the hand reset (11-08 ~00:04)
15-23  RESET: PS_HOLD, HARD_RESET; OFF; PON triggers HARD_RESET + USB_CHARGER; PON ...; ON
                                                                          -> the 00:05 fastboot reboot
24-31  RESET: PS_HOLD, HARD_RESET; OFF: trim, trigger HARD_RESET; PON: begin, 0x70b2, 0x7000; ON
                                                                          -> the 01:49 clean reboot
32-44  RESET: PS_HOLD, WARM_RESET; WARM_RESET: waiting on PS_HOLD 0x0020, warm count 0x1101; ON;
       RESET: PS_HOLD, HARD_RESET; OFF; PON: begin, 0x70b2, 0x7000; ON     -> Q9
45-57  identical to 32-44                                                 -> Q10
```

So the silent event is the `reset trigger PS_HOLD / reset type WARM_RESET` pair (entries 32–33 and 45–46); the
chain the notes quote ("PON trigger HARD_RESET → waiting on PS_HOLD → warm reset count → PON successful") is the
hard pass that XBL starts afterwards, the same as after a clean reboot. The data words are not documented in any
source we have: the low byte of "warm reset count" reads 1 after a warm reset and 0 after a hard one (XBL prints
"Warm reset count:0x1" for the same pass), the high byte varied (0x04, 0x00, 0x11, 0x70); "waiting on PS_HOLD"
reads 0x0020 in warm passes and 0x70b2 in hard ones (perhaps a PBS wait count; unverified). Neither is needed: the
trigger code (0x0084 PS_HOLD, not 0x0083 PMIC_WATCHDOG_S2, 0x0085 SW_RESET, 0x0080–0x0082 key resets) and the type
decide. The ring also shows what a hand reset looks like (2–14), so the owner's resets are distinguishable.
The PBS PON configuration (`0x852 = 0x01, 0x853 = 0x80`: PS_HOLD reset enabled, type WARM; PMIC watchdog off,
0x854–0x858 = 0; Q32-research.md:18) explains why a bare PS_HOLD drop is warm and a kernel reboot is hard: TrustZone's
PSCI SYSTEM_RESET programs a hard reset first (Q32-research.md:19, medium-high confidence, inference).

### 3.2 The bootloader's log

`xbl_sc_logs` (a six-pass ring; read today with `dd … | strings`) holds passes 376–381. Pass 378 (Q9) and 380 (Q10)
say `PM: Reset by PSHOLD`, `Reset Type: Warm Reset`, `Warm reset count:0x1`, run DDR init as `ddr_init = 1 cold boot`,
and end at `AOP - Image Load, Start` (1.30 s and 1.36 s into XBL) with no `SBL1, End`; 379 and 381 are hard passes
that end normally at 1.79 s. The same shape for Q4–Q8 is in the copies `F7a/xbl_sc_logs-20261106-0818.txt`,
`-20261106-2105.txt` and `-20261107-0233.txt` (in the last, pass 361 = Q7: lines 127–129, 185, 273). The warm pass is
XBL's error exit, not a cut (Q32-research.md:21). The logs carry the unit's EUD serial number; do not paste them into
the repo.

### 3.3 Who can drop PS_HOLD with the type left at WARM

Excluded, with the reason: the kernel's reboot path (TZ programs HARD; a clean `systemctl reboot` shows hard only,
entries 24–31); a kernel panic or lockup (`kernel.panic = 0`, `CONFIG_PANIC_TIMEOUT=0`, lockup panics 0: they hang,
`sysctl` today); the APSS watchdog (built, `CONFIG_QCOM_WDT=y`, but not armed: no holder of `/dev/watchdog0`,
`RuntimeWatchdogUSec` 0; it could bite only if opened); PMIC faults, UVLO, SMPL, key resets and the PMIC watchdog
(their own trigger codes and fault events, absent in every silent event; VBAT 3.97–4.47 V at the warm passes);
thermal shutdown (XBL's battery temperature 19–25 °C at the warm passes; nothing near the 90/105 °C CPU trips).

Remaining (Qualcomm's debug guide, summarised in Q32-research.md:24–35): TrustZone's secure watchdog when TZ cannot
pet it (EL3 or every CPU stuck); a TEE fatal on a bus, NoC, xPU or SMMU error; the Gunyah hypervisor's fatal path or
watchdog; an AOP/CPUCP failure. The PMIC ring cannot tell these apart.

### 3.4 Timing: the tablet is half-alive before the reset

Every event the heartbeat brackets shows 29–42 s from "dark" to the next kernel (table above); a clean reboot shows
6 s (flight-sheet-F7.md:627) and XBL's two passes take about 3 s of it. Q10 resolves the interval: the heartbeat started
at 08:31:23.7 connected (it ran into the 8 s timeout, not the 5 s connect timeout) but never completed a login; the
kernel printed at 08:31:24.68 and the mirror delivered it; the 08:31:41 attempt connected again and hung the same way;
the 08:31:59 attempt could not connect; the next kernel started at 08:32:01.3. So PS_HOLD → kernel-0 takes at most
20 s, and the kernel kept running for at least 17 s while logins stalled. In Q9 one long-lived ssh session (the mirror)
stopped answering its keepalives around 14:02:00–14:02:13 while fresh logins kept working to 14:03:52
(`journal-mirror.log:3737–3740`, heartbeat lines 26301–26310).

A stuck process next to working ones, and a log line that requires one CPU to be quiet, are what the TB323FU dump
showed: CPUs left in retention with "IPIs queued in call_single_queue/ttwu_pending", i.e. tasks woken onto a CPU
that never wakes, while other CPUs run on, then a reset. That fit is an inference; §5 measures it directly.

### 3.5 Why nothing survives

Both XBL passes cold-initialise DDR (above), so ramoops (`ramoops@affc00000`, registered in every boot) can never
hold a record after these events, and IMEM (TZ diag log, restart reason) is rewritten by the hard pass. SMEM item 403
(`01 02 80 02 80 00 00 00 00 40 …`) describes XBL's own hard reset and is identical after a clean reboot (census
lines). The journal loses the file active at the reset (§2). What survives is the PMIC ring (≈4–5 transitions deep),
the XBL ring (three events deep) and whatever the host recorded live.

## 4. Hypotheses, ranked

**H1 — a deep-idle wake failure under PSCI OSI (CPU retention, cluster CL5, APSS SS3).** The DT states
(`arch/arm64/boot/dts/qcom/kaanapali.dtsi:244–281`, domains 333–400) are exactly stock's: the CanoeP v2 DTB in
`stock/current/vendor_boot.img` (DTB #12, msm-id 0x295 rev 2 = `/sys/devices/soc0/soc_id` 661, revision 2.0) has
`ret` 0x4 (93/129/560 µs and 172/130/686 µs), `ret-pll-off` 0x1000054 (2150/1983/9144) and `apps-pc` 0x200c354
(2800/4400/10150) under the same cluster-pd0/1 → cluster-pd2 tree. We enable nothing stock masks; we drive it
differently. Stock uses Qualcomm's LPM governor (`qcom,lpm-cluster-dev` nodes with prediction, a 40 ms sample
window, and a cluster bias timer on the gold cluster); we use menu plus the genpd CPU governor, which powers a
cluster or the APSS down whenever the next timer clears the residency (`drivers/pmdomain/governor.c:347–426`), and
the APPS RSC, a member of the system domain, flushes the RPMh sleep/wake sets on every such power-down
(`drivers/soc/qcom/rpmh-rsc.c:943–951`; 20 048 of ≈449 000 attempts rejected this boot because the RSC was busy).
For: the soak-2 quiet stretch; the VOOC cure by QoS (P2/P3); the TB323FU dump and its two fixes (same SoC, same
symptom, measured: 2 resets in 78 min with cluster states allowed, 0 in 3 h refused; display on/off + s2idle loop
1 in 25 cycles with SS3 in runtime idle, 0 in 60 without); the partial-life timing (§3.4); the onset — the first
kernel to carry Perpetua d68240c6e4bb ("two CPU clusters"), whose message says that with one cluster "the firmware
denied nearly every system power-down request", was #45, and P1 came the same day. Against: #56's lower rate makes
soak 2 inconclusive against it; the Fedora Pad 4 port runs the same split clusters (iceland-linux infiniti 0132) and
writes that "the Pad 4 has not shown the reset" (their 0278); its defaults differ (TEO governor, lazy RCU with
offloaded callbacks, upstream OSI init fixes 0198/0199). Pre-#45 exposure is not documented well enough to call the
onset proof. Test: the ladder in §6. Sub-question: which state — TB323FU implicates the cluster and system states,
not CPU retention by itself (they kept retention on).

**H2 — the GPU/GMU behind the hypervisor.** `delay in fenced register write (0x8c1)` recurs (8 in boot −1; the last one
22 min to 8 h before Q3, Q6, Q8, Q9, Q10), with `enable_preemption=-1` (auto) and GMU v5.3.33. Fedora took those
warnings from 3 in 16 min to 0 with `msm.enable_preemption=0` on an earlier firmware, reports none with the vendor
v5.3.33 pair and preemption on (the GMU we load, so our SQE or driver differs), and with other GPU firmware saw
preemption "reset the tablet early in boot" (iceland-mainline iceland-device.spec:1466–1476, boot.conf:20–30) —
so a GPU-triggered SoC reset exists on this platform. Against: no timing correlation (Q7 had an hour of silence
before it), most events with the GPU runtime-suspended at night, and soak 2 changed only CPU idle. Test: E4 (§6);
H2 is also the first suspect for the hang of 11-08 (X1).

**H3 — a secure-world fatal from a bus or protection error (PCIe/ath12k, UFS, DMA).** Silent to Linux by design. The
SMMU faults on SID 0x800 (MDSS, ten per boot) and the DPU vblank timeouts are boot-time or display-event noise
without timing correlation. Not excluded; would show in a live TZ-log copy (I-7). Low prior.

**H4 — a power-path transient as a co-trigger.** P2–P6 sat on adapter steps, session ends and unplugs; but Q4–Q8
were on battery and idle, and Q9/Q10 on a steady 9 V contract at 100 %. A transient may raise H1's odds (a wake
coinciding with a VPH droop), it is not necessary. Test: none of its own; record charger events in I-2.

**H5 — PMIC, thermal, keys, kernel.** Excluded by the ring and the settings (§3.3).

**The hang class (X1, 11-08 00:04)** is a different shape: minutes of sluggishness, a suspend stuck before completion,
no PS_HOLD event in ≥4 minutes, retention disabled. A user-space or kernel stall that firmware does not reset.
Candidates: the GPU (fenced writes and vblank timeouts that boot), a CPU wedged in hard-IRQ context — the Fedora 0279
SCMI quirk describes CPU0 wedging on the CPUCP P2A `CHANNEL_FREE` write on Kaanapali; our firmware is the same
`Qualcomm:PDP0` (dmesg 0.201913) and our tree has no such quirk — or storage. Nearly every device interrupt except
Wi-Fi's MSI vectors lands on CPU0 (`/proc/interrupts`: UFS IRQ 196, the CPUCP mailbox, IPCC, the dock UART), so a
wedged CPU0 stalls storage while Wi-Fi keeps ssh alive. The next occurrence must leave kernel messages on the host
(I-1).

## 5. Instrumentation first

Every item streams to the host, because nothing on the tablet survives. None changes the variable under test.

- **I-1 Kernel log independent of journald** (owner action, zero risk): a second mirror that reads `/dev/kmsg`
  instead of `journalctl -f`, e.g. `ssh tablet 'exec sudo taskset -c 6 cat /dev/kmsg'`, host-timestamped, with the
  same reconnect loop. The current mirror depends on journald, whose process can sit on the stuck CPU. Add, as
  runtime knobs for the soaks: `kernel.watchdog_thresh=5`, `kernel.hung_task_timeout_secs=20`, and
  `/sys/module/rcupdate/parameters/rcu_cpu_stall_timeout` 10, so the buddy lockup detector, the hung-task and RCU
  stall reports (and the CSD-lock report, already on) name the stuck CPU inside the ≥17 s of partial life.
- **I-2 Per-CPU liveness at 1 Hz** (zero risk): two samplers pinned to CPU5 and CPU7 (one per cluster), each printing
  a host-readable line per second: monotonic time, the per-CPU `arch_timer` count (IRQ 11) and IPI lines of
  `/proc/interrupts`, `cpu*/cpuidle/state1/usage`; every 10 s `pm_genpd/power-domain-{cluster0,cluster1,system}/
  idle_states`, `qcom_stats/{apss,cxsd,aosd,ddr}` (the module is loaded; apss Count 391 298 this boot, cxsd 0),
  battery and USB state, thermal zones. A CPU stuck in retention stops counting timer interrupts: the last seconds
  before a reset then show which CPU went first, and whether a cluster or SS3 entry preceded it.
- **I-3 A 1 Hz host probe that separates the layers**: a TCP connect to port 22, an ssh `true`, an ssh that touches
  `/run`, each with millisecond host timestamps. Today's 10 s loop gave the Q10 result only by accident of its two
  timeouts.
- **I-4 Keep the journal**: after each event export the previous boot (`journalctl -b -1 -o export`, system and
  user) to the host at once; keep debug floods off during soaks (gnome-shell's KMS debug, the livepatch snap's
  10-second error); consider `SystemMaxUse=1G`. Find out why the active file is lost (renamed `~` and vacuumed
  first because of the pre-NTP 09-16 clock, or discarded): an /etc and journald question for the owner.
- **I-5 Census completeness**: name events 10–13 and the states in `pmic-pon-log.py` and print the per-transition
  grouping of §3.1; pull `xbl_sc_logs` in `boot-census.sh` (already a TODO, C-series-notes.md:1194) — its ring keeps
  three events; record the idle setting and the `state1` usage at every census.
- **I-6 Calibration bite** (owner present, one deliberate reset): with nothing else changed, open `/dev/watchdog0` and
  never write to it; qcom-wdt bites at its 30 s timeout while the kernel runs normally. With I-1..I-3 running this
  yields the ring and XBL signature of a known APSS-watchdog PS_HOLD event and the exact bite → kernel-0 time. If the
  bite reads PS_HOLD/WARM and takes ≈7 s to kernel-0, the silent events had ≈20–30 s of hang before PS_HOLD dropped (a
  watchdog-class reset after a hang); if it takes ≈30 s, the time is spent in the failed warm pass. The Fedora port
  runs this watchdog daily; risk low.
- **I-7 (optional) Live TZ diagnostic log**: a small read-only module copying IMEM 0x14680720 (TZ diag, hypervisor
  log at offsets 0x410/0x414; Q32-research.md:51) every 30 s to the host. Needs a module load: the owner's call.
- **I-8 (gated by the rails) The dump path**: `qcom_scm` `minidump_dest=storage` + `download_mode=mini` would let
  XBL's warm pass dump to `rawdump`, which is how TB323FU found the stuck CPUs. If XBL ignores the storage word the
  tablet sits in 9008 (EDL) until the two-key reset. The rails forbid EDL; listed only so the owner can decide.

## 6. Experiments — the ladder

Rules: one variable per flight; the variable is set by a boot-time unit, never by hand, so a reboot cannot drop it (Q9
and Q10 came after exactly such a drop); the kernel and the device package stay fixed during a flight (fly #57/#58
before E1, or restart the flight's clock after them); normal use, two nights and a day, on the charger and off it;
I-1..I-5 running. A flight **fails** at the first silent reset whose ring shows `PS_HOLD / WARM_RESET`; it **passes**
after 48 h without one (3 × the #56 MTBF: a 95 % bound that the rate is below the baseline). A hand reset, a hang or a
clean reboot does not end a flight; the flight's clock pauses across reboots. Record suspends: s2idle ignores the CPU
latency QoS (`cpu_system_power_down_ok`, governor.c:428–452, reads only the wakeup QoS), so with E1/E2 a suspend still
enters SS3, as TB323FU keeps it; with `state1` disabled s2idle stays in WFI (disabled states are skipped).

- **E0 — WFI only (state1 disabled), running since 11-09 ≈12:00.** Pass: 48 h. With soak 2's 21 h that is ≈69 h
  without an event, p ≈ 0.013 at a 16 h MTBF. Fail: H1 cannot be the only cause; go to E4 and the H3 witnesses.
  Measure the idle drain on battery for an hour with the screen off, as the cost of the mitigation.
- **A1/A2 — accelerated loop (optional, attended, each failure is a reset).** TB323FU's reproducer: display off →
  `rtcwake -m freeze -s 20` → resume → display on 10 s, 60 cycles. A1 under the default idle states: if it resets,
  we have a yardstick of minutes instead of days; A2 under E1's setting must then run 60 (better 100) cycles clean.
- **E1 — CPU retention on, cluster and system states refused in runtime idle.** Hold the CPU latency QoS at 1000 µs
  from a boot unit (e.g. a process that writes the s32 1000 to `/dev/cpu_dma_latency` and keeps it open). Retention
  needs 222/302 µs, a cluster 4133 µs, SS3 7200 µs (`cpuidle/state1/latency`, the DT entry+exit), so menu still
  picks retention while `cpu_power_down_ok` refuses both domain levels. Verify first: `state1/usage` rising, the
  cluster0/1 and system `Usage` and qcom_stats `apss` Count flat. This is TB323FU's final configuration. Pass:
  deploy it (F2/F3) and continue to E2 for power. Fail: retention itself is a trigger on our unit; stay in E0 and
  look at H2/H3 with I-7.
- **E2 — cluster CL5 allowed, SS3 refused**: QoS 5000 µs (4133 ≤ 5000 < 7200). Verify cluster `Usage` rising,
  system and `apss` flat. Pass: only SS3 in runtime idle is the trigger; deploy the lighter restriction. Fail: the
  cluster state is a trigger, as on TB323FU; keep E1's setting.
- **E3 — Fedora parity (later, optional)**: all states allowed with `cpuidle.governor=teo` and
  `rcu_nocbs=all rcutree.enable_rcu_lazy=1` (needs `CONFIG_CPU_IDLE_GOV_TEO=y`, a kernel build, RAM boot first). It
  asks why the Fedora unit is quiet; 72 h because it re-enables everything.
- **E4 — GPU preemption off** (for H2 and the hang class): `msm.enable_preemption=0` on the command line (a boot-image
  change, RAM boot first). Pass criterion for the hang class: zero fenced-write warnings in 48 h of use.

Order: E0 (now) → A1 if the owner accepts attended resets → E1 → E2 → (E3, E4 as separate questions). If E0 fails,
skip to E4 and I-7.

## 7. Candidate fixes, staged

- **F1 now — persistent WFI-only** (userspace, low risk): a oneshot unit in the device package that writes 1 to
  every `cpu*/cpuidle/state1/disable` at boot, with an opt-out switch. Cost: idle power (to measure in E0). It is the
  mitigation already in force, made reboot-proof.
- **F2 after E1/E2 — a QoS hold service** (userspace, low risk): replaces F1 with 1000 or 5000 µs. TB323FU measured no
  power difference from refusing cluster states (658/659/621 mW, display off). The 0077 hold of 0 during SuperVOOC
  sessions still wins (QoS takes the minimum).
- **F3 after E1/E2 — the kernel switch**: port Fedora's 0277/0278 (from TB323FU 0118 and the run-time form of 0106):
  `cpuidle_psci_domain.allow_cluster_off` / `allow_system_off`, refused in `psci_pd_power_off()`
  (`drivers/cpuidle/cpuidle-psci-domain.c:32–45`), set N for what the ladder implicates; s2idle keeps the deep
  states (TB323FU: CX collapse through a 4.8 h s2idle). GPL-2.0 kernel patches, our numbering after 0114; RAM boot,
  the counters checked, then flash with the lock-in. Risk low; removes the userspace dependency and covers early boot.
- **F4 — upstream OSI correctness picks**: 6d3080bfe007 "cpuidle: psci: Initialize the PM domains in powered off
  state for OSI" (whose rationale names a non-CPU device sharing the domain — the RSC here) and 65705b18162b (earlier
  initcall), Fedora's 0198/0199. Not expected to cure resets hours into a boot; its own flight, or at the next pin.
- **F5 — TEO + lazy RCU** only if E3 passes and saves power.
- **F6 — `msm.enable_preemption=0`** if E4 removes the fenced-write warnings without a frame-time cost the owner feels.
- **F7 — the SCMI P2A quirk (Fedora 0279)** if I-1 ever catches an RCU stall on CPU0 in the SCMI path.
- Rejected: dropping the domain states in the DT (it also removes them from s2idle: TB323FU measured 89 mA instead of
  18–35 mA in suspend); spreading IRQs off CPU0 (changes the symptom, not the cause, and moves a variable); the dump
  path (EDL rail).

Rails, all flights: RAM boot before any flash; one variable per flight; never `fastboot set_active`; never write
vbmeta, dtbo or vendor_boot; no EDL; no flight on a diagnostic kernel; the owner present for anything that resets.

## 8. Open questions and what would decide them

- What was the tablet doing at 11-08 ≈14:04, and did anyone touch the keyboard at 11-09 08:31:24? (The owner.)
- Is the extra ≈25 s before kernel-0 a hang before PS_HOLD or time in the failed warm pass? I-6 decides.
- Which CPU stops first, and after which state? I-2 (and I-1's lockup reports) decide.
- Which watchdog fires: TZ's secure one, Gunyah's, or the AOP's? Not decidable from Linux without I-7 or I-8.
- Why is #56's rate lower than #49/#50's (2 events cannot say whether it is real)? The charger at 100 % (both #56
  events), the GPU tune of device package 0.2.37 (1 s autosuspend, 342 MHz floor), 0110's display supply, or chance.
- Why has the Fedora Pad 4 not shown it — TEO, lazy RCU, 0198/0199, usage, or luck? E3, and asking that port.
- How many idle hours did kernels ≤ #44 (one cluster domain) run without a reset? The owner's memory of
  10-31..11-02; no record survives.
- Is s2idle with SS3 safe on our unit (TB323FU keeps it, after their loop failed with SS3 in runtime idle)? A2.
- Does stock's cluster bias timer matter (a minimum time between a cluster's wake and its next power-down)? Not
  testable without a governor change; note for upstream discussion if E1/E2 implicate the cluster state.
- Why is the journal's active file lost after an unclean reset? I-4.
- The meaning of the ring's data words and of SMEM 403's later bytes: not needed for the diagnosis.

## 9. References

Repo: docs/porting-log.md:3243, 3682, 3838–3905, 3963, 4057, 4128–4235, 4451–4470, 4636–4640, 4701–4752,
4797–4814, 4881–4898; docs/bringup-plan.md:705–706 (rows P and Q); kernel/patches/README; the flashed kernel #56 =
0001–0111 plus the 0112 module.

Bench (`/srv/ubuntu-iceland/build/pps-work/c-series/`): Q32-research.md (2026-11-06 note: PON gen3 map, witnesses,
ranking); C-series-notes.md:979–1013, 1123–1133, 1185–1201, 1386–1399; flight-sheet-F7.md:288–335, 605–631, 669–722,
791–800; q32-soak/{soak.log, boot-census.log, soak-idle.sh, soak-watchdog.sh, pmic-pon-log-raw-20261109-1158.txt};
pmic-pon-log.py; boot-census.sh (note: it loads `smem_pon.ko`); F7a/{heartbeat.log (day boundaries at lines 4810,
13132, 21452, 29730), journal-mirror.log, boot-census.log, xbl_sc_logs-2026110{6-0818,6-2105,7-0233}.txt}.

Kernel (worktree `/srv/ubuntu-iceland/build/pen-fix`, series applied): kaanapali.dtsi:244–281 (idle states),
333–400 (psci domains), 7407–7420 (`apps_rsc` in `system_pd`); drivers/pmdomain/governor.c:347–426;
drivers/soc/qcom/rpmh-rsc.c:943–951; drivers/cpuidle/cpuidle-psci-domain.c:32–45;
drivers/input/keyboard/oneplus-pogo-keyboard.c:269–274, 1361–1366, 1481–1483. Build config
`/srv/ubuntu-iceland/out/kernel-iceland/kernel.config` = the tablet's `/proc/config.gz` (diffed today):
QCOM_WDT=y, WATCHDOG_SYSFS and PRETIMEOUT_GOV off, GUNYAH_WATCHDOG off, CPU_IDLE_GOV_TEO off,
HARDLOCKUP_DETECTOR_BUDDY, CSD_LOCK_WAIT_DEBUG, RCU_CPU_STALL_TIMEOUT=21, PSTORE_RAM=y, QCOM_STATS=m.

Perpetua (`/srv/ubuntu-iceland/linux-perpetua`): pin b7d639cfb282 (2026-11-03); previous pin 7c98a10e6bb7
(2026-10-28 22:01) lacks d68240c6e4bb (2026-10-28 23:48, "two CPU clusters; sleep stats"); f4a65f20c7ab and
c617cde5d95a (the SuperVOOC freezes); origin/perpetua/v7.3 = f2941a66b02a (2026-11-05), four commits after the pin,
none in cpuidle, pmdomain, soc/qcom, psci, scmi, watchdog, ufs or the kaanapali DT; the GitHub API showed the same
head on 2026-11-09.

Fedora port: `/srv/ubuntu-iceland/ref/iceland-linux/patches/0002-iceland/` 0198, 0199, 0237 (menu; not relevant here,
state 0 is never disabled), 0277, 0278, 0279; `patches/0001-infiniti/0132` (split clusters);
`/srv/ubuntu-iceland/ref/iceland-mainline/` packaging/iceland-device/files/{boot.conf:16–30, iceland-pon-log:42–46},
packaging/iceland-device/iceland-device.spec:1466–1476, docs/PORTS-SURVEY-AND-ROADMAP-2026-10-16.md:145–146,
README.md:94 (watchdog).

TB323FU (Lenovo, SM8850): github.com/joonhoekim/tb323fu-linux, kernel/patches/0106 (system domain state for system
suspend only; the drgn analysis) and 0118 (allow_cluster_off; 3 h idle clean).

Stock: `/srv/ubuntu-iceland/stock/current/vendor_boot.img`, DTB #12 of 14 (CanoeP v2), decompiled read-only with dtc
into a scratch directory: `/cpus/idle-states`, `psci` cluster-pd0..2, `cluster-device0..2`, `ram@c3f0000`.

Tablet reads (2026-11-09 12:03–12:35): `journalctl --list-boots`, `-b -1/-2` tails, `--system`, `--header --file`,
`ls /var/log/journal`; `/sys/devices/system/cpu/cpu*/cpuidle/state*`; `pm_genpd/*/idle_states`; `qcom_stats/*`;
`/proc/interrupts`, `/proc/irq/*/effective_affinity_list`; `/sys/module/msm/parameters`; the SDAM ring via
`/sys/kernel/debug/regmap/0-00/registers`; `xbl_sc_logs` via `dd`; `dmesg`; `sysctl`.
