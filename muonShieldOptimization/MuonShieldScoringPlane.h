// SPDX-License-Identifier: LGPL-3.0-or-later
// SPDX-FileCopyrightText: Copyright CERN for the benefit of the SHiP
// Collaboration

#ifndef MUONSHIELDOPTIMIZATION_MUONSHIELDSCORINGPLANE_H_
#define MUONSHIELDOPTIMIZATION_MUONSHIELDSCORINGPLANE_H_

#include "Detector.h"
#include "MuonShieldScoringPoint.h"
#include "ShipUnit.h"

class FairVolume;
class G4Step;

/**
 * @brief Optional virtual scoring plane in or behind the muon shield.
 *
 * A plane of constant z on the beam axis that records a MuonShieldScoringPoint
 * for every track crossing it, in either direction. It is built if
 * MuonShieldScoringPlane is required
 * (run_simScript.py --MuonShieldScoringPlane)
 *
 * ShipSteppingAction passes every Geant4 step to StepHook(), which records a
 * step whose z range contains the plane, with position, momentum, time and
 * track length interpolated linearly in the step.
 * It also records crossings inside the muon shield magnets, e.g. at z = 3165cm
 * to compare with the CUDA muon samples, and does not change the geometry.
 */
class MuonShieldScoringPlane : public SHiP::Detector<MuonShieldScoringPoint> {
 public:
  MuonShieldScoringPlane(const char* Name, Bool_t Active);
  MuonShieldScoringPlane();
  ~MuonShieldScoringPlane() override;

  /** z of the plane (cm). */
  void SetZposition(Double_t z) { fZPos = z; }
  /** Full width and height of the plane (cm), centred on the beam axis. */
  void SetSize(Double_t x, Double_t y) {
    fXSize = x;
    fYSize = y;
  }

  /** No volume: the plane is scored from the stepping action. */
  void ConstructGeometry() override {}
  Bool_t ProcessHits(FairVolume* /*vol*/ = nullptr) override { return kFALSE; }

  void Initialize() override;

  /** Called by ShipSteppingAction for every Geant4 step. */
  static void StepHook(const G4Step* step);

 private:
  void ScoreStep(const G4Step* step);

  static MuonShieldScoringPlane* fgInstance;  //!

  Double_t fZPos = 0.;                  //!
  Double_t fXSize = 6.0 * ShipUnit::m;  //!  full width
  Double_t fYSize = 6.0 * ShipUnit::m;  //!  full height

  MuonShieldScoringPlane(const MuonShieldScoringPlane&) = delete;
  MuonShieldScoringPlane& operator=(const MuonShieldScoringPlane&) = delete;
};

#endif  // MUONSHIELDOPTIMIZATION_MUONSHIELDSCORINGPLANE_H_
