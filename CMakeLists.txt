# SPDX-License-Identifier: LGPL-3.0-or-later
# SPDX-FileCopyrightText: Copyright CERN for the benefit of the SHiP Collaboration

# The name of our project is "ShipRoot".  CMakeLists files in this project can
# refer to the root source directory of the project as ${ShipRoot_SOURCE_DIR} or
# as ${CMAKE_SOURCE_DIR} and to the root binary directory of the project as
# ${ShipRoot_BINARY_DIR} or ${CMAKE_BINARY_DIR}. This difference is important
# for the base classes which are in FAIRROOT and ShipRoot.

# Minimum CMake tracks the oldest still-tested build stack. cmake is provided by
# shipdist/aliBuild: in release 26.02 it was aligned with AlmaLinux 9's 3.26.5;
# 26.06+ (and the pixi build, cmake >=3.27) ship newer versions.
cmake_minimum_required(VERSION 3.26 FATAL_ERROR)

# CMP0144 (3.27): use <PACKAGENAME>_ROOT variables in find_package. Still guarded
# because 3.27 is one minor above our 3.26 minimum, so the policy may not exist.
if(POLICY CMP0144)
    cmake_policy(SET CMP0144 NEW)
endif()

# Determine version from git tags (CalVer: year.month[.patch]), or from
# .git_archival.txt in a GitHub tarball.
set(FAIRSHIP_SOURCE_DIR ${CMAKE_SOURCE_DIR})
include(${CMAKE_SOURCE_DIR}/cmake/modules/FairShipGitVersion.cmake)
if(NOT GIT_DESCRIBE_RESULT EQUAL 0)
    message(
        WARNING
        "Git not found or no tags — using fallback version ${FAIRSHIP_VERSION}"
    )
endif()

project(FairShip VERSION ${FAIRSHIP_VERSION} LANGUAGES CXX)

if(FAIRSHIP_VERSION_TWEAK)
    set(PROJECT_VERSION_TWEAK ${FAIRSHIP_VERSION_TWEAK})
    set(PROJECT_VERSION "${PROJECT_VERSION}.${PROJECT_VERSION_TWEAK}")
endif()

message(STATUS "FairShip version: ${PROJECT_VERSION} ${FAIRSHIP_GIT_HASH}")

include(GNUInstallDirs)
# aliBuild modulefile expects libraries in lib/, not lib64/
set(CMAKE_INSTALL_LIBDIR lib)

# The C++ standard is chosen after the ROOT lookup below.
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# FairRoot is always provided externally (there is no in-tree base/steer), so
# FairRoot is located solely via the FAIRROOTPATH environment variable.
if(NOT DEFINED ENV{FAIRROOTPATH} OR "$ENV{FAIRROOTPATH}" STREQUAL "")
    message(
        FATAL_ERROR
        "You did not define the environment variable FAIRROOTPATH which is needed to find FairRoot. Please set this variable and execute cmake again."
    )
endif()
set(FAIRROOTPATH $ENV{FAIRROOTPATH})

# Where to look first for cmake modules, before ${CMAKE_ROOT}/Modules/
list(
    PREPEND CMAKE_MODULE_PATH
    "${FAIRROOTPATH}/share/fairbase/cmake/modules"
    "${CMAKE_SOURCE_DIR}/cmake/modules"
)

set(CheckSrcDir "${FAIRROOTPATH}/share/fairbase/cmake/checks")

# Load some basic macros which are needed later on
include(FairMacros)
include(WriteConfigFile)
include(CTest)
include(CheckCompiler)

# Check the compiler and set the compile and link flags change from DEBUG to
# RELEASE, don't want to waste CPU time
if(NOT CMAKE_BUILD_TYPE)
    message("Set BuildType RELEASE")
    set(CMAKE_BUILD_TYPE Release)
endif()
check_compiler()

