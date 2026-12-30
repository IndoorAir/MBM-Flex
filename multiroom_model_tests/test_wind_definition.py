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

import math
import sys
import types
import unittest
from unittest.mock import patch

from multiroom_model.aperture import Side
from multiroom_model.aperture_calculations import transport_path_windspeed
from multiroom_model.time_dep_value import TimeDependentValue
from multiroom_model.transport_paths import TransportPath
from multiroom_model.wind_definition import WindDefinition


def _load_simulation_class():
    try:
        from multiroom_model.simulation import Simulation
        return Simulation
    except ModuleNotFoundError as exc:
        if exc.name != "inchempy" and not exc.name.startswith("inchempy."):
            raise
        inchempy_mod = types.ModuleType("inchempy")
        modules_mod = types.ModuleType("inchempy.modules")
        inchem_main_mod = types.ModuleType("inchempy.modules.inchem_main")
        inchem_main_mod.run_inchem = None
        inchem_main_class_mod = types.ModuleType("inchempy.modules.inchem_main_class")
        inchem_main_class_mod.InChemPyMainClass = object
        stubs = {
            "inchempy": inchempy_mod,
            "inchempy.modules": modules_mod,
            "inchempy.modules.inchem_main": inchem_main_mod,
            "inchempy.modules.inchem_main_class": inchem_main_class_mod,
        }
        with patch.dict(sys.modules, stubs):
            from multiroom_model.simulation import Simulation
            return Simulation


def _make_simulation(wind_definition):
    simulation_cls = _load_simulation_class()
    sim = simulation_cls.__new__(simulation_cls)
    sim._wind_definition = wind_definition
    return sim


