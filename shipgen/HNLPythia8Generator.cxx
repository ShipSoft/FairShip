// SPDX-License-Identifier: LGPL-3.0-or-later
// SPDX-FileCopyrightText: Copyright CERN for the benefit of the SHiP
// Collaboration

#include "HNLPythia8Generator.h"

#include <cmath>

#include "BeamSmearingUtils.h"
#include "FairPrimaryGenerator.h"
#include "PythiaUnits.h"
#include "TDatabasePDG.h"  // for TDatabasePDG
#include "TMath.h"
#include "TROOT.h"
#include "TSystem.h"
using shipgen::PythiaLengthToCm;
using shipgen::PythiaTimeToS;
// Lengths inside this generator are in Pythia8 units (mm); the setters convert
// from cm and AddTrack gets cm.
constexpr Double_t kPythiaMm = 1.;
constexpr Double_t kPythiaCm = shipgen::kPythiaLengthPerCm;
const Bool_t debug = false;
// using namespace Pythia8;

// -----   Default constructor   -------------------------------------------
HNLPythia8Generator::HNLPythia8Generator() {
  fId = 2212;                 // proton
  fMom = 400;                 // proton
  fHNL = 9900015;             // HNL  pdg code
  fLmin = 5000. * kPythiaCm;  // min decay length along the HNL flight direction
                              // (50 m, stored in Pythia units, mm)
  fLmax = 12000. * kPythiaCm;  // max decay length along the HNL flight
                               // direction (120 m, stored in Pythia units, mm)
  fFDs = 7.7 / 10.4;           // correction for Pythia6 to match measured Ds
                               // production.
  // TODO(olantwin, 2026-08-12): cite source of 7.7/10.4
  fsmearBeam = 8 * kPythiaMm;  // default value for smearing beam (8 mm)
  fPaintBeam = 5 * kPythiaCm;  // default value for painting beam (5 cm)
  fInputFile = nullptr;
  fnRetries = 0;
  fShipEventNr = 0;
  fPythia = new Pythia8::Pythia();
}
// -------------------------------------------------------------------------

