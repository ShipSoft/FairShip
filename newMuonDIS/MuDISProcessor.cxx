// SPDX-License-Identifier: LGPL-3.0-or-later
// SPDX-FileCopyrightText: Copyright CERN for the benefit of the SHiP
// Collaboration

#include "MuDISProcessor.h"

#include <TFile.h>
#include <TTree.h>

#include <cmath>
#include <iomanip>
#include <iostream>
#include <set>

#include "FairLogger.h"
#include "TMath.h"
#include "TROOT.h"
#include "TRandom.h"
#include "TRotation.h"
#include "TSystem.h"
#include "TVectorD.h"

using namespace ShipMuDIS;

// Pythia6 routine that, among others, sums the statistics of the photon
// components of a gamma/lepton beam into PYINT5 (ISAVE = 5), as PYSTAT does.
extern "C" void pysave_(int* isave, int* iga);

namespace {
// Store Pythia6's cross-section estimate for all events generated since the
// last initialisation, i.e. for one target nucleon.
void StoreTargetXsec(TPythia6* pythia, int nEvents, bool isProton,
                     MuonDISBranches& branches) {
  if (nEvents < 1) return;
  if (pythia->GetMINT(121) > 1) {
    int isave = 5, iga = 0;
    pysave_(&isave, &iga);
  }
  const auto* stats = pythia->GetPyint5();
  const unsigned target = isProton ? 1 : 0;
  // PARI(1) is XSEC(0,3) after the last event; NGEN(0,3) and NGEN(0,1) count
  // the accepted and tried events, summed over the photon components.
  branches.xsecByTarget[target] = pythia->GetPARI(1);
  branches.xsecAccepted[target] = stats->NGEN[2][0];
  branches.xsecTried[target] = stats->NGEN[0][0];
  LOG(debug) << " -- Pythia6 cross section " << (isProton ? "p" : "n")
             << ": PARI(1) " << pythia->GetPARI(1) << " mb, XSEC(0,3) "
             << stats->XSEC[2][0] << " mb, from " << stats->NGEN[2][0]
             << " accepted of " << stats->NGEN[0][0] << " tried events";
}

double DISMinLength(const std::string& label, const MuonPath& path) {
  // Restrict MS to the material tail in accumulated z, with gaps removed.
  return label.find("MS") != label.npos
             ? path.GetLengthAtZ(
                   path.GetstartZ() +
                   std::max(0., path.GetZLength() - kMuonShieldTailZ))
             : 0.;
}
}  // namespace

// -----   Default constructor   -------------------------------------------
MuDISProcessor::MuDISProcessor() {
  ftree = nullptr;
  fouttree = nullptr;

  fLogger = FairLogger::GetLogger();
  fnEvts = -1;
  fstartEvt = 0;
  fPythia = TPythia6::Instance();

  fMinPythiaP = 2;
  fnDIS = 10;
  fP6seed = 0;
}

bool MuDISProcessor::init(const int& aEvts, const int& aStart,
                          const double& aMinPythiaP, const int& aDIS,
                          const int& aSeed, const double& aZmax,
                          const double& aZmin) {
  fnEvts = aEvts;
  fstartEvt = aStart;
  fMinPythiaP = aMinPythiaP;
  if (aDIS <= 0) {
    LOG(warn) << " -- Invalid value passed for nDIS: " << aDIS
              << ", should be strictly positive.";
    return false;
  } else {
    fnDIS = aDIS;
  }
  fP6seed = aSeed;
  fGeoProcessor.SetZmax(aZmax);
  fGeoProcessor.SetZmin(aZmin);
  return true;
}

