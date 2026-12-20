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
| Last road clip | [StarPilot replay](https://github.com/jixiexiaoge/StarPilot/blob/stable/README.md) | **Device → Driving recordings → Replay**. Plays the most recent completed internal road preview, up to 60 seconds, without sound or driving overlays. No cabin video. Tap to close. Requires fresh ignition-off data, normal thermal status and less than 85% RAM use. Stops if conditions change or the device sleeps. |
| Storage and RAM | 3X device telemetry | **Device → Storage and memory** shows free storage and RAM in use. Tap for retention details. |
| Panoramic export | [comma 360° clips](https://blog.comma.ai/0816release/) | [Computer tool](es_tools/export360.py) for existing wide-road and cabin files. Cabin recording can involve uploads and stays at its existing setting. No exterior surround cameras. |
| Motion review | StarPilot sentry concept | [Computer tool](es_tools/motion.py) for existing stationary clips. Run `python es_tools/motion.py "path/to/qcamera.ts"` with FFmpeg. Reports possible motion in seconds and saves no copies. Also accepts HEVC and MP4. It can miss motion or flag shadows and camera shake. |

## Camera Side Alert (Lab)

**For bench evaluation only.** This feature does not replace mirrors, shoulder checks or factory BSM. It has no ability to change steering, speed, braking, or lane-change decisions. Never interpret silence as permission to change lanes.

* On a bench 3X with ignition off, use Wi-Fi and choose **Settings / Visuals / Camera Side Alert (Lab)**. The first activation downloads about 22 MB, checks both files against pinned hashes, extracts the runtime in its own directory and runs a test inference. Wait until Loading clears. Unavailable indicates an issue. Turning the switch off stops the worker. The local model cache stays for reuse.
* This independent implementation uses the [V-ASM classification model](https://github.com/ajouatom/openpilot/blob/4b7f46aabe8598c0e1e4fb14a7da2e6fdf2a24fa/openpilot/selfdrive/carrot/xiaoge/assets/v_asm_model.onnx) and approximate window geometry from [CarrotPilot / Xiaoge](https://github.com/ajouatom/openpilot/blob/4b7f46aabe8598c0e1e4fb14a7da2e6fdf2a24fa/openpilot/selfdrive/carrot/xiaoge/v_asm_server.py). Model metadata identifies [Ultralytics AGPL-3.0](https://www.ultralytics.com/license). The runtime is the [ONNX Runtime 1.23.2 ARM64 wheel](https://pypi.org/project/onnxruntime/1.23.2/). Neither asset is bundled in the repository.
* An independent low-priority worker samples both cabin-camera window regions when one indicator is on in Drive above 2 m/s on the recognized ES. Two consecutive scores of at least 0.94 in one region can show **CAMERA / CHECK SIDES**. The cue does not identify a particular lane. It expires at 450 ms from capture. Factory BSM still has separate amber edges.
* The worker checks device and stream health. High RAM usage, excess model frame drops, thermal issues or stale signals can suppress the cue. No additional video stream is recorded. No images are sent by the worker. The existing recording and upload settings are independent, including **Toggles / Record and Upload Driver Camera** and the microphone switch. Neither switch is changed here.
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

Internal cleanup runs when either less than **5 GiB** or less than **10%** remains. These are triggers, not guaranteed reserves. It prioritizes the oldest ordinary completed segments and skips locked folders and symlinks. A supported external archive can receive older segments and also recycles low-space clips. If it cannot keep up, the internal drive can recycle locally.

The five most recently marked segments and up to two earlier segments per marker receive priority over ordinary clips. They can still expire. **Back up anything important.** Cleanup cannot recover space occupied by unrelated files or locked recordings. The 8,192-entry cache cap covers recording metadata only. It does not cap all memory used by openpilot. The replay decoder runs only on request, using a single partial frame buffer and a reusable texture. There is no background video copy or additional permanent recording stream.
