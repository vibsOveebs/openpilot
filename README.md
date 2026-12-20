# DragonPilot for comma 3X | Lexus ES

This experimental branch builds on [DragonPilot 0.11.1](https://github.com/dragonpilot/dragonpilot/tree/94ad85cfda64773a960d048dc11cac02d4aa86a5). It uses English menus and adds a steering command percentage for vehicles identified as `LEXUS_ES_TSS2`. The [supported cars list](docs/CARS.md) includes the 2019-25 Lexus ES. Actual recognition, steering behavior and sensor availability require verification on the vehicle.

**This build has only been tested offline.** It has not been validated on a physical 3X or in a vehicle. The steering controller and safety limits are unchanged from DragonPilot. This branch does not automatically incorporate future fixes from DragonPilot or comma.

## Setup

The custom software URL for this branch is `installer.comma.ai/vibsOveebs/0.11.1-es3x`. The [official comma release](https://github.com/commaai/openpilot#branches) is available at `openpilot.comma.ai`. Keep the device parked on reliable power and Wi-Fi during setup and any system update. Leave automatic vehicle identification enabled.

## Steering and cruise

**Settings > dp > Lateral > Always-on Lane Keeping Assist (ALKA)** is off by default. Changes are read when the car process starts. On the ES, ALKA can steer with cruise MAIN on and no speed set. You control speed and braking while adaptive cruise is disengaged. Steering requires motion, calibration, a suitable gear, closed doors, a fastened belt and no steering fault.

**Braking or pressing CANCEL can leave steering active.** Turn cruise MAIN off to end ALKA. Maintain control and verify disengagement. The [driver monitoring policy](selfdrive/monitoring/policy.py) uses full engagement and the separate Always-On Driver Monitoring setting. Do not rely on normal engagement alerts in ALKA-only mode.

**STEER CMD** shows the magnitude of the controller output as a percentage of the 1,500-unit Toyota command limit. For example, either direction at 750 units reads 50%. It is neither measured wheel torque nor a guarantee of remaining steering authority. Rate limits, driver input and steering feedback can reduce the command. The readout hides when steering is inactive, data checks fail, the HUD is hidden or space is limited.

## Visibility and recording

- **Blind spots.** Yellow side indicators reflect the car's own blind-spot messages when detected. A turn signal on the same side causes the yellow indicator to flash. Missing indicators do not mean the lane is clear.
- **Settings > dp > UI > Display Lead Stats.** Choose Lead, Radar or All to show available forward tracks. These overlays do not add sensors.
- **Settings > dp > Lateral > Road Edge Detection.** This optional feature can block assisted lane changes near a road edge and may show a blind-spot warning even without a detected car.
- **Settings > Toggles > Record and Upload Driver Camera.** This optional setting can record and upload cabin footage. Microphone audio has a separate toggle. Review both before use. This fork has no overhead surround-camera view.

See the [DragonPilot overview](README_EN.md), [upstream openpilot documentation](README_OPENPILOT.md) and [safety information](docs/SAFETY.md).
