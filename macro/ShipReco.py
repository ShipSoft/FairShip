#!/usr/bin/env python
# SPDX-License-Identifier: LGPL-3.0-or-later
# SPDX-FileCopyrightText: Copyright CERN for the benefit of the SHiP Collaboration

from argparse import ArgumentParser

withHists = True

import resource


def mem_monitor() -> None:
    # Getting virtual memory size
    pid = os.getpid()
    with open(os.path.join("/proc", str(pid), "status")) as f:
        lines = f.readlines()
    _vmsize = [line for line in lines if line.startswith("VmSize")][0]
    vmsize = int(_vmsize.split()[1])
    # Getting physical memory size
    pmsize = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print(f"memory: virtual = {vmsize / 1.0e3:5.2F} MB  physical = {pmsize / 1.0e3:5.2F} MB")


import os
import warnings

import global_variables
import ROOT
import rootUtils as ut
import shipRoot_conf

shipRoot_conf.configure()

parser = ArgumentParser()

parser.add_argument("-f", "--inputFile", dest="inputFile", help="Input file", required=True)
parser.add_argument(
    "-n", "--nEvents", dest="nEvents", help="Number of events to reconstruct", required=False, default=999999, type=int
)
parser.add_argument("-g", "--geoFile", dest="geoFile", help="ROOT geofile", required=True)
parser.add_argument(
    "--noVertexing", dest="noVertexing", help="switch off vertexing", required=False, action="store_true"
)
parser.add_argument(
    "--noStrawSmearing",
    dest="withNoStrawSmearing",
    help="no smearing of distance to wire, default on",
    required=False,
    action="store_true",
)
parser.add_argument(
    "--withT0", dest="withT0", help="simulate arbitrary T0 and correct for it", required=False, action="store_true"
)
parser.add_argument(
    "-i",
    "--firstEvent",
    dest="firstEvent",
    help="First event of input file to use",
    required=False,
    default=0,
    type=int,
)
parser.add_argument(
    "--patRec",
    dest="patRec",
    help="Options for pattern recognition. \n\
           Segments (default)        : drift-circle segments matched across the magnet, requires --trackFitter acts.\n\
           Truth                     : MC truth hit assignment -- for simulation only, requires --trackFitter acts.\n\
           FH                        : Hough transform (deprecated).\n\
           AR                        : Artificial retina (deprecated, default with --trackFitter genfit).\n\
      TemplateMatching               : Tracks are searched for based on the template: track seed + hits within a window around the seed (deprecated).",
    required=False,
    choices=["FH", "AR", "TemplateMatching", "Truth", "Segments"],
    default=None,
)
parser.add_argument(
    "--trackFitter",
    dest="trackFitter",
    help="Track fitter to use. \n\
           acts (default)            : writes RecoTracks/RecoVertices/Particles branches.\n\
           genfit (deprecated)       : writes FitTracks/goodTracks branches.",
    required=False,
    choices=["genfit", "acts"],
    default="acts",
)
parser.add_argument(
    "--actsGeometry",
    dest="actsGeometry",
    help="Geometry the ACTS fit propagates through. \n\
           direct (default)          : only the straws of the track candidate.\n\
           gen3                      : ACTS tracking geometry built from the geofile.",
    required=False,
    choices=["direct", "gen3"],
    default="direct",
)
parser.add_argument("-dy", dest="dy", help="Max height of tank", required=False, default=None, type=int)
parser.add_argument("--Debug", dest="Debug", help="Switch on debugging", required=False, action="store_true")
parser.add_argument(
    "--caloScoringPlanePID",
    dest="caloScoringPlanePID",
    help="YAML file with energy-dependent electron/hadron/muon confusion matrices for the scoring plane "
    "(format: CaloScoringPlane/README.md, provided: geometry/caloScoringPlane_pid_provided.yaml); default: perfect PID",
    required=False,
    default=None,
)
parser.add_argument(
    "--validation",
    dest="validation",
    help="Print reconstruction validation summary after finishing",
    required=False,
    action="store_true",
)
options = parser.parse_args()
if options.patRec is None:
    options.patRec = "Segments" if options.trackFitter == "acts" else "AR"
if options.trackFitter == "genfit":
    warnings.warn(
        "GenFit tracking and vertexing (--trackFitter genfit) are deprecated and will be removed, "
        "use --trackFitter acts",
        FutureWarning,
        stacklevel=1,
    )
if options.patRec in ("FH", "AR", "TemplateMatching"):
    warnings.warn(
        f"--patRec {options.patRec} is deprecated and will be removed, use --patRec Segments with --trackFitter acts",
        FutureWarning,
        stacklevel=1,
    )
