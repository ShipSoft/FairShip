// SPDX-License-Identifier: LGPL-3.0-or-later
// SPDX-FileCopyrightText: Copyright CERN for the benefit of the SHiP Collaboration

// $Id: muonShieldBackgroundLinkDef.h,v 1  Thomas Ruf 13/6/2917 $

#ifdef __CINT__

#pragma link off all globals;
#pragma link off all classes;
#pragma link off all functions;

#pragma link C++ class  exitHadronAbsorber-;
#pragma link C++ class  pyFairModule-;
#pragma link C++ class  ShipRunConfiguration-;
#pragma link C++ class  SHiP::Detector<MuonShieldScoringPoint>-;
#pragma link C++ class  MuonShieldScoringPlane-;
#pragma link C++ class  MuonShieldScoringPoint+;
#pragma link C++ class  std::vector<MuonShieldScoringPoint>+;
#endif
