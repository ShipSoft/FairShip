// SPDX-License-Identifier: LGPL-3.0-or-later
// SPDX-FileCopyrightText: Copyright CERN for the benefit of the SHiP
// Collaboration

#ifndef SHIPGEN_FIXEDTARGETGENERATOR_H_
#define SHIPGEN_FIXEDTARGETGENERATOR_H_

#include <utility>

#include "FairLogger.h"  // for FairLogger, MESSAGE_ORIGIN
#include "Generator.h"
#include "Pythia8/Pythia.h"
#include "TNtuple.h"
#include "TROOT.h"
#include "TTree.h"

namespace Pythia8 {
class EvtGenDecays;
}

class FairPrimaryGenerator;

class FixedTargetGenerator : public SHiP::Generator {
 public:
  /** default constructor **/
  FixedTargetGenerator();

  /** destructor **/
  ~FixedTargetGenerator() override;

  /** public method ReadEvent **/
  Bool_t ReadEvent(FairPrimaryGenerator*) override;
  Bool_t Init(const char* inFile) override { return Init(inFile, 0); };

  Bool_t Init(const char* inFile, int startEvent) override {
    LOG(warning) << "Init with files not implemented for FixedTargetGenerator. "
                    "Using default Init() instead";
    return Init();
  };
  using SHiP::Generator::Init;
  Bool_t Init() override;

  Bool_t InitForCharmOrBeauty(const TString& fInName, Int_t nev,
                              Double_t npots = 5E13, Int_t nStart = 0);

  void SetMom(Double_t mom) { fMom = mom; };
  /// Beam tilt with one lever arm L for everything (PR #1572 model): the
  /// proton passes through its offset (dx, dy) with slopes (dx, dy) / L.
  void SetBeamLeverArm(Double_t beamLeverArm) {
    if (beamLeverArm <= 0.0) {
      LOG(fatal) << "FixedTargetGenerator: beam lever arm must be > 0, got "
                 << beamLeverArm;
    }
    SetBeamOptics(beamLeverArm, beamLeverArm, beamLeverArm, beamLeverArm);
  };
  /// Beam tilt from the extraction optics at the target front face:
  ///   x' = x_c / sweepLeverArmX + (x - x_c) / divLeverArmX   (same for y)
  /// (x_c, y_c) is the dilution sweep centre on the painting circle, (x - x_c)
  /// the Gaussian smearing around it. sweepLeverArm = distance of the dilution
  /// dipoles; divLeverArm = spot rms / divergence rms (divergence fully
  /// correlated with position; infinity switches it off). All lengths [cm].
  void SetBeamOptics(Double_t sweepLeverArmX, Double_t sweepLeverArmY,
                     Double_t divLeverArmX, Double_t divLeverArmY) {
    if (sweepLeverArmX <= 0.0 || sweepLeverArmY <= 0.0 || divLeverArmX <= 0.0 ||
        divLeverArmY <= 0.0) {
      LOG(fatal) << "FixedTargetGenerator: beam lever arms must be > 0, got "
                 << sweepLeverArmX << ", " << sweepLeverArmY << ", "
                 << divLeverArmX << ", " << divLeverArmY;
    }
    fBeamTilt = kTRUE;
    fSweepLeverArmX = sweepLeverArmX;
    fSweepLeverArmY = sweepLeverArmY;
    fDivSlopeX = 1. / divLeverArmX;
    fDivSlopeY = 1. / divLeverArmY;
  };
  void UseRandom1() {
    fUseRandom1 = kTRUE;
    fUseRandom3 = kFALSE;
  };
  void UseRandom3() {
    fUseRandom1 = kFALSE;
    fUseRandom3 = kTRUE;
  };
  void SetTarget(TString s, Double_t x, Double_t y) {
    targetName = std::move(s);
    xOff = x;
    yOff = y;
  };
  void SetZoffset(Double_t z) { zOff = z; };
  void SetXoffset(Double_t x) { xOff = x; };
  void SetYoffset(Double_t y) { yOff = y; };
  void SetSmearBeam(Double_t sb) { fsmearBeam = sb; };
  void SetPaintRadius(Double_t r) { fPaintBeam = r; };
  void SetTargetCoordinates(Double_t start_z, Double_t end_z) {
    startZ = start_z;
    endZ = end_z;
    targetFromGeometry = true;
  };
  void SetBoost(Double_t f) {
    fBoost = f;
  }  // boost factor for rare di-muon decays
  void SetG4only() {
    G4only = true;
  }  // only run Geant4, no pythia primary interaction
  void SetTauOnly() { tauOnly = true; }        // only have Ds decay to tau
  void SetJpsiMainly() { JpsiMainly = true; }  // let all Jpsi decay to mumu
  void SetOnlyMuons() { OnlyMuons = true; }    // only transport muons
  void SetDrellYan() { DrellYan = true; }  // only generate prompt Z0* processes
  void SetPhotonCollision() {
    PhotonCollision = true;
  }  // only generate prompt photon processes
  void WithEvtGen() {
    withEvtGen = true;
  }  // use EvtGen as external decayer to Pythia, experimental phase, only works
     // for one Pythia instance
  void SetChibb(Double_t x) {
    chibb = x;
  }  // chibb = bbbar over mbias cross section
  void SetChicc(Double_t x) {
    chicc = x;
  }  // chicc = ccbar over mbias cross section
  inline void SetSeed(Double_t seed) { fSeed = seed; }
  inline void SetHeartBeat(Int_t x) { heartbeat = x; }
  inline void SetEnergyCut(Float_t emax) {
    EMax = emax;
  }  // min energy to be copied to Geant4
  inline void SetDebug(Bool_t x) { Debug = x; }
  // Pythia8 tune for the primary interaction: "" or "default" (Monash 2013) or
  // "FTFT" (fixed-target open charm and beauty tune, arXiv:2608.29076)
  inline void SetPythiaTune(const TString& tune) {
    fTune = (tune == "default") ? "" : tune;
  }
  inline void SetOpt4DP(TNtuple* t) {
    withNtuple = kTRUE;
    fNtuple = t;
  }
  Double_t GetPotForCharm() { return nrpotspill / wspill; }
  Pythia8::Pythia* GetPythia() { return fPythiaP; }
  Pythia8::Pythia* GetPythiaN() { return fPythiaN; }

