# SPDX-License-Identifier: LGPL-3.0-or-later
# SPDX-FileCopyrightText: Copyright CERN for the benefit of the SHiP Collaboration

"""Helpers for locating particles of interest in the MC truth record.

Shared by the analysis macros so the conventions live in a single place rather
than being rediscovered (and hardcoded) at every call site.
"""

# Process name FairShip gives to tracks put on the stack by the generator, as
# opposed to those created by Geant during transport.
PRIMARY_PROCESS = "Primary particle emission"

# The Pythia generators put the signal's decay vertex in the decay volume, tens
# of metres from where the signal was produced, while the members of its
# production chain (beam nucleon, meson, earlier copies) start within
# centimetres of each other. A daughter that starts at least this far from its
# mother is therefore a decay product of the signal.
MIN_DECAY_LENGTH = 100.0  # cm


def _distance(a, b):
    """Distance in cm between the start points of two tracks."""
    return (
        (a.GetStartX() - b.GetStartX()) ** 2
        + (a.GetStartY() - b.GetStartY()) ** 2
        + (a.GetStartZ() - b.GetStartZ()) ** 2
    ) ** 0.5


def find_signal_track(mc_tracks, pdg=None):
    """Return the index of the signal particle in ``mc_tracks``, or ``None``.

    The signal (HNL, dark photon, dark scalar, ...) does not sit at a fixed
    position: the generators store a variable amount of the production chain
    ahead of it, so it can be track 0, 1 or 2 depending on the configuration.
    Its PDG code is not a reliable handle either, since external-input
    generators use placeholders. Hence this lookup.

    Parameters
    ----------
    mc_tracks : sequence
        The ``MCTrack`` branch. Indexing and ``len()`` are used rather than
        ``At()``/``GetEntriesFast()`` so that both ``std::vector<ShipMCTrack>``
        and ``TClonesArray`` work.
    pdg : int, optional
        The signal PDG code, when the caller knows it. Otherwise the signal is
        inferred from the shape of the generator record, as described below.
        Pass ``pdg`` where it is available. When several tracks match, as the
        copies of a dark photon in QCD production do, the copy that decays is
        returned.

    Notes
    -----
    A signal event is generated as a single production chain -- optionally a
    grandmother and a mother, then the signal -- followed by the signal's decay
    products, which can decay further (quarks, hadrons). So among the tracks
    the generator put on the stack there is exactly one root, each member of
    the production chain has the next one as its only daughter, and the signal
    is the first track whose daughters are its decay products: more than one
    daughter, or a single daughter that has none of its own.

    A single stored daughter that has daughters of its own (an electron and its
    radiation copy, a tau and its decay products) looks like the next member of
    the production chain. It is told apart by where it starts: the decay
    products start at the signal's decay vertex, at least ``MIN_DECAY_LENGTH``
    from where the signal started. Generators that store the signal at its
    decay vertex (``EvtCalcGenerator``) give no such gap; for them this case
    returns the daughter, but they store no decay chain either.

    Requiring a single root is what keeps this honest on background samples,
    where the generator stack is a branching cascade with several roots: those
    give ``None`` rather than an arbitrary resonance decay.
    """
    if pdg is not None:
        # Each stored copy is the mother of the next one: skip the copies that
        # are the mother of another match.
        matches = [i for i in range(len(mc_tracks)) if abs(mc_tracks[i].GetPdgCode()) == abs(pdg)]
        mothers_of_matches = {mc_tracks[i].GetMotherId() for i in matches}
        return next((i for i in matches if i not in mothers_of_matches), None)

    n_tracks = len(mc_tracks)
    stack = {i for i in range(n_tracks) if mc_tracks[i].GetProcName() == PRIMARY_PROCESS}
    mothers = {i: mc_tracks[i].GetMotherId() for i in stack}

    roots = [i for i in stack if mothers[i] not in stack]
    if len(roots) != 1:
        return None

    # Walk down the production chain from the root to the signal.
    signal = roots[0]
    while True:
        daughters = [i for i in stack if mothers[i] == signal]
        if not daughters:
            return None
        if len(daughters) > 1 or not any(mothers[i] == daughters[0] for i in stack):
            return signal
        # A single daughter with daughters of its own: the next member of the
        # production chain, or a decay product of the signal that decays or
        # radiates itself. Only the latter starts far from its mother.
        if _distance(mc_tracks[daughters[0]], mc_tracks[signal]) >= MIN_DECAY_LENGTH:
            return signal
        signal = daughters[0]


def descends_from(mc_tracks, index, ancestor):
    """Return whether the chain of mothers of track ``index`` leads to ``ancestor``.

    Any track counts, Geant tracks included. Indices outside ``mc_tracks``
    (such as the -1 of an unmatched reconstructed track) give ``False``.
    """
    mother = mc_tracks[index].GetMotherId() if 0 <= index < len(mc_tracks) else -1
    while 0 <= mother < len(mc_tracks):
        if mother == ancestor:
            return True
        mother = mc_tracks[mother].GetMotherId()
    return False


def is_signal_product(mc_tracks, index, signal_id):
    """Return whether track ``index`` is a decay product of the signal.

    A decay product is a track the generator put on the stack whose chain of
    mothers leads to ``signal_id``. That includes the hadrons of a hadronic
    decay, which are granddaughters or deeper because the generator also
    stores the quarks and resonances in between.

    Tracks made by Geant are not decay products, even when they descend from
    one: delta rays and bremsstrahlung photons, and the products of particles
    that Geant decays. The dark photon and HNL configurations leave K0S, Lambda
    and charged pions and kaons undecayed in Pythia, so the pions of a K0S or
    Lambda from the signal decay are Geant tracks and do not count; neither
    does the muon of a pion that decays in flight. They do not come from the
    signal's decay vertex. (``ShipAna.py`` matches a reconstructed candidate
    with ``descends_from`` instead, since a reconstructed track can be matched
    to such a Geant track.)
    """
    if mc_tracks[index].GetProcName() != PRIMARY_PROCESS:
        return False
    return descends_from(mc_tracks, index, signal_id)


def signal_weight(mc_tracks, pdg=None, default=1.0):
    """Return the event weight carried by the signal track.

    Every generator stores the per-event weight on the signal, so this is the
    robust way to read it. Falls back to ``default`` when no signal is found.
    """
    signal_id = find_signal_track(mc_tracks, pdg)
    if signal_id is None:
        return default
    weight = mc_tracks[signal_id].GetWeight()
    return weight if weight > 0.0 else default
