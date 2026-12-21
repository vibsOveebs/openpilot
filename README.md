# Lexus ES • comma 3X • openpilot 1.0

**Bench evaluation only. Do not uninstall a working system for this build.** A direct return to DragonPilot 0.10.3 failed in ARM64 user-space tests. The 3X and Lexus have not been tested on physical hardware.

This branch uses [sunnypilot staging 997f88c](https://github.com/sunnypilot/sunnypilot/tree/997f88c88e341758ec14b9b6d0aa5e75a2f162bb), which reports openpilot 1.0 and sunnypilot 2026.003.000. It ships prebuilt ARM64 software and targets AGNOS `20.8-sunnypilot.1`. The older DragonPilot branch in this repository uses a different stack. We kept the steering, safety and model files from a single upstream build. See the [Toyota and Lexus profiles](opendbc_repo/opendbc/car/toyota/values.py) and [MADS logic](openpilot/sunnypilot/mads/mads.py).

[Feature list, default settings and video retention](ES_FEATURES.md)

**New on the 3X** — Under **Settings → Device**, check storage and RAM or replay completed road and cabin clips with ignition off. New installations enable native BSM alerts, the steering arc, turn indicators, standstill timer, supported lead metrics, lead departure chime, Check Traffic reminder, road-edge warnings and speed limit warning. Camera Side Alert (Lab) is opt-in. Driving clips rotate automatically. There is no parking recorder. This fork has separate local recording preferences. Cabin video and microphone audio start on for new installations, including in Park with ignition on. Get permission from everyone first. Existing audio opt-outs are preserved. The onboarding choice and subsequent recording toggles are saved.

[Private recordings, manual phone transfer and bend tests](ES_FEATURES.md#local-recordings-and-es-clips)

**Lane crossing remains unresolved.** If the car drifts across a line, take over and stop using lane centering on those stretches. No recorded drive from this car was available. The simulated curve comparisons do not validate live steering.

### What to expect

* The target is `LEXUS_ES_TSS2`, listed for the 2019–25 ES, including the 2023 model year. Actual recognition depends on vehicle firmware and configuration. Never force a different fingerprint.
* **The car returns to the set speed on a clear road.** **Settings → Cruise → Hold Set Speed (Traditional ACC)** is on by default. Above 11 mph with no lead, curve slowdown or stop, and once the model has stopped braking, the planner treats the set speed as the target on every personality. The climb is at most about 1 mph per second. The model still slows the car for leads, curves, stops and braking, and it still owns stops and launches below 11 mph. Check the set speed before engaging. Turn it off for stock 1.0 behavior, where the set speed is only a ceiling. See the [feature guide](ES_FEATURES.md#hold-set-speed-traditional-acc).
* **MAIN can enable lane centering even when cruise speed is unset. Braking or pressing CANCEL can leave steering active.** The tested sequence used a change from MAIN off to on. MAIN off disabled lateral assist. Confirm the steering indicator and take control whenever needed. The driver handles speed and braking with cruise disengaged. Steering remains subject to speed, driver override, attention, faults and vehicle limits. It is unavailable at standstill on this profile.
* While parked, review **Settings → Steering → Modular Assistive Driving System (MADS) → Customize MADS**. The simulated configuration had **Toggle with Main Cruise** and **Unified Engagement Mode** on and **Steering Mode on Brake Pedal → Remain Active**. Choose **Disengage** if you want the brake to end assist. Do not assume which settings survived a migration.
* **STEER CMD** shows absolute steering command usage after rate limiting on the full-width HUD. 100% corresponds to a command magnitude of 1,500. This is neither measured wheel torque in N·m nor an estimate of unused safe torque. The indicator hides with inactive lateral control, insufficient width or invalid data. No increase to control limits.
* **Settings → Visuals → Show Blind Spot Warnings** enables amber edges from native left and right vehicle reports when factory BSM is recognized. An unlit edge is never an all-clear. Check mirrors and look over your shoulder. Leave experimental Toyota BSM polling off. Other available options include Steering Arc, Display Metrics Below Chevron, Lead Departure Alert (Beta) and Check Traffic Alert (Beta). Availability depends on the vehicle and active mode.
* The selectable application language is English. The inherited documentation below describes the upstream project and its installers. Use the branch-specific information here for this build.

### Migration and recovery

**Known rollback problem** — Both branch installers downloaded as ARM64 executables. In the AGNOS 16 environment the new updater's libraries resolved and its Python manifest reader loaded. In the reverse direction, the original DragonPilot e3c05cb updater failed to import `pyray.GuiTextAlignment` in the new OS environment. The alternate Weston executable also lacked `libzmq.so.5`. The download URL alone cannot restore a working device. Until a recovery path is proven, treat the following as reference for a test bench only.

1. While safely parked, identify the current DragonPilot version and branch under **Settings → Software**. Check AGNOS if displayed. Save the original installer URL and back up routes and settings you need. Verify access to recovery and stable power and Wi-Fi before any change. The [DragonPilot 0.10.3 branch](https://github.com/dragonpilot/dragonpilot/blob/0.10.3/launch_env.sh) at e3c05cb targets AGNOS 16. Both 16 and 18.4 require an OS change. This migration has not been run on hardware.
2. The setup route does not require installing stock openpilot first. **Uninstall may erase all local data**, including video, settings and calibration. The DragonPilot 0.10.3 build reviewed requests a [system reset](https://github.com/dragonpilot/dragonpilot/blob/e3c05cbf5de5de08f7e90f13f43556bc141e09c8/system/hardware/tici/hardware.py) with a [destructive erase](https://github.com/dragonpilot/dragonpilot/blob/e3c05cbf5de5de08f7e90f13f43556bc141e09c8/system/ui/tici_reset.py). Only after the version and recovery checks, on that build the path is **Settings → Software → Uninstall**. Stop if the menu or warnings differ.
3. **Target Branch** only lists branches of the current repository. In setup, connect Wi-Fi, choose **Custom Software**, review the warning and enter `installer.comma.ai/vibsoveebs/1.0-es3x`. This tracks the branch. Verify the revision before installation. Maintain uninterrupted power through downloads, OS updates and reboots.
4. Complete onboarding. Before any driving evaluation, confirm branch, OS, vehicle recognition, driver monitoring, calibration status and absence of CAN, camera, steering, hardware or update errors. Stop on any mismatch. Bench and controlled closed-course checks with a qualified operator are still needed for engagement, override and disengagement.
5. Stock setup at `openpilot.comma.ai` returned an ARM64 installer. It has not been tested as a recovery path on hardware. Contact [comma support](https://comma.ai/support) for recovery guidance. Follow the [official flash instructions](https://comma.ai/support/flash-your-comma) only if factory recovery is needed. Flashing erases the device and restores the factory setup path. It cannot promise a return to the old DragonPilot installation.

### Panoramic playback on a computer

Install Python 3 and FFmpeg with v360 and libx264. Copy a single, matched segment containing `ecamera.hevc` and `dcamera.hevc` to the computer. From this checkout run

```sh
python es_tools/export360.py "path/to/segment" "panorama.mp4"
```

Use equirectangular mode in a compatible player. This local exporter assumes 20 fps, aligns first frames and stops with the shorter stream. It estimates lens geometry and cannot recover missing views, dropped frames or occluded areas. It produces an approximate wide-road and cabin panorama for review only. No live surround view. The tool does not upload files or enable cabin recording. Respect passenger privacy and keep recordings private.

### Test record

* Linux host, Toyota car and safety suites — 1,296 passed and 167 skipped. The ES Toyota safety test accepted ±1,500 with matching history and rejected ±1,501.
* ARM64 user-space emulation with the target AGNOS filesystem — 34 MADS tests passed. Five [ES tests](openpilot/selfdrive/ui/tests/test_es3x.py) passed on both ARM64 and Linux x86-64, including all 3,001 signed command values, stale data, both BSM sides and rate limiting. The separate synthetic sequence used MAIN off → on → brake → release → off, zero set speed and cruise inactive throughout. Lateral state was off → on → on → on → off.
* Mocked HUD draw calls and simulated safety status. Verified the seven AGNOS images against the pinned manifest. Verified the installer response for device type `tizi`. Synthetic two-color HEVC inputs produced a 1920 × 960, 20 fps panorama with the road centered.
* An additional ARM64 run covered 47 tests including the five ES tests, temporary test folders for each deletion and simulated upload case, road-edge logic, first-run preferences, local replay and resource guards. An isolated Linux test using 200,000 synthetic paths capped the metadata cache at 8,192 entries. The ARM64 decoder processed a short synthetic H.264 preview three times. Graphics calls were mocked.
* The subsequent ARM64 run covered 58 cases, including the earlier 47. Checks included onroad logger and encoder start and stop conditions, mock side camera responses, repeated detections, stale timestamps, health gates, road-edge filtering and the stopped-traffic chime. The actual ONNX classifier ran on blank synthetic window crops at both supported input resolutions. No real detection accuracy, latency or power measurements are available.
* The privacy suite includes native parameter checks, stale locks, local playback, simulated upload rejection and manual selection. The ARM64 logger wrote byte-identical synthetic road and cabin streams with recording on, then only road streams with cabin recording off. A separate desktop TLS loopback used synthetic clips matching the native encoder without B-frames. A synthetic source with reordered frames produced timing warnings. Real 3X-to-Pixel transfers, Android Auto coexistence and thermal load remain unverified.
* Hold Set Speed: 19 scripted closed-loop scenes ran against the stock planner on an emulated 3X with the prebuilt ES planner and MPC solver, in 12 tests, with 19 unit tests for the gate, the settings file and the Cruise panel switch. The upstream longitudinal maneuvers (245 per configuration) and this fork's 20 existing planner tests passed with the switch off and on. With 80 selected from 69 mph, the simulated car reached 79.5 mph in about 12 seconds on every personality with a peak command of 0.5 m/s², while stock Relaxed stayed at 69 mph. The scenes use a synthetic driving model and a plant without a real powertrain. The thresholds are not calibrated on recorded 1.0 model output. No 3X or vehicle test.
* No full device boot, firmware flashing, real sensors, physical buttons, driver monitoring, steering rack, live display, real recordings or road tests. These checks cannot guarantee installation success or driving safety.

### Feature references

[Xpilot blind spot edges](https://github.com/onemiless/xpilot-plugins/blob/main/plugins/blindspot_edges/plugin.json) inspired the side indicators. [CarrotPilot camera BSD](https://github.com/ajouatom/openpilot/blob/carrot-wip/docs/pr559_visual_bsd_20261020.md) inspired the [opt-in camera advisory](ES_FEATURES.md#camera-side-alert-lab). Parking monitoring remains excluded. The panorama concept follows [comma's wide-road and cabin playback](https://blog.comma.ai/0816release/).

---

## Upstream README

![](https://user-images.githubusercontent.com/47793918/233812617-beab2e71-57b9-479e-8bff-c3931347ca40.png)

## 🌞 What is sunnypilot?
[sunnypilot](https://github.com/sunnyhaibin/sunnypilot) is a fork of comma.ai's openpilot, an open source driver assistance system. sunnypilot offers the user a unique driving experience for over 300+ supported car makes and models with modified behaviors of driving assist engagements. sunnypilot complies with comma.ai's safety rules as accurately as possible.

## 💭 Join our Community Forum
Join the official sunnypilot community forum to stay up to date with all the latest features and be a part of shaping the future of sunnypilot!
* https://community.sunnypilot.ai/

## Documentation
https://docs.sunnypilot.ai/ is your one stop shop for everything from features to installation to FAQ about the sunnypilot

## 🚘 Running on a dedicated device in a car
First, check out this list of items you'll need to [get started](https://community.sunnypilot.ai/t/getting-started-using-sunnypilot-in-your-supported-car/251).

## Installation
Next, refer to the sunnypilot community forum for [installation instructions](https://community.sunnypilot.ai/t/read-before-installing-sunnypilot/254), as well as a complete list of [Recommended Branch Installations](https://community.sunnypilot.ai/t/recommended-branch-installations/235).

## 🎆 Pull Requests
We welcome both pull requests and issues on GitHub. Bug fixes are encouraged.

Pull requests should be against the most current `master` branch.

## 📊 User Data

The ES 3X branch stores routes locally. Cloud uploaders, remote commands, streaming, remote backup and network file sharing are disabled. A user can explicitly send one selected silent video to ES Clips while parked. See the [privacy guide](ES_FEATURES.md#local-recordings-and-es-clips) for limits. Registration, updates, online features and model downloads may still contact external services.

Local logs can contain road and cabin video, location, vehicle data, sensor data, system logs and crashes. Microphone recording is optional. The upstream terms below still apply to services you use.

By using this software, you understand that use of this software or its related services will generate certain types of user data, which may be logged and stored at the sole discretion of comma. By accepting this agreement, you grant an irrevocable, perpetual, worldwide right to comma for the use of this data.

## Licensing

sunnypilot is released under the [MIT License](LICENSE). This repository includes original work as well as significant portions of code derived from [openpilot by comma.ai](https://github.com/commaai/openpilot), which is also released under the MIT license with additional disclaimers.

The original openpilot license notice, including comma.ai’s indemnification and alpha software disclaimer, is reproduced below as required:

> openpilot is released under the MIT license. Some parts of the software are released under other licenses as specified.
>
> Any user of this software shall indemnify and hold harmless Comma.ai, Inc. and its directors, officers, employees, agents, stockholders, affiliates, subcontractors and customers from and against all allegations, claims, actions, suits, demands, damages, liabilities, obligations, losses, settlements, judgments, costs and expenses (including without limitation attorneys’ fees and costs) which arise out of, relate to or result from any use of this software by user.
>
> **THIS IS ALPHA QUALITY SOFTWARE FOR RESEARCH PURPOSES ONLY. THIS IS NOT A PRODUCT.
> YOU ARE RESPONSIBLE FOR COMPLYING WITH LOCAL LAWS AND REGULATIONS.
> NO WARRANTY EXPRESSED OR IMPLIED.**

For full license terms, please see the [`LICENSE`](LICENSE) file.

## 💰 Support sunnypilot
If you find any of the features useful, consider becoming a [sponsor on GitHub](https://github.com/sponsors/sunnyhaibin) to support future feature development and improvements.


By becoming a sponsor, you will gain access to exclusive content, early access to new features, and the opportunity to directly influence the project's development.


<h3>GitHub Sponsor</h3>

<a href="https://github.com/sponsors/sunnyhaibin">
  <img src="https://user-images.githubusercontent.com/47793918/244135584-9800acbd-69fd-4b2b-bec9-e5fa2d85c817.png" alt="Become a Sponsor" width="300" style="max-width: 100%; height: auto;">
</a>
<br>

<h3>PayPal</h3>

<a href="https://paypal.me/sunnyhaibin0850" target="_blank">
<img src="https://www.paypalobjects.com/en_US/i/btn/btn_donateCC_LG.gif" alt="PayPal this" title="PayPal - The safer, easier way to pay online!" border="0" />
</a>
<br></br>

Your continuous love and support are greatly appreciated! Enjoy 🥰

<span>-</span> Jason, Founder of sunnypilot
