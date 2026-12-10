// SPDX-License-Identifier: LGPL-3.0-or-later
// SPDX-FileCopyrightText: Copyright CERN for the benefit of the SHiP
// Collaboration

#include "FixedTargetGenerator.h"

#include <TGeoManager.h>

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdlib>
#include <string>
#include <vector>

#include "BeamSmearingUtils.h"
#include "FairMCEventHeader.h"
#include "FairPrimaryGenerator.h"
#include "HNLPythia8Generator.h"
#include "MeanMaterialBudget.h"
#include "Pythia8Plugins/EvtGen.h"
#include "PythiaUnits.h"
#include "ShipUnit.h"
#include "TDatabasePDG.h"
#include "TGeoBBox.h"
#include "TGeoNode.h"
#include "TGeoVolume.h"
#include "TH1.h"
#include "TMCProcess.h"
#include "TMath.h"
#include "TROOT.h"
#include "TString.h"

namespace {
// Add a nucleus (PDG 100ZZZAAAI) unknown to ROOT to TDatabasePDG, so that
// FairPrimaryGenerator and TParticle find it. Remnants of Pythia8 Angantyr
// (isomer level 9) are named NucRem_Z<Z>_A<A>, other nuclei nucleus_Z<Z>_A<A>.
void RegisterNucleus(Int_t pdg, Double_t mass) {
  auto* db = TDatabasePDG::Instance();
  if (db->GetParticle(pdg)) {
    return;
  }
  const Int_t code = std::abs(pdg);
  const Int_t z = (code / 10000) % 1000;
  const Int_t a = (code / 10) % 1000;
  const Bool_t remnant = code % 10 == 9;
  const TString name = Form("%s%s_Z%d_A%d", pdg < 0 ? "anti_" : "",
                            remnant ? "NucRem" : "nucleus", z, a);
  db->AddParticle(name.Data(),
                  remnant ? "nuclear remnant (Pythia8 Angantyr)" : "nucleus",
                  mass, kTRUE, 0., (pdg < 0 ? -3. : 3.) * z, "Ion", pdg);
}

// B(D_s+ -> tau+ nu_tau), world average (PDG 2024)
constexpr double kDsToTauNuBR = 0.0536;

// Set the D_s -> tau nu branching fraction and rescale the other D_s decay
// channels so that the branching fractions still add up to one.
void SetDsToTauNuBR(Pythia8::Pythia* pythia, double br) {
  auto entry = pythia->particleData.particleDataEntryPtr(431);
  if (!entry) {
    return;
  }
  int iTauNu = -1;
  for (int i = 0; i < entry->sizeChannels(); ++i) {
    const auto& ch = entry->channel(i);
    if (ch.multiplicity() == 2 && std::abs(ch.product(0)) == 15 &&
        std::abs(ch.product(1)) == 16) {
      iTauNu = i;
    }
  }
  if (iTauNu < 0) {
    return;
  }
  const double scale = (1. - br) / (1. - entry->channel(iTauNu).bRatio());
  for (int i = 0; i < entry->sizeChannels(); ++i) {
    auto& ch = entry->channel(i);
    ch.bRatio(i == iTauNu ? br : ch.bRatio() * scale);
  }
}
}  // namespace

using shipgen::PythiaTimeToS;
using ShipUnit::cm;
using ShipUnit::mm;

