#!/usr/bin/python3
"""
This script builds PolyGlot into an AppImage (made primarily to have a non-Flatpak distributable for Arch Linux). Requires appimagetool (https://github.com/AppImage/appimagetool). Based on the build_image.py script.
"""

__author__      = "Draque Thompson"
__copyright__   = "2019-2026"
__license__     = "MIT"
__maintainer__  = "draquemail@gmail.com"
__status__      = "Production"

import argparse
import datetime
from datetime import date
import os
from os import path
import platform
import shutil
import subprocess
import sys
import time
from typing import Union
import uuid
from xml.dom import minidom
from pathlib import Path

buildResult = ''
copyDestination = ''
failFile = ''
osString = platform.system()

linString = 'Linux'
osxString = 'Darwin'
winString = 'Windows'


###############################
# UNIVERSAL BUILD CONSTANTS
# You will not need to change these
JAR_W_DEP = ''  # set in main for timing reasons
JAR_WO_DEP = ''  # set in main for timing reasons
POLYGLOT_VERSION = ''  # set in main for timing reasons
POLYGLOT_BUILD = ''  # set in main for timing reasons
JAVA_HOME = ''  # set in main for timing reasons
CUR_YEAR = str(date.today().year)


######################################
#   PLATFORM AGNOSTIC FUNCTIONALITY
######################################

def main() -> int:
    global POLYGLOT_VERSION
    global POLYGLOT_BUILD
    global JAVA_HOME
    global SIGN_IDENTITY
    global DISTRIB_IDENTITY
    global JAR_W_DEP
    global JAR_WO_DEP
    global failFile
    global copyDestination
    global macIntelBuild

    parser = argparse.ArgumentParser(prog='PolyGlot Build Script',
        description = ('Handles builds of PolyGlot on all supported platforms. Examples:\n'
            '\tLinux:   ./build_image.py --step build --java_home_0 /usr/lib/jvm/jdk-14\n'
            '\tWindows: python3 build_image.py --skipTests\n'
            '\tOSX:     python3 build_image.py --intelBuild'),
        formatter_class=argparse.RawDescriptionHelpFormatter)
    """parser.add_argument('--profile', '-p', type=str,
        choices=['linux-aarch64', 'linux', 'mac-aarch64', 'mac', 'windows'],
        required=True,
        help='Maven profile to use during build')"""
    parser.add_argument('--step', default = [], nargs='?', action='append',
        choices=['docs', 'build', 'clean', 'dist'],
        help='Run a specific step. Leave empty to run all steps')
    parser.add_argument('--release', action='store_true',
        help='marks build as release build. Otherwise will be build as beta')
    parser.add_argument('--copyDestination', type=str,
        help='sets location for the final created installer file to be copied to (ignored if distribution not built)')
    parser.add_argument('--skipTests', default=False, action='store_true',
        help='skips test step in Maven')
    parser.add_argument('--java_home_o', type=str,
        help='Overrides JAVA_HOME. Useful for stubborn VMs that will not normally recognize environment variables')
    parser.add_argument('--appimagetool_location', "-a", type=str,
        help='The location of the AppImage for appimagetool, needed for this script')
    """parser.add_argument('--type_o', type=str,
        choices=['app-image', 'exe', 'msi', 'rpm', 'deb', 'pkg', 'dmg'],
        help='Overrides default jpackage target')"""
    
    
    args = parser.parse_args()

    # allows for override of java home (virtual environments make this necessary at times)
    if args.java_home_o is not None:
        print(f'JAVA_HOME overriden to: {args.java_home_o}')
        JAVA_HOME = args.java_home_o
    else:
        JAVA_HOME = os.getenv('JAVA_HOME')

    # detects if marked for release
    if args.release:
        print('RELEASE BUILD')
    else:
        print('BETA_BUILD')

    if args.copyDestination is not None:
        print(f'Destination for final install file set to: {args.copyDestination}')
        copyDestination = args.copyDestination

        # failure message file created here, deleted at end of process conditionally upon success
        failFile = os.path.join(copyDestination, osString + "_BUILD_FAILED")
        open(failFile, 'a').close()

    if JAVA_HOME is None:
        print('JAVA_HOME must be set. If necessary, use -java-home-o command to override')
        return 1

    POLYGLOT_VERSION = getVersion()
    POLYGLOT_BUILD = getBuildNum(args.release)
    print('Building Version: ' + POLYGLOT_VERSION)
    updateVersionResource(args.release, POLYGLOT_VERSION)
    JAR_W_DEP = 'PolyGlotLinA-' + POLYGLOT_VERSION + '-jar-with-dependencies.jar'
    JAR_WO_DEP = 'PolyGlotLinA-' + POLYGLOT_VERSION + '.jar'


    profile = 'linux'

    full_build = len(args.step) == 0

    if full_build or 'clean' in args.step:
        clean()
    if full_build or 'docs' in args.step:
        injectDocs()
    if full_build or 'build' in args.step:
        build(profile, args.skipTests)
    if full_build or 'dist' in args.step:
        dist(args.release, args.appimagetool_location)

    print('Done!')
    return 0

