#!/usr/bin/env python
# SPDX-License-Identifier: LGPL-3.0-or-later
# SPDX-FileCopyrightText: Copyright CERN for the benefit of the SHiP Collaboration

import json
import os
from types import SimpleNamespace

import geometry_config
import ROOT
import shipRoot_conf
import shipunit as u
from heavyFlavourScaling import (
    check_input_flavour,
    check_run_type_override,
    derive_cross_sections,
    file_is_beauty,
    format_summary,
)

mcEngine = "TGeant4"
simEngine = "Pythia8"
checkOverlap = True
outputDir = "."
dy = 6.0  # 10.
ds = 8  # 9 # 5=TP muon shield, 6=magnetized hadron, 7=short magnet design, 9=optimised with T4 as constraint, 8=requires config file

# example for primary interaction, nobias: python $FAIRSHIP/muonShieldOptimization/run_fixedTarget.py -n 10000 -e 10 -f -r 10
#                                                               10000 events, energy cut 10GeV, run nr 10, override existing output folder
# example for charm decays, python $FAIRSHIP/muonShieldOptimization/run_fixedTarget.py -C -M -n 10000 -e 10  -r 60 -b 50 -f
#                                                               10000 events, charm decays, energy cut 10GeV, run nr 60, override existing output folder
#                                                               increase di-muon BRs for resonances < 1.1GeV by a factor 50

# ----------------------------- Yandex production ------------------------------
import argparse
import logging
import shutil

logging.info("")
logger = logging.getLogger(os.path.splitext(os.path.basename(os.sys.argv[0]))[0])
logger.setLevel(logging.INFO)


def get_work_dir(run_number, tag: str | None = None) -> str:
    import socket

    host = socket.gethostname()
    job_base_name = os.path.splitext(os.path.basename(os.sys.argv[0]))[0]
    if tag:
        out_dir = f"{host}_{job_base_name}_{run_number}_{tag}"
    else:
        out_dir = f"{host}_{job_base_name}_{run_number}"
    return out_dir


logger.info("SHiP proton-on-taget simulator (C) Thomas Ruf, 2017")

ap = argparse.ArgumentParser(description='Run SHiP "pot" simulation')
ap.add_argument("-d", "--debug", action="store_true")
ap.add_argument("-f", "--force", action="store_true", help="force overwriting output directory")
ap.add_argument("-r", "--run-number", type=int, dest="runnr", default=1)
ap.add_argument(
    "--reproducible",
    action="store_true",
    help="Reduce nondeterministic log output for reproducibility/testing",
)
ap.add_argument(
    "-e", "--ecut", type=float, help="energy cut", default=0.5
)  # GeV   with 1 : ~1sec / event, with 2: 0.4sec / event, 10: 0.13sec
ap.add_argument("-n", "--num-events", type=int, help="number of events to generate", dest="nev", default=100)
ap.add_argument(
    "-G",
    "--G4only",
    action=argparse.BooleanOptionalAction,
    default=False,
    help="Whether or not to use Geant4 directly, no Pythia8 (--no-G4only or --G4only). Default set to False.",
)
ap.add_argument(
    "-P",
    "--pythiaDecay",
    action=argparse.BooleanOptionalAction,
    default=False,
    help="Whether or not to use Pythia8 for decays (--no-PythiaDecay or --PythiaDecay). Default set to False.",
)
ap.add_argument(
    "--pythia8-tune",
    dest="pythia8_tune",
    default="default",
    choices=["default", "FTFT"],
    help="Pythia8 tune for the primary interaction: default (Monash 2013) or FTFT "
    "(fixed-target open charm and beauty tune, arXiv:2608.29076).",
)
ap.add_argument("-t", "--tau-only", action=argparse.BooleanOptionalAction, dest="tauOnly", default=False)
ap.add_argument("-J", "--Jpsi-mainly", action=argparse.BooleanOptionalAction, dest="JpsiMainly", default=False)
ap.add_argument("-b", "--boostDiMuon", type=float, default=1.0, help="boost Di-muon branching ratios")
ap.add_argument("-X", "--boostFactor", type=float, default=1.0, help="boost Di-muon prod cross sections")
ap.add_argument(
    "--kaon-pion-splits",
    type=int,
    default=0,
    help="splitting factor for kaons and pions when they decay, in order to boost the number of muons stemming from their decays",
)
ap.add_argument(
    "--intermediate-kaon-pion-splits",
    type=int,
    default=2,
    help="EXPERTS ONLY: intermediate splitting factor for kaons and pions for each GEANT4 step before they decay, "
    "in order to boost the number of muons stemming from forced decays. "
    "EXPERTS ONLY: risk of very large memory usage if the number is set without proper testing",
)
ap.add_argument(
    "--kaon-pion-lifetime-factor",
    type=float,
    default=1.0,
    help="VALIDATION ONLY: scale the lifetimes of K+-, pi+- in Geant4 by this factor. Shorter lifetimes make "
    "decays in flight common, so that split and unsplit samples can be compared at the level of single decays "
    "with few events. The output is not physical for any factor other than 1",
)
ap.add_argument(
    "--store-all-tracks",
    action="store_true",
    help="VALIDATION ONLY: store every track and every event, not only tracks with hits in a sensitive plane "
    "(and their ancestors) in events with such hits. Needed to compare split and unsplit samples at the level of "
    "the kaon/pion decays themselves. Output files are about 100 times larger with --multiple-kpi-splits",
)
ap.add_argument(
    "--max-split-buffer",
    type=int,
    default=25000,
    help="EXPERTS ONLY: maximum number of split clones buffered per track before further per-step splitting is "
    "skipped. Memory safety valve for --multiple-kpi-splits; lowering it reduces the statistical boost but "
    "conserves weight. With the default --max-event-size, that cap is reached first (at about 10k clones)",
)
ap.add_argument(
    "--max-event-size",
    type=int,
    default=5_000_000,
    help="EXPERTS ONLY: cap on the projected number of particles in the event, counting "
    "exitHadronAbsorber::kShowerSafetyFactor (500) for each pending split clone, beyond which further per-step "
    "splitting is skipped. Memory safety valve for "
    "--multiple-kpi-splits; lowering it reduces the statistical boost but conserves weight",
)