void MuDISProcessor::initPythia6() {
  // set process 1=QCD, 2=DY/others
  fPythia->SetMSEL(2);
  // set min hard scale: 2 GeV --->try 1.5 for soft muons ?
  fPythia->SetPARP(2, fMinPythiaP);
  // disable decay for those PDGID
  unsigned hadrons[10] = {211,  321,  130,  310,  3112,
                          3122, 3222, 3312, 3322, 3334};
  for (unsigned ikf(0); ikf < 10; ++ikf) {
    int kc = fPythia->Pycomp(hadrons[ikf]);
    fPythia->SetMDCY(kc, 1, 0);
  }

  int seed = static_cast<int>(fP6seed % 900000000);
  LOG(info) << " * Pythia6 seed set to " << fP6seed << " wrapped to " << seed
            << std::endl;
  fPythia->SetMRPY(1, seed);
  // To direct specific verbose Pythia6 output to a special file.
  fPythia->SetMSTU(11, 11);
  // For standard output stream it would be:
  // fPythia->SetMSTU(11, 6);
  // Report a failed initialisation through MSTI(53) instead of stopping, so
  // that a muon without any process to generate can be skipped.
  fPythia->SetMSTP(127, 1);
}

void MuDISProcessor::rotate(const TVector3& pvec, const double& theta,
                            const double& phi, TVector3& newp) {
  // Rotate the daughter particle momentum to align with respect to the muon's
  // momentum."""

  TRotation rotation;
  rotation.RotateY(theta);  // Rotate around the Y-axis
  rotation.RotateZ(phi);    // Rotate around the Z-axis

  // Apply the rotation to the momentum vector
  newp = rotation * pvec;
}

Bool_t MuDISProcessor::InitFile(const char* fileName) {
  return InitFile(fileName, 0);
}

Bool_t MuDISProcessor::InitFiles(const std::vector<std::string>& fileNames) {
  return InitFiles(fileNames, 0);
}

// -----   Default constructor   -------------------------------------------
Bool_t MuDISProcessor::InitFile(const char* fileName, const int startEvent) {
  std::vector<std::string> fileNames = {fileName};
  return InitFiles(fileNames, startEvent);
}

Bool_t MuDISProcessor::InitFiles(const std::vector<std::string>& fileNames,
                                 const int startEvent) {
  if (fileNames.empty()) {
    LOG(error) << "MuDISProcessor: no input files provided. "
               << "Check the -f/--inputFile argument or input file glob.";
    return kFALSE;
  }
  for (const auto& fileName : fileNames) {
    if (fileName.empty()) {
      LOG(error) << "MuDISProcessor: received an empty input file name. "
                 << "Check the -f/--inputFile argument.";
      return kFALSE;
    }
  }

  LOG(info) << "Opening input file to find keys " << fileNames.at(0);
  TFile* testFile = TFile::Open(fileNames.at(0).c_str(), "READ");
  auto testKeys = testFile ? testFile->GetListOfKeys() : nullptr;
  if (testKeys == nullptr) {
    delete testFile;
    LOG(error) << "MuDISProcessor: Error opening input file " << fileNames.at(0)
               << ". Check that the path is correct and the file is a readable "
                  "ROOT file.";
    return kFALSE;
  }
  const bool hastree = testKeys->FindObject("cbmsim") != nullptr;
  testFile->Close();
  delete testFile;

  if (hastree) {
    delete ftree;
    ftree = new TChain("cbmsim");
    for (auto& f : fileNames) {
      LOG(info) << "Opening input file " << f;
      ftree->Add(f.c_str());
    }
    int treeEvts = ftree->GetEntries();
    LOG(info) << "Reading " << treeEvts << " entries.";

    bool ok = finEv.Setup(ftree);

    if (!ok) {
      LOG(error)
          << "MuDISProcessor: failed to bind one or more required branches";
      return kFALSE;
    }
    LOG(info) << "MuDISProcessor: Initialization successful.";
    return kTRUE;
  }
  return kFALSE;
}

bool MuDISProcessor::process_file(const std::string& input,
                                  const std::string& output) {
  std::vector<std::string> fileNames = {input};
  return process_file(fileNames, output);
}

