// SPDX-License-Identifier: LGPL-3.0-or-later
// SPDX-FileCopyrightText: Copyright CERN for the benefit of the SHiP
// Collaboration

#include "ActsTrackingGeometry.hpp"

#include <algorithm>
#include <array>
#include <map>
#include <regex>
#include <stdexcept>
#include <string>
#include <string_view>

#include "Acts/Definitions/Units.hpp"
#include "Acts/Geometry/Blueprint.hpp"
#include "Acts/Geometry/BlueprintOptions.hpp"
#include "Acts/Geometry/ContainerBlueprintNode.hpp"
#include "Acts/Geometry/Extent.hpp"
#include "Acts/Geometry/GeometryContext.hpp"
#include "Acts/Geometry/LayerBlueprintNode.hpp"
#include "Acts/Geometry/Polyhedron.hpp"
#include "Acts/Material/HomogeneousSurfaceMaterial.hpp"
#include "Acts/Surfaces/PlaneSurface.hpp"
#include "Acts/Surfaces/RectangleBounds.hpp"
#include "Acts/Utilities/AxisDefinitions.hpp"
#include "Acts/Utilities/Logger.hpp"
#include "ActsFrame.hpp"
#include "ActsPlugins/Root/BlueprintBuilder.hpp"
#include "ActsPlugins/Root/TGeoDetectorElement.hpp"
#include "ActsPlugins/Root/TGeoSurfaceConverter.hpp"
#include "ActsStrawGeometry.hpp"
#include "TGeoManager.h"
#include "TGeoMatrix.h"
#include "TGeoNode.h"
#include "TGeoVolume.h"