ap.add_argument(
    "--multiple-kpi-splits",
    action="store_true",
    help="split kaons and pions multiple times along the track path",
)

ap.add_argument("-C", "--charm", action=argparse.BooleanOptionalAction, default=False, help="generate charm decays")
ap.add_argument("-B", "--beauty", action=argparse.BooleanOptionalAction, default=False, help="generate beauty decays")
ap.add_argument(
    "-M",
    "--storeOnlyMuons",
    action=argparse.BooleanOptionalAction,
    default=False,
    help="store only muons, ignore neutrinos",
)
ap.add_argument("-N", "--skipNeutrinos", action=argparse.BooleanOptionalAction, default=False, help="skip neutrinos")
ap.add_argument(
    "-D",
    "--4darkPhoton",
    action=argparse.BooleanOptionalAction,
    dest="FourDP",
    default=False,
    help="enable ntuple production",
)
# for charm production
# A run is either charm or beauty, so only one ratio override is ever meaningful.
cross_section = ap.add_mutually_exclusive_group()
cross_section.add_argument(
    "-cc", "--chicc", type=float, default=None, help="ccbar over mbias cross section (overrides target-derived value)"
)
cross_section.add_argument(
    "-bb", "--chibb", type=float, default=None, help="bbbar over mbias cross section (overrides target-derived value)"
)
ap.add_argument(
    "--target-composition",
    default="W",
    choices=["W", "Mo"],
    help="Target composition. Default is Tungsten (W); Molybdenum (Mo) is the other preset.",
)
ap.add_argument(
    "-A",
    type=float,
    default=None,
    help=(
        "Target mass number; overrides --target-composition preset. "
        "Used to scale chicc/chibb as (A/A_Mo)^(heavyflavour_Ascale-mbias_Ascale) "
        "(default exponent: 0.29)."
    ),
)
ap.add_argument("-p", "--pot", default=4e13, help="number of protons on target per spill to normalize on")
ap.add_argument("-S", "--nStart", type=int, help="first event of input file to start", dest="nStart", default=0)
ap.add_argument(
    "-I",
    "--InputFile",
    type=str,
    dest="charmInputFile",
    default=ROOT.gSystem.Getenv("EOSSHIP")
    + "/eos/experiment/ship/data/Charm/Cascade-parp16-MSTP82-1-MSEL4-76Mpot_1.root",
    help="input file for charm/beauty decays",
)
ap.add_argument("-o", "--output", type=str, help="output directory", dest="work_dir", default=None)
ap.add_argument(
    "-rs", "--seed", type=int, help="random seed; default value is 0, see TRrandom::SetSeed documentation", default=0
)
ap.add_argument(
    "--DecayVolumeMedium",
    help="Set Decay Volume Medium. Choices are helium (default) or vacuums.",
    default="helium",
    choices=["helium", "vacuums"],
)
ap.add_argument(
    "--shieldName",
    help="Name of the shield in the database.",
    default="TRY_2026",
    choices=["TRY_2026"],
)
ap.add_argument(
    "--AddMuonShield",
    help="Whether or not to add the muon shield. Default set to False.",
    default=False,
    action=argparse.BooleanOptionalAction,
)
ap.add_argument(
    "--AddMuonShieldField",
    help="Whether or not to add the muon shield magnetic field, including the field of the hadron absorber. "
    "Default set to True: MuonBack continues the scored tracks from the scoring plane, so the field up to the "
    "plane has to be simulated here.",
    default=True,
    action=argparse.BooleanOptionalAction,
)
ap.add_argument(
    "--AddHadronAbsorberOnly",
    help="Whether to only add the hadron absorber part of the muon shield. Default set to True.",
    default=True,
    action=argparse.BooleanOptionalAction,
)

