#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-3.0-or-later
# SPDX-FileCopyrightText: Copyright CERN for the benefit of the SHiP Collaboration
"""Check that the decay products of a long-lived particle start on its line.

For every HNL, dark photon or RPV neutralino in a run_simScript.py output that
has decay products, the products have to start on the straight line through the
particle's production point along its momentum. When the record holds several
copies of the particle (QCD dark photons), the production point is that of the
first stored copy and the momentum that of the copy that decays.

This catches decay products that miss the beam offset of their mother (they
start a few centimetres off the line) and a decay vertex placed along the
momentum of another copy than the one that decays (up to metres off).
"""

import argparse
import sys

import ROOT
import shipRoot_conf

shipRoot_conf.configure()

LLP_PDG = (9900015, 4900023, 1000022)  # HNL, dark photon, RPV neutralino


def distance_to_line(start, mom, point):
    """Distance in cm of point from the line through start along mom."""
    d = point - start
    u = mom.Unit()
    return d.Cross(u).Mag()


def production_point(tracks, i):
    """Start of the first stored copy of particle i (each copy is the mother of the next)."""
    pdg = abs(tracks[i].GetPdgCode())
    while 0 <= tracks[i].GetMotherId() < len(tracks) and abs(tracks[tracks[i].GetMotherId()].GetPdgCode()) == pdg:
        i = tracks[i].GetMotherId()
    return ROOT.TVector3(tracks[i].GetStartX(), tracks[i].GetStartY(), tracks[i].GetStartZ())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("sim", help="run_simScript.py output (sim_*.root)")
    ap.add_argument("--tol", type=float, default=1e-3, help="largest distance allowed [cm]")
    args = ap.parse_args()

    f = ROOT.TFile.Open(args.sim)
    tree = f.Get("cbmsim")
    n_llp = n_products = 0
    worst = 0.0
    bad = []
    for iev, ev in enumerate(tree):
        tracks = list(ev.MCTrack)
        for i, t in enumerate(tracks):
            if abs(t.GetPdgCode()) not in LLP_PDG:
                continue
            products = [d for d in tracks if d.GetMotherId() == i]
            if not products or any(abs(d.GetPdgCode()) in LLP_PDG for d in products):
                continue  # no decay stored here, or an earlier copy of the particle
            start = production_point(tracks, i)
            mom = ROOT.TVector3(t.GetPx(), t.GetPy(), t.GetPz())
            n_llp += 1
            for d in products:
                dist = distance_to_line(start, mom, ROOT.TVector3(d.GetStartX(), d.GetStartY(), d.GetStartZ()))
                n_products += 1
                worst = max(worst, dist)
                if dist > args.tol:
                    bad.append((iev, i, d.GetPdgCode(), dist))

    print(f"{tree.GetEntries()} events, {n_llp} decays, {n_products} products; largest distance {worst:.2e} cm")
    if n_llp == 0:
        print("FAIL: no long-lived particle with stored decay products")
        return 1
    if bad:
        for iev, i, pdg, dist in bad[:10]:
            print(f"FAIL: event {iev}, particle {i}: product {pdg} starts {dist:.3g} cm off the line")
        return 1
    print("OK: all decay products start on the line of their mother")
    return 0


if __name__ == "__main__":
    sys.exit(main())
