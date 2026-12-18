// SPDX-License-Identifier: LGPL-3.0-or-later
// SPDX-FileCopyrightText: Copyright CERN for the benefit of the SHiP
// Collaboration

// Tests of the ACTS tracking geometry built from TGeo: on a small geometry
// laid out like strawtubes::ConstructGeometry, every straw is in the tracking
// geometry, in the same place as the straw surfaces of the direct fit, and
// inside a layer volume of its station.

#include <cmath>
#include <iostream>
#include <string>

#include "Acts/Geometry/GeometryContext.hpp"
#include "Acts/Geometry/TrackingVolume.hpp"
#include "Acts/Surfaces/Surface.hpp"
#include "ActsStrawGeometry.hpp"
#include "ActsTrackingGeometry.hpp"
#include "TGeoManager.h"
#include "TGeoMaterial.h"
#include "TGeoMatrix.h"
#include "TGeoMedium.h"
#include "TGeoVolume.h"

namespace {

constexpr int kStations = 2;
constexpr int kViews = 4;
constexpr int kLayers = 2;
constexpr int kStraws = 10;
constexpr double kStereoAngle = 4.57;   // deg
constexpr double kPitch = 2.;           // cm
constexpr double kRadius = 1.;          // cm
constexpr double kHalfLength = 20.;     // cm
constexpr double kDeltaZLayer = 1.732;  // cm, close-packed as in strawtubes
constexpr double kDeltaZView = 10.;     // cm
constexpr double kStationZ[] = {0., 200.};

int failures = 0;

void check(bool condition, const std::string& what) {
  if (!condition) {
    std::cout << "FAIL: " << what << std::endl;
    ++failures;
  }
}

/// Stations, views and layers of straws, named and numbered as in
/// strawtubes::ConstructGeometry
void buildGeometry() {
  auto* geo = new TGeoManager("geometry", "straw layers");
  auto* medium =
      new TGeoMedium("air", 1, new TGeoMaterial("air", 14.6, 7.3, 0.0012));
  auto* top = geo->MakeBox("cave", medium, 1000., 1000., 1000.);
  geo->SetTopVolume(top);
  auto* straw = geo->MakeTube("straw", medium, 0.98, kRadius, kHalfLength);
  auto* gas = geo->MakeTube("gas", medium, 0., 0.98, kHalfLength);
  const char* views[] = {"y1", "u", "v", "y2"};
  const double angles[] = {0., kStereoAngle, -kStereoAngle, 0.};
  for (int station = 1; station <= kStations; ++station) {
    const std::string name = "Tr" + std::to_string(station);
    auto* box = geo->MakeBox(name.c_str(), medium, 30., 30., 30.);
    top->AddNode(box, station,
                 new TGeoTranslation(0., 0., kStationZ[station - 1]));
    for (int view = 0; view < kViews; ++view) {
      for (int layer = 0; layer < kLayers; ++layer) {
        const std::string layerName =
            name + "_" + views[view] + "_layer_" + std::to_string(layer);
        auto* layerBox =
            geo->MakeBox(layerName.c_str(), medium, 25., 25., kRadius + 0.01);
        const int copy = station * 1000000 + view * 100000 + layer * 10000;
        box->AddNode(layerBox, copy,
                     new TGeoTranslation(0., 0.,
                                         (view - 1.5) * kDeltaZView +
                                             (layer - 0.5) * kDeltaZLayer));
        for (int s = 1; s <= kStraws; ++s) {
          auto* rotation = new TGeoRotation();
          rotation->SetAngles(90. + angles[view], 90., 0.);
          const double y = (s - kStraws / 2. - 0.5) * kPitch + layer * 1.;
          auto* placement = new TGeoCombiTrans(0., y, 0., rotation);
          layerBox->AddNode(straw, copy + 1000 + s, placement);
          layerBox->AddNode(gas, copy + 2000 + s, placement);
        }
      }
    }
  }
  geo->CloseGeometry();
}

}  // namespace

int main() {
  buildGeometry();
  const auto gctx = Acts::GeometryContext::dangerouslyDefaultConstruct();

  const SHiP::ActsStrawGeometry straws(*gGeoManager);
  const SHiP::ActsTrackingGeometry geometry(*gGeoManager);

  const std::size_t expected = kStations * kViews * kLayers * kStraws;
  check(straws.size() == expected, "direct geometry has every straw");
  check(geometry.size() == expected, "tracking geometry has every straw");

  for (const auto& [detectorId, wire] : straws.wires()) {
    const std::string id = std::to_string(detectorId);
    const Acts::Surface* direct = straws.surface(detectorId);
    const Acts::Surface* navigated = geometry.surface(detectorId);
    if (navigated == nullptr) {
      check(false, "straw " + id + " is in the tracking geometry");
      continue;
    }
    check(navigated->type() == Acts::Surface::Straw,
          "straw " + id + " is a straw surface");
    const auto& a = direct->localToGlobalTransform(gctx);
    const auto& b = navigated->localToGlobalTransform(gctx);
    check((a.translation() - b.translation()).norm() < 1e-6,
          "straw " + id + " is where the direct fit has it");
    check((a.linear().col(2) - b.linear().col(2)).norm() < 1e-9,
          "straw " + id + " has the direction the direct fit has");
    check(navigated->surfaceMaterial() != nullptr,
          "straw " + id + " carries material");
    check(navigated->geometryId().sensitive() != 0,
          "straw " + id + " has a sensitive geometry ID");

    // The straw sits in a layer volume of its own station
    const auto volume = geometry.trackingGeometry().resolveLowestTrackingVolume(
        gctx, b.translation());
    const std::string prefix = "Tr" + std::to_string(wire.station) + "_";
    check(volume.ok() && volume.value()->volumeName().find(prefix) == 0,
          "straw " + id + " is inside a layer volume of its station");
  }

  if (failures == 0) {
    std::cout << "All tracking geometry tests passed" << std::endl;
  }
  return failures == 0 ? 0 : 1;
}