ap.add_argument(
    "--z-offset", type=float, dest="z_offset", default=-84.0, help="z-offset for the FixedTargetGenerator [mm]"
)
ap.add_argument(
    "--x-offset", type=float, dest="x_offset", default=0.0, help="x-offset for the FixedTargetGenerator [mm]"
)
ap.add_argument(
    "--y-offset", type=float, dest="y_offset", default=0.0, help="y-offset for the FixedTargetGenerator [mm]"
)
ap.add_argument(
    "--beam-smear", type=float, dest="beam_smear", default=16.0, help="beam smearing for the FixedTargetGenerator [mm]"
)
ap.add_argument(
    "--beam-paint",
    type=float,
    dest="beam_paint",
    default=50.0,
    help="beam painting radius for the FixedTargetGenerator [mm]",
)
ap.add_argument(
    "--beam-energy",
    type=float,
    dest="beam_energy",
    default=400.0,
    help="total beam energy for the FixedTargetGenerator [GeV] (Pythia8 Beams:eA; must exceed the beam particle mass)",
)
ap.add_argument(
    "--beam-particle",
    type=int,
    dest="beam_particle",
    default=2212,
    help="beam particle for the FixedTargetGenerator, as a PDG code (default 2212, proton). Pythia8 primary "
    "interactions need a hadron beam, and their interaction point is sampled with nucleon interaction lengths; "
    "use --G4only for other particles, such as muons",
)
ap.add_argument(
    "--angantyr",
    action="store_true",
    help="primary collisions on the tungsten nucleus with Pythia8 Angantyr (beam + W184) instead of beam + p / "
    "beam + n; interactions in other materials (He gaps) stay beam + p / beam + n. Minimum bias only: only the "
    "inelastic soft-QCD processes are switched on in the Angantyr instance",
)
ap.add_argument(
    "--TARGET_YAML",
    dest="TARGET_YAML",
    help="File for target configuration",
    default=os.path.expandvars("$FAIRSHIP/geometry/target_config.yaml"),
)

ap.add_argument(
    "--AddCylindricalSensPlane",
    action="store_true",
    help="Whether or not to add cylindrical sensitive plane around the target. False by default.",
)
ap.add_argument(
    "--AddPostTargetSensPlane",
    action="store_true",
    help="Whether or not to add sensitive plane after the target. False by default.",
)

args = ap.parse_args()
if args.debug:
    logger.setLevel(logging.DEBUG)

if args.kaon_pion_splits < 0:
    ap.error("--kaon-pion-splits must be >= 0")
if args.pythia8_tune != "default" and (args.charm or args.beauty or args.G4only):
    ap.error("--pythia8-tune only affects the Pythia8 primary interaction, which --charm/--beauty/--G4only do not run")
if args.angantyr and (args.charm or args.beauty or args.G4only or args.JpsiMainly or args.tauOnly):
    ap.error("--angantyr only applies to minimum-bias primary collisions (no --charm/--beauty/--G4only/-J/-t)")
if args.angantyr and args.beam_particle not in (2212, 2112):
    ap.error("--angantyr needs a proton or neutron beam")
if args.multiple_kpi_splits and (args.kaon_pion_splits < 1 or args.intermediate_kaon_pion_splits < 1):
    ap.error("--multiple-kpi-splits requires --kaon-pion-splits and --intermediate-kaon-pion-splits to be positive")
if not args.kaon_pion_lifetime_factor > 0:
    ap.error("--kaon-pion-lifetime-factor must be > 0")
if args.max_split_buffer < 1:
    ap.error("--max-split-buffer must be >= 1")