if options.patRec in ("Truth", "Segments") and options.trackFitter != "acts":
    parser.error(f"--patRec {options.patRec} requires --trackFitter acts")
if options.actsGeometry != "direct" and options.trackFitter != "acts":
    parser.error(f"--actsGeometry {options.actsGeometry} requires --trackFitter acts")
vertexing = not options.noVertexing


# need to figure out which geometry was used, only needed if no geo file
dy = options.dy
if not options.dy:
    # try to extract from input file name
    tmp = options.inputFile.split(".")
    try:
        dy = float(tmp[1] + "." + tmp[2])
    except (ValueError, IndexError):
        dy = None

print(
    "configured to process ",
    options.nEvents,
    " events from ",
    options.inputFile,
    " starting with event ",
    options.firstEvent,
    " with option Yheight = ",
    dy,
    " with vertexing",
    vertexing,
    " and pattern reco ",
    options.patRec,
    " and track fitter ",
    options.trackFitter,
)
# Determine output filename (will contain only digi/reco branches)
if not options.inputFile.find("_rec.root") < 0:
    outFile = options.inputFile
    options.inputFile = outFile.replace("_rec.root", ".root")
else:
    outFile = options.inputFile.replace(".root", "_rec.root")
    # outfile should be in local directory
    tmp = outFile.split("/")
    outFile = tmp[len(tmp) - 1]

if not options.geoFile:
    tmp = options.inputFile.replace("ship.", "geofile_full.")
    options.geoFile = tmp.replace("_rec", "")

fgeo = ROOT.TFile.Open(options.geoFile)
geoMat = ROOT.genfit.TGeoMaterialInterface()  # if only called in ShipDigiReco -> crash, reason unknown

from ShipGeoConfig import load_from_root_file

# load Shipgeo dictionary
ShipGeo = load_from_root_file(fgeo, "ShipGeo")

h = {}
if withHists:
    ut.bookHist(h, "distu", "distance to wire", 100, 0.0, 5.0)
    ut.bookHist(h, "distv", "distance to wire", 100, 0.0, 5.0)
    ut.bookHist(h, "disty", "distance to wire", 100, 0.0, 5.0)
    ut.bookHist(h, "nmeas", "nr measurements", 100, 0.0, 50.0)
    ut.bookHist(h, "chi2", "Chi2/DOF", 100, 0.0, 20.0)

import shipDet_conf

run = ROOT.FairRunSim()
run.SetName("TGeant4")  # Transport engine
import tempfile

sink = ROOT.FairRootFileSink(tempfile.mktemp(suffix=".root"))
run.SetSink(sink)
ROOT.SetOwnership(sink, False)  # C++ FairRun takes ownership
run.SetUserConfig("g4Config_basic.C")  # geant4 transport not used, only needed for creating VMC field
rtdb = run.GetRuntimeDb()
# -----Create geometry----------------------------------------------
modules = shipDet_conf.configure(run, ShipGeo)
# run.Init()
sGeo = fgeo["FAIRGeom"]
import geomGeant4

fieldMaker = None
if hasattr(ShipGeo.Bfield, "fieldMap"):
    fieldMaker = geomGeant4.addVMCFields(ShipGeo, "", True, withVirtualMC=False)

# make global variables
global_variables.debug = options.Debug
global_variables.fieldMaker = fieldMaker
global_variables.withT0 = options.withT0
global_variables.patRec = options.patRec
global_variables.trackFitter = options.trackFitter
global_variables.actsGeometry = options.actsGeometry
global_variables.vertexing = vertexing
global_variables.ShipGeo = ShipGeo
global_variables.modules = modules
global_variables.withNoStrawSmearing = options.withNoStrawSmearing
global_variables.h = h
global_variables.iEvent = 0
global_variables.caloScoringPlanePIDFile = options.caloScoringPlanePID

# import reco tasks
import shipDigiReco

SHiP = shipDigiReco.ShipDigiReco(options.inputFile, outFile, fgeo, validation=options.validation)
nEntries = SHiP.sTree.GetEntries()
# main loop
for global_variables.iEvent in range(options.firstEvent, min(nEntries, options.firstEvent + options.nEvents)):
    if global_variables.iEvent % 1000 == 0 or global_variables.debug:
        print("event ", global_variables.iEvent)
    rc = SHiP.sTree.GetEvent(global_variables.iEvent)
    SHiP.digitize()
    SHiP.reconstruct()
    SHiP.recoTree.Fill()
# memory monitoring
# mem_monitor()
# end loop over events
SHiP.finish()
