# Test executables for FairShip data classes

# Test for data class I/O compatibility
add_executable(testDataClassIO test_data_class_io.cxx)
target_link_libraries(
    testDataClassIO
    ShipData
    veto
    strawtubes
    CaloScoringPlane
    MTCDetector
    SiliconTarget
    TimeDet
    UpstreamTagger
    EmulsionTarget
    ROOT::Core
    ROOT::RIO
    ROOT::Geom
    ROOT::GenVector
    ROOT::EG
    ROOT::Physics
    FairRoot::Base
    genfit2
    FairLogger::FairLogger
)
add_test(NAME DataClassIO COMMAND testDataClassIO)

# Test for actual RNtuple I/O operations
add_executable(testRNtupleIO test_rntuple_io.cxx)
target_link_libraries(
    testRNtupleIO
    ShipData
    veto
    strawtubes
    CaloScoringPlane
    MTCDetector
    SiliconTarget
    TimeDet
    UpstreamTagger
    EmulsionTarget
    ROOT::Core
    ROOT::RIO
    ROOT::Geom
    ROOT::GenVector
    ROOT::EG
    ROOT::Physics
    ROOT::ROOTNTuple
    FairRoot::Base
    genfit2
    FairLogger::FairLogger
)
add_test(NAME RNtupleIO COMMAND testRNtupleIO)

add_executable(testTimeDetGeometry test_timedet_geometry.cxx)
target_link_libraries(
    testTimeDetGeometry
    TimeDet
    ROOT::Core
    ROOT::Geom
    FairRoot::Base
)
add_test(NAME TimeDetGeometry COMMAND testTimeDetGeometry)
set_tests_properties(
    TimeDetGeometry
    PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
)

# Normalisation of cascade (charm/beauty) events in FixedTargetGenerator
add_executable(testFixedTargetCascadeWeight test_fixedtarget_cascade_weight.cxx)
target_link_libraries(
    testFixedTargetCascadeWeight
    ShipGen
    ROOT::EGPythia8
    ROOT::Core
    ROOT::RIO
    ROOT::Hist
    ROOT::Tree
    FairRoot::Base
    FairLogger::FairLogger
)
add_test(NAME FixedTargetCascadeWeight COMMAND testFixedTargetCascadeWeight)

# EvtGen decays of D_s in FixedTargetGenerator: B(D_s -> tau nu) and tau
# polarisation, by default and with --tau-only (one EvtGen per process)
add_executable(testFixedTargetEvtGenDecays test_fixedtarget_evtgen_decays.cxx)
target_link_libraries(
    testFixedTargetEvtGenDecays
    ShipGen
    ROOT::Core
    ROOT::RIO
    ROOT::Hist
    ROOT::Tree
    ROOT::Geom
    ROOT::Physics
    FairRoot::Base
    FairLogger::FairLogger
)
add_test(NAME FixedTargetEvtGenDecays COMMAND testFixedTargetEvtGenDecays)
add_test(
    NAME FixedTargetEvtGenDecaysTauOnly
    COMMAND testFixedTargetEvtGenDecays tauonly
)
add_test(
    NAME FixedTargetEvtGenDecaysJpsiMainly
    COMMAND testFixedTargetEvtGenDecays jpsimainly
)
# Skipped without EVTGENDATA or FAIRSHIP
set_tests_properties(
    FixedTargetEvtGenDecays
    FixedTargetEvtGenDecaysTauOnly
    FixedTargetEvtGenDecaysJpsiMainly
    PROPERTIES SKIP_RETURN_CODE 77
)

# Event-level uncertainties for samples with correlated (split) branches
add_executable(testEventHistogram test_event_histogram.cxx)
target_link_libraries(
    testEventHistogram
    ShipData
    ROOT::Core
    ROOT::RIO
    ROOT::Hist
    ROOT::Matrix
    ROOT::MathCore
    ROOT::EG
    ROOT::Physics
    FairRoot::Base
    genfit2
    FairLogger::FairLogger
)
add_test(NAME EventHistogram COMMAND testEventHistogram)

