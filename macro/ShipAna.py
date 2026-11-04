# SPDX-License-Identifier: LGPL-3.0-or-later
# SPDX-FileCopyrightText: Copyright CERN for the benefit of the SHiP Collaboration

# example for accessing smeared hits and fitted tracks
import itertools
from argparse import ArgumentParser

import decorators
import ROOT
import rootUtils as ut
import shipRoot_conf
import shipunit as u
from mc_truth import find_signal_track, signal_weight
from ShipGeoConfig import load_from_root_file

shipRoot_conf.configure()
decorators.apply_decorators()
PDG = ROOT.TDatabasePDG.Instance()

chi2CutOff = 4.0
fiducialCut = False
measCutFK = 25
measCutPR = 22
docaCut = 2.0

parser = ArgumentParser()

parser.add_argument("-f", "--inputFile", dest="inputFile", help="Input file (MC simulation)", required=True)
parser.add_argument(
    "-r", "--recoFile", dest="recoFile", help="Reconstruction file (will be used as friend tree)", required=False
)
parser.add_argument(
    "-n", "--nEvents", dest="nEvents", help="Number of events to analyze", required=False, default=999999, type=int
)
parser.add_argument("-g", "--geoFile", dest="geoFile", help="ROOT geofile", required=True)
parser.add_argument("--Debug", dest="Debug", help="Switch on debugging", required=False, action="store_true")
options = parser.parse_args()

# Determine reconstruction file
if not options.recoFile:
    # Default: replace .root with _rec.root, or if already _rec.root use as-is
    if options.inputFile.find("_rec.root") > 0:
        options.recoFile = options.inputFile
        options.inputFile = options.inputFile.replace("_rec.root", ".root")
    else:
        options.recoFile = options.inputFile.replace(".root", "_rec.root")

# Open MC simulation file
if not options.inputFile.find(",") < 0:
    sTree = ROOT.TChain("cbmsim")
    recoChain = ROOT.TChain("ship_reco_sim")
    for x in options.inputFile.split(","):
        sTree.AddFile(x)
    for x in options.recoFile.split(","):
        recoChain.AddFile(x)
    sTree.AddFriend(recoChain)
else:
    f = ROOT.TFile(options.inputFile)
    sTree = f["cbmsim"]
    # Add reconstruction data as friend tree
    sTree.AddFriend("ship_reco_sim", options.recoFile)

from shipTrackAccess import track_info, uses_acts

# reco file written with --trackFitter acts (RecoTracks) or genfit (FitTracks)?
actsMode = uses_acts(sTree)

if not options.geoFile:
    options.geoFile = options.inputFile.replace("ship.", "geofile_full.").replace("_rec.", ".")
fgeo = ROOT.TFile(options.geoFile)

# new geofile, load Shipgeo dictionary written by run_simScript.py
ShipGeo = load_from_root_file(fgeo, "ShipGeo")
dy = ShipGeo.Yheight / u.m

# -----Create geometry----------------------------------------------
import shipDet_conf

run = ROOT.FairRunSim()
run.SetName("TGeant4")  # Transport engine
import tempfile

sink = ROOT.FairRootFileSink(tempfile.mktemp(suffix=".root"))
run.SetSink(sink)
ROOT.SetOwnership(sink, False)  # C++ FairRun takes ownership
run.SetUserConfig("g4Config_basic.C")  # geant4 transport not used, only needed for the mag field
rtdb = run.GetRuntimeDb()
# -----Create geometry----------------------------------------------
modules = shipDet_conf.configure(run, ShipGeo)

import geomGeant4

if hasattr(ShipGeo.Bfield, "fieldMap"):
    fieldMaker = geomGeant4.addVMCFields(ShipGeo, "", True, withVirtualMC=False)
else:
    print("no fieldmap given, geofile too old, not anymore support")
    exit(-1)
sGeo = fgeo["FAIRGeom"]
geoMat = ROOT.genfit.TGeoMaterialInterface()
ROOT.genfit.MaterialEffects.getInstance().init(geoMat)
ROOT.SetOwnership(geoMat, False)  # genfit::MaterialEffects singleton takes ownership
bfield = ROOT.genfit.FairShipFields()
bfield.setField(fieldMaker.getGlobalField())
fM = ROOT.genfit.FieldManager.getInstance()
fM.init(bfield)
ROOT.SetOwnership(bfield, False)  # genfit::FieldManager singleton takes ownership

volDict = {}
i = 0
for x in ROOT.gGeoManager.GetListOfVolumes():
    volDict[i] = x.GetName()
    i += 1

# prepare veto decisions
import shipVeto