// -----   Default constructor   -------------------------------------------
FixedTargetGenerator::FixedTargetGenerator() {
  fUseRandom1 = kFALSE;
  fUseRandom3 = kTRUE;
  fSeed = 0;
  fMom = 400;       // GeV
  fBeamPDG = 2212;  // proton
  fBeamMom = 400;
  fLogger = FairLogger::GetLogger();
  targetName = "cave_1/target_vacuum_box_1/TargetArea_1/HeVolume_1";
  xOff = 0;
  yOff = 0;
  zOff = 0;
  fsmearBeam = 8 * mm;  // default value for smearing beam (8 mm)
  fPaintBeam = 5 * cm;  // default value for painting beam (5 cm)
  tauOnly = false;
  JpsiMainly = false;
  DrellYan = false;
  PhotonCollision = false;
  G4only = false;
  OnlyMuons = false;
  maxCrossSection = 0.;
  EMax = 0;
  fBoost = 1.;
  withEvtGen = kFALSE;
  withNtuple = kFALSE;
  chicc = 1.7e-3;      // prob to produce primary ccbar pair/pot on Mo
                       // (cf. python/heavyFlavourScaling.py)
  chibb = 1.6e-7;      // prob to produce primary bbbar pair/pot on Mo
  nrpotspill = 5.E13;  // nr of protons / spill
  setByHand = kFALSE;
  Debug = kFALSE;
  targetFromGeometry = kFALSE;
  Option = "Primary";
  wspill = 1.;  // event weight == 1 for primary events
  heartbeat = 1000;
}
Bool_t FixedTargetGenerator::InitForCharmOrBeauty(const TString& fInName,
                                                  Int_t nev, Double_t npot,
                                                  Int_t nStart) {
  Option = "charm";
  nEntry = nStart;
  // open input file with charm or beauty
  if (nStart < 0) {
    LOG(error) << "FixedTargetGenerator: startEvent must be >= 0, got "
               << nStart;
    return kFALSE;
  }
  fin = TFile::Open(fInName, "READ");
  if (!fin) {
    LOG(error) << "FixedTargetGenerator: could not open input file "
               << fInName.Data();
    delete fin;
    fin = nullptr;
    return kFALSE;
  }
  nTree = dynamic_cast<TNtuple*>(
      fin->FindObjectAny("pythia6"));  // old format, simple ntuple
  if (!nTree) {
    LOG(error) << "FixedTargetGenerator: cannot find tree pythia6 in file "
               << fInName.Data();
    fin->Close();
    delete fin;
    fin = nullptr;
    return kFALSE;
  }
  nEvents = nTree->GetEntries();
  if (nStart >= nEvents) {
    LOG(error) << "FixedTargetGenerator: startEvent " << nStart
               << " is out of range for " << nEvents << " entries";
    fin->Close();
    delete fin;
    fin = nullptr;
    nTree = nullptr;
    return kFALSE;
  }
  bool ok = true;
  ok &= (nTree->SetBranchAddress("id", &n_id) >= 0);
  ok &= (nTree->SetBranchAddress("px", &n_px) >= 0);
  ok &= (nTree->SetBranchAddress("py", &n_py) >= 0);
  ok &= (nTree->SetBranchAddress("pz", &n_pz) >= 0);
  ok &= (nTree->SetBranchAddress("M", &n_M) >= 0);
  ok &= (nTree->SetBranchAddress("E", &n_E) >= 0);
  ok &= (nTree->SetBranchAddress("mid", &n_mid) >= 0);
  ok &= (nTree->SetBranchAddress("mpx", &n_mpx) >= 0);
  ok &= (nTree->SetBranchAddress("mpy", &n_mpy) >= 0);
  ok &= (nTree->SetBranchAddress("mpz", &n_mpz) >= 0);
  ok &= (nTree->SetBranchAddress("mE", &n_mE) >= 0);
  if (!ok) {
    LOG(error)
        << "FixedTargetGenerator: failed to bind one or more required branches";
    fin->Close();
    delete fin;
    fin = nullptr;
    nTree = nullptr;
    return kFALSE;
  }
  if (nTree->GetBranch("k")) {
    LOG(info) << "+++has branch+++";
    nTree->SetBranchAddress("k", &ck);
  }
  hasHadronCount = nTree->GetBranch("n_hadrons") && nTree->GetBranch("k");
  if (hasHadronCount) {
    nTree->SetBranchAddress("n_hadrons", &n_hadrons);
  }
  // check if we deal with charm or beauty:
  nTree->GetEvent(0);
  if (!setByHand && n_M > 5) {
    chicc = chibb;
    LOG(info) << "automatic detection of beauty, configured for beauty";
    LOG(info) << "bb cross section / mbias " << chicc;
  } else {
    LOG(info) << "cc cross section / mbias " << chicc;
  }
  // convert pot to weight corresponding to one spill of 5e13 pot
  // get histogram with number of pot to normalise
  // pot are counted double, i.e. for each signal, i.e. pot/2.
  // not TH1F: rootUtils, used by makeCascade.py, books a TH1D
  auto* potHist = dynamic_cast<TH1*>(fin->Get("2"));
  if (!potHist) {
    LOG(error) << "FixedTargetGenerator: histogram '2' not found in input file";
    fin->Close();
    delete fin;
    fin = nullptr;
    nTree = nullptr;
    return kFALSE;
  }
  // number of primary interactions and of events on the file. Without the
  // hadron count every event is a pair of entries.
  Double_t nrcpot = std::floor(potHist->GetBinContent(1) / 2.);
  Double_t nInputEvents = nEvents / 2.;
  if (hasHadronCount) {
    // count the events and the primary (depth 1) ones, and move the start to
    // the first entry of an event
    nTree->SetBranchStatus("*", 0);
    nTree->SetBranchStatus("n_hadrons", 1);
    nTree->SetBranchStatus("k", 1);
    nrcpot = 0.;
    nInputEvents = 0.;
    Int_t firstEntry = nEvents;
    for (Int_t i = 0; i < nEvents;) {
      nTree->GetEntry(i);
      if (firstEntry == nEvents && i >= nStart) {
        firstEntry = i;
      }
      nInputEvents += 1.;
      if (ck < 1.5) {
        nrcpot += 1.;
      }
      i += std::max(1, static_cast<Int_t>(TMath::Nint(n_hadrons)));
    }
    nTree->SetBranchStatus("*", 1);
    if (firstEntry == nEvents) {
      LOG(error) << "FixedTargetGenerator: no event starts at or after entry "
                 << nStart;
      fin->Close();
      delete fin;
      fin = nullptr;
      nTree = nullptr;
      return kFALSE;
    }
    if (firstEntry != nStart) {
      LOG(info) << "start entry " << nStart
                << " is inside an event, starting at entry " << firstEntry;
    }
    nEntry = firstEntry;
  } else if (nStart % 2 != 0) {
    // events are pairs of entries, so an odd start entry is the second hadron
    // of an event: start at the next event instead of pairing hadrons from
    // two different events
    if (nStart + 1 >= nEvents) {
      LOG(error) << "FixedTargetGenerator: no event starts at or after entry "
                 << nStart;
      fin->Close();
      delete fin;
      fin = nullptr;
      nTree = nullptr;
      return kFALSE;
    }
    LOG(info) << "start entry " << nStart
              << " is inside an event, starting at entry " << nStart + 1;
    nEntry = nStart + 1;
  }
  wspill = nrpotspill * chicc / nrcpot * nInputEvents / nev;
  LOG(info) << "Input file: " << fInName.Data() << " with " << nEvents
            << " entries, corresponding to nr-pot=" << (nrcpot / chicc);
  LOG(info) << "weight " << wspill << " corresponding to " << nrpotspill
            << " p.o.t. per spill for " << nev << " events to process";

  pot = 0.;
  // Determine fDs on this file for primaries
  nDsprim = 0;
  ntotprim = 0;

  return kTRUE;
}
// -----   Default Init   -------------------------------------------
Bool_t FixedTargetGenerator::Init() {
  fPythiaP =
      new Pythia8::Pythia();  // pythia needed also for G4only, to copy 2mu BRs
  if (Option == "Primary" && !G4only) {
    fPythiaN = new Pythia8::Pythia();
  } else if (Option != "charm" && Option != "beauty" && !G4only) {
    LOG(error) << "Option not known " << Option.Data() << ", abort";
    return kFALSE;
  }
  if (fAngantyr) {
    if (Option != "Primary" || G4only || withNtuple || DrellYan ||
        PhotonCollision) {
      LOG(fatal) << "FixedTargetGenerator: Angantyr is only available for "
                    "minimum-bias primary collisions";
    }
    if (fBeamPDG != 2212 && fBeamPDG != 2112) {
      LOG(fatal) << "FixedTargetGenerator: Angantyr needs a proton or neutron "
                    "beam, not "
                 << fBeamPDG;
    }
    fPythiaA = new Pythia8::Pythia();
  }
  // fMom is the total beam energy (Pythia8 Beams:eA); the G4only primary needs
  // the momentum. FairPrimaryGenerator ignores the return value of Init(), so
  // configuration errors are fatal.
  if (Option == "Primary") {
    if (!fPythiaP->particleData.isParticle(fBeamPDG)) {
      LOG(fatal) << "FixedTargetGenerator: unknown beam particle " << fBeamPDG;
    }
    const Double_t mBeam = fPythiaP->particleData.m0(fBeamPDG);
    if (fMom <= mBeam) {
      LOG(fatal) << "FixedTargetGenerator: beam energy " << fMom
                 << " GeV is not above the mass of beam particle " << fBeamPDG
                 << " (" << mBeam << " GeV)";
    }
    fBeamMom = TMath::Sqrt(fMom * fMom - mBeam * mBeam);
    if (!G4only) {
      // Pythia8 segfaults in init() for lepton beams on a nucleon target
      if (!fPythiaP->particleData.isHadron(fBeamPDG)) {
        LOG(fatal) << "FixedTargetGenerator: beam particle " << fBeamPDG
                   << " is not a hadron, which Pythia8 primary interactions "
                   << "need; use G4only for other beam particles";
      }
      if (fBeamPDG != 2212 && fBeamPDG != 2112) {
        LOG(warning)
            << "FixedTargetGenerator: beam particle " << fBeamPDG
            << " is not a nucleon. The interaction point is sampled with "
            << "nucleon interaction lengths, which are too short for this "
            << "beam (by about 14% in W and Mo for pions, more for kaons), "
            << "and PhotonCollision:gmgm2mumu needs a beam PDF with a photon, "
            << "which e.g. the pion PDF does not have";
      }
    }
  }
  if (fUseRandom1) fRandomEngine = std::make_shared<PyTr1Rng>();
  if (fUseRandom3) fRandomEngine = std::make_shared<PyTr3Rng>();
  std::vector<int> r = {221, 221, 223, 223, 113, 331, 333};
  std::vector<int> c = {6, 7, 5, 7, 5, 6, 9};  // decay channel mumu mumuX

  // FTFT tune (arXiv:2608.29076), shared with makeCascadePythia8.py
  TString ftftTuneFile = getenv("FAIRSHIP");
  ftftTuneFile += "/gconfig/FTFT.cmnd";
  if (!fTune.IsNull() && fTune != "FTFT") {
    LOG(fatal)
        << "FixedTargetGenerator: unknown Pythia8 tune " << fTune.Data()
        << ", choices are FTFT, default or empty for the Pythia8 default";
  }
  if (fTune == "FTFT" && (Option != "Primary" || G4only)) {
    LOG(warning) << "FixedTargetGenerator: Pythia8 tune " << fTune.Data()
                 << " has no effect without Pythia8 primary interactions";
  }

  if (Option == "Primary" && !G4only) {
    fPythiaP->settings.mode("Beams:idB", 2212);
    fPythiaN->settings.mode("Beams:idB", 2112);
  } else {
    fPythiaP->readString("ProcessLevel:all = off");
  }
  std::vector<Pythia8::Pythia*> plist = {fPythiaP, fPythiaN};
  if (fPythiaA) {
    plist.push_back(fPythiaA);
  }
  Int_t pcount = 0;
  for (const auto& fPythia : plist) {
    if (pcount > 0 && (Option != "Primary" || G4only)) {
      continue;
    }
    pcount += 1;
    fPythia->setRndmEnginePtr(fRandomEngine);
    fPythia->settings.mode("Random:seed", fSeed);
    fPythia->settings.mode("Next:numberCount", heartbeat);
    if (Option == "Primary" && fPythia == fPythiaA) {
      // Angantyr: beam on the nucleus, generated in the nucleon-nucleon CM
      // frame (the fixed-target frame failed in tests with Pythia 8.312) and
      // boosted to the lab event by event in ReadEvent
      const Int_t nucleus = 1000000000 + 10000 * fAngZ + 10 * fAngA;
      if (!fPythia->particleData.isParticle(nucleus)) {
        // e.g. W184 is missing from the Pythia 8.312 particle table
        fPythia->readString(Form("%d:all = A%dZ%d void 0 0 0 %.4f", nucleus,
                                 fAngA, fAngZ, fAngA * 0.931494));
      }
      const Double_t mN = fPythia->particleData.m0(2212);
      const Double_t mBeam = fPythia->particleData.m0(fBeamPDG);
      fPythia->settings.mode("HeavyIon:mode", 1);
      fPythia->settings.mode("Beams:idA", fBeamPDG);
      fPythia->settings.mode("Beams:idB", nucleus);
      fPythia->settings.mode("Beams:frameType", 1);
      fPythia->settings.parm(  // codespell:ignore parm
          "Beams:eCM", TMath::Sqrt(2. * fMom * mN + mN * mN + mBeam * mBeam));
      fAngBeta = fBeamMom / (fMom + mN);
      LOG(info) << "FixedTargetGenerator: Angantyr, beam " << fBeamPDG
                << " on nucleus " << nucleus << ", sqrt(s_NN) "
                << fPythia->settings.parm("Beams:eCM")  // codespell:ignore parm
                << " GeV, boost to the lab beta " << fAngBeta;
      if (fTune == "FTFT") {
        if (!fPythia->readFile(ftftTuneFile.Data())) {
          LOG(fatal) << "FixedTargetGenerator: Pythia8 could not read tune "
                     << "settings from " << ftftTuneFile.Data();
        }
      }
    } else if (Option == "Primary") {
      fPythia->settings.mode("Beams:idA", fBeamPDG);
      fPythia->settings.mode("Beams:frameType", 2);
      fPythia->settings.parm("Beams:eA", fMom);  // codespell:ignore parm
      fPythia->settings.parm("Beams:eB", 0.);    // codespell:ignore parm
      // apply the tune before the process settings below, which Tune:pp
      // would otherwise reset
      if (fTune == "FTFT" && !G4only) {
        if (!fPythia->readFile(ftftTuneFile.Data())) {
          LOG(fatal) << "FixedTargetGenerator: Pythia8 could not read tune "
                     << "settings from " << ftftTuneFile.Data();
        }
        LOG(info) << "FixedTargetGenerator: using Pythia8 tune "
                  << fTune.Data();
      }
    }
    if (JpsiMainly) {
      // use this for all onia productions
      fPythia->readString("Onia:all(3S1) = on");
      fPythia->readString(
          "443:new  J/psi  J/psi  3   0   0    3.09692    0.00009    3.09602   "
          " 3.09782  0.   1   1   0   1   0");
      fPythia->readString("443:addChannel = 1   1.    0      -13       13");
      fPythia->readString(
          "553:new  Upsilon  Upsilon  3   0   0    9.46030    0.00005    "
          "9.45980    9.46080  0.00000e+00   0   1   0   1   0");
      fPythia->readString("553:addChannel = 1   1.    0      -13       13");
    }
    if (DrellYan) {
      fPythia->readString("WeakSingleBoson:ffbar2gmZ = on");
      //   Z0/gamma  -> mu+ mu-
      fPythia->readString("23:onMode = off");
      fPythia->readString("23:onIfAll = 13 13");
      fPythia->readString("23:mMin = 0.5");
      fPythia->readString("PhaseSpace:mHatMin = 0.5");
      fPythia->readString("PartonLevel:FSR = on");
      fPythia->readString("PDF:pSet = 4");
    }
    if (PhotonCollision) {
      fPythia->readString("PhotonCollision:gmgm2mumu = on");
    }
    if (!DrellYan && !PhotonCollision && fPythia == fPythiaA) {
      // Angantyr turns any other process into a signal sub-collision; the
      // photon, prompt-photon and weak processes of the p / n instances have
      // negligible cross sections, so minimum bias is the inelastic part only
      fPythia->readString("SoftQCD:inelastic = on");
    } else if (!DrellYan && !PhotonCollision) {
      fPythia->readString("SoftQCD:inelastic = on");
      fPythia->readString("PhotonCollision:gmgm2mumu = on");
      fPythia->readString("PromptPhoton:all = on");
      fPythia->readString("WeakBosonExchange:all = on");
      fPythia->readString("WeakSingleBoson:all = on");
    }
    if (tauOnly) {
      fPythia->readString(
          "431:new  D_s+  D_s-  1   3   0    1.96849    0.00000    0.00000    "
          "0.00000  1.49900e-01   0   1   0   1   0");
      fPythia->readString(
          "431:addChannel = 1   0.0640000    0      -15       16");
    }

    // D_s -> tau nu_tau: Pythia8 has 6.4%, set the world average and rescale
    // the other channels, since it sets the tau neutrino yield
    SetDsToTauNuBR(fPythia, kDsToTauNuBR);
    // find all long lived particles in pythia
    Int_t n = 1;
    while (n != 0) {
      n = fPythia->particleData.nextId(n);
      std::shared_ptr<Pythia8::ParticleDataEntry> p =
          fPythia->particleData.particleDataEntryPtr(n);
      if (p->tau0() > 1) {
        std::string particle = std::to_string(n) + ":mayDecay = false";
        fPythia->readString(particle);
        LOG(info) << "Made " << p->name().c_str()
                  << " stable for Pythia, should decay in Geant4";
      }
    }
    // boost branching fraction of rare di-muon decays
    //                       eta  omega rho0  eta' phi
    if (fBoost != 1.) {
      LOG(info) << "Rescale BRs of dimuon decays in Pythia: " << fBoost;
      for (unsigned int i = 0; i < r.size(); ++i) {
        std::shared_ptr<Pythia8::ParticleDataEntry> V =
            fPythia->particleData.particleDataEntryPtr(r[i]);
        Pythia8::DecayChannel ch = V->channel(c[i]);
        if (TMath::Abs(ch.product(0)) != 13 ||
            TMath::Abs(ch.product(1)) != 13) {
          LOG(info) << "this is not the right decay channel: " << r[i] << " "
                    << c[i];
        } else {
          TString tmp = "";
          tmp += r[i];
          tmp += ":";
          tmp += c[i];
          tmp += ":bRatio =";
          tmp += fBoost * ch.bRatio();
          fPythia->readString(tmp.Data());
        }
      }
    }
    if (!fPythia->init()) {
      LOG(fatal) << "FixedTargetGenerator: Pythia8 initialisation failed for "
                 << "beam particle " << fBeamPDG << " at " << fMom << " GeV"
                 << (PhotonCollision ? " (PhotonCollision needs a beam PDF "
                                       "with a photon, e.g. a nucleon beam)"
                                     : "");
    }
  }
  // Initialize EvtGen.
  if (withEvtGen) {
    // Use EVTGENDATA environment variable to find EvtGen data files
    const char* evtgendata = getenv("EVTGENDATA");
    if (!evtgendata) {
      LOG(fatal) << "EVTGENDATA environment variable not set";
    }
    TString DecayFile = TString(evtgendata) + "/DECAY.DEC";

    TString ParticleFile = TString(evtgendata) + "/evt.pdl";
    std::cout << "Using $EVTGENDATA " << evtgendata << std::endl;
    EvtExternalGenList* extPtr = new EvtExternalGenList();
    std::list<EvtDecayBase*> models = extPtr->getListOfModels();
    TString UdecayFile = getenv("FAIRSHIP");
    UdecayFile += "/gconfig/USERDECAY.DEC";
    evtgenP = new Pythia8::EvtGenDecays(fPythiaP, DecayFile.Data(),
                                        ParticleFile.Data(), extPtr);
    evtgenP->readDecayFile(
        UdecayFile.Data());  // will make update of EvtGen with user decay file
    // use one instance of EvtGen, requires patch to Pythia8Plugins/EvtGen.h
    if (Option == "Primary") {
      evtgenN =
          new Pythia8::EvtGenDecays(fPythiaN, DecayFile.Data(), "", extPtr);
    }
    if (fPythiaA) {
      evtgenA =
          new Pythia8::EvtGenDecays(fPythiaA, DecayFile.Data(), "", extPtr);
    }
  }
  if (targetFromGeometry) {
    // Use geometry-based coordinates passed from run_simScript.py
    start[0] = xOff;
    start[1] = yOff;
    start[2] = startZ + zOff;
    end[0] = xOff;
    end[1] = yOff;
    end[2] = endZ;
    LOG(info) << "FixedTargetGenerator: Using geometry-based target "
                 "coordinates startZ="
              << startZ << " endZ=" << endZ;
    // find maximum interaction length
    bparam = shipgen::MeanMaterialBudget(start, end, mparam);
    maxCrossSection = mparam[9];
  } else if (targetName != "") {
    // Fallback to fragile TGeo navigation for backward compatibility
    TGeoNavigator* nav = gGeoManager->GetCurrentNavigator();
    if (nav->CheckPath(targetName)) {
      nav->cd(targetName);
    } else {
      LOG(fatal) << "Invalid target volume specified";
    }
    TGeoNode* target = nav->GetCurrentNode();
    TObjArray* nodes = target->GetVolume()->GetNodes();
    // Get the first and last node of the target to calculate the material seen
    TGeoNode* first = static_cast<TGeoNode*>(nodes->At(0));
    TGeoNode* last = static_cast<TGeoNode*>(nodes->At(nodes->GetLast()));
    nav->cd(targetName + "/" + first->GetName());
    TGeoBBox* sha = static_cast<TGeoBBox*>(first->GetVolume()->GetShape());
    Double_t dz = sha->GetDZ();
    Double_t origin[3] = {0, 0, -dz};
    Double_t master[3] = {0, 0, 0};
    nav->LocalToMaster(origin, master);
    startZ = master[2];
    nav->cd(targetName + "/" + last->GetName());
    sha = static_cast<TGeoBBox*>(last->GetVolume()->GetShape());
    dz = sha->GetDZ();
    origin[2] = +dz;
    nav->LocalToMaster(origin, master);
    endZ = master[2];
    start[0] = xOff;
    start[1] = yOff;
    start[2] = startZ + zOff;
    end[0] = xOff;
    end[1] = yOff;
    end[2] = endZ;
    // find maximum interaction length
    bparam = shipgen::MeanMaterialBudget(start, end, mparam);
    maxCrossSection = mparam[9];
  } else {
    LOG(fatal) << "No target set.";
  }

  return kTRUE;
}
// -------------------------------------------------------------------------