if args.max_event_size < 1 or args.max_event_size > 2_147_483_647:
    ap.error("--max-event-size must be >= 1 and <= 2_147_483_647")
# FixedTargetGenerator::Init() also requires the energy to exceed the beam particle mass, but only fails after
# the geometry is built; catch non-positive (and NaN) energies here
if not args.beam_energy > 0:
    ap.error("--beam-energy must be > 0 (total beam energy in GeV, above the beam particle mass)")

if args.max_split_buffer < args.kaon_pion_splits:
    ap.error(
        "--max-split-buffer must be >= --kaon-pion-splits: the clones buffered when the parent "
        "decays have to fit under the cap"
    )
if args.multiple_kpi_splits:
    # A per-step split has to reserve room for its own clones and for the endpoint clones of the
    # same track under both caps (see exitHadronAbsorber::ProcessHits); if even the first one
    # cannot, per-step splitting would silently never happen.
    clones_per_split = args.kaon_pion_splits + args.intermediate_kaon_pion_splits
    if args.max_split_buffer < clones_per_split:
        ap.error("--max-split-buffer must be >= --kaon-pion-splits + --intermediate-kaon-pion-splits")
    shower_safety_factor = ROOT.exitHadronAbsorber.kShowerSafetyFactor
    if args.max_event_size < shower_safety_factor * clones_per_split:
        ap.error(
            f"--max-event-size must be >= {shower_safety_factor} * "
            "(--kaon-pion-splits + --intermediate-kaon-pion-splits), "
            "the projected event size of a single per-step split"
        )

if args.G4only:
    args.charm = False
    args.beauty = False
    withEvtGen = False
    args.pythiaDecay = False
elif args.pythiaDecay:
    withEvtGen = False
    logger.info("use Pythia8 as primary decayer")
else:
    withEvtGen = True
    logger.info("use EvtGen as primary decayer")
# after the --G4only normalisation above, which drops --charm/--beauty
default_beam = (ap.get_default("beam_energy"), ap.get_default("beam_particle"))
if (args.beam_energy, args.beam_particle) != default_beam and (args.charm or args.beauty):
    ap.error("--beam-energy and --beam-particle only affect the primary interaction, which --charm/--beauty do not run")
# withEvtGen = args.withEvtGen
if args.charm and args.beauty:
    logger.warning("charm and beauty decays are set! Beauty gets priority")
    args.charm = False
charmInputFile = args.charmInputFile

if args.work_dir is None:
    if args.charm:
        tag = "charm"
    elif args.beauty:
        tag = "beauty"
    elif args.pythia8_tune != "default":
        tag = args.pythia8_tune
    else:
        tag = None
    args.work_dir = get_work_dir(args.runnr, tag)

logger.debug("work_dir: %s" % args.work_dir)
logger.debug("command line arguments: %s", args)
if os.path.exists(args.work_dir):
    logger.warning("output directory '%s' already exists." % args.work_dir)
    if args.force:
        logger.warning("...cleaning")
        for root, dirs, files in os.walk(args.work_dir):
            for f in files:
                os.unlink(os.path.join(root, f))
            for d in dirs:
                shutil.rmtree(os.path.join(root, d))
    else:
        logger.warning("...use '-f' option to overwrite it")
else:
    os.makedirs(args.work_dir)

os.chdir(args.work_dir)
# -------------------------------------------------------------------
# PYTHIA8 requires Random:seed to be in range [0, 900000000]
# When seed=0, ROOT generates a seed from system time which can exceed this limit
seed = args.seed
if seed == 0:
    ROOT.gRandom.SetSeed(0)  # Generate time-based seed
    seed = ROOT.gRandom.GetSeed()
# Clamp to PYTHIA8's maximum allowed seed value
if seed > 900000000:
    seed = seed % 900000000
ROOT.gRandom.SetSeed(seed)
shipRoot_conf.configure()  # load basic libraries, prepare atexit for python
if args.reproducible and not args.debug:
    ROOT.gErrorIgnoreLevel = ROOT.kWarning
ship_geo_kwargs = {
    "Yheight": dy,
    "DecayVolumeMedium": args.DecayVolumeMedium,
    "shieldName": args.shieldName,
    "TARGET_YAML": args.TARGET_YAML,
}
ship_geo = geometry_config.create_config(**ship_geo_kwargs)

txt = "pythia8_Geant4_"
if withEvtGen:
    txt = "pythia8_evtgen_Geant4_"
