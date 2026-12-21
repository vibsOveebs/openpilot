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
