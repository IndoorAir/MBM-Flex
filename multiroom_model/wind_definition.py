# ############################################################################ #
#
# Copyright (c) 2025 Roberto Sommariva, Neil Butcher, Adrian Garcia,
# James Levine, Christian Pfrang.
#
# This file is part of MBM-Flex.
#
# MBM-Flex is free software: you can redistribute it and/or modify it under the
# terms of the GNU General Public License (https://www.gnu.org/licenses) as
# published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# A copy of the GPLv3 license can be found in the file `LICENSE` at the root of
# the MBM-Flex project.
#
# ############################################################################ #

from dataclasses import dataclass
import math
from typing import Tuple
from .time_dep_value import TimeDependentValue


@dataclass
class WindDefinition:
    """
        @brief A dataclass storing the information needed to determine and interpret wind speeds.
        The wind direction may be stored in radians or degrees, a bool indicates whether radians are used 
    """
    wind_speed: TimeDependentValue
    wind_direction: TimeDependentValue
    in_radians: bool = True

    def _direction_in_radians(self, direction: float) -> float:
        return direction if self.in_radians else math.radians(direction)

    def state_at_time(self, time: float) -> Tuple[float, float]:
        """
        Determine the wind speed and direction (in radians) at the given time.

        When both speed and direction are continuous, interpolation is performed
        in 2D wind-vector components so direction wraps cleanly across 0/2*pi and
        calm intervals (speed == 0) do not invent spurious intermediate directions.
        """
        # Preserve TimeDependentValue out-of-range checks and discontinuous semantics.
        scalar_speed = self.wind_speed.value_at_time(time)
        scalar_direction = self.wind_direction.value_at_time(time)
        if not self.wind_speed._continuous or not self.wind_direction._continuous:
            return scalar_speed, self._direction_in_radians(scalar_direction)

        knot_times = sorted(set(self.wind_speed.times()) | set(self.wind_direction.times()))
        if time in knot_times:
            direction_rad = self._direction_in_radians(scalar_direction) % (2.0 * math.pi)
            return scalar_speed, direction_rad

        for i in range(len(knot_times) - 1):
            t0 = knot_times[i]
            t1 = knot_times[i + 1]
            if t0 < time < t1:
                s0 = self.wind_speed.value_at_time(t0)
                theta0 = self._direction_in_radians(self.wind_direction.value_at_time(t0))
                s1 = self.wind_speed.value_at_time(t1)
                theta1 = self._direction_in_radians(self.wind_direction.value_at_time(t1))

                u0 = s0 * math.sin(theta0)
                v0 = s0 * math.cos(theta0)
                u1 = s1 * math.sin(theta1)
                v1 = s1 * math.cos(theta1)

                alpha = (time - t0) / (t1 - t0)
                u = u0 + (u1 - u0) * alpha
                v = v0 + (v1 - v0) * alpha

                speed = math.hypot(u, v)
                if speed <= 1e-12:
                    return 0.0, 0.0
                return speed, math.atan2(u, v) % (2.0 * math.pi)

        raise Exception("Invalid time")
