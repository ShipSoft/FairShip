// SPDX-License-Identifier: LGPL-3.0-or-later
// SPDX-FileCopyrightText: Copyright CERN for the benefit of the SHiP
// Collaboration

#include "MuonShieldScoringPoint.h"

#include "FairLogger.h"

MuonShieldScoringPoint::MuonShieldScoringPoint() : SHiP::DetectorPoint() {}

MuonShieldScoringPoint::~MuonShieldScoringPoint() = default;

void MuonShieldScoringPoint::extraPrintInfo() const {
  LOG(info) << "This is the muon shield scoring plane";
}