veto = shipVeto.Task(sTree)
vetoDets = {}
h = {}
ut.bookHist(h, "delPOverP", "delP / P", 400, 0.0, 200.0, 100, -0.5, 0.5)
ut.bookHist(h, "pullPOverPx", "delPx / sigma", 400, 0.0, 200.0, 100, -3.0, 3.0)
ut.bookHist(h, "pullPOverPy", "delPy / sigma", 400, 0.0, 200.0, 100, -3.0, 3.0)
ut.bookHist(h, "pullPOverPz", "delPz / sigma", 400, 0.0, 200.0, 100, -3.0, 3.0)
ut.bookHist(h, "delPOverP2", "delP / P chi2/nmeas<" + str(chi2CutOff), 400, 0.0, 200.0, 100, -0.5, 0.5)
ut.bookHist(h, "delPOverPz", "delPz / Pz", 400, 0.0, 200.0, 100, -0.5, 0.5)
ut.bookHist(h, "delPOverP2z", "delPz / Pz chi2/nmeas<" + str(chi2CutOff), 400, 0.0, 200.0, 100, -0.5, 0.5)
ut.bookHist(h, "chi2", "chi2/nmeas after trackfit", 100, 0.0, 10.0)
ut.bookHist(h, "prob", "prob(chi2)", 100, 0.0, 1.0)
ut.bookHist(h, "IP", "Impact Parameter", 100, 0.0, 10.0)
ut.bookHist(h, "Vzresol", "Vz reco - true [cm]", 100, -50.0, 50.0)
ut.bookHist(h, "Vxresol", "Vx reco - true [cm]", 100, -10.0, 10.0)
ut.bookHist(h, "Vyresol", "Vy reco - true [cm]", 100, -10.0, 10.0)
ut.bookHist(h, "Vzpull", "Vz pull", 100, -5.0, 5.0)
ut.bookHist(h, "Vxpull", "Vx pull", 100, -5.0, 5.0)
ut.bookHist(h, "Vypull", "Vy pull", 100, -5.0, 5.0)
ut.bookHist(h, "Doca", "Doca between two tracks", 100, 0.0, 10.0)
for x in ["", "_pi0"]:
    ut.bookHist(h, "IP0" + x, "Impact Parameter to target", 100, 0.0, 100.0)
    ut.bookHist(h, "IP0x" + x, "Impact Parameter to target, x component", 100, -100.0, 100.0)
    ut.bookHist(h, "IP0y" + x, "Impact Parameter to target, y component", 100, -100.0, 100.0)
    ut.bookHist(h, "IP0/mass" + x, "Impact Parameter to target vs mass", 100, 0.0, 2.0, 100, 0.0, 100.0)
    ut.bookHist(h, "HNL" + x, "reconstructed Mass", 500, 0.0, 2.0)
ut.bookHist(h, "HNLw", "reconstructed Mass with weights", 500, 0.0, 2.0)
ut.bookHist(h, "meas", "number of measurements", 40, -0.5, 39.5)
ut.bookHist(h, "meas2", "number of measurements, fitted track", 40, -0.5, 39.5)
ut.bookHist(h, "measVSchi2", "number of measurements vs chi2/meas", 40, -0.5, 39.5, 100, 0.0, 10.0)
ut.bookHist(h, "distu", "distance to wire", 100, 0.0, 1.0)
ut.bookHist(h, "distv", "distance to wire", 100, 0.0, 1.0)
ut.bookHist(h, "disty", "distance to wire", 100, 0.0, 1.0)
ut.bookHist(h, "meanhits", "mean number of hits / track", 50, -0.5, 49.5)

ut.bookHist(h, "extrapTimeDetX", "extrapolation to TimeDet X", 100, -10.0, 10.0)
ut.bookHist(h, "extrapTimeDetY", "extrapolation to TimeDet Y", 100, -10.0, 10.0)

ut.bookHist(h, "oa", "cos opening angle", 100, 0.999, 1.0)
# potential Veto detectors
ut.bookHist(h, "nrtracks", "nr of tracks in signal selected", 10, -0.5, 9.5)
ut.bookHist(h, "nrSBT", "nr of hits in SBT", 100, -0.5, 99.5)

import TrackExtrapolateTool


def VertexError(t1, t2, PosDir, CovMat, scalFac):
    # with improved Vx x,y resolution
    a, u = PosDir[t1]["position"], PosDir[t1]["direction"]
    c, v = PosDir[t2]["position"], PosDir[t2]["direction"]
    Vsq = v.Dot(v)
    Usq = u.Dot(u)
    UV = u.Dot(v)
    ca = c - a
    denom = Usq * Vsq - UV**2
    tmp2 = Vsq * u - UV * v
    Va = ca.Dot(tmp2) / denom
    tmp2 = UV * u - Usq * v
    Vb = ca.Dot(tmp2) / denom
    X = (a + c + Va * u + Vb * v) * 0.5
    l1 = a - X + u * Va  # l2 = c - X + v*Vb
    dist = 2.0 * ROOT.TMath.Sqrt(l1.Dot(l1))
    T = ROOT.TMatrixD(3, 12)
    for i in range(3):
        for k in range(4):
            for j in range(3):
                KD = 0
                if i == j:
                    KD = 1
                if k == 0 or k == 2:
                    # cova and covc
                    temp = (u[j] * Vsq - v[j] * UV) * u[i] + (u[j] * UV - v[j] * Usq) * v[i]
                    sign = -1
                    if k == 2:
                        sign = +1
                    T[i][3 * k + j] = 0.5 * (KD + sign * temp / denom)
                elif k == 1:
                    # covu
                    aNAZ = denom * (ca[j] * Vsq - v.Dot(ca) * v[j])
                    aZAN = (ca.Dot(u) * Vsq - ca.Dot(v) * UV) * 2 * (u[j] * Vsq - v[j] * UV)
                    bNAZ = denom * (ca[j] * UV + (u.Dot(ca) * v[j]) - 2 * ca.Dot(v) * u[j])
                    bZAN = (ca.Dot(u) * UV - ca.Dot(v) * Usq) * 2 * (u[j] * Vsq - v[j] * UV)
                    T[i][3 * k + j] = 0.5 * (
                        Va * KD + u[i] / denom**2 * (aNAZ - aZAN) + v[i] / denom**2 * (bNAZ - bZAN)
                    )
                elif k == 3:
                    # covv
                    aNAZ = denom * (2 * ca.Dot(u) * v[j] - ca.Dot(v) * u[j] - ca[j] * UV)
                    aZAN = (ca.Dot(u) * Vsq - ca.Dot(v) * UV) * 2 * (v[j] * Usq - u[j] * UV)
                    bNAZ = denom * (ca.Dot(u) * u[j] - ca[j] * Usq)
                    bZAN = (ca.Dot(u) * UV - ca.Dot(v) * Usq) * 2 * (v[j] * Usq - u[j] * UV)
                    T[i][3 * k + j] = 0.5 * (
                        Vb * KD + u[i] / denom**2 * (aNAZ - aZAN) + v[i] / denom**2 * (bNAZ - bZAN)
                    )
    transT = ROOT.TMatrixD(12, 3)
    transT.Transpose(T)
    CovTracks = ROOT.TMatrixD(12, 12)
    tlist = [t1, t2]
    for k in range(2):
        for i in range(6):
            for j in range(6):
                xfac = 1.0
                if i > 2:
                    xfac = scalFac[tlist[k]]
                if j > 2:
                    xfac = xfac * scalFac[tlist[k]]
                CovTracks[i + k * 6][j + k * 6] = CovMat[tlist[k]][i][j] * xfac
                # if i==5 or j==5 :  CovMat[tlist[k]][i][j] = 0 # ignore error on z-direction
    tmp = ROOT.TMatrixD(3, 12)
    tmp.Mult(T, CovTracks)
    covX = ROOT.TMatrixD(3, 3)
    covX.Mult(tmp, transT)
    return X, covX, dist


