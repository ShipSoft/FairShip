// SPDX-License-Identifier: LGPL-3.0-or-later
// SPDX-FileCopyrightText: Copyright CERN for the benefit of the SHiP
// Collaboration

#ifndef MUONSHIELDOPTIMIZATION_MUONSHIELDSCORINGPOINT_H_
#define MUONSHIELDOPTIMIZATION_MUONSHIELDSCORINGPOINT_H_

#include "DetectorPoint.h"

/**
 * @brief Track crossing of the muon shield scoring plane
 */
class MuonShieldScoringPoint : public SHiP::DetectorPoint {
 public:
  MuonShieldScoringPoint();

  using SHiP::DetectorPoint::DetectorPoint;

  ~MuonShieldScoringPoint() override;

  void extraPrintInfo() const override;

 private:
  ClassDefOverride(MuonShieldScoringPoint, 1)
};

#endif  // MUONSHIELDOPTIMIZATION_MUONSHIELDSCORINGPOINT_H_