// -----   Destructor   ----------------------------------------------------
FixedTargetGenerator::~FixedTargetGenerator() = default;
// -------------------------------------------------------------------------

// -----   Passing the event   ---------------------------------------------
Bool_t FixedTargetGenerator::ReadEvent(FairPrimaryGenerator* cpg) {
  // Calculate beam smearing and painting
  auto [dx, dy] = CalculateBeamOffset(fsmearBeam, fPaintBeam);

  if (G4only) {
    // Geant4 determines the primary interaction point, so skip the expensive
    // interaction-point sampling below (it would only be discarded).
    IncrementCounter("generated_events");
    IncrementCounter("g4only_events");
    IncrementCounter("stored_tracks");
    cpg->AddTrack(fBeamPDG, 0., 0., fBeamMom, (xOff + dx) / cm,
                  (yOff + dy) / cm, start[2], -1, kTRUE, -1., 0., 1.);
    return kTRUE;
  }

  // Cascade input: read the first hadron of the event before placing it,
  // since its cascade depth sets how far into the target it is produced.
  Int_t nInteractions = 1;
  if (Option != "Primary") {
    if (nEntry == nEvents) {
      LOG(info) << "Rewind input file: " << nEntry;
      nEntry = 0;
    }
    nTree->GetEvent(nEntry);
    nEntry += 1;
    if (nTree->GetBranch("k")) {
      nInteractions = std::max(1, static_cast<Int_t>(TMath::Nint(ck)));
    }
  }

  Double_t zinter = 0;
  Double_t ZoverA = 1.;
  Double_t matZ = 0.;  // Z of the material at the interaction point
  if (!targetName.IsNull()) {
    // Interaction point, sampled along the beam line from the interaction
    // probability in the material (copied from GenieGenerator and adapted to
    // hadrons). A hadron from cascade depth k is produced in the k-th
    // interaction: each further interaction point is sampled from the material
    // after the previous one.
    constexpr int kMaxTries = 100000;
    Double_t sigma;
    Double_t zinterStart = start[2];
    for (Int_t iInter = 0; iInter < nInteractions; ++iInter) {
      const Double_t from[3] = {start[0], start[1], zinterStart};
      Double_t prob2int = -1.;
      Double_t rndm = 0.;
      Double_t zTry = zinterStart;
      int tries = 0;
      while (prob2int < rndm && tries < kMaxTries) {
        ++tries;
        // place x,y,z uniform along path
        zTry = gRandom->Uniform(zinterStart, end[2]);
        Double_t point[3] = {xOff, yOff, zTry};
        bparam = shipgen::MeanMaterialBudget(from, point, mparam);
        Double_t interLength = mparam[8];
        TGeoNode* node = gGeoManager->FindNode(point[0], point[1], point[2]);
        TGeoMaterial* mat = nullptr;
        if (node && !gGeoManager->IsOutside()) {
          mat = node->GetVolume()->GetMaterial();
          ZoverA = mat->GetZ() / mat->GetA();
          matZ = mat->GetZ();
          sigma = shipgen::NuclearCrossSection_mbarn(*mat);
          prob2int = TMath::Exp(-interLength) * sigma / maxCrossSection;
        } else {
          prob2int = 0.;
        }
        rndm = gRandom->Uniform(0., 1.);
      }
      if (prob2int < rndm) {
        // no material left downstream: keep the previous interaction point
        break;
      }
      zinter = zTry;
      zinterStart = zinter;
    }
    zinter = zinter * cm;
  }
  Pythia8::Pythia* fPythia;
  if (Option == "Primary") {
    constexpr int kMaxPythiaRetries = 100;
    // Angantyr where the material is the chosen nucleus, beam + p / beam + n
    // elsewhere (e.g. the He gaps between the tungsten blocks)
    const Bool_t useAngantyr = fPythiaA && TMath::Nint(matZ) == fAngZ;
    if (fPythiaA && !useAngantyr) {
      IncrementCounter("angantyr_other_material_events");
    }
    if (useAngantyr) {
      int retries = 0;
      while (!fPythiaA->next()) {
        if (++retries >= kMaxPythiaRetries) {
          LOG(error) << "PythiaA (Angantyr) failed to generate an event after "
                     << kMaxPythiaRetries << " retries";
          return kFALSE;
        }
        LOG(warning) << "PythiaA (Angantyr) failed to generate event, retry "
                     << retries;
      }
      // from the nucleon-nucleon CM frame to the lab (nucleus at rest),
      // production vertices included
      for (Int_t ii = 0; ii < fPythiaA->event.size(); ++ii) {
        Pythia8::Particle& part = fPythiaA->event[ii];
        Pythia8::Vec4 p = part.p();
        p.bst(0., 0., fAngBeta);
        part.p(p);
        Pythia8::Vec4 v = part.vProd();
        v.bst(0., 0., fAngBeta);
        part.vProd(v);
      }
      if (withEvtGen) {
        evtgenA->decay();
      }
      IncrementCounter("angantyr_events");
      fPythia = fPythiaA;
    } else if (gRandom->Uniform(0., 1.) < ZoverA) {
      int retries = 0;
      while (!fPythiaP->next()) {
        if (++retries >= kMaxPythiaRetries) {
          LOG(error) << "PythiaP failed to generate an event after "
                     << kMaxPythiaRetries << " retries";
          return kFALSE;
        }
        LOG(warning) << "PythiaP failed to generate event, retry " << retries;
      }
      if (withEvtGen) {
        evtgenP->decay();
      }
      fPythia = fPythiaP;
    } else {
      int retries = 0;
      while (!fPythiaN->next()) {
        if (++retries >= kMaxPythiaRetries) {
          LOG(error) << "PythiaN failed to generate an event after "
                     << kMaxPythiaRetries << " retries";
          return kFALSE;
        }
        LOG(warning) << "PythiaN failed to generate event, retry " << retries;
      }
      if (withEvtGen) {
        evtgenN->decay();
      }
      fPythia = fPythiaN;
    }
  } else {
    // the first hadron of the event was read above; reject an event that the
    // input file cuts short before using any of it
    const Int_t nHadrons =
        hasHadronCount ? static_cast<Int_t>(TMath::Nint(n_hadrons)) : 2;
    if (nEntry + nHadrons - 1 > nEvents) {
      LOG(error) << "FixedTargetGenerator: input ends inside an event";
      return kFALSE;
    }
    IncrementCounter("charm_input_pairs");
    // primary: produced by the beam proton, cascade depth 1. Files without
    // the depth branch tag the beam proton by its zero transverse momentum,
    // which misses beam protons that scattered elastically before.
    const Bool_t isPrimary =
        nTree->GetBranch("k")
            ? ck < 1.5
            : n_mid == 2212 && (n_mpx * n_mpx + n_mpy * n_mpy) < 1E-5;
    // sanity check, count number of p.o.t. on input file.
    // every event appears twice, i.e.
    if (isPrimary) {
      pot += 0.5;
      ntotprim += 1;
    }
    Int_t idabs = static_cast<int>(TMath::Abs(n_id));
    if (idabs == 431) {
      nDsprim += 1;
    }
    fPythiaP->event.reset();
    Int_t nID1 = n_id;
    fPythiaP->event.append(static_cast<int>(n_id), 1, 0, 0, n_px, n_py, n_pz,
                           n_E, n_M, 0., 9.);
    TMCProcess procID = kPTransportation;
    if (isPrimary) {
      procID = kPPrimary;
    }
    cpg->AddTrack(static_cast<int>(n_mid), n_mpx, n_mpy, n_mpz,
                  (xOff + dx) * cm, (yOff + dy) * cm, zinter * cm, -1, kFALSE,
                  n_mE, 0., wspill, procID);
    IncrementCounter("stored_tracks");
    // the other heavy-flavour hadrons of the event
    for (Int_t iHadron = 1; iHadron < nHadrons; ++iHadron) {
      nTree->GetEvent(nEntry);
      if (nHadrons == 2 && nID1 * n_id > 0) {
        LOG(info) << "same sign charm: " << nEntry << ", " << nID1 << ", "
                  << n_id;
      }
      nEntry += 1;
      fPythiaP->event.append(static_cast<int>(n_id), 1, 0, 0, n_px, n_py, n_pz,
                             n_E, n_M, 0., 9.);
    }
    fPythiaP->next();
    fPythia = fPythiaP;
  }
  if (withEvtGen) {
    fPythia->moreDecays();
  }  // let the very short lived resonances decay via Pythia8
  if (Debug) {
    fPythia->event.list();
  }
  TMCProcess procID;
  for (Int_t ii = 1; ii < fPythia->event.size(); ii++) {
    Double_t e = fPythia->event[ii].e();
    Double_t m = fPythia->event[ii].m();
    Double_t pz = fPythia->event[ii].pz();
    Int_t id = fPythia->event[ii].id();
    Bool_t wanttracking = kTRUE;
    if (e - m < EMax || !fPythia->event[ii].isFinal() || pz < 0) {
      wanttracking = kFALSE;
    }
    if (DrellYan || PhotonCollision || OnlyMuons) {
      // don't track underlying event
      if (fabs(id) != 13) {
        wanttracking = kFALSE;
      }
    }
    // nuclei (PDG 100ZZZAAAI): in Angantyr events the target nucleus and the
    // remnants Pythia builds from the non-interacting nucleons (100ZZZAAA9).
    // Registered in TDatabasePDG, always written to MCTrack (KeepLastTrack
    // below), never tracked: Pythia gives the remnants no nuclear
    // de-excitation, and Geant4 is only handed particles with tracking on.
    const Bool_t isNucleus = std::abs(id) >= 1000000000;
    if (isNucleus) {
      wanttracking = kFALSE;
      RegisterNucleus(id, m);
      IncrementCounter("stored_nuclei");
    }
    Double_t z = fPythia->event[ii].zProd() * mm + zinter * cm;
    Double_t x = fPythia->event[ii].xProd() * mm + xOff * cm + dx * cm;
    Double_t y = fPythia->event[ii].yProd() * mm + yOff * cm + dy * cm;
    Double_t tof = PythiaTimeToS(fPythia->event[ii].tProd());
    Double_t px = fPythia->event[ii].px();
    Double_t py = fPythia->event[ii].py();
    Int_t im = fPythia->event[ii].mother1() - 1;
    procID = kPPrimary;
    if (Option != "Primary") {
      procID = kPDecay;
      im += 1;
      if (ii == 1) {
        procID = kPHadronic;
      }
    } else {
      if (ii < 3) {
        im = -1;
      }
    }
    IncrementCounter("stored_tracks");
    if (wanttracking) {
      IncrementCounter("tracked_final_state_particles");
    } else {
      IncrementCounter("skipped_final_state_particles");
    }
    cpg->AddTrack(id, px, py, pz, x * cm, y * cm, z * cm, im, wanttracking, e,
                  tof, wspill, procID);
    if (isNucleus) {
      KeepLastTrack();
    }
    if (withNtuple) {
      int idabs = TMath::Abs(id);
      if (idabs < 10) {
        continue;
      }
      if (idabs < 18 || idabs == 22 || idabs == 111 || idabs == 221 ||
          idabs == 223 || idabs == 331 || idabs == 211 || idabs == 113 ||
          idabs == 333 || idabs == 321 || idabs == 2212) {
        Int_t moID = fPythia->event[im + 1].id();
        fNtuple->Fill(0, id, px, py, pz, e, x * cm, y * cm, z * cm, moID);
      }
    }
  }
  IncrementCounter("generated_events");
  return kTRUE;
}
// -------------------------------------------------------------------------
