# Traditional ACC simulator

Open [Traditional-ACC.html](Traditional-ACC.html) locally to compare prerecorded Lexus ES TSS2 simulations. **Traditional ACC starts on every time the replay opens.** The switch only changes the displayed simulation. No setting or command is sent to a comma device or vehicle.

## What changed

With the switch off, the display uses the ES 1.0 review code at b050c82 with the local correction to remove acceleration bias when the model requests deceleration. With it on, two isolated test planners run at 20 Hz against the same simulated vehicle. The simulator selects DragonPilot 0.10.3 (e3c05cb) during specific windows supplied by the test author. It selects 1.0 at all other times. A ramp limits the upward acceleration step when resuming in those windows. The independent, unmodified DragonPilot run shows how the original failures occurred.

**Clearance is scripted.** The simulator does not decide when it is safe to speed up from sensor data. The simulator would make an incorrect selection if told that a hazardous interval was clear. It cannot establish real-world performance, vehicle safety or release readiness. The tests do not evaluate sensor failures, actual brakes, emergency braking, steering, driver monitoring, hardware timing, or thermal limits. The car model integrates acceleration without physical actuator lag. None of these results authorizes installation.

## Replay

Open the generated HTML offline and select a scenario. The solid line is the active replay. The dashed line is the alternative. The shaded interval marks the main scripted event. The switch can be changed with a click or the space bar.

## Reproduce local checks

Run from this directory with Python 3.11 or later. The captured traces in fixtures are synthetic.

```sh
python -B test_replay.py -v
python -B build.py Traditional-ACC.html
```

The JSON alongside the HTML records each criterion separately. The script rejects missing, duplicate and malformed scenarios. A nonzero build status flags a failed paired check. This checks the saved simulations, including the deliberately failed unmodified reference, without starting either planner.

## Cases

- A slower lead leaves at six seconds and the model predicts steady speed.
- The same lead leaves and the model requests acceleration.
- A bend is predicted ahead for six seconds before the steering angle changes. The test waits one more second before granting clearance.
- A model-only slowdown lasts from four to nine seconds.
- A car enters the lane at four seconds and leaves at twelve seconds.
- Recovery begins after six seconds and is interrupted by a slowdown from nine to eleven seconds.
- A lead leaves but no clearance is ever granted. The paired run must match the 1.0 trace sample for sample.

The controls code on the live branch differs from this private test checkout, including driver monitoring. The local paired harness requires two separate emulated installations and does not run on a vehicle.

## Following a steady lead

The four additional 40-second runs hold the lead at 78 or 79 mph with the cruise target at 80 or 83 mph, respectively. The initial separation is 45 or 65 metres. A constant synthetic model acceleration request isolates the traffic-following response. These runs check speed error over the last five seconds and compare the final gap with the planner's reference.

With Node and Playwright available, run `node test_ui.cjs` from this directory to check the switch on two screen sizes.
