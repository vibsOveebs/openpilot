# Lexus ES • 3X feature guide

This English branch uses openpilot 1.0 with sunnypilot's Toyota controller and MADS. It does not load third-party plugin binaries. First-run preferences apply to new 3X installations and leave saved settings intact. Vehicle features require a matching platform and valid sensor data.

## What ships

| Feature | Source or inspiration | Availability and use |
| --- | --- | --- |
| Steering with cruise MAIN on and no speed set | [DragonPilot ALKA](https://github.com/dragonpilot/dragonpilot/blob/0.10.3/dragonpilot/settings.py#L78-L86) and [sunnypilot MADS](https://community.sunnypilot.ai/t/mads-settings/3686) | Review **Steering → Customize MADS** before use. MAIN can activate lane centering. **Remain Active** means braking may leave steering engaged. See the [disengagement notes](README.md#what-to-expect). |
| Steering usage | ES-specific readout and sunnypilot arc | On by default. The number is the magnitude of the limited steering command. Full scale is 1,500 command units. Torque limits are unchanged. |
| Native blind spots | [Xpilot side indicators](https://github.com/onemiless/xpilot-plugins/blob/main/plugins/blindspot_edges/plugin.json) | **Visuals → Show Blind Spot Warnings**, on by default. Amber left and right edges require reported factory BSM data. Missing warnings never indicate that a lane is clear. |
| Turn indicators and time stopped | sunnypilot | Both on by default in **Visuals**. |
| Lead vehicle distance, speed and time gap | [Xpilot lead card](https://github.com/onemiless/xpilot-plugins/blob/main/plugins/lead_card/plugin.json), DragonPilot lead stats and sunnypilot chevrons | **Visuals → Display Metrics Below Chevron → All** when supported. Time gap divides distance by your speed. It cannot predict a collision. |
| Speed limit and overspeed warning | [Xpilot warning](https://github.com/onemiless/xpilot-plugins/blob/main/plugins/overspeed_warning/plugin.json) and sunnypilot | Warning mode by default. The sign can turn red when displayed speed exceeds the resolved limit. No automatic speed change. Map and vehicle limits can be absent or outdated. |
| Lead departure chime (beta) | sunnypilot | On by default under **Visuals**. When stopped with cruise disengaged it can chime as a nearby lead pulls away. Check traffic yourself. |
| Check Traffic Alert (beta) | Forward driving model | On by default for a fresh 3X installation. In Drive at a stop with cruise disengaged and no lead, a short predicted path must persist for one second before a sustained opening can trigger a chime. **Always check the actual light and traffic.** This does not identify a signal color. |
| Road Edge Warning | Model road edges and lane lines | On by default on the ES. When signaling at or above 9 m/s, a persistent nearby edge can trigger a visual reminder. Separate from lane-change control. |
| Camera Side Alert (Lab) | [CarrotPilot V-ASM](https://github.com/ajouatom/openpilot/blob/4b7f46aabe8598c0e1e4fb14a7da2e6fdf2a24fa/docs/pr559_visual_bsd_20261020.md) | Opt-in only under **Visuals**. See setup and limitations below. |
| Road recording | Onroad logger and encoder | Starts with onroad mode, including stops during a drive. Narrow road, wide road and the road preview use the existing log rotation. No added parking recorder. |
| Last road clip | [StarPilot replay](https://github.com/jixiexiaoge/StarPilot/blob/stable/README.md) | **Device → Driving recordings → Replay**. Plays the most recent completed internal road preview, up to 60 seconds, without sound or driving overlays. Use the separate cabin replay for the interior. Tap to close. Requires fresh ignition-off data, normal thermal status and less than 85% RAM use. Stops if conditions change or the device sleeps. |
| Storage and RAM | 3X device telemetry | **Device → Storage and memory** shows free storage and RAM in use. Tap for retention details. |
| Panoramic export | [comma 360° clips](https://blog.comma.ai/0816release/) | [Computer tool](es_tools/export360.py) for existing wide-road and cabin files. Only local files are used. No exterior surround cameras. |
| Motion review | StarPilot sentry concept | [Computer tool](es_tools/motion.py) for existing stationary clips. Run `python es_tools/motion.py "path/to/qcamera.ts"` with FFmpeg. Reports possible motion in seconds and saves no copies. Also accepts HEVC and MP4. It can miss motion or flag shadows and camera shake. |

## Local recordings and ES Clips

* Road, wide road and the full interior camera record in onroad mode, including stops during a drive. The fisheye view can include the driver and passengers. Tell occupants before recording. Keep the mount aligned for driver monitoring. There is no passenger-only framing, masking or parking recorder.
* **Record Cabin Video Locally** and **Record Audio Locally** default to on for new installations. Updates preserve a saved microphone opt-out. On older installs, check both under **Settings → Toggles** while parked. Get everyone's permission first. Declining during training or disabling cabin video also turns off audio. Turning video back on alone keeps the mic off.
* Recording follows the normal ignition session in every gear, including Park and Reverse, even with cruise off. It stops with ignition off. Always Offroad, restarts, blocked startup or a thermal shutdown can interrupt it. Driver monitoring is independent. **CABIN + MIC ON** on the full-width display indicates configuration only and can be hidden by alerts.
* The microphone track is in the local low-resolution road preview (`qcamera.ts`) and the local route log (`rlog.zst`). Treat both as sensitive. The separate cabin HEVC file, built-in replay and phone exports are silent.
* **Settings → Device → Cabin recordings → Replay** opens the most recent completed interior clip with the same parked guards as road replay. Both previews are silent.
* The private route root is `/data/es3x-private/routes`. The application restricts directory access to its OS user. Files are not individually encrypted. People with access to the device, privileged accounts or authorized SSH may still be able to read them. Retain physical control and disable unused remote access. No setting can withdraw prior uploads or change another fork's behavior.
* This build excludes the comma and sunnylink uploaders, Athena daemons, streaming services, copyparty, and remote configuration backups. No automatic transfers or external archive. Connect replay and remote support functions relying on those services are unavailable. Networking for registration, updates, downloads and online features is still possible.

### Manual transfer with no router

1. Park, switch the ignition off and wait for Android Auto to disconnect. Leave the 3X powered and awake. If fresh ignition-off status is missing the picker stays unavailable. The phone and 3X do not need ADB or a home router.
2. Manually enable a password-protected hotspot on the Pixel. Join it from **Settings → Network** on the 3X. Neither app changes Wi-Fi, Bluetooth, hotspot or Android Auto settings. The hotspot may use cellular data for unrelated network services.
3. On the 3X choose **Device → Send one clip to phone → Choose**. Use **Camera** to select Road, Wide road or Cabin. Use **Older** or **Newer** to select a completed segment. The end time comes from the device file timestamp. On your Pixel open **ES Clips → Receive one clip**, then tap **Connect** on the 3X.
4. Compare all four groups of the code on both screens. If they differ or either screen is missing, cancel. Only if they match, tap **Codes match · Accept** on the Pixel and **Codes match · Send** on the 3X. Stay on both screens. The selected video is packaged as a silent HEVC MP4. No log, GPS track or audio is sent. Scene details and faces remain visible.
5. Check **Private clips** on the phone. Tap **Save a copy** only when you want to export. Choose a local folder. Google Photos may back up that folder depending on your settings. The app never requests a Photos account or uploads to Photos. Turn the hotspot off when finished. Each additional clip requires a fresh session.
6. The app only listens after tapping Receive, accepts one private-network client, and times out. The session uses TLS 1.3 and a comparison code derived from the receiving certificate and a fresh nonce. There is no background service. Files are in app-private, backup-excluded storage with a 4 GiB collection budget and a 5 GiB free-space check. Delete unneeded clips in the app. Uninstalling the app erases its private copies. The 3X copy remains subject to normal rotation.
7. This is experimental. The 3X needs a private IPv4 default gateway on wlan0. Hotspot firewalls or local network restrictions can block the connection. If it fails, leave sharing off. Never expose a port to the internet or weaken network protections. Test only with synthetic clips on a bench first.

### Highway bend evaluation

DragonPilot 0.10.3 has a [Position Offset](https://github.com/dragonpilot/dragonpilot/blob/e3c05cb/dragonpilot/settings.py#L128) that defaults to zero. A fixed shift can reduce clearance on the other side. The 1.0 fork's Blendful helper is experimental and unavailable on its default model. It stays off. No changes were made to steering output, torque limits, delay or calibration for this evaluation.

Run `python es_tools/bends.py --bench` in the openpilot development environment. The test feeds mirrored synthetic lanes with a deliberately under-turning request through the optional centering helper and curvature limiter. Eighteen combinations cover both directions, three speeds and three modes. In this ideal case the centering correction reduced mean request error but raised the 95th percentile request change rate. A 0.10 s filter increased error relative to the helper alone with little change in that rate. These are command calculations. They do not simulate a Lexus steering rack, real perception or tire clearance.

For local analysis of an existing drive, run `python es_tools/bends.py --log /path/to/rlog.zst`. Use a full rlog, which can contain location and personal data. Keep it local. The report excludes low-confidence lanes, stale messages, driver steering, turn signals and lane changes. It reports camera-relative bias, line proximity, request changes, tracking error and time samples near the command limit. Camera offset, banking and perception errors can bias the result. A camera-to-line measurement alone cannot establish wheel position or prove a departure. An empty report means insufficient qualifying samples. Do not recreate an incident to collect data.

## Camera Side Alert (Lab)

**For bench evaluation only.** This feature does not replace mirrors, shoulder checks or factory BSM. It has no ability to change steering, speed, braking, or lane-change decisions. Never interpret silence as permission to change lanes.

* On a bench 3X with ignition off, use Wi-Fi and choose **Settings / Visuals / Camera Side Alert (Lab)**. The first activation downloads about 22 MB, checks both files against pinned hashes, extracts the runtime in its own directory and runs a test inference. Wait until Loading clears. Unavailable indicates an issue. Turning the switch off stops the worker. The local model cache stays for reuse.
* This independent implementation uses the [V-ASM classification model](https://github.com/ajouatom/openpilot/blob/4b7f46aabe8598c0e1e4fb14a7da2e6fdf2a24fa/openpilot/selfdrive/carrot/xiaoge/assets/v_asm_model.onnx) and approximate window geometry from [CarrotPilot / Xiaoge](https://github.com/ajouatom/openpilot/blob/4b7f46aabe8598c0e1e4fb14a7da2e6fdf2a24fa/openpilot/selfdrive/carrot/xiaoge/v_asm_server.py). Model metadata identifies [Ultralytics AGPL-3.0](https://www.ultralytics.com/license). The runtime is the [ONNX Runtime 1.23.2 ARM64 wheel](https://pypi.org/project/onnxruntime/1.23.2/). Neither asset is bundled in the repository.
* An independent low-priority worker samples both cabin-camera window regions when one indicator is on in Drive above 2 m/s on the recognized ES. Two consecutive scores of at least 0.94 in one region can show **CAMERA / CHECK SIDES**. The cue does not identify a particular lane. It expires at 450 ms from capture. Factory BSM still has separate amber edges.
* The worker checks device and stream health. High RAM usage, excess model frame drops, thermal issues or stale signals can suppress the cue. No additional video stream is recorded. No images are sent by the worker. Recording preferences remain independent of this advisory.
* The camera needs a clear view through both side windows. The masks have not been fit to a specific Lexus mount. Misses, false positives, frame rate and thermal impact need physical testing.

## Available as options

* **Road-edge lane change blocking** can inhibit a lane change where the model sees the road ending. The branch keeps the upstream steering settings and nudge requirement. Review under **Steering**. It does not add a side camera.
* **Toyota / Lexus** includes factory longitudinal control, TSS2 smooth control, direct BSM polling and automatic stop-and-go resume on supported vehicles. The last three are alpha features. No new defaults enable those or force a vehicle profile.
* **Map data and road names** require coverage and local map downloads. Check free space before downloading.

## Features excluded from this build

* [StarPilot parked motion monitoring](https://github.com/jixiexiaoge/StarPilot/blob/stable/README.md) stays out of this build. The camera advisory does not keep the cameras running after shutdown.
* [Xpilot plugins](https://github.com/onemiless/xpilot-plugins) include extra radar integration, ambient lighting, battery telemetry, traffic-control braking and alternate planners. These depend on specific hardware, vehicle messages or control behavior. The ES build retains its upstream controller.
* DragonPilot door commands, external radar and turnspeed tuning remain outside this branch. No automatic door commands, higher steering limits or additional unvalidated steering inputs were added.

## What happens when space runs low

Internal cleanup runs when either less than **5 GiB** or less than **10%** remains. These are triggers, not guaranteed reserves. It prioritizes the oldest ordinary completed segments and skips locked folders and symlinks. Automatic archiving to removable drives is disabled. Cabin files rotate with their road segment and use more space per minute, shortening retention.

The five most recently marked segments and up to two earlier segments per marker receive priority over ordinary clips. They can still expire. **Back up anything important.** Cleanup cannot recover space occupied by unrelated files or locked recordings. The 8,192-entry cache cap covers recording metadata only. It does not cap all memory used by openpilot. The replay decoder runs only on request, using a single partial frame buffer and a reusable texture. There is no background copy.
