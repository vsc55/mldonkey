/*
    This file is part of mldonkey.

    mldonkey is free software; you can redistribute it and/or modify
    it under the terms of the GNU General Public License as published by
    the Free Software Foundation; either version 2 of the License, or
    (at your option) any later version.

    mldonkey is distributed in the hope that it will be useful,
    but WITHOUT ANY WARRANTY; without even the implied warranty of
    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
    GNU General Public License for more details.

    You should have received a copy of the GNU General Public License
    along with mldonkey; if not, write to the Free Software
    Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  USA
*/

#ifndef SHA256_C_H
#define SHA256_C_H

#include <stddef.h>
#include <stdint.h>

#define SHA256_BLOCK 64
#define SHA256_LEN 32

typedef struct {
  uint32_t h[8];
  uint64_t len;                 /* bytes added */
  unsigned char block[SHA256_BLOCK];
} sha256_ctx;

void sha256_init(sha256_ctx *c);
void sha256_add(sha256_ctx *c, const unsigned char *p, size_t len);
void sha256_end(sha256_ctx *c, unsigned char *digest);

#endif
