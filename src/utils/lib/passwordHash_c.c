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

#define SHA256_BLOCK 64
#define SHA256_LEN 32

typedef struct {
  uint32_t h[8];
  uint64_t len;                 /* bytes added */
  unsigned char block[SHA256_BLOCK];
} sha256_ctx;

static const uint32_t K[64] = {
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1,
  0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3,
  0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786,
  0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147,
  0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13,
  0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b,
  0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a,
  0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
  0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2
};

#define ROR(x, n) (((x) >> (n)) | ((x) << (32 - (n))))

static void sha256_block(uint32_t h[8], const unsigned char *p)
{
  uint32_t w[64], s[8], t1, t2;
  int i;

  for (i = 0; i < 16; i++, p += 4)
    w[i] = ((uint32_t) p[0] << 24) | ((uint32_t) p[1] << 16)
      | ((uint32_t) p[2] << 8) | p[3];
  for (; i < 64; i++)
    w[i] = w[i-16] + w[i-7]
      + (ROR(w[i-15], 7) ^ ROR(w[i-15], 18) ^ (w[i-15] >> 3))
      + (ROR(w[i-2], 17) ^ ROR(w[i-2], 19) ^ (w[i-2] >> 10));
  memcpy(s, h, sizeof(s));
  for (i = 0; i < 64; i++) {
    t1 = s[7] + (ROR(s[4], 6) ^ ROR(s[4], 11) ^ ROR(s[4], 25))
      + ((s[4] & s[5]) ^ (~s[4] & s[6])) + K[i] + w[i];
    t2 = (ROR(s[0], 2) ^ ROR(s[0], 13) ^ ROR(s[0], 22))
      + ((s[0] & s[1]) ^ (s[0] & s[2]) ^ (s[1] & s[2]));
    s[7] = s[6]; s[6] = s[5]; s[5] = s[4]; s[4] = s[3] + t1;
    s[3] = s[2]; s[2] = s[1]; s[1] = s[0]; s[0] = t1 + t2;
  }
  for (i = 0; i < 8; i++) h[i] += s[i];
}

static void sha256_init(sha256_ctx *c)
{
  static const uint32_t start[8] = {
    0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
    0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19 };
  memcpy(c->h, start, sizeof(start));
  c->len = 0;
}

static void sha256_add(sha256_ctx *c, const unsigned char *p, size_t len)
{
  size_t used = c->len % SHA256_BLOCK;

  c->len += len;
  while (len > 0) {
    size_t n = SHA256_BLOCK - used;
    if (n > len) n = len;
    memcpy(c->block + used, p, n);
    p += n;
    len -= n;
    used += n;
    if (used == SHA256_BLOCK) {
      sha256_block(c->h, c->block);
      used = 0;
    }
  }
}

static void sha256_end(sha256_ctx *c, unsigned char *digest)
{
  uint64_t bits = c->len * 8;
  size_t used = c->len % SHA256_BLOCK;
  int i;

  c->block[used++] = 0x80;
  if (used > SHA256_BLOCK - 8) {
    memset(c->block + used, 0, SHA256_BLOCK - used);
    sha256_block(c->h, c->block);
    used = 0;
  }
  memset(c->block + used, 0, SHA256_BLOCK - 8 - used);
  for (i = 0; i < 8; i++)
    c->block[SHA256_BLOCK - 1 - i] = (unsigned char) (bits >> (8 * i));
  sha256_block(c->h, c->block);
  for (i = 0; i < SHA256_LEN; i++)
    digest[i] = (unsigned char) (c->h[i / 4] >> (24 - 8 * (i % 4)));
}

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