outFile = f"{outputDir}/{txt}{args.runnr}_{args.ecut}.root"
parFile = f"{outputDir}/ship.params.{txt}{args.runnr}_{args.ecut}.root"

# -----Timer--------------------------------------------------------
timer = ROOT.TStopwatch()
timer.Start()

# -----Create simulation run----------------------------------------
run = ROOT.FairRunSim()
run.SetName(mcEngine)  # Transport engine
if hasattr(run, "SetRunId"):
    run.SetRunId(args.runnr)
sink = ROOT.FairRootFileSink(outFile)
run.SetSink(sink)
ROOT.SetOwnership(sink, False)  # C++ FairRun takes ownership
if args.boostFactor > 1:
    # Turn off UseGeneralProcess to access GammaToMuons directly when cross-sections need to be changed
    os.environ["SET_GENERAL_PROCESS_TO_FALSE"] = "1"
if args.kaon_pion_splits > 0:
    os.environ["KAON_PION_SPLITS"] = str(args.kaon_pion_splits)
run.SetUserConfig("g4Config.C")  # user configuration file default g4Config.C
rtdb = run.GetRuntimeDb()

# -----Materials----------------------------------------------
run.SetMaterials("media.geo")
# -----Create geometry----------------------------------------------
cave = ROOT.ShipCave("CAVE")
cave.SetGeometryFileName("caveWithAir.geo")

run.AddModule(cave)
ROOT.SetOwnership(cave, False)  # C++ FairRunSim takes ownership

TargetStation = ROOT.ShipTargetStation(
    name="TargetStation",
    tl=ship_geo.target.length,
    tz=ship_geo.target.z,
    nS=ship_geo.target.nS,
    HeT=ship_geo.target.HeT,
)
TargetStation.SetLayerPosMat(
    d=ship_geo.target.xy,
    L=ship_geo.target.slices_length,
    G=ship_geo.target.slices_gap,
    M=ship_geo.target.slices_material,
)
target_version = getattr(ship_geo.target, "version", 1)
TargetStation.SetDesign(target_version)
if target_version >= 2:
    TargetStation.SetLastDiskDiameter(ship_geo.target.xy2)
TargetStation.SetShieldingReferenceLength(ship_geo.target.length_fixed)
run.AddModule(TargetStation)
ROOT.SetOwnership(TargetStation, False)  # C++ FairRunSim takes ownership


if args.AddPostTargetSensPlane:
    sensPlanePostT = ROOT.exitHadronAbsorber()
    sensPlanePostT.SetEnergyCut(args.ecut * u.GeV)
    sensPlanePostT.SetVetoPointName("PlanePostT")
    # by default, if the z-position is not set, the positioning is behind the hadron abosorber and the tracks are stopped when they hit the sens plane
    # if the z-position is set and has a reasonable value (below 1E8), then the tracks are not stopped and continue to the last plane after the hadron absorber
    sensPlanePostT.SetZposition(158.64 * u.cm + 300 * u.mm + 6.2 * u.cm)
    # NOMINAL target length + vessel shift + shielding length
    sensPlanePostT.SetUseCaveCoordinates()  # position set from the cave to avoid extrusions since the plane is larger than the target vacuum box

    if args.storeOnlyMuons:
        sensPlanePostT.SetOnlyMuons()
    if args.skipNeutrinos:
        sensPlanePostT.SkipNeutrinos()
    if args.FourDP:
        sensPlanePostT.SetOpt4DP()
    run.AddModule(sensPlanePostT)
    ROOT.SetOwnership(sensPlanePostT, False)  # C++ FairRunSim takes ownership


if args.AddMuonShield or args.AddHadronAbsorberOnly:
    params = list(ship_geo.muShield.params)
    n_magnets = ship_geo.muShield.nMagnets
    if args.AddHadronAbsorberOnly:
        # keep only the first magnet, the magnetised hadron absorber
        params = params[: ROOT.ShipMuonShield.nParams]
        n_magnets = 1

    MuonShield = ROOT.ShipMuonShield(
        in_params=params,
        n_magnets=n_magnets,
        z=ship_geo.muShield.z,
    )
    # MuonShield.SetSupports(False) # otherwise overlap with sensitive Plane
    run.AddModule(MuonShield)  # needs to be added because of magn hadron shield.
    ROOT.SetOwnership(MuonShield, False)  # C++ FairRunSim takes ownership


