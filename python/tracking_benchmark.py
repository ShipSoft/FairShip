#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-3.0-or-later
# SPDX-FileCopyrightText: Copyright CERN for the benefit of the SHiP Collaboration

"""Tracking performance benchmark metrics for straw tube spectrometer.

Computes track finding efficiency, clone rate, ghost rate, and resolution
metrics by comparing MC truth with reconstructed tracks. Designed to
establish a GenFit baseline and later measure ACTS performance.
"""

from __future__ import annotations

import json
import logging
import math
from array import array
from collections import Counter, defaultdict
from itertools import combinations
from typing import Any

import ROOT
from rootUtils import get_particle, is_known_particle
from shipTrackAccess import get_tracks, track_info, uses_acts

ROOT.gROOT.SetBatch(True)

logger = logging.getLogger(__name__)


def wilson_interval(k: int, n: int) -> float | None:
    """Wilson score interval half-width for a binomial proportion.

    Parameters
    ----------
    k : int
        Number of successes.
    n : int
        Number of trials.

    Returns
    -------
    float or None
        Half-width of the 68% Wilson score interval (~1 sigma),
        or None if n == 0 (undefined proportion).
    """
    if n == 0:
        return None
    z = 1.0  # 1-sigma
    p = k / n
    denom = 1 + z**2 / n
    spread = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denom
    return spread


def _round_or_none(value: float | None, ndigits: int = 6) -> float | None:
    """Round a value, passing through None unchanged."""
    return round(value, ndigits) if value is not None else None