def build(profile : str, skipTests : bool):
    print('Injecting build date/time...')
    injectBuildDate()

    print('cleaning/testing/compiling...')
    command = f'mvn clean package -P {profile}'

    if skipTests:
        command += ' -DskipTests'
    stat = subprocess.run(command, shell=True)
    if stat.returncode != 0:
        print(stat.args)
        sys.exit(1)

def clean():
    print('cleaning build paths...')
    command = 'mvn clean'
    stat = subprocess.run('mvn clean', shell=True)
    if stat.returncode != 0:
        print(stat.args)
        sys.exit(1)
    for folder in ['build']:
        if os.path.exists(folder):
            shutil.rmtree(folder)

def dist(is_release : bool, appimagetool_location : Union[str, None]):
    if os.path.exists('installer'):
        shutil.rmtree('installer')
    
    print('Unzipping runtime image...')
    stat = subprocess.run(f'unzip -q target/{JAR_WO_DEP.replace(".jar", "-runtime-image.zip")} -d target/image', shell=True)
    if stat.returncode != 0:
        print(stat.args)
        sys.exit(1)

    print('Calling jpackage for distribution...')
    distLinux(is_release, appimagetool_location)


######################################
#       LINUX FUNCTIONALITY
######################################
def distLinux(IS_RELEASE : bool, appimagetool_location : Union[str, None]):
    print('creating linux distribution...')
    command = (JAVA_HOME + '/bin/jpackage ' +
               '--app-version ' + POLYGLOT_BUILD + ' ' +
               '--copyright "2014-' + CUR_YEAR + ' Draque Thompson" ' +
               '--description "PolyGlot is a spoken language construction toolkit." ' +
               '--file-associations packaging_files/linux/file_types_linux.prop ' +
               '--icon packaging_files/PolyGlot0.png ' +
               '--module org.darisadesigns.polyglotlina.polyglot/org.darisadesigns.polyglotlina.PolyGlot ' +
               '--name "PolyGlot" ' +
               '--license-file LICENSE.TXT ' +
               '--runtime-image target/image' +
               ' --type app-image')
    os.system(command)

    # Verify that the build was successful and if so, make the changes for building an AppImage
    script_dir = Path(__file__).resolve().parent
    app_image_dir = script_dir / "PolyGlot"
    appdir = script_dir / "PolyGlot.AppDir"
    usr_dir = appdir / "usr"

    # Verify the jpackage app-image folder exists and looks complete
    if not app_image_dir.is_dir():
        sys.exit(f"Error: app-image folder not found: {app_image_dir}")

    launcher = app_image_dir / "bin" / "PolyGlot"
    if not launcher.is_file():
        sys.exit(f"Error: launcher missing, the app-image looks incomplete: {launcher}")

    # If verification passed, clean pre-existing AppDir
    if appdir.exists():
        shutil.rmtree(appdir)
    os.mkdir("PolyGlot.AppDir")

    # Move the app-image into the AppDir, renaming it to usr
    shutil.move(str(app_image_dir), str(usr_dir))

    print(f"Moved {app_image_dir} -> {usr_dir}")

    # Copy necessary files to AppDie
    pkgfiles = script_dir / "packaging_files"
    pkgfiles_lin = pkgfiles / "linux"
    shutil.copyfile(str(pkgfiles / "PolyGlot0.png"), str(appdir / "PolyGlot.png"))
    shutil.copyfile(str(pkgfiles_lin / "PolyGlotAppImage.desktop"), str(appdir / "PolyGlot.desktop"))
    shutil.copyfile(str(pkgfiles_lin / "AppRun"), str(appdir / "AppRun"))

    print(f"Moved .desktop, .png and AppRun files to AppDir")

    # Fix permission issues for appimagetool
    os.system("chmod -R a+rX " + str(appdir))
    os.system("chmod a+rx " + str(appdir / "AppRun"))

    # Build the AppImage with appimagetool (https://github.com/AppImage/appimagetool)
    buildcommand = 'ARCH=x86_64 ' + appimagetool_location + ' PolyGlot.AppDir/'
    os.system(buildcommand)