sensPlaneHA = ROOT.exitHadronAbsorber()
sensPlaneHA.SetNSplits(args.kaon_pion_splits)
sensPlaneHA.SetMaxSplitBuffer(args.max_split_buffer)
sensPlaneHA.SetMaxEventSize(args.max_event_size)
if args.multiple_kpi_splits:
    sensPlaneHA.SetSplitMultipleTimes()
    sensPlaneHA.SetIntermediateNSplits(args.intermediate_kaon_pion_splits)
sensPlaneHA.SetEnergyCut(args.ecut * u.GeV)
sensPlaneHA.SetVetoPointName("PlaneHA")

sensPlaneT = None
if args.AddCylindricalSensPlane:  # add additional sensitive plane around target
    sensPlaneT = ROOT.exitHadronAbsorber()
    sensPlaneT.SetEnergyCut(args.ecut * u.GeV)
    sensPlaneT.SetVetoPointName("PlaneT")
    sensPlaneT.SetCylindricalPlane()
    # by default, if the z-position is not set, the positioning is behind the hadron abosorber and the tracks are stopped when they hit the sens plane
    # if the z-position is set and has a reasonable value (below 1E8), then the tracks are not stopped and continue to the last plane after the hadron absorber
    sensPlaneT.SetZposition(ship_geo.target.length)

if args.storeOnlyMuons:
    sensPlaneHA.SetOnlyMuons()
    if sensPlaneT is not None:
        sensPlaneT.SetOnlyMuons()
if args.skipNeutrinos:
    sensPlaneHA.SkipNeutrinos()
    if sensPlaneT is not None:
        sensPlaneT.SkipNeutrinos()
if args.FourDP:  # in case a ntuple should be filled with pi0,etas,omega
    sensPlaneHA.SetOpt4DP()
    if sensPlaneT is not None:
        sensPlaneT.SetOpt4DP()

# Register every other exitHadronAbsorber plane before sensPlaneHA, which owns the kaon/pion split buffer:
# FairMCApplication calls PreTrack() in registration order, and sensPlaneHA hands its buffered clones only
# to a track that no earlier plane has stopped. A plane registered after it could stop the carrier and lose
# the clones. Registering first also keeps the plane's volume its own: the first module to register a volume
# owns it, and sensPlaneHA registers everything below the target for per-step splitting.
if sensPlaneT is not None:
    run.AddModule(sensPlaneT)
    ROOT.SetOwnership(sensPlaneT, False)  # C++ FairRunSim takes ownership

run.AddModule(sensPlaneHA)
ROOT.SetOwnership(sensPlaneHA, False)  # C++ FairRunSim takes ownership

# -----Create PrimaryGenerator--------------------------------------
primGen = ROOT.FairPrimaryGenerator()
P8gen = ROOT.FixedTargetGenerator()
P8gen.SetZoffset(args.z_offset * u.mm)
P8gen.SetXoffset(args.x_offset * u.mm)
P8gen.SetYoffset(args.y_offset * u.mm)
P8gen.SetSmearBeam(args.beam_smear * u.mm)
P8gen.SetPaintRadius(args.beam_paint * u.mm)
# Use geometry constants instead of fragile TGeo navigation
P8gen.SetTargetCoordinates(ship_geo.target.z0, ship_geo.target.z0 + ship_geo.target.length)
P8gen.SetMom(args.beam_energy * u.GeV)
P8gen.SetBeamParticle(args.beam_particle)
if args.angantyr:
    P8gen.SetAngantyr(74, 184)
P8gen.SetEnergyCut(args.ecut * u.GeV)
P8gen.SetDebug(args.debug)
P8gen.SetHeartBeat(100000)
if args.G4only:
    P8gen.SetG4only()
P8gen.SetPythiaTune(args.pythia8_tune)
if args.JpsiMainly:
    P8gen.SetJpsiMainly()
if args.tauOnly:
    P8gen.SetTauOnly()
if withEvtGen:
    P8gen.WithEvtGen()
if args.boostDiMuon > 1:
    P8gen.SetBoost(
        args.boostDiMuon
    )  # will increase BR for rare eta,omega,rho ... mesons decaying to 2 muons in Pythia8
    # and later copied to Geant4