namespace SHiP {

namespace {

namespace u = Acts::UnitConstants;

using Backend = ActsPlugins::TGeoBlueprintBuilderBackend;
using Builder = ActsPlugins::BlueprintBuilder;

// The gas volume, which defines the detector ID, is placed with the straw
// copy number plus 1000 (see strawtubes::ConstructGeometry).
constexpr int kGasCopyOffset = 1000;

/// A straw layer box, e.g. Tr1_u_layer_0, as placed in its station
const std::regex kLayerPattern{"Tr[1-4]_(y1|u|v|y2)_layer_[01](_[0-9]+)?"};

/// The stereo views of a station, by view number
constexpr std::array<std::string_view, 4> kViewNames = {"y1", "u", "v", "y2"};

/// Required by the layer assembly, but unused by the straw factory, which
/// keeps the frame of each tube
constexpr ActsPlugins::TGeoAxes kSensorAxes{"XYZ"};

/// Space around the straws of a layer, so that tracks enter each layer volume
/// through its portals rather than grazing the outermost straws
constexpr double kLayerMargin = 1. * u::mm;

const TGeoNode& nodeOf(const Backend::Element& element) {
  return *element.context->node;
}

/// Envelope that centres a layer on the beam line (y = z = 0 in the ACTS
/// frame) across the beam: the volumes of a stack have to be aligned, while
/// the layers are staggered and the stereo views are wider.
Acts::ExtentEnvelope centredEnvelope(
    const std::vector<std::shared_ptr<Acts::Surface>>& surfaces,
    const Acts::GeometryContext& gctx) {
  Acts::Extent extent;
  for (const auto& surface : surfaces) {
    extent.extend(surface->polyhedronRepresentation(gctx, 1).extent());
  }
  Acts::ExtentEnvelope envelope = Acts::ExtentEnvelope::Zero();
  for (const auto axis :
       {Acts::AxisDirection::AxisY, Acts::AxisDirection::AxisZ}) {
    const double low = extent.min(axis);
    const double high = extent.max(axis);
    const double half = std::max(-low, high) + kLayerMargin;
    envelope[axis] = {half + low, half - high};
  }
  return envelope;
}

}  // namespace

ActsTrackingGeometry::ActsTrackingGeometry(
    const TGeoManager& geometry, const std::vector<PassivePlane>& passive) {
  if (geometry.GetTopNode() == nullptr) {
    throw std::invalid_argument("ActsTrackingGeometry: no geometry loaded");
  }
  auto logger =
      Acts::getDefaultLogger("ActsTrackingGeometry", Acts::Logging::WARNING);
  const auto gctx = Acts::GeometryContext::dangerouslyDefaultConstruct();

  Backend::Config cfg;
  cfg.root = geometry.GetTopNode();
  cfg.lengthScale = ActsFrame::kShipLength;
  cfg.sensitivePredicate = [](const Backend::Element& element) {
    return std::string_view(nodeOf(element).GetVolume()->GetName()) == "straw";
  };
  cfg.identifierProvider = [](const Backend::Element& element) {
    return static_cast<ActsPlugins::TGeoDetectorElement::Identifier>(
        nodeOf(element).GetNumber() + kGasCopyOffset);
  };
  // Straws become straw surfaces in the ACTS frame, carrying the material of
  // one straw, computed once per layer volume. The elements are kept here,
  // since the surfaces refer to them. The factory only runs while the builder
  // below exists.
  std::map<const TGeoVolume*,
           std::shared_ptr<const Acts::HomogeneousSurfaceMaterial>>
      materials;
  cfg.elementFactory =
      [this, &materials](
          const ActsPlugins::TGeoDetectorElement::Identifier& identifier,
          const TGeoNode& node, const TGeoMatrix& matrix,
          Backend::AxisDefinition /*axes*/, double lengthScale,
          std::shared_ptr<const Acts::ISurfaceMaterial>
          /*material*/) {
        auto [bounds, shipTransform, thickness] =
            ActsPlugins::TGeoSurfaceConverter::lineComponents(
                *node.GetVolume()->GetShape(), matrix.GetRotationMatrix(),
                matrix.GetTranslation(), lengthScale);
        if (bounds == nullptr) {
          throw std::runtime_error(
              "ActsTrackingGeometry: straw is not a TGeoTube");
        }
        Acts::Transform3 transform = Acts::Transform3::Identity();
        transform.linear() =
            ActsFrame::toActsRotation() * shipTransform.linear();
        transform.translation() =
            ActsFrame::toActsRotation() * shipTransform.translation();
        auto element = std::make_shared<ActsPlugins::TGeoDetectorElement>(
            identifier, node, transform, bounds, thickness);
        auto& material = materials[node.GetMotherVolume()];
        if (material == nullptr) {
          material = strawMaterial(*node.GetMotherVolume());
        }
        element->surface().assignSurfaceMaterial(material);
        m_elements.push_back(element);
        return element;
      };

  Builder builder{cfg, logger->clone("BlueprintBuilder")};

  // Straw layers by station and view, ordered along the beam: the copy
  // number of a layer box is station * 1e6 + view * 1e5 + layer * 1e4, and
  // the views of a station follow each other in z. The two layers of a view
  // are close-packed (closer in z than a straw diameter), so they share one
  // layer volume.
  std::map<int, std::map<int, std::vector<Backend::Element>>> stations;
  for (const auto& layer : builder.findDetElementByNamePattern(
           builder.backend().world(), kLayerPattern)) {
    const int copy = nodeOf(layer).GetNumber();
    stations[copy / 1000000][copy / 100000 % 10].push_back(layer);
  }
  if (stations.empty()) {
    throw std::runtime_error(
        "ActsTrackingGeometry: no straw layers in the geometry");
  }

  // One layer per view, and the extent of each station and of all straws
  struct Station {
    std::string name;
    std::vector<std::shared_ptr<Acts::LayerBlueprintNode>> views;
    Acts::Extent extent;
  };
  std::vector<Station> layers;
  Acts::Extent strawExtent;
  for (const auto& [station, views] : stations) {
    Station& entry = layers.emplace_back();
    entry.name = "Tr" + std::to_string(station);
    for (const auto& [view, viewLayers] : views) {
      std::vector<Backend::Element> sensitives;
      for (const auto& layer : viewLayers) {
        const auto straws = builder.resolveSensitives(layer);
        sensitives.insert(sensitives.end(), straws.begin(), straws.end());
      }
      Backend::LayerSpec spec;
      spec.axes = kSensorAxes;
      spec.layerName = entry.name + "_" + std::string(kViewNames.at(view));
      auto node = builder.makeLayer(sensitives, spec);
      node->setLayerType(Acts::LayerBlueprintNode::LayerType::Plane);
      node->setUseCenterOfGravity(true, false, false);
      node->setEnvelope(centredEnvelope(node->surfaces(), gctx));
      for (const auto& surface : node->surfaces()) {
        const Acts::Extent extent =
            surface->polyhedronRepresentation(gctx, 1).extent();
        entry.extent.extend(extent);
        strawExtent.extend(extent);
      }
      entry.views.push_back(std::move(node));
    }
  }

  // The passive planes between the stations, which the direct fit puts
  // between its measurements, become planes across the straws. Planes
  // upstream of the first station and downstream of the last are left out:
  // the fit starts and ends at a measurement.
  const double halfY = std::max(-strawExtent.min(Acts::AxisDirection::AxisY),
                                strawExtent.max(Acts::AxisDirection::AxisY));
  const double halfZ = std::max(-strawExtent.min(Acts::AxisDirection::AxisZ),
                                strawExtent.max(Acts::AxisDirection::AxisZ));
  const auto planeBounds =
      std::make_shared<const Acts::RectangleBounds>(halfY, halfZ);
  // Planes in the gap after each station
  std::vector<std::vector<std::shared_ptr<Acts::Surface>>> gaps(layers.size());
  for (const PassivePlane& plane : passive) {
    const double x = ActsFrame::positionToActs(0., 0., plane.z).x();
    if (x <= layers.front().extent.min(Acts::AxisDirection::AxisX) ||
        x >= layers.back().extent.max(Acts::AxisDirection::AxisX)) {
      continue;
    }
    const auto gap = std::find_if(
        layers.begin(), layers.end() - 1, [x](const Station& station) {
          return x <= station.extent.min(Acts::AxisDirection::AxisX);
        });
    if (gap == layers.begin() ||
        x <= (gap - 1)->extent.max(Acts::AxisDirection::AxisX) ||
        x >= gap->extent.min(Acts::AxisDirection::AxisX)) {
      throw std::runtime_error("ActsTrackingGeometry: passive plane at z = " +
                               std::to_string(plane.z) +
                               " cm inside a station");
    }
    auto surface = Acts::Surface::makeShared<Acts::PlaneSurface>(
        plane.surface->localToGlobalTransform(gctx), planeBounds);
    surface->assignSurfaceMaterial(plane.surface->surfaceMaterialSharedPtr());
    gaps[gap - layers.begin() - 1].push_back(std::move(surface));
  }

  // The beam is along x in the ACTS frame, so everything stacks along x:
  // each station, then the passive planes up to the next
  Acts::Blueprint root{{.envelope = Acts::ExtentEnvelope{{
                            .x = {10. * u::mm, 10. * u::mm},
                            .y = {10. * u::mm, 10. * u::mm},
                            .z = {10. * u::mm, 10. * u::mm},
                        }}}};
  auto& spectrometer =
      root.addCuboidContainer("Spectrometer", Acts::AxisDirection::AxisX);
  for (std::size_t i = 0; i < layers.size(); ++i) {
    auto& container = spectrometer.addCuboidContainer(
        layers[i].name, Acts::AxisDirection::AxisX);
    for (const auto& node : layers[i].views) {
      container.addChild(node);
    }
    if (gaps[i].empty()) {
      continue;
    }
    auto node = std::make_shared<Acts::LayerBlueprintNode>(
        layers[i].name + "_" + layers[i + 1].name + "_passive");
    node->setSurfaces(gaps[i]);
    node->setLayerType(Acts::LayerBlueprintNode::LayerType::Plane);
    node->setUseCenterOfGravity(true, false, false);
    Acts::ExtentEnvelope envelope = centredEnvelope(gaps[i], gctx);
    envelope[Acts::AxisDirection::AxisX] = {kLayerMargin, kLayerMargin};
    node->setEnvelope(envelope);
    spectrometer.addChild(node);
  }

  m_trackingGeometry = root.construct({}, gctx, *logger);

  m_trackingGeometry->visitSurfaces([this](const Acts::Surface* surface) {
    const auto* element = dynamic_cast<const ActsPlugins::TGeoDetectorElement*>(
        surface->surfacePlacement());
    if (element != nullptr) {
      m_surfaces.emplace(static_cast<int>(element->identifier()), surface);
    }
  });
  if (m_surfaces.size() != m_elements.size()) {
    throw std::runtime_error(
        "ActsTrackingGeometry: not every straw is in the tracking geometry");
  }
}

ActsTrackingGeometry::~ActsTrackingGeometry() = default;

const Acts::Surface* ActsTrackingGeometry::surface(int detectorId) const {
  const auto it = m_surfaces.find(detectorId);
  return it == m_surfaces.end() ? nullptr : it->second;
}

}  // namespace SHiP
