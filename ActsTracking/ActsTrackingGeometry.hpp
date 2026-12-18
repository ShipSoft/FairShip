// SPDX-License-Identifier: LGPL-3.0-or-later
// SPDX-FileCopyrightText: Copyright CERN for the benefit of the SHiP
// Collaboration

#ifndef ACTSTRACKING_ACTSTRACKINGGEOMETRY_HPP_
#define ACTSTRACKING_ACTSTRACKINGGEOMETRY_HPP_

#include <memory>
#include <unordered_map>
#include <vector>

#include "Acts/Geometry/TrackingGeometry.hpp"
#include "Acts/Surfaces/Surface.hpp"

class TGeoManager;

namespace ActsPlugins {
class TGeoDetectorElement;
}

namespace SHiP {

struct PassivePlane;

/// ACTS (Gen 3) tracking geometry of the strawtubes spectrometer.
///
/// Built from the loaded TGeo geometry with the ACTS ROOT plugin: one layer
/// volume per stereo view (its two close-packed straw layers), stacked along
/// the beam in one container per station. The geometry is in the ACTS frame of
/// ActsFrame.hpp, and each straw is looked up by its strawtubes detector ID.
///
/// The passive material between the stations is carried by the passive
/// planes of the direct geometry (ActsStrawGeometry::passivePlanes), copied
/// into one layer volume per gap with bounds across the straws.
class ActsTrackingGeometry {
 public:
  ActsTrackingGeometry(const TGeoManager& geometry,
                       const std::vector<PassivePlane>& passive);
  ~ActsTrackingGeometry();

  const Acts::TrackingGeometry& trackingGeometry() const {
    return *m_trackingGeometry;
  }
  std::shared_ptr<const Acts::TrackingGeometry> sharedTrackingGeometry() const {
    return m_trackingGeometry;
  }

  /// The straw surface for a strawtubes detector ID, or nullptr if unknown
  const Acts::Surface* surface(int detectorId) const;
  std::size_t size() const { return m_surfaces.size(); }

 private:
  /// The straws, which the surfaces refer to as their placement
  std::vector<std::shared_ptr<ActsPlugins::TGeoDetectorElement>> m_elements;
  std::shared_ptr<const Acts::TrackingGeometry> m_trackingGeometry;
  std::unordered_map<int, const Acts::Surface*> m_surfaces;
};

}  // namespace SHiP

#endif  // ACTSTRACKING_ACTSTRACKINGGEOMETRY_HPP_