from array import array


def dist2InnerWall(X, Y, Z):
    dist = 0
    # return distance to inner wall perpendicular to z-axis, if outside decayVolume return 0.
    node = sGeo.FindNode(X, Y, Z)
    if "decay_medium" not in node.GetName():
        return dist
    start = array("d", [X, Y, Z])
    nsteps = 8
    dalpha = 2 * ROOT.TMath.Pi() / nsteps
    X**2 + Y**2
    minDistance = 100 * u.m
    for n in range(nsteps):
        alpha = n * dalpha
        sdir = array("d", [ROOT.TMath.Sin(alpha), ROOT.TMath.Cos(alpha), 0.0])
        node = sGeo.InitTrack(start, sdir)
        sGeo.FindNextBoundary()
        distance = sGeo.GetStep()
        if distance < minDistance:
            minDistance = distance
    return minDistance


def isInFiducial(X, Y, Z) -> bool:
    if not fiducialCut:
        return True
    if ShipGeo.TrackStation1.z < Z:
        return False
    # typical x,y Vx resolution for exclusive HNL decays 0.3cm,0.15cm (gaussian width)
    return not dist2InnerWall(X, Y, Z) < 5 * u.cm


#
def _vect3(v):
    """Spatial part of a TLorentzVector, or the TVector3 itself."""
    return v.Vect() if hasattr(v, "Vect") else v


def ImpactParameterVector(point, tPos, tMom):
    """Vector from the line through tPos along tMom to point, at closest approach."""
    direction = _vect3(tMom).Unit()
    offset = _vect3(point) - _vect3(tPos)
    return offset - offset.Dot(direction) * direction


def ImpactParameter(point, tPos, tMom):
    return ImpactParameterVector(point, tPos, tMom).Mag()


#
def checkHNLorigin(sTree) -> bool:
    flag = True
    if not fiducialCut:
        return flag
    flag = False
    # only makes sense for signal == HNL
    hnlkey = -1
    for n in range(len(sTree.MCTrack)):
        mo = sTree.MCTrack[n].GetMotherId()
        if mo < 0 or mo >= len(sTree.MCTrack):
            continue
        if abs(sTree.MCTrack[mo].GetPdgCode()) == 9900015:
            hnlkey = n
            break
    if hnlkey < 0:
        ut.reportError("ShipAna: checkHNLorigin, no HNL found")
    elif hnlkey >= len(sTree.MCTrack):
        ut.reportError("ShipAna: checkHNLorigin, HNL key out of bounds")
    else:
        # MCTrack after HNL should be first daughter
        theHNLVx = sTree.MCTrack[hnlkey]
        X, Y, Z = theHNLVx.GetStartX(), theHNLVx.GetStartY(), theHNLVx.GetStartZ()
        if isInFiducial(X, Y, Z):
            flag = True
    return flag


def checkFiducialVolume(sTree, tkey: int, dy) -> bool:
    # extrapolate track to middle of magnet and check if in decay volume
    inside = True
    if not fiducialCut:
        return True
    if actsMode:
        pos = ROOT.TVector3()
        rc = sTree.RecoTracks[tkey].ExtrapolateToZ(ShipGeo.Bfield.z, pos)
        if not rc:
            return False
        if not dist2InnerWall(pos[0], pos[1], pos[2]) > 0:
            return False
        return inside
    fT = sTree.FitTracks[tkey]
    rc, pos, _mom = TrackExtrapolateTool.extrapolateToPlane(fT, ShipGeo.Bfield.z)
    if not rc:
        return False
    if not dist2InnerWall(pos.X(), pos.Y(), pos.Z()) > 0:
        return False
    return inside


