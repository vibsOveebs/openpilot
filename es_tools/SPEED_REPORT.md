# Offline cruise report

Use this tool on a computer with the fork's Python environment and an existing local `rlog.zst`. Keep the raw file private. No device installation or new drive is needed. Run from the repository root.

```sh
python -m unittest es_tools.test_speed_report
python -m es_tools.speed_report /path/to/rlog.zst
```

The report counts active longitudinal planning frames with a gap of at least 5 mph between displayed set and vehicle speeds. To narrow the search, supply either or both of `--set-mph` (within 1 mph) and `--actual-mph` (within 2 mph). Invalid, inactive, unsynchronized and incomplete samples are excluded. Zero matches give no diagnosis.

Each matched pair identifies the speed target selector and the winning acceleration source. The selector can be cruise, map or vision curve control, or speed limit assist. Acceleration can come from cruise, a tracked lead, or the model including curve adjustment (`e2e`). A cruise target can coexist with model or lead control of acceleration. The labels alone cannot establish what was on the road or whether a decision was correct.

For matched frames, `cruise_input_below_display` counts planner inputs more than 2 mph below the displayed set speed. `selected_target_below_input` counts selected targets more than 2 mph below that input. The report also counts forced deceleration and active speed limit assistance independently. Counts can overlap. Only aggregate counts and source labels are printed.