set(CMAKE_LIBRARY_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/lib")
set(CMAKE_RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
set(INCLUDE_OUTPUT_DIRECTORY "${PROJECT_BINARY_DIR}/include")
set(VMCWORKDIR ${ShipRoot_SOURCE_DIR})

# --------------------- set rpath options -------------
# When building, use the RPATH
set(CMAKE_SKIP_BUILD_RPATH FALSE) # don't skip the full RPATH for the build tree
set(CMAKE_BUILD_WITH_INSTALL_RPATH FALSE) # use always the build RPATH for the
# build tree
set(CMAKE_INSTALL_RPATH_USE_LINK_PATH TRUE) # point to directories outside the
# build tree to the install RPATH

if(APPLE)
    set(CMAKE_MACOSX_RPATH TRUE) # use RPATH for MacOSX
    set(CMAKE_INSTALL_NAME_DIR "@rpath")
    set(CMAKE_INSTALL_RPATH "@loader_path/") # self relative LIBDIR
else()
    set(CMAKE_INSTALL_RPATH ${CMAKE_INSTALL_FULL_LIBDIR}) # install LIBDIR
endif()
# ------------------- end set rpath options -----------

# Check if the user wants to build the project in the source directory
check_out_of_source_build()

# Check if we are on an UNIX system. If not stop with an error message
if(NOT UNIX)
    message(
        FATAL_ERROR
        "You're not on an UNIX system. The project was up to now only tested on UNIX systems, so we break here. If you want to go on please edit the CMakeLists.txt in the source directory."
    )
endif()

# Set the build type. Possibilities are None, Debug, Release, RelWithDebInfo and
# MinSizeRel SET(CMAKE_BUILD_TYPE Debug)

# searches for needed packages REQUIRED means that cmake will stop if this
# packages are not found For example the framework can run without GEANT4, but
# ROOT is mandatory

find_package(FairCMakeModules 1.0 REQUIRED)
include(FairFindPackage2)
find_package2(PUBLIC ROOT 6.36 REQUIRED)
# Build with the C++ standard ROOT was built with, unless one is given with
# -DCMAKE_CXX_STANDARD: ROOT does not support mixing standards.
# FairShip needs at least C++20.
if(NOT DEFINED CMAKE_CXX_STANDARD)
    if(DEFINED ROOT_CXX_STANDARD)
        set(CMAKE_CXX_STANDARD ${ROOT_CXX_STANDARD})
    else()
        set(CMAKE_CXX_STANDARD 20)
    endif()
endif()
if(CMAKE_CXX_STANDARD STREQUAL "98" OR CMAKE_CXX_STANDARD LESS 20)
    message(
        FATAL_ERROR
        "FairShip needs C++20 or later, but CMAKE_CXX_STANDARD is ${CMAKE_CXX_STANDARD}."
    )
endif()
message(STATUS "C++ standard: ${CMAKE_CXX_STANDARD}")
include(ROOTMacros)
include(ShipMacros)
find_package2(PUBLIC Pythia8 REQUIRED)
find_package2(PUBLIC EvtGen REQUIRED)
# (GENERATORS REQUIRED)
# alienv exports XERCESC_ROOT, which CMake < 4 ignores in favour of a system
# XercesC too old for Geant4 11.4
if(NOT DEFINED XercesC_ROOT AND DEFINED ENV{XERCESC_ROOT})
    set(XercesC_ROOT "$ENV{XERCESC_ROOT}")
endif()
find_package2(PUBLIC Geant4)
find_package2(PUBLIC GEANT4DATA)
# Geant4VMC exports VGM targets in its link interface without looking for VGM
find_package2(PUBLIC VGM)
find_package2(PUBLIC Geant4VMC)
find_package2(PUBLIC fmt)
find_package2(PUBLIC FairRoot REQUIRED)
find_package2(PUBLIC FairLogger REQUIRED)
find_package2(PUBLIC VMC REQUIRED)
find_package(genfit2 REQUIRED)

# TPythia6 was removed from ROOT in 6.32, use external EGPythia6 package
find_package(ROOTEGPythia6 REQUIRED)

# ACTS is optional; without it the default ACTS track fitter (ShipReco.py
# --trackFitter acts) is not built. The ROOT plugin builds the tracking
# geometry from TGeo; its straw support is new in 48.5.
find_package(Acts 48.5 CONFIG COMPONENTS Core PluginRoot)

# set a variable which should be used in all CMakeLists.txt Defines all basic
# include directories from fairbase
message("-- Setting basic variables ...")
setbasicvariables()

# Add the FairRoot include directories to the list of libraries which are
# external to the Ship project. For include directories in this list the
# compiler will not generate any warnings. This is useful since one is only
# interested about warnings from the own project. SYSTEM_INCLUDE_DIRECTORIES is
# defined in FairMacros.cmake. In the moment the defined directories are the
# root and boost include directories.
set(SYSTEM_INCLUDE_DIRECTORIES
    ${SYSTEM_INCLUDE_DIRECTORIES}
    ${BASE_INCLUDE_DIRECTORIES}
)

set(PROJECT_LIBRARY_PROPERTIES
    ${PROJECT_LIBRARY_PROPERTIES}
    VERSION
    "${PROJECT_VERSION}"
    SOVERSION
    "${PROJECT_VERSION_MAJOR}"
)

install(DIRECTORY geometry DESTINATION share/${PROJECT_NAME})

# Lets Python record which FairShip build ran (saveBasicParameters), as
# FairRoot's FairVersion.h does for FairRoot. Regenerated on every build, so the
# recorded commit does not go stale when CMake does not re-run; nothing compiles
# against it, so a new commit rebuilds nothing.
add_custom_target(
    FairShipVersion
    ALL
    COMMAND
        ${CMAKE_COMMAND} -DFAIRSHIP_SOURCE_DIR=${CMAKE_SOURCE_DIR}
        -DGIT_EXECUTABLE=${GIT_EXECUTABLE}
        -DIN=${CMAKE_SOURCE_DIR}/FairShipVersion.h.in
        -DOUT=${CMAKE_BINARY_DIR}/FairShipVersion.h -P
        ${CMAKE_SOURCE_DIR}/cmake/scripts/WriteFairShipVersion.cmake
    BYPRODUCTS ${CMAKE_BINARY_DIR}/FairShipVersion.h
    COMMENT "Updating FairShipVersion.h"
    VERBATIM
)
install(
    FILES ${CMAKE_BINARY_DIR}/FairShipVersion.h
    DESTINATION ${CMAKE_INSTALL_INCLUDEDIR}
)

# Generate a Clang compile_commands.json "compilation database" file for use
# with various development tools, such as Vim's YouCompleteMe plugin. See
# http://clang.llvm.org/docs/JSONCompilationDatabase.html
set(CMAKE_EXPORT_COMPILE_COMMANDS 1)

# Recurse into the given subdirectories. This does not actually cause another
# cmake executable to run. The same process will walk through the project's
# entire directory structure.
add_subdirectory(shipdata)
add_subdirectory(Detector)
add_subdirectory(passive)
add_subdirectory(SND/EmulsionTarget)
add_subdirectory(SND/MTC)
add_subdirectory(SND/SiliconTarget)
add_subdirectory(CaloScoringPlane)
add_subdirectory(veto)
add_subdirectory(TimeDet)
add_subdirectory(UpstreamTagger)
add_subdirectory(strawtubes)
if(Acts_FOUND)
    add_subdirectory(ActsTracking)
endif()
add_subdirectory(shipgen)
add_subdirectory(field)
add_subdirectory(newMuonDIS)
add_subdirectory(muonShieldOptimization)
add_subdirectory(tests)

add_custom_target(
    geometry.link
    ALL
    COMMAND
        ${CMAKE_COMMAND} -E create_symlink ${CMAKE_SOURCE_DIR}/geometry
        ${CMAKE_BINARY_DIR}/geometry
    COMMAND
        ${CMAKE_COMMAND} -E create_symlink ${CMAKE_SOURCE_DIR}/macro
        ${CMAKE_BINARY_DIR}/macro
    COMMENT
        "Creating symlinks from ${CMAKE_SOURCE_DIR} to ${CMAKE_BINARY_DIR} for geometry and macro"
)
