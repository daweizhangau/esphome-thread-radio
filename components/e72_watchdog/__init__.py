"""Makes the rules in e72_watchdog.h available to lambdas. The YAML package uses them."""

import esphome.config_validation as cv

CONFIG_SCHEMA = cv.Schema({})


async def to_code(config):
    pass
