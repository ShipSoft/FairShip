// SPDX-License-Identifier: LGPL-3.0-or-later
// SPDX-FileCopyrightText: Copyright CERN for the benefit of the SHiP
// Collaboration

void DecayConfig() {
  // Pythia8 decays every particle the transport hands over, for runs whose
  // generator sets up EvtGen itself (FixedTargetGenerator). See
  // TEvtGenDecayer::InstallExternalDecayer.
  TEvtGenDecayer::InstallExternalDecayer(false);
}
