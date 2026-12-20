from dragonpilot.settings import tr

ITEMS = [
  {
    "section": "Lateral",
    "key": "dp_lat_alka",
    "type": "toggle_item",
    "title": lambda: tr("Always-on Lane Keeping Assist (ALKA)"),
    "description": lambda: tr("Allows steering while moving without a set cruise speed. On the Lexus ES, steering can continue after braking or CANCEL while cruise MAIN is on. Turn MAIN off to end ALKA. Stay attentive and ready to steer."),
    "brands": ["toyota", "hyundai", "honda", "volkswagen", "subaru", "mazda", "nissan", "ford"],
    "flags": "PERSISTENT",
    "param_type": "BOOL",
    "default": "0",
  },
]