class TestWindDefinition(unittest.TestCase):
    def assertAngleDegreesAlmostEqual(self, actual_radians, expected_degrees, places=9):
        actual_degrees = math.degrees(actual_radians) % 360.0
        expected_wrapped = expected_degrees % 360.0
        diff = (actual_degrees - expected_wrapped + 180.0) % 360.0 - 180.0
        self.assertAlmostEqual(diff, 0.0, places=places)

    def test_issue_53_calm_transitions_and_simulation_wind_state(self):
        speed = TimeDependentValue([(28800, 1.0), (32400, 0.0), (36000, 2.6)], continuous=True)
        direction = TimeDependentValue([(28800, 170.0), (32400, 0.0), (36000, 210.0)], continuous=True)
        wind_def = WindDefinition(speed, direction, in_radians=False)
        sim = _make_simulation(wind_def)

        # Exact knots preserve input values
        s0, d0 = wind_def.state_at_time(28800)
        self.assertAlmostEqual(s0, 1.0, places=9)
        self.assertAngleDegreesAlmostEqual(d0, 170.0)

        s_calm, _ = wind_def.state_at_time(32400)
        self.assertAlmostEqual(s_calm, 0.0, places=9)

        s_end, d_end = wind_def.state_at_time(36000)
        self.assertAlmostEqual(s_end, 2.6, places=9)
        self.assertAngleDegreesAlmostEqual(d_end, 210.0)

        # Midpoints must stay on the active vector direction instead of averaging with calm's 0 deg
        for state_fn in (wind_def.state_at_time, sim.wind_state):
            s_mid_1, d_mid_1 = state_fn(30600)
            self.assertAlmostEqual(s_mid_1, 0.5, places=9)
            self.assertAngleDegreesAlmostEqual(d_mid_1, 170.0)

            s_mid_2, d_mid_2 = state_fn(34200)
            self.assertAlmostEqual(s_mid_2, 1.3, places=9)
            self.assertAngleDegreesAlmostEqual(d_mid_2, 210.0)

        # Consistency with transport_path_windspeed (linear in vector projection)
        path = TransportPath(start=Side.Back, end=Side.Front, route=[])
        ws_28800 = transport_path_windspeed(path, s0, d0, 0.0)
        ws_32400 = transport_path_windspeed(path, s_calm, 0.0, 0.0)
        ws_36000 = transport_path_windspeed(path, s_end, d_end, 0.0)
        s_30600, d_30600 = sim.wind_state(30600)
        s_34200, d_34200 = sim.wind_state(34200)
        self.assertAlmostEqual(
            transport_path_windspeed(path, s_30600, d_30600, 0.0),
            0.5 * (ws_28800 + ws_32400),
            places=9,
        )
        self.assertAlmostEqual(
            transport_path_windspeed(path, s_34200, d_34200, 0.0),
            0.5 * (ws_32400 + ws_36000),
            places=9,
        )

    def test_wrap_around_zero_360(self):
        expected_speed = 2.0 * math.cos(math.radians(10.0))
        for start_deg, end_deg in ((350.0, 10.0), (10.0, 350.0)):
            speed = TimeDependentValue([(0.0, 2.0), (100.0, 2.0)], continuous=True)
            direction = TimeDependentValue([(0.0, start_deg), (100.0, end_deg)], continuous=True)
            wind_def = WindDefinition(speed, direction, in_radians=False)

            s, d = wind_def.state_at_time(50.0)
            self.assertAlmostEqual(s, expected_speed, places=9)
            self.assertAngleDegreesAlmostEqual(d, 0.0)

    def test_same_direction_changing_speed(self):
        speed = TimeDependentValue([(0.0, 2.0), (100.0, 6.0)], continuous=True)
        direction = TimeDependentValue([(0.0, 120.0), (100.0, 120.0)], continuous=True)
        wind_def = WindDefinition(speed, direction, in_radians=False)

        s, d = wind_def.state_at_time(25.0)
        self.assertAlmostEqual(s, 3.0, places=9)
        self.assertAngleDegreesAlmostEqual(d, 120.0)

        s_mid, d_mid = wind_def.state_at_time(50.0)
        self.assertAlmostEqual(s_mid, 4.0, places=9)
        self.assertAngleDegreesAlmostEqual(d_mid, 120.0)

    def test_opposite_directions_equal_speed_cancel(self):
        speed = TimeDependentValue([(0.0, 2.0), (100.0, 2.0)], continuous=True)
        direction = TimeDependentValue([(0.0, 90.0), (100.0, 270.0)], continuous=True)
        wind_def = WindDefinition(speed, direction, in_radians=False)

        s, d = wind_def.state_at_time(50.0)
        self.assertEqual(s, 0.0)
        self.assertEqual(d, 0.0)

    def test_radians_and_degrees_equivalence(self):
        times = [0.0, 3600.0, 7200.0]
        speeds = [1.5, 0.0, 3.0]
        dirs_deg = [350.0, 45.0, 20.0]
        dirs_rad = [math.radians(v) for v in dirs_deg]

        wind_deg = WindDefinition(
            TimeDependentValue(list(zip(times, speeds)), continuous=True),
            TimeDependentValue(list(zip(times, dirs_deg)), continuous=True),
            in_radians=False,
        )
        wind_rad = WindDefinition(
            TimeDependentValue(list(zip(times, speeds)), continuous=True),
            TimeDependentValue(list(zip(times, dirs_rad)), continuous=True),
            in_radians=True,
        )

        for t in (0.0, 900.0, 1800.0, 3600.0, 5400.0, 7200.0):
            s_deg, d_deg = wind_deg.state_at_time(t)
            s_rad, d_rad = wind_rad.state_at_time(t)
            self.assertAlmostEqual(s_deg, s_rad, places=12)
            self.assertAlmostEqual(d_deg, d_rad, places=12)

    def test_discontinuous_preserves_step_semantics(self):
        speed = TimeDependentValue([(0.0, 1.0), (100.0, 3.0)], continuous=False)
        direction = TimeDependentValue([(0.0, 350.0), (100.0, 10.0)], continuous=False)
        wind_def = WindDefinition(speed, direction, in_radians=False)

        s, d = wind_def.state_at_time(50.0)
        self.assertAlmostEqual(s, 1.0, places=9)
        self.assertAngleDegreesAlmostEqual(d, 350.0)

        # Mixed continuous/discontinuous also preserves existing scalar behavior
        speed_cont = TimeDependentValue([(0.0, 1.0), (100.0, 3.0)], continuous=True)
        mixed = WindDefinition(speed_cont, direction, in_radians=False)
        s_mixed, d_mixed = mixed.state_at_time(50.0)
        self.assertAlmostEqual(s_mixed, 2.0, places=9)
        self.assertAngleDegreesAlmostEqual(d_mixed, 350.0)

    def test_out_of_range_times_raise(self):
        speed = TimeDependentValue([(10.0, 1.0), (20.0, 2.0)], continuous=True)
        direction = TimeDependentValue([(10.0, 90.0), (20.0, 180.0)], continuous=True)
        wind_def = WindDefinition(speed, direction, in_radians=False)

        with self.assertRaises(Exception) as early_ctx:
            wind_def.state_at_time(9.0)
        self.assertIn("too early", str(early_ctx.exception).lower())

        with self.assertRaises(Exception) as late_ctx:
            wind_def.state_at_time(21.0)
        self.assertIn("too late", str(late_ctx.exception).lower())

    def test_unequal_knot_timestamps(self):
        # Speed changes linearly from 0 to 4 over [0, 100]; direction changes from 0 to 90 at t=50..100
        speed = TimeDependentValue([(0.0, 0.0), (100.0, 4.0)], continuous=True)
        direction = TimeDependentValue([(0.0, 0.0), (50.0, 0.0), (100.0, 90.0)], continuous=True)
        wind_def = WindDefinition(speed, direction, in_radians=False)

        # At t=25 (within [0, 50]), speed=1.0, dir=0.0
        s1, d1 = wind_def.state_at_time(25.0)
        self.assertAlmostEqual(s1, 1.0, places=9)
        self.assertAngleDegreesAlmostEqual(d1, 0.0)

        # At t=75 (midpoint of [50, 100]): endpoints (2, 0 deg) and (4, 90 deg) -> u=2, v=1
        s2, d2 = wind_def.state_at_time(75.0)
        self.assertAlmostEqual(s2, math.hypot(2.0, 1.0), places=9)
        self.assertAlmostEqual(d2, math.atan2(2.0, 1.0), places=9)

    def test_single_point_series(self):
        wind_def = WindDefinition(
            TimeDependentValue([(0.0, 1.5)], continuous=True),
            TimeDependentValue([(0.0, 90.0)], continuous=True),
            in_radians=False,
        )
        s, d = wind_def.state_at_time(0.0)
        self.assertAlmostEqual(s, 1.5, places=9)
        self.assertAngleDegreesAlmostEqual(d, 90.0)

        with self.assertRaises(Exception):
            wind_def.state_at_time(1.0)

    def test_simulation_wind_state_none(self):
        sim = _make_simulation(None)
        self.assertEqual(sim.wind_state(123.0), (0, 0))


if __name__ == "__main__":
    unittest.main()
