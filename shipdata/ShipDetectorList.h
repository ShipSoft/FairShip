// SPDX-License-Identifier: LGPL-3.0-or-later
// SPDX-FileCopyrightText: Copyright CERN for the benefit of the SHiP
// Collaboration

// -------------------------------------------------------------------------
// -----                  ShipDetectorList header file                  -----
// -------------------------------------------------------------------------

/** Defines unique identifier for all SHiP detector systems **/

#ifndef SHIPDATA_SHIPDETECTORLIST_H_
#define SHIPDATA_SHIPDETECTORLIST_H_

// kSTOPHERE is needed for iteration over the enum. All detectors have to be put
// before.
enum DetectorId {
  kVETO,
  kTimeDet,
  ktauRpc,
  ktauHpt,
  kMTC,
  kSiliconTarget,
  ktauTT,
  ktauTarget,
  kStraw,
  kMuon,
  kPreshower,
  kTRSTATION,
  kCaloScoringPlane,  // replaces kSplitCal (same slot, keeps enum values
                      // stable)
  kBox1,
  kSpectrometer,
  kPixelModules,
  kSciFi,
  kScintillator,
  kMufluxSpectrometer,
  kMuonTagger,
  kUpstreamTagger,
  kUpstreamTaggerScoringPlane,
  kMuonShieldScoringPlane,
  kEndOfList
};
// last five for muonflux and Charm measurement
#endif  // SHIPDATA_SHIPDETECTORLIST_H_
