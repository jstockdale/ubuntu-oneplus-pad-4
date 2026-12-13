// SPDX-License-Identifier: BSD-3-Clause
/*
 * irfb -- iceland rescue framebuffer helper.
 * Talks to the bootloader's continuous-splash framebuffer through /dev/mem
 * (mmap only: read()/write() on /dev/mem go through the linear map, which
 * does not cover this no-map region on arm64).
 *
 *   irfb fill X Y W H RRGGBB [X Y W H RRGGBB ...]   paint rectangles
 *   irfb dump                                       raw XRGB8888 frame to stdout
 *
 * Geometry is the OnePlus Pad 4 splash: 3392x2400, 32 bpp, stride 13568,
 * at 0xfc800000. Override with IRFB="base,width,height,stride".
 */
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

int main(int argc, char **argv)
{
	unsigned long base = 0xfc800000UL, w = 3392, h = 2400, stride = 13568;
	const char *e = getenv("IRFB");
	const char *dev = getenv("IRFB_DEV");
	size_t len;
	uint8_t *fb;
	int fd, i;

	if (e)
		sscanf(e, "%li,%li,%li,%li", (long *)&base, (long *)&w, (long *)&h, (long *)&stride);
	if (argc < 2) {
		fprintf(stderr, "usage: irfb fill X Y W H RRGGBB ... | irfb dump\n");
		return 2;
	}
	len = stride * h;
	fd = open(dev ? dev : "/dev/mem", O_RDWR | O_SYNC);
	if (fd < 0) {
		perror("open");
		return 1;
	}
	fb = mmap(NULL, len, PROT_READ | PROT_WRITE, MAP_SHARED, fd, (off_t)base);
	if (fb == MAP_FAILED) {
		perror("mmap");
		return 1;
	}
	if (!strcmp(argv[1], "dump")) {
		size_t off = 0;

		while (off < len) {
			ssize_t n = write(1, fb + off, len - off > 65536 ? 65536 : len - off);

			if (n <= 0)
				return 1;
			off += n;
		}
		return 0;
	}
	if (strcmp(argv[1], "fill") || (argc - 2) % 5) {
		fprintf(stderr, "irfb: bad arguments\n");
		return 2;
	}
	for (i = 2; i + 4 < argc; i += 5) {
		unsigned long x = strtoul(argv[i], NULL, 0), y = strtoul(argv[i + 1], NULL, 0);
		unsigned long rw = strtoul(argv[i + 2], NULL, 0), rh = strtoul(argv[i + 3], NULL, 0);
		uint32_t c = (uint32_t)strtoul(argv[i + 4], NULL, 16);
		unsigned long xx, yy;

		if (x >= w || y >= h)
			continue;
		if (x + rw > w)
			rw = w - x;
		if (y + rh > h)
			rh = h - y;
		for (yy = y; yy < y + rh; yy++) {
			uint32_t *row = (uint32_t *)(fb + yy * stride) + x;

			for (xx = 0; xx < rw; xx++)
				row[xx] = c;
		}
	}
	return 0;
}