P8gen.SetSeed(seed)
# for charm/beauty
#        print ' for experts: p pot= number of protons on target per spill to normalize on'
#        print '            : c chicc= ccbar over mbias cross section'
if args.charm or args.beauty:
    check_run_type_override(args.beauty, args.chicc, args.chibb)
    # cascade files written by makeCascadePythia8.py carry the cross section they were made with;
    # the flavour is taken from the file, as FixedTargetGenerator does
    with ROOT.TFile.Open(charmInputFile) as _fin:
        sigma_QQ = _fin.Get("sigma_QQ").GetVal() if _fin.Get("sigma_QQ") else None
        _ntuple = _fin.Get("pythia6")
        _ntuple.GetEntry(0)
        input_is_beauty = file_is_beauty(_ntuple.M)
        del _ntuple  # owned by the file, which is closed below
    check_input_flavour(args.beauty, input_is_beauty)
    if sigma_QQ:
        flavour = "beauty" if input_is_beauty else "charm"
        print(
            f"Input file {flavour} cross section per nucleon: {1e3 * sigma_QQ:.3g} ub, used to scale chi{flavour[0] * 2}"
        )
    cs = derive_cross_sections(args.target_composition, args.A, args.chicc, args.chibb, sigma_QQ, args.beauty)
    P8gen.SetChicc(cs.chicc)
    P8gen.SetChibb(cs.chibb)
    print(format_summary(cs, None if args.A is not None else args.target_composition))
    print("--- process heavy flavours ---")
    if not P8gen.InitForCharmOrBeauty(charmInputFile, args.nev, args.pot, args.nStart):
        raise SystemExit(f"Could not use {charmInputFile} as heavy-flavour input, see the error above")
primGen.AddGenerator(P8gen)
ROOT.SetOwnership(P8gen, False)  # C++ FairPrimaryGenerator takes ownership
#
run.SetGenerator(primGen)
ROOT.SetOwnership(primGen, False)  # C++ FairRunSim takes ownership

# -----Initialize simulation run------------------------------------
run.Init()

if (args.AddMuonShield or args.AddHadronAbsorberOnly) and args.AddMuonShieldField:
    # The muon shield field, including the hadron absorber, comes from the field map
    import geomGeant4

    fieldMaker = geomGeant4.addVMCFields(SimpleNamespace(muShield=ship_geo.muShield, shieldName=ship_geo.shieldName))

gMC = ROOT.TVirtualMC.GetMC()
fStack = gMC.GetStack()
# With --store-all-tracks, tracks without hits are kept as well, e.g. all split clones and the kaons and
# pions that decay without leaving a hit.
fStack.SetMinPoints(0 if args.store_all_tracks else 1)
fStack.SetEnergyCut(-1.0)
if args.kaon_pion_splits > 0:
    fStack.SetSplitting()

if args.kaon_pion_lifetime_factor != 1.0:
    # G4Decay and the per-step splitting in exitHadronAbsorber both read the lifetime from the Geant4
    # particle definition, so scaling it there after initialisation changes both consistently.
    for cls in ("G4KaonPlus", "G4KaonMinus", "G4PionPlus", "G4PionMinus"):
        ROOT.gROOT.ProcessLine(f'#include "Geant4/{cls}.hh"')
        ROOT.gROOT.ProcessLine(
            f"{cls}::Definition()->SetPDGLifeTime("
            f"{cls}::Definition()->GetPDGLifeTime() * {args.kaon_pion_lifetime_factor!r});"
        )
    for pdg in (321, 211):
        logger.warning(
            "Lifetime of %d scaled by %g to %.6g ns: validation only, the output is not physical",
            pdg,
            args.kaon_pion_lifetime_factor,
            gMC.ParticleLifeTime(pdg),
        )
#
import AddDiMuonDecayChannelsToG4

AddDiMuonDecayChannelsToG4.Initialize(P8gen.GetPythia())

# boost gamma2muon conversion
if args.boostFactor > 1:
    ROOT.gROOT.ProcessLine('#include "Geant4/G4ProcessTable.hh"')
    ROOT.gROOT.ProcessLine('#include "Geant4/G4AnnihiToMuPair.hh"')
    ROOT.gROOT.ProcessLine('#include "Geant4/G4GammaConversionToMuons.hh"')
    gProcessTable = ROOT.G4ProcessTable.GetProcessTable()
    procAnnihil = gProcessTable.FindProcess(ROOT.G4String("AnnihiToMuPair"), ROOT.G4String("e+"))
    procGMuPair = gProcessTable.FindProcess(ROOT.G4String("GammaToMuPair"), ROOT.G4String("gamma"))
    procAnnihil.SetCrossSecFactor(args.boostFactor)
    procGMuPair.SetCrossSecFactor(args.boostFactor)

# -----Start run----------------------------------------------------
run.Run(args.nev)

