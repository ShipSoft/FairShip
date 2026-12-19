// SPDX-License-Identifier: LGPL-3.0-or-later
// SPDX-FileCopyrightText: Copyright CERN for the benefit of the SHiP
// Collaboration

#include "MuonShieldScoringPlane.h"

#include <cmath>

#include "CLHEP/Units/SystemOfUnits.h"
#include "FairLogger.h"
#include "G4ParticleDefinition.hh"
#include "G4Step.hh"
#include "G4StepPoint.hh"
#include "G4Track.hh"
#include "ShipDetectorList.h"
#include "ShipStack.h"
#include "TVector3.h"
#include "TVirtualMC.h"
#include "TVirtualMCStack.h"

MuonShieldScoringPlane* MuonShieldScoringPlane::fgInstance = nullptr;

MuonShieldScoringPlane::MuonShieldScoringPlane()
    : Detector("MuonShieldScoringPlane", kTRUE, kMuonShieldScoringPlane) {}

MuonShieldScoringPlane::MuonShieldScoringPlane(const char* name, Bool_t active)
    : Detector(name, active, kMuonShieldScoringPlane) {}

MuonShieldScoringPlane::~MuonShieldScoringPlane() {
  if (fgInstance == this) {
    fgInstance = nullptr;
  }
}

void MuonShieldScoringPlane::Initialize() {
  Detector::Initialize();
  if (fgInstance && fgInstance != this) {
    LOG(fatal) << "MuonShieldScoringPlane: only one instance can be scored";
  }
  fgInstance = this;
  LOG(info) << "MuonShieldScoringPlane: virtual plane at z = " << fZPos
            << " cm, " << fXSize << " x " << fYSize << " cm2";
}

void MuonShieldScoringPlane::StepHook(const G4Step* step) {
  if (fgInstance) {
    fgInstance->ScoreStep(step);
  }
}

void MuonShieldScoringPlane::ScoreStep(const G4Step* step) {
  const G4StepPoint* pre = step->GetPreStepPoint();
  const G4StepPoint* post = step->GetPostStepPoint();
  const G4ThreeVector xPre = pre->GetPosition() / CLHEP::cm;
  const G4ThreeVector xPost = post->GetPosition() / CLHEP::cm;

  if ((xPre.z() < fZPos) == (xPost.z() < fZPos)) {
    return;
  }

  const Double_t f = (fZPos - xPre.z()) / (xPost.z() - xPre.z());
  const G4ThreeVector x = xPre + f * (xPost - xPre);
  if (std::abs(x.x()) > fXSize / 2. || std::abs(x.y()) > fYSize / 2.) {
    return;
  }
  const G4ThreeVector p =
      (pre->GetMomentum() + f * (post->GetMomentum() - pre->GetMomentum())) /
      CLHEP::GeV;
  const Double_t time = (pre->GetGlobalTime() +
                         f * (post->GetGlobalTime() - pre->GetGlobalTime())) /
                        CLHEP::ns;
  const G4Track* track = step->GetTrack();
  // The track length is that at the end of the step.
  const Double_t length =
      (track->GetTrackLength() - (1. - f) * step->GetStepLength()) / CLHEP::cm;

  TVirtualMCStack* stack = gMC->GetStack();
  AddHit(gMC->CurrentEvent(), stack->GetCurrentTrackNumber(), 1,
         TVector3(x.x(), x.y(), x.z()), TVector3(p.x(), p.y(), p.z()), time,
         length, 0., track->GetDefinition()->GetPDGEncoding());
  if (auto* shipStack = dynamic_cast<ShipStack*>(stack)) {
    shipStack->AddPoint(kMuonShieldScoringPlane);
  }
}
