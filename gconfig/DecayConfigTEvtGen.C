// SPDX-License-Identifier: LGPL-3.0-or-later
// SPDX-FileCopyrightText: Copyright CERN for the benefit of the SHiP
// Collaboration

void DecayConfig() {
  // EvtGen decays J/psi and Upsilon(1S), Pythia8 the other particles the
  // transport hands over. See TEvtGenDecayer::InstallExternalDecayer.
  TEvtGenDecayer::InstallExternalDecayer(true);
}