class TrackingBenchmark:
    """Compute tracking benchmark metrics from simulation and reconstruction files.

    Parameters
    ----------
    sim_file : str
        Path to MC simulation ROOT file (contains cbmsim tree).
    reco_file : str
        Path to reconstruction ROOT file (contains ship_reco_sim tree).
    geo_file : str
        Path to geometry ROOT file.
    purity_cut : float
        Minimum hit purity fraction for a reco track to be considered matched.
    min_hits : int
        Minimum number of straw hits for reconstructibility.
    min_stations : int
        Minimum number of tracking stations crossed for reconstructibility.
    primary_only : bool
        Count only primary particles as reconstructible. Set to False for
        samples whose tracks of interest are secondaries, such as HNL
        daughters.
    straw_purity : bool
        Attribute a hit to every MC track that crossed its straw, not only to
        the one whose hit was recorded (the earliest). In busy events tracks
        share straws, and a correct track would otherwise look impure.
    """

    def __init__(
        self,
        sim_file: str,
        reco_file: str,
        geo_file: str,
        purity_cut: float = 0.70,
        min_hits: int = 25,
        min_stations: int = 3,
        primary_only: bool = True,
        straw_purity: bool = False,
    ) -> None:
        self.purity_cut = purity_cut
        self.min_hits = min_hits
        self.min_stations = min_stations
        self.primary_only = primary_only
        self.straw_purity = straw_purity
        # Per event: MC tracks that crossed each straw
        self._straw_crossers: dict[int, set[int]] = {}

        self.f_sim = ROOT.TFile.Open(sim_file, "read")
        self.sim_tree = self.f_sim["cbmsim"]

        self.f_reco = ROOT.TFile.Open(reco_file, "read")
        self.reco_tree = self.f_reco["ship_reco_sim"]

        self.f_geo = ROOT.TFile.Open(geo_file, "read")

        self.PDG = ROOT.TDatabasePDG.Instance()

        self.metrics: dict[str, Any] = {}
        self._histos: dict[str, Any] = {}
        # Per-event index over strawtubesPoint, rebuilt each event.
        self._straw_index: dict[int, dict[str, Any]] = {}

    def _build_straw_index(self) -> dict[int, dict[str, Any]]:
        """Build a per-event index over strawtubesPoint.

        Maps MC track id -> {n_hits, stations, first}, where ``first`` holds the
        (px, py, pz, x, y, z) of the first straw hit for that track. One pass
        replaces the repeated full-branch scans in the reconstructibility and
        truth-lookup helpers.
        """
        index: dict[int, dict[str, Any]] = {}
        for hit in self.sim_tree.strawtubesPoint:
            tid = hit.GetTrackID()
            station = int(hit.GetDetectorID() // 1_000_000)
            entry = index.get(tid)
            if entry is None:
                index[tid] = {
                    "n_hits": 1,
                    "stations": {station},
                    "first": (
                        hit.GetPx(),
                        hit.GetPy(),
                        hit.GetPz(),
                        hit.GetX(),
                        hit.GetY(),
                        hit.GetZ(),
                    ),
                }
            else:
                entry["n_hits"] += 1
                entry["stations"].add(station)
        return index

    def _is_reconstructible(self, mc_track_id: int) -> bool:
        """Check if an MC particle meets reconstructibility criteria.

        A particle is reconstructible if it is charged (and primary, unless
        primary_only is False) with hits in >= min_stations tracking stations
        and >= min_hits total straw hits.
        """
        mc_track = self.sim_tree.MCTrack[mc_track_id]

        # Must be primary (no mother)
        if self.primary_only and mc_track.GetMotherId() >= 0:
            return False

        # Must be charged
        pdg_code = mc_track.GetPdgCode()
        if not is_known_particle(pdg_code) or get_particle(pdg_code).Charge() == 0:
            return False

        # Hit counts come from the per-event straw index (built once per event).
        entry = self._straw_index.get(mc_track_id)
        n_hits = entry["n_hits"] if entry else 0
        n_stations = len(entry["stations"]) if entry else 0
        return n_hits >= self.min_hits and n_stations >= self.min_stations

    def _get_ptruth_first(self, mc_track_id: int) -> tuple[float, float, float, float]:
        """Get MC truth momentum at the first straw hit.

        Follows the pattern from macro/ShipAna.py:getPtruthFirst().
        """
        entry = self._straw_index.get(mc_track_id)
        if entry is None:
            return -1.0, -1.0, -1.0, -1.0
        px, py, pz = entry["first"][:3]
        p = math.sqrt(px**2 + py**2 + pz**2)
        return p, px, py, pz

    def _get_truth_pos_first(self, mc_track_id: int) -> tuple[float, float, float]:
        """Get MC truth position at the first straw hit."""
        entry = self._straw_index.get(mc_track_id)
        if entry is None:
            return 0.0, 0.0, 0.0
        return entry["first"][3:6]

    def _get_truth_slopes(self, mc_track_id: int) -> tuple[float, float]:
        """Get MC truth track slopes tx=px/pz, ty=py/pz at first straw hit."""
        entry = self._straw_index.get(mc_track_id)
        if entry is None:
            return 0.0, 0.0
        px, py, pz = entry["first"][:3]
        if abs(pz) > 1e-10:
            return px / pz, py / pz
        return 0.0, 0.0

    def _fracMCsame(self, reco_track_idx: int) -> tuple[float, int]:
        """Get the hit purity and dominant MC track ID for a reco track.

        Uses the Tracklets branch to access hit indices, then checks
        which MC track contributed most hits.
        """
        tracklet = self.reco_tree.Tracklets[reco_track_idx]
        hit_indices = tracklet.getList()

        track_counts: dict[int, int] = {}
        n_hits = 0
        for idx in hit_indices:
            point = self.sim_tree.strawtubesPoint[idx]
            owners = (
                self._straw_crossers.get(point.GetDetectorID(), {point.GetTrackID()})
                if self.straw_purity
                else (point.GetTrackID(),)
            )
            for mc_id in owners:
                track_counts[mc_id] = track_counts.get(mc_id, 0) + 1
            n_hits += 1

        if not track_counts:
            return 0.0, -999

        tmax = max(track_counts, key=track_counts.__getitem__)
        frac = track_counts[tmax] / n_hits if n_hits > 0 else 0.0
        return frac, tmax

    @staticmethod
    def _fraction(k: int, n: int) -> dict[str, Any]:
        return {
            "value": _round_or_none(k / n if n > 0 else None),
            "uncertainty": _round_or_none(wilson_interval(k, n)),
            "compare": "statistical",
        }

    @staticmethod
    def _width(histogram, n_replicas: int = 200) -> dict[str, Any]:
        """Half-width of the central 68% of a distribution, robust to tails.

        The uncertainty is the spread of the half-width over Poisson
        replicas of the histogram (a bootstrap of the entries).
        """
        if histogram.GetEntries() < 10:
            return {"value": None, "compare": "statistical"}
        probabilities = array("d", [0.16, 0.5, 0.84])

        def quantiles(h):
            q = array("d", [0.0, 0.0, 0.0])
            h.GetQuantiles(3, q, probabilities)
            return q

        q = quantiles(histogram)
        width = (q[2] - q[0]) / 2
        rng = ROOT.TRandom3(12345)
        replica = histogram.Clone(f"{histogram.GetName()}_replica")
        replica.SetDirectory(0)
        widths = []
        for _ in range(n_replicas):
            for i in range(histogram.GetNbinsX() + 2):
                replica.SetBinContent(i, rng.Poisson(histogram.GetBinContent(i)))
            r = quantiles(replica)
            widths.append((r[2] - r[0]) / 2)
        mean = sum(widths) / n_replicas
        spread = math.sqrt(sum((w - mean) ** 2 for w in widths) / (n_replicas - 1))
        return {
            "value": round(width, 6),
            "uncertainty": round(spread, 6),
            "median": round(q[1], 6),
            "rms": round(histogram.GetRMS(), 6),
            "compare": "statistical",
        }

    def _rates(self, stats: dict[str, int]) -> dict[str, Any]:
        """Efficiency, clone and ghost rates and vertex efficiency of a subset of events."""
        return {
            "n_events": {"value": stats["n_events"], "compare": "exact"},
            "n_reconstructible": {"value": stats["n_reconstructible"], "compare": "exact"},
            "efficiency": self._fraction(stats["n_matched_mc"], stats["n_reconstructible"]),
            "clone_rate": self._fraction(stats["n_clone_reco"], stats["n_matched_reco"]),
            "ghost_rate": self._fraction(stats["n_total_reco"] - stats["n_matched_reco"], stats["n_total_reco"]),
            "vertex_efficiency": self._fraction(stats["n_found_vertices"], stats["n_truth_vertices"]),
        }

    def _vertex_metrics(self, stats: dict[str, Any]) -> dict[str, Any]:
        self._vertex_histos = {name: stats[name] for name in stats if name.startswith("h_")}
        return {
            "n_truth_vertices": {"value": stats["n_truth_vertices"], "compare": "exact"},
            "n_candidates": {"value": stats["n_candidates"], "compare": "exact"},
            # truth vertices with at least one matched candidate
            "vertex_efficiency": self._fraction(stats["n_found_vertices"], stats["n_truth_vertices"]),
            # opposite-charge pairs of reconstructible tracks that are both
            # daughters of a candidate matched to their vertex, duplicates
            # included
            "pair_efficiency": self._fraction(stats["n_found_pairs"], stats["n_findable_pairs"]),
            # candidates that are not a distinct true vertex: fakes and
            # duplicates, such as two pairs of tracks of one vertex
            "fake_rate": self._fraction(stats["n_candidates"] - stats["n_found_vertices"], stats["n_candidates"]),
            # daughters of matched candidates that come from the matched
            # vertex, reconstructible or not; a clone (a second daughter of
            # the same MC track) counts as impure
            "daughter_purity": self._fraction(stats["n_true_daughters"], stats["n_daughters"]),
            # reconstructible tracks of found vertices that are daughters of the
            # matched candidate
            "vertex_track_efficiency": self._fraction(stats["n_found_vertex_tracks"], stats["n_vertex_tracks"]),
            "vertex_dx_width": self._width(stats["h_vtx_dx"]),
            "vertex_dy_width": self._width(stats["h_vtx_dy"]),
            "vertex_dz_width": self._width(stats["h_vtx_dz"]),
            "mass_rel_width": self._width(stats["h_mass_rel"]),
            "doca": self._width(stats["h_doca"]),
        }

    def _truth_charge(self, mc_track_id: int) -> float:
        particle = self.PDG.GetParticle(self.sim_tree.MCTrack[mc_track_id].GetPdgCode())
        return particle.Charge() / 3.0 if particle else 0.0

    def _truth_vertices(self, reconstructible_ids: set[int]) -> dict[tuple, list[int]]:
        """Group reconstructible MC tracks by their production vertex.

        Only vertices with at least one opposite-charge pair of
        reconstructible tracks are returned: the GenFit vertexing only makes
        candidates of such pairs, and the ACTS vertexing is measured against
        the same vertices.
        """
        groups: dict[tuple, list[int]] = defaultdict(list)
        for mc_id in reconstructible_ids:
            groups[self._production_vertex(mc_id)].append(mc_id)
        return {key: ids for key, ids in groups.items() if self._opposite_pairs(ids)}

    def _production_vertex(self, mc_id: int) -> tuple:
        """Production vertex of an MC track, rounded so that its daughters share it."""
        mc = self.sim_tree.MCTrack[mc_id]
        return (round(mc.GetStartX(), 3), round(mc.GetStartY(), 3), round(mc.GetStartZ(), 3))

    def _opposite_pairs(self, mc_ids: list[int]) -> list[tuple[int, int]]:
        return [(a, b) for a, b in combinations(mc_ids, 2) if self._truth_charge(a) * self._truth_charge(b) < 0]

    def _evaluate_vertices(self, reconstructible_ids: set[int], stats: dict[str, Any]) -> None:
        """Match this event's vertex candidates (Particles) to MC truth vertices.

        A candidate has any number of daughters. Those that pass the purity
        cut are matched to MC tracks, and the candidate is matched to the
        truth vertex from which at least two different of these MC tracks
        come, the one with the most if there are several. Only the first
        candidate matched to a truth vertex counts as found; the others are
        duplicates, but the pairs of reconstructible tracks they contain still
        count as found. A daughter is pure if it comes from the matched
        vertex, whether or not its MC track is reconstructible. Each MC track
        counts once, so a clone (a second daughter of the same MC track)
        counts as impure: it is a defect of the candidate that the other
        vertex metrics do not show. Updates the counters and histograms in
        ``stats``.
        """
        truth = self._truth_vertices(reconstructible_ids)
        vertex_of = {mc_id: key for key, ids in truth.items() for mc_id in ids}
        stats["n_truth_vertices"] += len(truth)
        stats["n_findable_pairs"] += sum(len(self._opposite_pairs(ids)) for ids in truth.values())
        found_vertices: set[tuple] = set()
        found_pairs: set[frozenset[int]] = set()
        particles = getattr(self.reco_tree, "Particles", None)
        for particle in particles if particles is not None else []:
            stats["n_candidates"] += 1
            stats["h_doca"].Fill(particle.GetDoca())
            daughters = list(particle.GetDaughters())
            mc_ids = set()
            for daughter in daughters:
                frac, mc_id = self._fracMCsame(daughter)
                if frac >= self.purity_cut:
                    mc_ids.add(mc_id)
            by_vertex = Counter(vertex_of[mc_id] for mc_id in mc_ids if mc_id in vertex_of)
            if not by_vertex:
                continue
            key, n_from_key = by_vertex.most_common(1)[0]
            if n_from_key < 2:
                continue
            from_key = [mc_id for mc_id in mc_ids if vertex_of.get(mc_id) == key]
            found_pairs.update(frozenset(pair) for pair in self._opposite_pairs(from_key))
            if key in found_vertices:
                continue
            found_vertices.add(key)
            from_vertex = [mc_id for mc_id in mc_ids if self._production_vertex(mc_id) == key]
            stats["n_daughters"] += len(daughters)
            stats["n_true_daughters"] += len(from_vertex)
            stats["n_found_vertex_tracks"] += len(from_key)
            stats["n_vertex_tracks"] += len(truth[key])

            vertex = ROOT.TLorentzVector()
            particle.ProductionVertex(vertex)
            stats["h_vtx_dx"].Fill(vertex.X() - key[0])
            stats["h_vtx_dy"].Fill(vertex.Y() - key[1])
            stats["h_vtx_dz"].Fill(vertex.Z() - key[2])

            # Mass with the masses the reconstruction assumed, against the
            # true mass of the matched daughters, if they are all from the
            # vertex
            if len(from_vertex) == len(daughters):
                p_reco = particle.GetMomentum()
                p_true = ROOT.TLorentzVector()
                for mc_id in from_vertex:
                    mc_p = ROOT.TLorentzVector()
                    self.sim_tree.MCTrack[mc_id].Get4Momentum(mc_p)
                    p_true += mc_p
                if p_true.M() > 0:
                    stats["h_mass_rel"].Fill((p_reco.M() - p_true.M()) / p_true.M())

        stats["n_found_pairs"] += len(found_pairs)
        stats["n_found_vertices"] += len(found_vertices)

    def compute_metrics(self) -> dict[str, Any]:
        """Run the full benchmark analysis over all events.

        Returns
        -------
        dict
            Dictionary of metrics compatible with compare_metrics.py format.
        """
        n_events = self.sim_tree.GetEntries()
        n_reco_events = self.reco_tree.GetEntries()
        if n_events != n_reco_events:
            print(f"WARNING: sim has {n_events} events, reco has {n_reco_events}")
        n_events = min(n_events, n_reco_events)

        # Book histograms
        h_dp_over_p = ROOT.TH1D(
            "h_dp_over_p",
            "Momentum resolution;(p_{reco} #minus p_{truth}) / p_{truth};Entries",
            100,
            -0.5,
            0.5,
        )
        h_dp_vs_p = ROOT.TH2D(
            "h_dp_vs_p",
            "Momentum resolution vs p_{truth};p_{truth} [GeV/c];(p_{reco} #minus p_{truth}) / p_{truth}",
            50,
            0,
            120,
            100,
            -0.5,
            0.5,
        )
        h_dx = ROOT.TH1D(
            "h_dx",
            "x resolution at first hit;x_{reco} #minus x_{truth} [cm];Entries",
            100,
            -5.0,
            5.0,
        )
        h_dy = ROOT.TH1D(
            "h_dy",
            "y resolution at first hit;y_{reco} #minus y_{truth} [cm];Entries",
            100,
            -5.0,
            5.0,
        )
        h_dtx = ROOT.TH1D(
            "h_dtx",
            "Slope t_{x} resolution;t_{x,reco} #minus t_{x,truth} (t_{x} = p_{x}/p_{z});Entries",
            100,
            -0.01,
            0.01,
        )
        h_dty = ROOT.TH1D(
            "h_dty",
            "Slope t_{y} resolution;t_{y,reco} #minus t_{y,truth} (t_{y} = p_{y}/p_{z});Entries",
            100,
            -0.01,
            0.01,
        )
        h_hit_residual = ROOT.TH1D(
            "h_hit_residual",
            "Unbiased hit residual;drift distance residual [cm];Entries",
            100,
            -0.2,
            0.2,
        )
        h_hit_pull = ROOT.TH1D(
            "h_hit_pull",
            "Unbiased hit pull;(residual) / #sigma;Entries",
            100,
            -5.0,
            5.0,
        )
        h_chi2ndf = ROOT.TH1D("h_chi2ndf", "#chi^{2}/ndf;#chi^{2}/ndf;Entries", 100, 0, 20)
        h_p_truth = ROOT.TH1D("h_p_truth", "p_{truth} (reconstructible);p [GeV/c];Entries", 50, 0, 120)
        h_p_matched = ROOT.TH1D("h_p_matched", "p_{truth} (matched);p [GeV/c];Entries", 50, 0, 120)
        h_p_correct_charge = ROOT.TH1D("h_p_correct_charge", "p_{truth} (correct charge);p [GeV/c];Entries", 50, 0, 120)
        h_p_wrong_charge = ROOT.TH1D("h_p_wrong_charge", "p_{truth} (wrong charge);p [GeV/c];Entries", 50, 0, 120)

        # Counters
        n_reconstructible = 0
        n_matched_mc = 0  # reconstructible MC particles with >= 1 matched reco track
        n_total_reco = 0
        n_matched_reco = 0  # reco tracks passing purity cut
        n_clone_reco = 0  # extra matches beyond the first for same MC particle
        n_correct_charge = 0
        n_wrong_charge = 0

        acts_mode = uses_acts(self.reco_tree)

        # Per event multiplicity (number of reconstructible tracks)
        by_multiplicity: dict[int, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        vertex_stats: dict[str, Any] = defaultdict(int)
        vertex_stats["h_vtx_dx"] = ROOT.TH1D("h_vtx_dx", "Vertex x;x_{reco} #minus x_{truth} [cm];Entries", 1000, -5, 5)
        vertex_stats["h_vtx_dy"] = ROOT.TH1D("h_vtx_dy", "Vertex y;y_{reco} #minus y_{truth} [cm];Entries", 1000, -5, 5)
        vertex_stats["h_vtx_dz"] = ROOT.TH1D(
            "h_vtx_dz", "Vertex z;z_{reco} #minus z_{truth} [cm];Entries", 1000, -200, 200
        )
        vertex_stats["h_doca"] = ROOT.TH1D("h_doca", "Vertex candidate DOCA;DOCA [cm];Entries", 200, 0, 10)
        vertex_stats["h_mass_rel"] = ROOT.TH1D(
            "h_mass_rel", "Candidate mass;(m_{reco} #minus m_{truth}) / m_{truth};Entries", 1000, -0.5, 0.5
        )

        for i_event in range(n_events):
            self.sim_tree.GetEvent(i_event)
            self.reco_tree.GetEvent(i_event)
            self._straw_index = self._build_straw_index()
            self._straw_crossers = defaultdict(set)
            for point in self.sim_tree.strawtubesPoint:
                self._straw_crossers[point.GetDetectorID()].add(point.GetTrackID())

            # Find reconstructible MC particles
            reconstructible_ids: set[int] = set()
            n_mc_tracks = len(self.sim_tree.MCTrack)
            for mc_id in range(n_mc_tracks):
                if self._is_reconstructible(mc_id):
                    reconstructible_ids.add(mc_id)
                    p_truth, _, _, _ = self._get_ptruth_first(mc_id)
                    if p_truth > 0:
                        h_p_truth.Fill(p_truth)

            n_reconstructible += len(reconstructible_ids)
            counts_before = (n_matched_mc, n_total_reco, n_matched_reco, n_clone_reco)

            # Match reco tracks to MC
            reco_tracks = get_tracks(self.reco_tree)
            n_reco = reco_tracks.size()
            n_total_reco += n_reco

            # Track which MC particles have been matched in this event
            matched_mc_this_event: set[int] = set()

            for i_reco in range(n_reco):
                track = reco_tracks[i_reco]
                info = track_info(track, acts_mode)
                if not info.converged:
                    continue

                ndf = info.ndf
                if ndf <= 0:
                    continue
                chi2 = info.chi2 / ndf
                h_chi2ndf.Fill(chi2)

                # Use fitTrack2MC for the MC link (already computed by fracMCsame)
                mc_id = self.reco_tree.fitTrack2MC[i_reco]

                # Recompute purity to apply our cut
                frac, dominant_id = self._fracMCsame(i_reco)
                if self.straw_purity:
                    mc_id = dominant_id

                if frac < self.purity_cut:
                    # Ghost track
                    continue

                n_matched_reco += 1

                if mc_id in reconstructible_ids:
                    if mc_id in matched_mc_this_event:
                        # Clone: don't fill resolution / charge-ID / residuals
                        n_clone_reco += 1
                        continue
                    matched_mc_this_event.add(mc_id)

                    # Resolution histograms (use first match only for resolution)
                    p_truth, _, _, _ = self._get_ptruth_first(mc_id)
                    x_t, y_t, _ = self._get_truth_pos_first(mc_id)
                    tx_t, ty_t = self._get_truth_slopes(mc_id)

                    if p_truth > 0 and info.mom is not None and info.pos is not None:
                        p_reco = info.mom.Mag()

                        dp_over_p = (p_reco - p_truth) / p_truth
                        h_dp_over_p.Fill(dp_over_p)
                        h_dp_vs_p.Fill(p_truth, dp_over_p)

                        h_dx.Fill(info.pos.X() - x_t)
                        h_dy.Fill(info.pos.Y() - y_t)

                        pz_reco = info.mom.Z()
                        if abs(pz_reco) > 1e-10:
                            tx_reco = info.mom.X() / pz_reco
                            ty_reco = info.mom.Y() / pz_reco
                            h_dtx.Fill(tx_reco - tx_t)
                            h_dty.Fill(ty_reco - ty_t)

                        h_p_matched.Fill(p_truth)

                        # Charge identification
                        q_reco = track.charge() if acts_mode else track.getFittedState().getCharge()
                        mc_pdg = self.sim_tree.MCTrack[mc_id].GetPdgCode()
                        mc_particle = self.PDG.GetParticle(mc_pdg)
                        if mc_particle:
                            q_truth = mc_particle.Charge() / 3.0
                            if q_reco * q_truth > 0:
                                n_correct_charge += 1
                                h_p_correct_charge.Fill(p_truth)
                            else:
                                n_wrong_charge += 1
                                h_p_wrong_charge.Fill(p_truth)

                    # Per-hit unbiased residuals and pulls
                    if acts_mode:
                        for res_val in track.GetResiduals():
                            h_hit_residual.Fill(res_val)
                        for pull_val in track.GetPulls():
                            if pull_val != -999.0:
                                h_hit_pull.Fill(pull_val)
                    else:
                        n_meas = track.getNumPointsWithMeasurement()
                        for i_hit in range(n_meas):
                            try:
                                tp = track.getPointWithMeasurement(i_hit)
                                fitter_info = tp.getFitterInfo()
                                # A point without fitter info gives a null pointer: falsy, but not None.
                                if not fitter_info:
                                    continue
                                res = fitter_info.getResidual()
                                # Index 0: 1D residual (straw drift-distance measurement)
                                res_val = res.getState()(0)
                                res_cov = res.getCov()(0, 0)
                                h_hit_residual.Fill(res_val)
                                if res_cov > 0:
                                    h_hit_pull.Fill(res_val / math.sqrt(res_cov))
                            except (ROOT.genfit.Exception, AttributeError, IndexError) as e:
                                logger.debug("Skipping hit %d: %s", i_hit, e)
                                continue

            n_matched_mc += len(matched_mc_this_event)

            bin_stats = by_multiplicity[len(reconstructible_ids)]
            bin_stats["n_events"] += 1
            bin_stats["n_reconstructible"] += len(reconstructible_ids)
            counts_after = (n_matched_mc, n_total_reco, n_matched_reco, n_clone_reco)
            for name, before, after in zip(
                ("n_matched_mc", "n_total_reco", "n_matched_reco", "n_clone_reco"),
                counts_before,
                counts_after,
                strict=True,
            ):
                bin_stats[name] += after - before

            vertices_before = (vertex_stats["n_truth_vertices"], vertex_stats["n_found_vertices"])
            self._evaluate_vertices(reconstructible_ids, vertex_stats)
            bin_stats["n_truth_vertices"] += vertex_stats["n_truth_vertices"] - vertices_before[0]
            bin_stats["n_found_vertices"] += vertex_stats["n_found_vertices"] - vertices_before[1]

        # Compute metrics (None when denominator is zero)
        n_ghost_reco = n_total_reco - n_matched_reco

        efficiency = n_matched_mc / n_reconstructible if n_reconstructible > 0 else None
        efficiency_unc = wilson_interval(n_matched_mc, n_reconstructible)

        clone_rate = n_clone_reco / n_matched_reco if n_matched_reco > 0 else None
        clone_rate_unc = wilson_interval(n_clone_reco, n_matched_reco)

        ghost_rate = n_ghost_reco / n_total_reco if n_total_reco > 0 else None
        ghost_rate_unc = wilson_interval(n_ghost_reco, n_total_reco)

        # Fit dp/p with Gaussian
        dp_p_sigma: float | None = None
        dp_p_sigma_unc: float | None = None
        if h_dp_over_p.GetEntries() > 0:
            dp_p_sigma = h_dp_over_p.GetRMS()
            dp_p_sigma_unc = h_dp_over_p.GetRMSError()
            if h_dp_over_p.GetEntries() > 20:
                fit_result = h_dp_over_p.Fit("gaus", "QS")
                if fit_result and int(fit_result) == 0:
                    dp_p_sigma = fit_result.Parameter(2)
                    dp_p_sigma_unc = fit_result.ParError(2)

        # Charge-ID efficiency
        n_charge_total = n_correct_charge + n_wrong_charge
        charge_id_eff = n_correct_charge / n_charge_total if n_charge_total > 0 else None
        charge_id_eff_unc = wilson_interval(n_correct_charge, n_charge_total)

        # Fit hit pull with Gaussian
        hit_pull_underflow = int(h_hit_pull.GetBinContent(0))
        hit_pull_overflow = int(h_hit_pull.GetBinContent(h_hit_pull.GetNbinsX() + 1))
        if h_hit_pull.GetEntries() > 50:
            hit_pull_mean = h_hit_pull.GetMean()
            hit_pull_mean_unc = h_hit_pull.GetMeanError()
            hit_pull_sigma = h_hit_pull.GetRMS()
            hit_pull_sigma_unc = h_hit_pull.GetRMSError()
            pull_fit = h_hit_pull.Fit("gaus", "QS")
            if pull_fit and int(pull_fit) == 0:
                hit_pull_mean = pull_fit.Parameter(1)
                hit_pull_mean_unc = pull_fit.ParError(1)
                hit_pull_sigma = pull_fit.Parameter(2)
                hit_pull_sigma_unc = pull_fit.ParError(2)
        else:
            hit_pull_mean = math.nan
            hit_pull_mean_unc = math.nan
            hit_pull_sigma = math.nan
            hit_pull_sigma_unc = math.nan

        self.metrics = {
            "tracking_benchmark": {
                "n_events": {"value": int(n_events), "compare": "exact"},
                "n_reconstructible": {"value": int(n_reconstructible), "compare": "exact"},
                "n_total_reco": {"value": int(n_total_reco), "compare": "exact"},
                "efficiency": {
                    "value": _round_or_none(efficiency),
                    "uncertainty": _round_or_none(efficiency_unc),
                    "compare": "statistical",
                },
                "clone_rate": {
                    "value": _round_or_none(clone_rate),
                    "uncertainty": _round_or_none(clone_rate_unc),
                    "compare": "statistical",
                },
                "ghost_rate": {
                    "value": _round_or_none(ghost_rate),
                    "uncertainty": _round_or_none(ghost_rate_unc),
                    "compare": "statistical",
                },
                "dp_over_p_sigma": {
                    "value": _round_or_none(dp_p_sigma),
                    "uncertainty": _round_or_none(dp_p_sigma_unc),
                    "compare": "statistical",
                },
                "dx_rms": {
                    "value": round(h_dx.GetRMS(), 6),
                    "uncertainty": round(h_dx.GetRMSError(), 6),
                    "compare": "statistical",
                },
                "dy_rms": {
                    "value": round(h_dy.GetRMS(), 6),
                    "uncertainty": round(h_dy.GetRMSError(), 6),
                    "compare": "statistical",
                },
                "dtx_rms": {
                    "value": round(h_dtx.GetRMS(), 6),
                    "uncertainty": round(h_dtx.GetRMSError(), 6),
                    "compare": "statistical",
                },
                "dty_rms": {
                    "value": round(h_dty.GetRMS(), 6),
                    "uncertainty": round(h_dty.GetRMSError(), 6),
                    "compare": "statistical",
                },
                "hit_residual_rms": {
                    "value": round(h_hit_residual.GetRMS(), 6),
                    "uncertainty": round(h_hit_residual.GetRMSError(), 6),
                    "compare": "statistical",
                },
                "hit_pull_mean": {
                    "value": round(hit_pull_mean, 6),
                    "uncertainty": round(hit_pull_mean_unc, 6),
                    "compare": "statistical",
                },
                "hit_pull_sigma": {
                    "value": round(hit_pull_sigma, 6),
                    "uncertainty": round(hit_pull_sigma_unc, 6),
                    "compare": "statistical",
                },
                "hit_pull_underflow": {
                    "value": hit_pull_underflow,
                    "compare": "exact",
                },
                "hit_pull_overflow": {
                    "value": hit_pull_overflow,
                    "compare": "exact",
                },
                "charge_id_efficiency": {
                    "value": _round_or_none(charge_id_eff),
                    "uncertainty": _round_or_none(charge_id_eff_unc),
                    "compare": "statistical",
                },
                "n_correct_charge": {"value": int(n_correct_charge), "compare": "exact"},
                "n_wrong_charge": {"value": int(n_wrong_charge), "compare": "exact"},
            },
            "tracking_benchmark_by_multiplicity": {
                str(multiplicity): self._rates(by_multiplicity[multiplicity])
                for multiplicity in sorted(by_multiplicity)
            },
            "vertexing_benchmark": self._vertex_metrics(vertex_stats),
        }

        self._histos = {
            "h_dp_over_p": h_dp_over_p,
            "h_dp_vs_p": h_dp_vs_p,
            "h_dx": h_dx,
            "h_dy": h_dy,
            "h_dtx": h_dtx,
            "h_dty": h_dty,
            "h_hit_residual": h_hit_residual,
            "h_hit_pull": h_hit_pull,
            "h_chi2ndf": h_chi2ndf,
            "h_p_truth": h_p_truth,
            "h_p_matched": h_p_matched,
            "h_p_correct_charge": h_p_correct_charge,
            "h_p_wrong_charge": h_p_wrong_charge,
        }

        return self.metrics

    def save_json(self, output_path: str) -> None:
        """Save metrics to JSON file."""
        with open(output_path, "w") as f:
            json.dump(self.metrics, f, indent=2)
        print(f"Metrics saved to {output_path}")

    def save_histograms(self, output_path: str) -> None:
        """Save detailed histograms to a ROOT file."""
        f_out = ROOT.TFile.Open(output_path, "recreate")
        for name, hist in {**self._histos, **getattr(self, "_vertex_histos", {})}.items():
            hist.Write(name)
        f_out.Close()
        print(f"Histograms saved to {output_path}")

    @staticmethod
    def _fmt(value: float | None, uncertainty: float | None, fmt: str = ".4f") -> str:
        """Format value +/- uncertainty, handling None."""
        if value is None:
            return "undefined (no data)"
        if uncertainty is None:
            return f"{value:{fmt}}"
        return f"{value:{fmt}} +/- {uncertainty:{fmt}}"

    def print_summary(self) -> None:
        """Print a human-readable summary of the benchmark results."""
        if not self.metrics:
            print("No metrics computed yet. Call compute_metrics() first.")
            return
        m = self.metrics["tracking_benchmark"]
        fmt = self._fmt
        print("\n=== Tracking Benchmark Summary ===")
        print(f"  Events:           {m['n_events']['value']}")
        print(f"  Reconstructible:  {m['n_reconstructible']['value']}")
        print(f"  Total reco:       {m['n_total_reco']['value']}")
        print(f"  Efficiency:       {fmt(m['efficiency']['value'], m['efficiency']['uncertainty'])}")
        print(f"  Clone rate:       {fmt(m['clone_rate']['value'], m['clone_rate']['uncertainty'])}")
        print(f"  Ghost rate:       {fmt(m['ghost_rate']['value'], m['ghost_rate']['uncertainty'])}")
        print(f"  dp/p sigma:       {fmt(m['dp_over_p_sigma']['value'], m['dp_over_p_sigma']['uncertainty'], '.6f')}")
        print(f"  dx RMS:           {fmt(m['dx_rms']['value'], m['dx_rms']['uncertainty'])} cm")
        print(f"  dy RMS:           {fmt(m['dy_rms']['value'], m['dy_rms']['uncertainty'])} cm")
        print(f"  dtx RMS:          {fmt(m['dtx_rms']['value'], m['dtx_rms']['uncertainty'], '.6f')}")
        print(f"  dty RMS:          {fmt(m['dty_rms']['value'], m['dty_rms']['uncertainty'], '.6f')}")
        print(
            f"  Hit resid RMS:    {fmt(m['hit_residual_rms']['value'], m['hit_residual_rms']['uncertainty'], '.6f')} cm"
        )
        print(f"  Hit pull mean:    {fmt(m['hit_pull_mean']['value'], m['hit_pull_mean']['uncertainty'])}")
        print(f"  Hit pull sigma:   {fmt(m['hit_pull_sigma']['value'], m['hit_pull_sigma']['uncertainty'])}")
        print(
            f"  Charge-ID eff:    {fmt(m['charge_id_efficiency']['value'], m['charge_id_efficiency']['uncertainty'])}"
        )
        print(f"  Correct/wrong:    {m['n_correct_charge']['value']}/{m['n_wrong_charge']['value']}")
        v = self.metrics["vertexing_benchmark"]
        print(f"  Truth vertices:   {v['n_truth_vertices']['value']} (candidates: {v['n_candidates']['value']})")
        for name in ("vertex_efficiency", "pair_efficiency", "fake_rate", "daughter_purity", "vertex_track_efficiency"):
            print(f"  {name + ':':18}{fmt(v[name]['value'], v[name]['uncertainty'])}")
        for name in ("vertex_dx_width", "vertex_dy_width", "vertex_dz_width", "mass_rel_width", "doca"):
            print(f"  {name + ':':18}{v[name]['value']}")
        print("  By multiplicity (efficiency, ghost rate, vertex efficiency):")
        for multiplicity, b in self.metrics["tracking_benchmark_by_multiplicity"].items():
            print(
                f"    {multiplicity:>3} tracks, {b['n_events']['value']:>5} events: "
                f"{fmt(b['efficiency']['value'], b['efficiency']['uncertainty'], '.3f')}, "
                f"{fmt(b['ghost_rate']['value'], b['ghost_rate']['uncertainty'], '.3f')}, "
                f"{fmt(b['vertex_efficiency']['value'], b['vertex_efficiency']['uncertainty'], '.3f')}"
            )
        print("==================================\n")

    def __del__(self) -> None:
        for f in [self.f_sim, self.f_reco, self.f_geo]:
            if f and f.IsOpen():
                f.Close()
