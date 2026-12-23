# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a
Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to
Calendar Versioning (year.month), with the possibility of patch releases
(year.month.patch).

Until April 2024 (inclusive) no changelog was kept. We might try to reconstruct
it in future.

## Unreleased


### Added

* `run_simScript.py --NewMuDIS` stores the Pythia6 cross section of each interaction in `muDIS_xsec` (mb per nucleon) instead of the -1 placeholder, along with the target nucleon (`muDIS_target`), `muDIS_wDIS` and an event weight `muDIS_weight` = `wDIS` × σ × N_A × 10⁻²⁷ cm²/mb: the muon weight times the interaction probability over the sampled path, divided by the number of interactions generated. The cross section is Pythia6's running estimate (`PARI(1)`) and has not been validated; `newMuonDIS/README.md` gives the definition and its approximations.
* The muon DIS chain in `newMuonDIS/` records where every interaction comes from. `prepareEvents.py` stores for each muon its input file (`muon_srcFile`, an index into the `FileSummary` key `inputFiles`), the entry of its event in that file's `cbmsim` tree, its track and the `RunID` and `EventID` of the event's `MCEventHeader` (`muon_srcEntry`, `muon_srcTrackID`, `muon_srcRunID`, `muon_srcEventID`), and for each interaction its index among that muon's interactions in that material (`mudis_DISgenIndex_<VOL>`), which `filterEvents.py` keeps. `run_simScript.py --NewMuDIS` writes them to each event as `muDIS_src*` and `muDIS_genIndex`. Both scripts write a `FileSummary` with the summaries of their inputs, the seed actually used (also when it came from the time), the entry range and their options; `MuDISFilter::GetPythiaDecaySeed` gives the Pythia8 decay seed. Files written before can still be filtered and replayed, with these values set to -1. `prepareEvents.py` reads the files of an input directory in sorted order.
* `prepareEvents.py` stores the converged Pythia6 cross section of each muon, material and target nucleon (`muon_xsecByTarget_<VOL>`, with the accepted and tried events behind it in `muon_xsecAccepted_<VOL>` and `muon_xsecTried_<VOL>`), and `run_simScript.py --NewMuDIS` uses it for `muDIS_xsec` and `muDIS_weight`. The running estimate of each interaction, used before, is kept as `muDIS_xsecEvent`; for single interactions it differed from the converged value by more than a factor of 50 in tests. Files without the new branches fall back to the running estimate with a warning.
* `run_simScript.py --MuonBack` writes the input event of every output event: the file index in the input chain, the entry in that file, and the `RunID` and `EventID` of its `MCEventHeader` (`muBack_srcFile`, `muBack_srcEntry`, `muBack_srcRunID`, `muBack_srcEventID`; `MuonBackGenerator::RegisterOutputBranches`). When the input comes from a minimum-bias or `--G4only` run of `run_fixedTarget.py`, which simulate one proton per event, this identifies the proton on target behind each muon, which the replay used to lose: the output `MCEventHeader` numbers the replayed events. `prepareEvents.py` carries these identities on as `muon_potRunID` and `muon_potEventID`, and `run_simScript.py --NewMuDIS` as `muDIS_potRunID` and `muDIS_potEventID`. `pythia8-Geant4` ntuple inputs have no event header and give -1.
* `prepareEvents.py` accepts muon background replays (`run_simScript.py --MuonBack` output), where `MCTrack[0]` is not the muon and an event can hold several muons. `--muon-selection` (`MuDISProcessor::SetMuonSelection`) chooses the tracks: `first` (`MCTrack[0]`, the particle gun), `hits` (every muon with a UBT, SBT, SST or TD point), `all`, or `auto`, the default, which takes `first` when `MCTrack[0]` is a muon and `hits` otherwise, so particle-gun input gives the same output as before. Every selected muon is one output entry; the muons of one event share their source and proton-on-target IDs and differ in `muon_srcTrackID`.

### Changed

* The `run_simScript.py` `FileSummary` also keeps the summary of each input file (`inputFileSummaries`, in the order of `inputFiles`), so the stages behind a file can be traced from the file alone, and records the run's `seed`, `firstEvent` and `nEvents`. Reading, merging and writing summaries moved to `python/file_summary.py`.

### Fixed

* `run_simScript.py` no longer fails at the very end of a run whose input has a `FileSummary` without `PoT`, `EnergyCut` or `prodSite`, or with `EnergyCut` or `prodSite` stored as lists, as `run_simScript.py` itself writes them. Merging such a summary raised `KeyError` or `TypeError` after the simulation had finished. Missing keys are now skipped and lists are merged.

## 26.12 - 2026-12-23

This release replaces the pairwise ACTS vertexing by the ACTS adaptive
multi-vertex finder, so vertices and particles can have any number of tracks.
The ACTS fit now goes through the passive material between the straws, which
brings its pulls close to 1, and `--patRec Segments` finds more tracks in busy
events and at large angles, in minutes where it took hours. The pixi
environment moves to Geant4 11.5 and EvtGen 3, the helium of the decay volume
is slightly less dense, and dark photon decays in QCD mode are placed along
the dark photon that decays, so simulation and reco output differ from those
of 26.11.

Breaking changes: `ShipParticle` (version 4), `RecoTrack` (version 2) and
`RecoVertex` (version 2) have new class versions, and
`ShipParticle::GetDaughter(i)` throws past the last daughter. The `--no-`
forms of the switches of `run_fixedTarget.py` and `makeCascade.py` that
default to off are gone, and `run_prod.py` is removed. FairShip needs a ROOT
built with C++20 or later. Developers need prek 0.6.1 or later and should run
`pixi run install-hooks` again.

### Added