def getPtruthFirst(sTree, mcPartKey):
    Ptruth, Ptruthx, Ptruthy, Ptruthz = -1.0, -1.0, -1.0, -1.0
    for ahit in sTree.strawtubesPoint:
        if ahit.GetTrackID() == mcPartKey:
            Ptruthx, Ptruthy, Ptruthz = ahit.GetPx(), ahit.GetPy(), ahit.GetPz()
            Ptruth = ROOT.TMath.Sqrt(Ptruthx**2 + Ptruthy**2 + Ptruthz**2)
            break
    return Ptruth, Ptruthx, Ptruthy, Ptruthz


def access2SmearedHits(ev, TrackingHits, MCTracks) -> None:
    key = 0
    for ahit in ev.SmearedHits.GetObject():
        print(ahit[0], ahit[1], ahit[2], ahit[3], ahit[4], ahit[5], ahit[6])
        # follow link to true MCHit
        mchit = TrackingHits[key]
        mctrack = MCTracks[mchit.GetTrackID()]
        print(mchit.GetZ(), mctrack.GetP(), mctrack.GetPdgCode())
        key += 1


def myVertex(t1, t2, PosDir):
    # closest distance between two tracks
    # d = |pq . u x v|/|u x v|
    a = ROOT.TVector3(PosDir[t1][0](0), PosDir[t1][0](1), PosDir[t1][0](2))
    u = ROOT.TVector3(PosDir[t1][1](0), PosDir[t1][1](1), PosDir[t1][1](2))
    c = ROOT.TVector3(PosDir[t2][0](0), PosDir[t2][0](1), PosDir[t2][0](2))
    v = ROOT.TVector3(PosDir[t2][1](0), PosDir[t2][1](1), PosDir[t2][1](2))
    pq = a - c
    uCrossv = u.Cross(v)
    dist = pq.Dot(uCrossv) / (uCrossv.Mag() + 1e-8)
    # u.a - u.c + s*|u|**2 - u.v*t    = 0
    # v.a - v.c + s*v.u    - t*|v|**2 = 0
    E = u.Dot(a) - u.Dot(c)
    F = v.Dot(a) - v.Dot(c)
    A, B = u.Mag2(), -u.Dot(v)
    C, D = u.Dot(v), -v.Mag2()
    t = -(C * E - A * F) / (B * C - A * D)
    X = c.x() + v.x() * t
    Y = c.y() + v.y() * t
    Z = c.z() + v.z() * t
    return X, Y, Z, abs(dist)


def RedoVertexing(t1, t2):
    PosDir = {}
    for tr in [t1, t2]:
        xx = sTree.FitTracks[tr].getFittedState()
        PosDir[tr] = [xx.getPos(), xx.getDir()]
    xv, yv, zv, doca = myVertex(t1, t2, PosDir)
    # as we have learned, need iterative procedure
    dz = 99999.0
    reps, states, newPosDir = {}, {}, {}
    rc = True
    step = 0
    while dz > 0.1:
        zBefore = zv
        newPos = ROOT.TVector3(xv, yv, zv)
        # make a new rep for track 1,2
        for tr in [t1, t2]:
            xx = sTree.FitTracks[tr].getFittedState()
            reps[tr] = ROOT.genfit.RKTrackRep(xx.getPDG())
            states[tr] = ROOT.genfit.StateOnPlane(reps[tr])
            reps[tr].setPosMom(states[tr], xx.getPos(), xx.getMom())
            try:
                reps[tr].extrapolateToPoint(states[tr], newPos, False)
            except Exception:
                print("SHiPAna: extrapolation did not work")
                rc = False
                break
            newPosDir[tr] = [reps[tr].getPos(states[tr]), reps[tr].getDir(states[tr])]
        if not rc:
            break
        xv, yv, zv, doca = myVertex(t1, t2, newPosDir)
        dz = abs(zBefore - zv)
        step += 1
        if step > 10:
            print("abort iteration, too many steps, pos=", xv, yv, zv, " doca=", doca, "z before and dz", zBefore, dz)
            rc = False
            break
    if not rc:
        return xv, yv, zv, doca, -1  # extrapolation failed, makes no sense to continue
    LV = {}
    for tr in [t1, t2]:
        mom = reps[tr].getMom(states[tr])
        # tracks are always fitted under the muon hypothesis (+-13)
        pid = abs(states[tr].getPDG())
        _pdg_particle = ut.get_particle(pid)
        mass = _pdg_particle.Mass()
        E = ROOT.TMath.Sqrt(mass * mass + mom.Mag2())
        LV[tr] = ROOT.TLorentzVector()
        LV[tr].SetPxPyPzE(mom.x(), mom.y(), mom.z(), E)
    HNLMom = LV[t1] + LV[t2]
    return xv, yv, zv, doca, HNLMom


def fitSingleGauss(x: str, ba: float | None = None, be: float | None = None) -> None:
    name = "myGauss_" + x
    myGauss = h[x].GetListOfFunctions().FindObject(name)
    if not myGauss:
        if not ba:
            ba = h[x].GetBinCenter(1)
        if not be:
            be = h[x].GetBinCenter(h[x].GetNbinsX())
        bw = h[x].GetBinWidth(1)
        mean = h[x].GetMean()
        sigma = h[x].GetRMS()
        norm = h[x].GetEntries() * 0.3
        myGauss = ROOT.TF1(name, "[0]*" + str(bw) + "/([2]*sqrt(2*pi))*exp(-0.5*((x-[1])/[2])**2)+[3]", 4)
        myGauss.SetParameter(0, norm)
        myGauss.SetParameter(1, mean)
        myGauss.SetParameter(2, sigma)
        myGauss.SetParameter(3, 1.0)
        myGauss.SetParName(0, "Signal")
        myGauss.SetParName(1, "Mean")
        myGauss.SetParName(2, "Sigma")
        myGauss.SetParName(3, "bckgr")
    if h[x].GetEntries() > 0:
        h[x].Fit(myGauss, "", "", ba, be)


