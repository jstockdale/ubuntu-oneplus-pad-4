# Upstreaming

Status of everything this port carries that belongs somewhere else. The rule
(kernel/patches/README): a local patch is a loan, and this file is the ledger.

Status on 2026-11-03: nothing has been opened anywhere yet — no pull request
and no issue — because every channel below needs the port maintainer's
GitHub account (`gh` is not on the build host). The series accounted for
here is 62 patch files, 0001–0063 less the retired 0020, on Perpetua pin
`b7d639cfb282` (kernel #45, flashed to boot_b on 2026-11-03).

| What | Where it belongs | Status |
|---|---|---|
| 0028 q6apm WRITE_DONE payload-size consistency change (one hunk — the READ_DONE half is upstream) | denialwm/linux-perpetua, branch perpetua/v7.3 | **READ_DONE half merged upstream independently on 2026-11-02** (9ba37ef1db70, same `offsetofend` approach) and **dropped from 0028 at the pin bump of 2026-11-03** (pin b7d639cfb282, kernel #45 flashed the same day); the WRITE_DONE half is still carried and prepared as an optional consistency patch on branch `q6apm-write-done-payload-size` (one commit on b7d639cfb282) — no PR or issue has been opened anywhere yet, see below |
| 0002 watchdog: stop the bootloader-armed dog | denialwm/linux-perpetua | to prepare |
| 0004–0007, 0010 (WCN7860 supplies/roles/floor, btqca names, nt36536 probe gate, DSI sync orientation) | denialwm/linux-perpetua | to prepare — these were sequenced after the 0028 pull request, but the READ_DONE fix landed upstream on its own (9ba37ef1db70) and the WRITE_DONE remainder is optional, so the only gate left is the first PR itself: nothing has been opened yet (the port maintainer's GitHub account is needed; `gh` is not on the build host). 0005 touches the board dts and is BSD-3-Clause |
| 0011–0019, 0021–0024 (TDM speaker chain; 0020 retired at the 2026-11-03 pin bump — Perpetua's TFA9865 driver now puts the two middle amplifiers in stock's playing state by itself, registers 5f:00e0 and 76:d700 read back on #45, and the number is not reused), 0003/0008/0009 | mzak's Fedora iceland queue → Perpetua | theirs to submit; we carry with attribution |
| 0025/0026 (GPR callback order, GPR intent size) | infiniti-mainline → Perpetua | theirs |
| 0001 drop `panic=0` from bootargs | nowhere — Ubuntu-specific | permanent: initramfs-tools reads `panic=`; stays local with its reason in the header (board dts, BSD-3-Clause) |
| 0027 revert of Perpetua aad249d15433 ("lpass-tx-macro: compose capture mutes") | denialwm/linux-perpetua | carried; the revert restores upstream v7.3 behaviour on this codec — the compose-capture-mutes path left the tx-macro chain unpowered (A5, confirmed on kernel #37: CLK_EN 0x24 where it had been 0x14, DAPM capture path on; flashed 2026-11-02). Not on the candidate list yet: the exit condition is a regression report to the Denial project with the A5 evidence rather than a patch, not opened |
| 0029, 0030, 0032–0036 Qualcomm's kaanapali iris (VPU) series — platform data, dtsi video node, VPU4x buffer-size fixes, bus_info prefix | Qualcomm (linux-media) → mainline; carried here via infiniti-mainline and the Fedora iceland queue → Perpetua | theirs (Vikash Garodia, Jingyi Wang, Wangao Wang, Vishnu Reddy, oss.qualcomm.com — sign-offs kept); imported 2026-11-02 for VP0 (kernel #41), flashed with #42 on 2026-11-02; drop when Perpetua carries the iris support (none at b7d639cfb282) |
| 0031 board enable for the iris codec (firmware-name vpu40_2v.mbn, status okay; board dts, BSD-3-Clause) | denialwm/linux-perpetua | ours; to be offered together with the series once Perpetua takes the iris support; re-diffed for the pin bump (replayed 2026-11-02, pin moved 2026-11-03) — now just the &iris block, the head having moved the CPU thermal overrides into a shared include |
| 0043–0045 infiniti-mainline iris fixes 0069–0071 (release the MVP NoC low-power request on vpu4x, hierarchical-B only on kaanapali, no picture state on decoder input) | infiniti-mainline → mainline/Perpetua | theirs (Victor Fuentes); imported 2026-11-02 as part of the 13-patch fix set after the first VP2 firmware system error, flashed with #42; drop when Perpetua carries them |
| 0046–0055 Fedora iceland iris fixes 0157–0160, 0246–0250, 0292 (iova restrict region, capture bit-depth validation, hfi_sys_ops guard, uc_region boot failure, AHB bridge reset, power-off ordering, core lock, open limit, instance refcount, SMPTE 170M signalling) | mzak's Fedora iceland queue / linux-media → Perpetua | theirs (Vishnu Reddy, Dmitry Baryshkov, mzak; Bryan O'Donoghue's sign-offs kept); 0055 is the VUI colour fix the encode round-trip needed (VP3, #42); imported 2026-11-02, flashed with #42; drop as Perpetua picks them up |
| 0037, 0039–0042, 0063 nt36536 pen series (tablet capabilities — Fedora 0036 adapted; pen through touchscreen_report_pos; the controller's pen scanning on, 0x7F/0x10; OPP handshake plumbing, `pen_uplink`/`pen_downlink`; `pen_input` injection; vendor 0x0603 / product 0x6536 and the pen's parent device) | denialwm/linux-perpetua (drivers/input/touchscreen/nt36536) | to prepare — 0037 is mzak's with our adaptation, the rest ours; flown on #43/#44 as module swaps and in the series since #45 (0063 was renumbered from 0043 on 2026-11-03 because 0043 was already the first infiniti iris fix, was compiled into #45's module by hand and is in the series for the next build); the handshake itself is userspace (iceland-pen) and not a kernel submission |
| 0038 touchscreen-x-mm/y-mm in the controller's frame (193/274; board dts, BSD-3-Clause) | denialwm/linux-perpetua | ours; to be offered with the pen series |
| 0056–0062 pen charger (Maxic MT5806) with its prerequisites — PMH0101 level-shifter binding and regulators, pmic_glink hBoost client, MT5806 binding and driver, board DT, post-start IRQ wait for s2idle | mzak's Fedora iceland queue → Perpetua (binding and driver → mainline) | theirs (Fedora 0084/0085/0090–0093/0179; adapted: the hBoost client keyed on our compatible, 0058 re-diffed next to Xiaomi's match data and corrected on 2026-11-03 to the board's renamed compatible, which #45 had missed — pen charging dead there until build #46 and 0061 next to the head's SuperVOOC nodes at the pin bump); flown on #44 (2026-11-03, PASS — level shifters present, charger bound, the pen charges at ≈ 8 V on the magnet edge) and in the series since; the Fedora port's to submit, we carry with attribution; drop as Perpetua picks them up |
| 0064–0067 ath12k regulatory-update fixes (signal the regd completion on dropped/fallback events; per-radio ab; new_alpha2 under base_lock; skip the country set at registration when unchanged) | already in ath/ath-next for 7.4 (Qualcomm, Baochen Qiang) — carried via the Fedora queue | drop when Perpetua's pin passes 7.4's ath-next; adopted 2026-11-03 for the 3 s timeout after every association and the boot-time country failure on the Pad 4 |
| 0068 ath12k: 802.11d scan optional, off here (module parameter enable_11d) | mzak's Fedora iceland queue → ath12k upstream (an opt-out does not exist upstream) | theirs to submit; we carry with attribution — the vendor driver disables 11d on this tablet, and the scan's off-channel window matches the post-reconnect "Connection to AP lost" seen on #45 |
| 0069–0070 pmic_pdcharger_ulog: the SoCCP channel name, and a use-after-free on remove | mzak's Fedora iceland queue → Perpetua / mainline (the remove fix is a mainline bug fix) | theirs to submit; adopted 2026-11-03 as the firmware charger-log witness for the PD PPS rung (built as a module by kernel/config/config-charging.fragment) |
| 0071–0073 qcom_battmgr: named PD notifications; the PD source capabilities read; the tcpm-shaped programmable PPS supply (Kaanapali-scoped) | denialwm/linux-perpetua (the design needs Denial's review first, plan Q20), then mainline for the Kaanapali variant | written and flown 2026-11-03 (F1–F4 PASS on the owner's Anker); the read-buffer opcode and the ONLINE = 2 value on a non-tcpm supply are the review points named in the plan |
| 0074–0076 sc8547_svooc: the policy arithmetic as a KUnit-tested library (sc8547_direct_policy); the adapter seam (struct svooc_adapter_ops, VOOC as the first back-end); the suspend refusal while a session runs | denialwm/linux-perpetua (Denial's driver; the refactor prepares the PD PPS back-end of plan §4.1 and is behaviour-preserving for the validated SuperVOOC path) | written 2026-11-03, KUnit 19/19 on the host, not yet flown (the B-gate module swap and the stages decide); to be offered together with the C-series after Denial's design review (plan Q20) — the two-module split and the asleep/cancel ordering of the suspend hook are the review points |
| 0077 sc8547_svooc: cpu latency QoS 0 for the whole session (the vendor driver's hold; the fix for the silent resets at the adapter's timed step) | denialwm/linux-perpetua (Denial's driver; Denial saw the same freezes and enabled the lockup detectors instead — this is the cause and the vendor's own remedy) | flown 2026-11-04 (flight D1: the step crossed with cpuidle live), in the series; to be offered first, on its own, with the trace evidence (build/pps-work/proto-review) — the conformance fixes 0078–0084 follow after their flights |
| 0078 oplus_svooc + sc8547_svooc: the factory adapter table (35 SuperVOOC models → watts) and the class cap on the session's request | denialwm/linux-perpetua (Denial's driver; the table is a transcription of the factory charger's adapter_id_table, which the factory host publishes but does not bound by) | flown 2026-11-04 (flight D2: the 55 W brick asked 5.0 A, the +300 s / +960 s steps still came on the adapter's clock — conformance, not the cure), in the series; offered with 0077's evidence as the "what stock knows about the adapter" half |
| 0079–0084 sc8547_svooc / sc8547_direct_policy / sc8547_charger: the conformance review's remaining fixes — hysteresis on the capping readings, stray and unknown frames as the factory driver takes them, the missed-change and over-current ride-through, the second pump's patience/fallback/release (with the pump driver's `sc8547_stop()` export), the PHY and pump setup values (REG_3A 0x60, CONTROL bit 2, 1 s watchdog, 250/500 ms frame timeouts), the two-reading VBUS window | denialwm/linux-perpetua (Denial's driver; each row of build/pps-work/proto-review/conformance-ledger.md cites the vendor source it transcribes) | flown 2026-11-04 as flight D3 (one bundle, all four modules): both adapter steps crossed, the window's sags at a 4.4 V cell held (0084 confirmed by direct evidence), the registers as the vendor's, no error flag in 91 k frames, the taper to the driver's own 90 % end; 0079/0080/0081 and 0082's release flown without incident but not exercised (KUnit-pinned); in the series; offered after 0077/0078 as the conformance set, with the ledger |
| 0087–0090 pogo keyboard dock (the OnePlus Pad 4 Smart Keyboard): binding, serdev driver (drivers/input/keyboard/oneplus-pogo-keyboard.c), the uart17 SoC node, the board nodes | mzak's Fedora iceland queue → mainline (binding and driver through the Input tree; the two DT patches through Perpetua, then the qcom tree) | theirs (Fedora 0094–0097, adopted 2026-11-04 the day the dock arrived; 0090 re-diffed by hand onto our board file, content unchanged); flown on #47 2026-11-04 (rung K): with 0093 (= their 0280, the wake notification on attach) the dock connects, keys, media keys, touchpad and backlight work; first-contact notes for mzak: most general sub-commands (touchpad status 0c, battery 0e, brightness 1c) get no answer from firmware KA031_A_1.3.1, three (11, 17, 19) are acked, and the status field read from the heartbeat as "touchpad-disabled" showed 75 after those queries; the Fedora port's to submit, we carry with attribution; drop as Perpetua picks them up |
| 0091 nt36536: hold the pen in proximity across the controller's blink before contact; no position jump to 0,0 on the "no pen" frame | denialwm/linux-perpetua (the touch driver is Perpetua's vendor-derived nt36536; the Fedora port carries the same driver) | written and flown 2026-11-04 (two #47 RAM boots; with 0092 and the daemon's rules the owner's verdict is "works great"), in the series; 0092 (injected buttons follow proximity; the lift releases and clears them) goes with it; the companion is a mutter report (GNOME 50.1 meta_window_drag_begin starts a tablet-tool grab from the sprite's position rather than the event's — the window's far corner lands under the pen after a proximity blink; the evtest capture and the driver fix are the evidence), to file at gitlab.gnome.org/GNOME/mutter after the #47 test confirms the driver side |
| 0094–0096 lid switch: the folio cover's BU52053NVX hall sensor on TLMM 98 as a gpio-keys SW_LID switch (0094, rediffed by hand onto our board file), the sensor's supply always on (0095 = Fedora 0115), gpio_keys not arming an already-asserted wakeup switch (0096 = Fedora 0116) | mzak's Fedora iceland queue → mainline (the board file through Perpetua's series; the gpio_keys fix through the Input tree) | adopted 2026-11-04; the DTB compiles with the switch; flies in kernel #49 (RAM boot: DT change); nothing to send upstream from here beyond the test report, the authorship is mzak's |
| 0097 oneplus-pogo-keyboard: register the keyboard-backlight LED once at probe and keep it across attach and detach | mzak's Fedora iceland queue (the driver's home until it is upstream), then mainline with the driver | written and verified live 2026-11-04 on the hand-built module (UPower and gsd-power only list keyboard backlights at their start, so a LED that comes and goes with the dock was invisible to GNOME; with the fix the keyboard light dims and blanks with the screen and the Quick Settings slider exists); to offer to mzak with the measurement |
| 0125 rear flash LED (&pmh0101_flash, two nodes at stock's limits) | mzak's Fedora iceland queue → Perpetua's board file → the qcom tree | theirs (Fedora 0031), adopted unchanged 2026-11-10; flown and flashed as #67; our finding for them: led-1 (channels 2/3) is not fitted on this unit (PMIC open/short status), so the board needs only led-0 |
| 0126 AudioReach module configuration blob by byte size (`Fixes: c7ed4c2debfd`) | linux-sound (QCOM AUDIO, Srinivas Kandagatla) | ours; ready to send alone (applies to v7.3); flown 2026-11-10 inside the SB1-K set |
| 0127–0128 any module's topology configuration in in-band packets; AMDB_CMD_REGISTER_MODULES from topology | linux-sound, after 0126 | ours; flown 2026-11-10 (SB1-K, SB3: tfadsp_tx registered in-band) |
| 0129 sub-graph control links from topology tokens | Perpetua first (fills 7c8cc30d7fc4), then linux-sound with that commit | ours; token numbers 1000–1019 provisional; the link path not yet run on hardware |
| 0130 module-parameter bytes control (ext ops 258) | linux-sound after review of the UAPI numbers | ours; not yet exercised (SB6) |
| 0131 a DSP-rejected open of a graph with dynamically loaded modules does not latch q6apm | Perpetua only (relaxes its latch) | ours; not yet exercised (SB4b) |
| 0132 ADSP FastRPC remote heap (12 MiB reusable, VMIDs 0x16/0x25) | with the board DT (Perpetua's board file → the qcom tree) | ours, the same change as the Fedora port's 0170 (mzak); flown 2026-11-10 as SB2b |
| 0133–0134 rear flash: led-1 dropped (not fitted here), the flash thermistor 0x14a | with 0125, to mzak's Fedora iceland queue (our finding: led-1 open on this unit; 0x145 reads open), then the board file | ours, flown and flashed 2026-11-10 (#69, #71); the 0x145 question open |
| 0136, 0139 the speakers' V/I sense back end (PRIMARY_TDM_TX_0 link, `dai@19`) and the sense line's pull-down | with the board DT (Perpetua's board file → the qcom tree); the Fedora iceland port may want both (mzak) | ours; flown as RAM boots 2026-12-02 and 2026-12-04; not flashed |
| 0137–0138 q6apm-dai S32_LE × 8 capture; the PCM modules' media format up to 8 channels | linux-sound (QCOM AUDIO), a pair | ours; flown 2026-12-02 and 2026-12-04; small and self-contained, ready to send once the sense capture is in a flashed kernel |
| 0140 qcom_battmgr: the input release on every plug event (OnePlus Kaanapali firmware) | with the battmgr Oplus series (0071–0073 and the earlier ones), Perpetua first | ours; loaded on the tablet 2026-12-08; the cure of the dock wedge is unproven — do not send before a wedge has been seen cured or the firmware's holder is on record |
| 0085–0086 PD PPS through the SC8547D pumps, C0 (the pump driver's latched-status accessor) and C1 (the back-end that lifts VBUS with the pumps off, option default n) | Perpetua's series first (Denial's design review of the plan is the gate), then mainline with the sc8547 drivers | rebased onto the D-series 2026-11-04, in the series with the option off; F5 flights pending; nothing goes out before the switching commits (C2–C4) and a flashed default (C6) |
| 0098–0101 PD PPS through the SC8547D pumps, C2 (the main pump on under PPS at the 1 A start current, the voltage law, the bench stall), C3 (the current law, the restart, the taper), the pump driver's register map and the pumps' OCP in the DT | with 0085–0086, Perpetua's series first | C2 flown 2026-11-05 (F6); C3 flown the same day (F7a passed: 30 min at 2.5 A with the owner using the tablet; a reboot with the pumps on comes back charging); the stops of the first nine attempts were the DT's 3.6 A OCP (vendor: 5.7 A); option off in the series |
| 0103 lavender-trace checkpoints as dynamic debug | report to Perpetua (denialwm/linux-perpetua): their temporary pr_info checkpoints in dwc3/gadget code fire at every cable attach; the fix keeps them switchable | written 2026-11-05 evening, in kernel #51 |
| mutter: accelerator names resolve case-insensitively and 'XF86ScreenSaver' lands on libxkbcommon 1.13's 'XF86Screensaver' (KEY_SCREENSAVER), so GNOME's lock-screen key binding matches no real keyboard's lock key (meta-accel-parse.c, xkb_keysym_from_name with XKB_KEYSYM_CASE_INSENSITIVE) | gitlab.gnome.org/GNOME/mutter (50.1 on Ubuntu 26.04; the exact-name lookup should be tried first) | found 2026-11-04 with the Smart Keyboard's padlock: every hop traced on the bus; worked around here by sending KEY_SCREENSAVER from the hwdb; report with the ctypes transcript (flight sheet 47) |
| Userspace audio (UCM2, PipeWire chain) | alsa-ucm-conf / the Fedora iceland port | after the headphone profile exists |
| PipeWire alsa-udev emits a second card object for an AudioReach card's compress node (`comprC0`), and the two contend for the ReserveDevice1 name — the loser is switched to profile off | pipewire (spa/plugins/alsa/alsa-udev.c) | to report with the 2026-11-02 debug log; our workaround is a WirePlumber rule (0.2.23) |
| WirePlumber: a card that completes during its first pass over ALSA (card complete at 8.23 s, WirePlumber's pass at 8.25 s, on every boot of #45) is never re-read for UCM, so its HiFi profile never attaches and the session has no sink — only "off" and "pro-audio" are offered | wireplumber (ALSA monitor / ACP) | to report once a minimal reproduction exists (the ordering is reproducible on this pin but not yet reduced to a test case); our workaround is the iceland-audio-check guard that restarts WirePlumber once and logs it (0.2.29), scoped to the owner's session, uid 1000–59999, in 0.2.30 |
| libwacom identifies a tablet from the udev PRODUCT property and accepts only bus 0/3/5/0x18 (`get_bus_vid_pid()`, libwacom.c), so the Pad 4's SPI-attached NT36536 (bus 0x1c) is rejected even with 0063's vendor 0x0603 / product 0x6536 | libwacom (2.18) | to propose that the SPI bus be accepted — draft in "Asks to other projects" below; our workaround is 74-iceland-pen.rules presenting the two input devices as I2C for matching only (PRODUCT=18/603/6536/0, ID_BUS=i2c) plus /etc/libwacom/oneplus-pad4.tablet (DeviceMatch=i2c|0603|6536), shipped in 0.2.29; GNOME's Graphics Tablets panel lists "OnePlus Pad 4" since 2026-11-03 |
| The sc8547-svooc power supply never gets an "add" uevent on this kernel (udevadm monitor on a module reload, 2026-11-03: "change" and "remove" only, while its parent auxiliary device gets add/bind), so udev rules on add cannot act on it; the port's policy moved to a unit started from the change event (0.2.33) | power_supply core or Perpetua — the drop point is not found yet (the core is written to emit the add with empty properties) | to instrument first (kprobe on kobject_uevent_env for that kobject), then report with the trace |

## 0028 — ASoC: qcom: q6apm: validate READ/WRITE_DONE payloads by the fields used

Timeline. On 2026-11-02 at head `5c1eafa7b755` the bug was still present
upstream (`sound/soc/qcom/qdsp6/q6apm.c` lines 633 `sizeof(*done)` and 662
`sizeof(*rd_done)`), and this submission was prepared. Hours later the
branch gained `9ba37ef1db70` ("ASoC: qcom: q6apm: accept short read-done
responses", Doctor Logix, 2026-11-02): the READ_DONE check now reads
`offsetofend(typeof(*rd_done), buf_addr_msw)` with the comment "Kaanapali's
DSP sends 56 bytes, short of the metadata fields at the end" — the same fix
as 0028's READ_DONE hunk. The microphone regression is therefore fixed
upstream independently, and 0028's READ_DONE hunk was dropped at the pin
bump of 2026-11-03 (rung P: the pin moved from `7c98a10e6bb7` to
`b7d639cfb282`, which carries `9ba37ef1db70`; the series was replayed with
`git am -3` on 2026-11-02 and 0028 is now the WRITE_DONE hunk alone — one
file, one line; kernel #45 runs the upstream READ_DONE fix).

What upstream does not have is 0028's WRITE_DONE hunk (line 633 still asks
for the whole 32-byte struct). On the OnePlus Pad 4 the DSP sends the full
32 bytes for WRITE_DONE, so no failure has been observed from it; the hunk
is consistency, not a fix. It is prepared as a one-line patch should the
Denial project want it:

Prepared branch: `q6apm-write-done-payload-size` in the local Perpetua clone
(`/srv/ubuntu-iceland/linux-perpetua`, worktree
`/srv/ubuntu-iceland/build/perpetua-0028-upstream`), one commit on top of
`origin/perpetua/v7.3` @ `b7d639cfb282`, titled "ASoC: qcom: q6apm: validate
WRITE_DONE by the fields used, like READ_DONE", signed off. The repository
has issues enabled and had never had a pull request as of this date.

How to open it (the port maintainer's GitHub account is needed; `gh` is not
installed on the build host):

1. Fork `denialwm/linux-perpetua` on GitHub (web UI, one click).
2. `git -C /srv/ubuntu-iceland/linux-perpetua push git@github.com:<you>/linux-perpetua.git q6apm-write-done-payload-size`
3. Open the PR from that branch against `perpetua/v7.3`; the commit message
   is the PR body.

Status (2026-11-03): not opened — no pull request and no issue exist
anywhere yet; the branch waits on the port maintainer's GitHub account.

The original, fuller submission text for the READ_DONE fix is kept below
for the record (it is also the evidence trail for the bug):

### Original PR title (superseded by 9ba37ef1db70)

    ASoC: qcom: q6apm: validate READ/WRITE_DONE payloads by the fields used

### Original PR body

Perpetua commit 7c8cc30d7fc4 ("ASoC: qcom: hostless modem voice through
q6apm") added payload-size checks to `graph_callback()` that reject a
`DATA_CMD_RSP_RD/WR_SH_MEM_EP_DATA_BUFFER_DONE_V2` whose payload is smaller
than the full kernel struct. The structs carry trailing optional metadata
words (`md_*`) that the ADSP firmware on at least the OnePlus Pad 4
(iceland) does not send: every READ_DONE arrives with a 56-byte payload
against `sizeof(struct data_cmd_rsp_rd_sh_mem_ep_data_buffer_done_v2)` = 60,
so every capture completion is silently dropped. The stream reaches RUNNING,
the DSP fills and reports every buffer, but `snd_pcm_period_elapsed()` is
never called, `hw_ptr` stays at 0 and the read fails with EIO. The WRITE_DONE
path has the same over-strict check (32-byte struct with an `md_*` tail).

This is the "capture starts but no data arrives" entry in phonewave's
FEATURES.md for iceland, aston and nx809j. Upstream v7.3 has no size check
there (it requires only `ar_graph`) and reads just the leading fields, which
is why the Fedora iceland port (which does not carry 7c8cc30d7fc4) captures
fine.

Evidence (OnePlus Pad 4, perpetua/v7.3 @ 7c98a10e6bb7 + the iceland audio
queue): kprobe on `graph_callback` during `arecord -D hw:0,2` — 16/16
packets opcode 0x05001005, tokens 0–7, `payload_size` 56, handler returned
before `event_handler`. With this patch: 36/36 READ_DONE → `event_handler` →
`snd_pcm_period_elapsed`, `hw_ptr` advancing, real microphone audio; the
WCD headphone path's WRITE_DONE (payload 32) is accepted as well. Flashed and
in daily use since 2026-11-02.

The fix keeps the NULL-payload and bounds intent but only requires the bytes
the handler dereferences: `buf_addr_msw` for READ_DONE and `status` for
WRITE_DONE, via `offsetofend()`. An equivalent fix was made independently for
the nx809j in Reixo0/linux fcabe5fd25c7 ("accept read-done replies without
metadata").

Signed-off-by: John Stockdale <jstockdale@gmail.com>

### Issue text (superseded with the PR body above — the READ_DONE fix is upstream, and the linked patch file has carried only the WRITE_DONE hunk since the 2026-11-03 pin bump)

Title: q6apm: READ_DONE/WRITE_DONE payload-size checks from 7c8cc30d7fc4 drop
every capture completion on iceland (mic capture dead, hw_ptr frozen)

Body: the PR body above, plus "Patch attached / available at
github.com/jstockdale/ubuntu-oneplus-pad-4/blob/main/kernel/patches/0028-q6apm-accept-dsp-read-write-done-payload-size.patch".

## Asks to other projects

### mzakamin-hub/iceland-mainline — please state a license

Their repository declares no license. We carry, with attribution, their
Pad 4 topology overlay (under the Linaro BSD-3-Clause headers it keeps),
their UCM2 profile (adapted) and their adaptation of tb323fu-linux's
PipeWire chain. Their kernel patches are GPL-2.0 like any kernel change
and carry their sign-off, so those are fine. Draft issue text:

> Title: Could you add a LICENSE to iceland-mainline?
>
> Hi mzak — the Ubuntu port of the Pad 4
> (github.com/jstockdale/ubuntu-oneplus-pad-4) adapts a few of your
> userspace files (the AudioReach topology overlay, the UCM2 profile and
> your version of the tb323fu PipeWire speaker chain), with attribution in
> every file. Your repository has no LICENSE file, so strictly those
> pieces are "all rights reserved" and nobody can redistribute them. Would
> you consider adding one? BSD-3-Clause would match the Linaro topology
> sources you build on, MIT would match tb323fu-linux, and either is
> compatible with how the Ubuntu port (BSD-3-Clause) and Fedora packaging
> use them. Thank you for the port — the TDM speaker chain and the touch
> fixes saved weeks.

Status: not yet sent (the port maintainer's GitHub account is needed).
Note (2026-11-02 review): several of their files do carry SPDX headers
(iceland-bdaddr, iceland-provision, iceland-thermal: GPL-2.0-or-later);
anything adopted from those keeps that license per file — the request is
about the repository default and the header-less userspace files.

### libwacom — please accept the SPI bus

libwacom (2.18 on Ubuntu 26.04) identifies a tablet from the udev PRODUCT
property and accepts only bus 0, 3 (USB), 5 (Bluetooth) and 0x18 (I2C) in
`get_bus_vid_pid()` (libwacom.c). The Pad 4's Novatek NT36536 is an SPI
device (bus 0x1c), so even with 0063's vendor 0x0603 / product 0x6536 and a
parent device for the pen it was "a tablet but not supported by libwacom"
and GNOME's Graphics Tablets panel said "No tablet detected". We work
around it with 74-iceland-pen.rules, which presents the two input devices
as I2C for matching only (PRODUCT=18/603/6536/0, ID_BUS=i2c), and
/etc/libwacom/oneplus-pad4.tablet (DeviceMatch=i2c|0603|6536, integrated
display, @generic-no-eraser styli); `libwacom-list-local-devices` answers
"OnePlus Pad 4" and the panel went live on 2026-11-03 (device package
0.2.29). Draft issue text:

> Title: Accept SPI-attached tablets (BUS_SPI, 0x1c) in get_bus_vid_pid()
>
> Hi — integrated tablets on recent Qualcomm devices hang off SPI: the
> OnePlus Pad 4's Novatek NT36536 (vendor 0x0603 / product 0x6536) reports
> a pen with pressure, tilt and a barrel button over a 274×194 mm surface,
> and libinput already treats it as a tablet. libwacom only accepts bus
> 0/3/5/0x18 when it reads PRODUCT, so the device is rejected whatever the
> tablet file says. Would you accept an `spi` DeviceMatch bus (BUS_SPI =
> 0x1c) next to `i2c`? We can send the patch together with the Pad 4's
> tablet file; until then we masquerade the devices as I2C with a udev
> rule, which is what the matching needs anyway.

Status: not yet sent (the port maintainer's GitHub account is needed); the
tablet file and the udev rule ship in ubuntu-iceland-device 0.2.29.
