# Offline Lexus ES cruise comparison

These tests characterize two existing planners. They do not install software, publish messages or command actuators. The scripts need their respective project dependencies, compiled solvers and Python paths in separate processes. Keep them out of a vehicle.

1. In an empty scratch directory, run `fixtures.py` in the ES 1.0 environment. It writes three synthetic RadarState files to the working directory.
2. Run `reference.py` against those files in the DragonPilot 0.10.3 environment at `e3c05cb`. The old schema reads each file directly. It checks both lead flags and the measurements for each occupied track.
3. Run `current.py` against identical copies in the ES 1.0 environment at `a6bb0a7`. Run with Python assertions enabled. Each program checks its own baseline. Passing both means the difference was reproduced.

## Results in isolated ARM64 emulation

Both planners received fixed vehicle speed of 25 m/s, set speed of 30 m/s and a model request for zero acceleration. The lead was 40 m ahead traveling at 20 m/s. Each input was held for 80 planner updates. The tests exercise each lead slot independently. The 1.0 case supplies corresponding synthetic model tracks. DragonPilot used normal ACC with optional flags unset.

| Final requested acceleration in m/s² | DragonPilot | ES 1.0 |
| --- | ---: | ---: |
| No lead | +0.800 | 0.000 |
| Slower car in either lead slot | −1.122 | −1.216 |
| Lead disappears | +0.800 | 0.000 |
| Forced deceleration without lead | Negative | Negative |

The ES cruise target stayed at 30 m/s throughout the first three phases. The 1.0 planner selected the model's acceleration request when both lead slots were empty. In the same phases DragonPilot selected cruise. Both planners selected the occupied lead slot when present.

These are fixed-input planner tests. They measure the request at the end of each phase, without simulating vehicle dynamics, perception, actual braking, response time or stopping distance. Absence of a lead does not imply a clear path. This comparison cannot diagnose an individual drive or validate a controller for deployment.

## Returning to a selected speed

Run `recovery.py` in the same ES 1.0 test environment. This separate test feeds each planning result back into a simple speed integrator. It supplies a synthetic predicted path including position, velocity, acceleration and yaw rate. Each case starts at the 80 mph target and introduces either slower traffic or a curve for six seconds. After that, the obstacle disappears and the model input requests acceleration, steady speed or slowing. No input comes from a real drive.

| Scenario | Speed when obstacle clears | Speed 16 seconds later |
| --- | ---: | ---: |
| Traffic then acceleration | 71.16 | 80.00 |
| Traffic then steady prediction | 71.16 | 72.99 |
| Traffic then slowing | 71.16 | 56.91 |
| Curve then acceleration | 73.82 | 80.00 |
| Curve then steady prediction | 73.82 | 74.86 |
| Curve then slowing | 73.82 | 58.97 |

Speeds are in mph. All six cases used Standard personality with optional map and vision cruise features off. The planner retained the same cruise target throughout. The model request is scripted, so the tests cannot tell which request the real model should make. The emulator emitted a divide-by-zero warning in the optional vision controller when synthetic curvature was exactly zero. The planner solver reported success on every frame.