def match2HNL(p, signal_id) -> bool:
    matched = False
    if signal_id is None:
        return matched
    hnlKey = []
    daughters = list(p.GetDaughters())
    for t in daughters:
        mcp = sTree.fitTrack2MC[t]
        # Walk up the MC mother chain looking for the signal particle.
        while mcp > -0.5:
            if mcp >= len(sTree.MCTrack):
                break
            if mcp == signal_id:
                hnlKey.append(mcp)
                break
            mcp = sTree.MCTrack[mcp].GetMotherId()
    # Every daughter comes from the signal particle
    if len(hnlKey) == len(daughters):
        matched = True
    return matched


def makePlots() -> None:
    ut.bookCanvas(h, key="strawanalysis", title="Distance to wire and mean nr of hits", nx=1200, ny=600, cx=3, cy=1)
    cv = h["strawanalysis"].cd(1)
    h["disty"].Draw()
    h["distu"].Draw("same")
    h["distv"].Draw("same")
    cv = h["strawanalysis"].cd(2)
    h["meanhits"].Draw()
    cv = h["strawanalysis"].cd(3)
    h["meas2"].Draw()
    ut.bookCanvas(h, key="fitresults", title="Fit Results", nx=1600, ny=1200, cx=2, cy=2)
    cv = h["fitresults"].cd(1)
    h["delPOverPz"].Draw("box")
    cv = h["fitresults"].cd(2)
    cv.SetLogy(1)
    h["prob"].Draw()
    cv = h["fitresults"].cd(3)
    h["delPOverPz_proj"] = h["delPOverPz"].ProjectionY()
    ROOT.gStyle.SetOptFit(11111)
    h["delPOverPz_proj"].Draw()
    if h["delPOverPz_proj"].GetEntries() > 0:
        h["delPOverPz_proj"].Fit("gaus")
    cv = h["fitresults"].cd(4)
    h["delPOverP2z_proj"] = h["delPOverP2z"].ProjectionY()
    h["delPOverP2z_proj"].Draw()
    fitSingleGauss("delPOverP2z_proj")
    h["fitresults"].Print("fitresults.gif")
    for x in ["", "_pi0"]:
        ut.bookCanvas(h, key="fitresults2" + x, title="Fit Results " + x, nx=1600, ny=1200, cx=2, cy=2)
        cv = h["fitresults2" + x].cd(1)
        if x == "":
            h["Doca"].SetXTitle("closest distance between 2 tracks   [cm]")
            h["Doca"].SetYTitle("N/1mm")
            h["Doca"].Draw()
        else:
            h["pi0Mass"].SetXTitle("#gamma #gamma invariant mass   [GeV/c^{2}]")
            h["pi0Mass"].SetYTitle("N/" + str(int(h["pi0Mass"].GetBinWidth(1) * 1000)) + "MeV")
            h["pi0Mass"].Draw()
            if h["pi0Mass"].GetEntries() > 0:
                h["pi0Mass"].Fit("gaus", "S", "", 0.08, 0.19)
        cv = h["fitresults2" + x].cd(2)
        h["IP0" + x].SetXTitle("impact parameter to p-target   [cm]")
        h["IP0" + x].SetYTitle("N/1cm")
        h["IP0" + x].Draw()
        cv = h["fitresults2" + x].cd(3)
        h["HNL" + x].SetXTitle("inv. mass  [GeV/c^{2}]")
        h["HNL" + x].SetYTitle("N/4MeV/c2")
        h["HNL" + x].Draw()
        fitSingleGauss("HNL" + x, 0.9, 1.1)
        cv = h["fitresults2" + x].cd(4)
        h["IP0/mass" + x].SetXTitle("inv. mass  [GeV/c^{2}]")
        h["IP0/mass" + x].SetYTitle("IP [cm]")
        h["IP0/mass" + x].Draw("colz")
        h["fitresults2" + x].Print("fitresults2" + x + ".gif")
    ut.bookCanvas(h, key="vxpulls", title="Vertex resol and pulls", nx=1600, ny=1200, cx=3, cy=2)
    cv = h["vxpulls"].cd(4)
    h["Vxpull"].Draw()
    cv = h["vxpulls"].cd(5)
    h["Vypull"].Draw()
    cv = h["vxpulls"].cd(6)
    h["Vzpull"].Draw()
    cv = h["vxpulls"].cd(1)
    h["Vxresol"].Draw()
    cv = h["vxpulls"].cd(2)
    h["Vyresol"].Draw()
    cv = h["vxpulls"].cd(3)
    h["Vzresol"].Draw()
    ut.bookCanvas(h, key="trpulls", title="momentum pulls", nx=1600, ny=600, cx=3, cy=1)
    cv = h["trpulls"].cd(1)
    h["pullPOverPx_proj"] = h["pullPOverPx"].ProjectionY()
    h["pullPOverPx_proj"].Draw()
    cv = h["trpulls"].cd(2)
    h["pullPOverPy_proj"] = h["pullPOverPy"].ProjectionY()
    h["pullPOverPy_proj"].Draw()
    cv = h["trpulls"].cd(3)
    h["pullPOverPz_proj"] = h["pullPOverPz"].ProjectionY()
    h["pullPOverPz_proj"].Draw()
    ut.bookCanvas(h, key="vetodecisions", title="Veto Detectors", nx=1600, ny=600, cx=2, cy=1)
    cv = h["vetodecisions"].cd(1)
    cv.SetLogy(1)
    h["nrtracks"].Draw()
    cv = h["vetodecisions"].cd(2)
    cv.SetLogy(1)
    h["nrSBT"].Draw()
    #
    print("finished making plots")