bool MuDISProcessor::process_file(const std::vector<std::string>& input,
                                  const std::string& output) {
  Bool_t treeOK = InitFiles(input);

  if (!treeOK) {
    LOG(error) << " -- Error reading input files: n=" << input.size();
    if (input.size() > 0) LOG(error) << " first file: " << input[0];
    return false;
  }

  TFile* outfile = TFile::Open(output.c_str(), "RECREATE");
  if (!outfile) {
    LOG(error) << " -- Error creating outputfile: " << output;
    return false;
  }
  outfile->cd();
  fouttree = new TTree(
      "MuonDIS", "Muon information, DIS products and soft interaction tracks");
  foutEv.InitTree(fouttree);

  initPythia6();

  Long64_t n = ftree->GetEntries();
  LOG(info) << " * input tree with " << n << " entries" << std::endl;

  ProcessMuons();

  outfile->cd();
  fouttree->Write();
  outfile->Close();

  fGeoProcessor.PrintVolumes();
  return true;
}

void MuDISProcessor::initEvent() {
  // soft particles + detector hits
  foutEv.initEvent(100);
  // Number of DIS events generated per volume.
  for (unsigned i(0); i < nMats; ++i) {
    foutEv.br[i].initEvent(fnDIS);
  }
}

void MuDISProcessor::fillMCTracks(const Int_t aIdx) {
  // The muon first: the replay and the path use mcTrks[0] as the muon.
  foutEv.mcTrks.push_back((*finEv.MCTrack)[static_cast<unsigned>(aIdx)]);
  for (auto& tkIt : (*finEv.MCTrack)) {
    if (tkIt.GetMotherId() == aIdx) {
      std::string procName = tkIt.GetProcName().Data();
      if (procName.find("Muon nuclear interaction") == procName.npos)
        foutEv.mcTrks.push_back(tkIt);
    }
  }
}

bool MuDISProcessor::SetMuonSelection(const std::string& selection) {
  if (selection == "auto") {
    fMuonSelection = MuonSelection::kAuto;
  } else if (selection == "first") {
    fMuonSelection = MuonSelection::kFirst;
  } else if (selection == "hits") {
    fMuonSelection = MuonSelection::kWithHits;
  } else if (selection == "all") {
    fMuonSelection = MuonSelection::kAll;
  } else {
    LOG(error) << "MuDISProcessor: unknown muon selection " << selection
               << "; use auto, first, hits or all";
    return false;
  }
  return true;
}

std::vector<Int_t> MuDISProcessor::SelectMuons() const {
  std::vector<Int_t> selected;
  const auto& tracks = *finEv.MCTrack;
  if (tracks.empty()) return selected;
  const auto isMuon = [](const ShipMCTrack& t) {
    return std::abs(t.GetPdgCode()) == 13;
  };
  auto mode = fMuonSelection;
  if (mode == MuonSelection::kAuto)
    mode = isMuon(tracks.front()) ? MuonSelection::kFirst
                                  : MuonSelection::kWithHits;
  if (mode == MuonSelection::kFirst) {
    selected.push_back(0);  // checked to be a muon by the caller
    return selected;
  }
  std::set<Int_t> withHits;
  if (mode == MuonSelection::kWithHits) {
    for (const auto& hit : *finEv.ubtPt) withHits.insert(hit.GetTrackID());
    for (const auto& hit : *finEv.sbtPt) withHits.insert(hit.GetTrackID());
    for (const auto& hit : *finEv.sstPt) withHits.insert(hit.GetTrackID());
    for (const auto& hit : *finEv.tdPt) withHits.insert(hit.GetTrackID());
  }
  for (std::size_t i = 0; i < tracks.size(); ++i) {
    const auto index = static_cast<Int_t>(i);
    if (isMuon(tracks[i]) &&
        (mode == MuonSelection::kAll || withHits.count(index) > 0))
      selected.push_back(index);
  }
  return selected;
}

void MuDISProcessor::fillSBTHits(const Int_t aIdx) {
  for (auto& hitIt : (*finEv.sbtPt)) {
    if (hitIt.GetTrackID() == aIdx) {
      foutEv.sbtPt.push_back(hitIt);
    }
  }
}

void MuDISProcessor::fillUBTHits(const Int_t aIdx) {
  for (auto& hitIt : (*finEv.ubtPt)) {
    if (hitIt.GetTrackID() == aIdx) {
      foutEv.ubtPt.push_back(hitIt);
    }
  }
}