# Split-set provenance of ShipMCTrack, including files written before it existed
add_executable(testSplitSet test_split_set.cxx)
target_link_libraries(
    testSplitSet
    ShipData
    ROOT::Core
    ROOT::RIO
    ROOT::Tree
    ROOT::EG
    ROOT::Physics
    FairRoot::Base
    genfit2
    FairLogger::FairLogger
)
add_test(
    NAME SplitSet
    COMMAND testSplitSet ${CMAKE_CURRENT_SOURCE_DIR}/data/muonback_smoke.root
)

add_executable(testCaloScoringPlanePID test_calo_scoring_plane_pid.cxx)
target_link_libraries(
    testCaloScoringPlanePID
    CaloScoringPlane
    ROOT::Core
    ROOT::MathCore
    ROOT::EG
    FairRoot::Base
    FairLogger::FairLogger
)
add_test(NAME CaloScoringPlanePID COMMAND testCaloScoringPlanePID)
set_tests_properties(
    CaloScoringPlanePID
    PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
)

# Mass and energy of ShipMCTrack, including spacelike particles
add_executable(testShipMCTrackMass test_shipmctrack_mass.cxx)
target_link_libraries(
    testShipMCTrackMass
    ShipData
    ROOT::Core
    ROOT::EG
    FairRoot::Base
    FairLogger::FairLogger
)
add_test(NAME ShipMCTrackMass COMMAND testShipMCTrackMass)

# Python unit tests. Run with the interpreter of the active environment so the
# ROOT, numpy and pytest it provides are the ones used. activate.sh already
# puts <source>/python on PYTHONPATH; set it here too so a bare ctest works.
find_package(Python3 COMPONENTS Interpreter REQUIRED)
add_test(
    NAME PythonUnitTests
    COMMAND ${Python3_EXECUTABLE} -m pytest -q ${CMAKE_CURRENT_SOURCE_DIR}
)
set_tests_properties(
    PythonUnitTests
    PROPERTIES
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
        ENVIRONMENT "PYTHONPATH=${CMAKE_SOURCE_DIR}/python:$ENV{PYTHONPATH}"
)

# Straw pattern recognition, against the ACTS straw surfaces
if(TARGET ShipActsTracking)
    add_executable(testStrawPatRec test_straw_patrec.cxx)
    target_link_libraries(
        testStrawPatRec
        ShipActsTracking
        Acts::Core
        FairRoot::Base
        genfit2
        FairLogger::FairLogger
    )
    add_test(NAME StrawPatRec COMMAND testStrawPatRec)

    add_executable(testActsStrawGeometry test_acts_straw_geometry.cxx)
    target_link_libraries(
        testActsStrawGeometry
        ShipActsTracking
        Acts::Core
        ROOT::Geom
        FairRoot::Base
        genfit2
        FairLogger::FairLogger
    )
    add_test(NAME ActsStrawGeometry COMMAND testActsStrawGeometry)

    # Passive material of the ACTS straw geometry, from a small TGeo geometry
    add_executable(testActsMaterial test_acts_material.cxx)
    target_link_libraries(
        testActsMaterial
        ShipActsTracking
        Acts::Core
        ROOT::Geom
        FairRoot::Base
        genfit2
        FairLogger::FairLogger
    )
    add_test(NAME ActsMaterial COMMAND testActsMaterial)

    # Multi-vertex finding, on straight tracks from known vertices
    add_executable(testActsVertexing test_acts_vertexing.cxx)
    target_link_libraries(
        testActsVertexing
        ShipActsTracking
        Acts::Core
        FairRoot::Base
        genfit2
        FairLogger::FairLogger
    )
    add_test(NAME ActsVertexing COMMAND testActsVertexing)

    # Vertex finding through ActsStrawTracker, from straw hits
    add_executable(testActsFindVertices test_acts_find_vertices.cxx)
    target_link_libraries(
        testActsFindVertices
        ShipActsTracking
        ShipData
        Acts::Core
        ROOT::Geom
        FairRoot::Base
        genfit2
        FairLogger::FairLogger
    )
    add_test(NAME ActsFindVertices COMMAND testActsFindVertices)

    # Track fits through ActsStrawTracker, from straw hits
    add_executable(testActsTrackFit test_acts_track_fit.cxx)
    target_link_libraries(
        testActsTrackFit
        ShipActsTracking
        ShipData
        Acts::Core
        ROOT::Geom
        FairRoot::Base
        genfit2
        FairLogger::FairLogger
    )
    add_test(NAME ActsTrackFit COMMAND testActsTrackFit)
endif()