# start event loop
def myEventLoop(n: int) -> None:
    rc = sTree.GetEntry(n)
    # check if tracks are made from real pattern recognition
    measCut = measCutFK
    if sTree.GetBranch("FitTracks_PR"):
        sTree.FitTracks = sTree.FitTracks_PR
        measCut = measCutPR
    if sTree.GetBranch("fitTrack2MC_PR"):
        sTree.fitTrack2MC = sTree.fitTrack2MC_PR
    if sTree.GetBranch("Particles_PR"):
        sTree.Particles = sTree.Particles_PR
    if not checkHNLorigin(sTree):
        return
    wg = signal_weight(sTree.MCTrack)
    signal_id = find_signal_track(sTree.MCTrack)

    # make some straw hit analysis
    hitlist = {}
    for ahit in sTree.strawtubesPoint:
        detID = ahit.GetDetectorID()
        top = ROOT.TVector3()
        bot = ROOT.TVector3()
        modules["strawtubes"].StrawEndPoints(detID, bot, top)
        dw = ahit.dist2Wire()
        if detID < 50000000:
            if abs(top.y()) == abs(bot.y()):
                h["disty"].Fill(dw)
            if abs(top.y()) > abs(bot.y()):
                h["distu"].Fill(dw)
            if abs(top.y()) < abs(bot.y()):
                h["distv"].Fill(dw)
        #
        trID = ahit.GetTrackID()
        if not trID < 0:
            if trID in hitlist:
                hitlist[trID] += 1
            else:
                hitlist[trID] = 1
    for tr in hitlist:
        h["meanhits"].Fill(hitlist[tr])
    key = -1
    for atrack in sTree.RecoTracks if actsMode else sTree.FitTracks:
        key += 1
        # kill tracks outside fiducial volume
        if not checkFiducialVolume(sTree, key, dy):
            continue
        info = track_info(atrack, actsMode)
        nmeas = info.ndf
        h["meas"].Fill(nmeas)
        if not info.converged:
            continue
        h["meas2"].Fill(nmeas)
        if nmeas < measCut:
            continue
        # needs different study why fit has not converged, continue with fitted tracks
        rchi2 = info.chi2
        prob = ROOT.TMath.Prob(rchi2, int(nmeas))
        h["prob"].Fill(prob)
        chi2 = rchi2 / nmeas
        h["chi2"].Fill(chi2, wg)
        h["measVSchi2"].Fill(info.n_points, chi2)
        # mom and the sigma_p* are set together, but guard each so the fitted
        # quantities are known to be present for the rest of the loop body
        if info.mom is None or info.sigma_px is None or info.sigma_py is None or info.sigma_pz is None:
            continue
        P = info.mom.Mag()
        Px, Py, Pz = info.mom.X(), info.mom.Y(), info.mom.Z()
        if len(sTree.fitTrack2MC) - 1 < key:
            continue
        mcPartKey = sTree.fitTrack2MC[key]
        if mcPartKey < 0 or mcPartKey >= len(sTree.MCTrack):
            continue
        mcPart = sTree.MCTrack[mcPartKey]
        mcPart.GetP()
        mcPart.GetPz()
        # get p truth from first strawpoint
        Ptruth, Ptruthx, Ptruthy, Ptruthz = getPtruthFirst(sTree, mcPartKey)
        delPOverP = (Ptruth - P) / Ptruth
        h["delPOverP"].Fill(Ptruth, delPOverP)
        delPOverPz = (1.0 / Ptruthz - 1.0 / Pz) * Ptruthz
        h["pullPOverPx"].Fill(Ptruth, (Ptruthx - Px) / info.sigma_px)
        h["pullPOverPy"].Fill(Ptruth, (Ptruthy - Py) / info.sigma_py)
        h["pullPOverPz"].Fill(Ptruth, (Ptruthz - Pz) / info.sigma_pz)
        h["delPOverPz"].Fill(Ptruthz, delPOverPz)
        if chi2 > chi2CutOff:
            continue
        h["delPOverP2"].Fill(Ptruth, delPOverP)
        h["delPOverP2z"].Fill(Ptruth, delPOverPz)
        # try measure impact parameter
        trackDir = info.dir
        trackPos = info.pos
        if trackDir is None or trackPos is None:
            continue
        vx = ROOT.TVector3()
        mcPart.GetStartVertex(vx)
        t = 0
        for i in range(3):
            t += trackDir(i) * (vx(i) - trackPos(i))
        dist = 0
        for i in range(3):
            dist += (vx(i) - trackPos(i) - t * trackDir(i)) ** 2
        dist = ROOT.TMath.Sqrt(dist)
        h["IP"].Fill(dist)
    # ---
    # per-event veto detector decisions (independent of the reconstructed candidate)
    vetoDets["SBT"] = veto.SBT_decision()
    vetoDets["UBT"] = veto.UBT_decision()
    vetoDets["TRA"] = veto.Track_decision()
    signal_selected = False
    # loop over particles; GenFit particles have two daughters, ACTS ones any
    # number
    for HNL in sTree.Particles:
        daughters = list(HNL.GetDaughters())
        t1 = daughters[0]
        # kill tracks outside fiducial volume, if enabled
        if not all(checkFiducialVolume(sTree, t, dy) for t in daughters):
            continue
        checkMeasurements = True
        # cut on nDOF
        tracks = sTree.RecoTracks if actsMode else sTree.FitTracks
        for tr in daughters:
            nmeas = track_info(tracks[tr], actsMode).ndf
            if nmeas < measCut:
                checkMeasurements = False
        if not checkMeasurements:
            continue
            # check mc matching
        if not match2HNL(HNL, signal_id):
            continue
        HNLPos = ROOT.TLorentzVector()
        HNL.ProductionVertex(HNLPos)
        HNLMom = ROOT.TLorentzVector()
        HNL.Momentum(HNLMom)
        doca = HNL.GetDoca()
        # redo doca calculation
        # xv,yv,zv,doca,HNLMom  = RedoVertexing(t1,t2)
        # if HNLMom == -1: continue
        # check if decay inside decay volume
        if not isInFiducial(HNLPos.X(), HNLPos.Y(), HNLPos.Z()):
            continue
        h["Doca"].Fill(doca)
        if doca > docaCut:
            continue
        tr = ROOT.TVector3(0, 0, ShipGeo.target.z0)

        # look for pi0
        """
    for pi0 in pi0Reco.findPi0(sTree,HNLPos):
       rc = h['pi0Mass'].Fill(pi0.M())
       if abs(pi0.M()-0.135)>0.02: continue
# could also be used for eta, by changing cut
       HNLwithPi0 =  HNLMom + pi0
       dist = ImpactParameter(tr,HNLPos,HNLwithPi0)
       mass = HNLwithPi0.M()
       h['IP0_pi0'].Fill(dist)
       h['IP0/mass_pi0'].Fill(mass,dist)
       h['HNL_pi0'].Fill(mass)
    """

        ip = ImpactParameterVector(tr, HNLPos, HNLMom)
        dist = ip.Mag()
        mass = HNLMom.M()
        h["IP0"].Fill(dist)
        h["IP0x"].Fill(ip.X())
        h["IP0y"].Fill(ip.Y())
        h["IP0/mass"].Fill(mass, dist)
        h["HNL"].Fill(mass)
        h["HNLw"].Fill(mass, wg)
        signal_selected = True
        #
        #   HNL true
        mcTrackIdx = sTree.fitTrack2MC[t1]
        if mcTrackIdx < 0 or mcTrackIdx >= len(sTree.MCTrack):
            continue
        mctrack = sTree.MCTrack[mcTrackIdx]
        h["Vzresol"].Fill((mctrack.GetStartZ() - HNLPos.Z()) / u.cm)
        h["Vxresol"].Fill((mctrack.GetStartX() - HNLPos.X()) / u.cm)
        h["Vyresol"].Fill((mctrack.GetStartY() - HNLPos.Y()) / u.cm)
        PosDir, newPosDir, CovMat, _scalFac = {}, {}, {}, {}
        # opening angle at vertex
        newPos = ROOT.TVector3(HNLPos.X(), HNLPos.Y(), HNLPos.Z())
        if actsMode:
            # momenta smoothed at the vertex, from the vertex the particle was
            # made of; fall back to the track momenta otherwise
            moms = {t: track_info(sTree.RecoTracks[t], actsMode).mom for t in daughters}
            for vtx in sTree.RecoVertices:
                ids = list(vtx.trackIds())
                if set(daughters) <= set(ids):
                    for t in daughters:
                        k = ids.index(t)
                        moms[t] = ROOT.TVector3(vtx.trackPx()[k], vtx.trackPy()[k], vtx.trackPz()[k])
                    break
            momenta = [moms[t] for t in daughters]
        else:
            t2 = daughters[1]
            st1, st2 = sTree.FitTracks[t1].getFittedState(), sTree.FitTracks[t2].getFittedState()
            PosDir[t1] = {"position": st1.getPos(), "direction": st1.getDir(), "momentum": st1.getMom()}
            PosDir[t2] = {"position": st2.getPos(), "direction": st2.getDir(), "momentum": st2.getMom()}
            CovMat[t1] = st1.get6DCov()
            CovMat[t2] = st2.get6DCov()
            rep1, rep2 = ROOT.genfit.RKTrackRep(st1.getPDG()), ROOT.genfit.RKTrackRep(st2.getPDG())
            state1, state2 = ROOT.genfit.StateOnPlane(rep1), ROOT.genfit.StateOnPlane(rep2)
            rep1.setPosMom(state1, st1.getPos(), st1.getMom())
            rep2.setPosMom(state2, st2.getPos(), st2.getMom())
            try:
                rep1.extrapolateToPoint(state1, newPos, False)
                rep2.extrapolateToPoint(state2, newPos, False)
                mom1, mom2 = rep1.getMom(state1), rep2.getMom(state2)
            except Exception:
                mom1, mom2 = st1.getMom(), st2.getMom()
            newPosDir[t1] = {"position": rep1.getPos(state1), "direction": rep1.getDir(state1), "momentum": mom1}
            newPosDir[t2] = {"position": rep2.getPos(state2), "direction": rep2.getDir(state2), "momentum": mom2}
            momenta = [mom1, mom2]
        if any(m is None or not m.Mag() > 0 for m in momenta):
            continue
        # The widest opening angle between two daughters
        oa = min(a.Dot(b) / (a.Mag() * b.Mag()) for a, b in itertools.combinations(momenta, 2))
        h["oa"].Fill(oa)
        #
        covX = HNL.GetCovV()
        dist = HNL.GetDoca()
        h["Vzpull"].Fill((mctrack.GetStartZ() - HNLPos.Z()) / ROOT.TMath.Sqrt(covX[5]))
        h["Vxpull"].Fill((mctrack.GetStartX() - HNLPos.X()) / ROOT.TMath.Sqrt(covX[0]))
        h["Vypull"].Fill((mctrack.GetStartY() - HNLPos.Y()) / ROOT.TMath.Sqrt(covX[3]))

    # fill veto histograms once per event with at least one selected candidate
    if signal_selected:
        h["nrtracks"].Fill(vetoDets["TRA"][2])
        h["nrSBT"].Fill(vetoDets["SBT"][2])

    # check extrapolation to TimeDet if exists
    if hasattr(ShipGeo, "TimeDet"):
        if actsMode:
            pos = ROOT.TVector3()
            for fT in sTree.RecoTracks:
                rc = fT.ExtrapolateToZ(ShipGeo.TimeDet.z, pos)
                if rc:
                    for aPoint in sTree.TimeDetPoint:
                        h["extrapTimeDetX"].Fill(pos[0] - aPoint.GetX())
                        h["extrapTimeDetY"].Fill(pos[1] - aPoint.GetY())
        else:
            for fT in sTree.FitTracks:
                rc, pos, _mom = TrackExtrapolateTool.extrapolateToPlane(fT, ShipGeo.TimeDet.z)
                if rc:
                    for aPoint in sTree.TimeDetPoint:
                        h["extrapTimeDetX"].Fill(pos.X() - aPoint.GetX())
                        h["extrapTimeDetY"].Fill(pos.Y() - aPoint.GetY())