void MuDISProcessor::fillSSTHits(const Int_t aIdx) {
  for (auto& hitIt : (*finEv.sstPt)) {
    if (hitIt.GetTrackID() == aIdx) {
      foutEv.sstPt.push_back(hitIt);
    }
  }
}

void MuDISProcessor::fillTDHits(const Int_t aIdx) {
  for (const auto& hit : *finEv.tdPt) {
    if (hit.GetTrackID() == aIdx) foutEv.tdPt.push_back(hit);
  }
}

void MuDISProcessor::generateDISevents(const std::string& tType,
                                       const double& amuonW,
                                       const std::string& aLabel,
                                       const MuonPath& aPath,
                                       MuonDISBranches& aDISBr) {
  // for Pythia beam, just use the initial muon momentum...
  //@FIXME AMM - is this OK ? Reinitialising each time will be too heavy...
  if (aPath.GetNSlices() < 1) {
    LOG(error)
        << " --- calling generateDISevents on an empty path. Doing nothing.";
    return;
  }
  aDISBr.nDISevtsGenerated = 0;
  double P = aPath.GetMomentum(0);
  LOG(debug) << " ** initial mu momentum: " << foutEv.mcTrks.front().GetP()
             << " Pythia init P: " << P;

  if (P < fMinPythiaP) {
    LOG(info) << " --- calling Pythia initialise with momentum " << P
              << " in material " << aLabel
              << " , min value for Pythia is: " << fMinPythiaP
              << ". Doing nothing.";
    return;
  }
  fPythia->Initialize("FIXT", tType.c_str(), "p+", P);  // target = "p+"
  if (fPythia->GetMSTI(53) == 1) {
    LOG(warn) << " --- Pythia found nothing to generate for momentum " << P
              << " in material " << aLabel
              << " on a proton target. Skipping this muon.";
    return;
  }
  aDISBr.pPythia = P;
  bool isProton = true;
  // print summary of initialisation params
  // fPythia->Pylist(1);

  // Preserve the shield's material-tail restriction in compact z, then sample
  // actual segment length so changes of direction do not bias the vertices.
  const double minLength = DISMinLength(aLabel, aPath);
  double lastxs = 0;
  int targetEvents = 0;  // events generated since the last initialisation
  for (int ia(0); ia < fnDIS; ++ia) {
    LOG(debug) << " ---- Processing DIS event " << ia;
    //@FIXME AMM - half-way through, we change to neutron target with 50-50 :
    //---> update to real material ??
    if (ia == static_cast<int>(fnDIS / 2)) {
      StoreTargetXsec(fPythia, targetEvents, isProton, aDISBr);
      fPythia->Initialize("FIXT", tType.c_str(), "n0", P);  // target = "n0"
      if (fPythia->GetMSTI(53) == 1) {
        LOG(warn) << " --- Pythia found nothing to generate for momentum " << P
                  << " in material " << aLabel
                  << " on a neutron target. Keeping only the " << ia
                  << " proton events for this muon.";
        break;
      }
      isProton = false;
      targetEvents = 0;
    }

    // Choose a point on the measured segments, excluding spatial jumps.
    unsigned slice = 0;
    double realz = aPath.GetZAtLength(
        gRandom->Uniform(minLength, aPath.GetLength()), slice);
    double sliceP = aPath.GetMomentum(slice);
    if (sliceP == 0) {
      LOG(error) << " --- Slice in z has momentum " << sliceP
                 << ". Skipping DIS event " << ia;
      continue;
    }

    fPythia->GenerateEvent();
    aDISBr.nDISevts++;
    targetEvents++;
    // clean all but final stable particles
    fPythia->Pyedit(1);

    lastxs = fPythia->GetPARI(1);      // in mb
    aDISBr.DISxsec.push_back(lastxs);  // in mb
    aDISBr.DIStarget.push_back(isProton);
    aDISBr.DISgenIndex.push_back(aDISBr.nDISevts - 1);

    aDISBr.DISvz.push_back(realz);
    aDISBr.DISvx.push_back(aPath.GetX(realz, slice));
    aDISBr.DISvy.push_back(aPath.GetY(realz, slice));
    aDISBr.DISvt.push_back(aPath.GetTimeNs(realz, slice));

    double theta = TMath::ACos(aPath.Getpz(slice) / sliceP);
    // returns phi between -pi and pi
    double phi = TMath::ATan2(aPath.Getpy(slice), aPath.Getpx(slice));

    unsigned ndaugh = fPythia->GetN();
    aDISBr.nDISdau.push_back(ndaugh);

    // loop over daughters and rotate in muon input direction
    for (unsigned itrk(1); itrk < ndaugh + 1; ++itrk) {
      DISparticle adau;
      adau.pid = fPythia->GetK(itrk, 2);
      TVector3 dauP(0, 0, 0);
      TVector3 indauP(fPythia->GetP(itrk, 1), fPythia->GetP(itrk, 2),
                      fPythia->GetP(itrk, 3));
      rotate(indauP, theta, phi, dauP);
      adau.px = dauP.X();
      adau.py = dauP.Y();
      adau.pz = dauP.Z();
      // A spatial rotation leaves the Pythia event-record energy unchanged.
      adau.E = fPythia->GetP(itrk, 4);
      aDISBr.DISparticles.push_back(adau);
    }  // loop on daughters

    //
  }  // loop on DIS events
  StoreTargetXsec(fPythia, targetEvents, isProton, aDISBr);

  aDISBr.nDISevtsGenerated = aDISBr.nDISevts;

  // Normalize to the density integrated over the sampled path interval.
  if (aDISBr.nDISevts > 0)
    aDISBr.wDIS =
        amuonW / aDISBr.nDISevts * aPath.GetWeightedDensity(minLength);

  LOG(debug) << " -- path " << aLabel << " muonW " << amuonW
             << " -- size of DISparticles collections: " << std::endl
             << " ---- particles: " << aDISBr.DISparticles.size() << std::endl
             << " ---- nDIS events: " << aDISBr.nDISevts << std::endl
             << " ---- weightDIS: " << aDISBr.wDIS << std::endl
             << " ---- xsec: ";
  for (int i(0); i < aDISBr.nDISevts; ++i) {
    LOG(debug) << aDISBr.DISxsec[i] << " ";
  }
  LOG(debug) << " ---- vertex: ";
  for (int i(0); i < aDISBr.nDISevts; ++i) {
    LOG(debug) << "(" << aDISBr.DISvx[i] << "," << aDISBr.DISvy[i] << ","
               << aDISBr.DISvz[i] << "," << aDISBr.DISvt[i] << ") ";
  }
}

