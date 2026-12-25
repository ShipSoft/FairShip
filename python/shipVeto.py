# SPDX-License-Identifier: LGPL-3.0-or-later
# SPDX-FileCopyrightText: Copyright CERN for the benefit of the SHiP Collaboration

# utility to simulate response of the veto systems
from array import array

import ROOT
from shipTrackAccess import get_tracks, track_info, uses_acts


class Task:
    "initialize and give response of the veto systems"

    def __init__(self, t) -> None:
        self.SBTefficiency = 0.99  # Surrounding Background tagger: 99% efficiency picked up from TP
        self.UBTefficiency = 0.999  # Upstream background tagger, per triggered tile
        self.random = ROOT.TRandom3()
        self.random.SetSeed(13)
        self.detList = self.detMap()
        self.sTree = t
        self._warned_no_ubt_digis = False

    def detMap(self):
        fGeo = ROOT.gGeoManager
        detList = {}
        for v in fGeo.GetListOfVolumes():
            nm = v.GetName()
            i = fGeo.FindVolumeFast(nm).GetNumber()
            detList[i] = nm
        return detList

    @staticmethod
    def _skip(contributors, only_track, exclude_track) -> bool:
        """Return True if a hit with these MC track IDs is filtered out.

        only_track: count only hits this track contributed to.
        exclude_track: do not count hits this track contributed to.
        Either may be 0 (the primary, e.g. the incoming muon of muon DIS).
        """
        if only_track is not None and only_track not in contributors:
            return True
        return exclude_track is not None and exclude_track in contributors

    def SBT_plastic_decision(self, *, only_track=None, exclude_track=None) -> tuple[bool, float, int]:
        return self.SBT_decision(only_track=only_track, exclude_track=exclude_track, detector="plastic")

    def SBT_liquid_decision(self, *, only_track=None, exclude_track=None) -> tuple[bool, float, int]:
        return self.SBT_decision(only_track=only_track, exclude_track=exclude_track, detector="liquid")

    def SBT_decision(self, *, only_track=None, exclude_track=None, detector="liquid") -> tuple[bool, float, int]:
        hitSegments = 0
        index = -1
        fdetector = detector == "liquid"
        for aDigi in self.sTree.Digi_SBTHits:
            index += 1
            detID = aDigi.GetDetectorID()
            if fdetector and detID > 999999:
                continue
            if not fdetector and not detID > 999999:
                continue
            if (only_track is not None or exclude_track is not None) and self._skip(
                {self.sTree.vetoPoint[i].GetTrackID() for i in self.sTree.digiSBT2MC[index]},
                only_track,
                exclude_track,
            ):
                continue
            aDigi.GetXYZ()
            aDigi.GetEloss()
            if aDigi.isValid():
                hitSegments += 1  # threshold of 45 MeV per segment
        w = (1 - self.SBTefficiency) ** hitSegments
        veto = self.random.Rndm() > w
        # print 'SBT :',hitSegments
        return veto, w, hitSegments

    def UBT_decision(self, *, only_track=None, exclude_track=None) -> tuple[bool, float, int]:
        # Count the triggered tiles: one digitized hit per fired tile, above
        # the ADC trigger threshold.
        nHits = 0
        if not self.sTree.GetBranch("Digi_UpstreamTaggerHits"):
            # Not digitized: a geometry from before the scintillator UBT
            if not self._warned_no_ubt_digis:
                print("Warning: no Digi_UpstreamTaggerHits, the UBT does not veto")
                self._warned_no_ubt_digis = True
            return False, 1.0, 0
        for index, aDigi in enumerate(self.sTree.Digi_UpstreamTaggerHits):
            if not aDigi.IsTriggered():
                continue
            if (only_track is not None or exclude_track is not None) and self._skip(
                {self.sTree.UpstreamTaggerPoint[i].GetTrackID() for i in self.sTree.digiUBT2MC[index]},
                only_track,
                exclude_track,
            ):
                continue
            nHits += 1
        w = (1 - self.UBTefficiency) ** nHits
        veto = self.random.Rndm() > w
        return veto, w, nHits

    def Track_decision(self, *, only_track=None, exclude_track=None) -> tuple[bool, int | float, int]:
        nMultCon = 0
        k = -1
        acts_tracks = uses_acts(self.sTree)
        # Read fitTrack2MC only when filtering: unfiltered callers need not
        # have it.
        filtered = only_track is not None or exclude_track is not None
        for aTrack in get_tracks(self.sTree):
            k += 1
            if filtered and self._skip((self.sTree.fitTrack2MC[k],), only_track, exclude_track):
                continue
            info = track_info(aTrack, acts_tracks)
            if not info.converged:
                continue
            if info.ndf < 25:
                continue
            nMultCon += 1
        w = 1.0
        veto = nMultCon > 2
        if veto:
            w = 0.0
        return veto, w, nMultCon

    def fiducialCheckSignal(self, n):
        hnl = self.sTree.Particles[n]
        aPoint = ROOT.TVector3(hnl.Vx(), hnl.Vy(), hnl.Vz())
        distmin = self.fiducialCheck(aPoint)
        return distmin

    def fiducialCheck(self, aPoint):
        nav = ROOT.gGeoManager.GetCurrentNavigator()
        phi = 0.0
        nSteps = 36
        delPhi = 2.0 * ROOT.TMath.Pi() / nSteps
        distmin = 1e10
        nav.SetCurrentPoint(aPoint.x(), aPoint.y(), aPoint.z())
        cNode = "outside"
        aNode = nav.FindNode()
        if aNode:
            cNode = aNode.GetName()
        if not cNode.startswith("decay_medium"):
            distmin = 0.0
        else:
            for n in range(nSteps):
                # set direction
                xDir = ROOT.TMath.Sin(phi)
                yDir = ROOT.TMath.Cos(phi)
                nav.SetCurrentPoint(aPoint.x(), aPoint.y(), aPoint.z())
                cNode = nav.FindNode().GetName()
                nav.SetCurrentDirection(xDir, yDir, 0.0)
                nav.FindNextBoundaryAndStep()
                x, y = nav.GetCurrentPoint()[0], nav.GetCurrentPoint()[1]
                if cNode != nav.GetCurrentNode().GetName():
                    dist = ROOT.TMath.Sqrt((aPoint.x() - x) ** 2 + (aPoint.y() - y) ** 2)
                    if dist < distmin:
                        distmin = dist
                phi += delPhi
            # distance to Tr1_x1
            nav.cd("/Tr1_1")
            shape = nav.GetCurrentNode().GetVolume().GetShape()
            origin = array("d", [0, 0, shape.GetDZ()])
            master = array("d", [0, 0, 0])
            nav.LocalToMaster(origin, master)
            dist = master[2] - aPoint.z()
            if dist < distmin:
                distmin = dist
                # distance to straw veto:
            nav.cd("/Veto_5")
            shape = nav.GetCurrentNode().GetVolume().GetShape()
            origin = array("d", [0, 0, shape.GetDZ()])
            master = array("d", [0, 0, 0])
            nav.LocalToMaster(origin, master)
            dist = aPoint.z() - master[2]
            if dist < distmin:
                distmin = dist
        return distmin


# usage
# import shipVeto
# veto = shipVeto.Task(sTree)
# veto,w = veto.SBT_decision()
# or for plastic veto,w = veto.SBT_decision(detector='plastic')
# if veto: continue # reject event
# or
# continue using weight w
