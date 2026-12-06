"""Small SYNTHETIC trajectory fixture in the NGSIM column format (for tests and demos).

It is not NGSIM data. It reproduces the *schema* of the Lankershim trajectory file
(column names, units, codes) for a made-up four-arm intersection with Int_ID = 2, so
that every preprocessing step can be checked against hand-computable answers.

Geometry (feet, arbitrary origin): the intersection zone is the square |x|, |y| < 60;
records inside it carry Int_ID = 2, records outside carry Int_ID = 0. The approach from
the north runs along +y towards the entry point (0, 60) with Direction 4 (southbound),
and similarly S (Direction 2), E (Direction 3), W (Direction 1). Each vehicle moves at a
constant speed, optionally holds still for an interval at a given distance (a queue),
crosses 120 ft of intersection zone and then leaves the record (trip end).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

FT = 0.3048
BOX_FT = 60.0
ENTRY = {"N": (0.0, BOX_FT), "S": (0.0, -BOX_FT), "E": (BOX_FT, 0.0), "W": (-BOX_FT, 0.0)}
OUTWARD = {"N": (0.0, 1.0), "S": (0.0, -1.0), "E": (1.0, 0.0), "W": (-1.0, 0.0)}
DIRECTION = {"N": 4, "S": 2, "E": 3, "W": 1}
T0_MS = 1_118_935_680_000          # an arbitrary epoch-ms origin (whole second)


@dataclass
class SyntheticVehicle:
    vehicle_id: int
    approach: str
    t_first_s: float             # time of the first record
    first_dist_m: float          # distance to zone entry at the first record
    speed_mps: float = 10.0
    movement: int = 1
    lane_id: int = 1
    stop_at_m: float | None = None   # hold still at this distance ...
    stop_until_s: float | None = None  # ... until this time (if reached earlier)


def _trajectory(v: SyntheticVehicle, dt=0.1):
    """Return arrays (t_s, dist_m (negative inside the zone), speed_mps)."""
    box_m = 2 * BOX_FT * FT
    t, d, sp = [], [], []
    time, dist = v.t_first_s, v.first_dist_m
    while dist > -box_m:
        stopped = (v.stop_at_m is not None and v.stop_until_s is not None
                   and abs(dist - v.stop_at_m) < 1e-9 and time < v.stop_until_s - 1e-9)
        t.append(round(time, 1)), d.append(dist), sp.append(0.0 if stopped else v.speed_mps)
        if not stopped:
            nxt = dist - v.speed_mps * dt
            if v.stop_at_m is not None and dist > v.stop_at_m >= nxt and time < (v.stop_until_s or 0):
                nxt = v.stop_at_m
            dist = nxt
        time += dt
    return np.array(t), np.array(d), np.array(sp)


def make_records(vehicles):
    rows = []
    for v in vehicles:
        t, d, sp = _trajectory(v)
        ex, ey = ENTRY[v.approach]
        ux, uy = OUTWARD[v.approach]
        dft = d / FT
        x, y = ex + ux * dft, ey + uy * dft
        inside = d < 0
        rows.append(pd.DataFrame(dict(
            Vehicle_ID=v.vehicle_id,
            Frame_ID=np.round(t * 10).astype(int),
            Total_Frames=len(t),
            Global_Time=T0_MS + np.round(t * 1000).astype(np.int64),
            Local_X=0.0, Local_Y=0.0,
            Global_X=x, Global_Y=y,
            v_length=15.0, v_Width=6.0, v_Class=2,
            v_Vel=sp / FT, v_Acc=0.0,
            Lane_ID=np.where(inside, 0, v.lane_id),
            O_Zone=101, D_Zone=201,
            Int_ID=np.where(inside, 2, 0),
            Section_ID=0,
            Direction=DIRECTION[v.approach],
            Movement=v.movement,
            Preceding=0, Following=0, Space_Headway=0.0, Time_Headway=0.0,
            Location="lankershim")))
    return pd.concat(rows, ignore_index=True)


def default_fixture():
    """Hand-checkable scenario (times in seconds after T0, speeds 10 m/s unless noted).

    N: three through vehicles first seen 200 m out at t = 0, 5, 10 -> cross the 150 m
       detector at t = 5, 10, 15 and enter the zone at t = 20, 25, 30; plus one left
       turner (movement 2, excluded by default).
    S: one through vehicle first seen 200 m out at t = 2 that stops at 7.5 m from
       t = 21.25 until t = 40 (queued), and one first seen only 60 m out at t = 3
       (censored for the 150 m detector; enters at t = 9).
    E: one through vehicle first seen 50 m out (censored) at t = 4.
    W: Vehicle_ID 1 is *reused* (IDs repeat across NGSIM files): a W trip at t = 0 and
       an unrelated E trip later with the same ID (two trips).
    """
    V = SyntheticVehicle
    vs = [V(10, "N", 0.0, 200.0), V(11, "N", 5.0, 200.0, lane_id=2), V(12, "N", 10.0, 200.0),
          V(13, "N", 1.0, 200.0, movement=2, lane_id=11),
          V(20, "S", 2.0, 200.0, stop_at_m=7.5, stop_until_s=40.0), V(21, "S", 3.0, 60.0),
          V(30, "E", 4.0, 50.0),
          V(1, "W", 0.0, 160.0, speed_mps=16.0),
          V(1, "E", 30.0, 155.0, speed_mps=12.5)]
    return make_records(vs)