 private:
  std::shared_ptr<Pythia8::RndmEngine> fRandomEngine;  //!
  // unit vector of the current event's beam proton, read by the Pythia8
  // BeamShape (set in ReadEvent before Pythia generates the event)
  Double_t fBeamDir[3] = {0., 0., 1.};  //!

 protected:
  Double_t fMom;                  // proton momentum
  Bool_t fBeamTilt = kFALSE;      // tilt the beam proton (see SetBeamOptics)
  Double_t fSweepLeverArmX = 0.;  // [cm]
  Double_t fSweepLeverArmY = 0.;  // [cm]
  Double_t fDivSlopeX = 0.;       // [rad/cm]
  Double_t fDivSlopeY = 0.;       // [rad/cm]
  Bool_t fUseRandom1;             // flag to use TRandom1
  Bool_t fUseRandom3;             // flag to use TRandom3 (default)
  Double_t fSeed, EMax, fBoost, chicc, chibb, wspill, nrpotspill;
  Double_t pot;  // proton-on-target counter, incremented by 0.5 per signal
  Int_t nEvents, nEntry, nDsprim, ntotprim;
  Bool_t tauOnly, JpsiMainly, DrellYan, PhotonCollision, G4only, setByHand,
      Debug, withEvtGen, OnlyMuons;
  FairLogger* fLogger;        //!   don't make it persistent, magic ROOT command
  Pythia8::Pythia* fPythiaN;  //!
  Pythia8::Pythia* fPythiaP;  //!
  Pythia8::EvtGenDecays* evtgenN;  //!
  Pythia8::EvtGenDecays* evtgenP;  //!
  Bool_t withNtuple;  //! special option for Dark Photon physics studies
  TNtuple* fNtuple;   //!
  TString targetName, Option;
  TString fTune;  // Pythia8 tune name, empty for the Pythia8 default
  Double_t xOff;
  Double_t yOff;
  Double_t zOff;
  Double_t fsmearBeam;  // finite beam size
  Double_t fPaintBeam;  // beam painting radius
  Double_t start[3];
  Double_t end[3];
  Double_t bparam;
  Double_t mparam[10];
  Double_t startZ;
  Double_t endZ;
  Bool_t targetFromGeometry;  // flag to indicate coordinates set from geometry
  Double_t maxCrossSection;
  TFile* fin;      //!
  TNtuple* nTree;  //!
  Float_t n_id, n_px, n_py, n_pz, n_M, n_E, n_mpx, n_mpy, n_mpz, n_mE, n_mid,
      ck, n_hadrons;
  // input stores the number of heavy-flavour hadrons per event; files without
  // it hold exactly two per event
  Bool_t hasHadronCount = kFALSE;
  Int_t heartbeat;
};
#endif  // SHIPGEN_FIXEDTARGETGENERATOR_H_