#
def HNLKinematics() -> None:
    HNLorigin = {}
    ut.bookHist(h, "HNLmomNoW", "momentum unweighted", 100, 0.0, 300.0)
    ut.bookHist(h, "HNLmom", "momentum", 100, 0.0, 300.0)
    ut.bookHist(h, "HNLPtNoW", "Pt unweighted", 100, 0.0, 10.0)
    ut.bookHist(h, "HNLPt", "Pt", 100, 0.0, 10.0)
    ut.bookHist(h, "HNLmom_recTracks", "momentum", 100, 0.0, 300.0)
    ut.bookHist(h, "HNLmomNoW_recTracks", "momentum unweighted", 100, 0.0, 300.0)
    for n in range(sTree.GetEntries()):
        sTree.GetEntry(n)
        for hnlkey in [1, 2]:
            if hnlkey >= len(sTree.MCTrack):
                continue
            if abs(sTree.MCTrack[hnlkey].GetPdgCode()) == 9900015:
                theHNL = sTree.MCTrack[hnlkey]
                wg = theHNL.GetWeight()
                if not wg > 0.0:
                    wg = 1.0
                if hnlkey - 1 < 0 or hnlkey - 1 >= len(sTree.MCTrack):
                    continue
                idMother = abs(sTree.MCTrack[hnlkey - 1].GetPdgCode())
                if idMother not in HNLorigin:
                    HNLorigin[idMother] = 0
                HNLorigin[idMother] += wg
                P = theHNL.GetP()
                Pt = theHNL.GetPt()
                h["HNLmom"].Fill(P, wg)
                h["HNLmomNoW"].Fill(P)
                h["HNLPt"].Fill(Pt, wg)
                h["HNLPtNoW"].Fill(Pt)
                for HNL in sTree.Particles:
                    tracks = sTree.RecoTracks if actsMode else sTree.FitTracks
                    for tr in HNL.GetDaughters():
                        info = track_info(tracks[tr], actsMode)
                        if info.mom is None:
                            continue
                        Prec = info.mom.Mag()
                        h["HNLmom_recTracks"].Fill(Prec, wg)
                        h["HNLmomNoW_recTracks"].Fill(Prec)
    theSum = 0
    for x in HNLorigin:
        theSum += HNLorigin[x]
    for x in HNLorigin:
        print("%4i : %5.4F relative fraction: %5.4F " % (x, HNLorigin[x], HNLorigin[x] / theSum))


#
sTree.GetEvent(0)
options.nEvents = min(sTree.GetEntries(), options.nEvents)

# import pi0Reco
ut.bookHist(h, "pi0Mass", "gamma gamma inv mass", 100, 0.0, 0.5)

for n in range(options.nEvents):
    myEventLoop(n)
    if not actsMode:
        sTree.FitTracks.clear()
makePlots()
# output histograms
hfile = options.inputFile.split(",")[0]
if "_rec" in hfile:
    hfile = hfile.replace("_rec", "_ana")
else:
    hfile = hfile.replace(".root", "_ana.root")
if "/eos" in hfile or not options.inputFile.find(",") < 0:
    # do not write to eos, write to local directory
    tmp = hfile.split("/")
    hfile = tmp[len(tmp) - 1]
ROOT.gROOT.cd()
ut.writeHists(h, hfile)
