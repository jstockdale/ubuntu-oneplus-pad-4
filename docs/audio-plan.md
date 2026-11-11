# Audio bring-up plan (C4): the AudioReach topology, TDM speakers, six smart amps

> **Corrections from the 2026-11-02 readiness review:**
> - §2.2's table marks Fedora 0186/0187/0188/0192 (MBHC robustness) as
>   "no (headset phase)": all four are already in the Perpetua pin
>   (a715d03b1e0f, 7f6a6dfa20b1, bdb9dab399d7, e2044466fbae), as is
>   f33c93c8b81f; the headset kernel backlog is Fedora's unpublished q90w2
>   set (MG2_MISC switch register, class-H IQ, codec version after
>   SoundWire attach, bandgap fine adjust), fetched only if a real headset
>   fails to detect.
> - 0059 is marked "partial": lpass-tx-macro writes ADPT_CTRL=0 at decimator
>   POST_PMU (Perpetua f690330c9187) and the live regmap shows DEC0/DEC1 at
>   0x00 — complete. Mic noise floor measured 2026-11-02: 1 s-window median
>   −61.4/−60.7 dBFS (min −63.2/−61.9) vs Fedora's −64 — parity.
> - The wired-headphone "4 periods then EIO" is starvation with no jack
>   detected (common.c ties the HPH DAPM pins to the jack), not a bug; the
>   Pad 4 has no 3.5 mm jack, the path needs a USB-C analog headset. Neither
>   our UCM nor Fedora's public one has a Headphones device; alsa-ucm-conf
>   ships codecs/wcd939x/Headphone*Seq.conf to build one from.
> - Open question 5 (which USB-C analog headset) is still open; it is now
>   the only blocker for the headphone rung.
> - BT: the controller broadcasts the board file's placeholder
>   AD:5A:00:00:00:25; persist has no bluetooth directory on this unit.
>   [superseded 2026-11-02: the stock address was later found in the
>   capture's log store and installed device-locally — bringup-plan.md A.1]
>   libspa-0.2-bluetooth is not installed (A2DP/HFP need it).
>
> **Status 2026-11-03 (interim checkpoint; the plan below is history — read docs/porting-log.md from "2026-11-01 (later night) — C4 opens" to "2026-11-02 — A7 PASSED" for the ladder, then the 2026-11-02/03 audio entries):**
> - A0–A7 are complete (A7 PASSED 2026-11-02): the topology ships at the stock ceiling (VOL_CTRL_MAX 8192, d8f4b5f3…) behind the PipeWire protection chain (0.2.18); speakers ✅ and microphones ✅ in hardware-status.md. §4's rungs landed as kernel/patches/0011–0024 (A2: their 0041/0042/0045/0048/0044/0049/0046/0047/0104/0290/0051 + DT 0038/0043/0050 — 14 patches, not 15: 0059 was already complete in Perpetua, POST_PMU write included), 0025/0026 (A8's 0109 and 0131, built into #36), and two fixes the plan did not foresee, both ours: 0027 (revert of Perpetua aad249d15433, the tx-macro capture mutes that kept the analog capture chain dark) and 0028 (q6apm dropped every DSP capture completion as "too short", 56 vs 60 bytes; the READ_DONE half is upstream as 9ba37ef1db70 and was dropped at the pin bump, the WRITE_DONE half is still carried). Fedora 0130 is a no-op here (the board file already redefines adspslpi_mem at 0x5000000; 0029 withdrawn 2026-11-02); 0184/0194/0201 not adopted.
> - Pin bump 2026-11-03 (build #45, flashed): every "our tree"/"@7c98a10e" citation below is against the old pin; the pin is b7d639cfb282. 0020 (= their 0290, the middle amps' gain/boost) was retired because Perpetua's TFA9865 driver now puts the middle pair in stock's playing state by itself (5f:00e0, 76:d700 read back on #45); the I2C bus numbers changed with the pin (middle amps 3-0037/7-0037). Series: 0001–0063 less 0020 (62 files).
> - Landed since the ladder: the processed microphone (0.2.26 — stock's 14 dB recorder gain lives in its DSP; WebRTC AEC + gain control, then +14 dB under a limiter, as the Fedora port does it; default input "Internal microphones (voice processing)", raw selectable); the clock-domain fix for the crackle (0.2.27 — capture clock.name, sink priority.driver 3000, min-quantum 2048; two DSP-timed PCMs were being hard-resynced); four boot outages, each root-caused with a package fix: the userspace pd-mapper race (0.2.20), WirePlumber's second card object from the compress node (0.2.23, 52-iceland-compress.conf), four chain modules not autoloaded on one boot (0.2.26, modules-load.d + iceland-audio-check), and the card registering during WirePlumber's first pass so its UCM profile never attaches (repeats on every boot of #45; the 0.2.29 guard restarts WirePlumber once and logs it, 0.2.30 scopes it to the owner's session) — Q7's ordering worry came true on WirePlumber's side, not alsactl's.
> - Still open: wired headphones (Q5 — a USB-C analog headset is the only blocker; the Headphones UCM device still to be written), BT A2DP (libspa-0.2-bluetooth), Q1 (phonewave's 11b78ff1… differs from both our builds, f9bfb173…/d8f4b5f3…), the loudness comparison against stock. The Goodix SpeakerBoost DSP engine is a committed phase since 2026-11-04 (owner's decision: a full implementation of the sensor and SpeakerBoost path after the charging sprint) — §7, rungs SB0–SB7, after sensors S2/S3, which bring up the FastRPC daemon it needs; the research behind it (one agent, 2026-11-04) is under /srv/ubuntu-iceland/build/audio-work/ (never committed). Upstream candidates not yet filed (docs/upstreaming.md): 0028's WRITE_DONE half, PipeWire's alsa-udev card object for comprC* nodes, WirePlumber's first-pass UCM attach.

Date: 2026-11-01 (research night; flights when C4 opens). Companion to
docs/porting-log.md (:981-986, the C4 doorbell) and docs/firmware-manifest.md
("Audio: LPASS topology + UCM2 profiles — C4").

Problem: the audio module stack coldplugs cleanly (the 2026-10-31 parade walked
it end to end, porting-log :640-650), the ADSP is up (battmgr lives on it), the
sound card driver binds — and the card fails to instantiate with **-2** because
q6apm requests a topology file that exists nowhere in our firmware set:
`qcom/kaanapali/OnePlus-Pad4-tplg.bin`. This plan answers where that file comes
from, what else is missing behind it, and how to fly the fix without cooking
six speaker voice coils.

File:line references: ours against `/srv/ubuntu-iceland/linux-perpetua` at
`7c98a10e6bb7` (perpetua/v7.3 — the pin when this was written; since 2026-11-03 the checkout and the build worktree are at b7d639cfb282, so these line numbers are historical) and
`/srv/ubuntu-iceland/build/linux-iceland/.config`; theirs against fresh clones
in the session scratchpad (`scratchpad/repos/`):

- `github.com/mzakamin-hub/iceland-linux` @ `c060e3b` (queue **q90x**, base
  v7.3-rc7 `24a19b953e2a` per kernel.pin)
- `github.com/mzakamin-hub/iceland-mainline` @ `a7aab9f` (userspace; audio/ dir)
- `github.com/mzakamin-hub/iceland-firmware` @ `6fdbbe3` (11.A.38-6)
- `github.com/denialwm/phonewave` @ `b54e378` (Arch runtime on the denialwm
  devicesN kernels — our kernel's own lineage)

Everything marked **[verified]** was read from the named file tonight;
**[inferred]** is reasoned, not observed.

---

## Safety rails (verbatim, non-negotiable)

- **RAM boots only** — every flight is `fastboot boot` of a diag/bundle image.
- **Nothing flashed. No vbmeta / dtbo / vendor_boot / GPT writes. No
  `fastboot set_active`. No EDL. Ever.**
- **Single variable per flight.**
- **Diagnostic kernels build no modules** — the audio stack is entirely `=m`,
  so every kernel rung here is a *bundle* flight: `make modules` + hand-install
  into the running rootfs with a matching release string, DT changes ride the
  RAM-booted image.

Audio-specific rails (hard rules of this plan, §5 has the reasoning):

- **A1. No TFA9865 register is ever written above its stock-container value.**
  The only register sources allowed are our own extracted
  `odm:/firmware/tfa98xx.cnt` (sha256 `9ef2463d…`, Appendix B) and the Fedora
  patches that transcribe it (0046/0104/0290). Nothing hand-tuned upward.
- **A2. Three gain ceilings are in force before anything audible**: topology
  `VOL_CTRL_MAX` at **2056 (-12 dB)** for the whole bring-up, the kernel
  volume clamp (their 0051) in the same bundle, and the UCM pin. The raise to
  8192 (0 dB = stock's own stream ceiling) is the **last** rung, only after the
  PipeWire limiter chain is proven to be the default sink.
- **A3. First sound is one second, -30 dBFS, 440 Hz, speakers only, hand on
  the chassis.** No `speaker-test`, no full-scale content, no music before A7.
- **A4. Stop conditions**: audible distortion or clicks, any amp whose
  MANSTATE won't reach operating, repeated MANSCONF self-clears, any warm
  speaker region. Stop, dump the six regmaps, analyze on the host.
- **A5. Wipe `/var/lib/alsa/asound.state` after every topology change** and
  never leave BE routes enabled unattended — a stale saved state routing a
  front end into a graph the ADSP can't open kills card startup for every
  stream (Fedora's pc-026 S12 lesson, §2.4).
- **A6. The stock ADSP image is never modified**; we fly the same
  `adsp.mbn` we already ship (byte-identical to the Fedora port's, §1.5).
- **A7. The protection engine is never instantiated open-loop** (added
  2026-11-04 with §7): the SpeakerBoost rx module runs only with its full
  calibration blob, enable set, the per-unit Re25 injected and the sense (tx)
  graph started and linked — without the IV path it logs "RX process without
  IV" and keeps applying its gains while protecting nothing. The sense capture
  front end is held open whenever the speaker sink is active, the PipeWire
  limiter never leaves, and a flat R0 under load means open-loop: stop.

---

## 1. Current evidence on our build

### 1.1 The fail mode **[verified]**

`audioreach_tplg_init()` builds the name from the card:
`"qcom/%s/%s-tplg.bin"` ← `card->driver_name` + `card->name`
(sound/soc/qcom/qdsp6/topology.c:1415-1443; the dev_err at :1431 is the
observed line, `ret` -2 = request_firmware ENOENT). Driver name is
`"kaanapali"` (sc8280xp.c:532-533, matched via `qcom,kaanapali-sndcard` at
:641), card name is the DT `model = "OnePlus-Pad4"` (dts:250) →
**`qcom/kaanapali/OnePlus-Pad4-tplg.bin`**. It is requested by the q6apm
*component* probe (q6apm.c:907), so the card fails before any FE PCM exists:
exactly the porting-log :981-986 symptom. In the AudioReach design the
topology is not calibration garnish — it *defines* the front-end PCMs and the
DSP graphs; no topology, no card.

### 1.2 What the DT declares **[verified]**

`arch/arm64/boot/dts/qcom/kaanapali-oneplus-iceland.dts`:

- Sound card (:245-308): `compatible = "qcom,kaanapali-sndcard",
  "qcom,sm8450-sndcard"`, `pinctrl-0 = <&i2s0_default>` (:247; TLMM gpio122+
  `i2s0_*` functions, :1418+), `model = "OnePlus-Pad4"`, audio-routing for
  HPH + AMIC1/AMIC5 + three TX SWR inputs.
- Three BE links: **`primary-i2s-dai-link` on `PRIMARY_MI2S_RX` feeding all
  six amps** (:259-275) — this is the pre-Fedora-0038 state and is wrong, see
  §2.3 —, WCD playback on `RX_CODEC_DMA_RX_0` (:277-291), WCD capture on
  `TX_CODEC_DMA_TX_3` (:293-307).
- **Six Goodix TFA9865 smart amps**, compatible `goodix,tfa9865-iceland`,
  three per bus (i2c0 = left side :913-942, i2c22 = right side :950-978),
  addresses 0x34/0x36/0x37 each, per-amp reset GPIOs (Appendix A), vddio from
  `vreg_l15b_1p8`, `tfa,devindex` 0-5, prefixes TopLeft/BottomLeft/MiddleLeft/
  TopRight/BottomRight/MiddleRight. Note at :916: downstream swapped the TL
  reset between the buses; our DT already carries the corrected wiring.
- **WCD9395** (`wcd939x`, :321-347): reset tlmm161, micbias set, MBHC
  thresholds, rx/tx SoundWire devices (`wcd_rx` codec@0,4 :1304, `wcd_tx`
  codec@0,3 :1324), plus `wcd_usbss` type-C mux for the analog headset path
  (:984-1006).
- ADSP remoteproc enabled with our firmware names (:1257-1262). dtsi:
  GPR node `qcom,intents = <512 20>` (kaanapali.dtsi:3297-3301), ADSP region
  0x4c00000 (:511-513) — the intents differ from Fedora (their 1024 bytes adopted as our 0026); the region does not: the board file deletes and redefines adspslpi_mem at 0x5000000 (dts:21, :223), so Fedora's 0130 is a no-op here [corrected 2026-11-02, porting-log "0029 was a no-op"].

### 1.3 Driver state in our tree **[verified]**

- `sound/soc/codecs/tfa9865.c` (map220v, 587 lines): a **register-table
  bring-up driver**. It identifies the part (TFA9864/9865 N/MN via hidden-key
  unlock), writes fixed "optimal settings", then the per-board iceland tables
  (:103-177) and registers a stereo DAI. **No firmware/container load, no
  calibration, no protection model, no TDM slot programming beyond
  slot-length/sample-size from stream width** (:280-289). The iceland tables
  still program the 2-slot I2S-era frame (`0x20 = 0x0021/0x0001`) — their 0046
  replaces exactly this (§2.3).
- Machine driver `sc8280xp.c`: perpetua already absorbed the infiniti MI2S
  work (`cbe9370819f0` MI2S bclk on kaanapali, `3d56ad997ffe` 32-bit MI2S) and
  has generic TDM hw_params with DT `dai-tdm-slot-*` parsing
  (`a689ee3bad03e`/`8593dc5f052e`; sc8280xp.c:110-151, :306-307). The BE
  fixup still forces 48k/S16/2ch with only an MI2S S32 exception (:230-247) —
  no TDM case.
- `q6apm.c` already sends APM commands from the APM's GPR port
  (`pkt->hdr.src_port = gdev->svc.id`, :33-43, "Some ADSPs answer only the
  port the APM service is registered on") — the infiniti 0111 fix is in.
- audioreach.h knows I2S/CODEC_DMA/DISPLAY_PORT/AUDIO_IF endpoint modules
  (:23-40) — **no classic TDM module**. Default channel maps stop at 4
  channels (audioreach.c:340-354). `q6tdm_ops` has `set_tdm_slot` but no
  `set_channel_map` (q6apm-lpass-dais.c:455-461). q6prm has no TDM bit-clock
  ids (q6prm-clocks.c / q6prm.h).

### 1.4 Kernel config **[verified]** (/srv/ubuntu-iceland/build/linux-iceland/.config)

The config is NOT the gap. Present as `=m`: SND_SOC_QCOM, SND_SOC_QDSP6\*
(APM/PRM/common), SND_SOC_SC8280XP (the machine driver), SND_SOC_TOPOLOGY=y,
SND_SOC_TFA9865, SND_SOC_WCD939X(+\_SDW), SND_SOC_LPASS\_{RX,TX,VA,WSA}\_MACRO,
SOUNDWIRE_QCOM, PINCTRL_SM8650_LPASS_LPI, QRTR; `CONFIG_QCOM_APR=y` (carries
GPR). Matches Fedora's intent (their configs force only
`CONFIG_SND_SOC_TFA9865=m` on top of defaults, iceland-linux
configs/required.config:14). The whole set is in the diag-flight blacklist
(scripts/make-diag-bootimg.sh:123), so flights can hand-load it in order.

### 1.5 Stock artifacts on disk **[verified]**

- ACDB (the values the topology must reproduce):
  `stock/vendor-extracted/etc/acdbdata/canoe_mtp/MTP_acdb_cal.acdb` + `.qwsp`
  (canoe = the kaanapali board family; our dtbo names the board
  "Canoe MTP,iceland").
- Amp container: `odm.img:/firmware/tfa98xx.cnt`, extracted tonight to the
  session scratchpad via `dump.erofs --cat` — 3702 bytes, sha256
  `9ef2463d519688f3fbc85050cceb8c0e04d1e4fd100a455abb329c6223d8da2d`,
  PM3 container, OPPO/TFA, **6 devices, "TFA9865MN1A3_dummy.patch"** — i.e.
  register profiles only, no DSP blob. This is the provenance source for every
  amp register the port writes, and the proof the TFA9865 here is a DSP-less
  part (§5.1).
- The engine itself **[verified 2026-11-04, §7]**: stock's protection is two
  Goodix CAPI-v3 modules the ADSP loads *dynamically* into its audio PD —
  `odm:/lib/rfsa/adsp/libtfadsp_rx_6pa_sb7_0.so` (module 0x1700B911,
  SpeakerBoost 7.0 for six PAs) and `libtfadsp_tx_6pa_sb7_0.so` (0x1700B912,
  the V/I sense half) — registered with the AMDB from the OPLUS ACDB's MODM
  chunk (`odm:/etc/acdbdata/acdb_cal.acdb`), hash-allowlisted inside the very
  `adsp.mbn` below, fetched at the first GRAPH_OPEN through the audio PD's
  FastRPC file listener. Not in the amps, not static in the ADSP image. The
  per-unit Re25/F0 live in persist (`/media/tfa_cali*.bin`). All three stay
  device-local (Appendix B).
- Our shipped `adsp.mbn` (sha `781512db…`) is **byte-identical to the Fedora
  port's** (iceland-firmware MANIFEST.tsv, same hash, source
  `modem_a:/image/adsp.mdt` squashed) — their topology ran against exactly our
  ADSP build, so their module-ID/behavior findings transfer 1:1. `adsp_dtb.mbn`
  matches too (`09e35c42…`), on all three ports (phonewave verifies the same
  hash in pad4-audio-init.rs).

---

## 2. What the Fedora port does, file by file

### 2.1 The topology answer **[verified]**

**`OnePlus-Pad4-tplg.bin` is not shipped, not extracted — it is BUILT at
package build time** from BSD-3-Clause sources:

> iceland-device.spec:437-440 — "the Pad 4 AudioReach topology: upstream m4 +
> our overlay (TDM speakers, capped stream gain)":
> `cp -a audio/topology/. audioreach-topology/` then
> `m4 -I . OnePlus-Pad4.m4 > OnePlus-Pad4.conf && alsatplg -c OnePlus-Pad4.conf -o OnePlus-Pad4-tplg.bin`
> followed by the build gate `grep -q 'max "8192"' …OnePlus-Pad4.conf`.

- Upstream base: **`github.com/linux-msm/audioreach-topology` pinned at
  `993a17d`** (spec:80-81, Source20; verified on GitHub: merge "glymur: Add
  Asus Zenbook A14", full hash `993a17dcb672357998a463a73f120064d6c74f4f`).
  BSD-3-Clause, Copyright Linaro 2021-2024; the same project linux-firmware
  builds its shipped `*-tplg.bin` from for x1e80100/sm8550 boards
  (WHENCE: "Redistributable", LICENCE.linaro). No kaanapali board upstream yet.
- Their overlay: `iceland-mainline/audio/topology/OnePlus-Pad4.m4` plus six
  overlay modules under `audio/topology/audioreach/`:
  `module_tdm.m4`, `module_vol_ctrl_capped.m4`, `module_audio_if.m4`,
  `subgraph-device-tdm-playback.m4`, `subgraph-stream-vol-playback-capped.m4`,
  `subgraph-compress-stream-vol-playback-capped.m4`, `tokens.m4`.
- Installed to `/usr/lib/firmware/qcom/kaanapali/OnePlus-Pad4-tplg.bin`
  (spec:470, %files :890).

Topology content (OnePlus-Pad4.m4) **[verified]**:

- FEs: MultiMedia1/2 PCM playback + MultiMedia5 compress (all through the
  **capped** stream-volume subgraph), MultiMedia3/4 capture, MultiMedia6 → DP.
- BEs: `PRIMARY_TDM_RX_0` (speakers), `RX_CODEC_DMA_RX_0` (WCD playback),
  `TX_CODEC_DMA_TX_3` (WCD capture), `VA_CODEC_DMA_TX_0`,
  `WSA_CODEC_DMA_RX_0` (inherited, unused on this board), `DISPLAY_PORT_RX_0`.
- The speaker device subgraph is **[MFC] → [LOG] → [classic TDM SINK]**
  (subgraph-device-tdm-playback.m4). The MFC converts 2ch/16-bit stream to the
  8ch/32-bit endpoint; "Without it the sink consumed the 2-ch/16-bit stream as
  8-ch/32-bit frames — 8x faster than real time, and nothing audible"
  (their pc-026 S13; iceland-mainline commit `f64673c`).
- TDM endpoint values, "every value below is the stock ACDB's for this
  endpoint": 8 slots × 32 bit, 48 kHz, internal (LPASS) sync source, data-out
  enable, slot mask 0xff, long sync mode, no inversion, 1-cycle data delay.
- `VOL_CTRL_MAX = 8192` (Q13 linear, 8192 = 0 dB = stock's PAL stream
  ceiling; raised 11 Oct 2026 from the **-12 dB bring-up placeholder 2056**
  once the PipeWire chain existed — the history is in the m4 header comment).

### 2.2 Their kernel patch chain **[verified]**, with our status

PORT-LOG.md "The speaker chain (0038-0050)" documents it link by link; the
patch files confirm. Status = content-checked against our pin tonight.

| Patch (iceland-linux) | What it does | In perpetua @7c98a10e? |
|---|---|---|
| 0002-iceland/0014 TFA9865 driver | base register-table driver | **yes** (our tfa9865.c, same lineage) |
| 0015 sound nodes | card + amps + wcd DT (MI2S era) | **yes** (our :245-308 is this state) |
| 0038 speakers on the primary TDM port | BE link → `PRIMARY_TDM_RX_0`, `dai-tdm-slot-num 8 / width 32 / masks 0xff`; "the mainline DT used Primary MI2S, which the amplifiers never sync to" | **no** |
| 0041 audioreach classic TDM endpoint | adds `MODULE_ID_TDM_SINK/SOURCE` 0x0700100E/F + `PARAM_ID_TDM_INTF_CFG` 0x0800101B; **the stock ADSP has no Audio-IF (QAIF) module** — an AUDIO_IF topology fails `APM_CMD_GRAPH_OPEN` with AR_EFAILED; also surfaces GRAPH_OPEN failures | **no** (audioreach.h:23-40) |
| 0042 q6prm TDM bit clocks | clock ids 0x200-0x209 + table entries | **no** |
| 0043 DT: vote the primary TDM bclk | `q6apmbedai` dai@18 subnode, `clocks = <&q6prmcc LPASS_CLK_ID_PRI_TDM_IBIT …>`, "bclk"; machine driver sets 8×32×48k = 12.288 MHz | **no** |
| 0044 sc8280xp TDM BEs at 32 bit / 8 ch | BE fixup case `PRIMARY_TDM_RX_0…`: S32_LE, channels 8; FEs stay S16 stereo, DSP widens | **no** (our fixup :230-247 lacks it) |
| 0045 default 6/8-channel maps | audioreach_set_default_channel_mapping | **no** (ours stops at 4, audioreach.c:340-354) |
| 0046 tfa9865 stock TDM setup | per-amp `0x20=0x6f91` + slot regs 0x21/0x22 from the stock container (values in Appendix A); old tables were the silent "clock out of range, manager state 1" cause | **no** |
| 0047 tfa9865 MANSCONF after every power-up | manager waits in state 1 until MANSCONF; chip self-clears it on frame mismatch | **no** |
| 0048 TDM ports accept a channel map | `set_channel_map` on q6tdm_ops | **no** (:455-461) |
| 0049 spread stereo over the six amps | `oneplus,iceland-sndcard` card data; prepare() sets channel map **FL FR FL FR FL FR FL FR**; left = slots 0/2/4 (i2c0), right = 1/3/5 (i2c22); with the default map only slots 0/1 played — four amps silent | **no** |
| 0050 DT: use the Pad 4 card | compatible → `"oneplus,iceland-sndcard","qcom,kaanapali-sndcard","qcom,sm8450-sndcard"` | **no** |
| 0051 volume control within the topology max | clamp writes (EINVAL above max) AND clamp the power-up/default gain — unity default would bypass a lower cap | **no** |
| 0104 charge-pump divider + sense map from stock | 0x62 low nibble 4, 0x68=0x0914 | **no** |
| 0290 middle amps' gain/boost from stock | 0x37 pair: 0x5f atten 5, 0x76 boost 0xf0 ("nothing is raised past stock") | **no** |
| 0052 WCD939x TX gain scale 1.5 dB/step | measured on the Pad 4 | **yes** (wcd939x.c:221) |
| 0059 tx-macro: disable decimator ADPT block | noise floor -47 → -64 dBFS on this device | **partial** (regmap defaults only, no power-up write; lpass-tx-macro.c:191,441-448) |
| 0184 soundwire port-count log fix | cosmetic (two bogus errors/boot) | **no** |
| 0186/0187/0188/0192 wcd/MBHC fixes | headset-jack robustness | **no** (headset phase) |
| 0194 ADSP remote-heap no-map | fastrpc-vs-CMA; relevant once linux-next `9981fbe599e8` lands | **no** |
| 0201 q6apm: clear g_apm on removal | UAF on unbind (Qualcomm patch) | **no** |
| 0001-infiniti/0109 apr: register GPR callback before probing | q6apm's probe-time sync command response was dropped → +5 s boot | **no** at the pin (apr.c:382-391 sets callback after probe) — adopted as our 0025 on 2026-11-02 (kernel #36) |
| 0110 q6apm-dai S32_LE | FE formats | superseded (our q6apm-dai-driver.c; FEs stay S16 anyway) |
| 0111 send commands from the APM's GPR service | kaanapali ADSP answers only the registered port | **yes** (q6apm.c:33-43) |
| 0112/0113 MI2S bclk + 32-bit MI2S | infiniti speakers (TFA9866/MI2S) | **yes** (`cbe9370819f0`, `3d56ad997ffe`) |
| 0130 ADSP reserved memory 0x5000000 | "the signed ADSP image spans 0x5000000" | **n/a** — the board file already reserves 0x5000000 at adspslpi@a1400000 (dts:21/:223 override the dtsi's 0x4c00000), the DTB is identical with and without the patch; adopted as 0029 and withdrawn the same day, 2026-11-02 |
| 0131 1024-byte GPR intent | "some ADSP responses exceed 512 bytes" | **no** at the pin (ours `<512 20>`) — adopted as our 0026 on 2026-11-02 (kernel #36) |

### 2.3 UCM2 **[verified]** (iceland-mainline/audio/ucm/OnePlus-Pad4/)

Installed as `/usr/share/alsa/ucm2/Qualcomm/kaanapali/OnePlus-Pad4/
{OnePlus-Pad4.conf,HiFi.conf}` with symlink
`ucm2/conf.d/kaanapali/oneplus-OnePlusPad4.conf` (spec:471-474). Card id
"OnePlusPad4", long name "oneplus-OnePlusPad4".

- **FixedBootSequence** (run by alsactl before WirePlumber sees the card):
  turns the speaker and mic BE routes on — WirePlumber's ACP must be able to
  *open* the DPCM front ends or it drops the whole HiFi profile to Dummy
  Output (their pc-026 S10); sets the stream gain to **2056** so raw ALSA
  users get the cap too; and forces `RX_CODEC_DMA_RX_0 / WSA_CODEC_DMA_RX_0
  Audio Mixer MultiMedia1` **off** — a saved asound.state once routed MM1 into
  graphs the ADSP cannot open (`graph 113, AR_ENOTEXIST`) and every MM1
  prepare failed (pc-026 S12). That hazard is our rail A5.
- **HiFi.conf**: Speaker device pins
  `cset "name='stream0.vol_ctrl0 MultiMedia1 Playback Volu' 8192"` (control
  name truncated by ALSA; 8192 = the topology cap), `PlaybackPCM hw:…,0`;
  deliberately **no PlaybackMixerElem** — the control's dB metadata is wrong
  (1 dB/step), so PipeWire keeps a software volume on top of the pinned DSP
  gain. phonewave reaches the same end differently:
  `api.alsa.soft-mixer = true` on the card
  (devices/iceland/rootfs/etc/wireplumber/wireplumber.conf.d/51-pad4-audio.conf).
  Mic device: AMIC1 (bottom) → ADC1 → SWR_MIC0/DEC0, AMIC5 (back) → ADC2 →
  SWR_MIC1/DEC1, `ADC1/2 Volume 14` (stock's recorder path; 0 is mute on this
  TLV), `TX_DEC0/1 Volume 84` (stock's 0 dB; their 98-experiment clipped the
  echo path — comments carry the full story), `CapturePCM hw:…,2`.

### 2.4 Speaker protection: a userspace chain **[verified]**

`packaging/iceland-device/files/62-iceland-speakers.conf` (adapted from
tb323fu-linux, MIT): PipeWire filter-chain sink "Speakers" in front of the UCM
sink `alsa_output.platform-sound.HiFi__Speaker__sink` —
**high-pass 150 Hz (4th order)** → stock-tone EQ (cuts only, fitted to a
LineageOS-with-vendor-DSP sweep reference) → **SC4 compressor** (2.5:1 over
-24 dBFS, +9 dB make-up) → **fast look-ahead limiter at -1 dBFS** (LADSPA
`sc4_1882` + `fast_lookahead_limiter_1913`, Fedora pkg ladspa-swh-plugins ≈
Ubuntu `swh-plugins` 0.4.17, universe). Fail-safe `ifexists nofail`; the raw
ALSA sink stays visible as "Speakers (raw, unprotected)" demoted by
`62-iceland-speaker-raw.conf`; `iceland-speaker-default` (systemd user side)
makes the filtered sink the default. The governing rule, written into the
file: **"never LOUDER than stock's measured loudness"** — every DSP/amp stage
stays at stock, the chain only shapes and limits, make-up gain is capped by
the measured gap to stock.

So the protection path on this port is **userspace (PipeWire), with kernel
backstops** (topology cap + 0051 clamp + stock amp registers). There is no
kernel or ADSP excursion model — see §5.1. Stock's engine, and the committed
plan to run it on our ADSP behind this chain, is §7 (2026-11-04).

### 2.5 Proof of life + sequencing **[verified]**

iceland-mainline history: `e117ce5` "the speakers play: classic TDM sink, PRM
bit clock, stock endpoint format" → `d558c01` "UCM profile …; PipeWire drives
the speakers and the mics" → `3a3406e` "cap the speaker gain (kernel +
topology + UCM)" → `7afe472` (S12 stray-route fix) → `f64673c` (MFC) →
`3cf084f`/`39c1cd6` (mic gains at stock; "microphone fixed"). PORT-LOG:
area-audio-1, 2026-09-29 — "all six amplifiers engage on stereo, each side
exactly its three". phonewave gates audio in production the same way we will:
`pad4-audio-init` hash-verifies adsp + **its own shipped
OnePlus-Pad4-tplg.bin** (sha `11b78ff1…` — provenance unknown, open question
Q1), modprobes snd-q6apm/q6apm-dai/q6apm-lpass-dais/q6prm-clocks/
snd-soc-sc8280xp, then polls `/proc/asound/cards` for "OnePlus-Pad4" with a
30 s deadline (tools/pad4-audio-init.rs).

---

## 3. Gap analysis, ours vs theirs

| Layer | Theirs | Ours today | Gap |
|---|---|---|---|
| Topology binary | built from linux-msm/audioreach-topology@993a17d + overlay, installed under qcom/kaanapali/ | **absent** (the -2) | A0/A1 |
| Kernel: TDM endpoint module, PRM TDM clocks, BE fixup, 6/8 chmaps, TDM set_channel_map, Pad4 card+chmap spread, GRAPH_OPEN reporting | 0041/0042/0044/0045/0048/0049 | all missing | A2 |
| Kernel: TFA9865 TDM regs, MANSCONF, charge pump/sense, middle amps | 0046/0047/0104/0290 | missing (our tables are the silent I2S-era set) | A2 |
| Kernel: volume clamp | 0051 | missing | A2 (safety-relevant) |
| DT: TDM BE link + slots, bclk vote, card compatible | 0038/0043/0050 | MI2S link, no vote, kaanapali compatible | A2 |
| Kernel: GPR plumbing | 0109 callback order, 0111 src_port, 0131 intents 1024, 0130 adsp mem | 0111 **in**; 0109/0131 adopted as 0025/0026 (2026-11-02); 0130 a no-op here (the board file already reserves 0x5000000) | A8 parity batch (not gating: our ADSP boots and q6apm reaches the tplg request) |
| Mic quality | 0052 gain scale, 0059 ADPT disable | 0052 in; 0059 partial | 0059 rides A2's bundle, gated at A5 |
| Headset jack | 0186-0192 MBHC set + usbss | missing | A8 |
| UCM2 | Qualcomm/kaanapali/OnePlus-Pad4 + conf.d link | none | A4 |
| PipeWire protection chain + default-sink unit + soft volume | 62-iceland-speakers.conf etc. | none (rootfs doesn't even have pipewire yet — 354-package base) | A6 |
| Housekeeping | 0184 swr log, 0194 heap no-map, 0201 g_apm | missing | A8 |
| Config | required.config TFA9865=m | **parity** (§1.4) | none |
| ADSP firmware | stock 11.A.38 adsp.mbn `781512db…` | **identical bytes** | none |

---

## 4. The ladder — one flight per rung, every rung with a gate

Patch numbering: ours continue at `kernel/patches/0011-…`. Kernel rungs are
bundle flights (rail: diag kernels build no modules): build via
`scripts/build-mainline-kernel.sh` with patches applied, `make modules` +
hand-install to `/lib/modules/$(uname -r)` on the tablet, DTB inside the
RAM-booted image. The audio modules are in the diag blacklist
(make-diag-bootimg.sh:123) so load order is ours on flights.

**A0 — build the topology on the host (no tablet).**
Clone `linux-msm/audioreach-topology`, `git checkout 993a17d`; copy the
mzakamin overlay (`iceland-mainline/audio/topology/`, 8 files, Appendix B)
on top; **set `VOL_CTRL_MAX` to `2056`** in OnePlus-Pad4.m4 (their own
bring-up placeholder; the 8192 raise is A7);
`m4 -I . OnePlus-Pad4.m4 > OnePlus-Pad4.conf && alsatplg -c OnePlus-Pad4.conf -o OnePlus-Pad4-tplg.bin`
(host has alsatplg 1.2.15/m4 **[verified]**). Bank in
`out/rootfs-overlay/lib/firmware/qcom/kaanapali/` + record sha256, source and
license in firmware-manifest.md (BSD-3-Clause: keep LICENSE text + m4
headers; linux-firmware ships sm8550/x1e80100 equivalents as
"Redistributable, LICENCE.linaro" — precedent for shipping the binary).
*Gate G-A0*: alsatplg exits 0; `grep 'max "2056"' OnePlus-Pad4.conf` hits;
manifest row written. Compare sha against phonewave's `11b78ff1…` (Q1).

**A1 — stage the topology alone (no kernel change, current MI2S DT).**
One variable: the file appears. scp to
`/lib/firmware/qcom/kaanapali/OnePlus-Pad4-tplg.bin`, remove
`/var/lib/alsa/asound.state` (rail A5), reboot the release system (or
re-coldplug the audio set on a diag boot).
*Gate G-A1*: dmesg has **no** "tplg firmware loading … failed -2";
`/proc/asound/cards` lists `OnePlus-Pad4`; `aplay -l` shows the MultiMedia
FE PCMs; `arecord -l` shows capture. Expect dangling-route warnings for
DISPLAY_PORT/WSA widgets (no such BE links in our DT) — record them (Q2).
**No playback this flight** — the MI2S speaker link cannot sync the amps
(their 0038 text) and must not be fed.

**A2 — the TDM speaker chain as one unit (kernel+DT bundle, no sound).**
Adopt, as our 0011-0025 (15 patches) [as flown 2026-11-01: 0011–0024, 14 patches — 0059 was already complete in Perpetua and was skipped; 0020 of the set was retired at the 2026-11-03 pin bump], their 0041, 0042, 0044, 0045, 0046,
0047, 0048, 0049, **0051 (the clamp — same bundle as the first TDM card,
rail A2)**, 0104, 0290, 0059 (capture-only rider, gated at A5), plus DT
0038+0043+0050.
This is one functional variable — "the Fedora TDM speaker chain", flown the
way their port proved it; splitting it yields only guaranteed-silent flights.
Diff our tfa9865.c against their final first (0014+0046+0047+0104+0290) and
transcribe exactly.
*Gate G-A2* (still silent): card instantiates on the TDM DT; dmesg shows six
`Found TFA9865 MN1`; `amixer -c OnePlusPad4 cset name='stream0.vol_ctrl0 MultiMedia1 Playback Volu' 8192`
**fails with EINVAL** (clamp + 2056 cap proven live); all
`… Audio Mixer MultiMedia1` routes read 0.

**A3 — first sound (the guarded flight).**
Preconditions checked on the wire: cap 2056 in `/proc/asound/…` controls,
routes off, hand on chassis. Then:
`amixer -c OnePlusPad4 cset name='PRIMARY_TDM_RX_0 Audio Mixer MultiMedia1' 1`;
generate 1.0 s of -30 dBFS 440 Hz (sox/python, 48 kHz S16 stereo);
`aplay -D plughw:OnePlusPad4,0 tone.wav`; route back off.
*Gate G-A3*: tone audible from **both** sides at low level; during playback
each `/sys/kernel/debug/regmap/{0-0034,0-0036,0-0037,22-0034,22-0036,22-0037}/registers`
reg 0x12 low nibble (MANSTATE) reads operating (9), not 1; no distortion;
chassis cool. Any miss → rail A4 stop. (Regmap reads are plain I2C — safe;
never devmem LPASS MMIO, the TLMM/XPU lesson from wifi-plan generalizes.)
Optional same-flight bonus after the gate passes: per-side check by muting
one `TopLeft/...` route if exposed, else skip.

**A4 — UCM + PipeWire + GNOME.**
Userspace only: extend `packaging/ubuntu-iceland-device` with the two UCM
files (adapted verbatim from theirs; install under
`/usr/share/alsa/ucm2/Qualcomm/kaanapali/OnePlus-Pad4/` + real file in
`ucm2/conf.d/kaanapali/oneplus-OnePlusPad4.conf` — Ubuntu alsa-ucm-conf
1.2.15 supports Syntax 4/FixedBootSequence), a wireplumber drop-in with
`api.alsa.soft-mixer = true` (phonewave precedent, dodges the broken dB
metadata), and deps pipewire/wireplumber/alsa-ucm-conf. Keep the UCM Speaker
pin at **2056** for now (differs from their final 8192 — ours rises at A7).
*Gate G-A4*: `alsaucm -c OnePlusPad4 list _verbs` shows HiFi; `wpctl status`
shows the Speaker sink and Mic source (no "Dummy Output" — if Dummy, check
FixedBootSequence ran: the S10 failure mode); GNOME Settings → Sound test
plays Front Left / Front Right audibly; `pactl list sinks` volume moves are
software-side while the DSP control stays pinned.

**A5 — microphones.**
Already carried: 0052 (in-tree), 0059 (A2 bundle), UCM Mic device (A4).
*Gate G-A5*: `arecord -D hw:OnePlusPad4,2 -f S16_LE -r48000 -c2 -d3 m.wav`
captures speech on both channels (bottom mic ch0, back mic ch1); GNOME input
meter follows; quiet-room noise floor ≈ -60 dBFS or better (their measured
-64 with ADPT off vs -47 without — this validates the 0059 rider).

**A6 — the protection chain.**
Install `swh-plugins`; port `62-iceland-speakers.conf` (+ raw-sink demotion +
default-sink user unit) with `target.object` matching our UCM sink name
(`alsa_output.platform-sound.HiFi__Speaker__sink` — same card/UCM names, so
same string; verify with `pw-cli ls Node | grep alsa_output`). Cap still 2056.
*Gate G-A6*: "Speakers" filter sink exists and is the default; playing the
GNOME sound test shows the chain active (`pw-top` lists the filter-chain
nodes; raw sink demoted); pulling `swh-plugins` out in a bench test only
drops the filtered sink (ifexists/nofail fail-safe works) — then reinstall.

**A7 — raise the ceiling to stock (the last gain change).**
Rebuild the topology with `VOL_CTRL_MAX 8192`, set the UCM Speaker pin to
8192, redeploy both together (they are one variable: "stock ceiling"). Their
build gate becomes ours: `grep 'max "8192"' OnePlus-Pad4.conf`.
*Gate G-A7*: writes above 8192 still EINVAL; an A/B loudness check against a
stock-Android reference recording of the same content is **not louder than
stock** (their owner rule; a phone SPL meter at fixed distance is enough
fidelity); limiter confirmed in-path during the test. This closes C4's core:
PipeWire playback + mic + UCM in GNOME at stock loudness, protected.

**A8 — parity backlog (next kernel refresh, not flights).** [Status 2026-11-03: 0109 and 0131 landed as 0025/0026 (kernel #36, 2026-11-02); 0130 is a no-op on this board (0029 withdrawn); 0186–0192 were already in the pin (corrections block); 0201, 0184, 0194 and the DP audio link remain unadopted; the headset rung waits on a USB-C analog headset.]
0109 (GPR callback before probe: kills a 5 s boot stall), 0131 (1024-byte
GPR intents), 0130 (ADSP region 0x5000000), 0201 (g_apm UAF), 0184 (swr port
log), 0186-0192 + usbss work (USB-C analog headset + MBHC — new gate: plug
detection in GNOME), DP audio when DP lands (their 0134 adds the BE link;
topology MM6 path already carried), 0194 (heap no-map, pre-req for future
fastrpc backports).

---

## 5. Risks and rails

### 5.1 The amps are the one way to break hardware — why and how we don't

**[verified]** The TFA9865 is a DSP-less smart amp: the stock container holds
only register profiles ("dummy" patch entries, §1.5), and stock Android runs
the excursion/thermal protection model **on the ADSP** (the sense-data TDM
return slots the container maps — regs 0x21/0x22 high fields, 0x68 — feed it).
Our mainline graph has **no such module** (until §7's rungs SB0–SB7 bring
stock's own engine up, 2026-11-04 decision); the chip's own last-ditch hardware
protections (OCP/OTP/UVP, clip control) plus the stock boost/attenuation
registers are all that exist below userspace. Therefore:

- The **PipeWire chain is the protection layer**, and the kernel's role is to
  make its bypass harmless: topology cap + 0051 clamp + UCM pin keep even raw
  `aplay` users at or below stock's stream ceiling, and the amp registers
  (0046/0104/0290 = stock container values, rail A1) keep per-amp gain, boost
  and limiter behavior at stock. Stock's own PAL never exceeds unity on a
  stream (their m4 header), so "everything at stock + peaks ≤ -1 dBFS" cannot
  out-drive what Android drives. The ladder keeps -12 dB of margin on top of
  that until the chain is proven (A2→A7 ordering is the rail).
- A **wrong topology** mostly fails safe here (silence: graph rejected, amps
  can't lock) — the dangerous wrong topology is one whose speaker subgraph
  *omits the capped vol_ctrl* or feeds the TDM sink from an uncapped FE.
  Rail: only the two capped stream subgraphs ever route to
  `PRIMARY_TDM_RX_0`; any topology edit re-runs the `grep max` gate.
- **Register-table discipline**: 0290's own commit line is the standard —
  "nothing is raised past stock". Any future tuning (EQ taste etc.) happens in
  the PipeWire chain (cuts and limited make-up), never in amp registers or DSP
  gain.

### 5.2 Everything else

- **Silent-failure debugging order** (from their chain, §2.2): card up but no
  sound → check MANSTATE (amps not locking = TDM frame/regs), then the MFC
  ("8x too fast" = stream format vs endpoint), then routes/chmap (four amps
  silent = default map). Each has a distinct signature; don't shotgun.
- **ADSP interaction**: graph opens can fail (AR_ENOTEXIST/AR_EFAILED) without
  harming the DSP; PDR restarts the audio PD. Battery telemetry shares the
  ADSP — if battmgr ever hiccups during audio flights, land and compare notes
  with the C-phase PM crowd before re-flying. RAM boots make every mistake
  recoverable; nothing here writes flash.
- **asound.state** poisoning (S12): rail A5; also ship the FixedBootSequence
  route-offs exactly as theirs so a stray state can't wedge WirePlumber.
- **GPR intents 512 vs 1024** (their 0131) [adopted as 0026 in kernel #36, 2026-11-02]: if A2/A3 logs show missing GPR
  responses or stalls on big graphs, this is the first suspect — cheap DT
  bump, but it waits for evidence (one variable).
- **Boot-time 5 s stall** (their 0109) [their 0109 is our 0025 since kernel #36, 2026-11-02] will appear once audio coldplugs with
  topology present; cosmetic until A8 — don't mistake it for a hang.
- **Ubuntu packaging drift**: swh-plugins is universe; pin it as a device-deb
  dependency so an image rebuild can't silently drop the limiter (the chain
  fails safe to the raw sink, but then the raw sink is default — exactly the
  state A6 exists to prevent; consider shipping the raw-sink demotion even
  before A6).

---

## 6. Open questions

1. **phonewave's tplg** (`11b78ff1…`, pad4-audio-init.rs): byte-identical to
   an audioreach-topology build with the mzakamin overlay, or a third
   lineage? Compare after A0; if identical, we have triple corroboration for
   the binary. Also: their `adsp-runtime.mbn` (`eb56ce03…`) differs from the
   stock 11.A.38 `adsp.mbn` we and Fedora ship while `adsp_dtb.mbn` matches —
   which OTA is that, and does topology behavior differ on it? (Ask DocLogix.)
2. **DP/WSA dangling widgets at A1**: warnings only, or instantiation
   trouble on our 3-link DT? If trouble: trim MM6/WSA/DP from our m4 build
   (overlay edit, not upstream) or carry their 0134 DP link early.
3. **Does the denialwm devicesN kernel already carry the TDM chain?** [Overtaken 2026-11-01/03: the chain was ported from Fedora's queue as 0011–0024 before any devicesN branch was published; at the b7d639cfb282 pin Perpetua carries only the middle amps' playing state (0020 retired), the rest is still ours to carry.] Our
   perpetua/v7.3 branch does not, but phonewave's working audio implies the
   devicesN branches do. If denialwm publishes them, re-run the §2.2 table
   against that tree before writing our 0011+ series — we may be able to
   cherry-pick from our own lineage instead of porting Fedora's queue.
4. **q90-era audio deltas**: our patch table is q90x (`c060e3b`). Their README
   bumps queues weekly; re-diff `patches/0002-iceland` before A2 lands.
5. **Headset detection scope** (A8): which USB-C analog dongle/headset is the
   MBHC test target, and does the wcd_usbss mux path need the infiniti 0085
   DP-AUX coexistence fix at the same time?
6. **VA macro / DMIC**: topology carries VA_CODEC_DMA_TX_0 but the UCM never
   uses it and the board seems to have only the two AMICs — confirm no DMIC
   exists (schematic/stock mixer paths) and drop the VA subgraph from our
   build if so (smaller graph, fewer dangling widgets).
7. **`alsactl` ordering on Ubuntu** [2026-11-03: the ordering that bit was WirePlumber's, not alsactl's — on every boot of #45 the card completes while WirePlumber's first pass is under way and the HiFi profile never attaches; netted by the 0.2.29 guard (one logged restart, scoped to the owner's session in 0.2.30), a WirePlumber upstream candidate]: Fedora relies on 90-alsa-restore.rules
   running the FixedBootSequence before WirePlumber. Verify the same ordering
   holds with Ubuntu's alsa-utils/udev packaging on our image (else ship a
   small ordered unit).

---

## 7. SpeakerBoost DSP engine (rungs SB0–SB7) — committed 2026-11-04

> **Status 2026-11-10, 16:17 — session 2 flown: SB2b, SB1-K, SB3 all PASS** (porting-log "SpeakerBoost session 2"). The H2 host build is kernel #68 (provisional): #66's series + 0126–0131 (the SB plumbing, with the AMDB success `dev_info`) + 0132 (the reusable 12 MiB ADSP remote heap, VMIDs 0x16/0x25). Its gates passed: `.text` byte-identical to #66's, only init data shifted. **SB2b** (RAM boot of boot-68): the 12 MiB CMA pool exists and is assigned to the ADSP fastrpc node. The audio PD attached with the heap SCM-assigned (ioctl 0, pageslen 1). The ADSP stayed stable 5 min with recovery disabled; battery, sensors and the tone were fine (E11 closed). **SB1-K**: H2's 15 qdsp6 modules on the plain topology. The new symbol is present, and the mixer controls and q6apm boot lines are unchanged; the tone was clean. **SB3**: the tx-stage topology registers tfadsp_tx in-band at card probe (`device25.tfadsp_tx1: module 0x1700b912 registered with the AMDB`, E3), and registration loads nothing (E3b). The die-temperature gate is now the rise from tone onset (≤ 5 °C) plus a 60 °C ceiling, since the die follows the board. Left on the tablet (#67 on boot_b): SB-P, H2's qdsp6 set, the inert SB daemon. **Next:** land 0126–0132 (the owner's go on the numbers); the host work for SB4 (the TX-link DT patch, the `vi-capture` topology stage, E19); then SB4a (the first V/I sense capture, E4) and SB4b (tfadsp_tx in the TX graph, the first Goodix code on the DSP). Open: one APM hang after a logout handover on 2026-11-10 at 10:00. Five later handovers were clean, so no logout during SB flights.
>
> **Status 2026-11-10, 01:34 — session 1 flown: SB-P PASS, SB2a PASS** (porting-log "SpeakerBoost session 1"). Reviewers' fixes (1) and (3) went into the runbooks before flying, and (2) is written into H2's block. **SB-P:** the tablet runs the plain topology f9bfb173 with both UCM pins at 2056 by a local dpkg-divert, while the package still ships 8192. G-P1 as reworded passed. MM2/MM5 read their 8192 unity default above the 2056 max until the widget powers up, when 0021's min() caps the gain at 2056. In G-P2 the six amps reached MANSTATE 9 with MANSCONF set at 27–37 °C; the owner reported every tone clean and the chassis cool, and placed left and right with the Test Speakers panel. Volatile set while playing: 0x15–0x18 and 0xd0. **SB2a:** INIT_CREATE_STATIC "audiopd" returned 0 on /dev/fastrpc-adsp with no heap DT and pageslen 0 (E10 yes, E11 part 1). The 3 MiB heap came from the default CMA (CmaFree −3,056 kB). In five minutes the PD made two calls: remotectl.open, and fopen_with_env for oemconfig.so, which stock does not ship either (E2 at attach). Battery, sensor hub, libssc light and accelerometer, auto-rotation off the dock, the GPR probe and a tone all stayed normal (E12). There was no ADSP or PDR event, and the release at the next reboot logged nothing on the DSP side. Left on the tablet by the owner's choice: SB-P, plus the inert SB daemon at /usr/local/libexec/iceland-sb/ and its empty tree. **Next:** H2, one host build with PLAN §3.2's fresh paths; the numbers follow the camera track's 0125/#67, and H4 (0127's success `dev_info`) and the BSD-3 heap DT patch are folded in. Then session 2: SB2b (the reusable heap; decide the recovery-disable of review-2 R6 first), SB1-K (the whole qdsp6 set, plain topology), SB3 (AMDB registration through the tx topology).
>
> **Status 2026-11-10 (night) — SB0–SB3 prepared on the host, nothing flown.** A read-only pass (Opus, extra effort; four preparers, a synthesis, two adversarial reviews) produced build/audio-work/sb-impl/ (never committed): PLAN.md, FLIGHTS.md (the runbooks), kernel/0125–0130 (the plumbing: private data for any module instance, AMDB_CMD_REGISTER_MODULES at topology load, control links from topology, the parameter control, packet split; compiled), tools/ (acdb-ckv-extract: the 74-parameter CKV blobs cut from the stock ACDB — 16,128 B rx, CKV 0 — device/vendor data under sb-impl/out/, never the repo), topology/ (the speakerboost tplg stages beside the plain one, built and inspected), hexagonrpcd/ (the audio-PD attach: INIT_CREATE_STATIC "audiopd" on /dev/fastrpc-adsp, the module tree layout, a unit and wrapper), and 26 cross-check corrections appended to the READMEs. The interfaces agree on every value that crosses a boundary (module ids 0x1700B911/0x1700B912, instance ids 0x40CC/0x4032, blob header and placement, the AMDB payload, the control-link ports 0x80000000 both ends, the PD attach path, the module files and hashes). **Reviewers' fixes before flying:** (1) the Flight 1 gate as written fails on the correct topology (MultiMedia6 reads 65535 and routes only to DISPLAY_PORT_RX_0) — reword it to MM1/MM2/MM5 at 2056; (2) the host build step must set a fresh KERNEL_WORKTREE, BUNDLE_OUT_DIR and INITRAMFS and free disk first, or the house script force-removes the in-use build worktree; (3) Flight 2's attach gate must read the ioctl's return value (its only success line prints before the ioctl); (4) the DT heap variants (no-map vs reusable) are both refuted as packaged and need one more pass; (5) install the whole qdsp6 module set from one build, never snd-q6apm alone (q6apm-dai embeds a struct 0128 resizes). **What can fly with no new build:** SB-P (the topology cap back to 2056) and SB2a (the audio-PD attach without a heap); after one host build: SB2b (heap DT), SB1-K (0125–0130 with the plain topology), SB3 (AMDB registration through the tx topology). SB0–SB3 never instantiate tfadsp_rx; the hardware risk is the plain path at the −12 dB cap. Sessions: 2 at best, 3 likely, 4–5 at worst to SB3; 9–14 in total to SB7.

Owner's decision 2026-11-04: the port implements stock's speaker-protection
engine in full, after the charging sprint (bringup-plan P and Q) and on top of
the sensors ladder (S1 builds the FastRPC daemon, S2 attaches it, S3 opens the
non-secure node — SB reuses all three). Research: one agent's report, written
2026-11-04 without fan-out, under `/srv/ubuntu-iceland/build/audio-work/`
(`speakerboost-dsp-research.md`, `acdb_walk.py`, the ACDB walk; research
material, never committed). **[verified]** below was read from the stock
extraction or parsed from the ACDB itself; **[unverified]** is named as such.

### 7.1 What stock runs **[verified]**

- Two Goodix CAPI-v3 modules loaded **dynamically** into the ADSP audio PD:
  `libtfadsp_rx_6pa_sb7_0.so` (module 0x1700B911, tag `capi_tfadsp_rx`,
  SpeakerBoost 7.0 for six PAs) and `libtfadsp_tx_6pa_sb7_0.so` (0x1700B912,
  `capi_tfadsp_tx`, the V/I sense half). Shipped in `odm:/lib/rfsa/adsp/`,
  registered with the AMDB from the OPLUS ACDB's MODM chunk (proc 2), hash-
  allowlisted in the `adsp.mbn` we already boot, fetched by the DSP at the
  first GRAPH_OPEN through the audio PD's FastRPC file listener (stock:
  `audioadsprpcd audiopd adsp`, a static PD with a 3 MiB heap, bootup preload
  list empty). Not in the amps (§1.5), not static in the ADSP image.
- Graph: speaker device subgraph 0xB0000002 = SAL → MFC → **tfadsp_rx**
  @0x40CC → splitter → LOG → TDM sink (PRIMARY TDM RX, 8 × 32); VI subgraph
  0xB00000D5 = TDM source (PRIMARY TDM TX, 8 ch × 32 bit, 48 kHz) → LOG →
  OPLUS module 0x10012D19 → splitter → **tfadsp_tx** @0x4032; an IMCL control
  link tfadsp_tx:0x80000000 ↔ tfadsp_rx:0x80000002 (intent 0x08001231) is
  declared in both subgraphs. All six amps return sense data on their own TDM
  slot (0x68 = 0x0914, Appendix A); the 32-bit word layout is **[unverified]**
  (E4).
- Calibration: 74 ACDB parameters (14,844 B) for the rx instance per use-case
  variant, seven variants keyed by CKV 0xEF000000 ∈ {0, 2, 3, 4, 5, 7, 10}
  (43 of 74 identical across them; which is music playback is
  **[unverified]**, 0 inferred — E1). Each blob is a raw SpeakerBoost message
  (LSMODEL, ALGO_PARAMS, MBDRC, excursion filters, a default Re25 of 7.4 Ω).
  tx: enable only. Runtime PIDs 0x1800B921 TFADSP_RX_SET_COMMAND and
  0x1800B922 TFADSP_RX_GET_RESULT. Per-unit Re25 ×6 / F0 ×4 live only in
  persist `/media/tfa_cali*.bin` and are injected at every speaker start.
- The hardware-relevant fact: with the VI graph not started and linked the rx
  module logs "RX process without IV" and runs **open-loop while still
  applying its gains**. That is rail A7.

### 7.2 What mainline lacks at our pin **[verified]**

Topology per-module private data exists but is sent only for SMECNS_V2
(audioreach.c); the control-link graph-open code exists but nothing populates
it and topology.c has no tokens; no AMDB_CMD_REGISTER_MODULES; no set/get-
parameter bytes control; fastrpc has INIT_CREATE_STATIC but our DT lacks the
remote-heap region and VMIDs (Fedora 0170/0194 lineage, 12 MiB); hexagonrpcd
has no static-PD mode and a partial `apps_std` (flen, getenv, search paths
missing; an unsupported method ends its serve loop). No community tool converts
this ACDB format; the walker written for the research reproduces GSL's
14,844-byte set.

### 7.3 The ladder

Host work (no tablet; interleaves with the charging flights' drains and the
S1 host day):

- **SB0 acdb-tool** (BSD-3-Clause, ours, from `acdb_walk.py`): given an
  `.acdb`, emit the AMDB manifest for proc 2, the module list / connections /
  control links of chosen subgraphs, and the calibration blob of a chosen
  (subgraph, iid, CKV) as `[iid, pid, size, 0, data]` records; unit-tested
  against both ACDBs. E1 (the CKV variant) is settled here on the host.
- **SB1 plumbing**: four kernel patches (GPL-2, upstream candidates) — K1
  private data for any module (a few lines), K2 AMDB registration from q6apm
  with re-registration after an ADSP restart, K3 control-link topology tokens
  (vendor-tuple namespace until accepted), K4 a TLV bytes kcontrol per module
  widget (set → SET_CFG, get → GET_CFG + response); hexagonrpcd `-S audiopd`
  static-PD mode (GPL-3, in the sensors daemon package: INIT_CREATE_STATIC
  with 3 MiB, the listener, `ADSP_LIBRARY_PATH` to the device-local tree,
  benign answers for the missing `apps_std` methods — E2 names them); the DT
  patch for the FastRPC remote heap + VMIDs (one variable, flown right after
  S3); the **"speakerboost" topology flavour** built on-device by the
  installer — `[MFC] → [tfadsp_rx 0x1700B911 @0x40CC, priv = CKV blob] →
  [LOG] → [TDM SINK]`, a capture subgraph `[TDM SOURCE] → [LOG] → [tfadsp_tx
  0x1700B912 @0x4032, priv = enable]`, the control link, a MultiMedia7 capture
  front end on `PRIMARY_TDM_TX_0` (8 ch S32), `VOL_CTRL_MAX 2056`; the plain
  flavour stays the default until SB7; the device package's extraction step
  (the two `.so`, the ACDB, the persist cal → the device-local tree, sha256
  manifest, never shipped), a WirePlumber rule holding the sense front end
  open whenever the speaker sink is active, and an `iceland-speakerboost`
  helper (Re25 injection through K4 at every speaker start, R0/F0 polling).

Flights (after S2/S3; one variable each; RAM boots; audio at 2056; the
PipeWire chain stays the default sink throughout):

- **SB2 audio-PD attach**: `hexagonrpcd -S audiopd` on the secure node first,
  then `/dev/fastrpc-adsp` with the heap. Gate: INIT_CREATE_STATIC returns 0,
  no "no reserved DMA memory for FASTRPC", no ADSP restart, battmgr alive.
  E2: log every `apps_std` method for five minutes.
- **SB3 AMDB registration** (K2): GPR basic response 0 for 0x0100101E; the
  daemon shows no file opens yet (registration does not load).
- **SB4 the TX graph alone** (speakerboost flavour with the RX subgraph still
  plain): the MultiMedia7 capture opens; the daemon logs the `_tx_` open;
  `arecord` yields 8-channel S32 with six live slots while a −30 dBFS tone
  plays through the plain path (E4: record the sense words); negative control:
  withhold the file → GRAPH_OPEN fails. E7 (two PRI TDM IBIT votes) here.
- **SB5 the RX graph**: tfadsp_rx + the full CKV blob + enable + the control
  link, the TX front end open first, first-sound rules (A3). Gate: `_rx_` open
  logged, GRAPH_OPEN 0, tone audible, GET_API_VERSION / GET_TAG answered
  through K4, MANSTATE 9 on six amps, chassis cool. E6 (16 KB in-band SET_CFG;
  else K1 splits per parameter), E9 (0x10012D19 omitted first).
- **SB6 calibration and proof**: Re25 injection + memtrack readback (R0 within
  the DT ranges 6.0–8.5 Ω / 4.0–6.5 Ω, F0 100–2000 Hz, damaged-speaker bit
  clear; a flat R0 under load means open-loop — stop); then protection
  evidence: the V/I capture with enable 1 against 0 on 60 Hz / 200 Hz bursts
  at −20 dBFS (E5), 60 s of pink noise at the cap with R0 polled every 5 s
  (a visible, bounded thermal rise).
- **SB7 ship**: A/B against the PipeWire chain at matched loudness (the
  −1 dBFS limiter stays; decide which chain stages become redundant),
  `VOL_CTRL_MAX` back to 8192 as the last change (A7's SPL gate repeated with
  the engine on), default only after a 24 h soak with the TX front end
  auto-held; manifest rows, upstreaming ledger, hardware-status.

### 7.4 Hard rules (every SB flight; A1–A6 verbatim, A7 added)

1. `VOL_CTRL_MAX = 2056` in the speakerboost flavour until SB7; the UCM pin
   and the 0021 clamp stay; the PipeWire chain remains the default sink, the
   raw sink demoted.
2. No test signal above −20 dBFS and nothing longer than 10 s before SB6;
   first sound is always 1 s / −30 dBFS / 440 Hz, hand on the chassis; A4's
   stop conditions.
3. No amp register is written above stock's *playback* profile (TDMSPKG ≥
   stock, DCVOS ≤ stock, BSS fields unchanged); regmap reads only.
4. The engine runs only with: the full 74-parameter blob of one CKV variant,
   enable = 1, Re25 injected (SB6 onward), the TX subgraph started and the
   control link confirmed.
5. Never both protections asleep: while the engine is unproven the PipeWire
   chain stays as built; the −1 dBFS limiter is never removed.
6. One variable per flight, RAM boots, `asound.state` wiped after every
   topology change (A5); any ADSP restart ends the flight.
7. Nothing in this ladder exceeds the A7-measured stock loudness; the 8192
   raise repeats A7's SPL check with the engine on.

Measurements per flight: dmesg (`q6apm`, `gpr`, `remoteproc`), the daemon's
stdout (file opens, unsupported methods), `amixer contents` of the bytes
control, the six regmaps (0x10/0x11/0x12/0x16), V/I captures (`arecord -D
hw:OnePlusPad4,<MM7> -f S32_LE -c8 -r48000`), SPL at 50 cm for the A/B, the
battery UI alive (the ADSP is shared with battmgr and the sensor hub).

### 7.5 Risks

Open-loop protection (rail A7, the TX front end auto-held, the SB6 readback
gate, the limiter kept); the wrong CKV variant (E1; start with 0, never a
variant whose tag is unexplained); loader compatibility (E2 before any audio
flight); the remote heap (12 MiB for a 3 MiB request, one flight); the in-band
SET_CFG size (K1 splits); PRI TDM clock contention between RX and TX (E7);
a crashing dynamic module takes the audio PD and possibly the ADSP — battmgr
and sensors — down (flights stop at the first restart); upstream friction on
K3's UAPI tokens; licensing — the daemon changes are GPL-3 in its own package,
and no Goodix or OPLUS byte and no generated tplg ever enters the repo or a
published overlay. Fallback if the engine cannot be brought up: the same TX
capture gives a measured thermal model (Re(T) against the per-unit Re25) for
the PipeWire chain; the amps' hardware limits (BSS, DCMCC, DCVOS, clip detect,
OCP/OTP/UVP/OVP) are at stock values in our tables but hold no excursion or
voice-coil model.

### 7.6 Open questions and the experiment that settles each

| # | question | experiment |
|---|---|---|
| E1 | which CKV 0xEF000000 value is normal media playback | diff the seven variants' ALGO_PARAMS/MBDRC blocks against the SpeakerBoost message layout (host); if ambiguous pick 0 and compare R0/F0 and LF limiting across 0 and 10 at −20 dBFS (SB6) |
| E2 | which `apps_std` methods the audio PD and its loader call | SB2 with the daemon verbose: log every method id for 5 min and during SB4's first open |
| E3 | does the APM accept AMDB_CMD_REGISTER_MODULES in-band from the kernel's GPR port | SB3; fallback out-of-band via the kernel's shared-memory map |
| E4 | TDM sense word layout (V/I/clip packing) | SB4 capture during a 440 Hz −30 dBFS tone on the plain path; correlate slot words with the drive |
| E5 | does the engine limit excursion/thermal on this build | SB6 A/B capture, enable 1 vs 0; R0 drift under 60 s pink at the cap |
| E6 | 16 KB in-band SET_CFG accepted | SB5 with one packet; else K1 per-parameter |
| E7 | concurrent PRI TDM IBIT votes (RX + TX) | SB4/SB5 ordering tests |
| E8 | does GET_RESULT need the OPLUS exception-dump params (0x1800B927–2A) first | SB6 |
| E9 | 0x10012D19 identity and whether rx needs it | omit first (SB5); if "RX process without IV" persists with the link up, add it with its two ACDB params |

---

## Appendix A — handy numbers

Amps (DT :913-978; container slots from their 0046, decoded from our own cnt):

| amp | bus/addr | reset | devindex | prefix | 0x21 | 0x22 | speaker slot |
|---|---|---|---|---|---|---|---|
| tfa9865_tl | i2c0 0x34 | tlmm 2 | 0 | TopLeft | 0x101f | 0x0210 | 0 |
| tfa9865_bl | i2c0 0x36 | tlmm 114 | 1 | BottomLeft | 0x321f | 0x0212 | 2 |
| tfa9865_ml | i2c0 0x37 | tlmm 115 | 2 | MiddleLeft | 0x541f | 0x0214 | 4 |
| tfa9865_tr | i2c22 0x34 | tlmm 160 | 3 | TopRight | 0x011f | 0x0211 | 1 |
| tfa9865_br | i2c22 0x36 | tlmm 116 | 4 | BottomRight | 0x231f | 0x0213 | 3 |
| tfa9865_mr | i2c22 0x37 | tlmm 117 | 5 | MiddleRight | 0x451f | 0x0215 | 5 |

All six: reg 0x20 = 0x6f91 (TDM frame), 0x62 low nibble = 4, 0x68 = 0x0914
(0104); middle pair additionally 0x5f atten 5, 0x76 boost 0xf0 (0290).
Channel map FL FR FL FR FL FR FL FR; slots 6/7 empty. TDM endpoint: 8×32 bit,
48 kHz, LPASS master, long sync, data delay 1, bclk 12.288 MHz via
`LPASS_CLK_ID_PRI_TDM_IBIT` (0x200).

Module set (names as in our blacklist, make-diag-bootimg.sh:123): snd_q6apm,
q6apm_dai, q6apm_lpass_dais, q6prm, q6prm_clocks, snd_soc_sc8280xp,
snd_soc_tfa9865, snd_soc_wcd939x, soundwire_qcom, snd_soc_lpass_{rx,tx,va,
wsa}_macro, pinctrl_sm8650_lpass_lpi (+ qcom_q6v5_pas already up). phonewave's
load order: snd-q6apm → q6apm-dai → q6apm-lpass-dais → q6prm-clocks →
snd-soc-sc8280xp, then poll /proc/asound/cards (30 s).

Key controls (names from their UCM, ALSA-truncated):
`stream0.vol_ctrl0 MultiMedia1 Playback Volu` (Q13; 2056 = -12 dB, 8192 =
0 dB), `PRIMARY_TDM_RX_0 Audio Mixer MultiMedia1`,
`MultiMedia3 Mixer TX_CODEC_DMA_TX_3`, PCMs: playback hw:,0 — capture hw:,2.

## Appendix B — provenance of everything we adopt (manifest rules apply)

| artifact | source | license | note |
|---|---|---|---|
| audioreach-topology base m4 | github.com/linux-msm/audioreach-topology @ `993a17dcb672357998a463a73f120064d6c74f4f` | BSD-3-Clause (Linaro) | pin exactly; linux-firmware ships sibling tplg builds as redistributable |
| Pad 4 topology overlay (OnePlus-Pad4.m4 + audioreach/{module_tdm, module_vol_ctrl_capped, module_audio_if, subgraph-device-tdm-playback, subgraph-stream-vol-playback-capped, subgraph-compress-stream-vol-playback-capped, tokens}.m4) | mzakamin-hub/iceland-mainline @ `a7aab9f`, audio/topology/ | BSD-3-Clause headers | "THE REPO IS THE SOURCE OF TRUTH … sync your build copies FROM here" (their HiFi.conf) |
| UCM2 pair | same repo, audio/ucm/OnePlus-Pad4/ | (repo) | adapt pin value per rung (2056 → 8192 at A7) |
| PipeWire chain + raw-demotion + default-sink unit | same repo, packaging/iceland-device/files/62-iceland-speakers.conf, 62-iceland-speaker-raw.conf, iceland-speaker-default(.service) | chain header: adapted from tb323fu-linux (MIT) | keep attribution block |
| Kernel patches (table §2.2) | mzakamin-hub/iceland-linux @ `c060e3b`, patches/0001-infiniti + 0002-iceland | GPL-2.0 | re-diff against the live queue before A2 (Q4) |
| OnePlus-Pad4-tplg.bin (built) | A0 output | BSD-3-Clause | record sha256 in firmware-manifest.md before staging |
| tfa98xx.cnt (reference only, never shipped) | OUR odm.img `/firmware/tfa98xx.cnt`, dump.erofs --cat | proprietary | sha256 `9ef2463d5196…da2d`, 3702 B; register provenance for 0046/0104/0290 |
| adsp.mbn / adsp_dtb.mbn | already shipped (firmware-manifest.md) | qcom | `781512db…` / `09e35c42…`; byte-identical to Fedora's set |
| libtfadsp_rx_6pa_sb7_0.so / libtfadsp_tx_6pa_sb7_0.so (never shipped) | OUR odm.img `/lib/rfsa/adsp/` | proprietary (Goodix) | sha256 `02908be9…` / `07f373ff…`; extracted on the owner's unit into the device-local tree, sha256 in the device manifest (§7, SB1) |
| OPLUS ACDB `acdb_cal.acdb` (never shipped) | OUR odm.img `/etc/acdbdata/` | proprietary (OPLUS / Qualcomm) | AMDB records + the 74-parameter rx calibration per CKV variant; parsed on device by acdb-tool (ours, BSD-3-Clause) into the speakerboost topology flavour (§7, SB0) |
| `/media/tfa_cali*.bin` (never shipped) | OUR persist partition | per-unit data | Re25 ×6 / F0 ×4; injected at every speaker start (§7, SB6) |