# -----Finish-------------------------------------------------------
timer.Stop()
rtime = timer.RealTime()
ctime = timer.CpuTime()
print(" ")
if args.angantyr:
    print(
        f"Angantyr: {P8gen.GetCounter('angantyr_events')} events on the nucleus, "
        f"{P8gen.GetCounter('angantyr_other_material_events')} in other materials (beam + p / n), "
        f"{P8gen.GetCounter('stored_nuclei')} nuclei written to MCTrack, not tracked (target nucleus and remnants)"
    )
print("Macro finished successfully.")
print(f"Output file is {outFile}")
if not args.reproducible:
    print(f"Real time {rtime} s, CPU time {ctime} s")
# ---post processing--- remove empty events --- save histograms
tmpFile = outFile + "tmp"
# not simply the first open file: for charm and beauty the generator keeps the input file open
fin = ROOT.gROOT.GetListOfFiles().FindObject(outFile)
if not fin:
    fin = ROOT.TFile.Open(outFile)
fHeader = fin.Get("FileHeader")
if fHeader:
    fHeader.SetRunId(args.runnr)
else:
    print("WARNING: FileHeader not found in simulation output; skipped FileHeader RunID update")
if args.charm or args.beauty:
    # normalization for charm
    poteq = P8gen.GetPotForCharm()
    info = "POT equivalent = %7.3G" % (poteq)
else:
    info = f"POT = {args.nev}"

conditions = " with ecut=" + str(args.ecut)
if args.pythia8_tune != "default":
    conditions += " " + args.pythia8_tune
if args.angantyr:
    conditions += " Angantyr"
if args.JpsiMainly:
    conditions += " J"
if args.tauOnly:
    conditions += " T"
if withEvtGen:
    conditions += " V"
if args.boostDiMuon > 1:
    conditions += " diMu" + str(args.boostDiMuon)
if args.boostFactor > 1:
    conditions += " X" + str(args.boostFactor)

info += conditions
if fHeader:
    fHeader.SetTitle(info)
    print(f"Data generated {fHeader.GetTitle()}")
else:
    print(f"Data generated {info}")

nt = fin.Get("4DP")
if nt:
    nt = fin["4DP"]
    tf = ROOT.TFile("FourDP.root", "recreate")
    tnt = nt.CloneTree(0)
    for i in range(nt.GetEntries()):
        rc = nt.GetEvent(i)
        rc = tnt.Fill(nt.id, nt.px, nt.py, nt.pz, nt.x, nt.y, nt.z)
    tnt.Write()
    tf.Close()

t = fin["cbmsim"]
fout = ROOT.TFile(tmpFile, "recreate")
sTree = t.CloneTree(0)
nEvents = 0
for n in range(t.GetEntries()):
    rc = t.GetEvent(n)
    if (
        args.store_all_tracks
        or (len(t.PlaneHAPoint) > 0)
        or (args.AddCylindricalSensPlane and len(t.PlaneTPoint) > 0)
        or (args.AddPostTargetSensPlane and len(t.PlanePostTPoint) > 0)
    ):
        rc = sTree.Fill()
        nEvents += 1
fout.cd()
for k in fin.GetListOfKeys():
    x = fin.Get(k.GetName())
    className = x.Class().GetName()
    if className.find("TTree") < 0 and className.find("TNtuple") < 0:
        xcopy = x.Clone()
        rc = xcopy.Write()
sTree.AutoSave()
if fHeader:
    ff = fHeader.Clone(fout.GetName())
    fout.cd()
    ff.Write("FileHeader", ROOT.TObject.kSingleKey)
sTree.Write()
fout.Close()

rc1 = os.system("rm  " + outFile)
rc2 = os.system("mv " + tmpFile + " " + outFile)
print("removed out file, moved tmpFile to out file", rc1, rc2)

if rc1 == 0 and rc2 == 0:
    print("INFO: Adding file summary")
    fsr = vars(args)
    with ROOT.TFile.Open(outFile, "UPDATE") as _of:
        _of.WriteObject(ROOT.TString(json.dumps(fsr)), "FileSummary")
else:
    print("WARNING: tempFile mv or rm not successful. No attempt at FileSummary writing")

fin.SetWritable(False)  # bpyass flush error

print(f"Number of events produced with activity after hadron absorber: {nEvents}")

if checkOverlap:
    sGeo = ROOT.gGeoManager
    sGeo.CheckOverlaps()
    sGeo.PrintOverlaps()
    run.CreateGeometryFile("%s/geofile_full.root" % (outputDir))
    import saveBasicParameters

    saveBasicParameters.execute("%s/geofile_full.root" % (outputDir), ship_geo)