// -----   Default constructor   -------------------------------------------
Bool_t HNLPythia8Generator::Init() {
  if (debug) {
    List(9900015);
  }
  if (fUseRandom1) fRandomEngine = std::make_shared<PyTr1Rng>();
  if (fUseRandom3) fRandomEngine = std::make_shared<PyTr3Rng>();
  fPythia->setRndmEnginePtr(fRandomEngine);
  fn = 0;
  if (fextFile) {
    if (firstEvent < 0) {
      LOG(error) << "HNLPythia8Generator: firstEvent must be >= 0, got "
                 << firstEvent;
      return kFALSE;
    }
    fInputFile = TFile::Open(fextFile->c_str(), "READ");
    LOG(info) << "Open external file with charm or beauty hadrons: "
              << *fextFile;
    if (!fInputFile) {
      LOG(error) << "HNLPythia8Generator: error opening input file "
                 << *fextFile;
      delete fInputFile;
      fInputFile = nullptr;
      return kFALSE;
    }

    fTree = fInputFile->Get<TTree>("pythia6");
    if (!fTree) {
      LOG(error) << "HNLPythia8Generator: cannot find tree pythia6 in file "
                 << *fextFile;
      fInputFile->Close();
      delete fInputFile;
      fInputFile = nullptr;
      return kFALSE;
    }
    fNevents = fTree->GetEntries();
    if (firstEvent >= fNevents) {
      LOG(error) << "HNLPythia8Generator: firstEvent " << firstEvent
                 << " is out of range for " << fNevents << " entries";
      fInputFile->Close();
      delete fInputFile;
      fInputFile = nullptr;
      fTree = nullptr;
      return kFALSE;
    }
    fn = firstEvent;
    bool ok = true;
    ok &= (fTree->SetBranchAddress("id", &hid) >= 0);
    ok &= (fTree->SetBranchAddress("px", &hpx) >= 0);
    ok &= (fTree->SetBranchAddress("py", &hpy) >= 0);
    ok &= (fTree->SetBranchAddress("pz", &hpz) >= 0);
    ok &= (fTree->SetBranchAddress("E", &hE) >= 0);
    ok &= (fTree->SetBranchAddress("M", &hM) >= 0);
    ok &= (fTree->SetBranchAddress("mid", &mid) >= 0);
    ok &= (fTree->SetBranchAddress("mpx", &mpx) >= 0);
    ok &= (fTree->SetBranchAddress("mpy", &mpy) >= 0);
    ok &= (fTree->SetBranchAddress("mpz", &mpz) >= 0);
    ok &= (fTree->SetBranchAddress("mE", &mE) >= 0);
    if (!ok) {
      LOG(error) << "HNLPythia8Generator: failed to bind one or more required "
                    "branches";
      fInputFile->Close();
      delete fInputFile;
      fInputFile = nullptr;
      fTree = nullptr;
      return kFALSE;
    }
  } else {
    LOG(debug) << "Beam Momentum " << fMom;
    fPythia->settings.mode("Beams:idA", fId);
    fPythia->settings.mode("Beams:idB", 2212);
    fPythia->settings.mode("Beams:frameType", 2);
    fPythia->settings.parm("Beams:eA", fMom);  // codespell:ignore parm
    fPythia->settings.parm("Beams:eB", 0.);    // codespell:ignore parm
  }
  TDatabasePDG* pdgBase = TDatabasePDG::Instance();
  auto* hnl = pdgBase->GetParticle(fHNL);
  if (!hnl) {
    LOG(error) << "HNLPythia8Generator: PDG " << fHNL
               << " not found in ROOT database";
    if (fInputFile) {
      fInputFile->Close();
      delete fInputFile;
      fInputFile = nullptr;
      fTree = nullptr;
    }
    return kFALSE;
  }
  Double_t root_ctau = hnl->Lifetime();
  fctau = fPythia->particleData.tau0(fHNL);  //* 3.3333e-12
  LOG(debug) << "tau root " << root_ctau << "[s] ctau root = "
             << root_ctau * ShipUnit::s * ShipUnit::c_light << "[cm]";
  LOG(debug) << "ctau pythia " << fctau << "[mm]";
  if (debug) {
    List(9900015);
  }
  fPythia->init();
  return kTRUE;
}
// -------------------------------------------------------------------------

// -----   Destructor   ----------------------------------------------------
HNLPythia8Generator::~HNLPythia8Generator() {
  if (fInputFile) {
    fInputFile->Close();
    delete fInputFile;
    fInputFile = nullptr;
    fTree = nullptr;
  }
  delete fPythia;
  fPythia = nullptr;
}
// -------------------------------------------------------------------------

