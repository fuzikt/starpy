#!/usr/bin/env python3

import os
import sys
from metadata import MetaData
import argparse
from copy import deepcopy
from math import sqrt
import healpy as hp
import numpy as np


class ParticlesToCoordsStar:
    def define_parser(self):
        self.parser = argparse.ArgumentParser(
            description="Creates a regular pattern of small boxes around the center coordinate of the particle")
        add = self.parser.add_argument
        add('--i', help="Input STAR filename with particles.")
        add('--o', help="Output directory or particle star file where the coords files will be stored.")
        add('--orig_box', type=int, default=512,
            help="Size of the box in pixels around the center coordinate of the original particles. (Default: 512)")
        add('--hlpx_order', type=int, default=3,
            help="HealPIX order.")
        add('--hemisphere', action='store_true', help="Only upper hemisphere of the orientations will be considered.")
        add('--write_single_star', action='store_true', help="Outputs a single particles STAR file instead of separate per micrograph coordinates sat files.")
        add('--rot_angle', type=float, default=0.0, help="Rotation angle applied to the pattern. Adds an additional rotation to the pattern to avoid lining it up in a cross-like pattern. In degrees. Default: 0.0")
        add('--tilt_angle', type=float, default=0.0, help="Tilt angle applied to the pattern. Adds an additional rotation/tilt to the pattern to avoid lining it up in a cross-like pattern. In degrees. Default: 0.0")
        add('--min_dist', type=float, default=0.0, help="Minimum distance between particles in the pattern. Coordinates closer than this are removed. In pixels. 0 = Disabled; Default: 0.0")

    def usage(self):
        self.parser.print_help()

    def error(self, *msgs):
        self.usage()
        print("Error: " + '\n'.join(msgs))
        print(" ")
        sys.exit(2)

    def validate(self, args):
        if len(sys.argv) == 1:
            self.error("No input file given.")

        if not os.path.exists(args.i):
            self.error("Input file '%s' not found."
                       % args.i)

    def get_particles(self, md):
        particles = []
        for particle in md:
            particles.append(particle)
        return particles

    def writeCoordsFile(self, partCoords, outDir):
        mdOut = MetaData()
        particleTableName = "data_"

        mdOut.addDataTable(particleTableName, True)

        mdOut.addLabels(particleTableName, "rlnCoordinateX", "rlnCoordinateY", rlnAngleRot="rlnAngleRot", rlnAngleTilt="rlnAngleTilt", rlnAnglePsi="rlnAnglePsi")
        mdOut.addData(particleTableName, partCoords)
        micName = partCoords[0].rlnMicrographName.split("/")[-1]
        starFileName = ("%s%s" % (micName[:-3], "star"))
        mdOut.write(outDir + "/" + starFileName)

    def writeParticlesFile(self, partCoords, input_md, outStarFile):
        mdOut = MetaData()
        labels = input_md.getLabels("data_particles")

        particleTableName = "data_particles"

        if hasattr(input_md, "data_optics"):
            mdOut.version = input_md.version
            mdOut.addDataTable("data_optics", True)
            mdOut.addLabels("data_optics", input_md.getLabels("data_optics"))
            mdOut.addData("data_optics", input_md.data_optics)

        mdOut.addDataTable(particleTableName, True)
        if 'rlnAngleRot' not in labels:
            labels.append('rlnAngleRot')
        if 'rlnAngleTilt' not in labels:
            labels.append('rlnAngleTilt')
        if 'rlnCoordinateX' not in labels:
            labels.append('rlnCoordinateX')
        if 'rlnCoordinateY' not in labels:
            labels.append('rlnCoordinateY')

        mdOut.addLabels(particleTableName, labels)
        mdOut.addData(particleTableName, partCoords)
        mdOut.write(outStarFile)

    def createRegularPatternAroundCoordinates(self, partCoords, origBoxSize, hlpxOrder, hemisphere = False, rotPatternAngle = 0.0, tiltPatternAngle = 0.0, minDist = 0.0):
        patternCoords = []

        NSIDE = hlpxOrder
        # add an additional rotation to the pattern to avoid lining it up in a cross-like pattern
        angle_rotation = np.radians(rotPatternAngle)  # Rotation angle
        angle_tilt = np.radians(tiltPatternAngle)  # Tilt angle

        # Define the rotation matrix for rotation
        rotation_matrix = np.array([[np.cos(angle_rotation), -np.sin(angle_rotation), 0],
                                    [np.sin(angle_rotation), np.cos(angle_rotation), 0],
                                    [0, 0, 1]])

        # Define the rotation matrix for tilt
        tilt_matrix = np.array([[1, 0, 0],
                                [0, np.cos(angle_tilt), -np.sin(angle_tilt)],
                                [0, np.sin(angle_tilt), np.cos(angle_tilt)]])

        # Combined rotation and tilt matrix
        combined_matrix = np.dot(rotation_matrix, tilt_matrix)
        for coord in partCoords:
            for ipix in range(hp.nside2npix(NSIDE)):
                hlpxVector = hp.pix2vec(NSIDE, ipix)
                hlpxVector = np.dot(combined_matrix, hlpxVector)
                if hemisphere and hlpxVector[2] < 0:
                    continue  # Skip this vector if it's in the lower hemisphere
                tilt, rot = hp.vec2ang(hlpxVector)
                patternCoord = deepcopy(coord)
                patternCoord.rlnCoordinateX =  coord.rlnCoordinateX + origBoxSize/2*hlpxVector[0]
                patternCoord.rlnCoordinateY = coord.rlnCoordinateY + origBoxSize/2*hlpxVector[1]
                patternCoord.rlnAngleRot = np.degrees(rot[0])
                patternCoord.rlnAngleTilt = np.degrees(tilt[0])
                patternCoord.rlnAnglePsi = 0.0

                discardParticle = False
                for neighbor in patternCoords:
                    if sqrt((patternCoord.rlnCoordinateX - neighbor.rlnCoordinateX)**2 + (patternCoord.rlnCoordinateY - neighbor.rlnCoordinateY)**2) <= minDist:
                        discardParticle = True

                if not discardParticle:
                    patternCoords.append(patternCoord)

        return patternCoords

    def main(self):
        self.define_parser()
        args = self.parser.parse_args()

        self.validate(args)

        if not os.path.exists(args.o) and not args.write_orientations:
            print("Creating output directory: %s" % args.o)
            os.makedirs(args.o)

        print("Creating regular pattern around particle coordinates listed in input file....")

        md = MetaData(args.i)

        particles = self.get_particles(md)

        partCoords = []
        patternCoords = []

        # progress bar initialization
        progress_step = max(int(len(particles) / 20), 1)
        i = 0

        if not args.write_single_star:
            while len(particles) > 0:
                partCoords.append(particles.pop(0))
                i += 1
                if len(particles) != 0:
                    particlePos = 0
                    while particlePos < len(particles):
                        if partCoords[0].rlnMicrographName == particles[particlePos].rlnMicrographName:
                            partCoords.append(particles.pop(particlePos))
                            particlePos -= 1
                            i += 1
                        particlePos += 1

                patternCoords = (self.createRegularPatternAroundCoordinates(partCoords, args.orig_box, args.hlpx_order,
                                                                           args.hemisphere, args.rot_angle, args.tilt_angle, args.min_dist))

                self.writeCoordsFile(patternCoords, args.o)
                partCoords = []


                # a simple progress bar
                sys.stdout.write('\r')
                progress = int(i / progress_step)
                sys.stdout.write("[%-20s] %d%%" % ('=' * progress, 5 * progress))
                sys.stdout.flush()
        else:
            for partCoords in particles:
                i += 1
                patternCoords.extend(self.createRegularPatternAroundCoordinates([partCoords], args.orig_box, args.hlpx_order,
                                                                            args.hemisphere, args.rot_angle,
                                                                            args.tilt_angle, args.min_dist))
                # a simple progress bar
                sys.stdout.write('\r')
                progress = int(i / progress_step)
                sys.stdout.write("[%-20s] %d%%" % ('=' * progress, 5 * progress))
                sys.stdout.flush()

            self.writeParticlesFile(patternCoords, md, args.o)
        sys.stdout.write('\r\n')




        print("Star-files written out. Have fun!")


if __name__ == "__main__":
    ParticlesToCoordsStar().main()