void MuDISProcessor::ProcessMuons() {
  LOG(info) << " * Start of event loop" << std::endl;
  fGeoProcessor.ResetDiagnostics();

  if (static_cast<Long64_t>(fstartEvt) >= ftree->GetEntries()) {
    LOG(error) << " ** Trying to start from event " << fstartEvt
               << " which is greater than the tree entries: "
               << ftree->GetEntries() << ". Doing nothing...";
    return;
  }

  const Long64_t nEntries =
      fnEvts >= 0 ? std::min(static_cast<Long64_t>(fstartEvt + fnEvts),
                             ftree->GetEntries())
                  : ftree->GetEntries();
  LOG(info) << " - Processing event " << fstartEvt << " to event "
            << nEntries - 1 << std::endl;

  unsigned nplus = 0;
  unsigned nminus = 0;
  unsigned skipMu_pmin = 0;
  unsigned skipMu_acc = 0;
  unsigned skipEvt = 0;
  Long64_t nSelected = 0;  // muon tracks selected over all events
  double wplus = 0.;
  double wminus = 0.;
  double skipMu_pminW = 0.;
  double skipMu_accW = 0.;
  double skipMu_pathW = 0.;

  struct PathTotals {
    Long64_t muons = 0;
    double weight = 0.;
    double length = 0.;
    double weightedLength = 0.;
    void Add(double w, double l) {
      ++muons;
      weight += w;
      length += l;
      weightedLength += w * l;
    }
  };
  PathTotals pathTotals;
  std::array<PathTotals, nMats> pathTotalsByMat = {};

  for (Long64_t iEvent = static_cast<Long64_t>(fstartEvt); iEvent < nEntries;
       ++iEvent) {
    LOG(debug) << " --- Processing event " << iEvent << std::endl;
    if (iEvent % 100 == 0)
      LOG(info) << " --- Processing event " << iEvent << std::endl;
    if (!finEv.PrepareEntry(ftree, iEvent) || ftree->GetEntry(iEvent) <= 0) {
      LOG(error) << " --- Error reading tree entry: " << iEvent;
      skipEvt++;
      continue;
    }

    if (finEv.MCTrack == nullptr) {
      skipEvt++;
      continue;
    }

    const auto muons = SelectMuons();
    if (muons.empty()) {
      LOG(debug) << iEvent << " skipped: no muon track selected";
      skipEvt++;
      continue;
    }
    const unsigned nTr = (*finEv.MCTrack).size();
    nSelected += muons.size();

    for (const Int_t muIdx : muons) {
      ShipMCTrack& track = (*finEv.MCTrack)[static_cast<unsigned>(muIdx)];
      int pid = track.GetPdgCode();
      double muW = track.GetWeight();

      double mup = track.GetP();

      if (mup < fMinPythiaP) {
        LOG(debug) << iEvent << " track " << muIdx << " skipped: muon momentum "
                   << mup << " below min value for Pythia:" << fMinPythiaP;
        skipMu_pmin++;
        skipMu_pminW += muW;
        continue;
      }

      std::string targetType;
      if (pid == -13) {
        nplus++;
        wplus += muW;
        targetType = "gamma/mu+";
      } else if (pid == 13) {
        nminus++;
        wminus += muW;
        targetType = "gamma/mu-";
      } else {
        LOG(warning) << iEvent << " skipped: "
                     << " nTracks= " << nTr
                     << " -- 1st track pid not a muon: " << pid << std::endl;
        skipEvt++;
        continue;
      }

      initEvent();
      foutEv.source.file = ftree->GetTreeNumber();
      foutEv.source.entry = iEvent - ftree->GetChainOffset();
      foutEv.source.trackID = muIdx;
      if (finEv.HasHeader()) {
        foutEv.source.runID = finEv.header->GetRunID();
        foutEv.source.eventID = finEv.header->GetEventID();
      }
      foutEv.source.potRunID = finEv.muBackRunID;
      foutEv.source.potEventID = finEv.muBackEventID;
      fillMCTracks(muIdx);
      fillUBTHits(muIdx);
      fillSBTHits(muIdx);
      fillSSTHits(muIdx);
      fillTDHits(muIdx);

      // Count muons which have no hit in UBT, SBT, SST or TD, muon just
      // flying out of vessel acceptance never bouncing back... For those, very
      // numerous in the cudaMu files, skip to optimise processing.
      //@FIXME AM to do: a study of whether the events created in the last
      // lambda of MS could still contribute or would hit UBT...
      if (foutEv.ubtPt.size() == 0 && foutEv.sbtPt.size() == 0 &&
          foutEv.sstPt.size() == 0 && foutEv.tdPt.size() == 0) {
        LOG(debug) << " Counting muon with no hit " << iEvent << " track "
                   << muIdx << " UBT Hits: " << foutEv.ubtPt.size()
                   << ", SBT Hits: " << foutEv.sbtPt.size()
                   << ", SST Hits: " << foutEv.sstPt.size()
                   << ", TD Hits: " << foutEv.tdPt.size() << std::endl;
        skipMu_acc++;
        skipMu_accW += muW;
        // counting, but want to still fill DIS in MS (and UBT detector)...
        // continue;
      }

      LOG(debug) << " -- size of hits collections: " << std::endl
                 << " ---- mcTracks: " << foutEv.mcTrks.size() << std::endl
                 << " ---- UBT Hits: " << foutEv.ubtPt.size() << std::endl
                 << " ---- SBT Hits: " << foutEv.sbtPt.size() << std::endl
                 << " ---- SST Hits: " << foutEv.sstPt.size() << std::endl;

      // retrieve a map of material label, with same density, and lengths, and
      // [zin,zout] ranges
      if (!fGeoProcessor.initialise(foutEv)) {
        skipEvt++;
        skipMu_pathW += muW;
        continue;
      }
      std::map<std::string, MuonPath>& lPathMap = fGeoProcessor.FillMuonPath();

      if (lPathMap.size() == 0) {
        LOG(error) << " -- No elements in path... Not doing anything...";
        skipEvt++;
        skipMu_pathW += muW;
        continue;
      }

      // Persist the intervals used for DIS vertex sampling, including the MS
      // restriction. Keep REST separately, but exclude it from the total.
      for (unsigned i = 0; i < nMats; ++i) {
        const auto path = lPathMap.find(MatTypeStr[i].Data());
        if (path == lPathMap.end() || path->second.GetNSlices() < 1) continue;
        // Crossed but not generated (including REST) is distinct from
        // unvisited.
        foutEv.br[i].nDISevtsGenerated = 0;
        foutEv.pathLengthByMat[i] =
            path->second.GetLength() - DISMinLength(path->first, path->second);
        if (i != REST) foutEv.pathLength += foutEv.pathLengthByMat[i];
        if (foutEv.pathLengthByMat[i] > 0.)
          pathTotalsByMat[i].Add(muW, foutEv.pathLengthByMat[i]);
      }

      // loop over the map, and do nDIS event in each element, with weight
      // length*density. That way, do only once the calculation of the path,
      // and plenty of DIS in each material. fill a branch with weight = path
      // length*density.
      // Discarding REST: many muons go through CONCRETE,no need to record DIS
      // there....
      for (unsigned i(0); i < nMats - 1; ++i) {
        if (lPathMap.find(MatTypeStr[i].Data()) != lPathMap.end())
          generateDISevents(targetType, muW, MatTypeStr[i].Data(),
                            lPathMap.find(MatTypeStr[i].Data())->second,
                            foutEv.br[i]);
      }

      fouttree->Fill();
      pathTotals.Add(muW, foutEv.pathLength);
    }  // loop on selected muons
  }  // loop on events

  LOG(info) << "Selected " << nSelected << " muon tracks.";
  LOG(info) << "Found " << nplus << " mu+ and " << nminus << " mu-."
            << std::endl
            << "Skipped: " << skipEvt << " events or muons and " << skipMu_pmin
            << " muons with too low p" << std::endl
            << "Counted: " << skipMu_acc
            << " muons with no recorded hits in UBT,SBT,SST,TD.";
  LOG(info) << "Weighted counts (sum of muon fW): " << wplus << " mu+ and "
            << wminus << " mu- (after momentum cut)." << std::endl
            << "Skipped (sum of muon fW): " << skipMu_pminW
            << " with too low p, " << skipMu_pathW
            << " muons with invalid or empty paths." << std::endl
            << "Counted (sum of muon fW): " << skipMu_accW
            << " muons with no recorded hits in UBT,SBT,SST,TD.";
  fGeoProcessor.PrintDiagnostics();
  // Print additive quantities so jobs can be combined before taking means.
  LOG(info) << std::setprecision(17)
            << "Muon path totals (cm, excluding REST): output muons = "
            << pathTotals.muons << ", sum(fW) = " << pathTotals.weight
            << ", sum(L) = " << pathTotals.length
            << ", sum(fW*L) = " << pathTotals.weightedLength;
  for (unsigned i = 0; i < nMats; ++i) {
    const auto& totals = pathTotalsByMat[i];
    LOG(info) << std::setprecision(17) << "Muon path totals " << MatTypeStr[i]
              << " (cm): crossing muons = " << totals.muons
              << ", sum(fW) = " << totals.weight
              << ", sum(L) = " << totals.length
              << ", sum(fW*L) = " << totals.weightedLength;
  }
}