* Some extra fields added to the ACTS `RecoTrack`. These are the smoothed hit positions on the track, track length and extrapolation of the track to the UBT and timing detector planes. The `RecoTrack` class version number has been incremented. (#1537)
* Add the x and y components of the impact parameter to the target: `selection_check.impact_parameter_xy` and `impact_parameter_vector` in `experimental/analysis_toolkit.py`, and the `IP0x` and `IP0y` histograms in `ShipAna.py`. They are the components of the vector from the candidate's line of flight to the target point at closest approach, so they combine with its small z component to give the impact parameter. (#527, #1491)

### Changed

* FairShip compiles with the C++ standard its ROOT was built with, unless `CMAKE_CXX_STANDARD` is set, and needs at least C++20. A C++20 ROOT, as in the CVMFS releases, gives a C++20 build. The pixi environment now uses the C++23 ROOT build, so it compiles as C++23. (#1600)
* The pixi environment uses Geant4 11.5.0 instead of 11.4.3, and EvtGen 3.1.0 instead of 2.2.3. With Geant4 11.5, geant4-vmc 6.8.0 crashes at the end of every simulation unless it is build 5 or later of the conda-forge package (conda-forge/geant4-vmc-feedstock#6), which the pixi environment uses. (#1586)
* The helium of the decay volume (`helium` in `geometry/media.geo`) has the density at 1 atm and 20 °C, 1.664e-4 g/cm3, instead of that at 1.02 bar, 1.675e-4 g/cm3. (#1577)
* The hit lists in `Tracklets` and `fitTrack2MC` now come from fitted states. They therefore leave out any surface that ACTS skipped. (#1537)
* The on/off flags of `run_fixedTarget.py` and `makeCascade.py` that default to off are now plain switches (`store_true`), so their `--no-` forms (`--no-charm`, `--no-G4only`, `--no-AddMuonShield`, ...) are gone. Leaving the flag out does the same. `--AddHadronAbsorberOnly` and `--AddMuonShieldField`, which default to on, keep `--no-AddHadronAbsorberOnly` and `--no-AddMuonShieldField` (#1280, #1490).
* With `--MuonBackFromOrigin`, `FollowAllParticles()` no longer restarts the scored tracks where they left the scoring plane: like the muons, they start again at their production vertex. Starting at the plane is what the default `--MuonBack` replay does. (#1515)
* `--patRec Segments` handles busy events and tracks far from the magnet axis. On neutrino DIS events (149 jobs of one seed of the gsimple sample, 183k reconstructible tracks) it finds 95.8 ± 0.1% of the tracks instead of 86.9 ± 0.1%, and 93.5% of the vertices instead of 80.4%, with 0.7% ghosts. In the 1.3% of events with more than 500 straw hits, where GenFit with AR finds almost nothing, it finds 89% (500-1000 hits) and 72% (more) of the tracks. A job of 2200 such events takes about 5 minutes; before, the median was 1.8 hours and some jobs ran over 8 hours. Segments are matched across the magnet with the integrals of Bx and By along the pair, because away from the axis the magnet also kicks tracks in x, and every pair that matches is a candidate for the track fit. Hits are looked up by bisection in sorted layers, the line fits solve fixed-size normal equations, repeated lines are merged and the search in the stereo views is bounded. On common-vertex muon events the efficiency rises by 0.2 to 2.4%, and on HNL decays by 0.7%. (#1525)
* The ACTS straw tracker includes the material outside the straws. When it is built, it reads the helium of the decay volume, the windows and the air in and between the stations from the TGeo geometry onto passive planes, which the track fit and the extrapolation to the vertex go through. The fit had only the straw walls and gas, about a quarter of the material, so its momentum pulls were 2.5 at 1-5 GeV/c and the HNL mass pull 1.7; both are now 1.1 (GenFit 0.9). Resolutions and efficiencies do not change. (#1525)
* The `--patRec Segments` match across the magnet adds the fit uncertainties of the two segments to its tolerances. A track at large angle can leave the straws downstream, so its downstream segment comes from one station and has a much less precise slope, and such pairs failed the match. On single muons up to 8 degrees the efficiency rises from 99.24 to 99.66%, on HNL daughters from 98.91 to 99.18%, and on neutrino DIS events from 96.2 to 97.1% (paired, +0.94 ± 0.02%), with the ghost rate going from 1.50 to 1.54%. (#1525)
* The ACTS straw tracker applies Highland's formula to the passive material of each region between two station centres as a whole, not plane by plane. The planes are thin, and on each of them the log term of the formula, negative below one radiation length, narrows the scattering, so the sum over a region came out too narrow, most of all in the decay volume, where the helium is cut into one-metre slices. Each plane's radiation length is now scaled so that the scattering of a region's planes adds up to Highland on the region's total thickness; the energy loss is unchanged. On muons the momentum pull goes from 1.16 to 1.08 ± 0.03 at 1-5 GeV/c, and on HNL decays the mass pull from 1.086 ± 0.006 to 1.029 ± 0.007, with the same resolution. (#1525)
* With `--trackFitter acts`, vertices are no longer fitted for every opposite-charge pair of good tracks. They are found among the good tracks with the ACTS adaptive multi-vertex finder (`ActsStrawTracker::FindVertices`), so an event can have any number of vertices of any number of tracks, of any charges. A track can belong to more than one vertex, with a weight in each (`RecoVertex::trackWeights()`, `RecoVertex` class version 2); `RecoVertex::doca()` is the largest DOCA between two tracks of weight 0.5 or more. As a maximum over all pairs, it grows with the number of tracks, so a fixed cut on it is tighter for vertices of more tracks; the vertex chi2 per degree of freedom (`RecoVertex::chi2()`, `nDoF()`) does not depend on the number of tracks. The finder takes the tracks as straight lines in the decay volume: they are extrapolated through the field and the passive material to a plane upstream of the spectrometer field, and once the vertices are found, through the material of the decay volume to the plane of their vertex for a second search. As the beam is along x in the frame of the ACTS reconstruction, the vertices are seeded from the pair of tracks passing closest to each other instead of with the ACTS seed finders, which assume the beam along z. Each vertex with at least two tracks of weight 0.5 or more gives a `ShipParticle` with those tracks as daughters. Without particle identification, every daughter is taken to be a muon and every particle has the PDG code 9900015 (HNL), whatever its daughters and their net charge, so the mass is that of a decay to muons only; the daughters' charges are on their tracks. The annealed vertex fit gives a track half weight at a chi2 of 25 against the vertex, instead of 9, the ACTS default, with the compatibility cut raised to 40 to match: on HNL decays 0.8 ± 0.3% are lost against pair vertexing instead of 1.4 ± 0.4%, 92 ± 1% of the vertices of 8 muons from a common point are complete instead of 70 ± 2%, and on neutrino DIS the vertex efficiency is 0.948 ± 0.006 instead of 0.938 ± 0.006, at a daughter purity of 0.936 instead of 0.944. If the second search finds no vertices, those of the first are kept. The plane upstream of the field is found by sampling the field off the beam axis as well as on it, and a failed search or tracks that cannot be brought to the plane give a warning. `ShipAna` takes the daughter momenta from the vertex the particle was made of (`shipTrackAccess.vertex_daughter_momenta`), not from the first vertex that lists all its daughters, as a vertex also lists its tracks of low weight. (#1540)
* `ShipParticle` (class version 4) can have any number of daughters, for vertices of more than two tracks: `GetNDaughters()` and `GetDaughters()` are new, and a constructor takes the daughters as a vector. The two-daughter constructors stay. `GetDaughter(i)` past the last daughter now throws `std::out_of_range`. Particles in files written before read back with their two daughters. `ShipAna`, `analysis_toolkit`, `tracking_benchmark`, the analysis example and the event display handle any number of daughters. (#1540)
* The tracking benchmark also reports the purity of the daughters of a candidate and the fraction of the tracks of a vertex that are its daughters. A candidate is matched to the truth vertex from which at least two of its daughters come, and a second candidate of the same vertex counts as fake. (#1540)
* pyrefly replaces mypy as the type checker. It runs as a prek hook on the staged Python and `.pyi` files at commit time, and on all of them in the Lint workflow. pyrefly has moved from the default pixi environment to the `lint` one, and the `ci-pyrefly` task and the pyrefly steps of the static-analysis jobs have been removed. (#1578)
* `pixi run install-hooks` works with prek 0.6, which registers hooks in the git config instead of writing hook files, and the `lint` environment needs prek 0.6.1 or later. If you installed the hooks with the old task, run `pixi run install-hooks` again. (#1603)

### Removed

* `run_prod.py`, which is no longer used. (#1593)
* The unused copy of `makeProd` in `muonShieldOptimization/ana_ShipMuon.py`; `run_prod.makeProd` is the maintained one. (#1461)
* The obsolete muon shield study scripts `muonShieldOptimization/study_GammaConv.py`, `study_muMSC.py` and `study_thinTarget.py`. (#1571)

### Fixed

* Use only one file with `UseExternalFile` in `run_simScript`. (#1588)
* FairShip builds against EvtGen 3 again. Pythia 8.318's `Pythia8Plugins/EvtGen.h`, used by `FixedTargetGenerator`, only builds against EvtGen 2; conda-forge's pythia8 8.318 has the fix from build 2 on. (#1581, #1584)
* The EventCalc, HNL and dark-photon generators now always store their LLP and its decay products in `MCTrack`. Before, the stack treated decay products like secondaries, and the default 100 MeV kinetic-energy cut dropped the soft ones, so about 1% of EventCalc mupi events (HNL, m = 1 GeV) had no muon or no pion. New `ShipStack::KeepTrack()` marks a track to be stored whatever the cuts. (#797, #1568)
* `hnl.py`, `rpvsusy.py` and `darkphoton.py` take the reduced Planck constant, the speed of light and the fine-structure constant from `scipy.constants` instead of writing them out. `darkphoton.py` used alpha = 1/137, so the dark-photon widths and the proton bremsstrahlung rate change by 2.6e-4; the HNL and RPV lifetimes change by 4e-8 (from the CODATA 2010 value of hbar). (#1498)
* `pythia8darkphoton_conf.py` compares the dark-photon mass with the meson masses of Pythia8, which decays the mesons, instead of masses written into the file. `proton_bremsstrahlung.py` and `runPythia8.py` take the proton mass from `TDatabasePDG`, and `proton_bremsstrahlung.py` treats 400 GeV as the beam momentum, as the generators do, instead of the beam energy. (#1498)
* `eventDisplay.py` extends MC tracks without a decay vertex along their own direction. The step to the end point 10 m away was computed from the absolute z of the end point, so x and y of the end point were wrong for tracks not starting at z = 0. (#1461)
* `shipStrawTracking.py` skips points a fitted track cannot be extrapolated to. It replaced a failed Runge-Kutta extrapolation by a straight line, and these points entered the hit residuals and the `rmse_x`/`rmse_y` histograms. (#1461)
* `makeCascade.py` seeds the random draws of the cascade (target nucleon, signal probability) with `--seed`, which only seeded Pythia6, so runs could not be reproduced. (#1461)
* `extractNeutrinosAndUpdateWeight.py` writes the beauty neutrino histograms in `run4beauty`, which was copied from the muon script and did nothing. (#1461)
* `field/convertNoisyMap.py` works with pandas 3, which removed the `delim_whitespace` argument. (#1461)
* `analysis_toolkit.dist_to_innerwall` returns 0 for vertices outside the decay volume, as documented. The preselection was not affected. (#1461)
* `DPPythia8Generator` in QCD mode (`-A qcd`) places the decay vertex along the dark photon copy that decays. Pythia's record holds the dark photon two or more times there, and one of the copies was picked at random (#1153), so in about 70 % of the events the vertex was on the beam axis and the decay products did not point back to it. The vessel acceptance now rejects about 50 % (2 GeV) and 37 % (4 GeV) of the Pythia events in QCD mode, where it rejected none. For anyone normalising QCD samples: `nrOfGeoRejections()` is no longer 0, and `nrOfDP()` now counts dark photons rather than copies. The stored mother of the dark photon in QCD mode is now the incoming parton, so each event holds one dark photon track. (#1554)
* The ACTS track finding kept the first-pass fits of all candidates in memory until the ambiguity resolution. A neutrino DIS event with thousands of candidates took 8 GB, and 14 GB with the passive material. The fits are now dropped as they are made, and the same event needs 1.6 GB, with the same tracks. (#1525)
* `ShipMCTrack::GetMass` and `GetEnergy` gave spacelike particles such as virtual photons their PDG mass and an energy equal to the momentum. They read every negative stored mass as "mass not stored", the marker for old files, although a negative mass also marks a spacelike particle. Only the default value, -1, now means "not stored"; other negative masses are returned as stored and the energy uses the negative m^2. For a spacelike track with E = 0, where m^2 and p^2 cancel, `GetEnergy` returns 0 instead of NaN when rounding leaves their sum just below zero. (#1462)
* `ShipParticle::GetMass` returns -sqrt(p^2 - E^2), as `TLorentzVector::M()` and `ShipMCTrack` do, when rounding makes E^2 - p^2 slightly negative, for example for a massless particle, instead of NaN. (#1462)
* The veto rib IDs take the azimuth from `atan2` instead of `acos(x / r)`, which gave NaN when rounding put |x| / r above 1 or when r = 0; casting NaN to an integer is undefined. The IDs of the ribs in the CI geometry are unchanged. (#1462)

## 26.11 - 2026-11-26

This release makes ACTS the default for pattern recognition, track fitting and
vertexing in `ShipReco.py`, and moves the pixi environment to Pythia 8.318, so
generator output and reco files differ from those of 26.10. Reco files made
with the default options contain `RecoTracks` and `RecoVertices` instead of
`FitTracks`. The ACTS fit takes the straw material from the geometry and
smooths with the modified Bryson-Frazier smoother, and muon DIS generation no
longer stops or hangs when Pythia 6 has nothing to generate for a muon.

Breaking changes: scripts that read `FitTracks` from reco files made with the
default options have to read the ACTS branches or run `ShipReco.py` with
`--trackFitter genfit`. GenFit and the `FH`, `AR` and `TemplateMatching`
pattern recognition are deprecated. Environments built outside pixi need a
ROOT built against the Pythia 8 version they use.

### Added

* GENIE (pythia8 build) is now a pixi dependency, so `macro/makeGenieEvents.py` can run `gmkspl`, `gevgen` and `gntpc` in the pixi environment without a separate GENIE installation.

### Changed

* The pixi environment uses Pythia 8.318 instead of 8.312, with ROOT, EvtGen, GENIE and the other packages that link Pythia 8 rebuilt against it. Generator output changes accordingly; SHiP productions see differences from 8.316 on. ROOT has to match: its EGPythia8 C++ module carries the Pythia 8 headers it was built with, and PyROOT reads Pythia 8 objects through them.
* `ShipReco.py` uses ACTS for track fitting and vertexing (`--trackFitter acts`) and `--patRec Segments` for pattern recognition by default. Reco files therefore contain `RecoTracks` and `RecoVertices` instead of `FitTracks`. `--trackFitter genfit` gives the GenFit chain back, with `AR` pattern recognition unless `--patRec` says otherwise. `run_tracking_benchmark.py` has the same defaults.
* The pixi environment uses pythia6 v6.4.28-ship2 (ShipSoft/pythia6#3). At initialisation, Pythia 6 evaluated DIS with kinematics left over from the other photon classes and could switch it off without a message; it now uses the same dummy kinematics as during generation. When no photon class has a positive cross section, it reports this through `MSTI(53)` (with `MSTP(127)=1`) instead of looping forever when generating events. Output is otherwise unchanged.
* The pixi environment uses acts-core 48.5.0 instead of 48.2.0.

### Deprecated

* GenFit tracking and vertexing (`--trackFitter genfit`) and the `FH`, `AR` and `TemplateMatching` pattern recognition will be removed in a later release. `ShipReco.py` prints a warning when one of them is used.

### Fixed

* Muon DIS generation (`newMuonDIS`) skips a muon when Pythia 6 reports at initialisation that it has nothing to generate (`MSTI(53)`), instead of stopping the job or looping forever in `GenerateEvent`. If only the neutron initialisation fails, the proton events for that muon are kept. Catching an empty photon mixture needs pythia6 v6.4.28-ship2 (ShipSoft/pythia6#3), which the pixi environment now uses; with older pythia6 versions the job still hangs in that case.
* The ACTS straw material now comes from the straw wall, gas and wire volumes of the geometry instead of fixed values. Each part counts with its mean path through the straw. A straw is now 5.3e-4 X0, where it was 5.7e-4: the walls were too thin (tracks taken through the straw centre) and the gas X0 was 30 m instead of 128 m (Ar/CO2 80/20).
* The ACTS track fit smooths with the modified Bryson-Frazier smoother instead of the gain-matrix smoother. The gain-matrix smoother inverts the predicted covariance, which is nearly singular in the magnet, and below about 10 GeV/c the smoothed covariance could stop being positive definite, with a negative pz variance in places. In a test with tracks of 3-10 GeV/c through a 1 T magnet without material, this happened to 176 of 1000 tracks; now to none. In the full simulation, no fitted covariance had a negative variance before, and the track momenta and their uncertainties are unchanged (relative differences below 1e-9).
* `run_tracking_benchmark.py` accepts only the `--patRec` values that `ShipReco.py` knows, so a typo fails before the simulation step instead of after it.

## 26.10 - 2026-10-28

This release changes the geometry and the default field maps, and fixes bugs
that change simulation output, so samples produced with 26.09 or earlier are
not directly comparable. Positions along the beam follow integration layout
2026-0.1, the muon shield magnets are solid iron boxes with a regenerated
TRY_2026 field map, the UBT is a scintillator plane, and the default
spectrometer map is V21_2455, whose polarity is opposite to the MgB2 map.
`--MuonBack` now continues muons from the scoring plane, charm and beauty event
weights were twice too large, kaon/pion splitting lost or double counted
weight in several ways, and EventCalc vertices were 58 m upstream.

Breaking changes: the TRY_2025 muon shield is removed, so its samples can no
longer be reconstructed; SplitCal is replaced by a scoring plane; `-g` of
`run_simScript.py` now names a geometry file; the muon shield takes four
parameters per magnet; and `ShipUnit.h` uses GeV instead of MeV as its energy
unit.

### Added

* Add `-g/--geofile` to `run_simScript.py` to transport particles through the geometry stored in a geometry file from an earlier run, e.g. to simulate every sample of a production on one standard geometry. The geometry configuration (`ShipGeo`) is read from the file, so the geometry options (`-Y`, `--strawDesign`, `--shieldName`, `--helium`/`--vacuums`, `--SND`/`--noSND`, `--SND_design`, `--target-yaml`) are rejected with it. The modules still build their geometry from that configuration, as building is also how detectors register their sensitive volumes and magnets attach their fields, neither of which a geometry file keeps; a last module (`geometry_from_file.py`, on `pyFairModule`) then replaces the built geometry by the stored one before Geant4 converts it, copying the fields attached to volumes. The stored geometry may differ from the one the current code builds, for example a geometry written with an SBT of another design (#1513): the run stops if it lacks a volume to which the current code attaches a magnetic field, and prints the other differences as a warning: missing sensitive volumes, which record no hits (sensitive volumes are found by name; `pyFairModule::SensitiveVolumeNames()` gives their names), missing passive volumes, missing and added placements, the volumes of the stored geometry that the current code does not build, which are passive, naming among them those made of the medium of a sensitive volume that the stored geometry lacks, which may be that volume renamed or reshaped, and SBT cells that `vetoHit::GetNode` would not find at its fixed path `cave/DecayVolume_1/T2_1/VetoLiSc_0/<cell>`, whose hit positions would then be wrong. Detector IDs come from the node names and copy numbers of the stored geometry, which the run writes; SBT hit positions are right only for SBT designs that keep that hierarchy and the cell names. The run also stops if the strawtube, MTC or silicon target YAML no longer gives the configuration stored with the geometry (the veto and emulsion target YAML are not stored and so cannot be checked), or if the swap did not happen. Any geometry file written by `run_simScript.py` can be used. A geometry file written by such a run keeps the FairShip version that built the geometry as `geometryBuiltWithFairShip` in `ShipGeo`. A new CI job (`pixi run ci-geofile-loading`, `.github/scripts/test_geofile_loading.py`) builds two different geometries, simulates again on each with `-g` and checks that every hit and the written geometry are the same, that the field of the MTC iron is copied, that particles go through the stored geometry (a station moved in the file changes the hits), that a geometry without the corner ribs of the SBT support is used with a warning, and that a geometry without the LiScX cells of the SBT is used with a warning and records SBT points only in the other cells, that SBT cells moved one level down inside `VetoLiSc` are reported, as `vetoHit::GetNode`, which the check calls itself, does not find them, that renamed LiScX cells are named as made of the medium of a missing sensitive volume, and that invalid uses of `-g` are refused, among them geometries without the MTC iron and a configuration with SND design 1 but no UBT.
* `--notSaveGeoFile` and `--notSaveParFile` in `run_simScript.py` skip writing the geometry file and the parameter file at the end of the run. With `--notSaveGeoFile`, `-g` may name the file that the run would otherwise have written.
* `--targetOffset` in `run_simScript.py` shifts the target along z, in metres, for `--ttree` input.
* UBT digitization: each `UpstreamTaggerHit` is placed at the center of the fired 20 x 20 or 40 x 40 mm2 tile and carries a tile ID, ADC counts from position-dependent response maps (TH2D `adc_per_mev_{20,40}mm` in `geometry/UpstreamTagger_adc_response.root`) and a trigger flag (`ADCTriggerThreshold`). There is one hit per fired tile: the ADC signals of all MC points in a tile (e.g. a muon and a delta ray) are summed before the trigger threshold is applied, the hit time is that of the first point, and the new `digiUBT2MC` branch lists the MC points of each hit, with their unrounded ADC signals in `digiUBT2MCADC`
* `UpstreamTaggerScoringPlane`: two 1 mm thick vacuum scoring planes. Plane 1 (4.4 x 6.728 m2, centred on the beam axis, y in [-3.364, 3.364] m, from the ECN3 floor) sits on the decay vessel entrance and stores every track entering it. Plane 2 (9.132 x 8.564 m2, x in [-4.566, 4.566] m, from the ECN3 side wall to its mirror image, and y in [-3.364, 5.2] m, from the ECN3 floor) sits 10 cm downstream of the muon shield and stores only muons. Each entering track is stored as an `UpstreamTaggerScoringPoint` (new `UpstreamTaggerScoringPoint` branch, detID = plane number), independent of energy deposit. As for `CaloScoringPlanePoint`, scoring points alone do not keep an event in `--MuonBack` mode. Plane 1 does not keep the tracks of its points in `MCTrack` (`AddPlane(..., keepTracks)` of `SHiP::ScoringPlane`, `KeepTracks` in the geometry configuration), so with `MCTracksWithHitsOnly` the soft secondaries it sees are not all kept; their points get track ID -2
* Add `CaloScoringPlane` detector: an ideal thin vacuum plane at the ECAL front face (z = 97.17 m, integration layout 2026-0.1) (`ship_geo.CaloScoringPlane`). Every track entering it is stored as a `CaloScoringPlanePoint` (MC-truth position, momentum, time and PDG code at the end of the track's first step in the plane), without an energy-deposit requirement. Secondaries are only kept in `MCTrack` because of these points if the stack is configured with a minimum number of points; otherwise such points carry track ID -2. The plane is a `SHiP::ScoringPlane` (`Detector/ScoringPlane.h`), shared with the new `UpstreamTaggerScoringPlane`, which allows several planes per detector and an optional filter on absolute PDG codes per plane.
* Add scoring-plane digitisation with electron / hadron / muon identification. `CaloScoringPlaneDetector` writes one `CaloScoringPlaneHit` per forward-going, non-neutrino `CaloScoringPlanePoint` to `Digi_CaloScoringPlaneHits` (MC link in `digiCaloScoringPlane2MC`), carrying the species drawn by the new C++ class `CaloScoringPlanePID` (usable from C++ and Python) from energy-dependent 3x3 confusion matrices, read from a YAML file (in Python, `python/caloScoringPlanePID.py`) and interpolated at the particle energy. Select the file with `ShipReco.py --caloScoringPlanePID`; default is perfect identification. See `CaloScoringPlane/README.md` and `geometry/caloScoringPlane_pid_provided.yaml`.
* Add `field/canonicaliseFieldMap.py` to rewrite an existing ROOT field map in the ordering `ShipBFieldMap` expects, working the input ordering out from the stored coordinates and from the divergence of the field, and `field/plotFieldMap.py` to draw the components of a map straight from the file, optionally showing the same file read both ways. `tests/test_field_maps.py` applies the same checks to every map in `files/`, and the python tests now run under `ctest` alongside the C++ ones.
* Add the V21_2455 spectrometer field map (`files/2026_07_02_MainSpectrometerField_V21_2455.root`). The map was delivered with its x and y coordinate columns transposed, like the `2026_05_07_*` maps, and is shipped with the coordinates regenerated. The field values are unchanged.
* Add `--pythia8-tune` (`default`, `FTFT`) to `run_fixedTarget.py` and `FixedTargetGenerator::SetPythiaTune` to select the FTFT Pythia8 tune for open charm and beauty production in fixed-target collisions (arXiv:2608.29076) in the Pythia8 primary interaction. The Pythia8 default (Monash 2013) remains the default. Charm and beauty read from cascade input files are unaffected. `SetPythiaTune` takes the same tune names as the command line, with `default` and the empty string both selecting the Pythia8 default. `run_fixedTarget.py` rejects the flag up front when combined with `--charm`, `--beauty` or `--G4only`, where the tune would have no effect. A non-default tune also tags the work directory (e.g. `<host>_run_fixedTarget_1_FTFT`), so runs that differ only by tune no longer overwrite each other.
* Add `macro/makeCascadePythia8.py`, a Pythia8 version of `makeCascade.py` that writes charm or beauty cascade files in the same format, with `--pythia8-tune` (`default`, `FTFT`). With `FTFT`, charm is normalised to the tune's inclusive charm cross section through forced-production K-factors that depend on the beam particle, the target nucleon and the momentum; beauty uses the tune's K-factors. Elastic scattering does not increase the cascade depth, so the depth-1 normalisation used by `run_fixedTarget.py` covers the beam proton up to its first inelastic interaction and its elastic re-interactions are not counted twice. `makeCascade.py` is unchanged. `FixedTargetGenerator` tags hadrons from depth 1 as primary when the input file has the depth branch, so beam protons that scattered elastically before are included; files without it keep the zero-transverse-momentum test.
* Add `--charm-production` (`forced`, `inclusive`) to `macro/makeCascadePythia8.py`. With `inclusive`, charm signal events are inclusive inelastic events (`SoftQCD:inelastic`) generated at the exact momentum and direction of the projectile and kept if they contain charm, as in the FTFT tune, instead of forced `HardQCD:hardccbar` events. The normalisation is unchanged. Inclusive generation is about 20 times slower; `forced` remains the default.
* Add `--cascade-model` (`nucleus`, `nucleon`) to `macro/makeCascadePythia8.py`. With `nucleus`, the default, every interaction of a cascade hadron is a hadron-nucleus collision built from hadron-nucleon subcollisions as in Pythia's PythiaCascade, with the heavy-flavour probability per hadron-nucleus collision, A sigma(signal)/sigma(hA). This matches the normalisation of `run_fixedTarget.py`, which is per proton-nucleus interaction and already contains the subcollisions inside the nucleus; single collisions on free nucleons (`nucleon`, as in `makeCascade.py`) count them twice and overestimate the cascade. The tables of the average number of subcollisions and the process of the later subcollisions follow the installed Pythia version (8.312 to 8.316, or 8.317 and later), and hadrons decay only once the collision is complete, so that a leading resonance collides again itself, as in PythiaCascade.
* `--intermediate-kaon-pion-splits` (default 2): splitting factor applied to kaons and pions at each GEANT4 step before they decay, separate from the `--kaon-pion-splits` factor applied at the decay itself
* `--max-split-buffer` (default 25000): hard bound on the split clones buffered per track. Per-step splitting stops once the cap is reached, reducing the statistical boost but conserving weight. With the default `--max-event-size`, that cap is reached first, at about 10k pending clones
* `--max-event-size` (default 5000000): cap on the projected number of particles per event, counting the particles already on the stack plus 500 for each pending split clone. Per-step splitting stops once the cap would be exceeded; weight is conserved. `run_fixedTarget.py` rejects values of this or `--max-split-buffer` that are too small for even one per-step split
* `exitHadronAbsorber` reports the split-clone balance (decays split, clones created, clones never tracked and their weight) at the end of the run, including the final event's leftover buffer
* `--store-all-tracks` in `run_fixedTarget.py` keeps every track and every event in the output, instead of only tracks with hits in a sensitive plane (and their ancestors) in events with such hits. It is meant for validating the kaon/pion splitting at the level of the decays themselves, which needs all split clones and all kaons and pions that decay. With `--multiple-kpi-splits` the output is about 100 times larger.
* `--kaon-pion-lifetime-factor` in `run_fixedTarget.py` scales the Geant4 lifetimes of charged kaons and pions, for validating the kaon/pion splitting: with short lifetimes, decays in flight are common enough to compare split and unsplit samples decay by decay with few events. Geant4's decay and the per-step splitting both use the scaled lifetime. Samples made with a factor other than 1 are not physical; the factor is recorded in the `FileSummary`.
* Record split sets for kaon/pion splitting. `ShipMCTrack` (class version 10) gains `GetSplitSet()`, `GetSplitRole()` and `GetSplitWeight()`: all tracks created for one split kaon or pion share a split set, the track and its continuations as the survivor line (`kSplitSurvivor`) and the clones as decay alternatives (`kSplitDecay`), and the split weight is the track's weight before splitting. Clones and continuations are pushed with the split track's mother, so before this they could not be told apart from real siblings. Files written earlier read back as not split. `python/split_provenance.py` uses the split sets to tell whether two tracks can exist in the same event, to weight pairs of tracks, and to de-split an event into one analog-like realisation for multiplicities, coincidences and occupancy.
* Add `EventHistogram` (C++, `libShipData`) and `python/event_histogram.py` for histograms with event-level uncertainties in weighted samples whose entries are correlated within an event, such as the kaon/pion clones of `--kaon-pion-splits`. The weights of an event are summed per bin first and the per-event sums are treated as the observations; `sqrt(sum w^2)` over hits treats the clones of one decay as independent and can underestimate the error several-fold. Both versions also give the bin covariance, Poisson bootstrap replicas seeded by run and event number, and the effective number of independent events per bin, and write the same hadd-mergeable objects. `examples/split_weight_uncertainties.py` applies them to the muon spectrum at a scoring plane; `examples/split_weight_uncertainties_rdf.py` does the same with RDataFrame and the C++ class, also multithreaded.
* Add a muon DIS workflow in `newMuonDIS/` (see its README): `prepareEvents.py` follows each input muon through the material, anchored on its UBT, SBT, SST and TD hits (backwards from the UBT hit when there is one, otherwise transported through the shield field map from its start), and generates Pythia6 DIS interactions separately in each material category, with weight `wDIS` = muon weight × ∫ρ dl / number generated; `filterEvents.py` keeps the interactions whose products can reach the detector; `run_simScript.py --NewMuDIS` replays them, and `python/MuDISGenerator_postProcessing.py` then restores the incoming muon's hits upstream of each vertex, checking that every simulated event matches the interaction it was generated from. Each simulated event carries `muDIS_material`, `muDIS_muEntry`, `muDIS_disIndex`, `muDIS_pPythia` and `muDIS_nGenerated`; `muDIS_xsec` is a placeholder (-1) until a reliable cross section is available. For `--NewMuDIS`, `-i` and `-n` count input muons, not events. Prepared files from earlier development versions of this workflow cannot be read. The legacy `--MuDIS` generator is unchanged.
* ACTS is available as an alternative track fitter in the main reconstruction chain: `ShipReco.py --trackFitter acts` writes `RecoTracks`/`RecoVertices`/`Particles` branches instead of the GenFit `FitTracks` (which remains the default). Both fitters write `goodTracks`, and one `VetoHitOnTrack` entry per good track with the distance in cm. Analysis tools (`ShipAna`, `shipVeto`, `analysis_toolkit`, `tracking_benchmark`) detect either output format automatically. The fitter is the new `ActsTracking` library (`SHiP::ActsStrawTracker`), which is built against upstream ACTS (`acts-core` 48) when CMake finds it. It builds the straw surfaces from the loaded geometry and uses the same magnetic field as the simulation. The tracks and vertices are stored as `SHiP::RecoTrack` and `SHiP::RecoVertex` in `shipdata`, so reco files can be read without ACTS. The fit resolves the left/right ambiguity of the straw hits itself and drops hits that do not fit the track. Vertices are fitted for every opposite-charge pair of good tracks, as in the GenFit vertexing, by iterating the closest approach of the tracks extrapolated through the field. The `ShipParticle` four-momenta take the daughters to be muons.
* New `--patRec Truth` option for MC-truth hit assignment (requires `--trackFitter acts`). Only the assignment of hits to tracks comes from the truth; the fit starts from the hits alone.
* New `--patRec Segments` option (requires `--trackFitter acts`): pattern recognition from the drift circles of the hits, with straight segments before and after the magnet matched across it, in the `ActsTracking` library (`SHiP::StrawPatRec`). On common-vertex muon events it finds 99.3 ± 0.1% of the tracks for 2 tracks per event, 92.9 ± 0.2% for 8 and 72.5 ± 0.3% for 20, with ghost rates below 1%. GenFit with AR finds 96.7 ± 0.2%, 72.2 ± 0.4% and 2.2 ± 0.1%, with ghost rates of 1.8%, 18.9% and 80%. On HNL decays, both find 97% of the daughters, and GenFit still has the better momentum (1.01 vs 1.08%) and vertex resolution.
* `--commonVertex` for the particle gun with `--multiplePG` gives all particles of an event the same vertex, and `--smearMode uniform3d --Dz` spreads the vertex along z, for multi-track events from vertices in the decay volume.
* The tracking benchmark reports vertexing (vertex and pair efficiency, fake rate, vertex resolution, DOCA and pair mass resolution, with statistical uncertainties on the widths) and the tracking rates per event multiplicity. `run_tracking_benchmark.py` gains `--trackFitter`, `--patRec`, `--commonVertex`, `--Dz`, `--allTracks` (secondaries are reconstructible), `--strawPurity` (a hit belongs to every track crossing its straw) and `--skipSim`/`--skipReco`.
* Add `rootUtils.get_particle` and `rootUtils.is_known_particle` for `TDatabasePDG` lookups. `get_particle` returns the particle for a PDG code or name and raises `ValueError` if it is unknown; `is_known_particle` returns a bool. They replace testing the result of `TDatabasePDG::GetParticle` directly, which returns a null pointer for an unknown code: PyROOT gives it as an object that is falsy but not `None`, so `is None` and `is not None` checks never fire.
* Document building on lxplus with the pixi build on CVMFS and the `pixi cvmfs` extension, which keeps the environment out of the user's AFS area (#1453), and keeping the pixi cache on `/tmp` (`PIXI_CACHE_DIR`) rather than on EOS or AFS, where a stuck I/O call can freeze `pixi shell` (#1531).

### Changed

* Follow the integration layout EDMS 3287817 v1.1 (WMS 2026-0.1, drawing SPSXXSHIP0002) for the positions along the beam. The gap between the M1 and M2 yokes of `TRY_2026` is 0.3 m instead of 0.15 m, so M2 to M7 move 0.15 m downstream; the spectrometer magnet mid-plane is at 89.72 m (was 89.57 m), which moves the decay vessel, UBT, tracker stations, timing detector and calorimeter by the same 0.15 m; the front face of the timing detector is at 96.14 m, and the `CaloScoringPlane` is at the ECAL front face, 97.17 m, instead of 0.561 m behind the timing detector. The scattering detector moves one magnet upstream: with `--SND`, the SiliconTarget now ends at the downstream face of S5 and the MTC is centred in M6, and the hole in the shield is cut in those two magnets (`ShipMuonShield::SetSNDSpace` takes the magnet indices). The muon-shield field map `files/TRY_2026.root` is regenerated for the 0.3 m gap, so the field of M2 to M7 moves downstream with the iron. The field of the hadron stopper and M1 is unchanged, and that of M2 to M7 was recomputed, which changes it by up to about 2% per magnet. The map now extends to 32 m behind the hadron stopper entrance instead of 30.75 m.
* Muon shield: every magnet is now one solid iron box (`MagnAbsorb`, `Magn1`, ...) instead of eight trapezoids, and each row of `shield_db` gives only the outer dimensions, `[Zgap, dZ, dX, dY]` in cm (gap upstream, half length, outer half width, outer half height; `ShipMuonShield.nParams` = 4). The `TRY_2026` rows are the outer dimensions of the previous magnets. The SND hole of `SetSNDSpace` is cut through the centre of the box and `hole_dx` is its half width, as `shipDet_conf.py` already passed it. The constructor is now `ShipMuonShield(in_params, n_magnets, z)`, and building the shield (`ConstructGeometry`) stops with a fatal error if `in_params` does not hold `n_magnets` x 4 values, so an old 15-value list is caught; `field/ExampleBFieldSetup.txt` no longer assigns uniform fields to the shield magnets, since one entry per box would give the return yokes the same field as the core; the shield field comes from the map.
* The timing detector is 5.5 m wide instead of 4.5 m, and 6.5 m high as before. Each of its three columns now has 110 rows of 140 cm bars instead of 148 rows of 168 cm, so it has 330 bars instead of 444. The columns are 9 cm apart along the beam instead of 2.4 cm, and neighbouring bars overlap by a fixed 10 cm in x and 5.5 mm in y.
* Update default He balloon liner to be made with polyester like Mylar, named mylar_linerHe with density/thickness matching material #5
* The UBT is now a 3.4 x 5.04 m2 (x in [-1.7, 1.7] m, y in [-3.34, 1.7] m, from just above the ECN3 floor to above the decay vessel entrance) polystyrene scintillator plane (`Scintillator` medium) split into regions generated on the UBT box from the rule in `geometry/UpstreamTagger_config.yaml`, so that they follow the box when the cavern, `Top` or `FloorMargin` change (5 mm thick for 20 mm tiles, 10 mm for 40 mm tiles) and no longer a vacuum scoring box. The UBT map is stored with the geometry (`UpstreamTagger_geo`), and reconstruction, analysis and `-g` use the stored map instead of the YAML file of the checkout, with a warning when they differ. Regions of the same shape share one volume (3 for the default box), named `UpstreamTaggerRegion_<tile size>cm_<n>` and placed with the region ID as copy number. Secondaries created in the plastic (delta rays, Compton electrons) do not keep their tracks in `MCTrack`, so with `MCTracksWithHitsOnly` (`--MuonBack`) the soft electrons of every crossing muon are not all kept; their points get track ID -2 unless the track is kept for another reason
* The UBT position and size and the scoring planes are derived from the decay vessel entrance (`decayVolume.z0`), the muon shield end and the ECN3 cavern instead of hardcoded values. The UBT position is now `UpstreamTagger.z` (centre) and `UpstreamTagger.z0` (front face) instead of `UpstreamTagger.Z_Position`, which is removed. Geometry files written before this change can still be used for reconstruction and analysis: `shipDet_conf.configure` fills in the ECN3 cavern defaults and replaces their UBT vacuum box by the current UBT and scoring planes, placed from the stored decay vessel and muon shield, but their UBT points, which carry the detector IDs of the old box, are not digitized (with a warning). With `-g`, the old UBT, which can no longer be built, is left out of the run together with the UBT scoring planes, with a warning: they record no hits, the old UBT box in the stored geometry is passive, and the stored configuration is kept, so that the geometry file of such a run can be used with `-g` again (`shipDet_conf.configure`, `geometry_from_file.warn_left_out`). This lets a geometry file written with a modified detector before the scintillator UBT, as in #1513, be used with `-g`.
* The UBT veto (`shipVeto.UBT_decision`, used by `ShipAna.py`) counts the triggered tiles in `Digi_UpstreamTaggerHits` instead of the `UpstreamTaggerPoint`s above 100 MeV/c, with an efficiency of 0.999 per tile instead of 0.9 per point. The `mcParticle` selection uses the MC points of each tile (`digiUBT2MC`). A reconstruction without UBT digits (geometries from before the scintillator UBT) gives no UBT veto
* The default spectrometer field map is now `files/2026_07_02_MainSpectrometerField_V21_2455.root`. Its polarity is opposite to the MgB2 map it replaces: the integral of Bx along the beam axis is +0.84 T m, against -0.83 T m before, so charged tracks bend the other way in y. Off axis the bending power differs too, so samples produced with the earlier default are not comparable, and a sample has to be reconstructed with the map it was simulated with. The MgB2 map remains available through `--field_map`.
* `run_fixedTarget.py` simulates the field of the hadron absorber and the muon shield by default (`--AddMuonShieldField` is now on; `--no-AddMuonShieldField` turns it off). `run_simScript.py --MuonBack` now continues the scored tracks from the scoring plane (see Fixed), so the field up to the plane has to be part of the first stage. This also applies to `ci-fixed-target`.
* Scale `chicc`/`chibb` in `run_fixedTarget.py` by the heavy-flavour cross section per nucleon stored in the cascade input file, so that the normalisation follows the beam energy, tune and target composition the file was generated with. Files without it, such as the existing ones on EOS, keep the previous values.
* The FTFT Pythia8 tune is defined once, in `gconfig/FTFT.cmnd`, and read from there by `FixedTargetGenerator` and `makeCascadePythia8.py`, which each kept their own copy before. The settings are unchanged.
* `--multiple-kpi-splits` now splits with `--intermediate-kaon-pion-splits` at each step instead of reusing `--kaon-pion-splits`, and requires both to be positive
* `-g` of `run_simScript.py` now names a geometry file to simulate on (see Added). It used to set `ship_geo.muShieldGeo`, a muon shield geometry file that nothing has read since the muon shield stopped being built from files; `muShieldGeo` is removed from `geometry_config.create_config`.
* `ShipUnit.h` keeps only the units the C++ code uses and defines them as `constexpr`: lengths (cm = 1), times (ns = 1), energies (GeV = 1, as in `shipunit.py` and VMC; it was MeV = 1), magnetic fields (kilogauss = 1) and the speed of light. The other CLHEP units, the angles and the physical constants are gone; use `TMath` for constants.
* Default for reweighting boosted muon files is now to keep all events rather than only those containing a muon
* SHiP conda packages are now taken from the `prefix.dev/ship-experiment/stable` channel; `prefix.dev/ship` gets no new uploads. Manifests that list the old channel have to be updated to get new packages.

### Fixed

* The magnetised hadron stopper and M1 start at 2.14 m and 4.59 m as in the integration layout; the 10 cm that `geometry_config.py` subtracted from the hadron absorber position is gone.
* The TCC8 floor ends at 21.37 m instead of 20.52 m, so that the 0.82 m stair step down to ECN3 is centred on the gap between M4 and S5. The spectrometer yoke pit is centred on `z` from `geometry_config.py`, passed through the new `ShipCave::SetSpectrometerZ`, instead of on a hard-coded 89.57 m.
* The cavern cross-sections are the inner concrete surfaces of the CAD model ST1967028_01 behind the integration layout: TCC8 walls at x = -3.587 and +6.413 m, floor 1.703 m below the beam and ceiling at 5.761 m; ECN3 walls at x = -4.566 and +11.434 m, floor 3.364 m below the beam, modelled up to the arch springline at 8.636 m. The stair step between them keeps the TCC8 width and ceiling, with its floor 0.80 m below the TCC8 floor; before, it had the ECN3 cross-section. The ECN3 end wall is at 122.18 m instead of 121.37 m. The iron that fills the TCC8 cross-section around the hadron stopper follows the new tunnel walls. The target pit is removed: neither the drawing nor the CAD model has one, and the target station stands on the TCC8 floor. The rock now encloses the whole modelled tunnel instead of ending 30 m short of its upstream end. `ShipCave` is constructed by name (`ShipCave("Cave", "ShipCave")`); the constructor that took the end of the proximity shielding, used only for the target pit, is gone.
* Update location of post-target sensitive plane in `run_fixedTarget` to use nominal target length, in order to avoid overlaps
* TimeDet digitisation keeps the hit of the point with the earliest true time in each bar valid. It used to keep a new point's hit if either of its two smeared TDC times was earlier than the current one's, which for points from the same crossing (a muon and its delta electrons) happens about 75% of the time, so the hit of the particle that crossed the bar was often marked invalid in favour of a delta electron. In a 10 GeV muon particle-gun sample, 7% of the muon hits were invalid for this reason.
* The timing detector scintillator (`polyvinyltoluene`) has a density of 1.023 g/cm3 instead of 1.032 g/cm3.
* The MgB2 spectrometer field map, the default in 26.09, was stored with x and y transposed relative to the ordering `ShipBFieldMap` assumes, so the 4 m (x) by 6 m (y) aperture reached Geant4 as 6 m by 4 m and the return-yoke flux that belongs at y = ±400 cm sat at x = ±400 cm instead. The field on the beam axis was unaffected, which is why it went unnoticed, but the bending power off axis was wrong by 12% at (150, 0) cm, 21% at (0, 250) cm and 63% at (190, 290) cm. The four 101×101×151 spectrometer maps have been repacked in the documented order, with node coordinates that match, and are shipped under new names (`2026_09_28_*`). Only the MgB2 map changes what the simulation sees; the three `2026_05_07_*` maps had the right field data and only their coordinate column labels were wrong. Samples simulated with it are not comparable with new ones.
* `ShipBFieldMap` now checks the stored coordinates of a ROOT field map against the ordering it assumes and refuses to load a map that disagrees, so a transposed map can no longer load silently. It also rejects a map whose limits are not a whole number of bins apart. Maps without coordinates still load, with a warning, and `convertMap.py` and `convertNoisyMap.py` now store the coordinates by default.
* `run_simScript.py --MuonBack` with `run_fixedTarget.py` input continues each scored track from where it crossed the scoring plane, instead of replaying it from its production vertex. The replay counted the probability of reaching the plane twice, and `FollowAllParticles()` had the same problem. The origin entry stays in the output, untracked, as the mother of the tracked plane copy (`kPTransportation`), so weight sums over `MCTrack` have to skip one of the two. `--SmearBeam`/`--PaintBeam` are no longer applied a second time, `--phiRandom` is refused, and input simulated without the absorber field is refused unless `--MuonBackAllowNoAbsorberField` is given. `--MuonBackFromOrigin` restores the old behaviour.
* `run_simScript.py` no longer stops with `KeyError: 'PoT'` after a simulation whose input has a `FileSummary` without `PoT`, `EnergyCut` or `prodSite`, as the output of `run_fixedTarget.py` has. Such a summary is now skipped with a warning when the output's `FileSummary` is written.
* Simulations started through pixi no longer abort when there is no display, as over ssh, in a container or on a batch node. Geant4's Qt interface failed to find a display and aborted the run; `activate.sh` now sets `QT_QPA_PLATFORM=offscreen` when neither `DISPLAY` nor `WAYLAND_DISPLAY` is set, unless `QT_QPA_PLATFORM` is already set (#1223).
* The pixi environment sets `EOSSHIP` to `root://eospublic.cern.ch/` unless it is already set, as the aliBuild environment did. Without it, `run_simScript.py` with its default configuration failed to open the charm cascade input (`OSError: Failed to open file $EOSSHIP/eos/...`), and so did the other defaults read from `/eos/experiment/ship`.
* HNL decay channels with a self-conjugate daughter (pi0, eta, rho0, omega, eta', phi, eta_c) no longer abort the simulation. `readDecayTable.addHNLdecayChannels` adds every enabled channel a second time, charge conjugated, and keeps a daughter's code when `TDatabasePDG` has no antiparticle for it. Since 26.03 that lookup was tested with `is not None`, which is always true, because PyROOT returns a null pointer (falsy, but not `None`) for an unknown code. The conjugate channel therefore carried codes such as -111, which Pythia8 accepts and Geant4 rejects, ending the run at the first such decay. The default channel, N -> pi+ mu-, was not affected.
* `EvtCalcGenerator` places decay vertices at the EventCalc z plus the target position. It also subtracted the position of the decay volume, a leftover from an earlier origin of the coordinate system, so every vertex sat about 58 m upstream of where EventCalc put it.
* `Pythia8Generator` counts the material for interactions further down a charm cascade from the previous interaction point instead of from the start of the target. The distribution of interaction points is unchanged, but the acceptance no longer drops with every step, which could make deep cascades loop practically forever. The loop is now also bounded.
* `FixedTargetGenerator` takes the end of the target from the last slab when the target is found by volume name. It looked up the last slab at the capacity of the node array and used the half-length of the first slab.
* `FixedTargetGenerator` places charm and beauty from cascade input at the depth of their cascade generation: a hadron from depth k is produced in the k-th interaction, each sampled from the material after the previous one. Before, every event was placed where a first interaction would be, and the depth was taken from the previous pair.
* Fix the event weight of `run_fixedTarget.py --charm/--beauty`, which was twice too large. Since the correlated charm events of 2020, every event reads the two heavy-flavour hadrons of a pair, two entries of the cascade file, but the weight still divided the file's p.o.t. by the number of events as if each read one entry. The p.o.t. equivalent in the output file header, `nrpotspill / wspill`, was half the true value for the same reason. Fluxes from cascade files produced with the uncorrected weight are too large by a factor two. Cascade files that store `n_hadrons` are now normalised by the number of events they hold (see below).
* Cascade input files written by `makeCascadePythia8.py` now store the number of heavy-flavour hadrons of each Pythia8 event (`n_hadrons`), and `FixedTargetGenerator` reads all of them as one event. Before, it read the hadrons two at a time, so an event with one, three or four of them was split or merged with the next event. The normalisation counts the events and the primary ones on the file instead of assuming pairs, and a start entry inside an event moves to the next event. Files without `n_hadrons`, including those from `makeCascade.py`, are read in pairs as before.
* `FixedTargetGenerator` moves an odd start entry on a cascade file without `n_hadrons`, such as those from `makeCascade.py`, to the next event. These files are read in pairs of entries, so before this fix a run that started at an odd entry paired the second hadron of one event with the first hadron of the next, for every event of the run.
* `makeCascadePythia8.py` takes particle masses from Pythia8 instead of `TDatabasePDG`. With hadron decays off in the subcollisions of a hadron-nucleus collision, a resonance that `TDatabasePDG` does not know, such as psi(3770), can lead the next subcollision, which stopped the job with `Unknown particle`; this happened in about 2% of 5000-PoT charm and beauty jobs.
* `makeCascadePythia8.py` writes `sigma_QQ` with merge mode first, so cascade files merged with `hadd` keep the cross section instead of summing it, which made the normalisation N times too large for N merged files.
* Read the normalisation histogram of charm and beauty input files as `TH1`, not `TH1F`, so that files written by `makeCascade.py` (`rootUtils` books a `TH1D`) are accepted instead of failing with "histogram '2' not found".
* Post-process the simulation output of `run_fixedTarget.py`, not the first open ROOT file, which for charm and beauty is the cascade input file kept open by the generator, so that charm and beauty runs no longer end with `KeyError: 'cbmsim'`.
* `run_fixedTarget.py -C`/`-B` stops with an error when `FixedTargetGenerator::InitForCharmOrBeauty` rejects the input file, for example one without the POT histogram `2`. The return value was ignored, so the run went on with no input tree and segfaulted on the first event.
* Charm runs of `run_fixedTarget.py` no longer drop the `charm` work-directory tag: a missing `elif` meant the tag was assigned and then immediately overwritten, so charm output landed in the same untagged directory as a min-bias run of the same run number.
* Set B(D_s -> tau nu_tau) to the world average, 5.36%, in the Pythia8 instances of `FixedTargetGenerator`, rescaling the other D_s channels. Charm and beauty from cascade files are decayed by Pythia8, whose default of 6.4% overestimated the tau neutrino yield by 19%.
* Added `ROOT::EGPythia8` in `shipgen/CMakeLists.txt` to avoid symbol lookup errors when using EvtGen
* `exitHadronAbsorber` writes the momentum spectra of charged pions, kaons and protons. They were booked and filled but never written, because booking and writing used two copies of the particle table that had drifted apart, and the spectra of negative pions and kaons and of antiprotons were not booked at all. Booking and writing now share one table, with both charges for pions, kaons and protons.
* Per-step kaon/pion splitting (`--multiple-kpi-splits`) gave about 4% too little decay weight for pions and kaons below 20 GeV. It ran in `exitHadronAbsorber::ProcessHits()`, which FairRoot calls only for steps it attributes to a sensitive volume, and a step that ends on a volume boundary is attributed to the volume after it. Steps ending in a decay were therefore split more often than steps running into the next volume. The split now runs from a Geant4 stepping action (`ShipSteppingAction`, installed by `ShipRunConfiguration` in `gconfig/g4Config.C`) for every step, and is decided from the pre-step point. Clones are now placed inside the step, at a distance drawn from the decay distribution, instead of at the post-step point, which put the decays of long steps on the next volume boundary. Clones on the step that ends the track (an interaction or the track's own decay) get the momentum at the start of the step, since the momentum after such a step is that of the killed track.
* Kaon/pion splitting no longer discards the whole clone set when the track that follows the decay is stopped before it takes a step. The energy cut cost ~17% of the muons from charged-kaon decay in flight (−2.8% of the total muon rate) in split productions; pions were unaffected. `--skipNeutrinos` was a second route into the same loss, and left nothing in the log. Clones are now handed only to tracks that are still alive at the end of `PreTrack`, and a warning is emitted if an event ends with clones still buffered
* Per-step kaon/pion splitting now lowers the weight of the parent kaon or pion as weight is split off into clones. The survival factor was only kept internally before, so a parent that ended by interacting rather than decaying still contributed its own hit at the sensitive plane, and the secondaries of that interaction, at full weight. Only `--multiple-kpi-splits` runs are affected; with `--kaon-pion-splits` alone no weight is split off before the decay
* Split clones are no longer subject to the transport energy cut. A clone is the parent re-injected at its decay point, so re-applying the cut there discarded clone sets that an unsplit run keeps
* The products of a kaon or pion decay that the split clones re-sample are no longer transported. Only their direct crossings of the scoring plane were excluded before, so muons from their own decays and interactions (for example K → π → μ) were counted on top of the same chains from the clones, an excess of relative size ~λ_int/λ_decay that grows when kaon or pion lifetimes are scaled down
* Per-step kaon/pion splitting (`--multiple-kpi-splits`) no longer applies the decay probability twice. The split clones already carry the decay probability of every step, and the parent's weight is lowered accordingly, but Geant4 still decayed the parent naturally at the same rate and handed the remaining weight to endpoint clones. Decays in flight came out up to twice too often (1.91 ± 0.14 times the unsplit K → μ yield in a kaon-gun test with K lifetime × 0.001). A natural decay on a split step now continues the parent with its current weight instead
* With `--multiple-kpi-splits`, secondaries that a split kaon or pion makes along its path (delta rays, bremsstrahlung and pair production, elastic recoils) now carry the weight the track had when it made them. Geant4 hands secondaries to the stack only once their parent is done, so they were scaled by the parent's final weight, which the per-step splits had lowered further. The products of the interaction that ends the track already had the right weight. Muons at the scoring plane above the default energy cut are hardly affected; counts of secondaries along split tracks were too low
* The first track after a splitting decay now carries the buffered clones to the stack popper and is exempt from the energy and neutrino cuts, so a clone set can no longer be stranded in the buffer
* A carrier that an unsplit run would have stopped, and everything it produces, is kept out of the output. A decay turns rest mass into kinetic energy, so a carrier below the energy cut could still produce secondaries above it (a photon from a slow π⁰, a muon from a slow kaon), and a carrier kaon or pion that decayed was split again
* `TrackExtrapolateTool.extrapolateToPlane` extrapolates again (#671). It called GENFIT with two `TVector3`, which no overload accepts, and caught the `TypeError`, so it never extrapolated: the event display drew fitted tracks as straight lines and ShipAna's `extrapTimeDetX/Y` stayed empty. It now also takes the charge from the fit instead of from the sign of the seed's PDG code, which bent tracks whose charge the fit had flipped the wrong way in the spectrometer magnet.
* `tracking_benchmark.py` skips track points without fitter info instead of stopping. `TrackPoint::getFitterInfo` returns a null pointer for such a point, which PyROOT gives as an object that is falsy but not `None`, so the `is None` check never skipped it and `getResidual()` raised `ReferenceError`, which the `except` clause does not catch: `run_tracking_benchmark.py` aborted in its metrics phase once a sample contained such a point. On linux-aarch64 that happened already with CI's settings (`-n 200 --seed 42`) and with `-n 1000`; CI's linux-64 runs have not hit it so far.
* `ShipAna.py` and `examples/analysis_example.py` take the event weight from the signal track instead of from `MCTrack[1]` and `MCTrack[2]`, which held it only for the default HNL configuration, and the match of a reconstructed candidate to the signal now works for dark photons and EventCalc LLPs, not just HNLs. The tracking benchmark warns when the MC record is not a single production chain instead of reporting zero efficiency.
* `analysis_toolkit` takes the start of the decay vessel from `ShipGeo` (`decayVolume.z0`). The `z0` in `geometry/veto_config_helium.yaml` and `veto_config_vacuums.yaml`, still -2478 cm from before the origin moved to the target, is removed (#1527).
* The vectors stored in the reconstruction tree now have compiled ROOT dictionaries: `FitTracks` (`std::vector<genfit::Track*>`), `digiSBT2MC` (`std::vector<std::vector<int>>`), `Particles` and the digitised hits and tracklets of strawtubes, veto, TimeDet, UpstreamTagger, MTC and silicon target. Without them ROOT has Cling generate their destructors at run time. With ROOT 6.40, a script that read the reconstruction tree and had created an object of a new template type from Python (e.g. `genfit::SharedPlanePtr`) segfaulted at exit, when ROOT deleted these branches. Files written before can still be read.
* The checks for unknown PDG codes added in 26.06 (`assert p is not None, "Unknown PDG: ..."`) could never fire, so an unknown code still ended in `ReferenceError: attempt to access a null-pointer`. They now use `rootUtils.get_particle`, which raises `ValueError` with the code. For the same reason `DrawCharmTracks` in the event display and the charge check in `tracking_benchmark.py` now skip particles with unknown codes instead of failing, and `configGenieGenerator.py` reports a missing `volNuTauMudet_1` as intended.
* Test pointers returned from C++ for truthiness instead of comparing them with `None`. PyROOT returns a null pointer as a falsy proxy, never as `None`, so the guards in `ana_ShipMuon.py` (missing `FAIRGeom`) and `compare_histograms.py` (key of an unknown class, which raised a `TypeError`) never triggered.
* Geant4 is now found when building against the 26.02 CVMFS release. Its CMake (3.26) ignores the `XERCESC_ROOT` set by alienv and picked the system XercesC 3.2.5, which Geant4 11.4 rejects. The build has failed there since `ShipMuonShieldBackground` started linking Geant4VMC. CMake now sets `XercesC_ROOT` from `XERCESC_ROOT` when the former is not given.
* FairShip built from a GitHub tarball, as the conda package is, has its real version instead of `0.0.0`. CMake reads the tag and commit from `.git_archival.txt`, which `git archive` fills in, when there is no `.git`.
* `ShipGeo` in a geometry file records the versions of the run that wrote it: `FairShip` (the Python source), the new `FairShipLibrary` (the compiled libraries, from the newly installed `FairShipVersion.h`, which is regenerated on every build and marks a commit with uncommitted changes as `-dirty`) and `FairRoot` (from `FairVersion.h` when `FAIRROOT_HASH` is not set). A version that cannot be determined is left out rather than kept from a configuration loaded with `-g`. `geometryBuiltWithFairShip` is `unknown` if the geometry file has no `FairShip` version, so a later `-g` run no longer records its own version as the builder.

### Removed

* Remove the SplitCal calorimeter (`splitcal`, `splitcalPoint`, `splitcalHit`, `splitcalCluster`, `splitcalDetector.py`, `ship_geo.SplitCal`, `ship_geo.EcalOption`). The `kSplitCal` detector ID slot is reused by `kCaloScoringPlane`. The muon stations and filters (`ship_geo.MuonStation*`, `ship_geo.MuonFilter*`, `ship_geo.Muon`), which had no geometry, are removed as well, and `ship_geo.HcalOption` (unused) with them; the scoring plane is now the downstream reference for the Genie generation window, the event display and `CMBG_conf`. `TrackExtrapolateTool` now switches from Runge-Kutta to linear extrapolation at the scoring plane. Code that needs the particles arriving at the former SplitCal position should use `ship_geo.CaloScoringPlane` and its `CaloScoringPlanePoint` (MC truth) instead; the calorimeter hits, clustering and digitisation (`splitcalHit`, `splitcalCluster`) have no direct replacement.
* Remove the standalone ACTS chain (`macro/run_ACTSTracking.py`, `python/convertToACTS.py`, `python/ACTSReco.py` and the `SiliconTarget`/`MTC`/`StrawTracker` digitisation configs). It used `SiTargetBuilder`, `MTCBuilder`, `SHiPTrackWriter` and `MagneticFieldMapXyz` options that the current `acts-ship` package no longer has, so it did not run. ACTS fitting is still available through `ShipReco.py --trackFitter acts`.
* Remove the TRY_2025 muon shield and its field map (`files/TRY_2025.root`). `geometry_config.create_config()` now defaults to TRY_2026, as the command-line scripts already did, so scripts that call it without `shieldName` get the TRY_2026 shield. **Breaking for existing samples:** `ShipReco.py`, `ShipAna.py`, `eventDisplay.py` and `shipStrawTracking.py` (through `geomGeant4.addVMCFields`), as well as `run_simScript.py -g`, load `files/<shieldName>.root` for the ShipGeo stored in the geometry file, so TRY_2025 samples can no longer be reconstructed, analysed or displayed: they stop with a fatal error in `ShipBFieldMap` because the map is no longer shipped.
* Remove the `WithConstField` flag of the muon shield (`shield_db`, `muShield`, `hadronAbsorber`) and the `WithConstShieldField` and `SC_key` arguments of `ShipMuonShield`, together with the `hybrid` entry of `shield_db` and `ShipGeo.SC_mag`. The muon shield field, including that of the hadron absorber, always comes from the field map `files/<shieldName>.root`; `run_fixedTarget.py --AddMuonShieldField` now loads that map instead of constant per-volume fields. `addVMCFields` now loads the shield map whenever the ShipGeo has a `muShield`, so reconstruction and analysis of older geometry files built with `WithConstField=True` now try to load `files/<shieldName>.root` as well, and fail if that map does not exist.
* `UpstreamTaggerHit` constructor with Gaussian position smearing and the `UpstreamTagger.PositionResolution` parameter; hit positions now come from the tile the hit lands in

## 26.09 - 2026-09-15

This release fixes bugs that change simulation output. Samples produced with
26.07 or earlier are not directly comparable where magnetic field maps,
strawtube hit recording, SBT veto decisions, or HNL, dark photon and RPV-SUSY
production rates are involved. `G4only` FixedTarget runs also draw a different
random sequence.

### Added

* He Balloon added with configurable thickness and material.
* 2026 BDF target design (33 pure tungsten disks with a larger rear block, steel core with serpentine He cooling grooves, jacket tube, flanges, upstream beam window and cover plate, and domed rear endcap), extracted from CATIA model ST1A07710_01_AB.02. Select with `--target-yaml geometry/target_config_2026.yaml`; the legacy design remains the default. Downstream elements are positioned using the nominal legacy target length so both designs can be compared directly.
* Write a `FileSummary` record into the `run_simScript.py` output, merging the `PoT`, `EnergyCut` and `prodSite` entries of the generator input files and listing the inputs with their individual PoT, so event provenance can be traced back through the simulation chain. Only files the generators actually read are recorded, and a missing or unreadable input summary warns instead of failing a completed simulation. This is a different record from the `run_fixedTarget.py` `FileSummary` added in 26.04, which stores the run options.
* Add `--target-composition` (`W` default, `Mo`) and `-A` to `run_fixedTarget`, deriving the charm and beauty over min-bias cross-section ratios from the target mass number by scaling the Molybdenum reference values as `(A/A_Mo)^(1 - 0.71)`
* Add `AI_POLICY.md` at the repository root, kept in sync through the shared config-sync workflow

### Changed

* Decay volume rebuilt as nested solids: the decay medium sits inside the PVC balloon, which sits inside a solid support vessel (`decay_medium` ⊂ `HeBalloon` ⊂ `VetoInnerWall`). This replaces the previous per-block sibling volumes, which were placed at exactly coincident surfaces. The `HeBalloon` layer is created only when the balloon thickness is greater than zero; otherwise `decay_medium` is placed directly inside `VetoInnerWall`. The per-block `decay_medium_block{N}` volumes (previously the renamed `DecayVacuum_block{N}` fiducial volumes) are merged into a single `decay_medium`, so the old per-block name no longer exists. Dimensions and materials are unchanged; navigation is simpler and slightly faster.
* SBT sensitive medium is now LAB-based liquid scintillator (`LiquidScintillator`) rather than the plastic `Scintillator`, which remains in use by SplitCal
* Unify the two identical aluminium entries in `media.geo` (`aluminium` and `Aluminum`) into a single `Aluminium` material and update all references, including `geometry/veto_config_helium.yaml`. Configuration files using the old spellings need updating.
* Changed option name from `--target_composition` to `--target-composition` in `makeCascade` and `makeDecay`
* `--chicc` and `--chibb` become explicit `float` overrides in `run_fixedTarget`, defaulting to the value derived from the target mass number
* Make `--chicc` and `--chibb` mutually exclusive in `makeDecay` and `run_fixedTarget`, and raise a clear error when the override does not match the run type (e.g. `--chicc` for a beauty run) instead of silently ignoring it
* Deduplicate the charm/beauty over min-bias cross-section scaling shared by `makeDecay` and `run_fixedTarget` into `python/heavyFlavourScaling.py`
* Take the proximity shielding reference length from the geometry configuration (`target.length_fixed`) and pass it to `ShipTargetStation` through `SetShieldingReferenceLength`, instead of hardcoding it as 158.64 cm in Python and 1586.4 mm in C++; the C++ side now aborts if it is left unset. The `hadronAbsorber.z` placement is unchanged.
* Centralise the ROOT ≥ 6.32 `TClonesArray` element-assignment workaround as `rootUtils.assignClonesArrayItem` and migrate the six scripts carrying hand-copied variants of it, removing the remaining `ROOT.std.swap` uses in `makeMuonEM` and `muDIS_mergeFiles` that corrupted the source object
* Split `--validation`'s `track_stats` into separate `track_counts`, `track_numeric_stats` and `pdg_counts` accumulators, skip missing branches explicitly, and report the accumulated track weight as a `Track weight` line in the MCTrack validation section
* Raise the minimum CMake version to 3.26 and drop the redundant `cmake_policy(SET CMP0118 NEW)`, which is NEW by default at that floor
* Use dense vectors instead of `std::map` for ShipStack track selection and index remapping, roughly halving CPU time and reducing peak memory for high-multiplicity events (e.g. kaon/pion splitting)
* Count ShipStack MC points per track instead of per (track, detector) and stop the mother-flagging walk at already-flagged ancestors, further reducing track-selection CPU time for high-multiplicity events
* Cache geometry lookups in the digitisation hot paths: `strawtubes::StrawEndPoints` caches endpoints per `detID` instead of rebuilding the volume path and re-navigating on every hit, and `splitcalHit` caches the strip `TGeoNode` per name instead of scanning all strip nodes for every digitised hit. Both caches are keyed by geometry-derived identifiers, so results are unchanged.
* Memoise the HNL total decay width and reuse the integrand `TF1` across `integral()` calls. `NDecayWidth()` was recomputed for each of the roughly 40 `findBranchingRatio()` calls during generator setup, each triggering up to 33 numerical integrals. Widths and branching ratios are bit-identical.
* Reduce repeated scans in pattern recognition and tracking QA: use sets for the used-hit, duplicate-hit and outside-station membership tests in the nested seed loops of `shipPatRec`/`shipStrawTracking`, and build one `strawtubesPoint` index per event in `tracking_benchmark` instead of rescanning the branch in each of the four truth helpers
* Build a per-event trackID to hits map in `eventDisplay.DrawMCTracks` instead of re-iterating every hit collection for every MC track, and resolve branches with `getattr` instead of `eval`. Branch and in-branch ordering are preserved.
* Avoid wasted work in the generator hot paths: take the `G4only` early return in `FixedTargetGenerator` before the interaction-point rejection sampling whose result that mode discards, look up `muList` with `find()` instead of a linear scan in `MuonBackGenerator`, and demote the per-decay "not in EvtGen list" warning in `TEvtGenDecayer` to debug. The `G4only` `gRandom` draw sequence changes as a result, and is statistically equivalent.

### Fixed

#### Magnetic field

* Fix the field-map reader: clamp off-grid reads so trilinear interpolation's `iBin+1` neighbour no longer wraps onto the opposite corner of the next slice (weight 1 at the upper edge), reject maps with fewer than two bins per axis instead of silently zeroing the field everywhere, declare the bin count `Nu` as `Int_t` rather than `Float_t`, and correct the x-y quadrant-symmetry comment, which omitted the `Bz` sign flip for `y < 0`
* Zero the `FairShipFields::get` outputs before use and null-check `gMC->GetMagField()`. The work array was seeded from the caller's uninitialised outputs, and the early-return paths never wrote `Bx`/`By`/`Bz`, handing genfit garbage.
* Persist and reload field-map parameters again in `ShipFieldPar`, where the Bell branch was gated on `fType in [1, kMaxFieldMapType]` and shadowed the field-map branch; initialise `ShipBellField::fOrient` and `ShipFieldPar::fBtube`, and make `ShipBellField::Print()` report the Bell parameters instead of the constant-field message copied from `ShipConstField`
* Build the composite field once in `ShipFieldMaker::defineComposite` after all members are collected. It was constructed inside the loop over field names, so N composites were built from progressively incomplete field lists, and N-1 of them leaked.
* Draw an independent noise value per core in `add_noise_to_field` and drop the self-normalisation, so `--peak` sets the amplitude rather than only the sign; remove the dead `dStruct.x/y/z` writes in `convertMisisMap`, which PyROOT silently attached as Python attributes and no branch stored

#### Generators and decays

* Read the final row of every branching-ratio histogram in `pythia8_conf_utils.parse_histograms`. An off-by-one slice dropped the last bin, so production branching ratios interpolated to 0 at the highest mass point. The data-row regex now also accepts a leading minus sign, which is needed to parse the terminating rows and recovers the nonzero final values in the `lambdab`, `Xib` and `Omega_b` histograms.
* Correct the dark photon production rates: test `pbrem1` before the `pbrem` substring so the dipole mode is reachable, return rate 0 instead of 1 for an unknown mother PDG or production mode, and match `proton_bremsstrahlung.hProdPDF` bin widths to the sample grids, where the theta step was twice too large and shifted and the momentum step divided by `binsp-1` on an endpoint-excluded grid, double-filling and skipping bins
* Fix RPV-SUSY production and decay: accumulate `sumBR` in the B0 block of `pythia8_conf.configurerpvsusy` so the `22 22` filler that normalises each meson's BR table is added (its absence distorted the B0 against B+ neutralino production ratio), honour a boolean `inclusive` argument, and rewrite the dimensionally inconsistent K\*/D\*/phi vector-meson factor in `rpvsusy.Width_N_L` to match the sibling `Width_H_L` form
* Disable Lambda_c decays inside Pythia8 in `DecayConfigNuAge`. The line read `15:mayDecay = off`, a copy of the tau line, so Lambda_c was decayed by Pythia8 instead of being returned to transport. Also initialise `AlphaPDG`/`He5PDG` in `UserDecay` and skip on a failed `TDatabasePDG` lookup, rather than configuring a decay for an arbitrary PDG code.
* Give each `HNLbranchings` instance its own integrand `TF1` name, so live instances cannot collide in ROOT's global function list

#### Geometry and digitisation

* Fix out-of-bounds writes in detector geometry construction. `ShipMuonShield::Initialize` wrote 16 magnet-parameter vectors through `operator[]` after only `reserve()`-ing capacity, and now also guards against configuring more magnets than the hardcoded `fieldDirection` list provides; `splitcal::ConstructGeometry` created only `newHCALfilter[0]`/`newHCALdet[0]` but placed `fnHCALSamplings` of them, dereferencing uninitialised volume pointers.
* Size the splitcal HCAL volume arrays to `fnHCALSamplings` with `std::vector` instead of fixed `[100]` arrays, which could overflow now that the construction loop is driven by the configurable sampling count
* Record every straw-tube traversal in `strawtubes::ProcessHits`. A never-cleared `fVolumeID` marker made the code skip any hit whose exited straw matched it, so after the first hit in a straw every later traversal — curling track, delta ray, next track, next event — was dropped along with its energy loss.
* Use the Y-layer z-map when computing the splitcal cluster start and end Z from the Y projection. Indexing the X-layer map with Y-layer keys silently inserted 0 through `operator[]` and roughly halved the reported z. Clusters with no X or no Y hits now return early with only the energy set, instead of dereferencing empty weighted maps.
* Initialise `TimeDetHit` `t_1`/`t_2` and `MTCDetHit` time in-class so they are no longer indeterminate on the default-constructor and null-track paths, guard the `MTCDetHit` scintillator branch against an empty points vector (NaN coordinates, `FLT_MAX` time), assign `fDetList` in `ShipStack::UpdateTrackIndex` so it stops leaking a detector iterator every event, and correct the `strawtubes::StrawEndPoints` declaration to match the definition's `(bot, top)` argument order
* Reject unknown target design versions with a fatal error naming the value, instead of falling through a bare `else` and silently building the 2026 target
* Thread a single accumulator through `geomGeant4.nextLevel` so the printed total magnet mass includes depth ≥ 3 and the top-level leaves, apply `fieldsList[0]` instead of a hardcoded `MainSpecMap` in the single-field fallback, and pass the global detector id rather than the local fibre id to `GetLocalPos` in `SciFiMapping`, which had dropped the plane tilt

#### Reconstruction and analysis

* Apply tesla units to both components of the MTC constant field in `ACTSReco`. `acts.Vector3(0.0, -1.2, 0.0 * u.T)` left the y component in ACTS natural units (about -4000 T), so every Kalman fit through the MTC used a field roughly 4000 times too strong.
* Correct the two-track vertex fit in `shipVertex`. The transverse residual model used `a[0] + a[3]*(a[2] - z0)` while the genfit states are extrapolated to `z = z0`, flipping the slope term's sign, mirroring the chi2 landscape about `a[2] = z0` and producing wrong-sign z-slope covariance terms. The stepwise extrapolation also mutated the reference returned by `getFittedState()` in place, so a track reused in a later pair carried a state left at a previous candidate vertex.
* Accumulate the fractional MC-truth votes in `Tracklet::link2MCTrack` as `double`. An `unordered_map<int, int>` truncated every `1./nTot` increment to 0, so the minimum-fraction threshold never fired and the function returned the last point's track ID rather than the dominant track.
* Fix `convertToACTS`: seed `gRandom` once before the event loop, where it was reseeded every event so strawtube digitisation drew an identical random sequence each time, and draw `t0` from `gRandom` instead of a fresh default-seeded `TRandom`; create the vertex-tree vectors empty so event 0 no longer carries a spurious all-zero vertex; encode the per-event vertex index in the barcode instead of a constant; and preserve the SND `SiliconTarget` per-track hit counts, which were cleared before the MTC block
* Open the input file read-only in the `shipStrawTracking` QA step, where it was opened for update and wrote a duplicate key cycle of the unmodified tree into the user's file. The dead `--method` option now warns, and the fitted-state handler reports the actual exception instead of mislabelling `ZeroDivisionError`/`KeyError` as a fitted-state problem.
* Treat `-n` as an event count in `ShipReco` (`min(entries, firstEvent + nEvents)`) rather than an end index, and move the per-event SBT/UBT/track decisions and the `nrtracks`/`nrSBT` fills out of the per-candidate loop in `ShipAna`, which double-filled them for multi-candidate events

#### Veto and decay vessel

* `veto` now registers the configured `sensitiveMed` instead of a hardcoded medium name; previously any other value resolved to a null `TGeoMedium`
* Repair the SBT veto decisions in `shipVeto`: for `mcParticle > 0` test whether the particle is absent from a digi, instead of excluding any digi with a differing contributor, which wrongly dropped mixed-contributor digis that do contain the particle; compare the straw-veto distance against `distmin` in `fiducialCheck`, where the computed distance was previously unused; seed `self.random` (now a `TRandom3`), the generator the class actually draws from, instead of `ROOT.gRandom`; and return the `SBT_decision` result from `SBT_plastic_decision`/`SBT_liquid_decision`, which discarded the tuple and returned `None`
* Match the fiducial-volume checks in `shipVeto` and `analysis_toolkit` on the `decay_medium` name prefix. The explicit volume list they used had also gone stale, still naming `decay_medium_block3` to `decay_medium_block5`.

#### Muon DIS and muon-shield studies

* Fix `makeMuonDIS` under ROOT ≥ 6.32, where `TClonesArray` item assignment raises and the script did not run at all: use `ConstructedAt(i)` plus copy-assign for the muon, DIS and soft-daughter vectors. Set the DIS cross section (event weight) in the muon vector before it is copied to the output, so entries no longer store the previous event's value, and track the converged proton and neutron cross sections separately so `update_file()` applies the one matching each entry's target flag instead of overwriting every entry with the last (neutron) value.
* Fix the muon-DIS ntuple makers: replace `TClonesArray` item assignment in `make_nTuple_SBT`, `make_nTuple_Tr` and `add_muonresponse`; write the final SBT-hit count into the SBT column (`-3`) rather than the UBT column (`-2`); and apply the missing `track_id == muon_` filter to the strawtube loop in `make_nTuple_Tr`, which in multi-muon events processed every muon's hits once per muon
* Replace the removed `TDirectory` attribute access (`file.DIS`, `file.cbmsim`) with item access throughout the `muonDIS` scripts
* Validate `--nDIS` immediately after argument parsing in `makeMuonDIS`. Zero divides by zero in the cross-section index calculation, and an odd value splits the proton and neutron DIS phases unequally at the `a == nDIS // 2` target switch.
* Fix a batch of muon-shield optimisation script and detector bugs: initialise `exitHadronAbsorber`'s `EMax`, `fUniqueID` and `fUseCaveCoordinates` in-class, where a garbage `EMax` could stop every track and a garbage flag selected the wrong geometry branch; pass the now-required `-g` geometry argument and split single-token option strings in `run_reco`; build the `hadd` file list as a string and wire the CLI run range and charm flag through to `compactify` in `compactingBackgroundProduction`; drop the per-branch `Fill()` that doubled entries in `muDIS_mergeFiles`; copy rather than `std::swap` the muon vector in `makeMuonEM`; correct `int(prod/10)` in `run_prod` and the run range in `runCharmHadProd`; assign the `origin()` result and open files before `Get()` in `ana_ShipMuon`; and fix the duplicated PDG 4232 in `extractNeutrinosAndUpdateWeight`
* Initialise loop-dependent variables before use in the muon-shield optimisation scripts. `ana_ShipMuon` now fails fast when no geofile is found, guards MC-track access on the track actually fetched, skips rare-event lines preceding the first record, and dispatches on the process type for mixed work lists; `runCharmHadProd` hoists the loop-invariant `orun` so `merge()` no longer depends on the last iteration having run; and `run_reco` tracks `(inputfile, geofile)` per job instead of reusing variables leaked from the launch loop, binds the `Popen` handle before the `None` check, and skips prefixes without a geofile when merging ntuples.
* Flush the last rare-event record in `ana_ShipMuon.makeNicePrintout`. A record was appended only when the next header was parsed, so the final record of every input file was dropped from the printed table and from the weighted muon rates.
* Close the event files opened by `ana_ShipMuon.eventsWithStrawPoints` and `eventsWithEntryPoints`
* Replace the untyped setup dictionaries in `study_muMSC.py` and `study_GammaConv.py` with a `NamedTuple` per script, so the material string no longer shares a type with the numeric thickness and momentum. Values are unchanged.

#### Macros and simulation driver

* Fail with a clear error when an explicit `--inputFile` matches no files. The empty result still disabled the default-input fallback, and `ut.checkFileExists` accepts an empty list, so setup proceeded with no input at all.
* Fix `run_simScript` argument handling: `-f none` set `inputFile` to `None` and then iterated it (`TypeError`); `--SusyBench` lacked `type=int`, so any supplied value indexed int-keyed dictionaries as a string; and three error paths (missing muon-DIS or ntuple input, cosmics init failure) exited with status 0, reporting success to batch systems
* Fix macro import-time crashes and stale API calls: `mergeMbias` referenced the nonexistent `hadronAbsorber.length` at import and drew a stale loop variable into every pad; `dumpEvent` called the nonexistent `Config.loadpy`; `getInteractionAndRadiationLength` now calls the free `shipgen::MeanMaterialBudget` with a 10-element parameter array instead of the removed `GenieGenerator` member; and `run_ACTSTracking` joins its output path with a separator and takes an integer `--nEvents`
* Fix `eventDisplay`, `makeCascade`, `makeDecay` and `runPythia8`: `-i/--HiddenParticleID` takes `type=int`, and the HNL end-vertex daughter search uses a found flag so the last MC track is not silently used; `makeCascade`'s interpolation-anchor update is dedented out of the inner gap-fill loop so the anchor advances; `makeDecay` opens the EOS histogram fallback through the `$EOSSHIP` prefix and fixes a printf placeholder passed to `print()`; and the `runPythia8` analysis functions guard against empty histograms so the non-Drell-Yan modes do not divide by zero
* Advance the pad counter for empty species in `mergeMbias.TplotP`. An empty first species made the next species draw over the previous pad and left the last pad blank on both the P and >P canvases.
* Open `makeDecay` input paths directly rather than routing any path containing the substring `eos` through XRootD; ROOT resolves `/eos` paths itself through FUSE or XRootD
* Accept an explicit `-A` without `--target-composition` in `heavyFlavourScaling.derive_cross_sections`, where calls such as `derive_cross_sections(A=181)` were rejected, and omit the target label from the printed summary when `-A` overrides the preset, so a stale preset name no longer appears beside the overriding value

#### Python helpers and type checking

* Harden miscellaneous Python helpers: `global_variables.__getattr__` raises `AttributeError` for missing attributes instead of returning `None`, which also made `hasattr` always true and masked typos; `saveBasicParameters` uses `Config` in the string branch, where it built an `AttrDict` and then called `dumps_json`, which only `Config` provides, and guards the `FAIRROOT_HASH` environment lookup; `shipDet_conf` applies the missing `* u.cm` to `snd_nuTauTT_TTY`; `TrackExtrapolateTool` honours its documented None-on-failure contract and guards against division by `pz == 0`; `analysis_toolkit` always defines `veto_geo`, guards the empty-average NaN and aligns the fiducial threshold with its 100 cm docstring; and `eminem_importer` applies the column unit when an offset is given without an offset unit
* Harden the ROOT and histogram-comparison helpers: `rootUtils.checkFileExists` now classifies tree and ntuple files correctly, closes the files it opens and exits non-zero on a genuine type mismatch; `bookProf` reuses an existing profile instead of resetting and discarding it; `readHists` no longer leaks its file; `checkMagFields` tests `InheritsFrom('TH3')` rather than `ClassName() == 'TH3F'`, so the projections are actually made because `bookHist` creates `TH3D`, and iterates a snapshot instead of mutating the histogram dictionary while looping over it; and `compare_histograms` compares bin contents and errors instead of `TH1::IsEqual`, which compares `TObject` addresses and so always reported identical histograms as different, and propagates a non-zero exit
* Correct type annotations and ROOT stubs flagged by `pyrefly`: the smeared-hit helpers' `digiHit`/`detID` are ints, the vertex-fit chi2 returns a float and `z0` is a float z coordinate in cm; the histogram dictionary holds `TH1`/`TH2` subtypes and the run database holds both string and int lists, and `compactify`'s charm flag is passed as `bool`; `generate_file` requires the parsed `args` and passes `header`/`index` to `to_csv` as bools; and the stubs gain the `shipgen` namespace with `MeanMaterialBudget` plus the `SetDesign`, `SetLastDiskDiameter` and `SetShieldingReferenceLength` setters on `ShipTargetStation`

### Removed

* Remove the unreachable proton-PID downgrade (`2212` to `+-211`) and the hardcoded `pidProton` flag from `shipVertex` and `ShipReco`, together with the divergent unconditional copy of the same rule in `ShipAna.RedoVertexing`. Every track in `FitTracks` is fitted under the muon hypothesis, so the branch could never fire.

## 26.07 - 2026-07-21

### Added

* Add option to split kaons and pions right before they decay, to increase the number of muons
* Added TRY_2026 MS version.
* Make particle gun polar angle configurable via `--thetaMin`/`--thetaMax`
* Add `run_tracking_scan.py` to sweep the tracking benchmark over angle and multiplicity grids
* Add charge-ID efficiency metric to the tracking benchmark
* Add iron material definition and simplified SiTarget digitization in the MTC, with strawtubes gating in the reconstruction flow

### Changed

* Flatten field-map storage and make the field evaluator reentrant

### Fixed

* Fix pot branch in Decay tree from makeDecay
* Fix check of existing particle pdg in makeCascade
* Restore `tPythia6Generator` instantiation from Python — broken since 26.02 by the `SHiP::Generator` base-class refactor leaving the file-based `Init` overloads pure virtual without a stub override (#1272)
* Fix call to next Pythia event generation
* Eliminate redundant hadron absorber field map
* Fix Magnet MS5 and MS6 to store new SND conceptual design
* Fix a batch of generator bugs: null-pointer dereferences and vertex fallback, mother/vertex/energy bookkeeping, RNG-selection and engine member initialisation, charm interaction-point sampling in geometry-coordinates mode, and assorted low-severity issues
* Plug `HNLPythia8Generator` memory leaks
* Fix scintillator tile hit processing
* Exclude clone tracks from tracking metrics and guard the scan sort, and improve error handling in the tracking scan
* Skip RMSE fill when there are no matched extrapolations
* Correct MC-track checkbox state and truth/fit pairing in the event display
* Give `shipVertex` `VertexError` a uniform 3-tuple return
* Don't crash on unreadable ROOT files where a skip was intended
* Match `run_simScript` output `TFile` by full path
* Correct return types in `compute_total_br` and `compute_max_total_br`

### Removed

* Remove unused legacy `Pythia6Generator` (custom text-format event-record reader from 2008, zero callsites anywhere in the tree). `tPythia6Generator` is unaffected.

## 26.06 - 2026-06-18

### Added

* Add experimental script to import Muons and Matter pkl files
* Added GenieOption to read simulations with the GENIE Geometry Driver (i.e. gevgen_fnal)
* Add `TTreeGenerator` to read events from ROOT TTrees (including the converted M&M ntuples)
* Add `--ttree` option to `run_simScript.py` for ROOT TTree input
* Add `--target_composition` option to `makeDecay`, defaulting to Tungsten and mirroring the `makeCascade.py` flag
* Add `--validation` flag to `run_simScript.py` and `ShipReco.py` that prints generator, output, pattern-recognition, and fit counters
* Add `--remote-input` flag to `run_simScript.py` for direct `root://…` input without local download
* Add `--reproducible` mode and explicit, reusable run IDs in `run_simScript.py` / `run_fixedTarget.py`, with consistent metadata written into output headers
* Add pixi environment (`pixi.toml`) and pixi-based CI build workflow as the new primary build path
* Add CI sim-chain tasks driven by pixi
* Add CI workflow to build and publish pixi-based container images on release
* Add REUSE compliance badge to README
* Add pixi installation instructions to README

### Changed

* Change A scaling in makeDecay
* Rewrite README to be pixi-first
* Derive project version from git tags via `git describe` instead of hardcoded `0.0.0`
* Migrate CI to shared `ShipSoft/.github` reusable workflows

### Fixed

* Validate `-A` choice for `--DarkPhoton` runs; previously silently misconfigured (#1166)
* Always allocate `validation_stats` dict and fix `GetHitID` typo in `shipDigiReco`
* Harden generator input handling: fail-fast on missing files, trees, branches, and out-of-range start events, and switch to `TFile::Open` for remote-input compatibility
* Prevent MuonBack post-processing double-free of output `TFile` at interpreter shutdown (#1226)
* Null-init `MuonBackGenerator` pointers and drop dead `CloseFile` path
* Keep `BranchList` `TObjStrings` alive under ROOT 6.40 PyROOT ownership changes
* Load `libEGPythia6` in `shipRoot_conf`
* Remove unnecessary `libG4clhep` loads
* Chain `Initialize` through immediate parent in `exitHadronAbsorber`
* Address real bugs surfaced by `pyrefly` static type-checking
* Remove throwing static initializers
* Initialise variables before conditional branches
* Replace `atof`/`atoi` with `std::stod`/`std::stoi` for proper error handling
* Replace floating-point loop counters with integers
* Use `size_t` for `ShipMuonShield` corner-index loop
* Use `git rev-parse` in `retrieveGitTags` for Python 3 compatibility
* Correct DOI badge link in README
* Fix help-message text in `makeDecay`

### Removed

* Drop unused HepMC dependency
* Retire aliBuild-driven `build-run.yml`; replaced by `pixi-build.yml`

## 26.05 - 2026-05-25

### Added

* Added ParticleGunGenerator #1183
* Add time window event overlay script (`macro/make_time_window.py`) for constructing realistic pileup from MC truth events
* Add `SetStartT` and `GetEventID` accessors to `ShipMCTrack`
* Add beam smearing and painting support to `DPPythia8Generator`

### Changed

* Update default spectrometer field map to 2025 MgB2 map (`2025_02_12_SHiP_SpectrometerField_ECN3_MgB2.root`)
* Replace incorrectly oriented spectrometer field maps with corrected versions (2026_05_07)

### Fixed

* Import EGPythia6 library from basiclibs in makeMuonDIS
* Remove deprecated attribute syntax in the GST TTree copy within GENIE run_simScript option
* Keep FixedTargetGenerator retrying if Pythia fails to generate an event, until a max number of retries is reached
* Recompute the two-track DOCA at the chi^2-optimal vertex (`HNLPosFit`) instead of the iterative geometric one. The geometric DOCA was evaluated with tangent-line linearisations at the geometric iteration's converged z and overestimated the line-to-line distance wherever Migrad shifted the vertex; re-extrapolating the genfit states the small residual dz to `HNLPosFit.Z()` recovers a substantial fraction of signal at the standard DOCA preselection cut on HNL signal MC.
* Anchor `Chamber1.z` to the decay vessel geometry so the HNL minimum decay length and the muon-DIS start position track the upstream end of the decay vessel; the legacy formula in `geometry_config.py` left both ~1.8 m too far downstream after the March 2025 coordinate-system change, reducing HNL generation acceptance by about 3.6 % of the decay vessel volume.
* Work around ROOT 6.40 GIL bug that crashes on `TH1::Fit()` warnings by guarding with `GetEntries() > 0`
* Prevent double-delete segfaults with ROOT 6.40 PyROOT ownership changes by transferring ownership to C++ for objects managed by FairRoot, genfit, and Geant4
* Guard meson-production chain export for proton-bremsstrahlung mode in `DPPythia8Generator`, fixing duplicated dark photon and spurious Pythia system entry
* Support both old (2018) and new MuonBack production files by detecting `PlaneHAPoint` branch and setting correct z-offset (#1181)
* Guard vertex fit against unconverged Migrad and failed HESSE to prevent unreliable vertex positions
* Restore chi2 assignment in vertex fit TMinuit callback (`f.value` instead of local rebind)
* Keep ROOT streamers (`+` LinkDef flag) for `MTCDetector` and `strawtubes`, needed for dynamic downcasting via `run.GetListOfModules()`
* Remove unused ROOT streamers from other detector classes
* Check if `inputfile` is a list or single string in `run_simScript.py`
* Show full path format in `--field_map` help text
* Make sumw cache unique per file and fail fast on unknown Point class in time window overlay script

### Removed

* Remove duplicate `makeMuonDIS.py` from `muonShieldOptimization/` (canonical version is in `muonDIS/`)
* Remove incorrectly oriented field maps added in 26.04

## 26.04 - 2026-04-30

### Added

* Add angular acceptance cut in HNL and DP generators to skip events outside the decay vessel
* Add FileSummary to run_fixedTarget.py to save all the options for reference (#1140)
* Add new 2026_04_01_SHiP_MainSpectrometerField_V13.root fieldmap
* Add GenFit unbiased hit residuals and pulls to tracking benchmark
* Add type stubs for ROOT, XRootD, acts, and genfit
* Add CI workflow to publish plots to GitHub Pages and embed in PR comments

### Changed

* Make artificial retina the baseline option for pattern recognition
* `nrOfRetries()` in HNL and DP generators now counts only production failures; geometric acceptance rejections are tracked separately via `nrOfGeoRejections()`
* Read vessel end dimensions from veto YAML config instead of hardcoding in `geometry_config.py`
* Replace uproot with PyROOT in compare_histograms

### Fixed

* Add missing SetPaintRadius method and proper beam smearing in DPPythia8Generator class.
* Fix vertex finding for upstream vertices by using stepwise extrapolation
* Derive track fit seed from pattern recognition and first hit position instead of hard-coded coordinate (#763)
* Replace obsolete elliptical acceptance cut with rectangular acceptance in track pattern recognition
* Fix CI build warnings: add missing `override` specifiers, fix `Print()` and `Init()` virtual hiding, remove unused `FairShipFields` LinkDef entry
* Remove no-effect statements (unused object creation, bare index accesses) from Python scripts
* Determine track charge from pattern recognition slope bending and fit both charge hypotheses
* Skip inconsistent track hypothesis after fit
* Improve track fitting loop robustness and add convergence check
* Replace `from ROOT import` with namespace-qualified access
* Update references to removed muon shield configurations

### Removed

* Remove fake pattern recognition fallback

## 26.03 - 2026-03-31

### Added

* Tracking performance benchmark for straw tube spectrometer (`python/tracking_benchmark.py`, `macro/run_tracking_benchmark.py`): measures efficiency, clone rate, ghost rate, and momentum/position/angular resolution using particle gun events with template matching pattern recognition
* Add Findgenfit2.cmake module to support both upstream GenFit and the fork
* New warm MS option TRY_2025 (Stellatryon v.2) and its field map
* Add GENIE configs for Pythia8 instead of Pythia6 (#1054)
* Add `SHiP::DetectorPoint` base class with EventID for all detector points (#1059, #1075)
* Add file glob and `nEvents=-1` support to `run_simScript.py` input files (#1041)
* Store coordinates of MTC hits (#1026)

### Changed

* Implement `SHiP::Detector` base class; veto detector now uses doubles (#1079)
* Migrate SND detectors (MTCDetector, SiliconTarget, Target, TargetTracker) and exitHadronAbsorber to `SHiP::Detector` base class
* Rename `ShipHit` to `SHiP::DetectorHit` and clean up subclass hierarchy
* Extract duplicated `InitMedium` into `ShipGeo::InitMedium` free function
* Make `SHiP::Generator` base class for all generators (#1047); change `const char*` to `optional<string>` (#1053)
* Input file reading uses TChain; `run_simScript.py` accepts list of files (#1027)
* Make MTC scintillating tile size configurable; change default field (-1.2 T to -1.7 T) and tile size (1 cm to 5 cm) (#1091)
* Remove setting of FairMC links (#1109)
* Change passive SiliconTarget material from tungstenalloySND to pure tungsten
* Change naming convention for simulation files to `{sim,geo,params}_{uuid4}.root`, with optional `--tag` parameter
* Change ShipMuonShield to accept new magnet configuration: no fixed number of magnets and variable z-gap between them
* Disable magnetic field in the MS and remove field map upload in `run_fixedTarget.py`
* Update `run_fixedTarget` to save tracks for hits in post-target sensitive plane
* Change function SND in `shipDet_conf.py`
* UseGeneralProcess only set to false when cross-sections need changing
* `makeGenieEvents`: automatically set GXMLPATH to genie_config folder; remove `--nudet` option
* Only get evtNo in ShipStack if there are tracks (#1051)
* Turn warning to debug in MuonBackGenerator (#1036)
* Bump minimum ROOT to 6.36, CMake to 3.20, C++ standard to C++20
* Remove outdated dependency version gates for Pythia8 < 8.300, ROOT < 6.32, and old Geant4VMC
* Modernise C++: use C++20 features (`map::contains`, `ranges`, structured bindings), `std::span`, nullptr, override, `= delete`
* Expand ruff lint rules and fix Python code quality issues; replace bare `except:` with specific exception types

### Fixed

* Fix pattern recognition producing far fewer tracks than expected after geometry change from 2 planes to 1 plane per view (#580)
* Fix `StrawDecode` Python indexing: change return type from `std::tuple` to `std::array` so cppyy maps `operator[]` to `__getitem__`
* Fix EventDisplay "Branch not found" errors for MC point branches after `std::vector` migration (#1126)
* Fix EventDisplay errors for nonexistent MC point branches (#900)
* Fix EventDisplay initialisation order for FairRunAna/FairEventManager
* Fix EventDisplay handling of reco files using native `AddFriend`
* Fix GenFit 02-03-00 compatibility: replace removed `genfit::BellField` with `ShipBellField`; explicitly parse genfit2 headers for 26.03 stack
* Fix generator Python bindings by removing `//!` directives from public method declarations
* Fix `MuonBackGenerator` off-by-one at last event; gracefully stop via `gMC->StopRun()` instead of FairRoot's `exit(0)`
* Fix `MuonBackGenerator` to support both TClonesArray and std::vector input formats
* Fix duplicate `SHiP::Detector<vetoPoint>` rootmap entry warning
* Fix TStreamerInfo warnings for `SHiP::Detector` instantiations, generators, and ISTLPointContainer
* Fix uninitialised `fDetPoints` pointer in `SHiP::Detector` base class
* Fix NaN mass/energy for photons in ShipMCTrack due to floating-point rounding (#384)
* Move TimeDetHit v_drift and par[] to static constexpr, saving 40 bytes per serialised hit (#685)
* Fix digitisation crash when optional detector branches are missing (#738)
* Fix splitcalHit dropping MC point arrival time in digitisation (#925)
* Fix argparse -f/subparser conflict in run_simScript.py (#1044)
* Fix duplicated events in digitisation output (#1028)
* Fix file-filtering logic to support STL branches
* Fix `SetPhiRandom` to `SetPhiRandomize` in run_simScript.py
* Clamp random seed to PYTHIA8's maximum allowed value (900000000)
* Set correct trackIDs for exitHadronAbsorber class
* Disable multi-threading explicitly, as it is not supported in FairShip
* Fix pickle serialisation file modes in ShipGeoConfig (text to binary)
* Fix type annotations for physics quantities from int to float
* Fix null dereferences in ShipFieldMaker, FairShipFields, and FixedTargetGenerator
* Fix uninitialised members in vetoHit, strawtubesHit, ShipMuonShield; change flag from Float_t to Bool_t
* Fix off-by-one in FixedTargetGenerator target node access
* Fix `errorSummary`/`reportError` logging issues in rootUtils
* Fix closure variable binding bug in event display toggle callbacks
* Fix unclosed file handles in readDecayTable, pythia8_conf, and pythia8darkphoton_conf
* Fix mutable default arguments in `rootUtils.readHists()` and `geomGeant4.printWeightsandFields()`

### Removed

* Remove g4Ex scripts
* Remove old (CDR) target configuration; Jun25 is now the only supported target
* Remove unused ShipStyle, run_simEcal.py, and flux_map.py
* Remove unused functions and dead code from rootUtils
* Remove unused rootUtils imports from `dumpEvent.py` and `extractMuonsAndUpdateWeight.py`
* Remove TDirectory pythonisation backport (now provided by ROOT >= 6.32)
* Remove unused legacy ShipGeo.py and create_field_perturbation.py
* Remove SND@LHC leftover code from event display (#900)
* New_HA_Design and warm_opt muon shield configurations no longer supported

## 25.12 - 2025-12-22

### Added

#### Physics and Simulation

* Add EvtGenDecayer for decaying J/psi (and other particles in future) when specifying the --EvtGenDecayer option
* **Corrections in MuonDIS simulation**
  The DIS interactions are now time-shifted to be consistent with the original incoming muon. Additionally, tracks from soft interactions of the original muon along with the muon's veto response are preserved (in muonDis.root) and included up to the DIS interaction point. To be noted that the muon veto points are manually added using add_muonresponse.py, which modifies the simulation file. This replaces the old method of "backward-travelling muon" to generate the incoming muon's veto response. All MuonDIS simulation scripts have been updated and consolidated within FairShip/muonDIS, ensuring consistency for new productions.
* Added a custom CrossSection branch to the simulation file to save the DIS cross sections from muonDIS.
* **Unified beam smearing implementation across all generators**
  - Updated `HNLPythia8Generator` to use consistent Gaussian beam smearing and circular beam painting, replacing the previous uniform square implementation
  - Added beam smearing and painting support to `FixedTargetGenerator`
  - All generators (`MuonBackGenerator`, `HNLPythia8Generator`, `FixedTargetGenerator`) now use the same beam smearing algorithm: Gaussian smearing with `--SmearBeam` parameter and uniform circular painting with `--PaintRadius` parameter
  - The `--SmearBeam` and `--PaintBeam` command-line options in `run_simScript.py` now apply to all generators, not just muon background simulation
  - Implemented shared `BeamSmearingUtils` utility using modern C++17 features (std::pair return and structured bindings) to eliminate code duplication
* Big update of genie generation scripts `macro/makeGenieEvents.py` and `python/genie_interface.py`:
  - Universal choice of neutrino flavor to simulate
  - Handy way to enable/disable charm and tau decays of the products
  - Rewriting the code with modern pythonic style preserving backward compatibility
* Adding new keys specifically for genie regime in `macro/run_simScript.py` and copying `gst` TTree from the genie input file to the output file of the `macro/run_simScript.py`:
  - Adjust the z range where to simulate the neutrino interactions via `--z_start_nu` and `--z_end_nu` keys
  - Replacing the `--Genie` key with `Genie` as a subparser
  - Copying `gst` TTree is similar to `sndsw`
* Add support for Pythia 8.3xx. 8.2xx is still supported via preprocessor macros for the time being.
* Support using TPythia6 provided by ROOTEGPythia6 for ROOT ≥ 6.32

#### SND Detector System

* Folder ```SND``` is added for new versions of SND integrated to the Muon Shield
* First version of ```MTC``` (```SND/MTC```) is introduced. Scint part is fully implemented, the Sci-Fi part is implemented in simplified version. Geometrical parameters of ```MTC``` are stored in ```geometry/MTC_config.yaml``` file
* Added fibre structure for MTC and digitization. Fibre <-> SiPM mapping is done in ```SND/MTC/MTCDetector.cxx```, can be extracted and tested in ```python/SciFiMapping.py```, that is subsequently used in ```python/shipDigiReco.py```
* Add visualization methods to SciFiMapping.py to visualize Sci-Fi in MTC, including draw_channel(), draw_channel_XY(), and draw_combined_scifi_views()
* First version of SND/SiliconTarget, this layout for this iteration consists of 120 3.5mm W planes with pairs of silicon planes placed 1mm from the surface of the tungsten. As a temporary solution, the detector is placed within the second last magnet of the muon shield. Configuration of detector in simScript is coupled to the SND_design == 2 along with the MTC.
* SND/EmulsionTarget folder, with the Target and TargetTracker classes from nutaudet
* New key for ```macro/run_simScript.py``` for choosing SND options is added: ```--SND_design```
* Support for multiple SND designs in simulation setup
  - The `--SND_design` option in `macro/run_simScript.py` now accepts multiple values and an 'all' option to enable all available SND designs.
  - The geometry configuration and detector setup (`geometry/geometry_config.py`, `python/shipDet_conf.py`) have been updated to instantiate all requested SND detectors.
  - This enables running with multiple SND subdetectors simultaneously and is future-proof for additional SND designs.
* Added the hole for SND in the Muon Shield, that is created automatically if SND key is enabled (works so far for SND_design == 2)

#### Geometry and Target Station

* Add June 2025 target configuration
* Geometry: Make the tungsten target the default (Jun25 config)
* Definition of Pressured Helium for the target, two version 200 Celsius degree and 90 Celsius degree.
* Implement vacuum in target facility
* Implement target helium vessel
* Enclose target in steel (316L) cylinder
* Add option for an additional sensitive plane around the target in run_fixedTarget
* Implement proximity shielding design from 26/06/2025 by G. Humphreys
* Added new warm muon shield `warm_opt` in geometry_config
* Added new parameters to muon shield to support configurations from current optimisation campaign
* Geometry_config.py: Added MS design `New_HA_Design` based on the MS `warm_opt` with new version of HA
* Add (optional) MgB2 field map

#### Data Classes and I/O

* **Data classes now support ROOT RNtuple I/O**
  All FairShip data classes (Hits, Points, Tracks, Particles) have been refactored for ROOT RNtuple compatibility. Changes include: public copy constructors, const-correct getter methods, replacement of TVector3 storage with std::array, and complete refactoring of ShipParticle to remove TParticle inheritance. Comprehensive RNtuple I/O tests verify all 20 data classes can be written to and read from RNtuple format.
* Add RNtuple conversion and inspection utilities (`macro/convertTreeToRNTuple.py`, `macro/inspect_tree_branches.py`) for testing and validation. Note that FairRoot I/O currently uses TClonesArray which is not supported by RNtuple.
* Add EventId and TrackID for MCTrack and HAPoint #944
* **Add ISTLPointContainer interface for STL-based detector track index updating**
  Introduces ISTLPointContainer interface enabling polymorphic track index updating for detectors using std::vector storage. ShipStack now automatically detects and handles both STL-based and TClonesArray-based detectors, ensuring MC points maintain correct track references after track filtering. Also adds missing parameterised constructors to simpleTarget and exitHadronAbsorber.

#### Tools and Utilities

* Add dedicated --print-fields and --check-overlaps flags to run_simScript.py to use these debug tools.
* Add experimental script to compare histograms
* Add experimental script to check overlaps quickly
* Add CI job to run fixed target simulation (run_fixedTarget.py)
* Added event_inspector class to experimental analysis_toolkit to streamline usage of helper functions; Added dump_event() as a start.
* ShipBFieldMap: Added LOG info and fatal
* Add backport for new TFile/TDirectory `__get_item__` pythonisation

#### Detector Improvements

* Add access to decoded numbers (stations, views etc.) of strawtubes hits
* Add enough straws to cover aperture entirely
* Add SST frame option (4 = Aluminium, 10 = steel [default])
* Add z-offset to FixedTargetGenerator
* Add missing --FixedTarget option to run_simScript.py

#### Reconstruction

* Added initial implementation for ACTS based track reconstruction. This iteration includes independent tracking geometries for SiliconTarget, MTC, and Strawtubes.

### Changed

#### Data Structure Modernization

* **Migrate detector MC point storage from TClonesArray to std::vector**
  Ten detector classes now use `std::vector<PointType>` instead of `TClonesArray` for storing MC simulation points. This modernises the codebase with standard C++ containers, improves type safety, and leverages `FairRootManager::RegisterAny()` for ROOT I/O. Affected detectors: TimeDet, UpstreamTagger, strawtubes, splitcal, veto, Target, TargetTracker, SiliconTarget, MTCDetector, and simpleTarget.
* **Migrate ShipStack MC track storage from TClonesArray to std::vector**
  ShipStack now uses `std::vector<ShipMCTrack>` instead of `TClonesArray` for storing MC tracks written to output. This completes the migration of MC data storage to modern C++ containers and enables `RegisterAny()` for MCTrack I/O. Includes bounds checking in ShipAna.py for all MCTrack vector accesses to handle the stricter indexing behaviour of std::vector compared to TClonesArray.
* Migrate Tracklet container in shipDigiReco from TClonesArray to std::vector
* Complete migration from TClonesArrays to STL vectors for all detectors (timeDetector, muonDetector, vetoHitOnTrack, strawtubes, splitcal)
* Modernise data classes by removing obsolete BOOST serialisation (Tracklet, vetoHitOnTrack, ShipHit, TrackInfo)
  - Replace BOOST serialisation with native ROOT 6 serialisation
  - Modernise Tracklet constructor to accept `std::vector<unsigned int>` indices
  - Update vetoHitOnTrack to use parameterised constructor in Python code
  - Add const correctness to TrackInfo accessor methods
  - Update Python code in shipDigiReco.py to use modern constructors
  - Bump ClassDef versions to 2 for schema evolution
  - Add TrackInfo to RNTuple I/O test suite

#### Physics and Simulation

* Change GEANT4 Physics list from QGSP_BERT_HP_PEN to FTFP_BERT_HP_EMZ following GEANT4 team recommendation and studies by Hanae Tilquin presented at Nov. 2025 collaboration meeting and following software meetings.
* J/psi are no longer decayed using Geant4 when using the --EvtGenDecayer option

#### Target Station Geometry

* **Target station geometry updated with nested volume approach**
  Implemented tantalum cladding (1.5mm) around tungsten target layers using nested volumes instead of separate shell and disc volumes. This reduces geometry complexity from 4N to 2N volumes per N layers, eliminates overlaps between layers, and improves GEANT4 navigation efficiency. Updated vessel dimensions (inner diameter semantics, 62mm lid distance) and steel enclosure thickness (66.9mm) to match BDF Fluka model. Tantalum density updated to 16.7 g/cm³.

#### Digitisation Framework

* Refactor strawtubes digitisation to use dedicated detector class
  - Created `strawtubesDetector` class inheriting from `BaseDetector`
  - Moved digitisation logic from `ShipDigiReco` to `detectors/strawtubesDetector.py`
  - Updated naming from "Strawtubes" to "strawtubes" for consistency
  - Changed branch name from "Digi_StrawtubesHits" to "Digi_strawtubesHits"
* Complete refactoring of all digitisation to use BaseDetector pattern (MTC, muon, time, SBT, UpstreamTagger, strawtubes, splitcal)
* Make BaseDetector an abstract base class to enforce interface contract
* Remove TClonesArray support from digitisation framework. BaseDetector now exclusively uses std::vector, removing branchType parameter
* Integrate splitcal cluster reconstruction into splitcalDetector class
* Use STL vectors for SST digitisation
* Use STL vectors for SBT digitisation
* Use maximum splitting (99) for vector branches instead of no splitting (-1)
* Make TTree branch split level configurable in BaseDetector, set splitLevel=1 for MTC
* Store channel coordinates in the digi containers to avoid reading geofile

#### Geometry Configuration System

* Replace ConfigRegistry with function-based geometry configuration API. Use `geometry_config.create_config(**params)` instead of `ConfigRegistry.loadpy()`
* Move `geometry_config.py` from `geometry/` to `python/` directory and update all imports from `from geometry import geometry_config` to `import geometry_config`
* Configuration storage modernized from pickle to JSON
  - Geometry configurations are now saved as JSON strings (using `std::string`) instead of pickled Python objects in ROOT files
  - Automatic format detection: new code reads both JSON (new format) and pickle (legacy format) files without user intervention
* Define target configuration in yaml
* Move SST geometry parameters to yaml
* Change coordinate system to z_0 := start of target
* Event Display: Don't try to recreate geometry config

#### Muon Shield and Field Maps

* Setting up the Muon shield geometry by ROOT files is completely replaced with the temporary solution of dict in the `geometry/geometry_config.py`.
* Set up of the shield name is now done using the `--shieldName` flag instead of `--scName`.
* shipDet_conf behaviour no longer depends on the muon shield version.
* `fWithConstShieldField` Defined as input flag for MS design in `geometry_config.py`
* MS design have B field as parameter
* Changed the parametrization of the field in `ShipMuonShield.cxx`
* Make the warm muon shield with new hadron absorber the default option
* Insert Proximity shield in the geometry
* Removed old stuff legacy in `shipMuonShield.cxx` (like LE and fFloor)
* Allow specifying spectrometer field map

#### Detector Geometry Updates

* Rewrite UpstreamTaggerHit for simplified scoring plane detector, remove RPC-specific code (#701, #354, #355)
* Change of UBT geometry, remove implementation of RPC and setting a new scoring plane of 4×6 m
* UBT box dimensions (BoxX, BoxY, BoxZ) are now configurable via geometry_config.py instead of hardcoded
* Make SplitCal the default calorimeter
* Resize SplitCal to 4×6 m²
* Update tracker station z positions, fix UBT, TimeDet & SplitCal position (s. integration layout EDMS 3287817 v1)
* Obtain tauMuDet z position from muonshield position and length, instead of chamber trackers
* Update spectrometer yoke pit size according to EDMS no. 3309666
* Change separate constructions of tracker stations 1/2 and 3/4 to being identical
* Update strawtubes class

#### Strawtubes and SST

* strawtubes detID is now 7-digit! (without plane number)
* Change strawtubes detID decode function to tuple output
* Change max x of stereo hits to match straw length
* Get rid of straw diameter dependency in scale factor
* Change SST gas mixture to Ar/CO2 80%/20% at 1 bar

#### SND and MTC

* Rename MtcDetPoint and MtcDetHit classes to MTCDetPoint and MTCDetHit for consistency with detector naming conventions
* Change the logic of SiPM channel encoding in MTC. Now the number of SiPM is 1 and has a number of channels that fits the width of the plane. If the number of channels exceeds 1000, iterating a SiPM digit to 1 and distributing channels among new number of SiPMs.
* Set default parameters of MTC to 60x60 cm^2 and 4 aggregated channels according to Sep 2025 CM.
* Placement of SiliconTarget has been shifted by 10 cm to bring the final layer to within 10 cm of the MTC.
* Change EmulsionTarget detID decode function to tuple output

#### Generators

* Improve FixedTargetGenerator geometry handling
  - Replace fragile hardcoded TGeo navigation paths with geometry constants from `ship_geo.target`
  - Add `SetTargetCoordinates()` method to accept geometry-based start/end z-coordinates from `run_simScript.py`
  - Use robust `ship_geo.target.z0` and `ship_geo.target.length` instead of brittle `"cave_1/target_vacuum_box_1/TargetArea_1/HeVolume_1"` path
  - Maintain backward compatibility with legacy TGeo navigation as fallback
* Improve Pythia8Generator geometry handling
  - Apply same geometry robustness improvements as FixedTargetGenerator
  - Replace fragile `"volTarget_1"` TGeo navigation with geometry constants from `ship_geo.target`
  - Add `SetTargetCoordinates()` method for robust geometry-based target configuration
  - Maintain backward compatibility with legacy TGeo navigation as fallback
* Particle Gun has been updated: now user can set the coordinates of the PG via keys --V{x,y,z} and use --D{x,y} to uniformly smear the signal in a given x and y range

#### Reconstruction

* Assume all tracks are muons during track fit (avoid using MC truth)
* Reverse nmeas > 0 check to make sure 𝜒² is defined

#### Data Classes

* Use value storage for both hits and clusters instead of pointer storage (splitcal)
* Replace TVector3 with std::array and hit pointers with indices in splitcalCluster for RNtuple compatibility
* Replace splitcalPoint* constructor with vector-based constructor
* Move energy weights from Hit to Cluster, eliminating internal vectors (splitcal)
* Move MeanMaterialBudget to standalone function to reduce duplication and allow proper attribution of code to ALICE

#### Build System and Dependencies

* Use git-lfs to track ROOT files
* Allow using standalone TPythia for use with ROOT 6.32+
* FairShip is now licensed under LGPLv3+

#### Code Quality and Maintenance

* Consolidate basiclibs module into eventDisplay.py as it was only used by that single script
* Don't special case EOS paths (fix #566)
* run_simScript.py: use options directly internally instead of using intermediate variables
* makeCascade: Added new default target, moved to argparse
* The decorators from decorators.py now need to be applied explicitly using the new `apply_decorators` function.
* The --debug flag to run_simScript.py now controls the severity that FairLogger logs.

### Fixed

#### Geometry

* Changes to g4config.in to ensure it works with newer versions of GEANT4
* Fix mismatch dimension cavern ECN3 TCC8
* Fix typo of "vacuums" for strawtubes medium
* Ensure the web viewer is disabled when checking for geometry overlaps (workaround for https://github.com/root-project/root/issues/18881)
* Fix: Field direction of first magnet section 2 was wrong
* Fix: How the cavern is translated in z direction
* Fix: Preliminary fix of the length of the Target (to be refine)
* Fix splitcal strip dimensions and number of modules
* Fix: MTC geometry overlap

#### Simulation and Generators

* Fix FixedTargetGenerator to ensure it works with newer versions of Pythia
* Don't assume anything about the target substructure (FixedTargetGenerator)
* Fix crash in run_simScript.py
* Fix crash caused by decorators.py
* Fix missing decays of J/psi by using EvtGenDecayer
* Fix: hard cast bug in genie generator: after replacing old C-style cast histogram variable got nullptr value which afterwards caused segmentation fault
* Fix beam smearing: replace incorrect Gaussian radius with proper 2D Gaussian sampling. Ensures physical consistency; radius now follows Rayleigh distribution as expected.
* Fix EvtCalc crash due to string formatting

#### MTC and SND

* Correct extraction of SiPM channel positions in MTC
* Fix refactoring issue that broke MTC digitization
* Fix the condition in the sipm channel <-> fiber mapping that stopped looping over channels because of the distance between a fiber and a channel. Setting a flexible condition that depends on the aggregated channel size.
* Add flags for `python/ScifiMapping.py`
* Fixed SiliconTarget detector identifier.
* Fix the wrong methods in SND/MTC/MTCDetPoint.cxx to extract layer_id and layer_type for the MCPoint.
* Use GetLayerType instead of GetStationType in MTCDetector

#### Muon Shield and Field

* The fieldmap offset was calibrated with the old version of MS (ShieldUtils.py)
* Changing code to be more pythonic, adding new element in the output tuple -- the list of the Muon Shield magnet z-coordinates, that can be used to set a location of SND inside the Muon Shield (ShieldUtils.py)
* Fix: in `python/ShieldUtils.py` still used old coordinate system (SND was not correctly positioned in `python/shipDet_conf.py`)
* Changing paths to yaml files to more pythonic (`os.path.join()` now) (shipDet_conf.py)

#### Data Classes and I/O

* Make muonHit copy constructor public for std::vector compatibility
* Fix segmentation fault due to dummy containers (#453, #519)
* Fix logic of SST digitisation (#662)
* Fix double append of recognized stracks

#### Event Display and Reconstruction

* Fix event display crash caused by premature ROOT object initialization

#### Build System

* Remove SIMPATH dependency, replaced with EVTGENDATA for EvtGen data files (#648)
* Fix EvtGen library linking order for old autotools-based EvtGen installations
* Use standard library to expand env
* Autoload Pythia8 instead of manually loading in run_simScript.py

#### Code Quality

* Fix file endings
* Trim trailing whitespace
* Don't use TFile's deprecated attribute syntax
* Use lowercase FairLogger severities (uppercase ones are deprecated)
* Correct paths for default input files

### Removed

#### Custom Utilities

* Removed custom logger utilities (python/logger.py, utils/logger.hxx) in favour of Python's standard logging module

#### Build System

* Remove BOOST dependency from CMake build system - no longer required as ROOT 6 provides native serialisation

#### Obsolete Detector Configurations

* Remove Goliath magnet geometry and field implementation (ShipGoliath, ShipGoliathField, and associated field maps)
* Dropped support for old geometries without DecayVolumeMedium explicitly set (pre 24.11 release case).
* Removed old nuTauTargetDesign configurations from 0 to 2. Currently supported: 3 (2018, magnetized target) and 4 (Current, not magnetized target and spectrometer)
* Remove 2018, 2022 global designs
* Remove deprecated NuTauDet field map
* Remove target versions older than CDR
* Remove nutaudet folder, replaced by SND folder
* Remove old ecal and hcal in all of FairShip, affected files are notably the entire ecal and hcal directories as well as macro/run_anaEcal.py and python/shipPid.py. geometry/geometry_config.py, muonShieldOptimization/ana_ShipMuon.py, macro/ShipReco.py, macro/ShipAna.py, python/shipStrawTracking.py and python/shipPid.py.
* Remove ecal and hcal geometry files
* Removed unused class ShipChamber (leftover from TP design)
* Remove unused CaloDesign parameter from geometry configuration (only splitCal supported after ECAL/HCAL removal)
* Remove TP liquid scintillator variables

#### Muon Shield

* MS: Removed old options 7, 9, 10
* MS: Removed cobalt option
* MS: Removed stepGeo option
* MS: Removed the flag constant field in Absorber (HS) -> fixed to 1.7 T
* MS: run_simScript.py: The --noSC flag is removed, whether or not a configuration is SC hybrid depends on the config selected. Configurations are defined in the shield_db in geometry_config.py
* run_simScript.py: remove --muShieldDesign flag

#### Detector Components

* Remove unused straw veto station
* Remove strawtubes_single class
* Removed outdated version `sc_v6` since it is not fitting in the Cavern (also in the build-run)
* Removed 38 unused RPC geometry parameters from UpstreamTagger configuration (legacy from pre-simplification)
* Remove tankDesign variable, options
* Remove hadron absorber in ShipTargetStation.cxx
* Remove muon system
* Remove simpleTarget and personal study study_muEloss.py

#### Obsolete Code

* Remove unused, unrunnable shipPatRec_prev.py
* ShipAna.py: remove broken calorimetry
* Remove unused python/shipMuShield_only.py
* Remove (broken?) support for Nuage generator
* Remove nuTauTargetDesign variable, options
* Remove reloading of the `geometry_config.py` in `shipDet_conf.py`
* Removed unused run_simPgun.py
* Remove TTCluster.py
* Remove pid class

#### Build System

* Remove unused files for FLUKA
* Remove unused CMake modules
* Remove globalDesigns dictionary from run_simScript.py and create_field_perturbation.py, use inline defaults instead
* build(field,nutaudet): remove unnecessary ROOT_INCLUDE_DIR include

## 25.01

### Added

* Add prototype of a new analysis toolkit in the `experimental` package.
* Add a simple analysis example script in the `examples/` directory.

### Changed

* Update cavern dimensions, including TCC8 and ECN3, and add a step in ECN3. The absorber coat has been removed, and the dimensions of the HA and absorber have been modified. For further details, see the presentation [here](https://indico.cern.ch/event/1507466/contributions/6345273/attachments/3003438/5293503/Quick%20Update%20on%20FAIRSHIP%20geometry-1.pdf).
* Set the decay volume medium to helium by default, with an option to switch to vacuum using the `--vacuums` flag.
* The medium of the SST boxes now matches the decay volume medium.
* Disable track pruning (see #533).
* Accommodate generic N-body LLP decays in the EventCalc interface.

### Fixed

* Use `ConstructedAt` and `std::swap` to replace removed pythonization for `TClonesArray`.
* Correct B_z octant symmetry for field maps.
* Correct time-of-flight calculation in `GenieGenerator.cxx` by using correct units.
* Ensure Genfit measurements provide the correct detector ID.
* Fix `TEvePointSetPrintOut`.
* Fix drawing of Monte Carlo and geometry tracks in the event display.
* Replace outdated `AddressOf` ROOT function with `addressof` in the `field/` directory.

### Removed

* Remove Millepede.
* Remove the outdated `shipEvent_ex.py` example.
* Remove the ALPACA generator.

## 24.11

This release follows the first round of breaking changes and is tagged for the launch of background simulations. It requires a CVMFS release of 24.10 or later.

### Added

* Introduce the EventCalc LLP event generator, a decay event sampler for inclusive final states. For further details, consult the dedicated presentation at the 30th SHiP CM [here](https://indico.cern.ch/event/1448055/contributions/6142341/attachments/2939894/5165450/SHiP_collaboration_meeting_talk_MFerrillo.pdf). See also #528.
* Add a conversion script, `FairShip/macro/convertEvtCalc.py`, to convert EventCalc's output kinematics to a format compatible with the simulation script.

### Changed

* Migrate `shipStrawTracking` to use `argparse`.
* Update CMake to use an external `genfit2`.
* Ensure `shipStrawTracking`, `shipDigiReco`, and `shipVertex` are compatible with the current version of `genfit`.

### Fixed

* Add missing includes in `ecalMatch` and `ecalReco`.
* Fix compilation warnings for unused or uninitialized variables (see #481).

### Removed

* Remove obsolete renaming scripts.
* Remove the `online` directory. For respective versions, see the `charmdet` and `muflux` branches.
* Remove the `charmdet` directory. For the latest version, see the `charmdet` branch.
* Remove the preshower and CaloDesign 1 (TP+Preshower).
* Remove the bundled `genfit`.
* Remove the conditions database.

## 24.10 - Freiburg

This release prepares for breaking changes and is the last to include charm cross-section measurement code and obsolete detector configurations.

### Added

* Add an option for a helium-filled decay volume.
* Add a pre-commit configuration to improve code quality and identify issues early.
* Add a `CHANGELOG.md` file.
* Add a `.git-blame-ignore-revs` file to ignore automatic reformatting in git blame.
* Add automatically built documentation using Doxygen.
* Add a `CODEOWNERS` file to automate review requests.
* Add separate configuration files for vacuum and helium in the decay vessel.
* Add an option to enable or disable the SND.

### Changed

* Update the `getGeoInformation` command-line interface.
* Update SST geometry constants (see #483).
* Use the same `clang-format` and `clang-tidy` configurations as FairRoot.
* Import the decay vessel configuration from a YAML file.
* Update the decay vessel geometry to the new design.
* Increase the minimum required CMake version to 3.12.
* Use FairRoot's `find_package2` to find ROOT, VMC, and fmt.
* Increase the minimum required ROOT version to 6.26.
* Use `find_package` to find Boost.
* Set the FairLogger dependency instead of using manual includes.

### Fixed

* Remove trailing whitespace and fix line endings.
* Fix compilation warnings from deprecations (see #469).
* Fix an issue with SST parameters (see #489).
* Clean up the Veto implementation.
* Fix a crash in the event display and PID when the entrance lid is missing.
* Ensure the `ShipReco.py` output file is closed correctly.
* Remove an unused argument for `MuDISGenerator::SetPositions`.

### Removed

* Remove obsolete installation and testing files.
* Remove uses of `future` and `past` modules (see #473).
* Remove the Geant3 dependency.
* Remove unimplemented event display functions (see #497).
* Disable the SND by default.
* Remove CMake commands no longer provided by FairRoot 19.
* Remove old CMake files for ROOT 5.
* Remove an old, outdated tracking script.