// -----   Passing the event   ---------------------------------------------
Bool_t HNLPythia8Generator::ReadEvent(FairPrimaryGenerator* cpg) {
  Double_t tp, tS, zp, xp, yp, zS, xS, yS, pz, px, py, e, w;
  Double_t tm, zm, xm, ym, pmz, pmx, pmy, em;
  Double_t dx = 0, dy = 0;  // beam offset, also applied to the decay products
  Int_t im;
  // take HNL decay of Pythia, move it to the SHiP decay region
  // recalculate decay time
  // weight event with exp(-t_ship/tau_HNL) / exp(-t_pythia/tau_HNL)

  int iHNL = 0;  // index of the chosen HNL (the 1st one), also ensures that at
                 // least 1 HNL is produced
  std::vector<int>
      dec_chain;  // pythia indices of the particles to be stored on the stack
  std::vector<int> hnls;  // pythia indices of HNL particles
  do {
    if (fextFile) {
      // take charm or beauty hadron from external file
      // correct for too much Ds produced by pythia6
      bool x = true;
      while (x) {
        if (fn == fNevents) {
          LOG(warning) << "End of input file. Rewind.";
        }
        fTree->GetEntry(fn % fNevents);
        fn++;
        if (static_cast<int>(fabs(hid[0])) != 431) {
          x = false;
        } else {
          Double_t rnr = gRandom->Uniform(0, 1);
          if (rnr < fFDs) {
            x = false;
          };
          // cout<<"what is x "<<x<<" id "<<int(fabs(hid[0]))<<" rnr " << rnr
          // <<" "<< fFDs <<std::endl ;
        }
      }
      fPythia->event.reset();
      fPythia->event.append((Int_t)hid[0], 1, 0, 0, hpx[0], hpy[0], hpz[0],
                            hE[0], hM[0], 0., 9.);
    }
    fPythia->next();
    for (int i = 0; i < fPythia->event.size(); i++) {
      // find first HNL
      if (abs(fPythia->event[i].id()) == fHNL) {
        hnls.push_back(i);
      }
    }
    IncrementCounter("hnl_candidates", hnls.size());
    if (hnls.size() > 1) {
      IncrementCounter("hnl_multi_candidate_tries");
    }
    iHNL = hnls.size();
    if (iHNL == 0) {
      fnRetries += 1;
    } else {
      // filter HNLs by vessel acceptance
      std::vector<int> accepted;
      for (int idx : hnls) {
        if (IsInVesselAcceptance(fPythia->event[idx].px(),
                                 fPythia->event[idx].py(),
                                 fPythia->event[idx].pz())) {
          accepted.push_back(idx);
        }
      }
      IncrementCounter("hnl_accepted_candidates", accepted.size());
      if (accepted.empty()) {
        iHNL = 0;
        hnls.clear();
        fnGeoRejects += 1;
        continue;
      }
      int r = static_cast<int>(gRandom->Uniform(0, accepted.size()));
      int i = accepted[r];
      // production vertex
      zp = fPythia->event[i].zProd();
      xp = fPythia->event[i].xProd();
      yp = fPythia->event[i].yProd();
      tp = fPythia->event[i].tProd();
      // momentum
      pz = fPythia->event[i].pz();
      px = fPythia->event[i].px();
      py = fPythia->event[i].py();
      e = fPythia->event[i].e();
      // new decay vertex
      Double_t LS = gRandom->Uniform(fLmin, fLmax);  // mm, G4 and Pythia8 units
      Double_t p = TMath::Sqrt(px * px + py * py + pz * pz);
      Double_t lam = LS / p;
      xS = xp + lam * px;
      yS = yp + lam * py;
      zS = zp + lam * pz;
      Double_t gam = e / TMath::Sqrt(e * e - p * p);
      Double_t beta = p / e;
      tS = tp + LS / beta;  // decay time in Pythia units (mm/c): flight
                            // distance over dimensionless beta
      // decay probability density at LS, normalised for the uniform sampling
      // of LS over [fLmin, fLmax]
      w = TMath::Exp(-LS / (beta * gam * fctau)) *
          ((fLmax - fLmin) / (beta * gam * fctau));
      im = (Int_t)fPythia->event[i].mother1();
      zm = fPythia->event[im].zProd();
      xm = fPythia->event[im].xProd();
      ym = fPythia->event[im].yProd();
      pmz = fPythia->event[im].pz();
      pmx = fPythia->event[im].px();
      pmy = fPythia->event[im].py();
      em = fPythia->event[im].e();
      tm = fPythia->event[im].tProd();
      // foresee finite beam size
      const auto offset = CalculateBeamOffset(fsmearBeam, fPaintBeam);
      dx = offset.first;
      dy = offset.second;
      if (fextFile) {
        // take grand mother particle from input file, to know if primary or
        // secondary production
        cpg->AddTrack((Int_t)mid[0], mpx[0], mpy[0], mpz[0],
                      PythiaLengthToCm(xm) + PythiaLengthToCm(dx),
                      PythiaLengthToCm(ym) + PythiaLengthToCm(dy),
                      PythiaLengthToCm(zm), -1, false, mE[0], 0., 1.);
        cpg->AddTrack(
            (Int_t)fPythia->event[im].id(), pmx, pmy, pmz,
            PythiaLengthToCm(xm) + PythiaLengthToCm(dx),
            PythiaLengthToCm(ym) + PythiaLengthToCm(dy), PythiaLengthToCm(zm),
            0, false, em, PythiaTimeToS(tm),
            w);  // convert pythia's (x,y,z[mm], t[mm/c]) to ([cm], [s])
        cpg->AddTrack(fHNL, px, py, pz,
                      PythiaLengthToCm(xp) + PythiaLengthToCm(dx),
                      PythiaLengthToCm(yp) + PythiaLengthToCm(dy),
                      PythiaLengthToCm(zp), 1, false, e, PythiaTimeToS(tp), w);
        KeepLastTrack();
      } else {
        cpg->AddTrack(
            (Int_t)fPythia->event[im].id(), pmx, pmy, pmz,
            PythiaLengthToCm(xm) + PythiaLengthToCm(dx),
            PythiaLengthToCm(ym) + PythiaLengthToCm(dy), PythiaLengthToCm(zm),
            -1, false, em, PythiaTimeToS(tm),
            w);  // convert pythia's (x,y,z[mm], t[mm/c]) to ([cm], [s])
        cpg->AddTrack(fHNL, px, py, pz,
                      PythiaLengthToCm(xp) + PythiaLengthToCm(dx),
                      PythiaLengthToCm(yp) + PythiaLengthToCm(dy),
                      PythiaLengthToCm(zp), 0, false, e, PythiaTimeToS(tp), w);
        KeepLastTrack();
      }
      // bookkeep the indices of stored particles
      dec_chain.push_back(im);
      dec_chain.push_back(i);
      // cout << endl << " insert mother pdg=" <<fPythia->event[im].id() << "
      // pmz = " << pmz << " [GeV],  zm = " << zm << " [mm] tm = " << tm << "
      // [mm/c]" << endl; cout << " ----> insert HNL =" << fHNL << " pz = " <<
      // pz << " [GeV] zp = " << zp << " [mm] tp = " << tp << " [mm/c]" << endl;
      iHNL = i;
    }
  } while (iHNL ==
           0);  // ----------- avoid rare empty events w/o any HNL's produced

  if (fShipEventNr % 100 == 0) {
    LOGF(info, "ship event %i / pythia event-nr %i", fShipEventNr, fn);
  }
  fShipEventNr += 1;
  // fill a container with pythia indices of the HNL decay chain
  for (int k = 0; k < fPythia->event.size(); k++) {
    // if daughter of HNL, copy
    im = fPythia->event[k].mother1();
    while (im > 0) {
      if (im == iHNL) {
        break;
      }  // pick the decay products of only 1 chosen HNL
      // if ( abs(fPythia->event[im].id())==fHNL && im == iHNL ){break;}
      else {
        im = fPythia->event[im].mother1();
      }
    }
    if (im < 1) {
      continue;
    }
    dec_chain.push_back(k);
  }

  // go over daughters and store them on the stack, starting from 2 to account
  // for HNL and its mother
  for (std::vector<int>::iterator it = dec_chain.begin() + 2;
       it != dec_chain.end(); ++it) {
    // pythia index of the particle to store
    int k = *it;
    // find mother position on the output stack: impy -> im
    int impy = fPythia->event[k].mother1();
    std::vector<int>::iterator itm =
        std::find(dec_chain.begin(), dec_chain.end(), impy);
    im = -1;  // safety
    if (itm != dec_chain.end())
      im = itm - dec_chain.begin();  // convert iterator into sequence number

    Bool_t wanttracking = false;
    if (fPythia->event[k].isFinal()) {
      wanttracking = true;
    }
    pz = fPythia->event[k].pz();
    px = fPythia->event[k].px();
    py = fPythia->event[k].py();
    e = fPythia->event[k].e();
    if (fextFile) {
      im += 1;
    }
    IncrementCounter("hnl_stored_decay_products");
    // the decay products get the same beam offset as the HNL
    cpg->AddTrack((Int_t)fPythia->event[k].id(), px, py, pz,
                  PythiaLengthToCm(xS) + PythiaLengthToCm(dx),
                  PythiaLengthToCm(yS) + PythiaLengthToCm(dy),
                  PythiaLengthToCm(zS), im, wanttracking, e, PythiaTimeToS(tS),
                  w);
    KeepLastTrack();
    // std::cout <<k<< " insert pdg =" <<fPythia->event[k].id() << " pz = " <<
    // pz << " [GeV] zS = " << zS << " [mm] tS = " << tS << "[mm/c]" <<  endl;
  }
  return kTRUE;
}
// -------------------------------------------------------------------------
void HNLPythia8Generator::SetParameters(char* par) {
  // Set Parameters
  fPythia->readString(par);
  LOG(debug) << "fPythia->readString(\"" << par << "\")";
}

// -------------------------------------------------------------------------
