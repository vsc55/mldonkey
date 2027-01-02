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

/* PBKDF2 (RFC 8018) with HMAC-SHA-256 (RFC 2104, FIPS 180-4), for the
   passwords of the users: see passwordHash.ml */

#include <string.h>
#include <stdint.h>
#include <caml/mlvalues.h>
#include <caml/alloc.h>
#include <caml/memory.h>

#include "sha256_c.h"

/* The states after the blocks of the key, the same in all the iterations */
typedef struct { sha256_ctx inner, outer; } hmac_key;

static void hmac_init(hmac_key *k, const unsigned char *key, size_t len)
{
  unsigned char block[SHA256_BLOCK], pad[SHA256_BLOCK];
  int i;

  memset(block, 0, sizeof(block));
  if (len > SHA256_BLOCK) {
    sha256_ctx c;
    sha256_init(&c);
    sha256_add(&c, key, len);
    sha256_end(&c, block);
  } else
    memcpy(block, key, len);
  for (i = 0; i < SHA256_BLOCK; i++) pad[i] = block[i] ^ 0x36;
  sha256_init(&k->inner);
  sha256_add(&k->inner, pad, SHA256_BLOCK);
  for (i = 0; i < SHA256_BLOCK; i++) pad[i] = block[i] ^ 0x5c;
  sha256_init(&k->outer);
  sha256_add(&k->outer, pad, SHA256_BLOCK);
}

static void hmac_end(const hmac_key *k, sha256_ctx *inner, unsigned char *mac)
{
  unsigned char digest[SHA256_LEN];
  sha256_ctx outer = k->outer;

  sha256_end(inner, digest);
  sha256_add(&outer, digest, SHA256_LEN);
  sha256_end(&outer, mac);
}

/* password -> salt -> iterations -> the first 32 bytes */
value ml_pbkdf2_sha256(value password_v, value salt_v, value iterations_v)
{
  CAMLparam2(password_v, salt_v);
  CAMLlocal1(result);
  static const unsigned char first[4] = { 0, 0, 0, 1 };
  long iterations = Long_val(iterations_v);
  unsigned char u[SHA256_LEN], t[SHA256_LEN];
  hmac_key key;
  sha256_ctx c;
  long i;
  int j;

  hmac_init(&key, (const unsigned char *) String_val(password_v),
    caml_string_length(password_v));
  c = key.inner;
  sha256_add(&c, (const unsigned char *) String_val(salt_v),
    caml_string_length(salt_v));
  sha256_add(&c, first, sizeof(first));
  hmac_end(&key, &c, u);
  memcpy(t, u, SHA256_LEN);
  for (i = 1; i < iterations; i++) {
    c = key.inner;
    sha256_add(&c, u, SHA256_LEN);
    hmac_end(&key, &c, u);
    for (j = 0; j < SHA256_LEN; j++) t[j] ^= u[j];
  }
  result = caml_alloc_string(SHA256_LEN);
  memcpy((char *) String_val(result), t, SHA256_LEN);
  CAMLreturn(result);
}