####################################
#       UTIL FUNCTIONALITY
####################################

# injects current time into file which lives in PolyGlot resources
def injectBuildDate():
    build_time = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
    file_path = os.path.join('assets', 'assets', 'org', 'DarisaDesigns', 'buildDate')

    f = open(file_path, 'w')
    f.write(build_time)
    f.close()


# fetches version of PolyGlot from pom file
def getVersion():
    doc = minidom.parse('pom.xml')
    version_items = doc.getElementsByTagName('version')

    return version_items[0].firstChild.data


# for releases, this will match the version. For beta builds, a UTC timestamp is appended (OS registration reasons on
# installation)
def getBuildNum(IS_RELEASE : bool):
    ret = getVersion()

    if not IS_RELEASE and osString == winString:
        # truncate build from version string if present
        if ret.count('.') > 1:
            ret = ret[0:ret.rfind('.')]

        if osString == winString:
            # windows has max build num of 65535
            auto_build_num = int(time.time())  # base build on system time
            auto_build_num = auto_build_num / 100  # truncate by 100 seconds (max one build per 16 minutes 40 seconds)
            auto_build_num = int(auto_build_num % 65535)  # reduce build to number between 0 - 65534
            ret = ret + '.' + str(auto_build_num)
        else:
            ret = ret + '.' + str(int(time.time()))

    return ret


def updateVersionResource(IS_RELEASE : bool, version_string : str):
    location = os.path.join('assets', 'assets', 'org', 'DarisaDesigns', 'version')

    if path.exists(location):
        os.remove(location)

    with open(location, 'w+') as versionFile:
        if IS_RELEASE:
            versionFile.write(version_string)
        else:
            versionFile.write(version_string + 'B')


# Injects readme (with resources), example dictionaries, etc.
def injectDocs():
    print('Injecting documentation...')

    # readme and resources...
    extension = '.zip'
    readme_location = os.path.join('assets', 'assets', 'org', 'DarisaDesigns', 'readme')

    if path.exists(readme_location + extension):
        os.remove(readme_location + extension)

    shutil.make_archive(readme_location, 'zip', 'docs')

    # example dictionaries
    source_location = os.path.join('packaging_files', 'example_lexicons')
    dict_location = os.path.join('assets', 'assets', 'org', 'DarisaDesigns', 'exlex')

    if path.exists(source_location + extension):
        os.remove(readme_location + extension)

    shutil.make_archive(dict_location, 'zip', source_location)


# Copies installer file to final destination and removes error indicator file
def copyInstaller(copyDestination : str, source : str, IS_RELEASE : bool):
    global macIntelBuild

    if not path.exists(source):
        print('FAILURE: Built installer missing: ' + source)

    # release candidates copied to their own location
    if IS_RELEASE:
        copyDestination = os.path.join(copyDestination, 'Release')
        destination = os.path.join(copyDestination, source)
    else:
        copyDestination = os.path.join(copyDestination, 'Beta')
        destination = os.path.join(copyDestination,
            f'_BETA_{datetime.datetime.now().strftime("%Y-%m-%d-%H-%M")}_{source}')

    if not path.exists(copyDestination):
        os.makedirs(copyDestination)

    print('Copying installer to ' + destination)
    shutil.copy(source, destination)

    # only remove failure signal once process is successful
    os.remove(failFile)
    os.remove(source)

if __name__ == "__main__":
    sys.exit(main())
