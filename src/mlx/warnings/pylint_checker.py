# SPDX-License-Identifier: Apache-2.0

import re
from math import isfinite

from .exceptions import WarningsConfigError
from .warnings_checker import WarningsChecker, substitute_envvar


class PylintChecker(WarningsChecker):
    """Count Pylint ratings below a configured minimum score."""

    name = "pylint"
    _rating = re.compile(
        r"^Your code has been rated at (?P<score>-?[0-9]+(?:\.[0-9]+)?)/10(?=\s|$)",
        re.MULTILINE,
    )

    def __init__(self, verbose, output):
        super().__init__(verbose, output)
        self.minimum_score = 10.0
        self._found_score = False

    def parse_config(self, config):
        super().parse_config(config)
        substitute_envvar(config, {"min_score"})
        value = config.get("min_score", self.minimum_score)
        try:
            self.minimum_score = float(value)
        except (OverflowError, TypeError, ValueError) as err:
            raise WarningsConfigError("Pylint min_score must be a finite score.") from err
        if not isfinite(self.minimum_score):
            raise WarningsConfigError("Pylint min_score must be a finite score.")

    def check(self, content):
        for match in self._rating.finditer(content):
            score = float(match.group("score"))
            if not isfinite(score):
                continue
            self._found_score = True
            if self._is_excluded(match.group()):
                continue
            if score < self.minimum_score:
                self.count += 1
                message = f"score {score:g}/10 is below the minimum {self.minimum_score:g}/10."
                self.logger.warning(message)
                self.logger.debug(message)
            else:
                self.logger.info(f"score {score:g}/10 meets the minimum {self.minimum_score:g}/10.")

    def return_check_limits(self):
        if not self._found_score:
            self.logger.error("No Pylint score was found in the input.")
            return 1
        return super().return_check_limits()
