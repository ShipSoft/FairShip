// SPDX-License-Identifier: LGPL-3.0-or-later
// SPDX-FileCopyrightText: Copyright CERN for the benefit of the SHiP
// Collaboration

#ifndef ACTSTRACKING_ACTSSTRAWGEOMETRY_HPP_
#define ACTSTRACKING_ACTSSTRAWGEOMETRY_HPP_

#include <memory>
#include <unordered_map>
#include <vector>

#include "Acts/Surfaces/Surface.hpp"

class TGeoManager;
class TGeoVolume;

namespace Acts {
class HomogeneousSurfaceMaterial;
}

namespace SHiP {

/// Material of a straw for a track at normal incidence, from the straw
/// volumes among the daughters of `volume` (the volume holding the straws):
/// the wall, the gas and, if there is one, the wire. Each contributes its mean
/// path over where the track crosses the straw, i.e. its cross-section divided
/// by the straw diameter. The straws of a layer touch, so this is also the
/// mean material per layer.
std::shared_ptr<const Acts::HomogeneousSurfaceMaterial> strawMaterial(
    const TGeoVolume& volume);

/// A straw wire in the SHiP frame (cm), for pattern recognition
struct StrawWire {
  int detectorId;
  int station;
  int view;
  int layer;
  /// Wire centre
  double x, y, z;
  /// Unit vector along the wire
  double dx, dy, dz;
  /// Inner radius of the straw
  double radius;
  /// Half-length of the straw
  double halfLength;
};

/// A plane of constant z that carries the material of a slice of the
/// detector outside the straws (decay volume gas, windows, air between and
/// inside the stations)
struct PassivePlane {
  /// Position along the beam, SHiP frame (cm)
  double z;
  /// Thickness in radiation lengths at normal incidence. The surface
  /// material has a scaled radiation length, see `region`.
  double thicknessInX0;
  /// Scattering region: 0 upstream of the first station centre, i between
  /// the centres of stations i and i + 1. The surface material scatters by
  /// this plane's share of Highland's width for the region's total
  /// thickness.
  int region;
  std::shared_ptr<Acts::Surface> surface;
};

/// ACTS straw surfaces of the strawtubes spectrometer.
///
/// Built from the "straw" volumes of the loaded TGeo geometry, so the surfaces
/// follow the geometry the event was simulated with. Each straw is looked up
/// by its strawtubes detector ID.
///
/// The material outside the straws is read from the TGeo geometry along
/// lines parallel to the beam and lumped onto passive planes, from the
/// upstream end of the decay volume to the last station.
class ActsStrawGeometry {
 public:
  explicit ActsStrawGeometry(const TGeoManager& geometry);

  /// The straw surface for a strawtubes detector ID, or nullptr if unknown
  const Acts::Surface* surface(int detectorId) const;
  /// The wire for a strawtubes detector ID, or nullptr if unknown
  const StrawWire* wire(int detectorId) const;
  const std::unordered_map<int, StrawWire>& wires() const { return m_wires; }
  std::size_t size() const { return m_surfaces.size(); }
  /// Passive material planes, ordered in z
  const std::vector<PassivePlane>& passivePlanes() const { return m_passive; }

  /// The surface sequence for a DirectNavigator from `fromZ` to `target` at
  /// `toZ` (SHiP, cm) for a track with momentum component `pz`: the passive
  /// planes in between and the target, in the order of the momentum. When
  /// propagating backward, the DirectNavigator walks the sequence from its
  /// end, so the target comes first.
  std::vector<const Acts::Surface*> materialSequence(
      double fromZ, double toZ, double pz, const Acts::Surface& target) const;

 private:
  std::unordered_map<int, std::shared_ptr<Acts::Surface>> m_surfaces;
  std::unordered_map<int, StrawWire> m_wires;
  std::vector<PassivePlane> m_passive;
};

}  // namespace SHiP

#endif  // ACTSTRACKING_ACTSSTRAWGEOMETRY_HPP_
